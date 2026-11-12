"""第十课：确认过的草稿逐块编码、断点复用、事务入库；单进程本机服务。"""
import hashlib
import json
import os
from pathlib import Path
from .cloud_lock import ApplicationLock
from .storage import artifact_path, exists, read_text, write_json
from datetime import datetime, timezone
from uuid import uuid4

import httpx

from .document_registry import DocumentRegistry
from .onboarding import KnowledgeSetupService
from .uploads import UploadError
from .rag.diagnostics import write_embedding_diagnostic
from .rag.embeddings import ArkEmbedder, EmbeddingError, EmbeddingSettings, INSTRUCTIONS, validate_vector
from .rag.pg_store import DatabaseSettings, PGVectorStore, ROOT, StoreError, load_snapshot


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def preview_hash(preview):
    return fingerprint({key: preview[key] for key in ('fileHash', 'cleanedHash', 'chunkerVersion',
                        'chunkSize', 'overlap', 'chunks')})


def atomic_json(path, value):
    write_json(path, value)


class IngestionError(ValueError):
    def __init__(self, message, status=409, requests=0, diagnostic=None):
        super().__init__(message)
        self.status, self.requests, self.diagnostic = status, requests, diagnostic


class IngestionService:
    # 本机Uvicorn单进程；所有实例共享互斥锁，状态查询不占锁。
    lock = ApplicationLock('ingestion')
    active_key = None

    def __init__(self, uploads, directory=None, baseline=None, transport=None, settings_loader=None, store_factory=None, registry=None):
        self.uploads = uploads
        self.directory = Path(directory or artifact_path('ingestion'))
        self.baseline = Path(baseline or artifact_path('embedding-demo.json'))
        self.transport = transport
        self.settings_loader = settings_loader or EmbeddingSettings.load
        self.store_factory = store_factory or (lambda: PGVectorStore(DatabaseSettings.load()))
        self.registry = registry if registry is not None else (DocumentRegistry(self.store_factory()) if baseline is None else None)

    def _plan(self, upload_id, allow_empty_preview=False):
        preview = self.uploads.read(upload_id)
        if self.registry is not None:
            profiles=self.registry.snapshots(active_only=False)
            if not profiles:
                setup = KnowledgeSetupService(self.registry.store).status()
                if setup['state'] != 'empty':
                    raise IngestionError(setup['message'], 503)
                baseline = None
            else:
                baseline=profiles[0]
        else:
            baseline = load_snapshot(self.baseline)
        settings = self.settings_loader()
        settings.validate()
        if baseline is None:
            if settings.dimensions != 1024:
                raise IngestionError('当前数据库为vector(1024)，请先核对服务端Embedding维度配置。')
            return preview, None, settings, None
        expected = baseline.data
        if any((settings.model != expected['requestedModel'], settings.base_url != expected['baseUrl'],
                settings.dimensions != expected['dimensions'], INSTRUCTIONS != expected['instructions'])):
            raise IngestionError('当前Embedding配置与现有知识库不一致，请先核对模型、维度和指令。')
        key = fingerprint({**{k: preview[k] for k in ('fileHash','cleanedHash','chunkerVersion','chunkSize','overlap')},
                           **{k: expected[k] for k in ('requestedModel','actualModel','baseUrl','dimensions','instructions')}})
        return preview, baseline, settings, key

    def _state(self, key):
        path = self.directory / key / 'state.json'
        if not exists(path):
            return {}
        try:
            return json.loads(read_text(path))
        except (OSError, ValueError):
            raise IngestionError('入库进度文件暂不可读，已停止，避免重复编码。', 503) from None

    def _cached(self, folder, index, text, expected_model):
        path = folder / f'chunk-{index}.json'
        if not exists(path):
            return None
        try:
            data = json.loads(read_text(path))
            if data['textHash'] != fingerprint(text) or data['model'] != expected_model:
                raise ValueError()
            validate_vector(data['vector'], 1024)
            return data
        except (OSError, ValueError, KeyError, TypeError):
            raise IngestionError('已保存的向量缓存校验失败，已停止，未重新编码。', 409) from None

    def status(self, upload_id):
        preview, baseline, settings, key = self._plan(upload_id, allow_empty_preview=True)
        from .first_ingestion import FirstIngestion
        first = FirstIngestion(self, preview, settings)
        if baseline is None or (getattr(self.registry, 'store', None) is not None and first.has_record()):
            return first.status(baseline)
        folder = self.directory / key
        registered=self.registry.find_registered(preview,baseline.data) if self.registry is not None else None
        if registered is not None:
            return {'uploadId':upload_id,'previewHash':preview_hash(preview),'status':'indexed','indexed':True,
                'chunkCount':preview['chunkCount'],'completedChunks':preview['chunkCount'],'remainingRequests':0,
                'isActive':registered.data.get('isActive',True),'datasetId':registered.dataset_id,'model':registered.data['actualModel'],'dimensions':settings.dimensions,
                'lastError':None,'modelRequests':0,'generationRequests':0,'stateAuthority':'database'}
        state = self._state(key)
        cached = sum(self._cached(folder, i, ' > '.join(c['heading_path'])+'\n\n'+c['text'], baseline.data['actualModel']) is not None
                     for i, c in enumerate(preview['chunks']))
        status = state.get('status', 'preview_only')
        if status == 'processing' and IngestionService.active_key != key and not self.lock.locked():
            status = 'interrupted'
        indexed = status == 'indexed' and self.registry is None
        if status == 'indexed' and not indexed:
            status = 'registration_pending'
        return {'uploadId':upload_id, 'previewHash':preview_hash(preview), 'status':status, 'indexed':indexed,
                'chunkCount':preview['chunkCount'], 'completedChunks':cached,
                'remainingRequests':0 if indexed else preview['chunkCount']-cached,
                'datasetId':state.get('datasetId'), 'model':baseline.data['actualModel'],
                'dimensions':settings.dimensions, 'lastError':state.get('lastError'),
                'lastAttemptRequests':state.get('lastAttemptRequests',0), 'modelRequests':0, 'generationRequests':0}

    def ingest(self, upload_id, confirmed_hash, max_requests):
        if not self.lock.acquire(blocking=False):
            raise IngestionError('已有文档正在入库，请等当前处理完成。')
        embedder, state, folder = None, None, None
        try:
            preview, baseline, settings, key = self._plan(upload_id)
            from .first_ingestion import FirstIngestion
            first = FirstIngestion(self, preview, settings)
            if baseline is None or (getattr(self.registry, 'store', None) is not None
                    and (first.has_record() or confirmed_hash == first.confirmation())):
                return first.ingest(confirmed_hash, max_requests, baseline)
            if confirmed_hash != preview_hash(preview):
                raise IngestionError('分块预览已变化，请重新查看并确认当前分块。')
            if type(max_requests) is not int or not 0 <= max_requests <= 500:
                raise IngestionError('本次Embedding请求上限须为0–500的整数。')
            folder = self.directory / key
            store = self.store_factory()
            known=self.registry.find_registered(preview,baseline.data) if self.registry is not None else None
            if known is not None:
                store.check_ready(known)
                return {**self.status(upload_id),'modelRequests':0,'reused':True}
            state = self._state(key)
            # 先检查数据库、原知识库和维度，再发生任何付费调用。
            store.check_ready(baseline)
            snapshot_path = folder / 'snapshot.json'
            if state.get('status') == 'indexed':
                snapshot = load_snapshot(snapshot_path)
                store.check_ready(snapshot)
                if self.registry is not None:
                    self.registry.backfill([snapshot])
                return {**self.status(upload_id), 'modelRequests':0, 'reused':True}
            vectors = [self._cached(folder, i, ' > '.join(c['heading_path'])+'\n\n'+c['text'], baseline.data['actualModel'])
                       for i, c in enumerate(preview['chunks'])]
            if sum(v is None for v in vectors) > max_requests:
                raise IngestionError('剩余编码块数超过本次请求上限，请先核对入库计划。')
            IngestionService.active_key = key
            state = {'status':'processing', 'uploadId':upload_id, 'startedAt':datetime.now(timezone.utc).isoformat(),
                     'completedChunks':sum(v is not None for v in vectors), 'lastAttemptRequests':0}
            atomic_json(folder/'state.json', state)
            with httpx.Client(transport=self.transport, follow_redirects=False) as client:
                if any(v is None for v in vectors):
                    embedder = ArkEmbedder(settings, client, recorder=write_embedding_diagnostic)
                for i, chunk in enumerate(preview['chunks']):
                    if vectors[i] is not None:
                        continue
                    text = ' > '.join(chunk['heading_path'])+'\n\n'+chunk['text']
                    result = embedder.embed(text)
                    if result.model != baseline.data['actualModel']:
                        raise EmbeddingError('返回的实际模型版本与现有知识库不一致，已停止，未写入数据库。')
                    vectors[i] = {'textHash':fingerprint(text), 'model':result.model,
                                  'vector':result.vector, 'totalTokens':result.total_tokens}
                    atomic_json(folder/f'chunk-{i}.json', vectors[i])
                    state.update(completedChunks=sum(v is not None for v in vectors), lastAttemptRequests=embedder.requests_attempted)
                    atomic_json(folder/'state.json', state)
            # 编码期间若其他页面调整参数或磁盘原文改变，不能把旧确认冒充新确认。
            if preview_hash(self.uploads.read(upload_id)) != confirmed_hash:
                raise IngestionError('编码期间草稿发生变化；成功向量已缓存，请重新确认分块后再入库。')
            # 相同内容与参数的再次上传复用同一快照和来源，不重复添加数据库记录。
            if not exists(snapshot_path):
                artifact = {k:baseline.data[k] for k in ('requestedModel','actualModel','baseUrl','dimensions','instructions')}
                artifact.update(kind='document-ingestion-v1', source=preview['source'], fileHash=preview['fileHash'],
                    cleanedHash=preview['cleanedHash'], chunkSize=preview['chunkSize'], overlap=preview['overlap'],
                    chunkerVersion=preview['chunkerVersion'],
                    chunks=[{**chunk, 'embeddingText':' > '.join(chunk['heading_path'])+'\n\n'+chunk['text'],
                             'vector':vectors[i]['vector']} for i,chunk in enumerate(preview['chunks'])])
                atomic_json(snapshot_path, artifact)
            snapshot = load_snapshot(snapshot_path)
            result = store.import_snapshot(snapshot)  # manifest和全部块在同一数据库事务内提交。
            if self.registry is not None:
                self.registry.backfill([snapshot])
            state.update(status='indexed', datasetId=result['datasetId'], lastError=None,
                         lastAttemptRequests=embedder.requests_attempted if embedder else 0, completedAt=datetime.now(timezone.utc).isoformat())
            atomic_json(folder/'state.json', state)
            return {**self.status(upload_id), 'modelRequests':embedder.requests_attempted if embedder else 0, 'reused':False}
        except (EmbeddingError, StoreError, UploadError, IngestionError, OSError) as error:
            attempts = embedder.requests_attempted if embedder else getattr(error, 'requests', 0)
            message = str(error) if not isinstance(error, OSError) else '本机入库文件未能保存；请检查磁盘权限和剩余空间。'
            if state and folder and state.get('status') == 'processing':
                state.update(status='failed', lastError=message, lastAttemptRequests=attempts)
                try:
                    atomic_json(folder/'state.json', state)
                except OSError:
                    pass
            raise IngestionError(message, getattr(error,'status',502 if attempts else 503), attempts,
                                 getattr(error,'diagnostic',None)) from None
        finally:
            IngestionService.active_key = None
            self.lock.release()
