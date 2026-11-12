from .storage import exists, glob_files
"""P15-B: frozen evidence -> one generation request -> strict, traceable assessment."""
from dataclasses import replace
from datetime import datetime,timezone
import json

import httpx

from .ingestion import atomic_json,fingerprint
from .requirement_review import RequirementError
from .rag.bm25 import BM25Index,corpus_fingerprint
from .rag.diagnostics import write_generation_diagnostic
from .rag.generation import ArkGenerator,GenerationSettings,GenerationError
from .rag.pg_store import StoreError
from .rag.review_prompt import REVIEW_PROMPT_VERSION,REVIEW_SYSTEM_PROMPT,REVIEW_PROMPT_SHA256

CONTEXT_BUDGET=12000


def now():return datetime.now(timezone.utc).isoformat()


def generation_profile(settings):
    return {'requestedModel':settings.model,'baseUrl':settings.base_url,
            'maxTokens':settings.max_tokens,'timeoutSeconds':settings.timeout_seconds,'reasoningEffort':'none'}


def review_digest(plan):
    return fingerprint({key:plan[key] for key in ('requirementPlanHash','scopeFingerprint','retrievalHash',
        'question','evidence','contextSelection','promptVersion','systemPromptSha256','generation','maxGenerationRequests')})


def prepare_review_context(plan,run,snapshots,budget=CONTEXT_BUDGET):
    """Round-robin full blocks; preserve dataset/version identity, never merge equal-text sources."""
    canonical={(entry['datasetId'],entry['chunkId']):entry for entry in BM25Index(snapshots).documents}
    if len(run['units'])!=len(plan['units']):raise RequirementError('检索记录不完整，请重新检索。')
    groups=[]
    for unit,item in zip(plan['units'],run['units']):
        if item['unit']!=unit:raise RequirementError('需求与检索单元不一致，已停止。')
        group=[]
        for hit in item['retrieval']['hits']:
            key=(hit['datasetId'],hit['chunkId']);source=canonical.get(key)
            if not source or source['document']!=hit['document'] or any(
                hit['metadata'].get(k)!=value for k,value in source['metadata'].items()):
                raise RequirementError('候选证据与生效规范不一致，请重新检索。')
            if key not in group:group.append(key)
        groups.append(group)
    selected=[];ids={};excluded=set()
    for rank in range(max((len(group) for group in groups),default=0)):
        for group in groups:
            if rank>=len(group):continue
            key=group[rank]
            if key in ids or key in excluded:continue
            source=canonical[key]
            entry={'id':f'E{len(selected)+1:03d}','datasetId':key[0],'chunkId':key[1],
                   'text':source['document'],'metadata':source['metadata']}
            if len(json.dumps(selected+[entry],ensure_ascii=False))>budget:
                excluded.add(key);continue
            ids[key]=entry['id'];selected.append(entry)
    question={'originalText':plan['originalText'],'units':[
        {**unit,'evidenceIds':[ids[key] for key in group if key in ids],
         'omittedCandidates':sum(key not in ids for key in group)} for unit,group in zip(plan['units'],groups)]}
    return question,selected,{'budgetChars':budget,'serializedChars':len(json.dumps(selected,ensure_ascii=False)),
                              'omittedUniqueCandidates':len(excluded)}


def parse_review(content,question,evidence):
    try:
        data=json.loads(content)
        if not isinstance(data,dict) or set(data)!={'units'} or not isinstance(data['units'],list):raise ValueError()
        expected={unit['unitId']:unit for unit in question['units']}
        sources={entry['id']:entry for entry in evidence};results={}
        def text(value):
            if not isinstance(value,str) or not value.strip() or len(value)>240:raise ValueError()
            return value.strip()
        def citations(values,allowed):
            if not isinstance(values,list) or any(type(v) is not str or v not in allowed for v in values):raise ValueError()
            if len(set(values))!=len(values):raise ValueError()
            return [sources[v] for v in values]
        for unit in data['units']:
            if not isinstance(unit,dict) or set(unit)!={'unitId','status','explanation','citations','findings'}:raise ValueError()
            identifier=unit['unitId']
            if type(identifier) is not str or identifier not in expected or identifier in results:raise ValueError()
            original=expected[identifier];allowed=set(original['evidenceIds']);status=unit['status']
            if status not in ('supported','issues','undetermined'):raise ValueError()
            refs=citations(unit['citations'],allowed)
            if not isinstance(unit['findings'],list) or len(unit['findings'])>3:raise ValueError()
            findings=[]
            for finding in unit['findings']:
                if not isinstance(finding,dict) or set(finding)!={'type','explanation','suggestion','citations'}:raise ValueError()
                kind=finding['type']
                if kind not in ('conflict','missing_condition','boundary_risk','needs_confirmation'):raise ValueError()
                found=citations(finding['citations'],allowed)
                if kind!='needs_confirmation' and not found:raise ValueError()
                if status=='undetermined' and kind!='needs_confirmation':raise ValueError()
                if any(v not in unit['citations'] for v in finding['citations']):raise ValueError()
                findings.append({'type':kind,'explanation':text(finding['explanation']),
                                 'suggestion':text(finding['suggestion']),'citations':found})
            if status=='supported' and (not refs or findings):raise ValueError()
            if status=='issues' and (not refs or not findings):raise ValueError()
            if not allowed and status!='undetermined':raise ValueError()
            results[identifier]={'unit':original,'status':status,'explanation':text(unit['explanation']),
                                 'citations':refs,'findings':findings}
        if set(results)!=set(expected):raise ValueError()
        return {'units':[results[identifier] for identifier in expected],
                'referenceIdsValid':True,'semanticSupportVerified':False,'needsHumanReview':True}
    except (ValueError,TypeError,KeyError):
        raise GenerationError('评审未通过结构、单元范围或引用校验；证据已保留，没有重新生成。') from None


