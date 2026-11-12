"""本机学习工作台：浏览器通过API复用命令行的RAG处理函数。"""
import json
import hashlib
from pathlib import Path
from .cloud_lock import ApplicationLock
from time import perf_counter

import httpx
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, field_validator
from typing import Literal

from .evaluation import EvaluationError, EvaluationStore
from .document_registry import DocumentRegistry
from .onboarding import KnowledgeSetupService
from .version_updates import VersionUpdateService
from .ingestion import IngestionError, IngestionService
from .knowledge import CollectionStore, knowledge_snapshots
from .uploads import UploadError, UploadStore, MAX_BYTES as MAX_UPLOAD_BYTES

from .rag.diagnostics import write_embedding_diagnostic, write_generation_diagnostic
from .rag.generation import ArkGenerator, GenerationError, GenerationSettings, prepare_context, save_generation_response, SYSTEM_PROMPT
from .rag.chunking import chunk_document
from .rag.embeddings import ArkEmbedder, EmbeddingError, EmbeddingSettings, INSTRUCTIONS
from .rag.loading import clean_text, load_text
from .rag.pg_store import DatabaseSettings, PGVectorStore, ROOT, StoreError, load_snapshot
from .rag.preview import DEFAULT_DOCUMENT
from .rag.retrieval import retrieve
from .rag.bm25 import BM25Service
from .rag.hybrid import retrieve_hybrid
from .rag.reranking import RerankSettings,RerankError,create_reranker

from .rag.prompts import PROMPT_VERSION
from .requirement_review import RequirementReviewService,RequirementError
from .requirement_assessment import RequirementAssessmentService

SNAPSHOT = ROOT / '.artifacts/embedding-demo.json'


class SearchInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    question: StrictStr = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=3, strict=True, ge=1, le=20)
    retrieval_mode: Literal['vector','hybrid'] = 'vector'
    candidate_k: int = Field(default=10, strict=True, ge=10, le=20)
    use_rerank: StrictBool = False
    max_rerank_requests: int = Field(default=0,strict=True,ge=0,le=1)

    @field_validator('question')
    @classmethod
    def meaningful_question(cls, value):
        if not value.strip():
            raise ValueError('请输入问题。')
        return value.strip()


class ApiFailure(Exception):
    def __init__(self, status, code, message, stage='validation', requests=0, diagnostic=None, generation_requests=0, partial_result=None,rerank_requests=0):
        self.status = status
        self.error = {'code': code, 'message': message, 'stage': stage, 'modelRequests': requests, 'generationRequests': generation_requests}
        self.error['rerankRequests']=rerank_requests
        if diagnostic:
            self.error['diagnostic'] = diagnostic
        if partial_result is not None:
            self.error['partialResult'] = partial_result


