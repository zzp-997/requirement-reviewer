"""Explicit additive schema installation for the deployment build, never a request."""
from pathlib import Path
from .rag.pg_store import PGVectorStore, DatabaseSettings


def initialize_cloud():
    root = Path(__file__).resolve().parents[1]
    store = PGVectorStore(DatabaseSettings.load())
    with store.connection() as db:
        for relative in ('sql/pgvector.sql', 'sql/migrations/001_document_registry.sql',
                         'sql/migrations/002_application_files.sql',
                         'sql/migrations/003_knowledge_transfers.sql'):
            db.execute((root / relative).read_text(encoding='utf-8'))
        row = db.execute("SELECT format_type(atttypid,atttypmod) FROM pg_attribute WHERE attrelid='rag_learning.document_chunks'::regclass AND attname='embedding'").fetchone()
        if not row or row[0] != 'vector(1024)':
            raise ValueError('向量表结构不一致，停止初始化。')
    return {'schemaReady': True, 'dimensions': 1024, 'modelRequests': 0}


def build_initialize():
    """Deployment-only initialization; print categories, never connection values."""
    import os
    import psycopg
    settings = DatabaseSettings.load()
    print({'databaseUrlConfigured': bool(os.environ.get('DATABASE_URL')),
           'cloudStorageConfigured': os.environ.get('RAG_STORAGE') == 'postgres',
           'remoteDatabase': settings.host not in ('localhost','127.0.0.1'),
           'tlsRequired': settings.sslmode in ('require','verify-ca','verify-full')})
    try:
        return initialize_cloud()
    except ValueError:
        # A separate connectivity probe supplies a non-sensitive diagnosis.
        try:
            with psycopg.connect(settings.dsn, sslmode=settings.sslmode, connect_timeout=15):
                pass
        except psycopg.Error as error:
            message = str(error).lower()
            category = ('authentication' if 'password authentication' in message else
                        'dns' if 'translate host' in message or 'resolve' in message else
                        'timeout' if 'timeout' in message else
                        'tls' if 'ssl' in message or 'tls' in message else
                        'connection-rejected')
            print({'databaseConnectionFailure': category})
        raise


if __name__ == '__main__':
    import json
    print(json.dumps(build_initialize()))
