"""第四课：只编码新问题，再检索已经入库的文档；不调用生成模型。"""
import argparse
import json
from pathlib import Path
import sys

import httpx

from .embeddings import ArkEmbedder, EmbeddingError, EmbeddingSettings, INSTRUCTIONS
from .diagnostics import write_embedding_diagnostic
from .pg_store import DatabaseSettings, PGVectorStore, ROOT, StoreError, load_snapshot


def validate_query(snapshot, settings, question, top_k):
    if not isinstance(question, str) or not question.strip():
        raise EmbeddingError('问题不能为空。')
    if len(question) > 2000:
        raise EmbeddingError('本课问题长度上限为2000个字符，请缩短问题。')
    if type(top_k) is not int or not 1 <= top_k <= 100:
        raise StoreError('top-k须为1到100之间的整数。')
    settings.validate()
    expected = snapshot.data
    if (settings.model != expected['requestedModel'] or settings.base_url != expected['baseUrl']
            or settings.dimensions != expected['dimensions'] or INSTRUCTIONS != expected['instructions']):
        raise EmbeddingError('当前Embedding配置与入库快照的模型、地址、维度或指令不一致；未调用模型。')


def retrieve(snapshot, store, embedder, question, top_k=3, on_stage=None):
    validate_query(snapshot, embedder.settings, question, top_k)
    # 先查数据库，避免数据库未启动/未入库时先消耗模型额度。
    if on_stage:
        on_stage('database')
    store.check_ready(snapshot)
    if on_stage:
        on_stage('embedding')
    query = embedder.embed(question)
    # 同一别名也可能变更实际模型，必须与入库的实际版本一致。
    if query.model != snapshot.data['actualModel']:
        raise EmbeddingError('问题向量的实际模型版本与入库版本不一致，已停止检索；未重新编码文档。')
    if on_stage:
        on_stage('retrieval')
    result = store.query_vector(snapshot, question, query.vector, query.model, top_k)
    result.update(modelRequests=embedder.requests_attempted, embedding={
        'requestedModel': embedder.settings.model, 'actualModel': query.model,
        'dimensions': len(query.vector), 'totalTokens': query.total_tokens,
        'diagnostic': embedder.last_diagnostic})
    return result


def main(argv=None, transport=None):
    parser = argparse.ArgumentParser(description='新问题语义检索：默认只显示计划，--execute仅编码问题一次。')
    parser.add_argument('question', help='要查找规范的问题')
    parser.add_argument('--snapshot', type=Path, default=ROOT / '.artifacts/embedding-demo.json')
    parser.add_argument('--top-k', type=int, default=3)
    parser.add_argument('--execute', action='store_true', help='真实调用一次Embedding，再查本机数据库')
    parser.add_argument('--output', type=Path, help='可选：保存命中片段和来源，不覆盖已有文件')
    parser.add_argument('--json', action='store_true', help='以JSON输出执行结果')
    args = parser.parse_args(argv)
    embedder = None
    try:
        snapshot = load_snapshot(args.snapshot)
        settings = EmbeddingSettings.load()
        validate_query(snapshot, settings, args.question, args.top_k)
        if args.output and args.output.exists():
            raise StoreError('结果文件已存在；请换一个--output路径，避免覆盖和重复调用。')
        if not args.execute:
            print('问题：' + args.question)
            print(f'计划：只编码问题1次 → pgvector检索Top-{args.top_k}。')
            print(f'模型：{settings.model}；维度：{settings.dimensions}；文档不重新编码。')
            print('未调用模型、未连接数据库、未写文件。加--execute才执行；没有自动重试。')
            return 0
        store = PGVectorStore(DatabaseSettings.load())
        with httpx.Client(transport=transport, follow_redirects=False) as client:
            embedder = ArkEmbedder(settings, client, recorder=write_embedding_diagnostic)
            result = retrieve(snapshot, store, embedder, args.question, args.top_k)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open('x', encoding='utf-8') as output:
                json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print('问题：' + result['query'])
            for rank, hit in enumerate(result['hits'], 1):
                metadata = hit['metadata']
                print(f"\n{rank}. 相似度 {hit['similarity']:.4f} | " + ' > '.join(metadata['headingPath']))
                print(f"来源：{metadata['source']}，第{metadata['startLine']}–{metadata['endLine']}行")
                print(hit['document'])
            if not result['hits']:
                print('当前数据集中没有可返回的片段。')
            print(f"\nEmbedding请求：{result['modelRequests']}次；实际模型：{result['embedding']['actualModel']}；"
                  f"维度：{result['embedding']['dimensions']}；Token：{result['embedding']['totalTokens']}。")
            print('这些是检索候选，不是生成答案；资料库无答案时，也可能返回相近片段。')
            if args.output:
                print('结果已保存：' + str(args.output.resolve()))
        return 0
    except (EmbeddingError, StoreError, OSError) as error:
        message = str(error) if isinstance(error, (EmbeddingError, StoreError)) else '本地文件读取或保存失败。'
        attempted = embedder.requests_attempted if embedder else 0
        print(f'检索未完成：{message} 已尝试Embedding请求{attempted}次。', file=sys.stderr)
        if isinstance(error, EmbeddingError) and error.diagnostic:
            print('脱敏诊断：' + json.dumps(error.diagnostic, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
