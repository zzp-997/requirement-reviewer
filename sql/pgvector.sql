-- 第三课：在DBeaver里也可以阅读和执行。此脚本不删除已有数据。
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS rag_learning;

CREATE TABLE IF NOT EXISTS rag_learning.embedding_sets (
    dataset_id text PRIMARY KEY,
    manifest jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS rag_learning.document_chunks (
    dataset_id text NOT NULL REFERENCES rag_learning.embedding_sets(dataset_id),
    chunk_id text NOT NULL,
    document text NOT NULL,
    metadata jsonb NOT NULL,
    embedding vector(1024) NOT NULL,
    PRIMARY KEY (dataset_id, chunk_id)
);

-- 本课只有6个块，先使用精确余弦检索，暂不创建HNSW索引。
