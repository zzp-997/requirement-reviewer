from .storage import exists, read_text
"""First knowledge document: discover actual model once, cache, then publish atomically."""
from datetime import datetime, timezone
import json

import httpx

from .ingestion import IngestionError, IngestionService, atomic_json, fingerprint, preview_hash
from .rag.diagnostics import write_embedding_diagnostic
from .rag.embeddings import ArkEmbedder, EmbeddingError, INSTRUCTIONS
from .rag.pg_store import StoreError, load_snapshot
from .uploads import UploadError


class FirstIngestion:
    def __init__(self, service, preview, settings):
        self.service, self.preview, self.settings = service, preview, settings
        self.requested = {'requestedModel': settings.model, 'baseUrl': settings.base_url,
                          'dimensions': settings.dimensions, 'instructions': INSTRUCTIONS}
        self.key = 'first-' + fingerprint({**self.requested, **{k: preview[k] for k in
            ('fileHash', 'cleanedHash', 'chunkerVersion', 'chunkSize', 'overlap')}})
        self.folder = service.directory / self.key

    def has_record(self):
        return exists(self.folder)

    def confirmation(self):
        return fingerprint({'kind': 'first-document-v1', 'previewHash': preview_hash(self.preview),
                            'embedding': self.requested})

    def profile(self):
        path = self.folder / 'profile.json'
        if not exists(path):
            return None
        try:
            value = json.loads(read_text(path))
            if (not isinstance(value, dict) or set(value) != set(self.requested) | {'actualModel'}
                    or any(value.get(k) != v for k, v in self.requested.items())
                    or not isinstance(value.get('actualModel'), str) or not value['actualModel'].strip()):
                raise ValueError()
            return value
        except (OSError, ValueError, TypeError):
            raise IngestionError('首份文档的实际模型缓存不可读或配置不一致，已停止，未重新编码。') from None

    @staticmethod
    def text(chunk):
        return ' > '.join(chunk['heading_path']) + '\n\n' + chunk['text']

    def vectors(self, profile):
        return [self.service._cached(self.folder, i, self.text(chunk),
                    profile['actualModel'] if profile else None)
                for i, chunk in enumerate(self.preview['chunks'])]

    def known(self, baseline):
        return self.service.registry.find_registered(self.preview, baseline.data) if baseline is not None else None

    def status(self, baseline=None):
        known = self.known(baseline)
        common = {'uploadId': self.preview['uploadId'], 'previewHash': self.confirmation(),
            'isFirstDocument': True, 'chunkCount': self.preview['chunkCount'],
            **self.requested, 'configurationReady': bool(self.settings.api_key),
            'modelRequests': 0, 'generationRequests': 0, 'rerankRequests': 0}
        if known is not None:
            return {**common, 'status': 'indexed', 'indexed': True, 'executionAvailable': True,
                'completedChunks': self.preview['chunkCount'], 'remainingRequests': 0,
                'datasetId': known.dataset_id, 'model': known.data['actualModel'],
                'actualModel': known.data['actualModel'], 'isActive': known.data.get('isActive', True),
                'lastError': None, 'stateAuthority': 'database'}
        profile = self.profile()
        cached = sum(v is not None for v in self.vectors(profile))
        state = self.service._state(self.key)
        status = state.get('status', 'first_document_plan')
        interrupted = status == 'processing' and IngestionService.active_key != self.key and not self.service.lock.locked()
        if interrupted:
            status = 'interrupted'
        elif status == 'indexed':
            status = 'registration_pending'
        actual = profile['actualModel'] if profile else None
        compatible = baseline is None or profile is None or all(
            baseline.data[k] == v for k, v in profile.items())
        available = compatible and (bool(self.settings.api_key) or cached == self.preview['chunkCount'])
        reason = None if available else ('缓存实际模型与已有知识库不一致，未重新编码。' if not compatible
            else '请先在服务端本机.env配置模型凭证，再重新读取计划。')
        return {**common, 'status': status, 'indexed': False, 'executionAvailable': available,
            'executionBlockedReason': reason, 'completedChunks': cached,
            'remainingRequests': self.preview['chunkCount'] - cached, 'datasetId': None,
            'model': actual or self.settings.model, 'actualModel': actual,
            'lastError': state.get('lastError'), 'lastAttemptRequests': state.get('lastAttemptRequests', 0),
            'requestCountUncertain': interrupted,
            'stateAuthority': 'local_cache'}

    def ingest(self, confirmed_hash, max_requests, baseline=None):
        embedder, state = None, None
        try:
            if confirmed_hash != self.confirmation():
                raise IngestionError('首份文档的分块或模型配置已变化，请重新读取计划并确认。')
            if type(max_requests) is not int or not 0 <= max_requests <= 500:
                raise IngestionError('本次Embedding请求上限须为0–500的整数。')
            known = self.known(baseline)
            if known is not None:
                self.service.store_factory().check_ready(known)
                return {**self.status(baseline), 'modelRequests': 0, 'reused': True}
            profile = self.profile()
            if baseline is not None and profile is not None and any(baseline.data[k] != v for k, v in profile.items()):
                raise IngestionError('首份缓存的实际模型与已有知识库不一致，请重新核对计划；未重新编码。')
            vectors = self.vectors(profile)
            missing = sum(v is None for v in vectors)
            if missing > max_requests:
                raise IngestionError('剩余编码块数超过本次请求上限，请先核对入库计划。')
            if missing and not self.settings.api_key:
                raise IngestionError('请在服务端本机.env配置ARK_API_KEY。', 503)
            IngestionService.active_key = self.key
            state = {'status': 'processing', 'uploadId': self.preview['uploadId'],
                     'startedAt': datetime.now(timezone.utc).isoformat(),
                     'completedChunks': len(vectors) - missing, 'lastAttemptRequests': 0}
            atomic_json(self.folder / 'state.json', state)
            if missing:
                with httpx.Client(transport=self.service.transport, follow_redirects=False) as client:
                    embedder = ArkEmbedder(self.settings, client, recorder=write_embedding_diagnostic)
                    for i, chunk in enumerate(self.preview['chunks']):
                        if vectors[i] is not None:
                            continue
                        result = embedder.embed(self.text(chunk))
                        if profile is None:
                            if baseline is not None and result.model != baseline.data['actualModel']:
                                raise EmbeddingError('返回的实际模型与已建立知识库不一致，已停止，未发布。')
                            profile = {**self.requested, 'actualModel': result.model}
                            # Persist the real response identity before any vector can be reused.
                            atomic_json(self.folder / 'profile.json', profile)
                        if result.model != profile['actualModel']:
                            raise EmbeddingError('实际模型版本在首份编码期间发生变化，已停止，成功向量保留，未发布。')
                        vectors[i] = {'textHash': fingerprint(self.text(chunk)), 'model': result.model,
                                      'vector': result.vector, 'totalTokens': result.total_tokens}
                        atomic_json(self.folder / f'chunk-{i}.json', vectors[i])
                        state.update(completedChunks=sum(v is not None for v in vectors),
                                     lastAttemptRequests=embedder.requests_attempted)
                        atomic_json(self.folder / 'state.json', state)
            if preview_hash(self.service.uploads.read(self.preview['uploadId'])) != preview_hash(self.preview):
                raise IngestionError('编码期间草稿发生变化，成功向量已缓存，请重新预览后确认。')
            path = self.folder / 'snapshot.json'
            if not exists(path):
                artifact = {**profile, 'kind': 'document-ingestion-v1', **{k: self.preview[k] for k in
                    ('source', 'fileHash', 'cleanedHash', 'chunkSize', 'overlap', 'chunkerVersion')},
                    'chunks': [{**c, 'embeddingText': self.text(c), 'vector': vectors[i]['vector']}
                               for i, c in enumerate(self.preview['chunks'])]}
                atomic_json(path, artifact)
            snapshot = load_snapshot(path)
            # Snapshot, cache and this confirmation must all describe the same document/profile.
            if (any(snapshot.data[k] != v for k, v in profile.items())
                    or any(snapshot.data[k] != self.preview[k] for k in ('fileHash', 'cleanedHash', 'chunkSize', 'overlap', 'chunkerVersion'))
                    or len(snapshot.data['chunks']) != len(vectors)
                    or any(c['embeddingText'] != self.text(self.preview['chunks'][i])
                           or list(c['vector']) != list(vectors[i]['vector'])
                           for i, c in enumerate(snapshot.data['chunks']))):
                raise IngestionError('首份快照与当前计划不一致，已停止，未发布。')
            result = self.service.registry.publish_ingestion(snapshot, require_empty=baseline is None)
            state.update(status='indexed', datasetId=result['datasetId'], lastError=None,
                lastAttemptRequests=embedder.requests_attempted if embedder else 0,
                completedAt=datetime.now(timezone.utc).isoformat())
            atomic_json(self.folder / 'state.json', state)
            published = next(s for s in self.service.registry.snapshots(active_only=False)
                             if s.dataset_id == snapshot.dataset_id)
            return {**self.status(published), 'modelRequests': embedder.requests_attempted if embedder else 0,
                    'reused': result['reused']}
        except (EmbeddingError, StoreError, UploadError, IngestionError, OSError) as error:
            attempts = embedder.requests_attempted if embedder else 0
            message = str(error) if not isinstance(error, OSError) else '本机首份入库缓存未能保存，请检查磁盘权限和空间。'
            if state:
                state.update(status='failed', lastError=message, lastAttemptRequests=attempts)
                try:
                    atomic_json(self.folder / 'state.json', state)
                except OSError:
                    pass
            raise IngestionError(message, getattr(error, 'status', 502 if attempts else 503), attempts,
                                 getattr(error, 'diagnostic', None)) from None
