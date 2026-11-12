"""第二课：查看执行计划，显式执行后观察真实向量和相似度；本命令只生成向量快照。"""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

import httpx

from .chunking import chunk_document
from .embeddings import ArkEmbedder, EmbeddingError, EmbeddingSettings, INSTRUCTIONS, cosine_similarity
from .loading import clean_text, load_text
from .preview import DEFAULT_DOCUMENT

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None, transport=None):
    parser = argparse.ArgumentParser(description='方舟Embedding实验：默认只显示计划，--execute才发送文本。')
    parser.add_argument('file', nargs='?', type=Path, default=DEFAULT_DOCUMENT)
    parser.add_argument('--query', default='验证码多久失效？')
    parser.add_argument('--execute', action='store_true', help='真实调用Embedding，可能产生模型费用')
    parser.add_argument('--max-requests', type=int, default=7, help='本次请求上限，默认7；超过时不发起请求')
    parser.add_argument('--output', type=Path, default=ROOT / '.artifacts/embedding-demo.json')
    args = parser.parse_args(argv)
    embedder = None
    try:
        if not args.query.strip() or args.max_requests < 1:
            raise EmbeddingError('问题不能为空，请求上限须为正整数。')
        loaded = load_text(args.file)
        document = clean_text(loaded)
        chunks = chunk_document(document)
        if not chunks:
            raise EmbeddingError('文档没有可编码的正文分块。')
        settings = EmbeddingSettings.load()
        planned = len(chunks) + 1
        print(f'Base URL：{settings.base_url}')
        print(f'模型：{settings.model}；维度：{settings.dimensions}；文档块：{len(chunks)}；预计请求：{planned}')
        print(f'问题：{args.query}')
        if planned > args.max_requests:
            raise EmbeddingError('预计请求数超过本次上限；请先检查分块，再明确调整--max-requests。')
        if not args.execute:
            print('仅显示计划，未调用模型。确认实验范围后加--execute执行；不自动重试。')
            return 0
        if args.output.exists():
            raise EmbeddingError('结果文件已存在；请用--output指定新的文件，避免覆盖已有实验。')
        encoded, actual_model = [], None
        with httpx.Client(transport=transport, follow_redirects=False) as client:
            embedder = ArkEmbedder(settings, client)
            for number, chunk in enumerate(chunks, 1):
                # 把父标题一起送入Embedding，保留短章节的主题。
                text = ' > '.join(chunk.heading_path) + '\n\n' + chunk.text
                print(f'编码文档块 {number}/{len(chunks)}：' + ' > '.join(chunk.heading_path), flush=True)
                result = embedder.embed(text)
                if actual_model is not None and result.model != actual_model:
                    raise EmbeddingError('本次返回的模型版本不一致，停止混用向量。')
                actual_model = result.model
                encoded.append((chunk, text, result))
            print('编码问题向量…', flush=True)
            query = embedder.embed(args.query)
            if query.model != actual_model:
                raise EmbeddingError('问题与文档的实际模型版本不一致，停止比较。')
        scores = sorted(((cosine_similarity(query.vector, result.vector), chunk)
                         for chunk, _, result in encoded), key=lambda item: (-item[0], item[1].start_offset))
        tokens = [result.total_tokens for _, _, result in encoded] + [query.total_tokens]
        artifact = {'source': loaded.source, 'fileHash': loaded.file_hash,
                    'cleanedHash': document.content_hash, 'requestedModel': settings.model,
                    'actualModel': actual_model, 'baseUrl': settings.base_url, 'dimensions': settings.dimensions,
                    'instructions': INSTRUCTIONS, 'requestCount': embedder.requests_attempted,
                    'totalTokens': sum(tokens) if all(type(value) is int for value in tokens) else None,
                    'query': {'text': args.query, 'vector': query.vector},
                    'chunks': [{**asdict(chunk), 'embeddingText': text, 'vector': result.vector}
                               for chunk, text, result in encoded],
                    'ranking': [{'score': score, 'chunkId': chunk.chunk_id,
                                 'headingPath': chunk.heading_path} for score, chunk in scores]}
        # 只有全部成功才保存；失败不把残缺向量冒充完整实验结果。
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as output:
            json.dump(artifact, output, ensure_ascii=False, indent=2, allow_nan=False)
        print(f'\n完成 {embedder.requests_attempted} 次请求；向量维度 {len(query.vector)}')
        print('问题向量前6项：' + json.dumps(query.vector[:6]))
        for rank, (score, chunk) in enumerate(scores, 1):
            print(f'{rank}. {score:.4f} | ' + ' > '.join(chunk.heading_path)
                  + f' | 原文第{chunk.start_line}–{chunk.end_line}行')
        print('实际总Token：' + (str(artifact['totalTokens']) if artifact['totalTokens'] is not None else '部分或全部未返回'))
        print(f'向量、原文块与来源已保存：{args.output.resolve()}')
        print('这只是一次检索实验；相似度不是正确率，也没有调用生成模型或写入向量数据库。')
        return 0
    except (OSError, ValueError) as exc:
        attempted = embedder.requests_attempted if embedder else 0
        # OSError不透传正文；EmbeddingError与文档读取的ValueError只含安全提示。
        message = str(exc) if isinstance(exc, ValueError) else '本地文件读取或保存失败。'
        print(f'实验未完成：{message} 已尝试请求{attempted}次；未自动重试。', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
