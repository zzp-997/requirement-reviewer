from ..storage import append_json, artifact_path
"""只记录请求结果的白名单元数据，不记录文本、向量、密钥或上游正文。"""
import json
import logging
from pathlib import Path
import re
from threading import Lock

LOG_PATH = artifact_path('logs/embedding-requests.jsonl')
_LOCK = Lock()


def safe_identifier(value, secret=''):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,160}', value):
        return None
    if secret and secret in value:
        return None
    return value


def response_identifiers(response, secret):
    data = {}
    try:
        body = response.json()
        if isinstance(body, dict):
            data = body
    except (ValueError, UnicodeError):
        pass
    error = data.get('error')
    if not isinstance(error, dict):
        error = {}
    code = safe_identifier(error.get('code'), secret)
    request_id = next((value for value in (
        safe_identifier(response.headers.get('x-request-id'), secret),
        safe_identifier(data.get('request_id'), secret),
        safe_identifier(error.get('request_id'), secret)) if value), None)
    if not request_id and isinstance(error.get('message'), str):
        # 官方常见错误格式在message末尾携带Request ID；只提取ID，不保存正文。
        match = re.search(r'Request\s*[_ -]?\s*id\s*:\s*([A-Za-z0-9_:/-]{1,160})', error['message'], re.I)
        if match:
            request_id = safe_identifier(match[1], secret)
    return {'providerCode': code, 'requestId': request_id,
            'logId': safe_identifier(response.headers.get('x-tt-logid'), secret)}


def write_embedding_diagnostic(event):
    try:
        with _LOCK:
            append_json(LOG_PATH, event)
    except (OSError, ValueError):
        logging.getLogger(__name__).warning('本次Embedding诊断日志未能写入，未改变请求结果。')


def write_generation_diagnostic(event):
    try:
        path = LOG_PATH.with_name('generation-requests.jsonl')
        with _LOCK:
            append_json(path, event)
    except (OSError, ValueError):
        logging.getLogger(__name__).warning('本次生成诊断日志未能写入，未改变请求结果。')
