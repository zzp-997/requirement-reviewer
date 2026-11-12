-- P12-A1：只读检查目录，不调用模型。
SELECT d.document_id,d.title,d.status,v.version_id,v.version_number,v.dataset_id,
       a.version_id=v.version_id AS is_active,
       (SELECT count(*) FROM rag_learning.document_chunks c WHERE c.dataset_id=v.dataset_id) AS chunks
FROM rag_learning.documents d JOIN rag_learning.document_versions v USING(document_id)
LEFT JOIN rag_learning.active_document_versions a USING(document_id)
ORDER BY d.title,v.version_number;

SELECT migration_id,checksum,applied_at FROM rag_learning.schema_migrations;
