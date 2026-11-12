"""Explicit provider-specific cloud rerank adapters; one batch, no retries or fallback."""
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from time import perf_counter

import httpx
from dotenv import dotenv_values

from .pg_store import ROOT
from .diagnostics import safe_identifier

ENDPOINT = 'https://api.jina.ai/v1/rerank'
MODEL = 'jina-reranker-v3.5'
SILICONFLOW_ENDPOINT = 'https://api.siliconflow.cn/v1/rerank'
SILICONFLOW_MODEL = 'BAAI/bge-reranker-v2-m3'
SILICONFLOW_MODELS = frozenset({
    SILICONFLOW_MODEL, 'Pro/BAAI/bge-reranker-v2-m3',
    'Qwen/Qwen3-Reranker-8B', 'Qwen/Qwen3-Reranker-4B', 'Qwen/Qwen3-Reranker-0.6B',
})
PROVIDERS = {
    'jina': {'label': 'Jina AI', 'endpoint': ENDPOINT, 'model': MODEL, 'key': 'RERANK_API_KEY'},
    'siliconflow': {'label': '硅基流动', 'endpoint': SILICONFLOW_ENDPOINT,
                    'model': SILICONFLOW_MODEL, 'key': 'SILICONFLOW_API_KEY'},
}


class RerankError(ValueError):
    def __init__(self, message, requests=0, diagnostic=None):
        super().__init__(message)
        self.requests = requests
        self.diagnostic = diagnostic or {}


@dataclass(frozen=True)
class RerankSettings:
    enabled: bool = False
    api_key: str = field(default='',repr=False)
    endpoint: str = ENDPOINT
    model: str = MODEL
    timeout_seconds: float = 30
    provider: str = 'jina'

    @property
    def provider_label(self):
        return PROVIDERS[self.provider]['label']

    @property
    def key_name(self):
        return PROVIDERS[self.provider]['key']

    @classmethod
    def load(cls):
        values = {**dotenv_values(ROOT/'.env'), **os.environ}
        provider = (values.get('RERANK_PROVIDER', 'jina') or '').strip().lower()
        if provider not in PROVIDERS:
            raise RerankError('RERANK_PROVIDER须为jina或siliconflow。')
        profile = PROVIDERS[provider]
        flag = (values.get('RERANK_ENABLED','false') or '').strip().lower()
        if flag not in ('true','false'):
            raise RerankError('RERANK_ENABLED须为true或false。')
        try:
            settings = cls(enabled=flag=='true', api_key=(values.get(profile['key']) or '').strip(),
                endpoint=(values.get('RERANK_ENDPOINT',profile['endpoint']) or '').strip(),
                model=(values.get('RERANK_MODEL',profile['model']) or '').strip(),
                timeout_seconds=float(values.get('RERANK_TIMEOUT_SECONDS','30')), provider=provider)
        except (ValueError,TypeError):
            raise RerankError('请核对重排超时配置。') from None
        settings.validate()
        return settings

    def validate(self, execute=False):
        if self.provider not in PROVIDERS:
            raise RerankError('RERANK_PROVIDER须为jina或siliconflow。')
        allowed_models = {MODEL} if self.provider == 'jina' else SILICONFLOW_MODELS
        if self.endpoint != PROVIDERS[self.provider]['endpoint'] or self.model not in allowed_models:
            raise RerankError('重排供应方、地址或文本模型不匹配，请检查服务端配置。')
        if (type(self.timeout_seconds) not in (int,float) or not math.isfinite(self.timeout_seconds)
                or not 0 < self.timeout_seconds <= 120):
            raise RerankError('重排超时须为0–120秒之间的正数。')
        if execute and (not self.enabled or not self.api_key):
            raise RerankError(f'重排未启用或缺少{self.key_name}，请在服务端本机.env配置；不要在聊天中发送密钥。')


def validate_candidates(question, candidates, top_n):
    if not isinstance(question,str) or not question.strip() or len(question)>2000:
        raise RerankError('重排问题须为1–2000字符。')
    if not isinstance(candidates,list) or not 1 <= len(candidates) <= 40:
        raise RerankError('单批重排候选须为1–40块。')
    if type(top_n) is not int or not 1 <= top_n <= len(candidates):
        raise RerankError('Top-N须为1至候选块数之间的整数。')
    seen=set(); total=0
    for hit in candidates:
        try:
            key=(hit['datasetId'],hit['chunkId']);text=hit['document']
            metadata=hit['metadata']
            identity=[*key,*[metadata[k] for k in ('documentId','versionId','source')]]
            if any(not isinstance(x,str) or not x for x in identity) or key in seen:
                raise ValueError()
            if not isinstance(text,str) or not text.strip() or len(text.encode())>6000:
                raise ValueError()
            if (type(metadata['startLine']) is not int or type(metadata['endLine']) is not int
                    or not 1 <= metadata['startLine'] <= metadata['endLine']):
                raise ValueError()
            total+=len(text.encode());seen.add(key)
        except (KeyError,TypeError,ValueError):
            raise RerankError('候选身份重复、元数据缺失、正文为空或单块超过本机6000字节上限。') from None
    if total+len(question.encode())>64000:
        raise RerankError('本机单批输入上限64000 UTF-8字节；未截断或发送。')


