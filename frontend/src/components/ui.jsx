import {
  FileText,
  MessageSquareText,
  ClipboardCheck,
  FlaskConical,
  Plus,
  ArrowRight,
  X,
  Menu,
  RefreshCw,
  Upload,
  Check,
  ChevronRight,
  History,
  BookOpen,
  Library,
  TriangleAlert,
} from 'lucide-react';
import * as Dialog from '@radix-ui/react-dialog';
import { cloneElement, isValidElement, useEffect, useId, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { ContentTransition, drawerEase, easeOut, useInteractionMotion } from '../lib/motion.jsx';
import AnimatedTabs from './AnimatedTabs.jsx';
import { fileName } from '../lib/api.js';
import { Details } from './controls.jsx';
export { Details, Select, SelectOption } from './controls.jsx';

const icons = {
  file: FileText,
  chat: MessageSquareText,
  review: ClipboardCheck,
  lab: FlaskConical,
  plus: Plus,
  arrow: ArrowRight,
  close: X,
  menu: Menu,
  refresh: RefreshCw,
  upload: Upload,
  check: Check,
  chevron: ChevronRight,
  history: History,
  help: BookOpen,
  library: Library,
};

export function Icon({ name = 'file', className = '' }) {
  const Glyph = icons[name] || FileText;
  return (
    <Glyph className={`icon ${className}`} strokeWidth={1.5} aria-hidden="true" focusable="false" />
  );
}

export function Button({
  children,
  variant = 'secondary',
  className = '',
  loading = false,
  loadingLabel = '处理中…',
  disabled,
  ...props
}) {
  const { duration } = useInteractionMotion();
  return (
    <button
      type="button"
      className={`btn btn-${variant} ${className}`}
      {...props}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
    >
      {loading && (
        <motion.span
          aria-hidden="true"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: duration(0.12), ease: easeOut }}
          className="inline-flex shrink-0"
        >
          <svg viewBox="0 0 24 24" fill="none" className="size-4 motion-safe:animate-spin">
            <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2" opacity="0.25" />
            <path
              d="M12 3a9 9 0 0 1 9 9"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </motion.span>
      )}
      <span className="inline-flex min-w-0 items-center justify-center gap-2">
        {loading ? loadingLabel : children}
      </span>
    </button>
  );
}

// Page-level actions share one visual treatment; their behavior stays with each page.
export function PageAction({ children, ...props }) {
  return (
    <Button {...props} variant="page">
      {children}
    </Button>
  );
}

// Cinnabar stamp animation ("确认 = 盖章 · 1.4 → 1") reserved strictly for verified/published states.
export function Badge({ children, tone = 'neutral' }) {
  const { movement, duration } = useInteractionMotion();
  if (tone === 'confirmed') {
    return (
      <motion.span
        className="badge badge-confirmed"
        initial={movement ? { scale: 1.38, rotate: -3, opacity: 0.45 } : false}
        animate={{ scale: 1, rotate: -1, opacity: 1 }}
        transition={{ duration: duration(0.24), ease: [0.2, 1.35, 0.35, 1] }}
      >
        {children}
      </motion.span>
    );
  }
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function Notice({ children, tone = 'neutral', ...props }) {
  return (
    <div
      className={`notice notice-${tone}`}
      role={tone === 'danger' ? 'alert' : 'status'}
      {...props}
    >
      {tone === 'danger' && <TriangleAlert className="notice-alert-icon" aria-hidden="true" />}
      {children}
    </div>
  );
}

export function Field({ label, children, hint }) {
  const generatedId = useId();
  const id = children?.props?.id || generatedId;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {isValidElement(children)
        ? cloneElement(children, {
            id,
            ...(hint ? { 'aria-describedby': `${id}-hint` } : {}),
          })
        : children}
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  );
}

