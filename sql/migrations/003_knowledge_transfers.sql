-- Audit for explicit private knowledge transfers; no model activity.
CREATE TABLE IF NOT EXISTS rag_learning.knowledge_transfers (
    bundle_digest text PRIMARY KEY CHECK (bundle_digest ~ '^[0-9a-f]{64}$'),
    report jsonb NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now()
);