class SearchService:
    def __init__(self, transport=None, snapshot_provider=None):
        self.snapshot_provider = snapshot_provider
        self.transport = transport
        self.lock = ApplicationLock('search')

    def search(self, question, top_k, generate=False, retrieval_mode='vector', candidate_k=10,use_rerank=False,max_rerank_requests=0):
        if not self.lock.acquire(blocking=False):
            raise ApiFailure(409, 'SEARCH_BUSY', '已有请求正在执行，请等待当前请求完成。')
        embedder, generator, current, result = None, None, 'validation', None
        reranker=None
        started = perf_counter()
        trace = []

        def stage(name):
            nonlocal current
            now = perf_counter()
            if trace:
                trace[-1]['durationMs'] = round((now - trace[-1].pop('_start')) * 1000)
            current = name
            trace.append({'stage': name, '_start': now})

        try:
            stage('validation')
            rerank_settings=None
            if use_rerank:
                if retrieval_mode!='hybrid' or type(max_rerank_requests) is not int or max_rerank_requests!=1:
                    raise RerankError('重排仅支持混合模式，且须明确最多1次重排请求。')
                rerank_settings=RerankSettings.load()
                rerank_settings.validate(execute=True)  # 未配置时在问题Embedding之前拒绝。
            generation_settings = GenerationSettings.load() if generate else None
            snapshots = self.snapshot_provider() if self.snapshot_provider else [load_snapshot(SNAPSHOT)]
            if retrieval_mode not in ('vector','hybrid'):
                raise StoreError('检索模式无效。')
            if retrieval_mode == 'hybrid' and not self.snapshot_provider:
                raise StoreError('混合检索需要数据库生效目录。')
            snapshot = snapshots[0]
            settings = EmbeddingSettings.load()
            store = PGVectorStore(DatabaseSettings.load())
            if self.snapshot_provider:
                store = CollectionStore(store, snapshots)
            with httpx.Client(transport=self.transport, follow_redirects=False) as client:
                embedder = ArkEmbedder(settings, client, recorder=write_embedding_diagnostic)
                if rerank_settings is not None:reranker=create_reranker(rerank_settings,client)
                if retrieval_mode == 'hybrid':
                    result = retrieve_hybrid(snapshots,store,embedder,question,top_k,candidate_k,self.snapshot_provider,stage,reranker,max_rerank_requests)
                else:
                    result = retrieve(snapshot, store, embedder, question, top_k, on_stage=stage)
                # 只记录执行配置，不修改Prompt和检索；不得包含凭证。
                result['executionConfig'] = {'topK':top_k, 'retrieval':'exact-cosine',
                    'embedding':{'requestedModel':settings.model, 'baseUrl':settings.base_url,
                                 'dimensions':settings.dimensions, 'instructionsSha256':hashlib.sha256(INSTRUCTIONS.encode()).hexdigest()},
                    'generation':{'requestedModel':generation_settings.model, 'baseUrl':generation_settings.base_url,
                                  'maxTokens':generation_settings.max_tokens, 'reasoningEffort':'none'} if generate else None,
                    'promptVersion':PROMPT_VERSION if generate else None,
                    'systemPromptSha256':hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() if generate else None,
                    'contextBudgetChars':6000}
                if retrieval_mode == 'hybrid':
                    result['executionConfig'].update(retrieval='hybrid-rrf',hybrid=result['retrievalDetails'])
                result.setdefault('rerankRequests',0)
                result['executionConfig']['rerank']={'requested':use_rerank,'status':result.get('rerankDetails',{}).get('status','disabled'),
                    'maxRequests':max_rerank_requests if use_rerank else 0,'configuration':result.get('rerankDetails')}
                result['generationRequests'] = 0
                result['generationStatus'] = 'not_requested'
                if generate:
                    stage('context')
                    evidence = prepare_context(result['hits'])
                    references = {entry['chunkId']: entry['id'] for entry in evidence}
                    for hit in result['hits']:
                        hit['citationId'] = references.get(hit['chunkId'])
                    result['context'] = {'sources': evidence, 'charBudget': 6000,
                        'serializedChars': len(json.dumps(evidence, ensure_ascii=False))}
                    stage('generation')
                    generator = ArkGenerator(generation_settings, client,
                        recorder=write_generation_diagnostic, capture=save_generation_response)
                    answer, info = generator.generate(question, evidence)
                    result.update(answer=answer, generation=info, generationRequests=generator.requests_attempted,
                                  generationStatus='completed' if generator.requests_attempted else 'skipped')
            trace[-1]['durationMs'] = round((perf_counter() - trace[-1].pop('_start')) * 1000)
            result['trace'] = trace
            result['elapsedMs'] = round((perf_counter() - started) * 1000)
            return result
        except GenerationError as error:
            attempts = generator.requests_attempted if generator else 0
            if result is not None:
                result['trace'] = [step for step in trace if '_start' not in step]
                result['elapsedMs'] = round((perf_counter() - started) * 1000)
                result['generationRequests'] = attempts
                result['generationStatus'] = 'failed'
                result['generationFailure'] = {'message': str(error), 'diagnostic': error.diagnostic}
            raise ApiFailure(502 if attempts else 409, 'GENERATION_FAILED', str(error), current,
                embedder.requests_attempted if embedder else 0, error.diagnostic,
                generation_requests=attempts, partial_result=result,rerank_requests=reranker.requests_attempted if reranker else 0) from None
        except RerankError as error:
            attempts=reranker.requests_attempted if reranker else error.requests
            raise ApiFailure(502 if attempts else 409,'RERANK_FAILED',str(error),'rerank',
                embedder.requests_attempted if embedder else 0,error.diagnostic,
                rerank_requests=attempts) from None
        except EmbeddingError as error:
            attempts = embedder.requests_attempted if embedder else 0
            raise ApiFailure(502 if attempts else 409, 'EMBEDDING_FAILED' if attempts else 'CONFIG_MISMATCH',
                             str(error), current, attempts, error.diagnostic) from None
        except StoreError as error:
            raise ApiFailure(503 if current in ('database', 'retrieval') else 409,
                             'KNOWLEDGE_NOT_READY', str(error), current,
                             embedder.requests_attempted if embedder else 0,rerank_requests=reranker.requests_attempted if reranker else 0) from None
        except OSError:
            raise ApiFailure(503, 'LOCAL_FILE_UNAVAILABLE', '本地知识文件暂不可读，请检查原文和向量快照。',
                             current, embedder.requests_attempted if embedder else 0,rerank_requests=reranker.requests_attempted if reranker else 0) from None
        except Exception:
            raise ApiFailure(500, 'SEARCH_FAILED', '请求未完成，请检查本机服务；没有自动重试。',
                current, embedder.requests_attempted if embedder else 0,
                generation_requests=generator.requests_attempted if generator else 0,rerank_requests=reranker.requests_attempted if reranker else 0) from None
        finally:
            self.lock.release()


