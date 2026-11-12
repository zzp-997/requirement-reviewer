"""本地向量入库与检索；只使用已有向量，不读取方舟密钥或请求模型。"""
import argparse
import json
from pathlib import Path
import sys

from .pg_store import DatabaseSettings, PGVectorStore, ROOT, StoreError, load_snapshot


def main(argv=None):
    parser = argparse.ArgumentParser(description='pgvector学习：初始化、导入已有向量、用已有问题向量检索。')
    parser.add_argument('action', choices=('init', 'import', 'query'))
    parser.add_argument('--snapshot', type=Path, default=ROOT / '.artifacts/embedding-demo.json')
    parser.add_argument('--top-k', type=int, default=3)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        store = PGVectorStore(DatabaseSettings.load())
        if args.action == 'init':
            result = store.initialize()
        else:
            snapshot = load_snapshot(args.snapshot)
            result = store.import_snapshot(snapshot) if args.action == 'import' else store.query(snapshot, args.top_k)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.action == 'init':
            print(f"pgvector {result['version']}已就绪，向量列为vector(1024)。")
        elif args.action == 'import':
            print(f"入库成功：{result['count']}条，{result['dimensions']}维；模型：{result['model']}。")
            print('重复导入使用同一组ID，不增加重复记录。新增模型请求：0。')
        else:
            print('问题：' + result['query'])
            for rank, hit in enumerate(result['hits'], 1):
                metadata = hit['metadata']
                print(f"\n{rank}. 相似度 {hit['similarity']:.4f}，余弦距离 {hit['distance']:.4f}")
                print(' > '.join(metadata['headingPath']) + f" | 原文第{metadata['startLine']}–{metadata['endLine']}行")
                print(hit['document'])
            print('\n新增模型请求：0。当前检索的是快照中已保存的问题；新问题需要另行生成问题向量。')
        return 0
    except (StoreError, OSError) as error:
        print(str(error) if isinstance(error, StoreError) else '本地快照或SQL文件读取失败。', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
