"""P11-A：逐题绑定来源版本，多文档固定题与历史人工记录。"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from .cloud_lock import ApplicationLock
from .storage import artifact_path, cloud_storage, glob_files, read_text, read_bytes, write_json, exists, source_path
from uuid import uuid4

from .rag.loading import load_bytes

ROOT = Path(__file__).resolve().parents[1]


class EvaluationError(ValueError):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


def case_signature(case):
    # 排除运行时补充的source路径，兼容旧记录，但题目/检查点变动不能沿用旧复核。
    content = {key:case[key] for key in ('id','title','kind','question','checks')}
    content['reference'] = {key:case['reference'][key] for key in ('title','startLine','endLine')}
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class EvaluationStore:
    def __init__(self, directory=None, catalog=None, source=None, root=None, source_catalog_provider=None):
        self.directory = Path(directory or artifact_path('evaluation/runs'))
        self.catalog_path = Path(catalog or ROOT / 'evals/rag_cases.json')
        self.source_path = Path(source or ROOT / 'knowledge/找回密码规范.md')
        self.root = Path(root or ROOT).resolve()
        self.source_catalog_provider=source_catalog_provider
        self.lock = ApplicationLock('evaluation')

    def catalog(self):
        try:
            if cloud_storage() and not exists(self.catalog_path):
                return {'schemaVersion': 2, 'sources': {}, 'cases': []}
            data = json.loads(read_text(self.catalog_path))
            if data.get('schemaVersion') == 2:
                if not isinstance(data['sources'], dict) or not data['sources'] or not data['cases']:
                    raise ValueError()
                ids = set()
                for case in data['cases']:
                    if not re.fullmatch(r'[a-z0-9-]{1,40}',case['id']) or case['id'] in ids:
                        raise ValueError()
                    ids.add(case['id'])
                    if not isinstance(case['question'],str) or not 1 <= len(case['question'].strip()) <= 2000:
                        raise ValueError()
                    self._binding(data,case)
                    ref=case['reference']
                    if (type(ref['startLine']) is not int or type(ref['endLine']) is not int
                            or not 1 <= ref['startLine'] <= ref['endLine']):
                        raise ValueError()
                    checks=case['checks']
                    if not checks or len({check['id'] for check in checks}) != len(checks):
                        raise ValueError()
                    case_signature(case)
                return data
            # 旧目录仍支持单来源，已有夹具与教学工具不需要立刻改格式。
            current_hash = hashlib.sha256(read_bytes(self.source_path)).hexdigest()
            if data['sourceHash'] != current_hash:
                raise EvaluationError('原文已更新，需要先重新核对题目与预期要点；旧记录仍保留。')
            return data
        except EvaluationError:
            raise
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise EvaluationError('核对题目或来源配置暂不可用。', 503) from None

    def _binding(self, catalog, case):
        if catalog.get('schemaVersion') != 2:
            return {'source':catalog['source'], 'sourceHash':catalog['sourceHash'],
                    'name':Path(catalog['source']).name, 'path':self.source_path.resolve()}
        binding = catalog['sources'][case['sourceId']]
        source = Path(binding['source'])
        if source.is_absolute():
            raise ValueError()
        path = (self.root/source).resolve()
        path.relative_to(self.root)
        if not re.fullmatch('[a-f0-9]{64}',binding['sourceHash']):
            raise ValueError()
        return {**binding,'name':binding.get('name',path.name),'path':path}

    def _bound_case(self, catalog, case, verify=False):
        binding=self._binding(catalog,case)
        if verify:
            try:
                raw=read_bytes(binding['path'])
            except OSError:
                raise EvaluationError('本题原文暂不可读；其他文档的题目仍可核对。',503) from None
            if hashlib.sha256(raw).hexdigest() != binding['sourceHash']:
                raise EvaluationError('本题原文已更新，需要重新核对题目和预期要点；旧记录仍保留。')
            try:
                loaded=load_bytes(raw,binding['path'].as_posix())
                if case['reference']['endLine'] > len(loaded.text.split('\n')):
                    raise ValueError()
            except ValueError:
                raise EvaluationError('本题原文或引用范围无效，请核对题目配置。') from None
        return {**case, 'source':binding['source'], 'sourceHash':binding['sourceHash'],
                'sourceName':binding['name'],
                'reference':{**case['reference'],'source':binding['path'].as_posix()}}

    def _publication_catalog(self):
        if self.source_catalog_provider is None: return None
        try: return self.source_catalog_provider()['versions']
        except ValueError:
            raise EvaluationError('目录暂不可用，未执行评测。',503) from None

    def _validate_publication(self,case,versions):
        if versions is None: return
        path=Path(case['reference']['source']).resolve()
        matching=[v for v in versions if Path(v['source']).resolve()==path and v['fileHash']==case['sourceHash']]
        if not any(v['isActive'] for v in matching):
            raise EvaluationError('本题绑定的规范版本未生效；请更新题目依据，历史记录仍保留。')

    def case(self, case_id):
        catalog=self.catalog()
        for case in catalog['cases']:
            if case['id']==case_id:
                bound=self._bound_case(catalog,case,verify=True)
                self._validate_publication(bound,self._publication_catalog())
                return catalog,bound
        raise EvaluationError('没有找到这道核对题目。',404)

    def _path(self, run_id):
        if not isinstance(run_id,str) or not re.fullmatch(r'[a-f0-9]{32}',run_id):
            raise EvaluationError('运行记录ID无效。',404)
        return self.directory/(run_id+'.json')

    def _write(self, record):
        path=self._path(record['id'])
        try:
            write_json(path, record)
        except OSError:
            raise EvaluationError('核对记录未能保存，请查看已有处理进度。',503) from None

    def read(self, run_id):
        try:
            return json.loads(read_text(self._path(run_id)))
        except (OSError,ValueError) as error:
            if isinstance(error,EvaluationError):
                raise
            raise EvaluationError('运行记录不存在或暂不可读。',404) from None

    def baseline_id(self, case_id):
        # 固定清单只指向P11-A已保存记录，不能被新的“上次结果”替换。
        try:
            manifest=json.loads(read_text(self.directory.parent/'p11a-baseline.json'))
            entry=next((item for item in manifest['cases'] if item['caseId']==case_id),None)
            if entry is None:
                raise EvaluationError('本题没有P11-A对照记录。',404)
            record=self.read(entry['runId'])
            if record['case']['id']!=case_id or record['sourceHash']!=entry['sourceHash']:
                raise EvaluationError('对照索引与历史记录不一致。',409)
            return record['id']
        except (OSError,ValueError,KeyError,TypeError) as error:
            if isinstance(error,EvaluationError):
                raise
            raise EvaluationError('P11-A对照暂不可读，请保留原清单与记录。',404) from None

    @staticmethod
    def metadata(record):
        return {'runId':record['id'],'caseId':record['case']['id'],'caseTitle':record['case']['title'],
                'checks':record['case']['checks'],'storedAt':record['storedAt'],'origin':record['origin'],
                'review':record['review'],'status':record['status'],
                'source':record.get('source'),'sourceHash':record['sourceHash'],
                'configurationCaptured':bool(record.get('baseline',{}).get('configuration')),
                'baselineLabel':record.get('baseline',{}).get('label'),
                'promptVersion':(record.get('baseline',{}).get('configuration') or {}).get('promptVersion')}

    @staticmethod
    def _matches(record, case):
        return (record['case']['id']==case['id'] and record['sourceHash']==case['sourceHash']
                and record.get('source',case['source'])==case['source']
                and case_signature(record['case'])==case_signature(case))

    def save_run(self,catalog,case,result=None,error=None,origin='live',provenance=None):
        bound=self._bound_case(catalog,case)
        if result is not None and result.get('query')!=case['question']:
            raise EvaluationError('运行问题与核对题目不一致，未归入该题。')
        record={'id':uuid4().hex,'storedAt':datetime.now(timezone.utc).isoformat(),
                'source':bound['source'],'sourceHash':bound['sourceHash'],'case':bound,'origin':origin,
                'status':'completed' if result is not None and result.get('answer') else 'failed',
                'result':result,'error':error,'review':None,
                'baseline':{'label':('Prompt / '+result['executionConfig']['promptVersion']) if result and result.get('executionConfig',{}).get('promptVersion') else 'P11-A / 当前流程对照',
                    'configuration':result.get('executionConfig') if result else None,
                    'datasetIds':result.get('datasetIds',[]) if result else []}}
        if provenance:
            record['provenance']=provenance
        with self.lock:
            self._write(record)
        return record

    def overview(self):
        catalog=self.catalog()
        cases=[]
        by_id={}
        publications=self._publication_catalog()
        for raw in catalog['cases']:
            case=self._bound_case(catalog,raw)
            try:
                self._bound_case(catalog,raw,verify=True)
                self._validate_publication(case,publications)
                case.update(ready=True,blockedMessage=None)
            except EvaluationError as error:
                case.update(ready=False,blockedMessage=str(error))
            case['lastRun']=None
            cases.append(case)
            by_id[case['id']]=case
        latest={}
        for path in glob_files(self.directory,'*.json'):
            try:
                record=json.loads(read_text(path))
                case=by_id.get(record['case']['id'])
                if case is None or not self._matches(record,case):
                    continue
                case_id=case['id']
                if case_id not in latest or record['storedAt']>latest[case_id]['storedAt']:
                    latest[case_id]=record
            except (OSError,ValueError,KeyError,TypeError):
                continue
        for case in cases:
            if case['id'] in latest:
                case['lastRun']=self.metadata(latest[case['id']])
        sources={case['source']:{'source':case['source'],'sourceHash':case['sourceHash'],
                                  'name':case['sourceName']} for case in cases}
        return {'schemaVersion':catalog.get('schemaVersion',1),'cases':cases,
                'source':catalog.get('source'),'sourceHash':catalog.get('sourceHash'),
                'sources':list(sources.values()),
                'withRecords':sum(bool(case['lastRun']) for case in cases),
                'reviewed':sum(bool(case['lastRun'] and case['lastRun']['review']) for case in cases),
                'blocked':sum(not case['ready'] for case in cases)}

    def save_review(self,run_id,verdict,checks,notes):
        with self.lock:
            record=self.read(run_id)
            catalog,case=self.case(record['case']['id'])
            if not self._matches(record,case):
                raise EvaluationError('原文版本或题目检查点不同，请重新核对；旧记录仍保留。')
            if record['status']!='completed':
                raise EvaluationError('本次调用未完成，不能标记为质量通过。')
            expected={check['id'] for check in case['checks']}
            if set(checks)!=expected or any(type(value) is not bool for value in checks.values()):
                raise EvaluationError('请逐项核对本题要点。')
            if verdict not in ('pass','improve') or (verdict=='pass' and not all(checks.values())):
                raise EvaluationError('标记通过前，请确认所有核对要点；有问题可选择需改进。')
            if not isinstance(notes,str) or len(notes)>1000:
                raise EvaluationError('备注最多1000个字符。')
            record['review']={'verdict':verdict,'checks':checks,'notes':notes,
                              'reviewedAt':datetime.now(timezone.utc).isoformat(),'manual':True}
            self._write(record)
            return record['review']
