import PageHeading from '../../components/PageHeading.jsx';
import { useEffect, useState } from 'react';
import { download } from '../../lib/api.js';
import { questionApi } from '../../lib/services.js';
import { useResource } from '../../lib/hooks.js';
import { useWorkbench } from '../../lib/context.js';
import { ContentTransition, InkRiseItem, PresenceReveal } from '../../lib/motion.jsx';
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
  const scopeSummary = ready
    ? `${status.data.documentCount}份生效规范 · ${status.data.chunkCount}个片段`
    : setup.error
      ? '状态待检查'
      : (setup.data?.state !== 'ready' && setup.data?.message) ||
        status.error ||
        status.data?.message ||
        '正在检查知识库';

  return (
    <div className="page-stack">
      <PageHeading
        kicker="问对与溯源"
        meta={ready ? `${status.data.documentCount}份规范生效` : '等待知识库就绪'}
        title="知识问答"
        description="从现行业务规范中检索依据，生成附带版本与行号出处的回答。"
      >
        <PageAction onClick={() => navigate('knowledge')} disabled={busy}>
          <Icon name="file" />
          管理规范
        </PageAction>
      </PageHeading>

      <div className="workspace-grid">
        <aside className="desk-aside">
          <Panel
            variant="sheet"
            title="提出问题"
            action={
              <Badge tone={ready ? 'success' : 'warning'}>{ready ? '可检索' : '未就绪'}</Badge>
            }
          >
            <form onSubmit={submit}>
              <fieldset disabled={busy}>
                <PresenceReveal show={!!caseId}>
                  <Notice>正在执行固定评测题，结果将写入质量核对记录。</Notice>
                </PresenceReveal>
                <Field label="业务问题">
                  <textarea
                    aria-label="业务问题"
                    required
                    maxLength="2000"
                    rows="5"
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

                <Details title="检索与重排设置">
                  <div className="space-y-3 pt-1">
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
                    <PresenceReveal show={mode === 'hybrid'}>
                      <Field label="每路候选数">
                        <Select
                          value={candidateK}
                          onValueChange={(value) => setCandidateK(Number(value))}
                        >
                          <SelectOption value="10">10条</SelectOption>
                          <SelectOption value="20">20条</SelectOption>
                        </Select>
                      </Field>
                    </PresenceReveal>
                    <div className="flex items-center justify-between gap-2 pt-1">
                      <label className="check-label">
                        <input
                          type="checkbox"
                          checked={useRerank}
                          disabled={mode !== 'hybrid' || !rerank.data?.configurationReady}
                          onChange={(e) => setUseRerank(e.target.checked)}
                        />
                        <span>相关性重排</span>
                      </label>
                      <Button
                        variant="ghost"
                        className="min-h-7 px-2 py-0.5 text-xs"
                        onClick={rerank.reload}
                        disabled={rerank.loading}
                      >
                        刷新配置
                      </Button>
                    </div>
                    <p className="muted">
                      {rerank.error ||
                        (rerank.loading
                          ? '正在检查重排配置…'
                          : rerank.data?.configurationReady
                            ? mode === 'hybrid'
                              ? '重排服务已就绪'
                              : '切换为混合检索后可启用重排'
                            : '暂未配置重排')}
                    </p>
                    <p className="request-budget">
                      预算：最多 1 次问题向量化
                      {operation === 'ask' ? ' + 1 次回答生成' : ''}
                      {useRerank ? ` + 1 次独立重排（最多 ${candidateK * 2} 候选）` : ''}
                    </p>
                  </div>
                </Details>

                <Button
                  type="submit"
                  variant="primary"
                  className="mt-5 w-full"
                  disabled={!ready || !question.trim()}
                  loading={task.busy === '正在检索与处理问题'}
                  loadingLabel="正在检索与处理…"
                >
                  {operation === 'ask' ? '检索并回答' : '检索原文'}
                </Button>
              </fieldset>
            </form>

            <div className="scope-strip">
              <span className="font-mono">{scopeSummary}</span>
              <button
                type="button"
                className="inline-flex items-center gap-1 text-xs font-medium text-ink hover:underline"
                onClick={() => navigate('knowledge')}
              >
                查看规范目录
                <Icon name="chevron" className="size-3.5" />
              </button>
            </div>
          </Panel>
        </aside>

        <div className="min-w-0 space-y-6" aria-busy={task.busy === '正在检索与处理问题'}>
          <PresenceReveal show={historic}>
            <Notice>当前显示历史问答记录，查看不会调用模型。</Notice>
          </PresenceReveal>
          <PresenceReveal show={!!savedError && !task.error}>
            {savedError && (
              <Notice tone="danger">
                <strong>{savedError.message || '该次问答没有成功完成'}</strong>
                <p className="mt-1 text-xs">
                  {savedError.stage ? `失败阶段：${savedError.stage}。` : ''}
                  保留已有结果，未自动重试。
                </p>
              </Notice>
            )}
          </PresenceReveal>
          <PresenceReveal show={task.busy === '正在检索与处理问题'}>
            <Notice>正在根据本次设置检索生效规范，请稍候。完成后显示引用出处与实际用量。</Notice>
          </PresenceReveal>

          <ContentTransition
            value={result?.hits ? `${result.query}-${result.hits.length}` : 'empty'}
            className="space-y-8"
          >
            {!result?.hits ? (
              <Panel variant="bare">
                <Empty icon="chat" title="展卷静候提问">
                  在左侧书笺输入业务问题，命中的规范条款、回答与行号出处将在此展开。停用规范与历史旧版不参与新问题检索。
                </Empty>
              </Panel>
            ) : (
              <>
                <div id="question-result" className="result-toolbar">
                  <p>{result.query}</p>
                  <Button
                    variant="ghost"
                    onClick={() => download(result, 'rag-search-result.json')}
                  >
                    导出结果
                  </Button>
                </div>

                {result.answer && (
                  <InkRiseItem index={0}>
                    <section aria-label="问答结论" className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <h2 className="flex items-center gap-2.5 text-lg font-bold text-ink">
                          <span
                            className="inline-block h-3.5 w-[2.5px] bg-cinnabar"
                            aria-hidden="true"
                          />
                          {result.answer.insufficient ? '依据不足说明' : '规范解答'}
                        </h2>
                        <Badge tone={result.answer.insufficient ? 'warning' : 'neutral'}>
                          {result.generationRequests ? '模型生成 · 待核实原文' : '本地结果'}
                        </Badge>
                      </div>
                      <div className="answer-folio">
                        <div className="answer-text">
                          {answerParts.map((part, i) => {
                            const id = part.match(/^\[(\d+)\]$/)?.[1],
                              entry = citations.find((item) => String(item.id) === id);
                            return entry ? (
                              <button
                                type="button"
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
                        {citations.length > 0 && (
                          <div className="border-t border-line/70 pt-4">
                            <p className="mb-2 font-mono text-xs text-muted">
                              引用出处 · 点击核对对应版本与行号
                            </p>
                            <Citations entries={citations} openSource={openSource} />
                          </div>
                        )}
                      </div>
                    </section>
                  </InkRiseItem>
                )}

                <InkRiseItem index={1}>
                  <Panel title="原文依据" action={<Badge>{result.hits.length}条片段</Badge>}>
                    <div>
                      {result.hits.map((hit, i) => (
                        <InkRiseItem key={hit.chunkId} index={i + 1} className="evidence">
                          <article>
                            <div className="flex flex-wrap items-baseline justify-between gap-3">
                              <h3>
                                <span className="evidence-index">
                                  {String(i + 1).padStart(2, '0')}
                                </span>
                                {hit.metadata.headingPath?.at(-1) || '正文'}
                              </h3>
                              <Badge>
                                {hit.rerankScore != null
                                  ? `重排 ${hit.rerankScore.toFixed(4)}`
                                  : hit.rrfScore != null
                                    ? `RRF ${hit.rrfScore.toFixed(4)}`
                                    : `相似度 ${hit.similarity?.toFixed(4) ?? '—'}`}
                              </Badge>
                            </div>
                            <p className="evidence-excerpt">{hit.document}</p>
                            <Citations entries={[hit]} openSource={openSource} />
                          </article>
                        </InkRiseItem>
                      ))}
                    </div>
                    <p className="footnote mt-3">
                      点击任意引用标签即可打开规范原文并定位至对应行。
                    </p>
                  </Panel>
                </InkRiseItem>

                {!!result.evaluation?.runId && !!result.answer && !savedError && (
                  <Panel
                    variant="sheet"
                    title="问答人工核对"
                    action={
                      result.evaluation.review?.verdict ? (
                        <Badge
                          tone={
                            result.evaluation.review.verdict === 'pass' ? 'confirmed' : 'warning'
                          }
                        >
                          {result.evaluation.review.verdict === 'pass' ? '已核对通过' : '需改进'}
                        </Badge>
                      ) : null
                    }
                  >
                    <form onSubmit={saveReview}>
                      <fieldset disabled={busy}>
                        <div className="mb-5 space-y-3">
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
                              <span>{check.text}</span>
                            </label>
                          ))}
                        </div>
                        <div className="grid gap-4 sm:grid-cols-2">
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
                        </div>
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
          </ContentTransition>
        </div>
      </div>
    </div>
  );
}