def plan(question,candidates,top_n,settings):
    settings.validate();validate_candidates(question,candidates,top_n)
    identity={'question':question,'candidates':candidates,'topN':top_n,'provider':settings.provider,
              'model':settings.model,'endpoint':settings.endpoint}
    digest=hashlib.sha256(json.dumps(identity,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return {'planHash':digest,'provider':settings.provider,'providerLabel':settings.provider_label,
        'model':settings.model,'endpoint':settings.endpoint,
        'candidateCount':len(candidates),'topN':top_n,'inputUtf8Bytes':sum(len(h['document'].encode()) for h in candidates)+len(question.encode()),
        'enabled':settings.enabled,'keyConfigured':bool(settings.api_key),'plannedRerankRequests':1,
        'modelRequests':0,'rerankRequests':0,'generationRequests':0,
        'billing':f'{settings.provider_label}独立服务；本地字节数不是token数或费用估算，请先核对该Key的官方价格/额度。'}


class _CloudReranker:
    provider = None

    def __init__(self, settings, client):
        settings.validate()
        if settings.provider != self.provider:
            raise RerankError('重排适配器与配置供应方不一致；未发送。')
        self.settings,self.client=settings,client
        self.requests_attempted=0

    def rerank(self,question,candidates,top_n,confirmed_hash,max_requests):
        self.requests_attempted=0
        current=plan(question,candidates,top_n,self.settings)
        if current['planHash']!=confirmed_hash or type(max_requests) is not int or max_requests!=1:
            raise RerankError('重排范围摘要或单次请求预算未确认；未发送。')
        self.settings.validate(execute=True)
        started=perf_counter()
        self.requests_attempted=1
        try:
            response=self.client.post(self.settings.endpoint,headers={'Authorization':'Bearer '+self.settings.api_key},
                json=self.payload(question,candidates),
                timeout=self.settings.timeout_seconds,follow_redirects=False)
        except httpx.HTTPError:
            raise RerankError('重排网络请求失败或超时；已尝试1次，无自动重试。',1) from None
        if response.status_code != 200:
            raise RerankError(f'重排服务返回HTTP {response.status_code}；无自动重试。',1,{'httpStatus':response.status_code})
        try:
            data=response.json();results=data['results']
            if not isinstance(results,list) or len(results)!=len(candidates):
                raise ValueError()
            metadata = self.metadata(data)
            seen=set();ranked=[];last=math.inf
            for row in results:
                index,score=row['index'],row['relevance_score']
                if type(index) is not int or not 0<=index<len(candidates) or index in seen:
                    raise ValueError()
                if type(score) not in (int,float) or not math.isfinite(score) or score>last:
                    raise ValueError()
                seen.add(index);last=score
                ranked.append({**candidates[index],'rerankScore':score,'rerankRank':len(ranked)+1,'rerankInputIndex':index})
        except (KeyError,TypeError,ValueError,UnicodeError,AttributeError):
            raise RerankError('重排响应模型、数量、索引、分数或用量无效；未返回伪重排结果。',1) from None
        return {'query':question,'hits':ranked[:top_n],'rerankedCandidates':ranked,
            'rerank':{'provider':self.settings.provider,'requestedModel':self.settings.model,**metadata,
                'requestId':safe_identifier(data.get('id'),self.settings.api_key),
                'traceId':safe_identifier(response.headers.get('x-siliconcloud-trace-id'),self.settings.api_key),
                'elapsedMs':round((perf_counter()-started)*1000,3),
                'inputCount':len(candidates),'topN':top_n,'planHash':confirmed_hash,'automaticRetries':0},
            'modelRequests':0,'rerankRequests':1,'generationRequests':0}


class JinaReranker(_CloudReranker):
    provider = 'jina'

    def payload(self,question,candidates):
        return {'model':self.settings.model,'query':question,'documents':[h['document'] for h in candidates],
                'top_n':len(candidates),'return_documents':False,'return_embeddings':False,'max_doc_length':8192}

    def metadata(self,data):
        if data['model'] != self.settings.model:
            raise ValueError()
        tokens=data['usage']['total_tokens']
        if type(tokens) is not int or tokens<0:
            raise ValueError()
        return {'actualModel':data['model'],'totalTokens':tokens}


class SiliconFlowReranker(_CloudReranker):
    provider = 'siliconflow'

    def payload(self,question,candidates):
        # Only fields shared by the documented classic text rerank protocol.
        return {'model':self.settings.model,'query':question,'documents':[h['document'] for h in candidates],
                'top_n':len(candidates),'return_documents':False}

    def metadata(self,data):
        # SiliconFlow documents id/results/meta, not a required echoed model or total_tokens.
        if not isinstance(data['id'],str) or not data['id'].strip():
            raise ValueError()
        actual=data.get('model')
        if 'model' in data and actual != self.settings.model:
            raise ValueError()
        meta=data.get('meta',{})
        if not isinstance(meta,dict):
            raise ValueError()
        usage={}
        for field,names in (
            ('tokens',('input_tokens','output_tokens','image_tokens')),
            ('billed_units',('input_tokens','output_tokens','image_tokens','search_units','classifications')),
        ):
            if field not in meta:
                continue
            if not isinstance(meta[field],dict):
                raise ValueError()
            selected={key:meta[field][key] for key in names if key in meta[field]}
            if any(type(value) is not int or value<0 for value in selected.values()):
                raise ValueError()
            usage[field]=selected
        return {'actualModel':actual,'totalTokens':None,'usage':usage}


def create_reranker(settings,client):
    settings.validate()
    adapter = JinaReranker if settings.provider == 'jina' else SiliconFlowReranker
    return adapter(settings,client)
