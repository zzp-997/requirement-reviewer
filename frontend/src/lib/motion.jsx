import {
  createContext,
  forwardRef,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react';
import { AnimatePresence, MotionConfig, motion, useAnimationControls } from 'motion/react';

// Exact curves from project review-animations/STANDARDS.md
export const easeOut = [0.23, 1, 0.32, 1];
export const drawerEase = [0.32, 0.72, 0, 1];
export const easeInOut = [0.77, 0, 0.175, 1];
export const tabSpring = { type: 'spring', stiffness: 500, damping: 38, mass: 0.75 };

const InteractionContext = createContext({ input: 'keyboard', reduced: false });
const reducedQuery = '(prefers-reduced-motion: reduce)';

function subscribeReducedMotion(notify) {
  const media = window.matchMedia(reducedQuery);
  media.addEventListener('change', notify);
  return () => media.removeEventListener('change', notify);
}
const readReducedMotion = () => window.matchMedia(reducedQuery).matches;
const serverReducedMotion = () => false;

// Spawn a GPU-composited wet-ink drop ("按下 = 一滴墨 · 260ms 晕开") that completes even on quick taps.
function spawnInkDrop(target, clientX, clientY) {
  if (!target?.animate || typeof document === 'undefined') return;
  const rect = target.getBoundingClientRect();
  if (!rect.width || !rect.height) return;

  const x = clientX - rect.left;
  const y = clientY - rect.top;
  const maxDim = Math.min(130, Math.max(rect.width, rect.height) * 0.85);
  const darkSurface =
    target.classList.contains('btn-primary') || target.classList.contains('btn-page');

  const drop = document.createElement('span');
  drop.className = darkSurface ? 'ink-drop ink-drop-light' : 'ink-drop';
  drop.setAttribute('aria-hidden', 'true');
  drop.style.left = `${x}px`;
  drop.style.top = `${y}px`;
  drop.style.width = `${maxDim}px`;
  drop.style.height = `${maxDim * 0.86}px`;
  target.appendChild(drop);

  const anim = drop.animate(
    [
      {
        transform: 'translate(-50%, -50%) scale(0.22) rotate(-6deg)',
        opacity: darkSurface ? 0.26 : 0.2,
      },
      { transform: 'translate(-50%, -50%) scale(1.45) rotate(4deg)', opacity: 0 },
    ],
    { duration: 260, easing: 'cubic-bezier(0.23, 1, 0.32, 1)' },
  );
  const cleanup = () => drop.remove();
  anim.onfinish = cleanup;
  anim.oncancel = cleanup;
}

export function MotionProvider({ children }) {
  const [input, setInput] = useState('keyboard');
  const lastPress = useRef(null);
  const reduced = useSyncExternalStore(
    subscribeReducedMotion,
    readReducedMotion,
    serverReducedMotion,
  );
  const reducedRef = useRef(reduced);
  reducedRef.current = reduced;

  useEffect(() => {
    const previous = document.documentElement.dataset.input;
    document.documentElement.dataset.input = 'keyboard';
    const update = (value) => {
      document.documentElement.dataset.input = value;
      setInput(value);
    };
    const pointer = (event) => {
      if (!event.isPrimary || event.button !== 0) return;
      lastPress.current = { x: event.clientX, y: event.clientY };
      update('pointer');
      if (!reducedRef.current) {
        const pressable = event.target.closest?.(
          '.btn, .animated-tabs > button, .citation, .case-item',
        );
        if (pressable && !pressable.disabled) {
          spawnInkDrop(pressable, event.clientX, event.clientY);
        }
      }
    };
    const keyboard = () => update('keyboard');
    window.addEventListener('pointerdown', pointer, true);
    window.addEventListener('keydown', keyboard, true);
    return () => {
      window.removeEventListener('pointerdown', pointer, true);
      window.removeEventListener('keydown', keyboard, true);
      if (previous) document.documentElement.dataset.input = previous;
      else delete document.documentElement.dataset.input;
    };
  }, []);

  return (
    <InteractionContext.Provider value={{ input, reduced, lastPress }}>
      <MotionConfig
        reducedMotion={reduced ? 'always' : 'never'}
        transition={{ duration: 0.18, ease: easeOut }}
      >
        <div data-input={input} className="motion-root">
          {children}
        </div>
      </MotionConfig>
    </InteractionContext.Provider>
  );
}

export function useInteractionMotion() {
  const { input, reduced } = useContext(InteractionContext);
  const keyboard = input === 'keyboard';
  return {
    reduced,
    keyboard,
    movement: !reduced && !keyboard,
    duration: (seconds) => (keyboard ? 0 : reduced ? Math.min(0.1, seconds) : seconds),
  };
}

// Keep workspace DOM mounted; hide it only after exit, removing interaction immediately.
function usePersistentMotion(open, axis, enterOffset, exitOffset, enterDuration) {
  const { movement, duration, keyboard } = useInteractionMotion();
  const controls = useAnimationControls();
  const [present, setPresent] = useState(open);
  const previous = useRef(null);
  const sequence = useRef(0);

  useLayoutEffect(() => {
    const target = { opacity: open ? 1 : 0, [axis]: open || !movement ? 0 : exitOffset };
    if (previous.current === null || keyboard) {
      sequence.current++;
      controls.stop();
      controls.set(target);
      setPresent(open);
      previous.current = open;
      return;
    }
    if (previous.current === open) {
      if (!movement) {
        sequence.current++;
        controls.stop();
        controls.set(target);
        setPresent(open);
      }
      return;
    }
    previous.current = open;
    const id = ++sequence.current;
    if (open) {
      if (!present) controls.set({ opacity: 0, [axis]: movement ? enterOffset : 0 });
      setPresent(true);
    }
    controls
      .start({
        ...target,
        transition: {
          duration: duration(open ? enterDuration : 0.14),
          ease: easeOut,
        },
      })
      .then(() => {
        if (id === sequence.current && !open) setPresent(false);
      });
  }, [open, axis, movement, keyboard, enterOffset, exitOffset, enterDuration, controls, present]);

  useEffect(
    () => () => {
      sequence.current++;
      controls.stop();
    },
    [controls],
  );
  return { controls, present, motionDuration: duration(open ? enterDuration : 0.14) };
}

// Smooth scroll-unfurl disclosure ("展卷 / 收卷") using CSS Grid 0fr <-> 1fr so sibling layout never snaps.
export const PersistentReveal = forwardRef(function PersistentReveal(
  { open, children, className = '', hidden: _radixHidden, ...props },
  ref,
) {
  const { duration } = useInteractionMotion();
  const motionDuration = duration(open ? 0.22 : 0.16);
  return (
    <div
      {...props}
      ref={ref}
      inert={!open}
      aria-hidden={!open || undefined}
      data-open={open ? 'true' : 'false'}
      data-motion-duration={motionDuration}
      className="smooth-collapse"
    >
      <div className="smooth-collapse-inner">
        <div className={`smooth-collapse-content ${className}`}>{children}</div>
      </div>
    </div>
  );
});

// Smooth show/hide wrapper for conditional fields, notices, and banners so they never pop in/out abruptly.
export function PresenceReveal({ show, children, className = '' }) {
  const { movement, duration } = useInteractionMotion();
  return (
    <AnimatePresence initial={false}>
      {show && (
        <motion.div
          initial={{ opacity: 0, height: 0, y: movement ? -4 : 0 }}
          animate={{
            opacity: 1,
            height: 'auto',
            y: 0,
            transition: {
              height: { duration: duration(0.2), ease: easeOut },
              opacity: { duration: duration(0.18), ease: easeOut },
              y: { duration: duration(0.2), ease: easeOut },
            },
          }}
          exit={{
            opacity: 0,
            height: 0,
            y: movement ? -3 : 0,
            transition: {
              height: { duration: duration(0.15), ease: easeOut },
              opacity: { duration: duration(0.12), ease: easeOut },
              y: { duration: duration(0.15), ease: easeOut },
            },
          }}
          className={`overflow-hidden ${className}`}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

// Staggered item entrance ("遮罩升起 · 35ms stagger") for newly arrived answers, evidence, and units.
export function InkRiseItem({ index = 0, children, className = '' }) {
  const { movement, duration } = useInteractionMotion();
  const delay = movement ? Math.min(index, 4) * 0.04 : 0;
  return (
    <motion.div
      initial={movement ? { opacity: 0, y: 8 } : false}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: duration(0.22), delay, ease: easeOut }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

// Interruptible sub-300ms WAAPI paper-folio transition with subtle blur bridge (never leaves residual transform/filter).
function useFolioTransition(value, visible = true) {
  const element = useRef(null);
  const previous = useRef(value);
  const { input, reduced } = useContext(InteractionContext);

  useLayoutEffect(() => {
    const changed = previous.current !== value;
    previous.current = value;
    if (!changed || !visible || input === 'keyboard') return;
    const node = element.current;
    if (!node?.animate) return;

    const keyframes = reduced
      ? [{ opacity: 0.45 }, { opacity: 1 }]
      : [
          { opacity: 0.16, transform: 'translateY(6px)', filter: 'blur(1.5px)' },
          { opacity: 1, transform: 'translateY(0)', filter: 'blur(0px)' },
        ];
    const anim = node.animate(keyframes, {
      duration: reduced ? 100 : 210,
      easing: 'cubic-bezier(0.23, 1, 0.32, 1)',
    });
    return () => anim.cancel();
  }, [value, visible, input, reduced]);

  return element;
}

// The outgoing view leaves the flow; the active workspace alone determines page height.
export function WorkspaceView({ active, children }) {
  const { controls, present, motionDuration } = usePersistentMotion(active, 'y', 8, -4, 0.22);
  return (
    <motion.div
      hidden={!active && !present}
      inert={!active}
      aria-hidden={!active || undefined}
      initial={false}
      animate={controls}
      className={`workspace-view ${active ? 'relative z-10' : 'absolute inset-x-0 top-0 z-0 pointer-events-none'}`}
      data-motion-duration={motionDuration}
    >
      {children}
    </motion.div>
  );
}

export function ContentTransition({ value, children, className = '' }) {
  const ref = useFolioTransition(value);
  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  );
}
