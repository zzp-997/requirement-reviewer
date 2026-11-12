"""独立离线命令；不加载模型配置、不启动Web服务、不写入向量库。"""
import argparse
import json
from pathlib import Path
import sys

from .chunking import CHUNKER_VERSION, chunk_document
from .loading import clean_text, load_text

DEFAULT_DOCUMENT = Path(__file__).resolve().parents[2] / 'knowledge' / '找回密码规范.md'


def main(argv=None):
    parser = argparse.ArgumentParser(description='MD/TXT读取、清洗与分块预览；不调用模型。')
    parser.add_argument('file', type=Path, nargs='?', default=DEFAULT_DOCUMENT)
    parser.add_argument('--chunk-size', type=int, default=400, help='每块最多字符数，不是token；默认400')
    parser.add_argument('--overlap', type=int, default=60, help='同一长章节内的重叠字符数，默认60')
    parser.add_argument('--show-original', action='store_true', help='显示读取结果与清洗结果的原文行号')
    parser.add_argument('--json', action='store_true', help='输出原文、清洗文本、行号映射和分块JSON')
    args = parser.parse_args(argv)
    try:
        loaded = load_text(args.file)
        cleaned = clean_text(loaded)
        chunks = chunk_document(cleaned, args.chunk_size, args.overlap)
    except (OSError, ValueError) as exc:
        print(f'预览失败：{exc}', file=sys.stderr)
        return 2
    result = {'source': loaded.source, 'documentId': loaded.document_id,
              'fileHash': loaded.file_hash, 'cleanedHash': cleaned.content_hash,
              'chunkerVersion': CHUNKER_VERSION, 'lengthUnit': 'characters',
              'chunkSize': args.chunk_size, 'overlap': args.overlap,
              'originalChars': len(loaded.text), 'cleanedChars': len(cleaned.text),
              'originalText': loaded.text, 'cleanedText': cleaned.text,
              'cleanedLineToOriginalLine': cleaned.line_numbers,
              'chunkCount': len(chunks), 'chunks': [chunk.to_dict() for chunk in chunks]}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print(f'文件：{loaded.source}\n程序生成的来源ID：{loaded.document_id}')
    print(f'读取 {len(loaded.text)} 字符 → 清洗 {len(cleaned.text)} 字符 → {len(chunks)} 块')
    print(f'每块最多 {args.chunk_size} 字符；长章节重叠 {args.overlap} 字符；不调用模型。')
    if args.show_original:
        print('\n=== 读取结果（原文行号） ===')
        for number, line in enumerate(loaded.text.split('\n'), 1):
            print(f'{number:>3} | {line}')
        print('\n=== 清洗结果（对应原文行号） ===')
        for number, line in zip(cleaned.line_numbers, cleaned.text.split('\n')):
            print(f'{number:>3} | {line}')
    for number, chunk in enumerate(chunks, 1):
        print(f'\n--- Chunk {number} | {chunk.char_count}字符 | 原文第{chunk.start_line}–{chunk.end_line}行 ---')
        print('标题路径：' + (' > '.join(chunk.heading_path) or '正文'))
        print(f'Chunk ID：{chunk.chunk_id[:16]}\n{chunk.text}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
