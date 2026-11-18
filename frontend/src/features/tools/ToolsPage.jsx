import PageHeading from '../../components/PageHeading.jsx';
import { useEffect, useState } from 'react';
import { questionApi } from '../../lib/services.js';
import { useResource } from '../../lib/hooks.js';
import { useWorkbench } from '../../lib/context.js';
import AnimatedTabs from '../../components/AnimatedTabs.jsx';
import { ContentTransition } from '../../lib/motion.jsx';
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
  const item = cases.data?.cases.find((c) => c.id === selected);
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
        number="04"
        english="QUALITY & EVIDENCE"
        title="效果评估"
        description="比较检索依据，回看固定题与人工核对记录。"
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
            <Panel
              title="选择固定题"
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
              <Field label="核对题目">
                <Select
                  value={selected}
                  disabled={!!task.busy}
                  onValueChange={(value) => setSelected(value)}
                >
                  <SelectOption value="">选择一道题</SelectOption>
                  {cases.data?.cases.map((c) => (
                    <SelectOption key={c.id} value={c.id}>
                      {c.sourceName} · {c.title}
                    </SelectOption>
                  ))}
                </Select>
              </Field>
              <p className="footnote">
                {cases.data?.cases.length ?? 0}题 · {cases.data?.reviewed ?? 0}题有人工记录
              </p>
              {cases.error && <Notice tone="danger">{cases.error}</Notice>}
            </Panel>
            <Panel>
              {!item ? (
                <Empty icon="lab" title="选择一道固定题">
                  可回看已有结果，或填入知识问答执行新检索。
                </Empty>
              ) : (
                <div className="space-y-5">
                  <div className="flex justify-between gap-3">
                    <h2>{item.title}</h2>
                    <Badge tone={item.ready === false ? 'warning' : 'success'}>
                      {item.ready === false ? '依据待核对' : '可执行'}
                    </Badge>
                  </div>
                  <p className="text-lg">{item.question}</p>
                  {item.blockedMessage && <Notice tone="warning">{item.blockedMessage}</Notice>}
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

                  <Details title="人工核对要点">
                    <ul className="checkpoints">
                      {item.checks.map((check) => (
                        <li key={check.id}>{check.text}</li>
                      ))}
                    </ul>
                    <Button
                      variant="ghost"
                      onClick={() =>
                        openSource(item.source, [item.reference.startLine, item.reference.endLine])
                      }
                    >
                      查看核对原文
                    </Button>
                  </Details>
                </div>
              )}
            </Panel>
          </div>
        ) : (
          <div className="workspace-grid">
            <Panel title="关键词检索">
              <form onSubmit={bm25}>
                <fieldset disabled={!!task.busy}>
                  <Field label="检索问题">
                    <textarea
                      rows="5"
                      maxLength="2000"
                      required
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="输入规范中的字段或数字条件"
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
                    className="w-full"
                    loading={task.busy === '正在计算关键词检索'}
                    loadingLabel="正在检索…"
                  >
                    检索关键词
                  </Button>
                </fieldset>
              </form>
            </Panel>
            <Panel title="关键词匹配结果" action={result && <Badge>{result.hits.length}条</Badge>}>
              {!result ? (
                <Empty icon="lab" title="等待检索">
                  只匹配当前生效规范中的词项。
                </Empty>
              ) : (
                <>
                  <p className="muted">
                    {result.indexedChunks}个片段 · {result.elapsedMs}ms
                  </p>
                  {result.hits.length ? (
                    result.hits.map((hit) => (
                      <article className="evidence" key={hit.chunkId}>
                        <div className="flex justify-between gap-3">
                          <h3>{hit.metadata.headingPath?.at(-1) || '正文'}</h3>
                          <Badge>BM25 {hit.bm25Score.toFixed(4)}</Badge>
                        </div>
                        <pre>{hit.document}</pre>
                        <Citations entries={[hit]} openSource={openSource} />
                        <p className="footnote">匹配词项：{hit.matchedTokens.join(' / ')}</p>
                      </article>
                    ))
                  ) : (
                    <Empty title="没有匹配词项">
                      可调整字段或关键词，不代表规范一定没有相关内容。
                    </Empty>
                  )}
                </>
              )}
            </Panel>
          </div>
        )}
      </ContentTransition>
    </div>
  );
}
