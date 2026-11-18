import PageHeading from '../../components/PageHeading.jsx';
import { useEffect, useRef, useState } from 'react';
import { assessmentSummary, download, reviewMatches, unitPriority } from '../../lib/api.js';
import { reviewApi } from '../../lib/services.js';
import { useResource } from '../../lib/hooks.js';
import { useWorkbench } from '../../lib/context.js';
import { ContentTransition, useInteractionMotion } from '../../lib/motion.jsx';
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
    // Changing input modality alone must never steal focus from a field.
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
          setMessage('已打开上次评审。');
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
        // Saved drafts are refreshed before execution; preview itself remains model-free.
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
        // Scope is refreshed only after the user explicitly chooses Generate.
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
      setMessage('核对意见已保存。');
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
    '粘贴完整需求，用空行分隔不同事项。',
    '确认每个单元保留了完整条件，再检索对应规范。',
    '核对适用规范后，生成评审结论。',
    '结果已自动保存，可按需填写核对意见。',
  ];
  return (
    <div className="page-stack">
      <PageHeading
        number="02"
        english="REQUIREMENT REVIEW"
        title="需求评审"
        description="对照现行规范，检查问题与待确认事项。"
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
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2
            ref={stageHeading}
            tabIndex={-1}
            className="scroll-mt-24 text-lg font-bold outline-none"
          >
            {titles[viewStep]}
          </h2>
          <p className="mt-2 text-sm text-muted">{descriptions[viewStep]}</p>
        </div>
        <Badge tone={!stale && humanSaved ? 'confirmed' : 'neutral'}>
          {!stale && humanSaved ? '人工核对已保存' : '第' + (viewStep + 1) + '步，共4步'}
        </Badge>
      </div>
      {loading && <Notice>正在恢复已保存记录…</Notice>}
      {stale && <Notice tone="warning">需求已修改，请重新检查。</Notice>}
      {message && (
        <p className="status-line" role="status">
          {message}
        </p>
      )}
      <ContentTransition value={viewStep} className="min-w-0 space-y-5">
        {viewStep === 0 && (
          <Panel title="待评审需求" action={<Badge>最多6000字符</Badge>}>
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
                    rows="12"
                    maxLength="6000"
                    required
                    value={input.text}
                    onChange={(e) => edit('text', e.target.value)}
                    placeholder="粘贴待评审需求，用空行分隔段落。"
                  />
                </Field>
                <div className="input-count">{input.text.length} / 6000</div>
                <Details title="检索设置">
                  <div className="space-y-3">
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
                    {input.mode === 'hybrid' && (
                      <Field label="每路候选数">
                        <Select
                          value={input.candidateK}
                          onValueChange={(value) => edit('candidateK', Number(value))}
                        >
                          <SelectOption value="10">10条</SelectOption>
                          <SelectOption value="20">20条</SelectOption>
                        </Select>
                      </Field>
                    )}
                    <p className="muted">支持最多5个需求单元。</p>
                  </div>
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
                <article className="evidence" key={unit.unitId}>
                  <div className="mb-3 flex flex-wrap items-center gap-3">
                    <Badge>单元 {index + 1}</Badge>
                    <span className="text-xs text-muted">
                      需求第{unit.startLine}–{unit.endLine}行
                    </span>
                  </div>
                  <pre>{unit.text}</pre>
                </article>
              ) : (
                <Details
                  key={unit.unitId}
                  title={'单元 ' + (index + 1) + ' · ' + hits.length + '条规范证据'}
                  open={index === 0}
                >
                  <blockquote className="mb-4 whitespace-pre-wrap text-sm">{unit.text}</blockquote>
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
              <div id="review-result">
                <Panel
                  title="评审结论"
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
                    <div className="flex items-center gap-2 mb-3">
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
                    <div className="mt-6 space-y-6">
                      {[...record.assessment.result.units]
                        .sort((a, b) => unitPriority(a) - unitPriority(b))
                        .map((unit) => (
                          <ReviewUnitResult
                            key={unit.unit.unitId}
                            unit={unit}
                            openSource={openSource}
                          />
                        ))}
                    </div>
                  )}
                  <Details
                    title={'本次选用的规范原文（' + record.assessmentPlan.evidence.length + '条）'}
                  >
                    <p className="muted">
                      {record.assessmentPlan.promptVersion} ·{' '}
                      {record.assessmentPlan.evidence.length}条证据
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
                title="人工核对（可选）"
                action={
                  <Badge
                    tone={record.humanReviews?.at(-1)?.verdict === 'pass' ? 'success' : 'neutral'}
                  >
                    {record.humanReviews?.at(-1)?.verdict === 'pass'
                      ? '评审正确'
                      : record.humanReviews?.at(-1)?.verdict === 'improve'
                        ? '评审需改进'
                        : '尚未核对'}
                  </Badge>
                }
              >
                <p className="muted mb-4">核对判断、引用与建议。评审正确不代表需求本身符合规范。</p>
                <form id="review-human-form" onSubmit={saveHuman}>
                  <fieldset disabled={busy}>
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
        <Details title="执行详情">
          <p className="text-xs text-muted">
            {record.plan.units.length}个需求单元，每单元最多{record.plan.topK}
            条规范证据。
          </p>
          <p className="text-xs text-muted">
            查找规范最多{record.plan.maxModelRequests}次Embedding；生成评审最多
            {record.assessmentPlan?.maxGenerationRequests ?? 1}
            次生成，不使用重排。
          </p>
        </Details>
      )}
      <div
        className="sticky bottom-0 z-20 -mx-1 flex flex-col gap-4 rounded-paper border border-line border-t-ink/60 bg-canvas/95 p-4 backdrop-blur-sm sm:flex-row sm:items-center sm:justify-between"
        aria-label="当前步骤操作"
      >
        <div className="flex items-center gap-4">
          {viewStep > 0 && (
            <Button disabled={busy} onClick={() => showStep(viewStep - 1)}>
              上一步
            </Button>
          )}
          <p className="text-xs text-muted" role="status">
            {action.hint}
          </p>
        </div>
        <Button
          variant="primary"
          className="w-full sm:w-auto sm:min-w-52"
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
      <Details title="查看评审历史">
        <Panel
          title="评审历史"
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
          <div className="flex gap-2 mt-3">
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
          <p className="footnote">
            {history.data?.total ?? 0}条记录
            {history.data?.truncated ? ' · 最近50条' : ''}
          </p>
          {history.data?.unreadableCount > 0 && (
            <Notice tone="warning">
              {history.data.unreadableCount}条历史记录暂不可读，原文件已保留。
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
