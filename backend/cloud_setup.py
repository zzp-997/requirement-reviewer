"""Explicit additive schema installation; never invoked by a request or build."""
from pathlib import Path
from .rag.pg_store import PGVectorStore, DatabaseSettings


def initialize_cloud():
    root = Path(__file__).resolve().parents[1]
    store = PGVectorStore(DatabaseSettings.load())
    with store.connection() as db:
        for relative in ('sql/pgvector.sql', 'sql/migrations/001_document_registry.sql',
                         'sql/migrations/002_application_files.sql'):
            db.execute((root / relative).read_text(encoding='utf-8'))
        row = db.execute("SELECT format_type(atttypid,atttypmod) FROM pg_attribute WHERE attrelid='rag_learning.document_chunks'::regclass AND attname='embedding'").fetchone()
        if not row or row[0] != 'vector(1024)':
            raise ValueError('向量表结构不一致，停止初始化。')
    return {'schemaReady': True, 'dimensions': 1024, 'modelRequests': 0}


if __name__ == '__main__':
    import json
    print(json.dumps(initialize_cloud()))
