"""P17-A: read-only storage discovery; never initializes storage or invokes a model."""
from contextlib import contextmanager

from .document_registry import DocumentRegistry
from .rag.pg_store import DatabaseSettings, PGVectorStore, StoreError

TABLES = ('documents', 'document_versions', 'active_document_versions', 'embedding_sets', 'document_chunks')


class KnowledgeSetupService:
    def __init__(self, store=None):
        self.store = store

    def status(self):
        connected = False
        counts = {}

        def result(state, message, **extra):
            return {'state': state, 'ready': state == 'ready', 'message': message,
                    'documentCount': counts.get('documents', 0),
                    'versionCount': counts.get('document_versions', 0),
                    'activeDocumentCount': 0, 'modelRequests': 0,
                    'generationRequests': 0, 'rerankRequests': 0, **extra}

        try:
            store = self.store or PGVectorStore(DatabaseSettings.load())
            with store.connection() as connection:
                connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                connected = True
                missing = [table for table in TABLES if connection.execute(
                    'SELECT to_regclass(%s)', (f'rag_learning.{table}',)).fetchone()[0] is None]
                if missing:
                    return result('storage_uninitialized', '数据库已连接，知识库表尚未就绪。请先完成本机存储初始化。')
                vector_type = connection.execute("""SELECT format_type(atttypid, atttypmod)
                    FROM pg_attribute WHERE attrelid = 'rag_learning.document_chunks'::regclass
                    AND attname = 'embedding' AND NOT attisdropped""").fetchone()
                if not vector_type or vector_type[0] != 'vector(1024)':
                    return result('attention', '存储向量结构与当前1024维配置不一致，请核对已有数据，未自动改表。')
                counts.update({table: connection.execute(
                    f'SELECT count(*) FROM rag_learning.{table}').fetchone()[0] for table in TABLES})
                if not any(counts.values()):
                    return result('empty', '还没有规范。先上传首份文档，免费检查原文、分块和入库计划。')

                # One consistent, read-only database view for the directory and its validated chunks.
                class BoundStore:
                    @contextmanager
                    def connection(self):
                        yield connection

                registry = DocumentRegistry(BoundStore())
                catalog = registry.overview()
                snapshots = registry.snapshots(active_only=False)
                versions = catalog['versions']
                current = [v for v in versions if v['isCurrent']]
                if (not versions or catalog['documentCount'] != counts['documents']
                        or len(versions) != counts['document_versions']
                        or len(snapshots) != counts['document_versions']
                        or len(current) != counts['documents']
                        or counts['embedding_sets'] != counts['document_versions']
                        or sum(v['chunkCount'] for v in versions) != counts['document_chunks']):
                    return result('attention', '已有数据尚未完整登记或当前版本缺失，请核对目录；不能按空库重新建库。')
                active = [v for v in current if v['isActive']]
                if not active:
                    if any(v['documentStatus'] != 'disabled' for v in current):
                        return result('attention', '文档状态异常，请核对目录，未自动恢复规范。')
                    return result('all_disabled', '已有规范全部停用。选择需要恢复的规范后，才能提问或评审。')
                if any(v['embeddingProfile'] != active[0]['embeddingProfile'] for v in active):
                    return result('attention', '生效规范的Embedding配置不一致，请先核对目录。')
                return result('ready', '知识库可用。可直接提问或评审需求。', activeDocumentCount=len(active))
        except (StoreError, KeyError, TypeError, IndexError):
            if connected:
                return result('attention', '知识库读取或校验失败，请核对存储和目录；未自动修改已有数据。')
            return result('database_unavailable', '无法连接本机数据库。请启动数据库并核对服务端.env中的存储配置。')
