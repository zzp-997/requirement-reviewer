from ..storage import artifact_path, write_json
"""第七课：检索上下文、一次Chat请求、结构与引用编号校验。"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
from time import perf_counter
from uuid import uuid4

from dotenv import dotenv_values
import httpx

from .diagnostics import response_identifiers, safe_identifier

ROOT = Path(__file__).resolve().parents[2]
from .prompts import SYSTEM_PROMPT


class GenerationError(ValueError):
    def __init__(self, message, diagnostic=None):
        super().__init__(message)
        self.diagnostic = diagnostic


@dataclass(frozen=True)
class GenerationSettings:
    api_key: str = field(default='', repr=False)
    model: str = 'deepseek-v4.1-flash'
    base_url: str = 'https://ark.cn-beijing.volces.com/api/plan/v3'
    timeout_seconds: float = 60
    max_tokens: int = 1024

    @classmethod
    def load(cls):
        values = {**dotenv_values(ROOT / '.env'), **os.environ}
        try:
            result = cls(api_key=(values.get('ARK_API_KEY') or '').strip(),
                model=(values.get('LLM_MODEL') or 'deepseek-v4.1-flash').strip(),
                base_url=(values.get('LLM_BASE_URL') or cls.base_url).strip().rstrip('/'),
                timeout_seconds=float(values.get('LLM_TIMEOUT_SECONDS', '60')),
                max_tokens=int(values.get('LLM_MAX_TOKENS', '1024')))
        except (ValueError, TypeError):
            raise GenerationError('请检查LLM超时和输出长度配置。') from None
        result.validate()
        return result

    def validate(self):
        if self.base_url != 'https://ark.cn-beijing.volces.com/api/plan/v3' or self.model != 'deepseek-v4.1-flash':
            raise GenerationError('本课生成使用Agent Plan地址与deepseek-v4.1-flash，不能混用其他接入配置。')
        if not math.isfinite(self.timeout_seconds) or not 0 < self.timeout_seconds <= 120:
            raise GenerationError('LLM超时须大于0且不超过120秒。')
        if type(self.max_tokens) is not int or not 128 <= self.max_tokens <= 4096:
            raise GenerationError('本课LLM输出上限须为128–4096 Token。')
        if not self.api_key:
            raise GenerationError('请在本机.env配置ARK_API_KEY。')


def prepare_context(hits, budget=6000):
    """按召回顺序去重、保留完整块；预算为序列化后字符数，不是Token。"""
    selected, seen = [], set()
    for hit in hits:
        text = hit['document']
        digest = hashlib.sha256(text.encode()).hexdigest()
        if not text.strip() or digest in seen:
            continue
        entry = {'id': len(selected) + 1, 'chunkId': hit['chunkId'], 'text': text, 'metadata': hit['metadata']}
        candidate = selected + [entry]
        if len(json.dumps(candidate, ensure_ascii=False)) > budget:
            continue
        selected.append(entry)
        seen.add(digest)
    return selected


def parse_answer(content, evidence):
    try:
        data = json.loads(content)
        if not isinstance(data, dict) or set(data) != {'answer', 'citations', 'insufficient'}:
            raise ValueError()
        text, citations, insufficient = data['answer'], data['citations'], data['insufficient']
        if not isinstance(text, str) or not text.strip() or len(text) > 8000 or type(insufficient) is not bool:
            raise ValueError()
        valid_ids = {entry['id'] for entry in evidence}
        if not isinstance(citations, list) or any(type(value) is not int or value not in valid_ids for value in citations):
            raise ValueError()
        if len(citations) != len(set(citations)):
            raise ValueError()
        markers = {int(value) for value in re.findall(r'\[(\d+)\]', text)}
        if markers != set(citations) or (insufficient and citations) or (not insufficient and not citations):
            raise ValueError()
        return {'text': text.strip(), 'insufficient': insufficient,
            'citations': [entry for entry in evidence if entry['id'] in citations],
            'referenceIdsValid': True, 'semanticSupportVerified': False}
    except (ValueError, TypeError, KeyError):
        raise GenerationError('模型回答未通过JSON格式或引用编号校验，已保留检索片段；没有重新生成。') from None


def save_generation_response(record):
    """保留一次返回的正式正文，便于本地修复解析；不保存Prompt或思考内容。"""
    directory = artifact_path('generation')
    try:
        write_json(directory / (uuid4().hex + '.json'), record)
    except (OSError, ValueError):
        # 文件写入失败不触发模型重试，也不把模型成功结果改成失败。
        import logging
        logging.getLogger(__name__).warning('本次生成正文未能保存到本地。')


class ArkGenerator:
    def __init__(self, settings, client, recorder=None, capture=None, *, system_prompt=SYSTEM_PROMPT, answer_parser=parse_answer):
        settings.validate()
        self.settings, self.client = settings, client
        self.recorder, self.capture = recorder, capture
        self.system_prompt,self.answer_parser=system_prompt,answer_parser
        self.requests_attempted = 0
        self.last_diagnostic = None

    def generate(self, question, evidence):
        if not evidence:
            return {'text': '现有检索片段不足以回答这个问题。', 'insufficient': True,
                    'citations': [], 'referenceIdsValid': True, 'semanticSupportVerified': False}, None
        payload = {'model': self.settings.model, 'stream': False, 'reasoning_effort': 'none',
            'max_tokens': self.settings.max_tokens, 'messages': [
                {'role': 'system', 'content': self.system_prompt},
                {'role': 'user', 'content': json.dumps({'question': question, 'evidence': evidence}, ensure_ascii=False)}]}
        started, started_at = perf_counter(), datetime.now(timezone.utc).isoformat()
        self.requests_attempted += 1

        def record(outcome, response=None, model=None):
            event = {'startedAt': started_at, 'elapsedMs': round((perf_counter() - started) * 1000),
                'outcome': outcome, 'httpStatus': response.status_code if response is not None else None,
                'model': self.settings.model, 'actualModel': safe_identifier(model, self.settings.api_key),
                'requestFingerprint': hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                'automaticRetries': 0, 'providerCode': None, 'requestId': None, 'logId': None}
            if response is not None:
                event.update(response_identifiers(response, self.settings.api_key))
            self.last_diagnostic = event
            if self.recorder:
                self.recorder(dict(event))
            return event

        try:
            response = self.client.post(self.settings.base_url + '/chat/completions',
                headers={'Authorization': 'Bearer ' + self.settings.api_key}, json=payload,
                timeout=self.settings.timeout_seconds)
        except httpx.TimeoutException:
            raise GenerationError('回答生成超时；检索片段已保留，未自动重试。', record('timeout')) from None
        except httpx.RequestError:
            raise GenerationError('无法连接生成模型服务；检索片段已保留，未自动重试。', record('network_error')) from None
        if not response.is_success:
            raise GenerationError(f'方舟生成接口返回HTTP {response.status_code}；检索片段已保留，未自动重试。',
                                  record('http_error', response))
        try:
            data = response.json()
            choice = data['choices'][0]
            content = choice['message']['content']
            model = data['model']
            if not isinstance(content, str) or not content.strip() or not isinstance(model, str) or not model.strip():
                raise ValueError()
            if self.settings.api_key in content or self.settings.api_key in model:
                raise ValueError()
            # 只保存正式正文，排除reasoning_content、完整上游对象与请求头。
            if self.capture:
                self.capture({'content': content, 'finishReason': safe_identifier(choice.get('finish_reason'), self.settings.api_key),
                              'model': safe_identifier(model, self.settings.api_key)})
            if choice.get('finish_reason') != 'stop':
                raise ValueError()
            answer = self.answer_parser(content, evidence)
            usage = data.get('usage') or {}
            tokens = usage.get('total_tokens') if isinstance(usage, dict) else None
            if type(tokens) is not int or tokens < 0:
                tokens = None
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            raise GenerationError('模型回答未通过完整性、JSON格式或引用编号校验；已保留检索片段，未重新生成。',
                                  record('invalid_response', response)) from None
        info = {'requestedModel': self.settings.model, 'actualModel': model, 'totalTokens': tokens,
                'diagnostic': record('success', response, model)}
        return answer, info
