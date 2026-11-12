from ..storage import read_bytes, source_name, source_path
"""读取普通UTF-8 Markdown/TXT；来源ID由程序生成，不要求业务文档填写元信息。"""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re


@dataclass(frozen=True)
class LoadedDocument:
    source: str
    text: str
    document_id: str
    file_hash: str


@dataclass(frozen=True)
class CleanedDocument:
    original: LoadedDocument
    text: str
    line_numbers: tuple[int, ...]
    content_hash: str


def load_text(path: Path) -> LoadedDocument:
    path = source_path(path)
    if path.suffix.lower() not in {'.md', '.txt'}:
        raise ValueError('当前仅支持UTF-8编码的.md和.txt文件。')
    return load_bytes(read_bytes(path), source_name(path))


def load_bytes(raw: bytes, source: str) -> LoadedDocument:
    """上传文件与本机文件共享同一读取逻辑，不依赖文件已经写入磁盘。"""
    if Path(source).suffix.lower() not in {'.md', '.txt'}:
        raise ValueError('当前仅支持UTF-8编码的.md和.txt文件。')
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('学习预览单文件最多2MiB，请先选择较小文件。')
    text = raw.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
    if not text.strip():
        raise ValueError('文档为空，请保存文档内容后再预览。')
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', text):
        raise ValueError('文件包含非文本控制字符，请检查文件格式。')
    document_id = 'DOC-' + hashlib.sha256(source.encode()).hexdigest()[:16]
    return LoadedDocument(source, text, document_id, hashlib.sha256(raw).hexdigest())


def clean_text(document: LoadedDocument) -> CleanedDocument:
    """只整理空白；保留缩进、数字、单位、重复业务句和原文行号。"""
    lines, numbers = [], []
    for number, line in enumerate(document.text.split('\n'), 1):
        line = line.rstrip(' \t')
        if not line.strip():
            if not lines or not lines[-1]:
                continue
            line = ''
        lines.append(line)
        numbers.append(number)
    while lines and not lines[-1]:
        lines.pop()
        numbers.pop()
    text = '\n'.join(lines)
    return CleanedDocument(document, text, tuple(numbers), hashlib.sha256(text.encode()).hexdigest())
