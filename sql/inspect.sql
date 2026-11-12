-- 在 DBeaver 的 rag_learning 连接中逐条执行；全部为只读查询。
SELECT current_database(), current_user, version();

SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';

SELECT dataset_id, count(*) AS chunk_count,
       min(vector_dims(embedding)) AS min_dimensions,
       max(vector_dims(embedding)) AS max_dimensions
FROM rag_learning.document_chunks GROUP BY dataset_id;

SELECT chunk_id, document,
       metadata->'headingPath' AS heading_path,
       metadata->>'source' AS source,
       metadata->>'startLine' AS start_line,
       metadata->>'endLine' AS end_line,
       metadata->>'actualModel' AS embedding_model,
       vector_dims(embedding) AS dimensions
FROM rag_learning.document_chunks
ORDER BY (metadata->>'startLine')::integer;

SELECT dataset_id, manifest->>'actualModel' AS embedding_model,
       manifest->>'fileHash' AS source_hash, created_at
FROM rag_learning.embedding_sets ORDER BY created_at;

-- 看一个块的向量开头；完整 embedding 列可在数据表中打开查看。
SELECT chunk_id, left(embedding::text, 160) AS vector_preview
FROM rag_learning.document_chunks LIMIT 1;

-- 第十课：按来源查看已入库的文档和块数，不调用模型。
SELECT metadata->>'source' AS source, count(*) AS chunks,
       min(vector_dims(embedding)) AS dimensions
FROM rag_learning.document_chunks GROUP BY metadata->>'source' ORDER BY source;