def same_origin(request: Request):
    origin = request.headers.get('origin')
    if origin and origin.rstrip('/') != f'{request.url.scheme}://{request.headers.get("host")}':
        raise ApiFailure(403, 'ORIGIN_REJECTED', '请从本机工作台页面发起检索。')


def get_service(request: Request):
    return request.app.state.search_service


class EvaluationRunInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    case_id: StrictStr = Field(min_length=1, max_length=40)
    top_k: int = Field(default=3, strict=True, ge=1, le=20)
    retrieval_mode: Literal['vector','hybrid'] = 'vector'
    candidate_k: int = Field(default=10, strict=True, ge=10, le=20)
    use_rerank: StrictBool = False
    max_rerank_requests: int = Field(default=0,strict=True,ge=0,le=1)


class EvaluationReviewInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    run_id: StrictStr = Field(pattern=r'^[a-f0-9]{32}$')
    verdict: Literal['pass', 'improve']
    checks: dict[str, StrictBool]
    notes: StrictStr = Field(default='', max_length=1000)


def get_evaluation_store(request: Request):
    return request.app.state.evaluation_store


class UploadPreviewInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    chunk_size: int = Field(default=400, strict=True, ge=100, le=2000)
    overlap: int = Field(default=60, strict=True, ge=0, le=500)


def get_upload_store(request: Request):
    return request.app.state.upload_store


class IngestionInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    preview_hash: StrictStr = Field(pattern=r'^[a-f0-9]{64}$')
    max_requests: int = Field(strict=True, ge=0, le=500)


class VersionUpdateInput(IngestionInput):
    document_id: StrictStr = Field(pattern=r'^[a-f0-9-]{36}$')
    expected_version_id: StrictStr = Field(pattern=r'^[a-f0-9-]{36}$')


class DocumentStatusInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_version_id: StrictStr = Field(pattern=r'^[a-f0-9-]{36}$')
    status: Literal['active', 'disabled']


class RequirementPreviewInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    text: StrictStr=Field(min_length=1,max_length=6000)
    retrieval_mode: Literal['vector','hybrid']='vector'
    top_k: int=Field(default=3,strict=True,ge=1,le=6)
    candidate_k: int=Field(default=10,strict=True,ge=10,le=20)


class RequirementRetrieveInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    plan_hash: StrictStr=Field(pattern=r'^[a-f0-9]{64}$')
    max_model_requests: int=Field(strict=True,ge=1,le=5)


class AssessmentInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    assessment_hash: StrictStr=Field(pattern=r'^[a-f0-9]{64}$')
    max_generation_requests: int=Field(strict=True,ge=0,le=1)


class AssessmentReviewInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    result_hash: StrictStr=Field(pattern=r'^[a-f0-9]{64}$')
    verdict: Literal['pass','improve']
    notes: StrictStr=Field(default='',max_length=1000)


