import { APP_NAME, APP_TAGLINE } from './lib/branding.js';
import { useCallback, useEffect, useRef, useState } from 'react';
import { knowledgeApi } from './lib/services.js';
import { useExclusiveTask, useResource } from './lib/hooks.js';
import { WorkbenchContext } from './lib/context.js';
import { Button, Details, Icon, Modal, Notice, SourceDialog } from './components/ui.jsx';
import KnowledgePage from './features/knowledge/KnowledgePage.jsx';
import QuestionPage from './features/qa/QuestionPage.jsx';
import ReviewPage from './features/reviews/ReviewPage.jsx';
import ToolsPage from './features/tools/ToolsPage.jsx';
import KnowledgeGuide from './components/KnowledgeGuide.jsx';
import WorkflowGuide from './components/WorkflowGuide.jsx';
import InkBackdrop from './components/InkBackdrop.jsx';
import { WorkspaceView } from './lib/motion.jsx';
import AnimatedTabs from './components/AnimatedTabs.jsx';

const routes = [
  { id: 'qa', label: '知识问答', icon: 'chat', description: '检索规范与业务依据' },
  { id: 'reviews', label: '需求评审', icon: 'review', description: '检查需求问题与边界' },
  { id: 'knowledge', label: '规范管理', icon: 'file', description: '文档、版本与生效状态' },
  { id: 'tools', label: '效果评估', icon: 'lab', description: '检索与回答质量' },
];
const readRoute = () =>
  routes.some((r) => r.id === location.hash.slice(1)) ? location.hash.slice(1) : 'qa';
const loadStatus = knowledgeApi.status;
const loadCatalog = knowledgeApi.documents;
const loadSetup = knowledgeApi.setup;
const cloudWorkspace = import.meta.env.VITE_WORKSPACE_MODE === 'cloud';

