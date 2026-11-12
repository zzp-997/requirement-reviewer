"""P15-A: requirement draft, bounded units and evidence-only retrieval; never ingest requirements."""
from bisect import bisect_right
from datetime import datetime,timezone
import json
from pathlib import Path
import re
from .cloud_lock import ApplicationLock
from .storage import artifact_path, exists, read_text
from uuid import uuid4

from .ingestion import atomic_json,fingerprint
from .rag.bm25 import corpus_fingerprint
from .rag.pg_store import ROOT,StoreError

MAX_TEXT=6000
MAX_UNITS=5
UNIT_CHARS=1500
SPLITTER_VERSION='requirement-paragraph-char-v1'


class RequirementError(ValueError):
    def __init__(self,message,status=409,requests=0,details=None):
        super().__init__(message);self.status=status;self.requests=requests;self.details=details


def split_requirements(text):
    if not isinstance(text,str) or not text.strip() or len(text)>MAX_TEXT:
        raise RequirementError('需求须为1–6000字符的非空文本。',400)
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]',text):
        raise RequirementError('需求含非文本控制字符。',400)
    paragraphs=[];start=None;end=0
    for match in re.finditer(r'[^\r\n]*(?:\r\n|\r|\n|$)',text):
        body=match.group().rstrip('\r\n')
        if body.strip():
            if start is None:start=match.start()
            end=match.start()+len(body)
        elif start is not None:
            paragraphs.append((start,end));start=None
    if start is not None:paragraphs.append((start,end))
    line_starts=[0]+[m.end() for m in re.finditer(r'\r\n|\r|\n',text)]
    units=[]
    for begin,finish in paragraphs:
        cursor=begin
        while cursor<finish:
            end=min(cursor+UNIT_CHARS,finish)
            if end<finish:
                boundary=max(text.rfind('\n',cursor+UNIT_CHARS//2,end),text.rfind('\r',cursor+UNIT_CHARS//2,end))
                if boundary>cursor:end=boundary+1
                if text[end-1:end+1]=='\r\n':end-=1
            content=text[cursor:end]
            if content.strip():
                units.append({'unitId':f'U{len(units)+1:03d}','text':content,
                    'startLine':bisect_right(line_starts,cursor),'endLine':bisect_right(line_starts,end-1),
                    'startOffset':cursor,'endOffset':end,'charCount':len(content),
                    'splitLongParagraph':finish-begin>UNIT_CHARS})
            cursor=end
    if not units or len(units)>MAX_UNITS:
        raise RequirementError('当前一次最多5个检查单元，请减少需求范围或合并短段落；未调用模型。',400)
    return units


def plan_digest(plan):
    return fingerprint({k:plan[k] for k in ('splitterVersion','originalText','units','scopeFingerprint','retrievalMode','topK','candidateK','maxModelRequests')})


class RequirementReviewService:
    def __init__(self,snapshot_provider,search,directory=None):
        self.snapshot_provider,self.search=snapshot_provider,search
        self.directory=Path(directory or artifact_path('reviews'))
        self.lock=ApplicationLock('review');self.active_id=None

    def _path(self,identifier,kind):
        if not isinstance(identifier,str) or not re.fullmatch(r'[a-f0-9]{32}',identifier):
            raise RequirementError('需求草稿ID无效。',404)
        return self.directory/kind/(identifier+'.json')

    def _read(self,identifier,kind):
        try:return json.loads(read_text(self._path(identifier,kind)))
        except (OSError,ValueError):raise RequirementError('需求草稿或执行记录不存在/不可读。',404) from None

    def preview(self,text,mode='vector',top_k=3,candidate_k=10):
        units=split_requirements(text)
        if mode not in ('vector','hybrid') or type(top_k) is not int or not 1<=top_k<=6 or type(candidate_k) is not int or not 10<=candidate_k<=20:
            raise RequirementError('检索模式或候选数无效；需求证据Top-K须为1–6。',400)
        snapshots=self.snapshot_provider()
        if not snapshots:raise RequirementError('没有生效规范，请先建立或恢复规范。')
        plan={'planId':uuid4().hex,'createdAt':datetime.now(timezone.utc).isoformat(),
            'splitterVersion':SPLITTER_VERSION,'originalText':text,'units':units,'offsetUnit':'unicode-codepoint',
            'scopeFingerprint':corpus_fingerprint(snapshots),'retrievalMode':mode,'topK':top_k,'candidateK':candidate_k,
            'maxModelRequests':len(units),'modelRequests':0,'generationRequests':0,'rerankRequests':0,
            'assessmentStatus':'not_assessed','useRerank':False}
        plan['planHash']=plan_digest(plan)
        atomic_json(self._path(plan['planId'],'plans'),plan)
        return plan

    def read(self,identifier):
        plan=self._read(identifier,'plans')
        try:
            if plan_digest(plan)!=plan['planHash']:raise ValueError()
        except (KeyError,TypeError,ValueError):raise RequirementError('需求草稿已变化或无效，请重新预览。') from None
        run=None
        if exists(self._path(identifier,'runs')):
            run=self._read(identifier,'runs')
            if run['status']=='processing' and self.active_id!=identifier and not self.lock.locked():
                run={**run,'status':'interrupted','requestCountUncertain':True,
                    'message':'上次执行中断或服务已重启，未保存的在途请求次数未知；免费回看已有证据，需重新预览才能再次执行。'}
        return {'plan':plan,'run':run,'requestModelRequests':0}

    def retrieve(self,identifier,confirmed_hash,max_requests):
        if not self.lock.acquire(blocking=False):raise RequirementError('已有需求证据检索正在执行，请等待或免费回看。')
        try:
            loaded=self.read(identifier);plan=loaded['plan']
            if confirmed_hash!=plan['planHash'] or type(max_requests) is not int or max_requests!=plan['maxModelRequests']:
                raise RequirementError('需求、范围摘要或请求预算未确认，请重新预览。')
            if loaded['run'] is not None:
                return {**loaded,'reused':True}  # 包括失败/中断，避免重复付费。
            def check_scope():
                if corpus_fingerprint(self.snapshot_provider())!=plan['scopeFingerprint']:
                    raise RequirementError('生效规范已变化，已停止；请重新预览，不自动重试。')
            check_scope()
            self.active_id=identifier
            run={'status':'processing','startedAt':datetime.now(timezone.utc).isoformat(),
                'units':[],'modelRequests':0,'generationRequests':0,'rerankRequests':0,'assessmentStatus':'not_assessed'}
            try:
                atomic_json(self._path(identifier,'runs'),run)
                for unit in plan['units']:
                    check_scope()
                    try:
                        result=self.search(unit['text'],plan['topK'],plan['retrievalMode'],plan['candidateK'])
                    except RequirementError as error:
                        run['modelRequests']+=error.requests
                        run['failedUnitId']=unit['unitId']
                        if error.details:run['error']=error.details
                        raise
                    run['modelRequests']+=result['modelRequests']
                    run['units'].append({'unit':unit,'retrieval':result})
                    run['generationRequests']+=result.get('generationRequests',0)
                    run['rerankRequests']+=result.get('rerankRequests',0)
                    if run['generationRequests'] or run['rerankRequests']:
                        raise RequirementError('需求证据阶段不允许生成或重排，已停止。')
                    check_scope()
                    atomic_json(self._path(identifier,'runs'),run)
                run['status']='completed'
            except (RequirementError,StoreError) as error:
                run.update(status='failed',message=str(error))
            except OSError:
                run.update(status='failed',message='本地执行记录保存失败，未自动重试；当前进程不会再次执行此草稿。')
            except Exception:
                run.update(status='failed',message='执行发生未识别错误，已停止且未自动重试；请求次数可能不完整。',requestCountUncertain=True)
            finally:
                run['finishedAt']=datetime.now(timezone.utc).isoformat()
                # 保留部分证据、失败与次数；模型失败不会自动继续后续单元。
                atomic_json(self._path(identifier,'runs'),run)
            return {'plan':plan,'run':run,'requestModelRequests':run['modelRequests'],'reused':False}
        finally:
            self.active_id=None;self.lock.release()