export function Panel({ title, action, variant = 'folio', children, className = '' }) {
  const variantClass =
    variant === 'sheet'
      ? 'panel-sheet'
      : variant === 'quiet'
        ? 'panel-quiet'
        : variant === 'bare'
          ? 'panel-bare'
          : '';
  return (
    <section className={`panel ${variantClass} ${className}`}>
      {title && (
        <div className="panel-heading">
          <h2>{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Empty({ title, children, icon = 'file', action = null }) {
  return (
    <div className="empty-state">
      <span className="empty-icon">
        <img
          src="/ink-brush-ring.png"
          alt=""
          aria-hidden="true"
          decoding="async"
          className="empty-ring-art"
        />
        <Icon name={icon} />
      </span>
      <h3>{title}</h3>
      <p>{children}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function Steps({ labels, current = 0, reached = current, onSelect, disabled = false }) {
  const { duration } = useInteractionMotion();
  const active = Math.max(
    0,
    Math.min(labels.length, Number.isFinite(current) ? Math.floor(current) : 0),
  );
  return (
    <ol
      className="steps"
      aria-label="操作步骤"
      style={{
        gridTemplateColumns: `repeat(${Math.max(1, labels.length)}, minmax(0, 1fr))`,
      }}
    >
      {labels.map((label, i) => {
        const selected = i === active;
        const done = i < reached && !selected;
        const contents = (
          <>
            <span className="step-node" aria-hidden="true">
              {done ? <Icon name="check" className="size-3.5" /> : String(i + 1).padStart(2, '0')}
            </span>
            <b>{label}</b>
            <span className="step-state">{selected ? '当前步骤' : done ? '已完成' : '待开始'}</span>
          </>
        );
        return (
          <li
            key={label}
            aria-current={selected ? 'step' : undefined}
            className={done ? 'done' : selected ? 'current' : 'pending'}
          >
            {i < labels.length - 1 && (
              <span className="step-connector" aria-hidden="true">
                <motion.span
                  initial={false}
                  animate={{ scaleX: i < reached ? 1 : 0 }}
                  transition={{ duration: duration(0.24), ease: easeOut }}
                />
              </span>
            )}
            {onSelect ? (
              <button
                type="button"
                className="relative z-2 flex w-full min-w-0 flex-col items-center gap-1.5 rounded-paper disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
                disabled={disabled || i > reached}
                aria-current={selected ? 'step' : undefined}
                onClick={() => onSelect(i)}
              >
                {contents}
              </button>
            ) : (
              contents
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function Citations({ entries = [], openSource }) {
  return (
    <div className="citation-list">
      {entries.map((entry, i) => (
        <button
          type="button"
          key={`${entry.id || entry.chunkId}-${i}`}
          className="citation"
          onClick={() =>
            openSource(entry.metadata.source, [entry.metadata.startLine, entry.metadata.endLine])
          }
        >
          <Icon name="file" />
          <span>
            {entry.id ? (
              <strong className="mr-1.5 font-mono font-medium text-cinnabar">[{entry.id}]</strong>
            ) : null}
            <span className="font-medium text-ink">{fileName(entry.metadata.source)}</span>
            <span className="font-mono text-muted">
              {' '}
              · v{entry.metadata.versionNumber ?? '未知'} · {entry.metadata.startLine}–
              {entry.metadata.endLine}行
            </span>
          </span>
          <span className="font-mono text-muted" aria-hidden="true">
            ↗
          </span>
        </button>
      ))}
    </div>
  );
}

export function Modal({ open, onOpenChange, title, description, children, className = '' }) {
  const returnFocus = useRef(null);
  const { movement, duration } = useInteractionMotion();
  const drawer = className.includes('navigation-modal');
  const from = drawer
    ? { opacity: 0, x: movement ? '-100%' : 0, y: 0, scale: 1 }
    : { opacity: 0, x: 0, y: movement ? 8 : 0, scale: movement ? 0.97 : 1 };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal forceMount>
        <AnimatePresence custom={{ movement, exitDuration: duration(0.14) }}>
          {open && (
            <Dialog.Overlay asChild forceMount key="overlay">
              <motion.div
                className="modal-overlay"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit="exit"
                variants={{
                  exit: ({ exitDuration }) => ({
                    opacity: 0,
                    transition: { duration: exitDuration, ease: easeOut },
                  }),
                }}
                transition={{ duration: duration(0.22), ease: easeOut }}
              />
            </Dialog.Overlay>
          )}
          {open && (
            <Dialog.Content
              asChild
              forceMount
              key="content"
              onOpenAutoFocus={() => {
                returnFocus.current = document.activeElement;
              }}
              onCloseAutoFocus={(event) => {
                event.preventDefault();
                const target = returnFocus.current?.isConnected
                  ? returnFocus.current
                  : document.getElementById('main-content');
                target?.focus?.();
              }}
            >
              <motion.div
                className={`modal ${className}`}
                data-motion-duration={duration(0.22)}
                initial={from}
                animate={{ opacity: 1, x: 0, y: 0, scale: 1 }}
                exit="exit"
                variants={{
                  exit: ({ movement: moveOnExit, exitDuration }) => ({
                    opacity: 0,
                    x: drawer && moveOnExit ? '-100%' : 0,
                    y: !drawer && moveOnExit ? 6 : 0,
                    scale: !drawer && moveOnExit ? 0.97 : 1,
                    transition: {
                      duration: exitDuration,
                      ease: drawer ? drawerEase : easeOut,
                    },
                  }),
                }}
                transition={{
                  duration: duration(0.22),
                  ease: drawer ? drawerEase : easeOut,
                }}
              >
                <div className="modal-heading">
                  <div>
                    <Dialog.Title asChild>
                      <h2>{title}</h2>
                    </Dialog.Title>
                    <Dialog.Description>{description}</Dialog.Description>
                  </div>
                  <Dialog.Close asChild>
                    <Button variant="ghost" aria-label="关闭">
                      <Icon name="close" />
                    </Button>
                  </Dialog.Close>
                </div>
                {children}
              </motion.div>
            </Dialog.Content>
          )}
        </AnimatePresence>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function Confirm({
  open,
  onOpenChange,
  title,
  description,
  children,
  onConfirm,
  disabled,
  label = '确认执行',
}) {
  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      description={description}
      className="confirm-modal"
    >
      <div className="modal-body">{children}</div>
      <div className="modal-actions">
        <Button onClick={() => onOpenChange(false)}>取消</Button>
        <Button variant="primary" disabled={disabled} onClick={onConfirm}>
          {label}
        </Button>
      </div>
    </Modal>
  );
}

export function RunDetails({ data, historic = false }) {
  return (
    <Details title={historic ? '历史处理详情' : '处理详情'}>
      <p className="muted">{historic ? '以下信息来自原始记录。' : '本次处理的参数与用量。'}</p>
      <pre className="json-output">{JSON.stringify(data, null, 2)}</pre>
    </Details>
  );
}

export function SourceDialog({ state, close }) {
  const [view, setView] = useState('original');
  useEffect(() => {
    setView('original');
  }, [state.source]);
  useEffect(() => {
    if (state.data && view === 'original' && state.range)
      document.getElementById(`source-line-${state.range[0]}`)?.scrollIntoView({ block: 'center' });
  }, [state.data, state.range, view]);

  return (
    <Modal
      open={!!state.source}
      onOpenChange={(value) => {
        if (!value) close();
      }}
      title={state.data?.name || '规范原文'}
      description={
        state.range
          ? `已登记版本原文 · 定位第 ${state.range[0]}–${state.range[1]} 行 · 查看不调用模型`
          : '已登记版本原文 · 查看不会调用模型'
      }
      className="source-modal"
    >
      <AnimatedTabs
        className="px-6 sm:px-7"
        label="原文查看方式"
        value={view}
        onChange={setView}
        items={[
          { id: 'original', label: '原始文档' },
          { id: 'chunks', label: '分块预览' },
        ]}
      />
      <ContentTransition value={view} className="source-body">
        {state.loading ? (
          <p role="status" className="muted">
            正在读取原文…
          </p>
        ) : state.error ? (
          <Notice tone="danger">{state.error}</Notice>
        ) : view === 'original' ? (
          <div className="source-lines">
            {state.data?.text.split('\n').map((line, i) => (
              <div
                id={`source-line-${i + 1}`}
                key={i}
                className={
                  state.range && i + 1 >= state.range[0] && i + 1 <= state.range[1]
                    ? 'highlight'
                    : ''
                }
              >
                <span>{i + 1}</span>
                <pre>{line || ' '}</pre>
              </div>
            ))}
          </div>
        ) : (
          state.data?.chunks.map((chunk) => (
            <article className="evidence" key={chunk.chunk_id}>
              <div className="flex items-baseline justify-between gap-3">
                <h3>{chunk.heading_path?.at(-1) || '正文'}</h3>
                <small>
                  第{chunk.start_line}–{chunk.end_line}行
                </small>
              </div>
              <pre>{chunk.text}</pre>
            </article>
          ))
        )}
      </ContentTransition>
    </Modal>
  );
}
