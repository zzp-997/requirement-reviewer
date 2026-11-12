"""本机MD/TXT上传草稿：校验、暂存和预览，不依赖模型或数据库。"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from uuid import uuid4
from .storage import artifact_path, cloud_storage, delete, glob_files, read_bytes, read_text, source_name, write_bytes, write_json

from .rag.chunking import CHUNKER_VERSION, chunk_document
from .rag.loading import clean_text, load_bytes

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 2 * 1024 * 1024
MAX_CHUNKS = 500


class UploadError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def validate_parameters(chunk_size, overlap):
    if type(chunk_size) is not int or not 100 <= chunk_size <= 2000:
        raise UploadError('块长度须为100–2000个字符。')
    if type(overlap) is not int or not 0 <= overlap <= min(500, chunk_size // 2):
        raise UploadError('重叠须为非负整数，不超过500个字符且不超过块长度的一半。')


def valid_filename(filename):
    if (not isinstance(filename, str) or not 1 <= len(filename) <= 120
            or filename != filename.strip() or filename.endswith('.')
            or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', filename)):
        raise UploadError('文件名无效，请使用不含路径和特殊字符的文件名。')
    path = Path(filename)
    if path.suffix.lower() not in ('.md', '.txt'):
        raise UploadError('当前支持UTF-8编码的Markdown（.md）和TXT（.txt）文件。')
    if re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])', path.stem, re.I):
        raise UploadError('该文件名在Windows中不可用，请重命名后上传。')
    return filename


class UploadStore:
    def __init__(self, directory=None):
        self.directory = Path(directory or artifact_path('uploads'))

    def _directory(self, upload_id):
        if not isinstance(upload_id, str) or not re.fullmatch(r'[a-f0-9]{32}', upload_id):
            raise UploadError('预览草稿ID无效。', 404)
        return self.directory / upload_id

    @staticmethod
    def _metadata(metadata):
        return {key: metadata[key] for key in ('uploadId','fileName','byteSize','fileHash',
                                               'createdAt','updatedAt','chunkSize','overlap')}

    def _preview(self, metadata, raw, chunk_size, overlap):
        validate_parameters(chunk_size, overlap)
        if len(raw) > MAX_BYTES:
            raise UploadError('单个文件最多2MiB，请先缩小文件。', 413)
        filename = valid_filename(metadata['fileName'])
        source = source_name(self._directory(metadata['uploadId']) / filename)
        try:
            loaded = load_bytes(raw, source)
            cleaned = clean_text(loaded)
            if len(cleaned.text) > MAX_CHUNKS * chunk_size:
                raise UploadError('文档超过本课500块的预览范围，请增大块长度或缩小文件。')
            chunks = chunk_document(cleaned, chunk_size, overlap)
        except UnicodeDecodeError:
            raise UploadError('文件不是有效的UTF-8文本，请另存为UTF-8后上传。') from None
        except ValueError as error:
            if isinstance(error, UploadError):
                raise
            raise UploadError(str(error)) from None
        if not chunks:
            raise UploadError('文档没有可预览的正文；只有标题或空白内容不能建库。')
        if len(chunks) > MAX_CHUNKS:
            raise UploadError('分块超过500块，请增大块长度、减小重叠或缩小文件。')
        if metadata.get('fileHash') and loaded.file_hash != metadata['fileHash']:
            raise UploadError('暂存原文与上传时的哈希不一致，已停止预览，请重新上传。', 409)
        return {'uploadId': metadata['uploadId'], 'fileName': filename, 'source': loaded.source,
            'byteSize': len(raw), 'fileHash': loaded.file_hash, 'documentId': loaded.document_id,
            'status': 'preview_only', 'indexed': False, 'modelRequests': 0, 'generationRequests': 0,
            'createdAt': metadata['createdAt'], 'chunkerVersion': CHUNKER_VERSION,
            'lengthUnit': 'characters', 'chunkSize': chunk_size, 'overlap': overlap,
            'originalChars': len(loaded.text), 'cleanedChars': len(cleaned.text),
            'originalText': loaded.text, 'cleanedText': cleaned.text,
            'cleanedLineToOriginalLine': list(cleaned.line_numbers), 'cleanedHash': cleaned.content_hash,
            'chunkCount': len(chunks), 'chunks': [chunk.to_dict() for chunk in chunks]}

    def _save_metadata(self, metadata):
        directory = self._directory(metadata['uploadId'])
        try:
            write_json(directory / 'metadata.json', metadata)
        except OSError:
            raise UploadError('预览草稿未能保存，请检查本机目录权限。', 503) from None

    def create(self, filename, raw, chunk_size=400, overlap=60):
        filename = valid_filename(filename)
        now = datetime.now(timezone.utc).isoformat()
        metadata = {'uploadId': uuid4().hex, 'fileName': filename, 'byteSize': len(raw),
                    'createdAt': now, 'updatedAt': now, 'chunkSize': chunk_size, 'overlap': overlap}
        result = self._preview(metadata, raw, chunk_size, overlap)
        metadata['fileHash'] = result['fileHash']
        directory = self._directory(metadata['uploadId'])
        created = False
        try:
            if not cloud_storage():
                directory.mkdir(parents=True, exist_ok=False)
            created = True
            write_bytes(directory / filename, raw, exclusive=True)
            self._save_metadata(metadata)
        except (OSError, UploadError) as error:
            if created:
                # 只清理本次新建的草稿文件，不操作用户的原始文件。
                for item in (directory / filename, directory / 'metadata.json'):
                    try:
                        delete(item)
                    except OSError:
                        pass
                try:
                    if not cloud_storage():
                        directory.rmdir()
                except OSError:
                    pass
            if isinstance(error, UploadError):
                raise
            raise UploadError('上传草稿未能保存，请检查本机目录权限。', 503) from None
        return result

    def read(self, upload_id, chunk_size=None, overlap=None):
        directory = self._directory(upload_id)
        try:
            metadata = json.loads(read_text(directory / 'metadata.json'))
            if metadata['uploadId'] != upload_id:
                raise UploadError('草稿元数据不一致，请重新上传。', 409)
            filename = valid_filename(metadata['fileName'])
            raw = read_bytes(directory / filename)
            result = self._preview(metadata, raw, metadata['chunkSize'] if chunk_size is None else chunk_size,
                                   metadata['overlap'] if overlap is None else overlap)
        except (OSError, KeyError, ValueError) as error:
            if isinstance(error, UploadError):
                raise
            raise UploadError('预览草稿不存在或暂不可读。', 404) from None
        if chunk_size is not None or overlap is not None:
            metadata.update(chunkSize=result['chunkSize'], overlap=result['overlap'], updatedAt=datetime.now(timezone.utc).isoformat())
            self._save_metadata(metadata)
        return result

    def list(self):
        drafts = []
        for path in glob_files(self.directory, '*/metadata.json'):
            try:
                metadata = json.loads(read_text(path))
                if self._directory(metadata['uploadId']) != path.parent:
                    continue
                valid_filename(metadata['fileName'])
                drafts.append({**self._metadata(metadata), 'status':'preview_only','indexed':False})
            except (OSError, KeyError, ValueError):
                continue
        drafts.sort(key=lambda item: item['updatedAt'], reverse=True)
        return {'drafts': drafts[:20], 'total': len(drafts)}