export default function App() {
  const [page, setPage] = useState(readRoute),
    [menu, setMenu] = useState(false),
    [help, setHelp] = useState(false);
  const [seed, setSeed] = useState(null),
    [revision, setRevision] = useState(0);
  const status = useResource(loadStatus),
    catalog = useResource(loadCatalog),
    setup = useResource(loadSetup),
    task = useExclusiveTask();
  const [knowledgeIntent, setKnowledgeIntent] = useState(null);
  const [helpStep, setHelpStep] = useState(0);
  const openGuide = useCallback((step = 0) => {
    setHelpStep(step);
    setHelp(true);
  }, []);
  const knowledgeReady = status.data?.ready && !status.error && setup.data?.ready && !setup.error;
  const connectionLabel = setup.error
    ? '状态检查失败'
    : {
        database_unavailable: '数据库未连接',
        storage_uninitialized: '存储待初始化',
        empty: '等待首份规范',
        all_disabled: '规范全部停用',
        attention: '知识库待检查',
      }[setup.data?.state] || (status.loading || setup.loading ? '正在连接知识库' : '知识库未就绪');
  const [source, setSource] = useState({ source: null }),
    sourceSequence = useRef(0),
    sourceController = useRef(null);
  const reloadKnowledge = useCallback(
    () => Promise.allSettled([status.reload(), catalog.reload(), setup.reload()]),
    [status.reload, catalog.reload, setup.reload],
  );
  const navigate = useCallback((id, intent = null) => {
    if (!routes.some((r) => r.id === id)) return;
    setPage(id);
    location.hash = id;
    setMenu(false);
    if (id === 'knowledge' && intent) setKnowledgeIntent({ tab: intent, key: Date.now() });
    window.scrollTo({ top: 0 });
  }, []);
  useEffect(() => {
    const change = () => {
      setPage(readRoute());
      window.scrollTo({ top: 0 });
    };
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  useEffect(() => {
    document.title = `${routes.find((r) => r.id === page)?.label} · ${APP_NAME}`;
  }, [page]);
  const openSource = useCallback(async (path, range = null) => {
    const sequence = ++sourceSequence.current;
    sourceController.current?.abort();
    const controller = new AbortController();
    sourceController.current = controller;
    setSource({ source: path, range, loading: true });
    try {
      const data = await knowledgeApi.source(path, { signal: controller.signal });
      if (sequence === sourceSequence.current) setSource({ source: path, range, data });
    } catch (error) {
      if (error.name !== 'AbortError' && sequence === sourceSequence.current)
        setSource({ source: path, range, error: error.message });
    }
  }, []);
  useEffect(() => () => sourceController.current?.abort(), []);
  const closeSource = () => {
    sourceSequence.current++;
    sourceController.current?.abort();
    setSource({ source: null });
  };
  function openQuestion(value) {
    setSeed({ ...value, key: Date.now() });
    navigate('qa');
  }
  function navigation() {
    return (
      <AnimatedTabs
        variant="navigation"
        label="工作区导航"
        value={page}
        onChange={navigate}
        disabled={!!task.busy}
        items={routes.map((route) => ({ ...route, icon: <Icon name={route.icon} /> }))}
      />
    );
  }
  return (
    <WorkbenchContext.Provider
      value={{ status, catalog, setup, task, reloadKnowledge, openSource, navigate, openGuide }}
    >
      <a className="skip-link" href="#main-content">
        跳到主要内容
      </a>
      <InkBackdrop />
      <div className="app-shell relative">
        <header className="site-masthead">
          <a className="brand" href="#qa" onClick={() => navigate('qa')}>
            <span className="brand-mark" aria-hidden="true">
              知
            </span>
            <span className="brand-wordmark">
              <strong>{APP_NAME}</strong>
              <small>{APP_TAGLINE}</small>
            </span>
          </a>
          <div className="desktop-navigation hidden lg:block">{navigation()}</div>
          <div className="masthead-actions">
            <Button variant="ghost" className="hidden sm:inline-flex" onClick={() => openGuide()}>
              <Icon name="help" />
              操作指南
            </Button>
            <Button
              variant="ghost"
              className="lg:hidden"
              onClick={() => setMenu(true)}
              aria-label="打开导航"
            >
              <Icon name="menu" />
            </Button>
          </div>
        </header>
        <div className="main-shell">
          <header className="app-header">
            <div className="flex items-center gap-3">
              <span className="breadcrumb">
                工作空间 <span>/</span> <strong>{routes.find((r) => r.id === page).label}</strong>
              </span>
            </div>
            <div className="header-actions">
              <span className="header-status">
                <i className={knowledgeReady ? 'status-dot' : 'status-dot offline'} />
                {knowledgeReady ? `${status.data.documentCount}份规范生效` : connectionLabel}
              </span>
              <Button
                variant="ghost"
                onClick={reloadKnowledge}
                disabled={status.loading || catalog.loading || setup.loading || !!task.busy}
                aria-label="刷新知识库状态"
              >
                <Icon name="refresh" />
              </Button>
              <span className="local-badge hidden sm:inline-flex">
                {cloudWorkspace ? '云端空间' : '本地空间'}
              </span>
            </div>
          </header>
          <main id="main-content" className="main-content" tabIndex="-1">
            <KnowledgeGuide />
            {task.busy && (
              <div className="busy-bar" role="status">
                <span className="loading-dot" />
                {task.busy}…
              </div>
            )}
            {task.error && (
              <Notice tone="danger">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <strong>操作未完成</strong>
                    <p>{task.error.message}</p>
                    {task.error.detail && (
                      <Details title="错误详情">
                        {task.error.detail.stage ? `阶段：${task.error.detail.stage} · ` : ''}
                        Embedding {task.error.detail.modelRequests ?? '未知'}次 · 生成{' '}
                        {task.error.detail.generationRequests ?? '未知'}次 · 重排{' '}
                        {task.error.detail.rerankRequests ?? '未知'}次。未自动重试。
                      </Details>
                    )}
                  </div>
                  <Button variant="ghost" aria-label="关闭错误提示" onClick={task.clearError}>
                    <Icon name="close" />
                  </Button>
                </div>
              </Notice>
            )}
            <div className="workspace-stage relative min-w-0">
              <WorkspaceView active={page === 'qa'}>
                <QuestionPage
                  active={page === 'qa'}
                  seed={seed}
                  onExecuted={() => setRevision((v) => v + 1)}
                />
              </WorkspaceView>
              <WorkspaceView active={page === 'reviews'}>
                <ReviewPage active={page === 'reviews'} />
              </WorkspaceView>
              <WorkspaceView active={page === 'knowledge'}>
                <KnowledgePage active={page === 'knowledge'} intent={knowledgeIntent} />
              </WorkspaceView>
              <WorkspaceView active={page === 'tools'}>
                <ToolsPage
                  active={page === 'tools'}
                  revision={revision}
                  openQuestion={openQuestion}
                />
              </WorkspaceView>
            </div>
            <footer className="app-footer">
              <span>{APP_NAME}</span>
              <span>规范依据 · 版本可溯 · 人工核对</span>
            </footer>
          </main>
        </div>
      </div>
      <Modal
        open={menu}
        onOpenChange={setMenu}
        title={APP_NAME}
        description="选择工作区"
        className="navigation-modal"
      >
        {navigation()}
        <div className="navigation-help">
          <Button
            variant="ghost"
            onClick={() => {
              setMenu(false);
              openGuide();
            }}
          >
            <Icon name="help" />
            操作指南
          </Button>
        </div>
      </Modal>
      <WorkflowGuide open={help} onOpenChange={setHelp} initialStep={helpStep} />
      <SourceDialog state={source} close={closeSource} />
    </WorkbenchContext.Provider>
  );
}
