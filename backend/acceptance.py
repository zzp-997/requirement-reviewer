"""P16-A: repeatable read-only baseline. Never calls a model or repairs data."""
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import struct
from uuid import uuid4

from .document_registry import DocumentRegistry
from .evaluation import EvaluationStore,case_signature
from .ingestion import fingerprint
from .rag.embeddings import validate_vector
from .rag.generation import parse_answer
from .rag.pg_store import ROOT,DatabaseSettings,PGVectorStore,load_snapshot
from .rag.prompts import PROMPT_VERSION
from .rag.reranking import RerankSettings
from .registry_runtime import PROFILE_KEYS
from .requirement_review import RequirementReviewService
from .requirement_assessment import RequirementAssessmentService,review_digest

TABLES=('documents','document_versions','active_document_versions','embedding_sets','document_chunks')


def sha(value):return hashlib.sha256(value).hexdigest()


def record_hashes(root):
    paths=[]
    for folder in ('knowledge','evals','.artifacts/uploads','.artifacts/ingestion','.artifacts/evaluation','.artifacts/reviews'):
        paths.extend(path for path in (root/folder).rglob('*') if path.is_file())
    paths.append(root/'.artifacts/embedding-demo.json')
    paths.append(root/'docs/p15b-acceptance-verification.json')
    return {path.relative_to(root).as_posix():sha(path.read_bytes()) for path in sorted(set(paths)) if path.is_file()}


def capture_database(store=None):
    store=store or PGVectorStore(DatabaseSettings.load())
    with store.connection() as connection:
        connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        readonly=connection.execute('SHOW transaction_read_only').fetchone()[0]=='on'
        class BoundStore:
            @contextmanager
            def connection(self):yield connection
        registry=DocumentRegistry(BoundStore())
        versions=registry.overview()['versions']
        snapshots=registry.snapshots(active_only=False)
        vectors=connection.execute('SELECT dataset_id,chunk_id,embedding::text FROM rag_learning.document_chunks ORDER BY dataset_id,chunk_id').fetchall()
        rows={table:connection.execute(f'SELECT to_jsonb(t) FROM rag_learning.{table} t ORDER BY to_jsonb(t)::text').fetchall() for table in TABLES}
        info=connection.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()
        dimensions=connection.execute("SELECT format_type(atttypid,atttypmod) FROM pg_attribute WHERE attrelid='rag_learning.document_chunks'::regclass AND attname='embedding'").fetchone()
    return {'versions':versions,'snapshots':snapshots,'vectors':vectors,'databaseFingerprint':fingerprint(rows),
            'tableCounts':{table:len(items) for table,items in rows.items()},'pgvectorVersion':info[0] if info else None,
            'vectorType':dimensions[0] if dimensions else None,'readOnlyTransaction':readonly}


def source_path(root,value):
    path=(root/Path(value)).resolve();path.relative_to(root.resolve())
    if path.suffix.lower() not in ('.md','.txt'):raise ValueError('原文必须是项目内MD/TXT。')
    return path


def stored_precision(vector):
    try:return b''.join(struct.pack('!f',value) for value in validate_vector(vector,1024))
    except OverflowError:raise ValueError('缓存向量不能按pgvector float32表示。') from None


