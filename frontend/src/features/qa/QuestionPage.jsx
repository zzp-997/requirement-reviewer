import PageHeading from '../../components/PageHeading.jsx';
import { useEffect, useState } from 'react';
import { download } from '../../lib/api.js';
import { questionApi } from '../../lib/services.js';
import { useResource } from '../../lib/hooks.js';
import { useWorkbench } from '../../lib/context.js';
import AnimatedTabs from '../../components/AnimatedTabs.jsx';
import {
  Select,
  SelectOption,
  Badge,
  Button,
  PageAction,
  Citations,
  Details,
  Empty,
  Field,
  Icon,
  Notice,
  Panel,
  RunDetails,
  Steps,
} from '../../components/ui.jsx';

const loadRerank = questionApi.rerank;
export default function QuestionPage({ active, seed, onExecuted }) {
  const { status, setup, task, openSource, navigate } = useWorkbench();
  const rerank = useResource(loadRerank);
  const [question, setQuestion] = useState(''),
    [operation, setOperation] = useState('ask'),
    [mode, setMode] = useState('vector');
  const [topK, setTopK] = useState(3),
    [candidateK, setCandidateK] = useState(10),
    [useRerank, setUseRerank] = useState(false);
  const [result, setResult] = useState(null),
    [historic, setHistoric] = useState(false),
    [caseId, setCaseId] = useState(null),
    [savedError, setSavedError] = useState(null);
  const [checks, setChecks] = useState({}),
    [verdict, setVerdict] = useState(''),
    [notes, setNotes] = useState('');
  const busy = !!task.busy,
    ready =
      status.data?.ready === true && !status.error && setup.data?.ready === true && !setup.error;
  useEffect(() => {
    if (!seed) return;
    setQuestion(seed.question || '');
    setCaseId(seed.caseId || null);
    setOperation('ask');
    setResult(seed.record?.error?.partialResult || seed.record || null);
    setSavedError(seed.record?.error || null);
    setHistoric(!!seed.record);
  }, [seed]);
  useEffect(() => {
    if (mode !== 'hybrid' || !rerank.data?.configurationReady) setUseRerank(false);
  }, [mode, rerank.data]);
  useEffect(() => {
    const human = result?.evaluation?.review;
    setChecks(human?.checks || {});
    setVerdict(human?.verdict || '');
    setNotes(human?.notes || '');
  }, [result]);
  useEffect(() => {
    if (active && result?.hits)
      document.getElementById('question-result')?.scrollIntoView({ block: 'start' });
  }, [active, result]);
  async function submit(event) {
    event.preventDefault();
    if (!ready || !question.trim()) return;
    const isCase = !!caseId && operation === 'ask';
    const options = {
      top_k: topK,
      retrieval_mode: mode,
      candidate_k: candidateK,
      use_rerank: mode === 'hybrid' && useRerank && rerank.data?.configurationReady === true,
      max_rerank_requests:
        mode === 'hybrid' && useRerank && rerank.data?.configurationReady === true ? 1 : 0,
    };
    await task.run('正在检索与处理问题', async () => {
      setHistoric(false);
      setSavedError(null);
      try {
        const execute = isCase
          ? questionApi.runCase
          : operation === 'ask'
            ? questionApi.ask
            : questionApi.search;
        const next = await execute(
          isCase ? { ...options, case_id: caseId } : { ...options, question: question.trim() },
        );
        setResult(next);
      } catch (error) {
        setSavedError(error.detail || { message: error.message });
        setResult(error.detail?.partialResult || null);
        throw error;
      } finally {
        if (isCase) onExecuted();
      }
    });
  }
  async function saveReview(event) {
    event.preventDefault();
    if (!result?.evaluation?.runId || !verdict) return;
    await task.run('正在保存问答核对', async () => {
      const allChecks = Object.fromEntries(
        result.evaluation.checks.map((check) => [check.id, checks[check.id] === true]),
      );
      const next = await questionApi.saveReview({
        run_id: result.evaluation.runId,
        verdict,
        checks: allChecks,
        notes,
      });
      setResult((old) => ({
        ...old,
        evaluation: { ...old.evaluation, review: next.review },
      }));
      onExecuted();
    });
  }
  const citations = result?.answer?.citations || [];
  const answerParts = result?.answer?.text?.split(/(\[\d+\])/g) || [];
  return (
    <div className="page-stack">
      <PageHeading
        number="01"
        english="KNOWLEDGE & ANSWERS"
        title="知识问答"
        description="从生效规范中查找依据，回答具体业务问题。"
      >
        <PageAction onClick={() => navigate('knowledge')} disabled={busy}>
          <Icon name="file" />
          管理规范
        </PageAction>
      </PageHeading>
      <Steps
        labels={['输入问题', '检索规范', '查看结果']}
        current={task.busy === '正在检索与处理问题' ? 1 : result ? 2 : 0}
      />
      <div className="workspace-grid">
        <aside className="space-y-5">
          <Panel title="提出问题">
            <form onSubmit={submit}>
              <fieldset disabled={busy}>
                {caseId && <Notice>正在执行固定题，结果将保存到质量核对记录。</Notice>}
                <Field label="业务问题">
                  <textarea
                    aria-label="业务问题"
                    required
                    maxLength="2000"
                    rows="6"
                    value={question}
                    onChange={(e) => {
                      setQuestion(e.target.value);
                      setCaseId(null);
                    }}
                    placeholder="例如：昵称修改后，需要间隔多久才能再次修改？"
                  />
                </Field>
                <div className="input-count">{question.length} / 2000</div>
                <AnimatedTabs
                  variant="segment"
                  label="操作方式"
                  value={operation}
                  onChange={setOperation}
                  items={[
                    { id: 'ask', label: '检索并回答' },
                    { id: 'search', label: '仅检索原文' },
                  ]}
                />
                <Details title="高级设置">
                  <div className="space-y-3">
                    <Field label="检索方式">
                      <Select
                        aria-label="检索方式"
                        value={mode}
                        onValueChange={(value) => setMode(value)}
                      >
                        <SelectOption value="vector">语义检索</SelectOption>
                        <SelectOption value="hybrid">语义与关键词混合</SelectOption>
                      </Select>
                    </Field>
                    <Field label="证据数量">
                      <Select value={topK} onValueChange={(value) => setTopK(Number(value))}>
                        <SelectOption value="3">3条</SelectOption>
                        <SelectOption value="5">5条</SelectOption>
                        <SelectOption value="6">6条</SelectOption>
                      </Select>
                    </Field>
                    {mode === 'hybrid' && (
                      <Field label="每路候选数">
                        <Select
                          value={candidateK}
                          onValueChange={(value) => setCandidateK(Number(value))}
                        >
                          <SelectOption value="10">10条</SelectOption>
                          <SelectOption value="20">20条</SelectOption>
                        </Select>
                      </Field>
                    )}
                    <label className="check-label">
                      <input
                        type="checkbox"
                        checked={useRerank}
                        disabled={mode !== 'hybrid' || !rerank.data?.configurationReady}
                        onChange={(e) => setUseRerank(e.target.checked)}
                      />
                      相关性重排
                    </label>
                    <p className="muted">
                      {rerank.error ||
                        (rerank.loading
                          ? '正在检查重排配置…'
                          : rerank.data?.configurationReady
                            ? '重排可用'
                            : '暂未配置重排')}
                    </p>
                    <p className="request-budget">
                      最多1次问题向量化
                      {operation === 'ask' ? ' + 1次回答生成' : ''}
                      {useRerank ? ` + 1次独立重排（最多${candidateK * 2}候选，单独计费）` : ''}
                    </p>{' '}
                    <Button variant="ghost" onClick={rerank.reload} disabled={rerank.loading}>
                      刷新配置
                    </Button>
                  </div>
                </Details>
                <Button
                  type="submit"
                  variant="primary"
                  className="w-full mt-5"
                  disabled={!ready || !question.trim()}
                  loading={task.busy === '正在检索与处理问题'}
                  loadingLabel="正在检索与处理…"
                >
                  {operation === 'ask' ? '检索并回答' : '检索原文'}
                </Button>
              </fieldset>
            </form>
          </Panel>
          <Panel
            title="本次检索范围"
            action={<Badge tone={ready ? 'success' : 'warning'}>{ready ? '可用' : '未就绪'}</Badge>}
          >
            <p className="text-sm">
              {ready
                ? `${status.data.documentCount}份生效规范 · ${status.data.chunkCount}个片段`
                : setup.error
                  ? '暂时无法确认知识库状态，请重新检查。'
                  : (setup.data?.state !== 'ready' && setup.data?.message) ||
                    status.error ||
                    status.data?.message ||
                    '正在检查知识库'}
            </p>
            <p className="footnote mt-3">停用规范和历史版本不参与新问题检索。</p>
            <Button variant="ghost" className="mt-3" onClick={() => navigate('knowledge')}>
              查看规范目录
              <Icon name="chevron" />
            </Button>
          </Panel>
        </aside>
        <div className="min-w-0 space-y-5" aria-busy={task.busy === '正在检索与处理问题'}>
          {historic && <Notice>历史问答</Notice>}
          {savedError && !task.error && (
            <Notice tone="danger">
              {savedError.message || '该次问答没有成功完成'}
              <p className="mt-2 text-xs">
                {savedError.stage ? `失败阶段：${savedError.stage}。` : ''}
                保留已有结果，未自动重试。
              </p>
            </Notice>
          )}
          {task.busy === '正在检索与处理问题' && (
            <Notice>正在根据本次设置检索规范，请等待。请求完成后显示实际步骤与用量。</Notice>
          )}
          {!result?.hits ? (
            <Panel>
              <Empty icon="chat" title="等待你的问题">
                输入一个业务问题，回答和原文依据会显示在这里。
              </Empty>
            </Panel>
          ) : (
            <>
              <div id="question-result" className="result-toolbar">
                <p>{result.query}</p>
                <Button variant="ghost" onClick={() => download(result, 'rag-search-result.json')}>
                  导出结果
                </Button>
              </div>
              {result.answer && (
                <Panel
                  title={result.answer.insufficient ? '资料不足' : '回答'}
                  action={
                    <Badge tone={result.answer.insufficient ? 'warning' : 'neutral'}>
                      {result.generationRequests ? '模型生成 · 待核对' : '本地结果'}
                    </Badge>
                  }
                >
                  <div className="answer-text">
                    {answerParts.map((part, i) => {
                      const id = part.match(/^\[(\d+)\]$/)?.[1],
                        entry = citations.find((item) => String(item.id) === id);
                      return entry ? (
                        <button
                          className="inline-citation"
                          key={i}
                          onClick={() =>
                            openSource(entry.metadata.source, [
                              entry.metadata.startLine,
                              entry.metadata.endLine,
                            ])
                          }
                        >
                          {part}
                        </button>
                      ) : (
                        <span key={i}>{part}</span>
                      );
                    })}
                  </div>
                  <Citations entries={citations} openSource={openSource} />
                </Panel>
              )}
              <Panel title="原文依据" action={<Badge>{result.hits.length}条片段</Badge>}>
                {result.hits.map((hit, i) => (
                  <article className="evidence" key={hit.chunkId}>
                    <div className="flex items-start justify-between gap-3">
                      <h3>
                        <span className="evidence-index">{String(i + 1).padStart(2, '0')}</span>
                        {hit.metadata.headingPath?.at(-1) || '正文'}
                      </h3>
                      <Badge>
                        {hit.rrfScore != null
                          ? `RRF ${hit.rrfScore.toFixed(4)}`
                          : `相似度 ${hit.similarity?.toFixed(4) ?? '—'}`}
                      </Badge>
                    </div>
                    <p className="evidence-excerpt">{hit.document}</p>
                    <Citations entries={[hit]} openSource={openSource} />
                  </article>
                ))}
                <p className="footnote">点击引用可核对规范原文。</p>
              </Panel>
              {!!result.evaluation?.runId && !!result.answer && !savedError && (
                <Panel title="问答人工核对">
                  <form onSubmit={saveReview}>
                    <fieldset disabled={busy}>
                      <div className="space-y-3 mb-5">
                        {result.evaluation.checks.map((check) => (
                          <label className="check-label" key={check.id}>
                            <input
                              type="checkbox"
                              checked={!!checks[check.id]}
                              onChange={(e) =>
                                setChecks((old) => ({
                                  ...old,
                                  [check.id]: e.target.checked,
                                }))
                              }
                            />
                            {check.text}
                          </label>
                        ))}
                      </div>
                      <Field label="核对结论">
                        <Select
                          value={verdict}
                          onValueChange={(value) => setVerdict(value)}
                          required
                        >
                          <SelectOption value="">请选择</SelectOption>
                          <SelectOption value="pass">通过</SelectOption>
                          <SelectOption value="improve">需改进</SelectOption>
                        </Select>
                      </Field>
                      <Field label="备注">
                        <textarea
                          rows="2"
                          maxLength="1000"
                          value={notes}
                          onChange={(e) => setNotes(e.target.value)}
                        />
                      </Field>
                      <Button
                        type="submit"
                        disabled={!verdict}
                        variant="primary"
                        loading={task.busy === '正在保存问答核对'}
                        loadingLabel="正在保存…"
                      >
                        保存核对
                      </Button>
                    </fieldset>
                  </form>
                </Panel>
              )}
              <RunDetails
                historic={historic}
                data={{
                  elapsedMs: result.elapsedMs,
                  modelRequests: result.modelRequests,
                  generationRequests: result.generationRequests,
                  rerankRequests: result.rerankRequests,
                  embedding: result.embedding,
                  generation: result.generation,
                  executionConfig: result.executionConfig,
                  trace: result.trace,
                  retrievalDetails: result.retrievalDetails,
                  rerankDetails: result.rerankDetails,
                }}
              />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
