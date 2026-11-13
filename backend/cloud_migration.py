"""Explicit, zero-model transfer of registered knowledge, never run by requests.

The private bundle is a recovery copy. Normal deploy:prepare excludes it. Import
only into an empty destination, in one transaction, with an exact bundle digest.
"""
import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath

from psycopg import sql
from psycopg.types.json import Jsonb

from .document_registry import DocumentRegistry
from .rag.embeddings import validate_vector
from .rag.pg_store import DatabaseSettings, PGVectorStore, ROOT, StoreError
from .registry_runtime import build_snapshot

TABLES = ('embedding_sets', 'document_chunks', 'documents', 'document_versions',
          'active_document_versions')
COLUMNS = {
    'embedding_sets': ('dataset_id', 'manifest', 'created_at'),
    'document_chunks': ('dataset_id', 'chunk_id', 'document', 'metadata', 'embedding'),
    'documents': ('document_id', 'title', 'status', 'created_at'),
    'document_versions': ('version_id', 'document_id', 'version_number', 'dataset_id',
        'source', 'file_hash', 'cleaned_hash', 'embedding_profile', 'chunking_profile', 'state', 'created_at'),
    'active_document_versions': ('document_id', 'version_id'),
}
JSON_COLUMNS = {'manifest', 'metadata', 'embedding_profile', 'chunking_profile'}
FORMAT = 'registered-knowledge-transfer-v1'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def table_snapshot(db):
    db.execute("SET LOCAL TIME ZONE 'UTC'")
    return {name: sorted((row[0] for row in db.execute(sql.SQL(
        'SELECT to_jsonb(t) FROM rag_learning.{} t').format(sql.Identifier(name)))), key=canonical)
        for name in TABLES}


def legacy_key(source, root):
    source, root = source.replace('\\', '/'), root.replace('\\', '/').rstrip('/')
    if not source.casefold().startswith(root.casefold() + '/'):
        raise StoreError('来源不在本次迁移的项目目录内。')
    key = source[len(root) + 1:]
    parts = key.split('/')
    if (any(p in ('', '.', '..') for p in parts)
            or not (parts[0] == 'knowledge' or parts[:2] == ['.artifacts', 'uploads'])
            or PurePosixPath(key).suffix.lower() not in ('.md', '.txt')):
        raise StoreError('迁移只接受已登记规范的MD/TXT原文。')
    return key


def validate_bundle(bundle):
    """Validate identity and sources without rewriting any manifest or float32."""
    try:
        if bundle['format'] != FORMAT or set(bundle['tables']) != set(TABLES):
            raise ValueError()
        tables = bundle['tables']
        if digest(canonical(tables)) != bundle['tableDigest']:
            raise StoreError('迁移表摘要不一致。')
        for name, rows in tables.items():
            if not isinstance(rows, list) or any(set(row) != set(COLUMNS[name]) for row in rows):
                raise ValueError()
        files = {}
        for item in bundle['files']:
            key = legacy_key(item['originalSource'], bundle['legacyRoot'])
            body = base64.b64decode(item['body'], validate=True)
            if (key != item['path'] or key in files or len(body) > 2 * 1024 * 1024
                    or digest(body) != item['sha256']):
                raise StoreError('迁移原文路径、大小或摘要不一致。')
            files[key] = (item, body)
        sets = {row['dataset_id']: row for row in tables['embedding_sets']}
        documents = {row['document_id']: row for row in tables['documents']}
        versions = {row['version_id']: row for row in tables['document_versions']}
        pointers = {row['document_id']: row['version_id'] for row in tables['active_document_versions']}
        if (len(sets) != len(tables['embedding_sets']) or len(documents) != len(tables['documents'])
                or len(versions) != len(tables['document_versions']) or not documents
                or len(pointers) != len(documents) or len(pointers) != len(tables['active_document_versions'])
                or set(sets) != {row['dataset_id'] for row in versions.values()}):
            raise StoreError('版本、数据集或生效指针不完整。')
        referenced_files, referenced_chunks, chunks = set(), set(), {}
        for chunk in tables['document_chunks']:
            key = (chunk['dataset_id'], chunk['chunk_id'])
            if key in chunks:
                raise StoreError('迁移向量块重复。')
            validate_vector(json.loads(chunk['embedding']), 1024)
            chunks[key] = chunk
        for version in versions.values():
            doc = documents[version['document_id']]
            if doc['status'] not in ('active', 'disabled') or version['state'] != 'ready':
                raise ValueError()
            if versions[pointers[version['document_id']]]['document_id'] != version['document_id']:
                raise ValueError()
            manifest = sets[version['dataset_id']]['manifest']
            if digest(json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode()) != version['dataset_id']:
                raise StoreError('manifest与原数据集ID不一致。')
            key = legacy_key(version['source'], bundle['legacyRoot'])
            item, body = files[key]
            if item['originalSource'] != version['source'] or item['sha256'] != version['file_hash']:
                raise StoreError('原文与登记版本摘要不一致。')
            referenced_files.add(key)
            selected = [row for row in chunks.values() if row['dataset_id'] == version['dataset_id']]
            snapshot = build_snapshot({
                'documentId': version['document_id'], 'versionId': version['version_id'],
                'versionNumber': version['version_number'], 'datasetId': version['dataset_id'],
                'source': version['source'], 'fileHash': version['file_hash'],
                'cleanedHash': version['cleaned_hash'], 'embeddingProfile': version['embedding_profile'],
            }, manifest, [(r['chunk_id'], r['document'], r['metadata']) for r in selected])
            lines = body.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n').splitlines()
            for chunk in snapshot.data['chunks']:
                if (type(chunk['start_line']) is not int or type(chunk['end_line']) is not int
                        or not 1 <= chunk['start_line'] <= chunk['end_line'] <= len(lines)):
                    raise StoreError('来源行号无效。')
                # Cleaning may remove blank lines/trailing spaces. The complete
                # source hash and original row metadata remain authoritative.
                referenced_chunks.add((version['dataset_id'], chunk['chunk_id']))
        if referenced_chunks != set(chunks) or referenced_files != set(files):
            raise StoreError('迁移包包含未登记的原文或向量块。')
        return files
    except StoreError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError):
        raise StoreError('迁移包格式或登记关系无效。') from None


