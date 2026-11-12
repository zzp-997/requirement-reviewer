"""Durable application files on PostgreSQL in cloud; unchanged local disk by default.

Paths are logical keys in cloud, never materialized in /tmp. Each write commits
before returning so model checkpoints survive instance replacement.
"""
from contextlib import contextmanager
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
CLOUD_ROOT = Path('/data/requirement-reviewer')
ALLOWED_ROOTS = {'.artifacts', 'knowledge', 'evals'}


def cloud_storage():
    return os.environ.get('RAG_STORAGE', 'local') == 'postgres'


def artifact_path(relative):
    return (CLOUD_ROOT if cloud_storage() else ROOT) / '.artifacts' / relative


def _key(path):
    text = str(path).replace('\\', '/')
    legacy = os.environ.get('RAG_LEGACY_ROOT', '').replace('\\', '/').rstrip('/')
    if text.startswith('ragfile://'):
        relative = text[len('ragfile://'):]
    elif legacy and text.casefold().startswith(legacy.casefold() + '/'):
        relative = text[len(legacy) + 1:]
    else:
        relative = None
    if relative is not None:
        if (relative.split('/')[0] not in ALLOWED_ROOTS or
                any(part in ('', '.', '..') for part in relative.split('/'))):
            raise OSError('应用文件路径无效。')
        return relative
    resolved = Path(path).resolve()
    for root in (CLOUD_ROOT.resolve(), ROOT):
        try:
            relative = resolved.relative_to(root).as_posix()
        except ValueError:
            continue
        if relative.split('/')[0] in ALLOWED_ROOTS and '..' not in relative.split('/'):
            return relative
    raise OSError('文件路径不在应用存储范围内。')


def source_path(source):
    return CLOUD_ROOT / _key(source) if cloud_storage() else Path(source).resolve()


def source_name(path):
    if not cloud_storage():
        return Path(path).resolve().as_posix()
    key = _key(path)
    with connection() as db:
        row = db.execute('SELECT original_source FROM rag_learning.application_files WHERE path=%s', (key,)).fetchone()
    return row[0] if row and row[0] else 'ragfile://' + key


@contextmanager
def connection():
    # Lazy import prevents a cycle with snapshot loading.
    from .rag.pg_store import DatabaseSettings, PGVectorStore
    with PGVectorStore(DatabaseSettings.load()).connection() as db:
        yield db


def read_bytes(path):
    if not cloud_storage():
        return Path(path).read_bytes()
    key = _key(path)
    with connection() as db:
        row = db.execute('SELECT body FROM rag_learning.application_files WHERE path=%s', (key,)).fetchone()
    if row is None:
        raise FileNotFoundError('应用文件不存在。')
    return bytes(row[0])


def read_text(path, encoding='utf-8'):
    return read_bytes(path).decode(encoding)


def exists(path):
    if not cloud_storage():
        return Path(path).exists()
    with connection() as db:
        key = _key(path)
        return db.execute('SELECT 1 FROM rag_learning.application_files WHERE path=%s OR starts_with(path,%s) LIMIT 1', (key, key + '/')).fetchone() is not None


def glob_files(directory, pattern):
    if not cloud_storage():
        return list(Path(directory).glob(pattern))
    prefix = _key(directory).rstrip('/') + '/'
    with connection() as db:
        rows = db.execute('SELECT path FROM rag_learning.application_files WHERE starts_with(path,%s) ORDER BY path', (prefix,)).fetchall()
    # fnmatch '*' spans '/' in Python; explicitly enforce the requested depth.
    return [CLOUD_ROOT / row[0] for row in rows
            if row[0][len(prefix):].count('/') == pattern.count('/')
            and fnmatchcase(row[0][len(prefix):], pattern)]


def write_bytes(path, body, exclusive=False):
    if not isinstance(body, bytes):
        raise TypeError('文件内容须为bytes。')
    if cloud_storage():
        key = _key(path)
        if len(body) > 16 * 1024 * 1024:
            raise OSError('单条应用文件超过16MiB上限。')
        with connection() as db:
            if exclusive:
                result = db.execute('INSERT INTO rag_learning.application_files(path,body) VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING path', (key, body)).fetchone()
                if result is None:
                    raise FileExistsError('应用文件已存在。')
            else:
                db.execute('INSERT INTO rag_learning.application_files(path,body) VALUES (%s,%s) ON CONFLICT(path) DO UPDATE SET body=excluded.body,updated_at=now()', (key, body))
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive:
        with path.open('xb') as target:
            target.write(body)
        return
    temporary = path.with_name(uuid4().hex + '.tmp')
    try:
        temporary.write_bytes(body)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path, value):
    write_bytes(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8'))


def delete(path):
    if not cloud_storage():
        Path(path).unlink(missing_ok=True)
        return
    with connection() as db:
        db.execute('DELETE FROM rag_learning.application_files WHERE path=%s', (_key(path),))


def append_json(path, value):
    body = (json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
    if cloud_storage():
        with connection() as db:
            db.execute('INSERT INTO rag_learning.application_files(path,body) VALUES (%s,%s) ON CONFLICT(path) DO UPDATE SET body=rag_learning.application_files.body || excluded.body,updated_at=now()', (_key(path), body))
    else:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with Path(path).open('ab') as target:
            target.write(body)
