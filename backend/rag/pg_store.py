from ..storage import read_text, read_bytes, source_path
"""第三课：将已有向量快照写入PostgreSQL，使用pgvector做余弦检索。"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path

from dotenv import dotenv_values
from pgvector import Vector
from pgvector.psycopg import register_vector
import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb

from .embeddings import validate_vector

ROOT = Path(__file__).resolve().parents[2]


class StoreError(ValueError):
    pass


@dataclass(frozen=True)
class DatabaseSettings:
    host: str = '127.0.0.1'
    port: int = 5433
    database: str = 'rag_learning'
    user: str = 'rag_local'
    password: str = field(default='', repr=False)
    dsn: str = field(default='', repr=False)
    sslmode: str = 'prefer'

    @classmethod
    def load(cls):
        values = {**dotenv_values(ROOT / '.env'), **os.environ}
        try:
            dsn = (values.get('DATABASE_URL') or '').strip()
            if dsn:
                if not dsn.startswith(('postgresql://','postgres://')):
                    raise ValueError()
                parsed = conninfo_to_dict(dsn)
                settings = cls(parsed.get('host',''), int(parsed.get('port','5432')),
                    parsed.get('dbname',''), parsed.get('user',''), parsed.get('password',''), dsn,
                    values.get('PGSSLMODE') or parsed.get('sslmode','require'))
            else:
                settings = cls(values.get('PGHOST', '127.0.0.1'), int(values.get('PGPORT', '5433')),
                           values.get('PGDATABASE', 'rag_learning'), values.get('PGUSER', 'rag_local'),
                           values.get('PGPASSWORD') or '', sslmode=values.get('PGSSLMODE') or 'prefer')
        except (TypeError, ValueError, psycopg.ProgrammingError):
            raise StoreError('请检查本机.env中的PostgreSQL配置格式。') from None
        if not settings.host or not settings.database or not settings.user or not 1 <= settings.port <= 65535:
            raise StoreError('PostgreSQL地址、端口、数据库和用户名不能为空或无效。')
        if settings.sslmode not in ('disable','allow','prefer','require','verify-ca','verify-full'):
            raise StoreError('PostgreSQL SSL模式无效。')
        return settings


@dataclass(frozen=True)
class Snapshot:
    data: dict
    manifest: dict
    dataset_id: str


def load_snapshot(path):
    """在数据库写入前验证全部块。原文变化时阻断，不自动重新调用Embedding。"""
    try:
        data = json.loads(read_text(path, 'utf-8-sig'))
        for name in ('source', 'fileHash', 'cleanedHash', 'actualModel', 'requestedModel', 'baseUrl', 'instructions'):
            if not isinstance(data[name], str) or not data[name].strip():
                raise ValueError()
        if type(data['dimensions']) is not int or data['dimensions'] != 1024:
            raise StoreError('本课表结构为vector(1024)，快照维度必须为1024。')
        source = source_path(data['source'])
        if hashlib.sha256(read_bytes(source)).hexdigest() != data['fileHash']:
            raise StoreError('原始文档已经变化，现有向量属于旧版本；先确认快照，不自动重新编码。')
        if data.get('kind') != 'document-ingestion-v1':
            if not isinstance(data['query']['text'], str) or not data['query']['text'].strip():
                raise ValueError()
            validate_vector(data['query']['vector'], 1024)
        chunks = data['chunks']
        if not isinstance(chunks, list) or not chunks:
            raise ValueError()
        signatures = []
        for chunk in chunks:
            for name in ('chunk_id', 'document_id', 'source', 'text', 'content_hash', 'embeddingText'):
                if not isinstance(chunk[name], str) or not chunk[name].strip():
                    raise ValueError()
            if chunk['source'] != data['source']:
                raise ValueError()
            if not isinstance(chunk['heading_path'], list) or not all(isinstance(item, str) for item in chunk['heading_path']):
                raise ValueError()
            if any(type(chunk[name]) is not int for name in ('start_line', 'end_line')) or not 1 <= chunk['start_line'] <= chunk['end_line']:
                raise ValueError()
            if hashlib.sha256(chunk['text'].encode()).hexdigest() != chunk['content_hash']:
                raise StoreError('快照中的块文本和内容哈希不一致。')
            vector = validate_vector(chunk['vector'], 1024)
            signatures.append({'id': chunk['chunk_id'], 'textHash': chunk['content_hash'],
                'embeddingTextHash': hashlib.sha256(chunk['embeddingText'].encode()).hexdigest(),
                'vectorHash': hashlib.sha256(json.dumps(vector, separators=(',', ':')).encode()).hexdigest()})
        if len({chunk['chunk_id'] for chunk in chunks}) != len(chunks):
            raise StoreError('快照中的Chunk ID重复。')
        manifest = {key: data[key] for key in ('source', 'fileHash', 'cleanedHash', 'actualModel',
                                              'requestedModel', 'baseUrl', 'instructions', 'dimensions')}
        manifest['chunks'] = sorted(signatures, key=lambda value: value['id'])
        dataset_id = hashlib.sha256(json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return Snapshot(data, manifest, dataset_id)
    except StoreError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise StoreError('向量快照无效、原文不可读或向量校验失败；请检查已有实验结果。') from None


class PGVectorStore:
    def __init__(self, settings):
        self.settings = settings

    @contextmanager
    def connection(self):
        settings = self.settings
        try:
            kwargs = {} if settings.dsn else dict(host=settings.host, port=settings.port,
                dbname=settings.database, user=settings.user, password=settings.password)
            # Neon transaction poolers reject arbitrary startup options. Keep the
            # local connection unchanged; hosted connections set transaction GUCs.
            options = dict(connect_timeout=15, prepare_threshold=None) if settings.dsn else dict(
                connect_timeout=5, options='-c statement_timeout=10000 -c lock_timeout=5000')
            with psycopg.connect(settings.dsn, **kwargs, sslmode=settings.sslmode, **options) as connection:
                if settings.dsn:
                    connection.execute('SET LOCAL statement_timeout=10000')
                    connection.execute('SET LOCAL lock_timeout=5000')
                yield connection
        except psycopg.OperationalError:
            raise StoreError('无法连接PostgreSQL。请检查云端数据库连接设置。' if settings.dsn else
                '无法连接PostgreSQL。请先运行npm run pg:start并核对本机.env配置。') from None
        except psycopg.Error as error:
            code = error.sqlstate or 'unknown'
            raise StoreError(f'PostgreSQL操作未完成（SQLSTATE {code}）；请检查是否已init及扩展权限。') from None

    def initialize(self):
        schema = (ROOT / 'sql/pgvector.sql').read_text(encoding='utf-8')
        with self.connection() as connection:
            connection.execute(schema)
            result = connection.execute("""SELECT format_type(atttypid, atttypmod)
                FROM pg_attribute WHERE attrelid = 'rag_learning.document_chunks'::regclass
                AND attname = 'embedding' AND NOT attisdropped""").fetchone()
            if not result or result[0] != 'vector(1024)':
                raise StoreError('已有表的向量列不是vector(1024)，已停止，未自动改表。')
            version = connection.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()[0]
        return {'extension': 'vector', 'version': version, 'dimensions': 1024}

    @staticmethod
    def verify_manifest(connection, snapshot):
        row = connection.execute('SELECT manifest FROM rag_learning.embedding_sets WHERE dataset_id=%s',
                                 (snapshot.dataset_id,)).fetchone()
        if not row:
            raise StoreError('这个快照尚未入库，请先运行npm run rag:store -- import。')
        if row[0] != snapshot.manifest:
            raise StoreError('数据库记录的模型或来源配置与快照不一致，已停止。')

    def import_snapshot(self, snapshot):
        with self.connection() as connection:
            register_vector(connection)
            connection.execute('INSERT INTO rag_learning.embedding_sets(dataset_id,manifest) VALUES (%s,%s) ON CONFLICT DO NOTHING',
                               (snapshot.dataset_id, Jsonb(snapshot.manifest)))
            self.verify_manifest(connection, snapshot)
            rows = []
            for chunk in snapshot.data['chunks']:
                metadata = {'source': chunk['source'], 'headingPath': chunk['heading_path'],
                            'startLine': chunk['start_line'], 'endLine': chunk['end_line'],
                            'contentHash': chunk['content_hash'], 'actualModel': snapshot.data['actualModel'],
                            'fileHash': snapshot.data['fileHash'], 'dimensions': 1024}
                rows.append((snapshot.dataset_id, chunk['chunk_id'], chunk['text'], Jsonb(metadata), Vector(chunk['vector'])))
            with connection.cursor() as cursor:
                cursor.executemany('''INSERT INTO rag_learning.document_chunks(dataset_id,chunk_id,document,metadata,embedding)
                    VALUES (%s,%s,%s,%s,%s) ON CONFLICT(dataset_id,chunk_id) DO UPDATE
                    SET document=EXCLUDED.document,metadata=EXCLUDED.metadata,embedding=EXCLUDED.embedding''', rows)
            count = connection.execute('SELECT count(*) FROM rag_learning.document_chunks WHERE dataset_id=%s',
                                       (snapshot.dataset_id,)).fetchone()[0]
            if count != len(rows):
                raise StoreError('数据集记录数异常，本次写入已回滚。')
        return {'datasetId': snapshot.dataset_id, 'count': count, 'dimensions': 1024,
                'model': snapshot.data['actualModel'], 'modelRequests': 0}

    def check_ready(self, snapshot):
        """付费编码前先检查快照确实已完整入库；只读，不启动服务或重建表。"""
        with self.connection() as connection:
            self.verify_manifest(connection, snapshot)
            count = connection.execute('SELECT count(*) FROM rag_learning.document_chunks WHERE dataset_id=%s',
                                       (snapshot.dataset_id,)).fetchone()[0]
            if count != len(snapshot.manifest['chunks']):
                raise StoreError('当前数据集的块数量与快照不一致，请先重新导入；未调用模型。')

    def query(self, snapshot, top_k=3):
        return self.query_vector(snapshot, snapshot.data['query']['text'], snapshot.data['query']['vector'],
                                 snapshot.data['actualModel'], top_k)

    def query_vector(self, snapshot, question, query_vector, actual_model, top_k=3):
        if type(top_k) is not int or not 1 <= top_k <= 100:
            raise StoreError('top-k须为1到100之间的整数。')
        if not isinstance(question, str) or not question.strip():
            raise StoreError('问题不能为空。')
        if actual_model != snapshot.data['actualModel']:
            raise StoreError('问题向量模型与入库实际版本不一致，已停止检索。')
        vector = Vector(list(validate_vector(query_vector, snapshot.data['dimensions'])))
        with self.connection() as connection:
            register_vector(connection)
            self.verify_manifest(connection, snapshot)
            rows = connection.execute('SELECT chunk_id,document,metadata,embedding <=> %s AS distance '
                'FROM rag_learning.document_chunks WHERE dataset_id=%s '
                'ORDER BY embedding <=> %s,chunk_id LIMIT %s', (vector, snapshot.dataset_id, vector, top_k)).fetchall()
        hits = [{'chunkId': row[0], 'document': row[1], 'metadata': row[2],
                 'distance': float(row[3]), 'similarity': 1 - float(row[3])} for row in rows]
        return {'datasetId': snapshot.dataset_id, 'query': question, 'hits': hits, 'modelRequests': 0}
