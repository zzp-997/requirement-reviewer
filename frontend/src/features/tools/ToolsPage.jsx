import PageHeading from '../../components/PageHeading.jsx';
import { useEffect, useState } from 'react';
import { questionApi } from '../../lib/services.js';
import { useResource } from '../../lib/hooks.js';
import { useWorkbench } from '../../lib/context.js';
import AnimatedTabs from '../../components/AnimatedTabs.jsx';
import { ContentTransition, InkRiseItem, PresenceReveal } from '../../lib/motion.jsx';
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
} from '../../components/ui.jsx';

const loadCases = questionApi.cases;

export default function ToolsPage({ active, revision, openQuestion }) {
  const { task, openSource } = useWorkbench();
  const cases = useResource(loadCases, active);
  const [tab, setTab] = useState('evaluation'),
    [selected, setSelected] = useState(''),
    [question, setQuestion] = useState(''),
    [topK, setTopK] = useState(3),
    [result, setResult] = useState(null);

  useEffect(() => {
    if (revision && active) cases.reload();
  }, [revision, active]);

  // Auto-select first ready case once loaded so the right folio immediately shows an actionable item
  useEffect(() => {
    if (!selected && cases.data?.cases?.length) {
      const preferred = cases.data.cases.find((c) => c.ready !== false) || cases.data.cases[0];
      setSelected(preferred.id);
    }
  }, [cases.data, selected]);

  const caseList = cases.data?.cases || [];
  const item = caseList.find((c) => c.id === selected);

  async function openRun(baseline = false) {
    if (!item) return;
    await task.run('正在回看问答记录', async () => {
      const id = baseline ? (await questionApi.baseline(item.id)).runId : item.lastRun?.runId;
      if (!id) throw new Error('该题没有可回看的记录。');
      const record = await questionApi.record(id);
      openQuestion({ question: record.query || item.question, record });
    });
  }

  async function bm25(event) {
    event.preventDefault();
    await task.run('正在计算关键词检索', async () =>
      setResult(await questionApi.bm25({ question: question.trim(), top_k: topK })),
    );
  }

  return (
    <div className="page-stack">
      <PageHeading
        kicker="校勘与对照"
        meta={
          cases.data?.cases
            ? `${cases.data.cases.length}道固定题 · ${cases.data.reviewed ?? 0}题已核对`
            : '检索与回答质量'
        }
        title="效果评估"
        description="对照固定评测题与历史核对记录，或检验精确词项的 BM25 统计召回。"
      >
        <PageAction onClick={cases.reload} disabled={!!task.busy || cases.loading}>
          <Icon name="refresh" />
          刷新记录
        </PageAction>
      </PageHeading>

      <AnimatedTabs
        label="评估类型"
        value={tab}
        onChange={setTab}
        items={[
          { id: 'evaluation', label: '固定题与质量核对' },
          { id: 'bm25', label: '关键词检索（BM25）' },
        ]}
      />

      <ContentTransition value={tab}>
        {tab === 'evaluation' ? (
          <div className="workspace-grid">
            <aside className="desk-aside">
              <Panel
                variant="sheet"
                title="固定评测题库"
                action={
                  <Button
                    variant="ghost"
                    disabled={!!task.busy || cases.loading}
                    onClick={cases.reload}
                    aria-label="刷新固定题"
                  >
                    <Icon name="refresh" />
                  </Button>
                }
              >
                <Field label="快速跳转题目">
                  <Select
                    value={selected}
                    disabled={!!task.busy}
                    onValueChange={(value) => setSelected(value)}
                  >
                    <SelectOption value="">选择一道题</SelectOption>
                    {caseList.map((c) => (
                      <SelectOption key={c.id} value={c.id}>
                        {c.sourceName} · {c.title}
                      </SelectOption>
                    ))}
                  </Select>
                </Field>

                {caseList.length > 0 && (
                  <div className="case-list" role="listbox" aria-label="固定评测题列表">
                    {caseList.map((c, idx) => {
                      const isSelected = c.id === selected;
                      const reviewedPass = c.lastRun?.review?.verdict === 'pass';
                      return (
                        <button
                          key={c.id}
                          type="button"
                          role="option"
                          aria-selected={isSelected}
                          disabled={!!task.busy}
                          onClick={() => setSelected(c.id)}
                          className={`case-item ${isSelected ? 'active' : ''}`}
                        >
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-ink">
                              <span className="mr-2 font-mono text-xs font-normal text-muted">
                                {String(idx + 1).padStart(2, '0')}
                              </span>
                              {c.title}
                            </p>
                            <p className="mt-0.5 truncate font-mono text-xs text-muted">
                              {c.sourceName}
                            </p>
                          </div>
                          <span
                            className={`mt-1 shrink-0 font-mono text-[11px] ${
                              c.ready === false
                                ? 'text-muted'
                                : reviewedPass
                                  ? 'font-semibold text-cinnabar'
                                  : 'text-secondary'
                            }`}
                          >
                            {c.ready === false ? '待核对' : reviewedPass ? '已落印' : '可执行'}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}

                <p className="footnote mt-3 font-mono">
                  共 {caseList.length} 题 · {cases.data?.reviewed ?? 0} 题已有人工记录
                </p>
                {cases.error && <Notice tone="danger">{cases.error}</Notice>}
              </Panel>
            </aside>

            <ContentTransition value={item?.id || 'empty'} className="min-w-0">
              {!item ? (
                <Panel variant="bare">
                  <Empty icon="lab" title="选择一道固定评测题">
                    在左侧题库中点选题目，即可免费回看历史结果或填入知识问答重新执行。
                  </Empty>
                </Panel>
              ) : (
                <Panel
                  title={item.title}
                  action={
                    <Badge tone={item.ready === false ? 'warning' : 'success'}>
                      {item.ready === false ? '依据待核对' : '可执行'}
                    </Badge>
                  }
                >
                  <div className="space-y-6">
                    <div className="border-l-2 border-ink bg-surface/65 p-5 sm:p-6">
                      <p className="mb-2 font-mono text-xs text-muted">
                        来源规范：{item.sourceName} · 参考第 {item.reference.startLine}–
                        {item.reference.endLine} 行
                      </p>
                      <p className="text-[19px] leading-[1.7] font-bold text-ink">
                        {item.question}
                      </p>
                    </div>

                    <PresenceReveal show={!!item.blockedMessage}>
                      {item.blockedMessage && <Notice tone="warning">{item.blockedMessage}</Notice>}
                    </PresenceReveal>

                    <div className="flex flex-wrap gap-3">
                      <Button
                        variant="primary"
                        disabled={!!task.busy || item.ready === false}
                        onClick={() => openQuestion({ question: item.question, caseId: item.id })}
                      >
                        填入知识问答
                      </Button>
                      <Button disabled={!!task.busy || !item.lastRun} onClick={() => openRun()}>
                        查看上次结果
                      </Button>
                      <Button variant="ghost" disabled={!!task.busy} onClick={() => openRun(true)}>
                        查看历史对照
                      </Button>
                    </div>

                    <Details title="人工核对要点与参考原文" open>
                      <ul className="checkpoints mb-4">
                        {item.checks.map((check) => (
                          <li key={check.id}>{check.text}</li>
                        ))}
                      </ul>
                      <Button
                        onClick={() =>
                          openSource(item.source, [
                            item.reference.startLine,
                            item.reference.endLine,
                          ])
                        }
                      >
                        <Icon name="file" />
                        查看参考规范原文
                      </Button>
                    </Details>
                  </div>
                </Panel>
              )}
            </ContentTransition>
          </div>
        ) : (
          <div className="workspace-grid">
            <aside className="desk-aside">
              <Panel variant="sheet" title="关键词词项检索">
                <form onSubmit={bm25}>
                  <fieldset disabled={!!task.busy}>
                    <Field label="检索问题或词项">
                      <textarea
                        rows="5"
                        maxLength="2000"
                        required
                        value={question}
                        onChange={(e) => setQuestion(e.target.value)}
                        placeholder="输入规范中的精确字段、术语或数字条件（纯本地统计计算，0 模型请求）"
                      />
                    </Field>
                    <Field label="返回片段数">
                      <Select value={topK} onValueChange={(value) => setTopK(Number(value))}>
                        <SelectOption value="3">3条</SelectOption>
                        <SelectOption value="5">5条</SelectOption>
                        <SelectOption value="10">10条</SelectOption>
                      </Select>
                    </Field>
                    <Button
                      type="submit"
                      variant="primary"
                      className="mt-2 w-full"
                      loading={task.busy === '正在计算关键词检索'}
                      loadingLabel="正在检索…"
                    >
                      检索关键词
                    </Button>
                  </fieldset>
                </form>
              </Panel>
            </aside>

            <ContentTransition
              value={result ? `${result.elapsedMs}-${result.hits.length}` : 'empty'}
              className="min-w-0"
            >
              <Panel
                variant={result ? 'folio' : 'bare'}
                title={result ? '关键词匹配结果' : undefined}
                action={result && <Badge>{result.hits.length}条</Badge>}
              >
                {!result ? (
                  <Empty icon="lab" title="等待词项检索">
                    基于当前生效规范片段实时建立 BM25 索引，检验精确词项与数字条件的统计命中情况。
                  </Empty>
                ) : (
                  <>
                    <p className="muted mb-4 font-mono">
                      已检索 {result.indexedChunks} 个生效片段 · 耗时 {result.elapsedMs} ms
                    </p>
                    {result.hits.length ? (
                      result.hits.map((hit, idx) => (
                        <InkRiseItem key={hit.chunkId} index={idx} className="evidence">
                          <article>
                            <div className="flex flex-wrap items-baseline justify-between gap-3">
                              <h3>
                                <span className="evidence-index">
                                  {String(idx + 1).padStart(2, '0')}
                                </span>
                                {hit.metadata.headingPath?.at(-1) || '正文'}
                              </h3>
                              <Badge>BM25 {hit.bm25Score.toFixed(4)}</Badge>
                            </div>
                            <p className="evidence-excerpt">{hit.document}</p>
                            <Citations entries={[hit]} openSource={openSource} />
                            <p className="footnote mt-2 font-mono">
                              命中词项：{hit.matchedTokens.join(' / ')}
                            </p>
                          </article>
                        </InkRiseItem>
                      ))
                    ) : (
                      <Empty title="未命中匹配词项">
                        可调整字段名称或关键词；统计未命中不代表语义检索无法召回相关条款。
                      </Empty>
                    )}
                  </>
                )}
              </Panel>
            </ContentTransition>
          </div>
        )}
      </ContentTransition>
    </div>
  );
}
