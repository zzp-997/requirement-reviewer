"""P12-A1：现有数据集登记为逻辑文档与版本；不请求模型，不改现有向量。"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from psycopg.types.json import Jsonb

from .rag.pg_store import DatabaseSettings, PGVectorStore, ROOT, StoreError

MIGRATION = ROOT/'sql/migrations/001_document_registry.sql'
MIGRATION_ID = '001_document_registry'


def registration_payload(snapshot):
    data=snapshot.data
    profile={key:data[key] for key in ('requestedModel','actualModel','baseUrl','dimensions','instructions')}
    keys=('source','fileHash','cleanedHash','requestedModel','actualModel','baseUrl','dimensions','instructions')
    if any(data.get(key)!=snapshot.manifest.get(key) for key in keys):
        raise StoreError('待登记元数据与已验证manifest不一致，未写入目录。')
    if profile['dimensions']!=1024 or not snapshot.manifest.get('chunks'):
        raise StoreError('目录登记只接受当前1024维的完整数据集。')
    # 旧实验没有保存分块参数，标记未知，不能用当前默认值冒充历史设置。
    chunking={key:data.get(key) for key in ('chunkerVersion','chunkSize','overlap')}
    chunking['provenance']='recorded' if all(v is not None for v in chunking.values()) else 'legacy-not-recorded'
    return {'datasetId':snapshot.dataset_id,'title':Path(data['source']).name,'source':data['source'],
            'fileHash':data['fileHash'],'cleanedHash':data['cleanedHash'],
            'embeddingProfile':profile,'chunkingProfile':chunking}


class DocumentRegistry:
    def __init__(self, store=None):
        self.store=store or PGVectorStore(DatabaseSettings.load())

    def publish_ingestion(self, snapshot, require_empty=False):
        """P17-B: complete vectors, v1 and current pointer share one transaction."""
        item = registration_payload(snapshot)
        tables = ('documents', 'document_versions', 'active_document_versions', 'embedding_sets', 'document_chunks')
        with self.store.connection() as connection:
            connection.execute('SELECT pg_advisory_xact_lock(12001001)')

            class BoundStore(PGVectorStore):
                @contextmanager
                def connection(self):
                    yield connection

            store = BoundStore(self.store.settings)
            registry = DocumentRegistry(store)
            counts = {table: connection.execute(f'SELECT count(*) FROM rag_learning.{table}').fetchone()[0]
                      for table in tables}
            empty = not any(counts.values())
            if not empty:
                existing = registry.snapshots(active_only=False)
                if (len(existing) != counts['document_versions'] or not existing
                        or counts['embedding_sets'] != counts['document_versions']
                        or counts['active_document_versions'] != counts['documents']
                        or len({s.data['documentId'] for s in existing}) != counts['documents']
                        or sum(len(s.data['chunks']) for s in existing) != counts['document_chunks']):
                    raise StoreError('已有知识数据未完整登记，首份发布已停止，缓存保留。')
                known = next((s for s in existing if s.dataset_id == snapshot.dataset_id), None)
                if known is not None:
                    store.check_ready(snapshot)
                    registry.backfill([snapshot])  # Validate metadata; never restore an old current pointer.
                    return {'datasetId': snapshot.dataset_id, 'reused': True}
                if require_empty:
                    raise StoreError('编码期间知识库已建立，请重新读取计划后确认；成功向量已缓存。')
                profile = item['embeddingProfile']
                if any(any(s.data[k] != profile[k] for k in profile) for s in existing):
                    raise StoreError('缓存实际模型与已有知识库不一致，未发布或重新编码。')
            store.import_snapshot(snapshot)
            registry.backfill([snapshot])
        return {'datasetId': snapshot.dataset_id, 'reused': False}

    def migrate(self):
        sql=MIGRATION.read_text(encoding='utf-8')
        checksum=hashlib.sha256(sql.encode()).hexdigest()
        with self.store.connection() as connection:
            connection.execute('SELECT pg_advisory_xact_lock(12001001)')
            connection.execute('''CREATE TABLE IF NOT EXISTS rag_learning.schema_migrations (
                migration_id text PRIMARY KEY, checksum text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now())''')
            row=connection.execute('SELECT checksum FROM rag_learning.schema_migrations WHERE migration_id=%s',
                                   (MIGRATION_ID,)).fetchone()
            if row:
                if row[0]!=checksum:
                    raise StoreError('已执行迁移的校验值不一致，请新增迁移，不要改写已应用的SQL。')
                return {'migration':MIGRATION_ID,'applied':False}
            connection.execute(sql)
            connection.execute('INSERT INTO rag_learning.schema_migrations(migration_id,checksum) VALUES (%s,%s)',
                               (MIGRATION_ID,checksum))
        return {'migration':MIGRATION_ID,'applied':True}

    def backfill(self, snapshots):
        if not snapshots:
            raise StoreError('没有可登记的已入库数据集。')
        payloads=[registration_payload(snapshot) for snapshot in snapshots]
        if len({item['datasetId'] for item in payloads})!=len(payloads):
            raise StoreError('待登记列表有重复数据集，请先核对来源。')
        created=[]
        with self.store.connection() as connection:
            connection.execute('SELECT pg_advisory_xact_lock(12001001)')
            # 先校验所有来源及块数，随后在同一事务登记整批目录。
            for snapshot in snapshots:
                self.store.verify_manifest(connection,snapshot)
                count=connection.execute('SELECT count(*) FROM rag_learning.document_chunks WHERE dataset_id=%s',
                                         (snapshot.dataset_id,)).fetchone()[0]
                if count!=len(snapshot.manifest['chunks']):
                    raise StoreError('数据集块数不完整，本次目录登记已停止。')
            for item in payloads:
                existing=connection.execute('''SELECT document_id,version_id,source,file_hash,cleaned_hash,
                    embedding_profile,chunking_profile FROM rag_learning.document_versions WHERE dataset_id=%s''',
                    (item['datasetId'],)).fetchone()
                if existing:
                    if list(existing[2:])!=[item['source'],item['fileHash'],item['cleanedHash'],
                                            item['embeddingProfile'],item['chunkingProfile']]:
                        raise StoreError('已有版本与待登记元数据不一致，未覆盖旧登记。')
                    continue  # 不切换指针，不把未来已停用/旧版本重新激活。
                document_id,version_id=uuid4(),uuid4()
                connection.execute('INSERT INTO rag_learning.documents(document_id,title) VALUES (%s,%s)',
                                   (document_id,item['title']))
                connection.execute('''INSERT INTO rag_learning.document_versions
                    (version_id,document_id,version_number,dataset_id,source,file_hash,cleaned_hash,embedding_profile,chunking_profile)
                    VALUES (%s,%s,1,%s,%s,%s,%s,%s,%s)''',
                    (version_id,document_id,item['datasetId'],item['source'],item['fileHash'],item['cleanedHash'],
                     Jsonb(item['embeddingProfile']),Jsonb(item['chunkingProfile'])))
                connection.execute('INSERT INTO rag_learning.active_document_versions(document_id,version_id) VALUES (%s,%s)',
                                   (document_id,version_id))
                created.append({'documentId':str(document_id),'versionId':str(version_id),'datasetId':item['datasetId']})
        return {'created':created,'createdCount':len(created),'existingCount':len(payloads)-len(created),'modelRequests':0}

    def snapshots(self, active_only=True):
        from .registry_runtime import build_snapshot
        with self.store.connection() as connection:
            rows=connection.execute("""SELECT v.document_id,v.version_id,v.version_number,v.dataset_id,
                v.source,v.file_hash,v.cleaned_hash,v.embedding_profile,s.manifest,d.status,a.version_id
                FROM rag_learning.document_versions v JOIN rag_learning.documents d USING(document_id)
                JOIN rag_learning.embedding_sets s USING(dataset_id)
                LEFT JOIN rag_learning.active_document_versions a ON a.document_id=v.document_id
                WHERE (%s=false OR (d.status='active' AND a.version_id=v.version_id))
                ORDER BY d.created_at,d.document_id,v.version_number""",(active_only,)).fetchall()
            snapshots=[]
            for row in rows:
                version={'documentId':str(row[0]),'versionId':str(row[1]),'versionNumber':row[2],
                         'datasetId':row[3],'source':row[4],'fileHash':row[5],'cleanedHash':row[6],
                         'embeddingProfile':row[7]}
                chunks=connection.execute('SELECT chunk_id,document,metadata FROM rag_learning.document_chunks WHERE dataset_id=%s',
                                          (row[3],)).fetchall()
                try:
                    snapshot=build_snapshot(version,row[8],chunks)
                    snapshot.data['isActive']=row[9]=='active' and row[10]==row[1]
                    snapshots.append(snapshot)
                except (KeyError,TypeError,ValueError):
                    raise StoreError('目录或原文块元数据无效，未调用模型。') from None
        return snapshots

    def find_registered(self, preview, expected):
        profile={k:expected[k] for k in ('requestedModel','actualModel','baseUrl','dimensions','instructions')}
        chunking={k:preview[k] for k in ('chunkerVersion','chunkSize','overlap')}
        chunking['provenance']='recorded'
        with self.store.connection() as connection:
            row=connection.execute("""SELECT dataset_id FROM rag_learning.document_versions
                WHERE file_hash=%s AND cleaned_hash=%s AND embedding_profile=%s AND chunking_profile=%s
                ORDER BY created_at LIMIT 1""",(preview['fileHash'],preview['cleanedHash'],Jsonb(profile),Jsonb(chunking))).fetchone()
        if not row:
            return None
        return next((s for s in self.snapshots(active_only=False) if s.dataset_id==row[0]),None)

    def overview(self):
        with self.store.connection() as connection:
            rows=connection.execute('''SELECT d.document_id,d.title,d.status,v.version_id,v.version_number,
                v.dataset_id,v.source,v.file_hash,v.cleaned_hash,v.embedding_profile,v.chunking_profile,
                a.version_id=v.version_id AS active,
                (SELECT count(*) FROM rag_learning.document_chunks c WHERE c.dataset_id=v.dataset_id)
                FROM rag_learning.documents d JOIN rag_learning.document_versions v USING(document_id)
                LEFT JOIN rag_learning.active_document_versions a USING(document_id)
                ORDER BY d.created_at,d.document_id,v.version_number''').fetchall()
        versions=[{'documentId':str(row[0]),'title':row[1],'documentStatus':row[2],
            'versionId':str(row[3]),'versionNumber':row[4],'datasetId':row[5],'source':row[6],
            'fileHash':row[7],'cleanedHash':row[8],'embeddingProfile':row[9],'chunkingProfile':row[10],
            'isCurrent':bool(row[11]),'isActive':bool(row[11]) and row[2]=='active','chunkCount':row[12]} for row in rows]
        return {'documentCount':len({row['documentId'] for row in versions}),'versions':versions,
                'modelRequests':0,'retrievalUsesRegistry':True}

    def set_status(self, document_id, expected_version_id, status):
        from uuid import UUID
        from .registry_runtime import build_snapshot
        try:
            document_id, expected_version_id = str(UUID(document_id)), str(UUID(expected_version_id))
        except (ValueError, TypeError, AttributeError):
            raise StoreError('文档或版本ID无效。') from None
        if status not in ('active', 'disabled'):
            raise StoreError('文档状态无效。')
        with self.store.connection() as connection:
            connection.execute('SELECT pg_advisory_xact_lock(12001001)')
            row = connection.execute('''SELECT d.status,a.version_id,v.version_number,v.dataset_id,
                v.source,v.file_hash,v.cleaned_hash,v.embedding_profile,s.manifest
                FROM rag_learning.documents d JOIN rag_learning.active_document_versions a USING(document_id)
                JOIN rag_learning.document_versions v ON v.version_id=a.version_id
                JOIN rag_learning.embedding_sets s USING(dataset_id)
                WHERE d.document_id=%s FOR UPDATE OF d,a''', (document_id,)).fetchone()
            if not row:
                raise StoreError('文档不存在或没有当前版本，请刷新目录。')
            if str(row[1]) != expected_version_id:
                raise StoreError('当前版本已变化，请刷新目录后重新操作。')
            # 恢复前在同一事务核对当前块，保留原版本指针，不自动选择历史版本。
            if status == 'active':
                version = dict(documentId=document_id,versionId=str(row[1]),versionNumber=row[2],
                    datasetId=row[3],source=row[4],fileHash=row[5],cleanedHash=row[6],embeddingProfile=row[7])
                chunks = connection.execute('SELECT chunk_id,document,metadata FROM rag_learning.document_chunks WHERE dataset_id=%s', (row[3],)).fetchall()
                build_snapshot(version, row[8], chunks)
                profiles = connection.execute('''SELECT v.embedding_profile FROM rag_learning.documents d
                    JOIN rag_learning.active_document_versions a USING(document_id)
                    JOIN rag_learning.document_versions v ON v.version_id=a.version_id
                    WHERE d.status='active' AND d.document_id<>%s''', (document_id,)).fetchall()
                if any(profile[0] != row[7] for profile in profiles):
                    raise StoreError('与生效知识库的Embedding配置不同，未恢复。')
            if row[0] != status:
                connection.execute('UPDATE rag_learning.documents SET status=%s WHERE document_id=%s', (status, document_id))
        return {'documentId':document_id,'versionId':str(row[1]),'documentStatus':status,
                'reused':row[0]==status,'modelRequests':0,'generationRequests':0}


def main():
    parser=argparse.ArgumentParser(description='文档目录管理；没有任何模型请求。')
    parser.add_argument('operation',choices=('migrate','backfill','list'))
    args=parser.parse_args()
    try:
        registry=DocumentRegistry()
        if args.operation=='migrate': result=registry.migrate()
        elif args.operation=='backfill':
            from .knowledge import legacy_knowledge_snapshots
            result=registry.backfill(legacy_knowledge_snapshots())
        else: result=registry.overview()
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (StoreError,OSError) as error:
        print(str(error) if isinstance(error,StoreError) else '目录迁移文件暂不可读。')
        return 2
    return 0


if __name__=='__main__': raise SystemExit(main())