class Baseline:
    def __init__(self,root,state):
        self.root=Path(root);self.state=state;self.errors=[];self.warnings=[];self.references={};self.sources={}
        for snapshot in state['snapshots']:
            for chunk in snapshot.data['chunks']:
                self.references[(snapshot.dataset_id,chunk['chunk_id'])]=(snapshot,chunk)

    def error(self,section,identifier,message,scope='global'):self.errors.append({'section':section,'id':identifier,'message':message,'scope':scope})
    def warning(self,section,identifier,message):self.warnings.append({'section':section,'id':identifier,'message':message})

    def source(self,snapshot):
        path=source_path(self.root,snapshot.data['source'])
        if path not in self.sources:
            raw=path.read_bytes()
            self.sources[path]=(sha(raw),raw.decode('utf-8-sig').splitlines())
        digest,lines=self.sources[path]
        if digest!=snapshot.data['fileHash']:raise ValueError('原文哈希与版本不一致。')
        return lines

    def reference(self,entry):
        meta=entry['metadata'];text=entry.get('text',entry.get('document'))
        candidates=[]
        for (dataset,chunk_id),(snapshot,chunk) in self.references.items():
            if chunk_id!=entry['chunkId'] or (entry.get('datasetId') and entry['datasetId']!=dataset):continue
            if meta.get('versionId') and meta['versionId']!=snapshot.data['versionId']:continue
            if source_path(self.root,meta['source'])!=source_path(self.root,snapshot.data['source']):continue
            if text!=chunk['text'] or meta['startLine']!=chunk['start_line'] or meta['endLine']!=chunk['end_line']:continue
            candidates.append((snapshot,chunk))
        if len(candidates)!=1:raise ValueError('引用无法唯一对应已登记版本/块/文本/行号。')
        snapshot,chunk=candidates[0];lines=self.source(snapshot)
        if '\n'.join(lines[chunk['start_line']-1:chunk['end_line']]).strip()!=text.strip():
            raise ValueError('引用片段与原文行号不一致。')
        return snapshot.data['isActive']

    def documents(self):
        caches={};cache_errors=[]
        cache_paths=[self.root/'.artifacts/embedding-demo.json',*sorted((self.root/'.artifacts/ingestion').glob('*/snapshot.json'))]
        for path in cache_paths:
            if not path.is_file():continue
            try:
                snapshot=load_snapshot(path);caches[snapshot.dataset_id]=snapshot
            except (ValueError,OSError) as error:
                cache_errors.append(path.relative_to(self.root).as_posix())
                self.warning('local-cache',path.name,'本地历史快照不可验证；未删除或重建。')
        vector_map={(dataset,identifier):json.loads(vector) if isinstance(vector,str) else vector for dataset,identifier,vector in self.state['vectors']}
        checked=[]
        for snapshot in self.state['snapshots']:
            identifier=snapshot.dataset_id;data=snapshot.data
            row={'datasetId':identifier,'versionId':data['versionId'],'versionNumber':data['versionNumber'],
                 'source':data['source'],'active':data['isActive'],'chunkCount':len(data['chunks']),
                 'expectedSourceHash':data['fileHash'],
                 'sourceAndManifestValid':False,'vectorsValid':None,'cachePrecisionMatch':None,'uploadOriginChecked':False}
            scope='active' if data['isActive'] else 'historical'
            try:
                for chunk in data['chunks']:validate_vector(vector_map[(identifier,chunk['chunk_id'])],1024)
                row['vectorsValid']=True
            except (ValueError,KeyError,TypeError) as error:
                row['vectorsValid']=False;self.error('vectors',identifier,str(error),scope)
            try:
                if sha(json.dumps(snapshot.manifest,sort_keys=True,ensure_ascii=False).encode())!=identifier:
                    raise ValueError('数据集ID与manifest摘要不一致。')
                self.source(snapshot);row['sourceAndManifestValid']=True
                if data['dimensions']!=1024:raise ValueError('目录向量维度不是1024。')
                cache=caches.get(identifier)
                if cache:
                    if cache.manifest!=snapshot.manifest:raise ValueError('本地快照与数据库manifest不同。')
                    original={chunk['chunk_id']:chunk for chunk in cache.data['chunks']}
                    for chunk in data['chunks']:
                        if stored_precision(original[chunk['chunk_id']]['vector'])!=stored_precision(vector_map[(identifier,chunk['chunk_id'])]):
                            raise ValueError('数据库向量与缓存按float32比较不一致。')
                    row['cachePrecisionMatch']=True
                else:self.warning('vectors',identifier,'无可用本地快照，仅验证数据库向量维度/有限非零数，不宣称缓存一致。')
                path=source_path(self.root,data['source'])
                if (self.root/'.artifacts/uploads').resolve() in path.parents:
                    from .uploads import UploadStore
                    upload=UploadStore(self.root/'.artifacts/uploads').read(path.parent.name)
                    if upload['fileHash']!=data['fileHash']:raise ValueError('上传草稿与目录原文哈希不一致。')
                    if cache and [c['text'] for c in upload['chunks']]!=[c['text'] for c in cache.data['chunks']]:
                        raise ValueError('上传分块与入库缓存不一致。')
                    row['uploadOriginChecked']=True
                checked.append(row)
            except (ValueError,KeyError,TypeError,OSError) as error:
                self.error('documents',identifier,str(error),scope);checked.append(row)
        active=[snapshot for snapshot in self.state['snapshots'] if snapshot.data['isActive']]
        if not active:self.error('scope','active','没有生效规范。')
        elif any(any(s.data[key]!=active[0].data[key] for key in PROFILE_KEYS) for s in active[1:]):
            self.error('scope','embedding-profile','生效文档Embedding配置不一致。')
        if self.state['vectorType']!='vector(1024)':self.error('database','vector-type','pgvector字段不是vector(1024)。')
        unknown=set(vector_map)-set(self.references)
        if unknown:self.error('database','unregistered-chunks','数据库有未关联目录版本的向量块。')
        unused=set(caches)-{s.dataset_id for s in self.state['snapshots']}
        if unused:self.warning('local-cache','not-registered','存在未关联当前数据库的本地历史快照；仅保留并报告，不当成生效规范或脏数据删除。')
        return {'versions':checked,'activeVersions':len(active),'activeChunks':sum(len(s.data['chunks']) for s in active),
                'localSnapshots':len(caches),'unregisteredLocalSnapshots':len(unused),'invalidLocalSnapshots':cache_errors,
                'vectorComparison':'float32 stored precision; finite nonzero 1024 dimensions'}

    def qa(self):
        store=EvaluationStore(root=self.root,directory=self.root/'.artifacts/evaluation/runs',catalog=self.root/'evals/rag_cases.json',
                              source_catalog_provider=lambda:{'versions':self.state['versions']})
        catalog=store.catalog();current={c['id']:c for c in catalog['cases']};overview=store.overview();records=[]
        for path in sorted(store.directory.glob('*.json')):
            scope='unknown'
            row={'runId':path.stem}
            try:
                record=store.read(path.stem);result=record.get('result');review=record.get('review') or {}
                row={'runId':record['id'],'caseId':record['case']['id'],'status':record['status'],
                     'manualVerdict':review.get('verdict'),'promptVersion':(result or {}).get('executionConfig',{}).get('promptVersion'),
                     'citationIntegrity':None,'sourceState':'not_evaluated','contextIssues':0}
                primary=record.get('source') or record['case'].get('reference',{}).get('source')
                if not primary and (result or {}).get('answer',{}).get('citations'):
                    primary=result['answer']['citations'][0]['metadata']['source']
                bindings=[s for s in self.state['snapshots'] if s.data['fileHash']==record['sourceHash']
                    and (not primary or source_path(self.root,primary)==source_path(self.root,s.data['source']))]
                scope='active' if len(bindings)==1 and bindings[0].data['isActive'] else 'historical' if bindings and not any(s.data['isActive'] for s in bindings) else 'unknown'
                row['sourceState']=scope
                if record['status']=='completed':
                    answer=result['answer'];evidence=result['context']['sources']
                    parse_answer(json.dumps({'answer':answer['text'],'citations':[e['id'] for e in answer['citations']],
                                             'insufficient':answer['insufficient']},ensure_ascii=False),evidence)
                    cited_states=[]
                    for entry in answer['citations']:
                        if entry not in evidence:raise ValueError('回答引用与当次上下文不一致。')
                        cited_states.append(self.reference(entry))
                    if cited_states:scope=row['sourceState']='active' if all(cited_states) else 'historical'
                    row['citationIntegrity']=True
                    for entry in evidence:
                        if entry in answer['citations']:continue
                        try:self.reference(entry)
                        except (ValueError,KeyError,TypeError,OSError):row['contextIssues']+=1
                    if row['contextIssues']:self.warning('qa-context',record['id'],'未引用的历史候选原文无法核对；与正式引用完整性分开报告。')
                    bound=current.get(row['caseId'])
                    row['currentCaseMatches']=bool(bound and case_signature(record['case'])==case_signature(bound)
                        and store._bound_case(catalog,bound)['sourceHash']==record['sourceHash'] and primary
                        and source_path(self.root,store._bound_case(catalog,bound)['source'])==source_path(self.root,primary))
                    row['currentPromptMatches']=row['promptVersion']==PROMPT_VERSION
                else:self.warning('qa',record['id'],'历史失败已保留，没有重新执行。')
                records.append(row)
            except (ValueError,KeyError,TypeError,OSError) as error:
                self.error('qa',path.stem,str(error),scope)
                row.update(sourceState=scope,citationIntegrity=False,validationError=str(error));records.append(row)
        return {'readyCaseIds':[c['id'] for c in overview['cases'] if c['ready']],
                'blockedCases':[{'caseId':c['id'],'reason':c['blockedMessage']} for c in overview['cases'] if not c['ready']],
                'currentPrompt':PROMPT_VERSION,'records':records,
                'note':'Historical/manual results are not automatically current-prompt or active-version passes.'}

    def reviews(self):
        catalog=json.loads((self.root/'docs/p15b-acceptance-verification.json').read_text(encoding='utf-8'))
        categories={case['category'] for case in catalog['cases']}
        if categories!={'supported','conflict','uncovered','missing_condition'} or len(catalog['cases'])!=4 or len({c['planId'] for c in catalog['cases']})!=4:
            raise ValueError('四类验收索引缺失、重复或类别不全。')
        service=RequirementAssessmentService(RequirementReviewService(lambda:[],lambda *args:None,self.root/'.artifacts/reviews'))
        checked=[]
        for case in catalog['cases']:
            identifier=case['planId']
            try:
                record=service.read(identifier);prepared=record['assessmentPlan'];assessment=record['assessment'];run=record['run']
                if assessment['status']!='completed' or review_digest(prepared)!=prepared['assessmentHash']:
                    raise ValueError('评审未完成或冻结上下文摘要不一致。')
                if prepared['requirementPlanHash']!=record['plan']['planHash'] or fingerprint(run)!=prepared['retrievalHash']:
                    raise ValueError('评审未绑定当前保存的需求/检索记录。')
                result=assessment['result'];result_hash=fingerprint({'assessmentHash':assessment['assessmentHash'],'result':result})
                if result_hash!=assessment['resultHash']:raise ValueError('评审结果摘要不一致。')
                findings={finding['type'] for unit in result['units'] for finding in unit['findings']}
                category=case['category']
                if (category=='supported' and not all(u['status']=='supported' for u in result['units'])
                    or category=='uncovered' and not all(u['status']=='undetermined' for u in result['units'])
                    or category=='conflict' and 'conflict' not in findings
                    or category=='missing_condition' and not findings.intersection({'missing_condition','boundary_risk','needs_confirmation'})):
                    raise ValueError('验收索引类别与保存的结构化结果不一致。')
                original={u['unitId']:u for u in record['plan']['units']};allowed={u['unitId']:u['evidenceIds'] for u in prepared['question']['units']}
                entries={e['id']:e for e in prepared['evidence']};states=[]
                if len(result['units'])!=len(original) or {u['unit']['unitId'] for u in result['units']}!=set(original):raise ValueError('需求单元不完整或重复。')
                for unit in result['units']:
                    source=original[unit['unit']['unitId']]
                    if record['plan']['originalText'][source['startOffset']:source['endOffset']]!=source['text']:
                        raise ValueError('需求原文偏移不一致。')
                    for entry in unit['citations']+[e for f in unit['findings'] for e in f['citations']]:
                        if entry!=entries[entry['id']] or entry['id'] not in allowed[source['unitId']]:raise ValueError('引用越过需求单元范围。')
                        states.append(self.reference(entry))
                reviews=[r for r in record['humanReviews'] if r['resultHash']==result_hash]
                verdict=reviews[-1]['verdict'] if reviews else None
                if verdict!='pass':self.warning('review',identifier,'没有匹配结果的人工通过，不能计为验收通过。')
                checked.append({'category':case['category'],'planId':identifier,'integrity':True,'manualVerdict':verdict,
                                'sourceState':'active' if states and all(states) else 'historical',
                                'promptVersion':prepared['promptVersion']})
            except (ValueError,KeyError,TypeError,OSError) as error:self.error('review',identifier,str(error))
        return {'cases':checked,'manualPasses':sum(c['manualVerdict']=='pass' for c in checked),'semanticReevaluation':False}


