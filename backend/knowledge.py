"""本机已入库文档目录；所有文档只编码一次问题向量，再合并全库Top-K。"""
import json
from dataclasses import dataclass
from pathlib import Path

from .rag.pg_store import ROOT, StoreError, load_snapshot


def legacy_knowledge_snapshots(baseline=None, directory=None):
    snapshots = [load_snapshot(baseline or ROOT/'.artifacts/embedding-demo.json')]
    for path in Path(directory or ROOT/'.artifacts/ingestion').glob('*/state.json'):
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise StoreError('新文档入库目录暂不可读，请检查本地记录。') from None
        if state.get('status') == 'indexed':
            snapshot = load_snapshot(path.parent/'snapshot.json')
            if state.get('datasetId') != snapshot.dataset_id:
                raise StoreError('新文档入库记录与快照不一致，请检查本地记录。')
            snapshots.append(snapshot)
    expected = snapshots[0].data
    for snapshot in snapshots[1:]:
        if any(snapshot.data[k] != expected[k] for k in ('actualModel','requestedModel','baseUrl','dimensions','instructions')):
            raise StoreError('知识库包含不同Embedding配置，已停止混合检索。')
    return snapshots


def knowledge_snapshots(baseline=None, directory=None):
    # 显式参数仅供旧实验/迁移；正式工作台不在数据库故障时偷偷回退快照。
    if baseline is not None or directory is not None:
        return legacy_knowledge_snapshots(baseline,directory)
    from .document_registry import DocumentRegistry
    snapshots=DocumentRegistry().snapshots()
    if not snapshots:
        raise StoreError('没有生效的已登记文档，请先登记或恢复文档。')
    expected=snapshots[0].data
    if any(any(s.data[k]!=expected[k] for k in ('actualModel','requestedModel','baseUrl','dimensions','instructions')) for s in snapshots[1:]):
        raise StoreError('生效文档的Embedding配置不一致，未调用模型。')
    return snapshots


@dataclass
class CollectionStore:
    store: object
    snapshots: list

    def check_ready(self, ignored):
        for snapshot in self.snapshots:
            self.store.check_ready(snapshot)

    def query_vector(self, snapshot, question, vector, model, top_k):
        results = [self.store.query_vector(item, question, vector, model, top_k) for item in self.snapshots]
        hits = []
        for item in results:
            snapshot_by_id={s.dataset_id:s for s in self.snapshots}
            identity=snapshot_by_id[item['datasetId']].data
            hits.extend({**hit,'datasetId':item['datasetId'],'metadata':{**hit.get('metadata',{}),
                **{k:identity[k] for k in ('documentId','versionId','versionNumber') if k in identity}}} for hit in item['hits'])
        hits.sort(key=lambda hit:(hit['distance'],hit['datasetId'],hit['chunkId']))
        return {'datasetId':snapshot.dataset_id, 'datasetIds':[item.dataset_id for item in self.snapshots],
                'query':question, 'hits':hits[:top_k], 'modelRequests':0}