class RequirementAssessmentService:
    def __init__(self,requirements,transport=None):
        self.requirements=requirements;self.transport=transport;self.active_id=None

    def path(self,identifier,kind):return self.requirements._path(identifier,kind)

    def optional(self,identifier,kind):
        return self.requirements._read(identifier,kind) if exists(self.path(identifier,kind)) else None

    def read(self,identifier):
        record=self.requirements.read(identifier)
        result=self.optional(identifier,'assessments')
        if result and result['status']=='processing' and self.active_id!=identifier and not self.requirements.lock.locked():
            result={**result,'status':'interrupted','requestCountUncertain':True,
                    'message':'评审执行中断；未保存的在途生成次数未知，不会自动重试。'}
        record.update(assessmentPlan=self.optional(identifier,'assessment_plans'),assessment=result,
                      humanReviews=self.optional(identifier,'assessment_reviews') or [],requestGenerationRequests=0)
        return record

    def history(self,limit=50):
        """Read saved records only; no snapshots, configuration loads or model calls."""
        records=[];unreadable=0
        try:
            for path in glob_files(self.requirements.directory/'plans','*.json'):
                try:
                    record=self.read(path.stem);plan=record['plan'];run=record['run'];assessment=record['assessment']
                    if plan['planId']!=path.stem or not isinstance(plan['createdAt'],str):raise ValueError()
                    datetime.fromisoformat(plan['createdAt'])
                    result_hash=assessment.get('resultHash') if assessment else None
                    if assessment and assessment['status']=='completed' and fingerprint(
                            {'assessmentHash':assessment['assessmentHash'],'result':assessment['result']})!=result_hash:
                        raise ValueError()
                    reviews=[entry for entry in record['humanReviews'] if result_hash and entry.get('resultHash')==result_hash]
                    last=reviews[-1] if reviews else None
                    records.append({'planId':path.stem,'createdAt':plan['createdAt'],
                        'requirementPreview':' '.join(plan['originalText'].split())[:90], 'unitCount':len(plan['units']),
                        'retrievalStatus':run['status'] if run else 'not_started',
                        'assessmentStatus':assessment['status'] if assessment else 'not_started',
                        'humanVerdict':last['verdict'] if last else None,'humanReviewedAt':last['savedAt'] if last else None,
                        'modelRequests':run.get('modelRequests') if run else 0,
                        'generationRequests':assessment.get('generationRequests') if assessment else 0,
                        'requestCountUncertain':bool((run or {}).get('requestCountUncertain') or (assessment or {}).get('requestCountUncertain'))})
                except (RequirementError,KeyError,TypeError,ValueError,AttributeError,OSError):
                    unreadable+=1
        except OSError:raise RequirementError('评审记录目录暂不可读，请检查本机文件权限。',503) from None
        records.sort(key=lambda item:(item['createdAt'],item['planId']),reverse=True)
        return {'records':records[:limit],'total':len(records),'unreadableCount':unreadable,'truncated':len(records)>limit,
                'modelRequests':0,'generationRequests':0,'rerankRequests':0}

    def scope(self,plan):
        snapshots=self.requirements.snapshot_provider()
        if corpus_fingerprint(snapshots)!=plan['scopeFingerprint']:
            raise RequirementError('生效规范已变化，旧证据不能生成新评审；请重新预览并检索。')
        return snapshots

    def settings(self):return replace(GenerationSettings.load(),max_tokens=4096)

    def preview(self,identifier):
        lock=self.requirements.lock
        if not lock.acquire(blocking=False):raise RequirementError('已有需求任务执行中，请稍后预览。')
        try:
            record=self.read(identifier);plan,run=record['plan'],record['run']
            if record['assessment'] is not None:return record
            if not run or run['status']!='completed':raise RequirementError('请先完成全部单元的规范证据检索。')
            snapshots=self.scope(plan)
            question,evidence,selection=prepare_review_context(plan,run,snapshots)
            profile=generation_profile(self.settings()) if evidence else None
            assessment={'createdAt':now(),'requirementPlanHash':plan['planHash'],
                'scopeFingerprint':plan['scopeFingerprint'],'retrievalHash':fingerprint(run),
                'question':question,'evidence':evidence,'contextSelection':selection,
                'promptVersion':REVIEW_PROMPT_VERSION,'systemPromptSha256':REVIEW_PROMPT_SHA256,
                'generation':profile,'maxGenerationRequests':int(bool(evidence)),
                'modelRequests':0,'generationRequests':0,'rerankRequests':0}
            assessment['assessmentHash']=review_digest(assessment)
            atomic_json(self.path(identifier,'assessment_plans'),assessment)
            record['assessmentPlan']=assessment
            return record
        except GenerationError as error:raise RequirementError(str(error)) from None
        finally:lock.release()

    def execute(self,identifier,confirmed_hash,budget):
        lock=self.requirements.lock
        if not lock.acquire(blocking=False):raise RequirementError('已有需求任务执行中，请等待或免费回看。')
        try:
            record=self.read(identifier);prepared=record['assessmentPlan']
            if not prepared or review_digest(prepared)!=prepared['assessmentHash'] or confirmed_hash!=prepared['assessmentHash']:
                raise RequirementError('评审证据摘要已变化或未预览，请重新预览评审。')
            if type(budget) is not int or budget!=prepared['maxGenerationRequests']:
                raise RequirementError('请确认本次评审的精确生成预算。')
            if record['assessment'] is not None:return {**record,'reused':True}
            plan,run=record['plan'],record['run']
            if not run or run['status']!='completed' or fingerprint(run)!=prepared['retrievalHash'] or plan['planHash']!=prepared['requirementPlanHash']:
                raise RequirementError('需求或检索记录已变化，请重新预览。')
            snapshots=self.scope(plan)
            question,evidence,selection=prepare_review_context(plan,run,snapshots)
            if (question,evidence,selection)!=(prepared['question'],prepared['evidence'],prepared['contextSelection']):
                raise RequirementError('评审上下文已变化，请重新预览。')
            settings=self.settings() if evidence else None
            if (prepared['promptVersion'],prepared['systemPromptSha256'])!=(REVIEW_PROMPT_VERSION,REVIEW_PROMPT_SHA256) or (settings and generation_profile(settings)!=prepared['generation']):
                raise RequirementError('评审Prompt或模型配置已变化，请重新预览。')
            result={'status':'processing','startedAt':now(),'assessmentHash':confirmed_hash,
                    'modelRequests':0,'generationRequests':0,'rerankRequests':0,'origin':'model' if evidence else 'local_no_evidence'}
            # Durable gate before any paid call; interrupted/failed records cannot be submitted again.
            atomic_json(self.path(identifier,'assessments'),result)
            self.active_id=identifier;generator=None
            try:
                if evidence:
                    with httpx.Client(transport=self.transport,follow_redirects=False) as client:
                        generator=ArkGenerator(settings,client,recorder=write_generation_diagnostic,
                            capture=lambda body:result.update(rawResponse=body),system_prompt=REVIEW_SYSTEM_PROMPT,
                            answer_parser=lambda content,entries:parse_review(content,question,entries))
                        output,info=generator.generate(question,evidence)
                        result.update(result=output,generation=info)
                else:
                    result['result']=parse_review(json.dumps({'units':[{'unitId':u['unitId'],'status':'undetermined',
                        'explanation':'没有可用规范证据，无法判定。','citations':[],'findings':[]} for u in question['units']]}),question,[])
                self.scope(plan)
                result['status']='completed'
                result['resultHash']=fingerprint({'assessmentHash':confirmed_hash,'result':result['result']})
            except (GenerationError,RequirementError,StoreError) as error:
                result.update(status='failed',message=str(error))
                if isinstance(error,GenerationError) and error.diagnostic:result['diagnostic']=error.diagnostic
            except Exception:
                result.update(status='failed',message='评审执行失败，已停止且未自动重试；请免费回看记录。')
            finally:
                result.update(finishedAt=now(),generationRequests=generator.requests_attempted if generator else 0)
                atomic_json(self.path(identifier,'assessments'),result)
            record.update(assessment=result,requestGenerationRequests=result['generationRequests'],reused=False)
            return record
        except GenerationError as error:raise RequirementError(str(error)) from None
        finally:self.active_id=None;lock.release()

    def save_review(self,identifier,result_hash,verdict,notes):
        lock=self.requirements.lock
        if not lock.acquire(blocking=False):raise RequirementError('任务执行中，请稍后保存核对。')
        try:
            record=self.read(identifier);assessment=record['assessment']
            if not assessment or assessment['status']!='completed' or assessment['resultHash']!=result_hash or fingerprint(
                    {'assessmentHash':assessment['assessmentHash'],'result':assessment['result']})!=result_hash:
                raise RequirementError('评审结果已变化或未完成，不能保存该核对。')
            if verdict not in ('pass','improve') or not isinstance(notes,str) or len(notes)>1000:
                raise RequirementError('人工结论或备注无效。',400)
            reviews=record['humanReviews']
            body={'resultHash':result_hash,'verdict':verdict,'notes':notes}
            if not reviews or any(reviews[-1].get(k)!=v for k,v in body.items()):
                reviews.append({**body,'savedAt':now()})
                atomic_json(self.path(identifier,'assessment_reviews'),reviews)
            record['humanReviews']=reviews
            return record
        finally:lock.release()
