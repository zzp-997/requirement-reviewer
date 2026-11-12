"""方舟Agent Plan向量模型的纯文本接入；每次请求只编码一个文本，不自动重试。"""
from dataclasses import dataclass, field
import math
import hashlib
import json
from datetime import datetime, timezone
from time import perf_counter
import os
from pathlib import Path

from dotenv import dotenv_values
import httpx

from .diagnostics import response_identifiers, safe_identifier

ROOT = Path(__file__).resolve().parents[2]
INSTRUCTIONS = 'Target_modality: text.\nInstruction:Represent the text for semantic retrieval.\nQuery:'


class EmbeddingError(ValueError):
    """可展示的错误及脱敏诊断；不包含请求头和上游原始正文。"""

    def __init__(self, message, diagnostic=None):
        super().__init__(message)
        self.diagnostic = diagnostic


@dataclass(frozen=True)
class EmbeddingSettings:
    api_key: str = field(default='', repr=False)
    model: str = 'doubao-embedding-vision'
    base_url: str = 'https://ark.cn-beijing.volces.com/api/plan/v3'
    dimensions: int = 1024
    timeout_seconds: float = 30

    @classmethod
    def load(cls, path=None):
        values = {**dotenv_values(path or ROOT / '.env'), **os.environ}
        try:
            result = cls(api_key=(values.get('ARK_API_KEY') or '').strip(),
                         model=(values.get('ARK_EMBEDDING_MODEL', 'doubao-embedding-vision') or '').strip(),
                         base_url=(values.get('ARK_BASE_URL', 'https://ark.cn-beijing.volces.com/api/plan/v3') or '').strip().rstrip('/'),
                         dimensions=int(values.get('ARK_EMBEDDING_DIMENSIONS', '1024')),
                         timeout_seconds=float(values.get('ARK_TIMEOUT_SECONDS', '30')))
        except (TypeError, ValueError):
            raise EmbeddingError('请检查Embedding维度和超时配置的数值格式。') from None
        result.validate()
        return result

    def validate(self):
        if self.base_url != 'https://ark.cn-beijing.volces.com/api/plan/v3':
            raise EmbeddingError('本项目使用Agent Plan专属Base URL，不能混用普通方舟或Coding Plan地址。')
        if self.model != 'doubao-embedding-vision':
            raise EmbeddingError('Agent Plan向量模型使用Model Name：doubao-embedding-vision。')
        if type(self.dimensions) is not int or self.dimensions not in (1024, 2048):
            raise EmbeddingError('本课方舟Embedding维度须为1024或2048。')
        if not math.isfinite(self.timeout_seconds) or not 0 < self.timeout_seconds <= 120:
            raise EmbeddingError('请求超时须大于0且不超过120秒。')


def validate_vector(value, dimensions=None):
    if not isinstance(value, (list, tuple)) or not value:
        raise EmbeddingError('向量须为非空数值数组。')
    if dimensions is not None and len(value) != dimensions:
        raise EmbeddingError('返回向量维度与请求配置不一致。')
    if any(type(item) not in (int, float) or not math.isfinite(item) for item in value):
        raise EmbeddingError('向量包含非数值、NaN或无穷值。')
    vector = tuple(float(item) for item in value)
    norm = math.hypot(*vector)
    if not math.isfinite(norm) or norm == 0:
        raise EmbeddingError('向量范数必须为有限非零数。')
    return vector


def cosine_similarity(left, right):
    left, right = validate_vector(left), validate_vector(right)
    if len(left) != len(right):
        raise EmbeddingError('计算相似度的两个向量维度必须一致。')
    left_norm, right_norm = math.hypot(*left), math.hypot(*right)
    score = math.fsum((a / left_norm) * (b / right_norm) for a, b in zip(left, right))
    return max(-1.0, min(1.0, score))


@dataclass(frozen=True)
class EmbeddingResult:
    vector: tuple[float, ...]
    model: str
    total_tokens: int | None


class ArkEmbedder:
    @property
    def endpoint(self):
        return self.settings.base_url + '/embeddings/multimodal'

    def __init__(self, settings, client, recorder=None):
        settings.validate()
        if not settings.api_key:
            raise EmbeddingError('请在本机.env配置ARK_API_KEY。')
        self.settings, self.client = settings, client
        self.requests_attempted = 0
        self.last_diagnostic = None
        self.recorder = recorder

    def embed(self, text):
        if not isinstance(text, str) or not text.strip():
            raise EmbeddingError('不能对空文本生成向量。')
        self.requests_attempted += 1
        self.last_diagnostic = None
        started = perf_counter()
        started_at = datetime.now(timezone.utc).isoformat()
        payload = {'model': self.settings.model, 'encoding_format': 'float',
                   'dimensions': self.settings.dimensions, 'instructions': INSTRUCTIONS,
                   'input': [{'type': 'text', 'text': text}]}
        fingerprint = hashlib.sha256(json.dumps({'endpoint': self.endpoint, **payload},
            ensure_ascii=False, sort_keys=True).encode()).hexdigest()

        def record(outcome, response=None, actual_model=None):
            event = {'startedAt': started_at, 'elapsedMs': round((perf_counter() - started) * 1000),
                     'outcome': outcome, 'httpStatus': response.status_code if response is not None else None,
                     'providerCode': None, 'requestId': None, 'logId': None,
                     'requestFingerprint': fingerprint, 'model': self.settings.model,
                     'dimensions': self.settings.dimensions, 'automaticRetries': 0,
                     'actualModel': safe_identifier(actual_model, self.settings.api_key)}
            if response is not None:
                event.update(response_identifiers(response, self.settings.api_key))
            self.last_diagnostic = event
            if self.recorder:
                self.recorder(dict(event))
            return event

        try:
            response = self.client.post(self.endpoint,
                headers={'Authorization': 'Bearer ' + self.settings.api_key},
                json=payload,
                timeout=self.settings.timeout_seconds)
        except httpx.TimeoutException:
            raise EmbeddingError('方舟Embedding请求超时；未自动重试。', record('timeout')) from None
        except httpx.RequestError:
            raise EmbeddingError('无法连接方舟Embedding服务；未自动重试。', record('network_error')) from None
        if not response.is_success:
            reasons = {400: '请求参数不被接受', 401: '鉴权失败', 403: '没有调用权限',
                       404: '模型或接口不存在', 429: '触发限流或额度限制'}
            raise EmbeddingError(f'方舟Embedding返回HTTP {response.status_code}：'
                                 + reasons.get(response.status_code, '服务暂不可用') + '；未自动重试。', record('http_error', response))
        try:
            data = response.json()
            vector = data['data']['embedding']  # 方舟为对象，不能按OpenAI的data[0]读取。
            model = data['model']
            if not isinstance(model, str) or not model.strip():
                raise ValueError()
            vector = validate_vector(vector, self.settings.dimensions)
            usage = data.get('usage') or {}
            tokens = usage.get('total_tokens')
            if type(tokens) is not int or tokens < 0:
                tokens = None
        except (KeyError, TypeError, ValueError, AttributeError):
            raise EmbeddingError('方舟未返回有效的向量、模型标识或预期维度。', record('invalid_response', response)) from None
        record('success', response, model)
        return EmbeddingResult(vector, model, tokens)
