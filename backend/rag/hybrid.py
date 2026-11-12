"""P13-B：同一生效快照的向量/BM25召回与RRF；不直接相加原始分数。"""
from .bm25 import BM25Index, corpus_fingerprint
from .pg_store import StoreError
from .retrieval import retrieve
from .reranking import plan as rerank_plan

RRF_K = 60


def reciprocal_rank_fusion(vector_hits, bm25_hits):
    merged = {}
    for branch, hits in (('vector',vector_hits),('bm25',bm25_hits)):
        seen = set()
        for rank, hit in enumerate(hits,1):
            key = (hit['datasetId'],hit['chunkId'])
            if key in seen:
                raise StoreError('召回分支包含重复块，未融合。')
            seen.add(key)
            if key in merged:
                existing = merged[key]
                if (existing['document'] != hit['document'] or any(
                    existing['metadata'][k] != hit['metadata'][k]
                    for k in ('source','documentId','versionId'))):
                    raise StoreError('分支块身份或内容不一致，未融合。')
            else:
                merged[key] = {**hit,'rrfScore':0.0,'vectorRank':None,'bm25Rank':None}
            value = merged[key]
            value[branch+'Rank'] = rank
            value['rrfScore'] += 1/(RRF_K+rank)
            if branch == 'bm25':
                value['bm25Score'] = hit['bm25Score']
                value['matchedTokens'] = hit['matchedTokens']
    hits = sorted(merged.values(),key=lambda h:(-h['rrfScore'],h['datasetId'],h['chunkId']))
    return [{**hit,'fusionRank':rank} for rank,hit in enumerate(hits,1)]


def retrieve_hybrid(snapshots,store,embedder,question,top_k,candidate_k,snapshot_provider,on_stage=None,reranker=None,max_rerank_requests=0):
    if type(candidate_k) is not int or not 10 <= candidate_k <= 20:
        raise StoreError('每路候选数须为10–20。')
    candidates = max(top_k,candidate_k)
    index = BM25Index(snapshots)
    def check_scope():
        if corpus_fingerprint(snapshot_provider()) != index.fingerprint:
            raise StoreError('检索期间生效规范已变化，未返回过期融合结果；请重新发起。')
    check_scope()  # 付费前先拒绝已经过期的生效范围。
    result = retrieve(snapshots[0],store,embedder,question,candidates,on_stage)
    if on_stage:on_stage('bm25')
    lexical = index.search(question,candidates)
    if on_stage:on_stage('fusion')
    fused = reciprocal_rank_fusion(result['hits'],lexical['hits'])
    check_scope()
    def summary(hit):
        return {**{k:hit[k] for k in ('datasetId','chunkId','fusionRank','vectorRank','bm25Rank','rrfScore') if k in hit},
                'source':hit['metadata']['source'],'startLine':hit['metadata']['startLine'],
                'versionNumber':hit['metadata']['versionNumber']}
    result['retrievalDetails'] = {
        'mode':'hybrid-rrf','rrfK':RRF_K,'requestedCandidateK':candidate_k,'candidateK':candidates,'topK':top_k,
        'scopeFingerprint':index.fingerprint,'bm25Configuration':lexical['configuration'],
        'vectorCandidates':[{'datasetId':h['datasetId'],'chunkId':h['chunkId'],'rank':i,
                             'similarity':h['similarity']} for i,h in enumerate(result['hits'],1)],
        'bm25Candidates':[{'datasetId':h['datasetId'],'chunkId':h['chunkId'],'rank':h['rank'],
                           'bm25Score':h['bm25Score']} for h in lexical['hits']],
        'fusedCandidates':[summary(h) for h in fused], 'queryTokens':lexical['queryTokens']}
    result['hits'] = fused[:top_k]
    if reranker is not None:
        if on_stage:on_stage('rerank')
        check_scope()
        if fused:
            top_n=min(top_k,len(fused))
            confirmation=rerank_plan(question,fused,top_n,reranker.settings)
            ranked=reranker.rerank(question,fused,top_n,confirmation['planHash'],max_rerank_requests)
            check_scope()
            result['hits']=ranked['hits']
            result['rerankDetails']={**ranked['rerank'],'status':'completed',
                'candidates':[{**summary(h),'rerankRank':h['rerankRank'],'rerankScore':h['rerankScore']} for h in ranked['rerankedCandidates']]}
            result['rerankRequests']=ranked['rerankRequests']
        else:
            result['rerankDetails']={'status':'skipped-empty','inputCount':0,'topN':top_k}
            result['rerankRequests']=0
    return result