def export_bundle(path, store=None):
    store = store or PGVectorStore(DatabaseSettings.load())
    if store.settings.host not in ('127.0.0.1', 'localhost') or store.settings.dsn:
        raise StoreError('导出只接受本机数据库，避免误导出云端。')
    with store.connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        tables = table_snapshot(db)
        files = {}
        for row in tables['document_versions']:
            key = legacy_key(row['source'], ROOT.as_posix())
            source = (ROOT / key).resolve()
            source.relative_to(ROOT.resolve())
            if source.is_symlink():
                raise StoreError('迁移不接受符号链接。')
            body = source.read_bytes()
            files[key] = {'path': key, 'originalSource': row['source'],
                'sha256': digest(body), 'body': base64.b64encode(body).decode()}
    bundle = {'format': FORMAT, 'createdAt': datetime.now(timezone.utc).isoformat(),
        'legacyRoot': ROOT.as_posix(), 'tableDigest': digest(canonical(tables)),
        'tables': tables, 'files': [files[key] for key in sorted(files)]}
    validate_bundle(bundle)
    raw = gzip.compress(canonical(bundle), mtime=0)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as target:
        target.write(raw)
    return bundle, digest(raw)


def load_bundle(path, expected_digest):
    raw = Path(path).read_bytes()
    if len(expected_digest) != 64 or digest(raw) != expected_digest:
        raise StoreError('迁移文件SHA-256不匹配，未连接目标库。')
    # Bound decompression; never trust a path or SQL supplied by the bundle.
    with gzip.open(Path(path), 'rb') as source:
        body = source.read(32 * 1024 * 1024 + 1)
    if len(body) > 32 * 1024 * 1024:
        raise StoreError('迁移包超过32MiB上限。')
    bundle = json.loads(body)
    validate_bundle(bundle)
    return bundle


def verify_import(db, bundle):
    if digest(canonical(table_snapshot(db))) != bundle['tableDigest']:
        raise StoreError('目标表与本次迁移摘要不一致，未提交或恢复指针。')
    for item, body in validate_bundle(bundle).values():
        row = db.execute('SELECT body,original_source FROM rag_learning.application_files WHERE path=%s',
                         (item['path'],)).fetchone()
        if not row or bytes(row[0]) != body or row[1] != item['originalSource']:
            raise StoreError('目标原文与迁移包不一致。')
    class BoundStore:
        @contextmanager
        def connection(self):
            yield db
    DocumentRegistry(BoundStore()).snapshots(active_only=False)
    return {'tableDigest': bundle['tableDigest'],
        'tableCounts': {name: len(rows) for name, rows in bundle['tables'].items()},
        'sourceCount': len(bundle['files']), 'originalsAndVectorsMatch': True,
        'modelRequests': 0, 'generationRequests': 0, 'rerankRequests': 0}


