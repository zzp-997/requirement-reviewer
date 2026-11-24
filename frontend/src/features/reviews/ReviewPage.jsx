import PageHeading from '../../components/PageHeading.jsx';
import { useEffect, useRef, useState } from 'react';
import { assessmentSummary, download, reviewMatches, unitPriority } from '../../lib/api.js';
import { reviewApi } from '../../lib/services.js';
import { useResource } from '../../lib/hooks.js';
import { useWorkbench } from '../../lib/context.js';
import {
  ContentTransition,
  InkRiseItem,
  PresenceReveal,
  useInteractionMotion,
} from '../../lib/motion.jsx';
import { reviewAction, reviewStage } from './reviewFlow.js';
import ReviewUnitResult from './ReviewUnitResult.jsx';
import {
  Select,
  SelectOption,
  Badge,
  Button,
  PageAction,
  Citations,
  Details,
  Field,
  Icon,
  Notice,
  Panel,
  RunDetails,
  Steps,
} from '../../components/ui.jsx';

const initialInput = { text: '', mode: 'vector', topK: 3, candidateK: 10 };
const listHistory = reviewApi.list;

export default function ReviewPage({ active }) {
  const { task, openSource } = useWorkbench();
  const history = useResource(listHistory, active);
  const [input, setInput] = useState(initialInput),
    [record, setRecord] = useState(null),
    [selected, setSelected] = useState('');
  const [planCurrent, setPlanCurrent] = useState(false);
  const [verdict, setVerdict] = useState(''),
    [notes, setNotes] = useState('');
  const [message, setMessage] = useState(''),
    [loading, setLoading] = useState(false);
  const [historic, setHistoric] = useState(false);
  const [viewStep, setViewStep] = useState(0),
    [focusTick, setFocusTick] = useState(0),
    [recoveryNeeded, setRecoveryNeeded] = useState(false);
  const stageHeading = useRef(null);
  const { movement } = useInteractionMotion();
  const loadSequence = useRef(0);

  const matches = reviewMatches(record, input),
    busy = !!task.busy || loading;
  const completed = record?.assessment?.status === 'completed',
    summary = assessmentSummary(record);
  const stale = !!record && !matches;
  const reached = stale ? 0 : reviewStage(record);
  const savedHuman = record?.humanReviews?.at(-1);
  const humanSaved =
    completed &&
    !!savedHuman &&
    savedHuman.verdict === verdict &&
    (savedHuman.notes || '') === notes;

  const action = reviewAction({
    step: viewStep,
    record,
    matches,
    recoveryNeeded,
    humanSaved,
    hasVerdict: !!verdict,
  });

  function showStep(value) {
    setViewStep(value);
    setFocusTick((previous) => previous + 1);
  }

  useEffect(() => {
    if (!active || !focusTick) return;
    stageHeading.current?.focus({ preventScroll: true });
    stageHeading.current?.scrollIntoView({
      block: 'start',
      behavior: movement ? 'smooth' : 'instant',
    });
  }, [active, viewStep, focusTick]);

  function applyRecord(next, restore = false) {
    setRecord(next);
    setSelected(next.plan.planId);
    setHistoric(restore);
    showStep(reviewStage(next));
    if (restore)
      setInput({
        text: next.plan.originalText,
        mode: next.plan.retrievalMode,
        topK: next.plan.topK,
        candidateK: next.plan.candidateK,
      });
    const human = next.humanReviews?.at(-1);
    setVerdict(human?.verdict || '');
    setNotes(human?.notes || '');
    try {
      localStorage.setItem('requirement-plan-id', next.plan.planId);
    } catch {
      /* Persistence is optional. */
    }
  }

  useEffect(() => {
    let identifier;
    try {
      identifier = localStorage.getItem('requirement-plan-id');
    } catch {
      return;
    }
    if (!/^[a-f0-9]{32}$/.test(identifier || '')) return;
    const id = ++loadSequence.current,
      controller = new AbortController();
    setLoading(true);
    reviewApi
      .read(identifier, { signal: controller.signal })
      .then((next) => {
        if (id === loadSequence.current) {
          applyRecord(next, true);
          setMessage('已恢复上次评审记录。');
        }
      })
      .catch((error) => {
        if (error.name !== 'AbortError' && id === loadSequence.current)
          setMessage(`恢复未完成：${error.message}`);
      })
      .finally(() => {
        if (id === loadSequence.current) setLoading(false);
      });
    return () => {
      loadSequence.current++;
      controller.abort();
    };
  }, []);

  function edit(key, value) {
    loadSequence.current++;
    setInput((previous) => ({ ...previous, [key]: value }));
    setPlanCurrent(false);
    setRecoveryNeeded(false);
    setViewStep(0);
    setMessage('');
  }

  async function preview() {
    loadSequence.current++;
    setPlanCurrent(false);
    await task.run('正在预览需求', async () => {
      const plan = await reviewApi.preview({
        text: input.text,
        retrieval_mode: input.mode,
        top_k: input.topK,
        candidate_k: input.candidateK,
      });
      applyRecord({ plan, run: null });
      setPlanCurrent(true);
      setRecoveryNeeded(false);
      setMessage('');
      await history.reload();
    });
  }

  async function replay(identifier = selected) {
    if (!identifier) return;
    await task.run('正在回看评审记录', async () => {
      const id = ++loadSequence.current;
      const next = await reviewApi.read(identifier);
      if (id === loadSequence.current) {
        applyRecord(next, true);
        setPlanCurrent(false);
        setRecoveryNeeded(false);
        setMessage('已打开评审记录。');
      }
    });
  }

  async function retrieve() {
    if (!matches || record?.run || recoveryNeeded || busy) return;
    await task.run('正在查找规范', async () => {
      let requestStarted = false;
      try {
        const plan = planCurrent
          ? record.plan
          : await reviewApi.preview({
              text: input.text,
              retrieval_mode: input.mode,
              top_k: input.topK,
              candidate_k: input.candidateK,
            });
        if (!planCurrent) applyRecord({ plan, run: null });
        setPlanCurrent(false);
        setRecoveryNeeded(true);
        requestStarted = true;
        const next = await reviewApi.retrieve(plan.planId, {
          plan_hash: plan.planHash,
          max_model_requests: plan.maxModelRequests,
        });
        applyRecord(next);
        setRecoveryNeeded(false);
        setMessage(next.run?.status === 'completed' ? '' : '规范查找未完成，请查看处理进度。');
        await history.reload();
      } catch (error) {
        setMessage(
          requestStarted ? '连接中断，请查看已保存的处理进度。' : '暂时无法检查需求，请稍后再试。',
        );
        throw error;
      }
    });
  }

  async function generateAssessment() {
    if (
      !matches ||
      record?.run?.status !== 'completed' ||
      record?.assessment ||
      recoveryNeeded ||
      busy
    )
      return;
    const id = record.plan.planId;
    await task.run('正在生成评审', async () => {
      let requestStarted = false;
      try {
        const next = await reviewApi.prepare(id);
        applyRecord(next);
        if (next.assessment) {
          setMessage('已打开保存的评审结果。');
          return;
        }
        const prepared = next.assessmentPlan;
        setRecoveryNeeded(true);
        requestStarted = true;
        const result = await reviewApi.assess(id, {
          assessment_hash: prepared.assessmentHash,
          max_generation_requests: prepared.maxGenerationRequests,
        });
        applyRecord(result);
        setRecoveryNeeded(false);
        setMessage(result.assessment?.status === 'completed' ? '' : '评审未完成，请查看处理进度。');
        await history.reload();
      } catch (error) {
        setMessage(
          requestStarted ? '连接中断，请查看已保存的评审进度。' : '暂时无法准备评审，请稍后再试。',
        );
        throw error;
      }
    });
  }

  async function saveHuman(event) {
    event.preventDefault();
    if (!completed || !verdict) return;
    await task.run('正在保存人工核对', async () => {
      applyRecord(
        await reviewApi.saveReview(record.plan.planId, {
          result_hash: record.assessment.resultHash,
          verdict,
          notes,
        }),
      );
      setMessage('核对意见已落印保存。');
      await history.reload();
    });
  }

  function newReview() {
    loadSequence.current++;
    setInput(initialInput);
    setRecord(null);
    setSelected('');
    setPlanCurrent(false);
    setVerdict('');
    setNotes('');
    setMessage('');
    setRecoveryNeeded(false);
    showStep(0);
    try {
      localStorage.removeItem('requirement-plan-id');
    } catch {
      /* Keep working without storage. */
    }
  }

  function proceed() {
    if (busy) return;
    if (action.id === 'preview') return preview();
    if (action.id === 'retrieve') return retrieve();
    if (action.id === 'generate') return generateAssessment();
    if (action.id === 'replay') return replay(record.plan.planId);
    if (action.id === 'continue') return showStep(action.target);
    if (action.id === 'edit') return showStep(0);
    if (action.id === 'new') return newReview();
  }

  const titles = ['填写待评审需求', '检查需求单元', '核对规范证据', '核对评审结论'];
  const descriptions = [
    '粘贴待审需求全文，以空行自然划分不同事项。',
    '确认切分出的每个需求单元语义完整，再检索适用规范。',
    '审视命中的规范依据后生成结构化评审意见。',
    '评审结论已自动保存，可对照需求原文与规范批注补充人工核对。',
  ];

  return (
    <div className="page-stack">
      <PageHeading
        kicker="审阅与批注"
        meta={history.data?.total ? `已存 ${history.data.total} 份记录` : '逐单元对照现行规范'}
        title="需求评审"
        description="将待审需求拆解为可追溯单元，对照生效规范输出冲突、缺失条件与修改建议。"
      >
        <PageAction disabled={busy} onClick={newReview}>
          <Icon name="plus" />
          新建评审
        </PageAction>
      </PageHeading>

      <Steps
        labels={['填写需求', '检查单元', '规范证据', '核对结论']}
        current={viewStep}
        reached={reached}
        onSelect={showStep}
        disabled={busy}
      />

      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h2
            ref={stageHeading}
            tabIndex={-1}
            className="scroll-mt-24 text-[21px] font-bold outline-none"
          >
            {titles[viewStep]}
          </h2>
          <p className="mt-1.5 text-sm text-secondary">{descriptions[viewStep]}</p>
        </div>
        <Badge tone={!stale && humanSaved ? 'confirmed' : 'neutral'}>
          {!stale && humanSaved ? '人工核对已保存' : `0${viewStep + 1} / 04`}
        </Badge>
      </div>

      <PresenceReveal show={loading}>
        <Notice>正在恢复已保存记录…</Notice>
      </PresenceReveal>
      <PresenceReveal show={stale}>
        <Notice tone="warning">需求内容或设置已修改，请重新检查需求单元。</Notice>
      </PresenceReveal>
      <PresenceReveal show={!!message}>
        <p className="status-line" role="status">
          {message}
        </p>
      </PresenceReveal>

      <ContentTransition value={viewStep} className="min-w-0 space-y-7">
        {viewStep === 0 && (
          <Panel variant="sheet" title="待评审需求书稿" action={<Badge>最多 6000 字符</Badge>}>
            <form
              id="review-input-form"
              onSubmit={(event) => {
                event.preventDefault();
                proceed();
              }}
            >
              <fieldset disabled={busy}>
                <Field label="需求原文">
                  <textarea
                    aria-label="需求原文"
                    rows="11"
                    maxLength="6000"
                    required
                    value={input.text}
                    onChange={(e) => edit('text', e.target.value)}
                    placeholder="粘贴待评审需求内容，用空行分隔不同业务事项（支持最多 5 个需求单元）。"
                  />
                </Field>
                <div className="input-count">{input.text.length} / 6000</div>
                <Details title="检索参数设置">
                  <div className="grid gap-4 pt-1 sm:grid-cols-2">
                    <Field label="检索方式">
                      <Select value={input.mode} onValueChange={(value) => edit('mode', value)}>
                        <SelectOption value="vector">语义检索</SelectOption>
                        <SelectOption value="hybrid">语义与关键词混合</SelectOption>
                      </Select>
                    </Field>
                    <Field label="每单元证据数">
                      <Select
                        value={input.topK}
                        onValueChange={(value) => edit('topK', Number(value))}
                      >
                        <SelectOption value="3">3条</SelectOption>
                        <SelectOption value="5">5条</SelectOption>
                      </Select>
                    </Field>
                  </div>
                  <PresenceReveal show={input.mode === 'hybrid'}>
                    <div className="pt-1 sm:w-1/2 sm:pr-2">
                      <Field label="每路候选数">
                        <Select
                          value={input.candidateK}
                          onValueChange={(value) => edit('candidateK', Number(value))}
                        >
                          <SelectOption value="10">10条</SelectOption>
                          <SelectOption value="20">20条</SelectOption>
                        </Select>
                      </Field>
                    </div>
                  </PresenceReveal>
                  <p className="muted mt-1">单次评审最多拆分为 5 个独立需求单元。</p>
                </Details>
              </fieldset>
            </form>
          </Panel>
        )}

        {(viewStep === 1 || viewStep === 2) && record && (
          <Panel
            title={viewStep === 1 ? '本次检查单元' : '已检索的规范证据'}
            action={<Badge>{record.plan.units.length}个单元</Badge>}
          >
            {record.plan.units.map((unit, index) => {
              const retrieved = record.run?.units.find((item) => item.unit.unitId === unit.unitId);
              const hits = retrieved?.retrieval?.hits || [];
              return viewStep === 1 ? (
                <InkRiseItem key={unit.unitId} index={index} className="evidence">
                  <article>
                    <div className="mb-2.5 flex flex-wrap items-center gap-3">
                      <span className="font-mono text-xs font-medium text-cinnabar">
                        {String(index + 1).padStart(2, '0')}
                      </span>
                      <strong className="text-sm font-bold text-ink">单元 {index + 1}</strong>
                      <span className="font-mono text-xs text-muted">
                        需求第 {unit.startLine}–{unit.endLine} 行
                      </span>
                    </div>
                    <blockquote className="border-l-2 border-ink/30 bg-surface/55 py-2.5 pr-4 pl-4 text-[15px] leading-[1.85] whitespace-pre-wrap text-body">
                      {unit.text}
                    </blockquote>
                  </article>
                </InkRiseItem>
              ) : (
                <Details
                  key={unit.unitId}
                  title={`单元 ${index + 1} · 命中 ${hits.length} 条规范证据`}
                  open={index === 0}
                >
                  <blockquote className="mb-4 border-l-2 border-ink bg-surface/75 p-3.5 text-sm leading-7 whitespace-pre-wrap text-body">
                    {unit.text}
                  </blockquote>
                  {hits.length ? (
                    hits.map((hit, i) => (
                      <article key={hit.datasetId + hit.chunkId + i} className="evidence">
                        <Citations entries={[hit]} openSource={openSource} />
                        <pre>{hit.document}</pre>
                      </article>
                    ))
                  ) : (
                    <Notice tone="warning">暂无适用规范，评审将标记为无法判定。</Notice>
                  )}
                </Details>
              );
            })}
            {record.run && record.run.status !== 'completed' && (
              <Notice tone="warning">
                检索状态：{record.run.status}。{record.run.message} 请查看处理进度。
              </Notice>
            )}
            {record.assessment && !completed && (
              <Notice tone="warning">{summary.description} 请查看处理进度。</Notice>
            )}
          </Panel>
        )}

        {viewStep === 3 && record && (
          <>
            {record.assessmentPlan && (
              <div id="review-result" className="space-y-8">
                <Panel
                  title="评审结论总览"
                  action={
                    <Button
                      variant="ghost"
                      onClick={() => download(record, 'rag-requirement-review.json')}
                    >
                      导出记录
                    </Button>
                  }
                >
                  <div
                    className={`assessment-summary notice-${summary.tone}`}
                    data-testid="assessment-summary"
                  >
                    <div className="mb-2.5 flex items-center gap-2">
                      <Badge tone={summary.tone}>{completed ? '评审结果' : '当前进度'}</Badge>
                    </div>
                    <h2>{summary.title}</h2>
                    <p>{summary.description}</p>
                    {completed && (
                      <div className="assessment-counts">
                        {[
                          ['issues', '需处理'],
                          ['undetermined', '无法判定'],
                          ['supported', '证据支持'],
                        ].map(([id, label]) => (
                          <span key={id}>
                            <strong>
                              {record.assessment.result.units.filter((u) => u.status === id).length}
                            </strong>
                            {label}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {completed && (
                    <div className="mt-8 space-y-8">
                      {[...record.assessment.result.units]
                        .sort((a, b) => unitPriority(a) - unitPriority(b))
                        .map((unit, idx) => (
                          <InkRiseItem key={unit.unit.unitId} index={idx}>
                            <ReviewUnitResult unit={unit} openSource={openSource} />
                          </InkRiseItem>
                        ))}
                    </div>
                  )}

                  <Details
                    title={`本次选用的规范原文（${record.assessmentPlan.evidence.length} 条）`}
                  >
                    <p className="muted mb-2 font-mono">
                      {record.assessmentPlan.promptVersion} · 共{' '}
                      {record.assessmentPlan.evidence.length} 条证据
                    </p>
                    {record.assessmentPlan.evidence.map((entry) => (
                      <article className="evidence" key={entry.id}>
                        <Citations entries={[entry]} openSource={openSource} />
                        <pre>{entry.text}</pre>
                      </article>
                    ))}
                  </Details>
                </Panel>
              </div>
            )}

            {completed && (
              <Panel
                variant="sheet"
                title="人工核对（可选）"
                action={
                  <Badge
                    tone={
                      record.humanReviews?.at(-1)?.verdict === 'pass'
                        ? 'confirmed'
                        : record.humanReviews?.at(-1)?.verdict === 'improve'
                          ? 'warning'
                          : 'neutral'
                    }
                  >
                    {record.humanReviews?.at(-1)?.verdict === 'pass'
                      ? '评审正确'
                      : record.humanReviews?.at(-1)?.verdict === 'improve'
                        ? '评审需改进'
                        : '尚未核对'}
                  </Badge>
                }
              >
                <p className="muted mb-4">
                  核对模型判断、引用出处与修改建议是否准确。注：“评审正确”不代表需求本身已符合规范。
                </p>
                <form id="review-human-form" onSubmit={saveHuman}>
                  <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
                    <Field label="核对结论">
                      <Select
                        aria-label="人工核对结论"
                        value={verdict}
                        onValueChange={(value) => setVerdict(value)}
                        required
                      >
                        <SelectOption value="">请选择</SelectOption>
                        <SelectOption value="pass">评审正确</SelectOption>
                        <SelectOption value="improve">评审需改进</SelectOption>
                      </Select>
                    </Field>
                    <Field label="备注（可选）">
                      <textarea
                        maxLength="1000"
                        rows="2"
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                      />
                    </Field>
                  </fieldset>
                </form>
              </Panel>
            )}
          </>
        )}
      </ContentTransition>

      {record && (viewStep === 1 || viewStep === 2) && (
        <Details title="执行范围与预算详情">
          <p className="font-mono text-xs text-muted">
            {record.plan.units.length} 个需求单元 · 每单元最多 {record.plan.topK} 条规范证据
          </p>
          <p className="mt-1 font-mono text-xs text-muted">
            查找规范最多 {record.plan.maxModelRequests} 次 Embedding；生成评审最多{' '}
            {record.assessmentPlan?.maxGenerationRequests ?? 1} 次生成，不使用重排。
          </p>
        </Details>
      )}

      <div className="review-action-bar" aria-label="当前步骤操作">
        <div className="flex flex-wrap items-center gap-3">
          {viewStep > 0 && (
            <Button disabled={busy} onClick={() => showStep(viewStep - 1)}>
              上一步
            </Button>
          )}
          {action.hint && (
            <p className="text-xs text-secondary" role="status">
              {action.hint}
            </p>
          )}
        </div>
        <Button
          variant="primary"
          className="w-full sm:w-auto sm:min-w-48"
          form={
            action.id === 'save'
              ? 'review-human-form'
              : action.id === 'preview'
                ? 'review-input-form'
                : undefined
          }
          type={action.id === 'save' || action.id === 'preview' ? 'submit' : 'button'}
          onClick={action.id === 'save' || action.id === 'preview' ? undefined : proceed}
          disabled={
            busy || (viewStep === 0 && !input.text.trim()) || (action.id === 'save' && !verdict)
          }
          loading={!!task.busy}
          loadingLabel={task.busy || '处理中…'}
        >
          {action.label}
        </Button>
      </div>

      <Details title="查阅已保存的评审历史">
        <Panel
          variant="quiet"
          title="评审历史记录"
          action={
            <Button
              variant="ghost"
              disabled={busy || history.loading}
              onClick={history.reload}
              aria-label="刷新评审历史"
            >
              <Icon name="refresh" />
            </Button>
          }
        >
          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
            <Field label="选择保存记录">
              <Select
                aria-label="选择评审历史"
                value={selected}
                disabled={busy || history.loading}
                onValueChange={(value) => setSelected(value)}
              >
                <SelectOption value="">选择评审记录</SelectOption>
                {history.data?.records.map((item) => (
                  <SelectOption value={item.planId} key={item.planId}>
                    {item.humanVerdict === 'pass'
                      ? '已核对'
                      : item.humanVerdict === 'improve'
                        ? '需改进'
                        : '未核对'}{' '}
                    · {item.requirementPreview}
                  </SelectOption>
                ))}
              </Select>
            </Field>
            <div className="mb-4 flex gap-2">
              <Button disabled={!selected || busy} onClick={() => replay(selected)}>
                打开记录
              </Button>
              <Button
                variant="ghost"
                disabled={!record || busy}
                onClick={() => replay(record.plan.planId)}
              >
                回看当前
              </Button>
            </div>
          </div>
          <p className="footnote font-mono">
            共 {history.data?.total ?? 0} 条记录
            {history.data?.truncated ? ' · 展示最近 50 条' : ''}
          </p>
          {history.data?.unreadableCount > 0 && (
            <Notice tone="warning">
              {history.data.unreadableCount} 条历史记录暂不可读，原文件已保留。
            </Notice>
          )}
          {history.error && <Notice tone="danger">刷新失败，已有列表保留。{history.error}</Notice>}
        </Panel>
      </Details>

      {record && (
        <RunDetails
          data={{
            planId: record.plan.planId,
            thisRequest: {
              modelRequests: record.requestModelRequests ?? 0,
              generationRequests: record.requestGenerationRequests ?? 0,
              rerankRequests: record.requestRerankRequests ?? 0,
            },
            retrieval: record.run,
            assessment: record.assessment && {
              ...record.assessment,
              rawResponse: undefined,
              result: undefined,
            },
            humanReviews: record.humanReviews,
          }}
          historic={historic}
        />
      )}
    </div>
  );
}
