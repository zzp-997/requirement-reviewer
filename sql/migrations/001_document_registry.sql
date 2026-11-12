-- P12-A1：只增加目录表，复用既有embedding_sets/document_chunks，不复制或更新向量。
CREATE TABLE IF NOT EXISTS rag_learning.documents (
    document_id uuid PRIMARY KEY,
    title text NOT NULL,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS rag_learning.document_versions (
    version_id uuid PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES rag_learning.documents(document_id),
    version_number integer NOT NULL CHECK (version_number > 0),
    dataset_id text NOT NULL UNIQUE REFERENCES rag_learning.embedding_sets(dataset_id),
    source text NOT NULL,
    file_hash text NOT NULL,
    cleaned_hash text NOT NULL,
    embedding_profile jsonb NOT NULL,
    chunking_profile jsonb NOT NULL,
    state text NOT NULL DEFAULT 'ready' CHECK (state IN ('ready')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, version_number),
    UNIQUE (document_id, version_id)
);

-- 单独的生效指针：一个逻辑文档最多一个生效版本，且必须属于这个文档。
CREATE TABLE IF NOT EXISTS rag_learning.active_document_versions (
    document_id uuid PRIMARY KEY REFERENCES rag_learning.documents(document_id),
    version_id uuid NOT NULL,
    FOREIGN KEY (document_id, version_id)
        REFERENCES rag_learning.document_versions(document_id, version_id)
);