def import_bundle(bundle, bundle_digest, store):
    files = validate_bundle(bundle)
    with store.connection() as db:
        db.execute('SELECT pg_advisory_xact_lock(12001001)')
        # Prevent simultaneous publication or new durable records during import.
        for name in (*TABLES, 'application_files', 'knowledge_transfers'):
            db.execute(sql.SQL('LOCK TABLE rag_learning.{} IN EXCLUSIVE MODE').format(sql.Identifier(name)))
        existing = db.execute('SELECT bundle_digest FROM rag_learning.knowledge_transfers WHERE bundle_digest=%s',
                              (bundle_digest,)).fetchone()
        if existing:
            return {**verify_import(db, bundle), 'bundleDigest': bundle_digest, 'reused': True}
        if (any(table_snapshot(db).values()) or db.execute(
                'SELECT 1 FROM rag_learning.application_files LIMIT 1').fetchone()):
            raise StoreError('目标库非空；本步只允许空库整批迁移，不覆盖云端已有资料。')
        for name in TABLES:
            columns = COLUMNS[name]
            statement = sql.SQL('INSERT INTO rag_learning.{} ({}) VALUES ({})').format(
                sql.Identifier(name), sql.SQL(',').join(map(sql.Identifier, columns)),
                sql.SQL(',').join(sql.Placeholder() for _ in columns))
            rows = [[Jsonb(row[k]) if k in JSON_COLUMNS else row[k] for k in columns]
                    for row in bundle['tables'][name]]
            with db.cursor() as cursor:
                cursor.executemany(statement, rows)
        for item, body in files.values():
            db.execute('INSERT INTO rag_learning.application_files(path,body,original_source) VALUES (%s,%s,%s)',
                       (item['path'], body, item['originalSource']))
        report = verify_import(db, bundle)
        db.execute('INSERT INTO rag_learning.knowledge_transfers(bundle_digest,report) VALUES (%s,%s)',
                   (bundle_digest, Jsonb(report)))
    return {**report, 'bundleDigest': bundle_digest, 'reused': False}


def rollback_bundle(bundle, bundle_digest, store):
    """Explicit recovery only; refuse if any post-import data or edits exist."""
    with store.connection() as db:
        db.execute('SELECT pg_advisory_xact_lock(12001001)')
        for name in (*TABLES, 'application_files', 'knowledge_transfers'):
            db.execute(sql.SQL('LOCK TABLE rag_learning.{} IN EXCLUSIVE MODE').format(sql.Identifier(name)))
        if not db.execute('SELECT 1 FROM rag_learning.knowledge_transfers WHERE bundle_digest=%s',
                          (bundle_digest,)).fetchone():
            raise StoreError('没有这次迁移记录，拒绝回退。')
        verify_import(db, bundle)
        if db.execute('SELECT count(*) FROM rag_learning.application_files').fetchone()[0] != len(bundle['files']):
            raise StoreError('云端已有后续记录，拒绝自动回退。')
        for name in reversed(TABLES):
            db.execute(sql.SQL('DELETE FROM rag_learning.{}').format(sql.Identifier(name)))
        for item in bundle['files']:
            db.execute('DELETE FROM rag_learning.application_files WHERE path=%s', (item['path'],))
        db.execute('DELETE FROM rag_learning.knowledge_transfers WHERE bundle_digest=%s', (bundle_digest,))
    return {'rolledBack': True, 'bundleDigest': bundle_digest, 'modelRequests': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('export', 'import', 'verify', 'rollback'))
    parser.add_argument('--bundle', required=True)
    parser.add_argument('--sha256')
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    try:
        if args.operation == 'export':
            bundle, sha = export_bundle(args.bundle)
            result = {'bundleDigest': sha, 'tableDigest': bundle['tableDigest'],
                'tableCounts': {name: len(rows) for name, rows in bundle['tables'].items()},
                'sourceCount': len(bundle['files']), 'modelRequests': 0}
        else:
            if not args.sha256:
                raise StoreError('需要明确提供迁移文件摘要。')
            bundle = load_bundle(args.bundle, args.sha256)
            settings = DatabaseSettings.load()
            if not settings.dsn or settings.host in ('localhost', '127.0.0.1'):
                raise StoreError('云端操作只接受DATABASE_URL，禁止误写本机。')
            store = PGVectorStore(settings)
            if args.operation == 'verify':
                with store.connection() as db:
                    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                    result = verify_import(db, bundle)
            elif not args.execute:
                raise StoreError('写入或回退必须显式指定--execute。')
            else:
                result = (import_bundle if args.operation == 'import' else rollback_bundle)(bundle, args.sha256, store)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError):
        # No bundle rows, SQL arguments, connection values or source text in logs.
        print(json.dumps({'knowledgeTransferFailed': True, 'modelRequests': 0}))
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
