"""Preview an exported candidate pool; explicit execution sends one cloud rerank batch."""
import argparse,json
from pathlib import Path
import sys
import httpx

from ..document_registry import DocumentRegistry
from .bm25 import BM25Index,corpus_fingerprint
from .pg_store import StoreError
from .reranking import RerankSettings,RerankError,create_reranker,plan


def resolve_export(data,registry):
    snapshots=registry.snapshots()
    index=BM25Index(snapshots)
    details=data.get('retrievalDetails')
    if details and details.get('scopeFingerprint')!=index.fingerprint:
        raise RerankError('导出候选的生效范围已变化；不使用过期候选。')
    refs=details.get('fusedCandidates') if details else data.get('hits')
    if not isinstance(refs,list) or not 1<=len(refs)<=40:
        raise RerankError('导出文件须包含1–40个真实候选。')
    by_key={(h['datasetId'],h['chunkId']):h for h in index.documents}
    candidates=[]
    for ref in refs:
        try:
            hit=by_key[(ref['datasetId'],ref['chunkId'])]
            # Vector exports have full hit metadata; reject older identities as well.
            if not details and (ref['document']!=hit['document'] or ref['metadata']['versionId']!=hit['metadata']['versionId']):
                raise ValueError()
            candidates.append(hit)
        except (KeyError,TypeError,ValueError):
            raise RerankError('候选不存在、未生效或与当前块不一致；未发送。') from None
    return candidates,index.fingerprint


def main(argv=None,registry=None,transport=None):
    parser=argparse.ArgumentParser(description='默认只预览；执行最多1次云重排，0Embedding/生成。')
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--top-n',type=int,default=3)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--confirmed-hash')
    parser.add_argument('--max-requests',type=int,default=0)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args(argv);reranker=None
    try:
        if args.input.stat().st_size>4*1024*1024:raise RerankError('导出JSON最多4MiB。')
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RerankError('输出文件已存在或父目录不存在；请更换路径。')
        data=json.loads(args.input.read_text(encoding='utf-8-sig'))
        if not isinstance(data,dict):raise RerankError('导出JSON须为对象。')
        settings=RerankSettings.load();registry=registry or DocumentRegistry()
        candidates,scope=resolve_export(data,registry)
        current=plan(data.get('query'),candidates,args.top_n,settings)
        if not args.execute:
            print(json.dumps(current,ensure_ascii=False,indent=2));return 0
        # Re-read immediately before the separately confirmed paid request.
        if corpus_fingerprint(registry.snapshots())!=scope:raise RerankError('生效范围已变化，未发送。')
        with httpx.Client(transport=transport,follow_redirects=False,trust_env=True) as client:
            reranker=create_reranker(settings,client)
            result=reranker.rerank(data.get('query'),candidates,args.top_n,args.confirmed_hash,args.max_requests)
        if corpus_fingerprint(registry.snapshots())!=scope:
            raise RerankError('重排期间生效范围已变化；请求已尝试1次，结果未采用。',1)
        result['scopeFingerprint']=scope
        if args.output:
            with args.output.open('x',encoding='utf-8') as output:json.dump(result,output,ensure_ascii=False,indent=2,allow_nan=False)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (RerankError,StoreError,OSError,ValueError,TypeError) as error:
        message=str(error) if isinstance(error,(RerankError,StoreError)) else '导出文件或输出路径不可用，或JSON格式无效。'
        requests=reranker.requests_attempted if reranker else getattr(error,'requests',0)
        print(json.dumps({'error':message,'rerankRequests':requests,'modelRequests':0,'generationRequests':0},ensure_ascii=False),file=sys.stderr)
        return 2


if __name__=='__main__':raise SystemExit(main())
