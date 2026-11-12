"""P13-A：生效块的BM25词项召回；没有业务词表、模型调用或持久缓存。"""
from collections import Counter
import hashlib
import json
from math import log1p
import re
from time import perf_counter
import unicodedata

from .pg_store import StoreError

TOKENIZER_VERSION = 'cjk-unigram-bigram-latin-number-v1'
K1, B = 1.2, 0.75
TOKEN_PATTERN = re.compile(r'[\u3400-\u9fff]+|[a-z]+(?:[_-][a-z]+)*|[0-9]+(?:\.[0-9]+)?')


def tokenize(text):
    tokens = []
    for match in TOKEN_PATTERN.finditer(unicodedata.normalize('NFKC', text).casefold()):
        term = match.group()
        if '\u3400' <= term[0] <= '\u9fff':
            tokens.extend(term)
            tokens.extend(term[i:i+2] for i in range(len(term)-1))
        else:
            tokens.append(term)
    return tokens


def corpus_fingerprint(snapshots):
    identities = sorted((s.data['documentId'], s.data['versionId'], s.dataset_id, s.manifest)
                        for s in snapshots)
    identity={'scope':identities,'tokenizerVersion':TOKENIZER_VERSION,'k1':K1,'b':B}
    return hashlib.sha256(json.dumps(identity,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


class BM25Index:
    def __init__(self, snapshots):
        self.fingerprint = corpus_fingerprint(snapshots)
        self.documents, self.frequencies, self.df = [], [], Counter()
        seen = set()
        for snapshot in snapshots:
            data = snapshot.data
            for chunk in data['chunks']:
                key = (snapshot.dataset_id, chunk['chunk_id'])
                if key in seen:
                    raise StoreError('BM25索引出现重复块，已停止。')
                seen.add(key)
                self.documents.append({'datasetId':snapshot.dataset_id,'chunkId':chunk['chunk_id'],
                    'document':chunk['text'],'metadata':{
                        **{k:data[k] for k in ('documentId','versionId','versionNumber','source')},
                        'headingPath':chunk['heading_path'],'startLine':chunk['start_line'],'endLine':chunk['end_line']}})
                frequency = Counter(tokenize(chunk['text']))
                self.frequencies.append(frequency)
                self.df.update(frequency.keys())
        self.lengths = [sum(f.values()) for f in self.frequencies]
        self.average_length = sum(self.lengths)/len(self.lengths) if self.lengths else 0

    def search(self, question, top_k=3):
        if not isinstance(question,str) or not question.strip() or len(question)>2000:
            raise StoreError('请输入1–2000个字符的问题。')
        if type(top_k) is not int or not 1 <= top_k <= 20:
            raise StoreError('BM25 Top-K须为1–20。')
        terms = sorted(set(tokenize(question)))  # 重复查询词不重复加权。
        hits = []
        n = len(self.documents)
        if self.average_length:
            for document, frequency, length in zip(self.documents,self.frequencies,self.lengths):
                score, matched = 0.0, []
                for term in terms:
                    tf = frequency[term]
                    if not tf:
                        continue
                    idf = log1p((n-self.df[term]+0.5)/(self.df[term]+0.5))
                    score += idf*tf*(K1+1)/(tf+K1*(1-B+B*length/self.average_length))
                    matched.append(term)
                if score > 0:
                    hits.append({**document,'bm25Score':score,'matchedTokens':matched})
        hits.sort(key=lambda h:(-h['bm25Score'],h['datasetId'],h['chunkId']))
        return {'query':question,'queryTokens':terms,'hits':[{**h,'rank':i} for i,h in enumerate(hits[:top_k],1)],
            'indexFingerprint':self.fingerprint,'indexedChunks':n,
            'configuration':{'tokenizerVersion':TOKENIZER_VERSION,'k1':K1,'b':B,'retrieval':'bm25',
                             'queryTermFrequency':'unique','indexRefresh':'per-request'},
            'modelRequests':0,'generationRequests':0}


class BM25Service:
    def __init__(self, snapshot_provider=None):
        if snapshot_provider is None:
            from ..document_registry import DocumentRegistry
            snapshot_provider = DocumentRegistry().snapshots
        self.snapshot_provider = snapshot_provider

    def search(self, question, top_k=3):
        started = perf_counter()
        index = BM25Index(self.snapshot_provider())
        result = index.search(question,top_k)
        if corpus_fingerprint(self.snapshot_provider()) != index.fingerprint:
            raise StoreError('检索期间生效规范已变化，请重新发起检索；未返回过期候选。')
        result['elapsedMs'] = round((perf_counter()-started)*1000,3)
        return result