def run_baseline(root=ROOT,database_reader=capture_database):
    root=Path(root);before=record_hashes(root);state=database_reader();audit=Baseline(root,state)
    if not state['readOnlyTransaction']:raise ValueError('数据库连接未处于只读事务，停止基线核对。')
    sections={}
    for name,operation in (('documents',audit.documents),('qa',audit.qa),('reviews',audit.reviews)):
        try:sections[name]=operation()
        except (ValueError,KeyError,TypeError,OSError) as error:audit.error(name,'section',str(error))
    for version in sections.get('documents',{}).get('versions',[]):
        if not version['sourceAndManifestValid']:
            version['verifiedSourceCopies']=[name for name,digest in before.items()
                if digest==version['expectedSourceHash'] and Path(name).suffix.lower() in ('.md','.txt')
                and (root/name).resolve()!=source_path(root,version['source'])]
    after=database_reader();unchanged=before==record_hashes(root) and state['databaseFingerprint']==after['databaseFingerprint']
    if not unchanged:audit.error('stability','concurrent-change','验收期间原记录或数据库发生变化，不能认定一致；未自动回滚或重试。')
    rerank=RerankSettings.load()
    if rerank.enabled:audit.warning('rerank','configuration','服务端重排已启用，与当前默认关闭的验收范围不同；未调用。')
    return {'phase':'P16-A','schemaVersion':1,'generatedAt':datetime.now(timezone.utc).isoformat(),
            'status':'failed' if audit.errors else 'passed_with_notes' if audit.warnings else 'passed',
            'activeScopeIntegrity':'failed' if any(e['scope'] in ('active','global','unknown') for e in audit.errors) else 'passed',
            'sections':sections,'errors':audit.errors,'notes':audit.warnings,'databaseTableCounts':state['tableCounts'],
            'databaseReadOnlyTransaction':state['readOnlyTransaction'],
            'databaseFingerprint':state['databaseFingerprint'],'originalDatabaseAndRecordsUnchanged':unchanged,
            'serverRerankEnabled':rerank.enabled,'modelRequests':0,'generationRequests':0,'rerankRequests':0,
            'scope':'Read-only integrity baseline; no new retrieval/generation, no service restart, no new manual verdicts.',
            'remaining':['Runtime recovery and lifecycle are outside this command; consult the separate phase acceptance evidence.',
                         'Live rerank quality deferred until model available']}


def main(argv=None):
    parser=argparse.ArgumentParser(description='只读整体验收基线；模型调用0，不迁移/修复/清理数据库。')
    parser.add_argument('--output',type=Path,help='新报告路径，不覆盖已有文件。')
    args=parser.parse_args(argv)
    path=args.output or ROOT/'.artifacts/acceptance'/('p16a-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid4().hex[:8]+'.json')
    if path.exists():parser.error('输出文件已存在，不覆盖。')
    try:
        report=run_baseline();path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x',encoding='utf-8') as output:json.dump(report,output,ensure_ascii=False,indent=2,allow_nan=False)
        print(json.dumps({'status':report['status'],'activeScopeIntegrity':report['activeScopeIntegrity'],'errors':report['errors'],'notes':report['notes'],
                          'modelRequests':0,'report':str(path.resolve())},ensure_ascii=False))
        return 2 if report['errors'] else 0
    except (ValueError,OSError) as error:
        print(str(error) if isinstance(error,ValueError) else '只读验收文件/数据库暂不可用，未执行修复。')
        return 2


if __name__=='__main__':raise SystemExit(main())
