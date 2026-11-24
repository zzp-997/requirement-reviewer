import PageHeading from '../../components/PageHeading.jsx';
import { useCallback, useEffect, useRef, useState } from 'react';
import { download, fileName } from '../../lib/api.js';
import { knowledgeApi, uploadApi } from '../../lib/services.js';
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
  Confirm,
  Details,
  Empty,
  Field,
  Icon,
  Notice,
  Panel,
  RunDetails,
  Steps,
} from '../../components/ui.jsx';

const loadDrafts = uploadApi.list;

export default function KnowledgePage({ active, intent }) {
  const { catalog, status, reloadKnowledge, task, openSource, navigate } = useWorkbench();
  const drafts = useResource(loadDrafts, active);

  useEffect(() => {
    const refresh = () => {
      if (active && !task.busy) drafts.reload();
    };
    window.addEventListener('focus', refresh);
    return () => window.removeEventListener('focus', refresh);
  }, [active, task.busy, drafts.reload]);

  const [tab, setTab] = useState('catalog'),
    [targetId, setTargetId] = useState('');
  const [file, setFile] = useState(null),
    [size, setSize] = useState(400),
    [overlap, setOverlap] = useState(60);
  const [preview, setPreview] = useState(null),
    [plan, setPlan] = useState(null),
    [planError, setPlanError] = useState('');
  const [view, setView] = useState('original'),
    [page, setPage] = useState(0),
    [confirm, setConfirm] = useState(false),
    [lastRun, setLastRun] = useState(null);

  const generation = useRef(0),
    planSequence = useRef(0);
  const versions = catalog.data?.versions || [];
  const current = versions.filter((v) => v.isCurrent);
  const activeCount = current.filter((v) => v.isActive).length;
  const target = versions.find((v) => v.documentId === targetId && v.isCurrent && v.isActive);
  const targetVersion = target?.versionId;
  const changed =
    preview && (preview.chunkSize !== Number(size) || preview.overlap !== Number(overlap));

  useEffect(() => {
    if (!intent) return;
    setTab(intent.tab === 'upload-preserve' ? 'upload' : intent.tab);
    setConfirm(false);
    if (intent.tab === 'upload') setTargetId('');
  }, [intent]);

  const refreshPlan = useCallback(
    async (id, signal) => {
      const sequence = ++planSequence.current;
      setPlanError('');
      try {
        if (targetId && !targetVersion) throw new Error('目标版本已变化，请重新选择更新目标。');
        const next = await uploadApi.plan(
          id,
          targetId ? { document_id: targetId, expected_version_id: targetVersion } : null,
          { signal },
        );
        if (sequence === planSequence.current) setPlan(next);
        return next;
      } catch (error) {
        if (error.name !== 'AbortError' && sequence === planSequence.current) {
          setPlan(null);
          setPlanError(error.message);
        }
        return null;
      }
    },
    [targetId, targetVersion],
  );

  useEffect(() => {
    setPlan(null);
    setConfirm(false);
    if (!preview) return;
    const controller = new AbortController();
    refreshPlan(preview.uploadId, controller.signal);
    return () => {
      planSequence.current++;
      controller.abort();
    };
  }, [preview, refreshPlan]);

  useEffect(() => {
    if (plan?.status !== 'processing' || !preview) return;
    const timer = setTimeout(async () => {
      const next = await refreshPlan(preview.uploadId);
      if (next?.indexed) {
        await Promise.allSettled([drafts.reload(), reloadKnowledge()]);
      }
    }, 1500);
    return () => clearTimeout(timer);
  }, [plan, preview, refreshPlan, drafts.reload, reloadKnowledge]);

  function startUpload(document = null) {
    setTargetId(document?.documentId || '');
    setConfirm(false);
    setTab('upload');
  }

  async function previewDocument(event) {
    event.preventDefault();
    const sequence = ++generation.current;
    await task.run('正在预览文档', async () => {
      if (
        !Number.isInteger(Number(size)) ||
        !Number.isInteger(Number(overlap)) ||
        Number(size) < 100 ||
        Number(size) > 2000 ||
        Number(overlap) < 0 ||
        Number(overlap) > Math.min(500, Math.floor(Number(size) / 2))
      )
        throw new Error('块长度须为100–2000字符，重叠不能超过块长度的一半。');
      let next;
      if (file) {
        if (!/\.(md|txt)$/i.test(file.name) || file.size > 2 * 1024 * 1024)
          throw new Error('请选择2 MiB以内、UTF-8编码的MD/TXT文件。');
        const form = new FormData();
        form.append('file', file);
        form.append('chunk_size', size);
        form.append('overlap', overlap);
        next = await uploadApi.preview(form);
      } else if (preview)
        next = await uploadApi.repreview(preview.uploadId, {
          chunk_size: Number(size),
          overlap: Number(overlap),
        });
      else throw new Error('请先选择文件。');
      if (sequence !== generation.current) return;
      setPreview(next);
      setFile(null);
      setPlan(null);
      setView('original');
      setPage(0);
      setLastRun(null);
      await drafts.reload();
    });
  }

  async function openDraft(id) {
    if (!id) return;
    await task.run('正在打开上传草稿', async () => {
      const next = await uploadApi.read(id);
      generation.current++;
      setFile(null);
      setPreview(next);
      setSize(next.chunkSize);
      setOverlap(next.overlap);
      setPage(0);
      setConfirm(false);
      setLastRun(null);
    });
  }

  async function ingest() {
    if (
      !preview ||
      !plan ||
      plan.executionAvailable === false ||
      changed ||
      plan.indexed ||
      plan.status === 'processing' ||
      (targetId && !target)
    )
      return;
    const frozen = {
      id: preview.uploadId,
      hash: plan.previewHash,
      maximum: plan.remainingRequests,
      target: target && { document_id: target.documentId, expected_version_id: target.versionId },
    };
    setConfirm(false);
    await task.run('正在发布规范', async () => {
      try {
        const next = await uploadApi.publish(
          frozen.id,
          {
            preview_hash: frozen.hash,
            max_requests: frozen.maximum,
            ...(frozen.target || {}),
          },
          !!frozen.target,
        );
        setLastRun(next);
      } finally {
        await Promise.allSettled([refreshPlan(frozen.id), drafts.reload(), reloadKnowledge()]);
      }
    });
  }

  async function changeStatus(version) {
    await task.run('正在更新规范状态', async () => {
      try {
        await knowledgeApi.changeStatus(version.documentId, {
          expected_version_id: version.versionId,
          status: version.isActive ? 'disabled' : 'active',
        });
      } finally {
        await Promise.allSettled([reloadKnowledge(), drafts.reload()]);
      }
    });
  }

  const rows = preview
    ? view === 'chunks'
      ? preview.chunks
      : (view === 'original' ? preview.originalText : preview.cleanedText).split('\n')
    : [];
  const perPage = view === 'chunks' ? 20 : 100,
    pageCount = Math.max(1, Math.ceil(rows.length / perPage));

  return (
    <div className="page-stack">
      <PageHeading
        kicker="典藏与版本"
        meta={
          catalog.data?.documentCount != null
            ? `${activeCount}份生效 · ${versions.length}个版本`
            : '正在读取目录'
        }
        title="规范管理"
        description="维护团队现行业务规范，完整保留历次修订版本与原文行号。"
      >
        <PageAction onClick={() => startUpload()} disabled={!!task.busy}>
          <Icon name="plus" />
          上传规范
        </PageAction>
      </PageHeading>

      <AnimatedTabs
        label="规范管理视图"
        value={tab}
        onChange={setTab}
        items={[
          {
            id: 'catalog',
            label: '规范目录',
            suffix: <span>{catalog.data?.documentCount ?? '—'}</span>,
          },
          { id: 'upload', label: '上传与分块' },
        ]}
      />

      <ContentTransition value={tab} className="page-stack">
        {tab === 'catalog' ? (
          <>
            <div className="metric-strip">
              <div>
                <span>当前生效</span>
                <strong>
                  {activeCount}
                  <small>份规范</small>
                </strong>
              </div>
              <div>
                <span>全部版本</span>
                <strong>
                  {versions.length}
                  <small>个版本</small>
                </strong>
              </div>
              <div>
                <span>可检索片段</span>
                <strong>
                  {status.data?.chunkCount ?? '—'}
                  <small>个片段</small>
                </strong>
              </div>
            </div>

            <Panel
              variant="bare"
              title="已登记规范"
              action={
                <Button
                  variant="ghost"
                  onClick={reloadKnowledge}
                  disabled={catalog.loading || !!task.busy}
                >
                  <Icon name="refresh" />
                  刷新
                </Button>
              }
            >
              {catalog.error && (
                <Notice tone="danger">目录刷新失败，保留已有内容。{catalog.error}</Notice>
              )}
              {!versions.length ? (
                <Empty
                  title={
                    catalog.loading
                      ? '正在读取规范目录'
                      : catalog.error
                        ? '暂时无法读取规范目录'
                        : '暂无已登记规范'
                  }
                >
                  {catalog.error
                    ? '请按上方状态提示检查存储，再手动刷新。'
                    : '上传并发布首份规范后，目录与版本记录将在此呈现。'}
                </Empty>
              ) : (
                <div className="catalog-list border-t border-ink/75">
                  {[...new Set(versions.map((v) => v.documentId))].map((id, idx) => {
                    const group = versions.filter((v) => v.documentId === id),
                      latest = group.find((v) => v.isCurrent),
                      title = group[0].title;
                    return (
                      <InkRiseItem key={id} index={idx}>
                        <article className="document-row">
                          <div className="flex min-w-0 flex-1 items-start gap-4">
                            <span className="document-symbol" aria-hidden="true">
                              <Icon name="file" />
                            </span>
                            <div className="min-w-0 flex-1">
                              <div className="document-title">
                                <h3>{title}</h3>
                                <Badge tone={latest?.isActive ? 'success' : 'neutral'}>
                                  {latest?.isActive ? '生效中' : '已停用'}
                                </Badge>
                              </div>
                              <p className="font-mono text-xs text-muted">
                                {latest
                                  ? `v${latest.versionNumber} · ${latest.chunkCount} 个片段 · ${fileName(latest.source)}`
                                  : '无当前版本'}
                              </p>
                              <Details title={`版本沿革 · ${group.length} 个版本`}>
                                <div className="pt-1">
                                  {group.map((v) => (
                                    <div className="version-row" key={v.versionId}>
                                      <span>
                                        v{v.versionNumber} · {v.isCurrent ? '当前版本' : '历史版本'}{' '}
                                        · {v.chunkCount} 片段
                                      </span>
                                      <Button variant="ghost" onClick={() => openSource(v.source)}>
                                        查看原文
                                      </Button>
                                    </div>
                                  ))}
                                </div>
                              </Details>
                            </div>
                          </div>

                          <div className="document-actions">
                            {latest && (
                              <>
                                <Button
                                  disabled={!!task.busy}
                                  onClick={() => openSource(latest.source)}
                                >
                                  查看原文
                                </Button>
                                {latest.isActive && (
                                  <Button
                                    disabled={!!task.busy}
                                    onClick={() => startUpload(latest)}
                                  >
                                    更新规范
                                  </Button>
                                )}
                                <Button
                                  variant="ghost"
                                  disabled={!!task.busy}
                                  onClick={() => changeStatus(latest)}
                                >
                                  {latest.isActive ? '停用' : '恢复'}
                                </Button>
                              </>
                            )}
                          </div>
                        </article>
                      </InkRiseItem>
                    );
                  })}
                </div>
              )}
            </Panel>
            <p className="footnote">停用规范不再参与在线检索，已有历史版本与原文引用永久保留。</p>
          </>
        ) : (
          <>
            <Steps
              labels={['选择文档', '检查分块', '发布入库']}
              current={plan?.indexed ? 3 : preview ? 1 : 0}
            />
            <div className="workspace-grid">
              <aside className="desk-aside">
                <Panel variant="sheet" title="上传与分块">
                  <form onSubmit={previewDocument}>
                    <fieldset disabled={!!task.busy}>
                      <label className="file-drop">
                        <Icon name="upload" />
                        <strong>{file?.name || '点击选择规范文档'}</strong>
                        <span>UTF-8 Markdown / TXT · 最大 2 MiB</span>
                        <input
                          aria-label="选择规范文件"
                          type="file"
                          accept=".md,.txt"
                          onChange={(event) => {
                            generation.current++;
                            setFile(event.target.files[0] || null);
                            setPreview(null);
                            setPlan(null);
                            setConfirm(false);
                          }}
                        />
                      </label>

                      <Field label="发布方式">
                        <Select
                          value={targetId}
                          onValueChange={(value) => {
                            setTargetId(value);
                            setConfirm(false);
                          }}
                        >
                          <SelectOption value="">新建独立规范</SelectOption>
                          {current
                            .filter((v) => v.isActive)
                            .map((v) => (
                              <SelectOption key={v.documentId} value={v.documentId}>
                                更新：{v.title} · v{v.versionNumber}
                              </SelectOption>
                            ))}
                        </Select>
                      </Field>

                      <Details title="分块参数设置">
                        <div className="grid grid-cols-2 gap-3 pt-1">
                          <Field label="块长度（字符）">
                            <input
                              type="number"
                              value={size}
                              min="100"
                              max="2000"
                              onChange={(event) => {
                                setSize(event.target.value);
                                setConfirm(false);
                              }}
                            />
                          </Field>
                          <Field label="重叠（字符）">
                            <input
                              type="number"
                              value={overlap}
                              min="0"
                              max="500"
                              onChange={(event) => {
                                setOverlap(event.target.value);
                                setConfirm(false);
                              }}
                            />
                          </Field>
                        </div>
                        <p className="muted">重叠长度不超过块长度的一半。</p>
                      </Details>

                      <Button
                        className="mt-5 w-full"
                        variant="primary"
                        type="submit"
                        disabled={!file && !preview}
                        loading={task.busy === '正在预览文档'}
                        loadingLabel="正在预览…"
                      >
                        {changed ? '重新分块预览' : '上传并预览'}
                      </Button>
                    </fieldset>
                  </form>

                  <div className="mt-6 border-t border-line/75 pt-5">
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-secondary">
                        已保存草稿（{drafts.data?.total ?? 0}）
                      </span>
                      <Button
                        variant="ghost"
                        className="min-h-7 px-2 py-0.5 text-xs"
                        onClick={drafts.reload}
                        disabled={drafts.loading || !!task.busy}
                        aria-label="刷新草稿"
                      >
                        <Icon name="refresh" className="size-3.5" />
                      </Button>
                    </div>
                    <Field label="打开已上传文档">
                      <Select
                        value={preview?.uploadId || ''}
                        disabled={!!task.busy}
                        onValueChange={(value) => openDraft(value)}
                      >
                        <SelectOption value="">选择上传草稿</SelectOption>
                        {drafts.data?.drafts.map((d) => (
                          <SelectOption key={d.uploadId} value={d.uploadId}>
                            {d.fileName}
                          </SelectOption>
                        ))}
                      </Select>
                    </Field>
                    {drafts.error && <Notice tone="danger">{drafts.error}</Notice>}
                  </div>
                </Panel>
              </aside>

              <div className="min-w-0 space-y-7">
                {!preview ? (
                  <Panel variant="bare">
                    <Empty icon="upload" title="展卷核对后发布入库">
                      选择规范文档后，可在此逐行核对原文、清洗结果与检索片段，再发布为生效规范。
                    </Empty>
                  </Panel>
                ) : (
                  <>
                    <Panel
                      title={preview.fileName}
                      action={
                        <Badge tone={plan?.indexed ? 'confirmed' : 'neutral'}>
                          {plan?.indexed ? '已发布' : '待发布'}
                        </Badge>
                      }
                    >
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                        <span className="font-mono text-xs text-muted">
                          全文 {preview.originalChars} 字 · 切分 {preview.chunkCount} 个片段
                        </span>
                        <Button
                          variant="ghost"
                          onClick={() => download(preview, 'rag-upload-preview.json')}
                        >
                          导出预览
                        </Button>
                      </div>

                      <AnimatedTabs
                        label="文档预览视图"
                        value={view}
                        onChange={(id) => {
                          setView(id);
                          setPage(0);
                        }}
                        items={[
                          { id: 'original', label: '文档原文' },
                          { id: 'chunks', label: '检索片段' },
                          { id: 'cleaned', label: '整理结果' },
                        ]}
                      />

                      <ContentTransition value={`${view}-${page}`} className="preview-scroll">
                        {rows.slice(page * perPage, (page + 1) * perPage).map((item, index) =>
                          view === 'chunks' ? (
                            <article className="evidence px-4" key={item.chunk_id}>
                              <div className="flex items-baseline justify-between gap-3">
                                <h3>{item.heading_path?.at(-1) || '正文'}</h3>
                                <small>
                                  第 {item.start_line}–{item.end_line} 行
                                </small>
                              </div>
                              <pre>{item.text}</pre>
                            </article>
                          ) : (
                            <div className="text-line" key={index}>
                              <span>
                                {view === 'cleaned'
                                  ? preview.cleanedLineToOriginalLine[page * perPage + index]
                                  : page * perPage + index + 1}
                              </span>
                              <pre>{item || ' '}</pre>
                            </div>
                          ),
                        )}
                      </ContentTransition>

                      <div className="pagination">
                        <Button disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
                          上一页
                        </Button>
                        <span>
                          {page + 1} / {pageCount}
                        </span>
                        <Button
                          disabled={page >= pageCount - 1}
                          onClick={() => setPage((p) => p + 1)}
                        >
                          下一页
                        </Button>
                      </div>
                    </Panel>

                    <Panel variant="sheet" title="发布规范">
                      <PresenceReveal show={!!planError}>
                        <Notice tone="danger">
                          {planError}
                          <Button
                            variant="ghost"
                            disabled={!!task.busy}
                            onClick={() => refreshPlan(preview.uploadId)}
                          >
                            刷新发布状态
                          </Button>
                        </Notice>
                      </PresenceReveal>
                      <PresenceReveal show={!!changed}>
                        <Notice tone="warning">分块参数已修改，请重新预览后再发布。</Notice>
                      </PresenceReveal>
                      {plan && (
                        <>
                          <p className="mb-3 text-sm text-body">
                            {plan.indexed
                              ? plan.isActive === false
                                ? '该版本已保存为历史记录。'
                                : '规范已落印发布，可用于知识问答与需求评审。'
                              : plan.status === 'processing'
                                ? '正在向量化并写入知识库…'
                                : '核对上方原文与分块无误后即可发布生效。'}
                          </p>
                          {plan.executionAvailable === false && plan.executionBlockedReason && (
                            <Notice tone="warning">{plan.executionBlockedReason}</Notice>
                          )}
                          <Details title="向量化进度与参数详情">
                            <div className="space-y-1 font-mono text-xs text-muted">
                              <p>
                                已完成 {plan.completedChunks}/{plan.chunkCount} 个片段 · 剩余最多{' '}
                                {plan.remainingRequests} 次向量化请求
                              </p>
                              {plan.isFirstDocument && (
                                <>
                                  <p>
                                    模型：{plan.requestedModel} · {plan.dimensions}维
                                  </p>
                                  <p>实际版本：{plan.actualModel || '首次处理后确定'}</p>
                                  <p className="break-all">服务地址：{plan.baseUrl}</p>
                                  <p>向量化指令：{plan.instructions}</p>
                                </>
                              )}
                              <p>建库过程不调用生成或重排模型，失败不自动重试。</p>
                            </div>
                          </Details>
                          {plan.lastError && <Notice tone="danger">{plan.lastError}</Notice>}
                          {plan.requestCountUncertain && (
                            <Notice tone="warning">
                              上次发布中断，已完成缓存保留；继续发布仅处理剩余片段。
                            </Notice>
                          )}
                          <div className="mt-4 flex flex-wrap gap-3">
                            <Button
                              variant="primary"
                              disabled={
                                !!task.busy ||
                                plan.executionAvailable === false ||
                                plan.indexed ||
                                plan.status === 'processing' ||
                                changed ||
                                !!(targetId && !target)
                              }
                              onClick={() => (target ? setConfirm(true) : ingest())}
                            >
                              {plan.executionAvailable === false
                                ? '暂不可发布'
                                : plan.indexed
                                  ? '已发布'
                                  : plan.status === 'processing'
                                    ? '正在发布…'
                                    : targetId
                                      ? '发布新版本'
                                      : '发布规范'}
                            </Button>
                            {plan.indexed && plan.isActive !== false && (
                              <Button onClick={() => navigate('qa')}>前往知识问答</Button>
                            )}
                          </div>
                        </>
                      )}
                      {lastRun && <RunDetails data={lastRun} />}
                    </Panel>
                  </>
                )}
              </div>
            </div>
          </>
        )}
      </ContentTransition>

      <Confirm
        open={confirm}
        onOpenChange={setConfirm}
        title="发布新版本？"
        description="完整建库后将切换为当前生效依据，原有旧版本保留供追溯。"
        disabled={!!task.busy || changed || !plan || plan.executionAvailable === false}
        label="确认发布新版本"
        onConfirm={ingest}
      >
        <p className="font-medium text-ink">{preview?.fileName}</p>
        <p className="mt-2 text-secondary">将替换《{target?.title}》的当前生效版本。</p>
        {target && (
          <div className="mt-4">
            <Notice>
              当前生效版本为 v{target.versionNumber}
              。新版本完整入库后才切换指针，失败不影响现行版本。
            </Notice>
          </div>
        )}
      </Confirm>
    </div>
  );
}