def create_app(service=None, evaluation_store=None, upload_store=None, ingestion_service=None,requirement_service=None,assessment_service=None,setup_service=None):
    app = FastAPI(title='RAG 学习工作台', version='0.11.0', docs_url='/docs', redoc_url=None)
    app.state.search_service = service or SearchService(snapshot_provider=knowledge_snapshots)
    app.state.evaluation_store = evaluation_store or EvaluationStore(source_catalog_provider=lambda:DocumentRegistry().overview())
    app.state.upload_store = upload_store or UploadStore()
    app.state.ingestion_service = ingestion_service or IngestionService(app.state.upload_store)
    app.state.setup_service = setup_service or KnowledgeSetupService()
    def retrieve_requirement_unit(text,top_k,mode,candidate_k):
        try:
            return app.state.search_service.search(text,top_k,generate=False,retrieval_mode=mode,candidate_k=candidate_k)
        except ApiFailure as error:
            raise RequirementError(error.error['message'],error.status,error.error['modelRequests'],error.error) from None
    app.state.requirement_service=requirement_service or RequirementReviewService(
        lambda:DocumentRegistry().snapshots(),retrieve_requirement_unit)
    app.state.assessment_service=assessment_service or RequirementAssessmentService(
        app.state.requirement_service,transport=getattr(app.state.search_service,'transport',None))

    @app.exception_handler(RequirementError)
    async def requirement_failure(request,error):
        return JSONResponse({'error':{'code':'REQUIREMENT_FAILED','message':str(error),
            'modelRequests':error.requests,'generationRequests':0,'rerankRequests':0}},status_code=error.status,headers={'Cache-Control':'no-store'})

    @app.post('/api/rag/reviews/preview',dependencies=[Depends(same_origin)])
    def requirement_preview(payload:RequirementPreviewInput):
        try:
            return app.state.requirement_service.preview(payload.text,payload.retrieval_mode,payload.top_k,payload.candidate_k)
        except StoreError as error:
            raise RequirementError(str(error)) from None

    @app.get('/api/rag/reviews')
    def requirement_history():
        return JSONResponse(app.state.assessment_service.history(),headers={'Cache-Control':'no-store'})

    @app.get('/api/rag/reviews/{plan_id}')
    def requirement_record(plan_id:str):
        return app.state.assessment_service.read(plan_id)

    @app.post('/api/rag/reviews/{plan_id}/assessment/preview',dependencies=[Depends(same_origin)])
    def assessment_preview(plan_id:str):
        try:return app.state.assessment_service.preview(plan_id)
        except StoreError as error:raise RequirementError(str(error)) from None

    @app.post('/api/rag/reviews/{plan_id}/assessment',dependencies=[Depends(same_origin)])
    def assessment_execute(plan_id:str,payload:AssessmentInput):
        try:return app.state.assessment_service.execute(plan_id,payload.assessment_hash,payload.max_generation_requests)
        except StoreError as error:raise RequirementError(str(error)) from None

    @app.post('/api/rag/reviews/{plan_id}/assessment/review',dependencies=[Depends(same_origin)])
    def assessment_review(plan_id:str,payload:AssessmentReviewInput):
        return app.state.assessment_service.save_review(plan_id,payload.result_hash,payload.verdict,payload.notes)

    @app.post('/api/rag/reviews/{plan_id}/retrieve',dependencies=[Depends(same_origin)])
    def requirement_retrieve(plan_id:str,payload:RequirementRetrieveInput):
        try:
            return app.state.requirement_service.retrieve(plan_id,payload.plan_hash,payload.max_model_requests)
        except StoreError as error:
            raise RequirementError(str(error)) from None

    @app.exception_handler(IngestionError)
    async def ingestion_failure(request, error):
        details = {'code':'INGESTION_FAILED', 'message':str(error), 'modelRequests':error.requests,
                   'generationRequests':0, 'stage':'ingestion'}
        if error.diagnostic:
            details['diagnostic'] = error.diagnostic
        return JSONResponse({'error':details}, status_code=error.status, headers={'Cache-Control':'no-store'})


    @app.exception_handler(UploadError)
    async def upload_failure(request, error):
        return JSONResponse({'error': {'code':'UPLOAD_PREVIEW_ERROR', 'message':str(error),
            'modelRequests':0, 'generationRequests':0}},status_code=error.status)

    @app.exception_handler(EvaluationError)
    async def evaluation_failure(request, error):
        return JSONResponse({'error': {'code': 'EVALUATION_ERROR', 'message': str(error),
            'modelRequests': 0, 'generationRequests': 0}}, status_code=error.status)

    @app.exception_handler(ApiFailure)
    async def api_failure(request, error):
        return JSONResponse({'error': error.error}, status_code=error.status,
                            headers={'Cache-Control': 'no-store'})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        return JSONResponse({'error': {'code': 'INVALID_INPUT',
            'message': '请上传有效的MD/TXT文件，并检查块长度与重叠参数。' if '/uploads' in request.url.path else '核对参数不正确，请检查题目和核对选项。' if '/evaluation/' in request.url.path else '请输入1–2000个字符的问题，Top-K须为1–20的整数。',
            'stage': 'validation', 'modelRequests': 0, 'generationRequests': 0}}, status_code=422)

    @app.get('/api/rag/documents')
    def registered_documents():
        try:
            return DocumentRegistry().overview()
        except StoreError as error:
            raise ApiFailure(503,'REGISTRY_UNAVAILABLE',str(error),stage='database') from None

    @app.post('/api/rag/documents/{document_id}/status', dependencies=[Depends(same_origin)])
    def document_status(document_id: str, payload: DocumentStatusInput):
        try:
            return DocumentRegistry().set_status(document_id, payload.expected_version_id, payload.status)
        except StoreError as error:
            raise ApiFailure(409,'DOCUMENT_STATUS_FAILED',str(error),stage='database') from None

    @app.get('/api/rag/setup')
    def setup_status():
        return JSONResponse(app.state.setup_service.status(), headers={'Cache-Control': 'no-store'})

    @app.get('/api/rag/status')
    def status():
        try:
            # 传入测试服务时沿用其单快照配置；正式工作台查询已入库目录。
            snapshots = knowledge_snapshots() if app.state.search_service.snapshot_provider else [load_snapshot(SNAPSHOT)]
            snapshot = snapshots[0]
            CollectionStore(PGVectorStore(DatabaseSettings.load()), snapshots).check_ready(snapshot)
            return {'ready': True, 'source': '、'.join(Path(item.data['source']).name for item in snapshots),
                    'documentCount':len(snapshots),
                    'documents':[{'datasetId':item.dataset_id, 'name':Path(item.data['source']).name,
                                  'source':item.data['source'], 'chunkCount':len(item.manifest['chunks']),
                                  **{k:item.data[k] for k in ('documentId','versionId','versionNumber') if k in item.data}} for item in snapshots],
                    'chunkCount': sum(len(item.manifest['chunks']) for item in snapshots), 'dimensions': snapshot.data['dimensions'],
                    'model': snapshot.data['actualModel'], 'store': 'PostgreSQL + pgvector',
                    'datasetId': snapshot.dataset_id,'retrievalUsesRegistry':True}
        except StoreError as error:
            return JSONResponse({'ready': False, 'message': str(error)}, status_code=503)
        except OSError:
            return JSONResponse({'ready': False, 'message': '无法读取本地知识配置。'}, status_code=503)

    @app.get('/api/rag/document')
    def document(source: str | None = None):
        try:
            if source is not None:
                # 来源必须来自已入库目录，不接受任意本机路径。
                snapshot=next((item for item in DocumentRegistry().snapshots(active_only=False) if item.data['source']==source),None)
                if snapshot is None:
                    raise ApiFailure(404, 'DOCUMENT_NOT_FOUND', '未找到这个已入库文档。')
                loaded = load_text(snapshot.data['source'])
                if loaded.file_hash != snapshot.data['fileHash']:
                    raise ApiFailure(409,'SOURCE_CHANGED','原文与该入库版本不一致，请保留旧原文并按版本更新流程处理。')
                chunks = snapshot.data['chunks']
            elif app.state.search_service.snapshot_provider:
                snapshot=knowledge_snapshots()[0]
                loaded=load_text(snapshot.data['source'])
                if loaded.file_hash!=snapshot.data['fileHash']:
                    raise ApiFailure(409,'SOURCE_CHANGED','原文与登记版本不一致。')
                chunks=snapshot.data['chunks']
            else:
                loaded = load_text(DEFAULT_DOCUMENT)
                chunks = [chunk.to_dict() for chunk in chunk_document(clean_text(loaded))]
            return {'source': loaded.source, 'name': Path(loaded.source).name, 'text': loaded.text, 'chunks':chunks}
        except (ValueError, OSError):
            raise ApiFailure(503, 'DOCUMENT_UNAVAILABLE', '原始文档暂不可读，请检查本机知识文件。') from None

    @app.get('/api/rag/rerank/status')
    def rerank_status():
        try:
            settings=RerankSettings.load()
            configured=settings.enabled and bool(settings.api_key)
            name=f'{settings.provider_label} · {settings.model}'
            message=(f'{name}：已配置，可在混合检索中按需启用；刷新配置不调用模型。' if configured else
                     f'{name}：服务端重排已关闭。' if not settings.enabled else
                     f'{name}：未配置{settings.key_name}，请在服务端本机.env填写。')
            return JSONResponse({'configurationReady':configured,'defaultSelected':False,'model':settings.model,
                'provider':settings.provider,'providerLabel':settings.provider_label,
                'enabled':settings.enabled,'keyConfigured':bool(settings.api_key),'message':message,
                'modelRequests':0,'rerankRequests':0,'generationRequests':0},headers={'Cache-Control':'no-store'})
        except RerankError:
            return JSONResponse({'configurationReady':False,'defaultSelected':False,'message':'重排配置无效，保持关闭。',
                    'modelRequests':0,'rerankRequests':0,'generationRequests':0},headers={'Cache-Control':'no-store'})

    @app.post('/api/rag/bm25/search', dependencies=[Depends(same_origin)])
    def bm25_search(payload: SearchInput):
        if payload.use_rerank:raise ApiFailure(422,'INVALID_INPUT','独立BM25实验不支持重排。')
        try:
            return BM25Service().search(payload.question,payload.top_k)
        except StoreError as error:
            raise ApiFailure(409,'BM25_UNAVAILABLE',str(error),stage='retrieval') from None

    @app.post('/api/rag/search', dependencies=[Depends(same_origin)])
    def search(payload: SearchInput, service=Depends(get_service)):
        if payload.use_rerank:
            return service.search(payload.question,payload.top_k,retrieval_mode=payload.retrieval_mode,candidate_k=payload.candidate_k,
                                  use_rerank=True,max_rerank_requests=payload.max_rerank_requests)
        if payload.retrieval_mode == 'hybrid':
            return service.search(payload.question,payload.top_k,retrieval_mode='hybrid',candidate_k=payload.candidate_k)
        return service.search(payload.question, payload.top_k)

    @app.post('/api/rag/ask', dependencies=[Depends(same_origin)])
    def ask(payload: SearchInput, service=Depends(get_service)):
        if payload.use_rerank:
            return service.search(payload.question,payload.top_k,generate=True,retrieval_mode=payload.retrieval_mode,candidate_k=payload.candidate_k,
                                  use_rerank=True,max_rerank_requests=payload.max_rerank_requests)
        if payload.retrieval_mode == 'hybrid':
            return service.search(payload.question,payload.top_k,generate=True,retrieval_mode='hybrid',candidate_k=payload.candidate_k)
        return service.search(payload.question, payload.top_k, generate=True)

    @app.get('/api/rag/evaluation/cases')
    def evaluation_cases(store=Depends(get_evaluation_store)):
        return store.overview()

    @app.post('/api/rag/evaluation/run', dependencies=[Depends(same_origin)])
    def evaluation_run(payload: EvaluationRunInput, store=Depends(get_evaluation_store), service=Depends(get_service)):
        catalog, case = store.case(payload.case_id)
        try:
            # 预期要点只用于人工核对，不进入检索或生成请求。
            if payload.use_rerank:
                result=service.search(case['question'],payload.top_k,generate=True,retrieval_mode=payload.retrieval_mode,candidate_k=payload.candidate_k,
                                      use_rerank=True,max_rerank_requests=payload.max_rerank_requests)
            elif payload.retrieval_mode == 'hybrid':
                result=service.search(case['question'],payload.top_k,generate=True,retrieval_mode='hybrid',candidate_k=payload.candidate_k)
            else:
                result = service.search(case['question'], payload.top_k, generate=True)
        except ApiFailure as failure:
            try:
                record = store.save_run(catalog, case, result=failure.error.get('partialResult'), error=failure.error)
                failure.error['evaluation'] = store.metadata(record)
            except EvaluationError as error:
                failure.error['evaluation'] = {'caseId': case['id'], 'saveError': str(error)}
            raise
        try:
            result['evaluation'] = store.metadata(store.save_run(catalog, case, result=result))
        except EvaluationError as error:
            result['evaluation'] = {'caseId': case['id'], 'saveError': str(error)}
        return result

    @app.get('/api/rag/evaluation/baseline/{case_id}')
    def evaluation_baseline(case_id: str, store=Depends(get_evaluation_store)):
        return {'runId':store.baseline_id(case_id)}

    @app.get('/api/rag/evaluation/runs/{run_id}')
    def evaluation_record(run_id: str, store=Depends(get_evaluation_store)):
        record = store.read(run_id)
        metadata = store.metadata(record)
        if record['status'] == 'completed':
            result = record['result']
            result['evaluation'] = metadata
            return result
        error = record['error'] or {'message': '该次调用未完成。'}
        error['evaluation'] = metadata
        if record['result']:
            error['partialResult'] = record['result']
            error['partialResult']['evaluation'] = metadata
        return {'error': error}

    @app.post('/api/rag/evaluation/reviews', dependencies=[Depends(same_origin)])
    def evaluation_review(payload: EvaluationReviewInput, store=Depends(get_evaluation_store)):
        return {'review': store.save_review(payload.run_id, payload.verdict, payload.checks, payload.notes)}

    def upload_result(preview):
        # 预览依然可离线使用；入库状态另查本地记录，不连接数据库或请求模型。
        try:
            state = app.state.ingestion_service.status(preview['uploadId'])
            preview.update(status=state['status'], indexed=state['indexed'])
        except (IngestionError, StoreError, EmbeddingError, OSError):
            preview['ingestionStatusUnavailable'] = True
        return preview

    @app.get('/api/rag/uploads')
    def upload_drafts(store=Depends(get_upload_store)):
        return store.list()

    @app.post('/api/rag/uploads/preview', dependencies=[Depends(same_origin)])
    def upload_preview(file: UploadFile = File(...), chunk_size: int = Form(400, ge=100, le=2000),
                       overlap: int = Form(60, ge=0, le=500), store=Depends(get_upload_store)):
        try:
            return upload_result(store.create(file.filename, file.file.read(MAX_UPLOAD_BYTES + 1), chunk_size, overlap))
        finally:
            file.file.close()

    @app.get('/api/rag/uploads/{upload_id}')
    def upload_draft(upload_id: str, store=Depends(get_upload_store)):
        return upload_result(store.read(upload_id))

    @app.post('/api/rag/uploads/{upload_id}/preview', dependencies=[Depends(same_origin)])
    def repreview_upload(upload_id: str, payload: UploadPreviewInput, store=Depends(get_upload_store)):
        return upload_result(store.read(upload_id, payload.chunk_size, payload.overlap))

    @app.get('/api/rag/uploads/{upload_id}/update-plan')
    def version_update_plan(upload_id: str,document_id: str,expected_version_id: str):
        try:
            return VersionUpdateService(app.state.ingestion_service,document_id,expected_version_id).status(upload_id)
        except StoreError as error:
            raise IngestionError(str(error),409) from None

    @app.post('/api/rag/uploads/{upload_id}/publish-version',dependencies=[Depends(same_origin)])
    def publish_upload_version(upload_id: str,payload: VersionUpdateInput):
        return VersionUpdateService(app.state.ingestion_service,payload.document_id,payload.expected_version_id).ingest(
            upload_id,payload.preview_hash,payload.max_requests)

    @app.get('/api/rag/uploads/{upload_id}/ingestion')
    def ingestion_status(upload_id: str):
        try:
            return app.state.ingestion_service.status(upload_id)
        except (StoreError, EmbeddingError) as error:
            raise IngestionError(str(error), 503) from None

    @app.post('/api/rag/uploads/{upload_id}/ingest', dependencies=[Depends(same_origin)])
    def ingest_upload(upload_id: str, payload: IngestionInput):
        return app.state.ingestion_service.ingest(upload_id, payload.preview_hash, payload.max_requests)

    @app.get('/', include_in_schema=False)
    def index():
        # One browser entry. The backend serves APIs, not a second React build.
        return RedirectResponse('http://127.0.0.1:5173/',status_code=307,headers={'Cache-Control':'no-store'})
    return app


app = create_app()
