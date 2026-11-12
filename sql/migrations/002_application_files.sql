-- Durable private originals, checkpoints, review/evaluation records.
-- Kept in the same database as pgvector; never served as public assets.
CREATE TABLE IF NOT EXISTS rag_learning.application_files (
    path text PRIMARY KEY CHECK (path !~ '(^/|(^|/)\.\.(/|$))'),
    body bytea NOT NULL CHECK (octet_length(body) <= 16777216),
    original_source text,
    updated_at timestamptz NOT NULL DEFAULT now()
);
