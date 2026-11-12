"""从数据库生效版本构建检索描述，不读取向量实验快照或原始文件。"""
import hashlib
from .rag.pg_store import Snapshot, StoreError

PROFILE_KEYS=('requestedModel','actualModel','baseUrl','dimensions','instructions')


def build_snapshot(version, manifest, rows):
    if (version['fileHash']!=manifest['fileHash'] or version['cleanedHash']!=manifest['cleanedHash']
            or version['source']!=manifest['source']
            or any(version['embeddingProfile'][key]!=manifest[key] for key in PROFILE_KEYS)):
        raise StoreError('目录版本与向量manifest不一致，未调用模型。')
    signatures={item['id']:item for item in manifest['chunks']}
    if len(rows)!=len(signatures) or len({row[0] for row in rows})!=len(rows):
        raise StoreError('生效版本的块数量不完整，未调用模型。')
    chunks=[]
    for chunk_id,text,metadata in rows:
        digest=hashlib.sha256(text.encode()).hexdigest()
        if (chunk_id not in signatures or digest!=signatures[chunk_id]['textHash']
                or metadata['source']!=version['source'] or metadata['contentHash']!=digest
                or metadata['fileHash']!=version['fileHash']):
            raise StoreError('目录中的块与已入库内容不一致，未调用模型。')
        chunks.append({'chunk_id':chunk_id,'document_id':version['documentId'],'source':version['source'],
            'text':text,'content_hash':digest,'heading_path':metadata['headingPath'],
            'start_line':metadata['startLine'],'end_line':metadata['endLine'],'char_count':len(text)})
    chunks.sort(key=lambda c:(c['start_line'],c['end_line'],c['chunk_id']))
    data={**version['embeddingProfile'],**{k:version[k] for k in ('source','fileHash','cleanedHash')},
          'documentId':version['documentId'],'versionId':version['versionId'],
          'versionNumber':version['versionNumber'],'chunks':chunks}
    return Snapshot(data,manifest,version['datasetId'])
