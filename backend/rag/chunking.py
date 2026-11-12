"""通用标题分块：不依赖业务词表、条款编号、版本或基线格式。"""
from bisect import bisect_right
from dataclasses import asdict, dataclass
import hashlib
import re

from .loading import CleanedDocument

CHUNKER_VERSION = 'heading-char-v2-generic'


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    source: str
    heading_path: tuple[str, ...]
    text: str
    char_count: int
    start_line: int
    end_line: int
    start_offset: int
    end_offset: int
    content_hash: str

    def to_dict(self):
        return asdict(self)


def chunk_document(document: CleanedDocument, chunk_size=400, overlap=60) -> list[Chunk]:
    """参数以字符计数。短章节整体保留，长章节优先找段落/句子边界。"""
    if type(chunk_size) is not int or type(overlap) is not int or chunk_size < 1 or not 0 <= overlap < chunk_size:
        raise ValueError('chunk_size须为正整数，overlap须满足0 <= overlap < chunk_size。')
    text = document.text
    if not text:
        return []
    line_starts = [0] + [match.end() for match in re.finditer('\n', text)]
    sections, stack = [], []
    previous, heading_path = 0, ()
    for match in re.finditer(r'^(#{1,6})[ \t]+([^\n]+)$', text, re.M):
        if match.start() > previous:
            sections.append((previous, match.start(), heading_path))
        level, title = len(match.group(1)), match.group(2).strip()
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        heading_path = tuple(title for _, title in stack)
        previous = match.start()
    sections.append((previous, len(text), heading_path))

    chunks = []
    for section_start, section_end, heading_path in sections:
        # 无正文的父标题由子章节的heading_path承载，不单独制造只有标题的块。
        body = re.sub(r'(?m)^#{1,6}[ \t]+[^\n]*', '', text[section_start:section_end])
        body = re.sub(r'(?m)^\s*[-*_]{3,}\s*$', '', body)
        if not body.strip():
            continue
        cursor = section_start
        while cursor < section_end:
            end = min(cursor + chunk_size, section_end)
            if end < section_end:
                minimum = cursor + max(chunk_size // 2, overlap + 1)
                for pattern in (r'\n\n', r'[。！？；]\s*', r'\n'):
                    boundaries = [match.end() for match in re.finditer(pattern, text[cursor:end])
                                  if cursor + match.end() >= minimum]
                    if boundaries:
                        end = cursor + boundaries[-1]
                        break
            start, trimmed_end = cursor, end
            while start < trimmed_end and text[start].isspace():
                start += 1
            while trimmed_end > start and text[trimmed_end - 1].isspace():
                trimmed_end -= 1
            if start < trimmed_end:
                content = text[start:trimmed_end]
                identity = f'{document.original.document_id}:{document.content_hash}:{CHUNKER_VERSION}:{chunk_size}:{overlap}:{start}:{trimmed_end}'
                chunks.append(Chunk(
                    hashlib.sha256(identity.encode()).hexdigest(), document.original.document_id,
                    document.original.source, heading_path, content, len(content),
                    document.line_numbers[bisect_right(line_starts, start) - 1],
                    document.line_numbers[bisect_right(line_starts, trimmed_end - 1) - 1],
                    start, trimmed_end, hashlib.sha256(content.encode()).hexdigest()))
            if end >= section_end:
                break
            cursor = end - overlap
    return chunks
