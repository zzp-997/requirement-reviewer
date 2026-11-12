"""P12-B1：显式指定逻辑文档，基于确认时版本进行条件发布。"""
from uuid import UUID,uuid4
from psycopg.types.json import Jsonb

from .document_registry import registration_payload
from .ingestion import IngestionService,IngestionError,preview_hash,fingerprint
from .rag.pg_store import StoreError


def valid_id(value):
    try: return str(UUID(value))
    except (ValueError,TypeError,AttributeError):
        raise IngestionError('文档或版本ID无效。') from None


def target_snapshot(registry, document_id):
    document_id=valid_id(document_id)
    overview=registry.overview()
    active=next((v for v in overview['versions'] if v['documentId']==document_id and v['isActive']),None)
    if active is None: raise IngestionError('目标文档不存在或未生效，请刷新目录。')
    snapshot=next(s for s in registry.snapshots(active_only=False) if s.dataset_id==active['datasetId'])
    return active,snapshot


def publish_version(registry,snapshot,document_id,expected_version_id):
    document_id=valid_id(document_id); expected_version_id=valid_id(expected_version_id)
    item=registration_payload(snapshot)
    with registry.store.connection() as connection:
        connection.execute('SELECT pg_advisory_xact_lock(12001001)')
        current=connection.execute("""SELECT d.status,a.version_id,v.embedding_profile
            FROM rag_learning.documents d JOIN rag_learning.active_document_versions a USING(document_id)
            JOIN rag_learning.document_versions v ON v.version_id=a.version_id
            WHERE d.document_id=%s FOR UPDATE OF d,a""",(document_id,)).fetchone()
        if not current or current[0]!='active': raise StoreError('目标文档未生效，未切换版本。')
        registry.store.verify_manifest(connection,snapshot)
        count=connection.execute('SELECT count(*) FROM rag_learning.document_chunks WHERE dataset_id=%s',
                                 (snapshot.dataset_id,)).fetchone()[0]
        if count!=len(snapshot.manifest['chunks']): raise StoreError('新版本块不完整，旧版继续生效。')
        existing=connection.execute('SELECT document_id,version_id,version_number FROM rag_learning.document_versions WHERE dataset_id=%s',
                                    (snapshot.dataset_id,)).fetchone()
        if existing:
            if str(existing[0])!=document_id: raise StoreError('该数据集属于另一份文档，不能串绑版本。')
            if str(existing[1])!=str(current[1]): raise StoreError('该内容已是历史版本，重复提交不能回滚当前版本。')
            return {'documentId':document_id,'versionId':str(existing[1]),'versionNumber':existing[2],'reused':True}
        if str(current[1])!=expected_version_id: raise StoreError('生效版本已变化，请刷新目录并重新确认；旧确认未生效。')
        if current[2]!=item['embeddingProfile']: raise StoreError('新旧Embedding配置不同，未切换版本。')
        number=connection.execute('SELECT coalesce(max(version_number),0)+1 FROM rag_learning.document_versions WHERE document_id=%s',
                                  (document_id,)).fetchone()[0]
        version_id=uuid4()
        connection.execute('''INSERT INTO rag_learning.document_versions
            (version_id,document_id,version_number,dataset_id,source,file_hash,cleaned_hash,embedding_profile,chunking_profile)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
            (version_id,document_id,number,snapshot.dataset_id,item['source'],item['fileHash'],item['cleanedHash'],
             Jsonb(item['embeddingProfile']),Jsonb(item['chunkingProfile'])))
        connection.execute('UPDATE rag_learning.active_document_versions SET version_id=%s WHERE document_id=%s',
                           (version_id,document_id))
    return {'documentId':document_id,'versionId':str(version_id),'versionNumber':number,'reused':False}


class UpdateRegistry:
    def __init__(self,registry,document_id,expected_version_id):
        self.registry=registry
        self.document_id=valid_id(document_id)
        self.expected_version_id=valid_id(expected_version_id)

    def snapshots(self,active_only=False):
        return [target_snapshot(self.registry,self.document_id)[1]]

    def find_registered(self,preview,expected):
        target,_=target_snapshot(self.registry,self.document_id)
        known=self.registry.find_registered(preview,expected)
        if known is not None:
            if known.data['documentId']!=self.document_id:
                raise IngestionError('相同内容已登记在另一份文档，不能作为本目标的版本。')
            if known.data['versionId']!=target['versionId']:
                raise IngestionError('相同内容属于历史版本，不能通过重复入库自动回滚。')
            return known  # 提交成功但响应丢失时，可按原确认免费重试。
        if target['versionId']!=self.expected_version_id:
            raise IngestionError('生效版本已变化，请刷新目录并重新确认。')
        return None

    def backfill(self,snapshots):
        if len(snapshots)!=1: raise StoreError('一次仅发布一份文档版本。')
        return publish_version(self.registry,snapshots[0],self.document_id,self.expected_version_id)


class VersionUpdateService:
    def __init__(self,base,document_id,expected_version_id):
        if base.registry is None: raise IngestionError('版本发布需要数据库目录。')
        self.base=base
        self.adapter=UpdateRegistry(base.registry,document_id,expected_version_id)
        self.inner=IngestionService(base.uploads,base.directory,transport=base.transport,
            settings_loader=base.settings_loader,store_factory=base.store_factory,registry=self.adapter)

    def confirmation(self,raw_hash):
        return fingerprint({'previewHash':raw_hash,'documentId':self.adapter.document_id,
                            'expectedVersionId':self.adapter.expected_version_id})

    def status(self,upload_id):
        result=self.inner.status(upload_id)
        target,_=target_snapshot(self.adapter.registry,self.adapter.document_id)
        result['previewHash']=self.confirmation(result['previewHash'])
        result['targetDocument']={'documentId':target['documentId'],'title':target['title'],
                                 'baseVersionId':self.adapter.expected_version_id,'currentVersionNumber':target['versionNumber']}
        return result

    def ingest(self,upload_id,confirmed_hash,max_requests):
        raw=preview_hash(self.base.uploads.read(upload_id))
        if self.confirmation(raw)!=confirmed_hash:
            raise IngestionError('目标文档、基准版本或分块已变化，请重新查看并确认。')
        result=self.inner.ingest(upload_id,raw,max_requests)
        result['targetDocumentId']=self.adapter.document_id
        return result
