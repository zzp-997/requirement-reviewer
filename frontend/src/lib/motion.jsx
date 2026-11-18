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
import { MotionConfig, motion, useAnimationControls } from 'motion/react';

export const easeOut = [0.23, 1, 0.32, 1];
export const drawerEase = [0.32, 0.72, 0, 1];
export const easeInOut = [0.77, 0, 0.175, 1];
const InteractionContext = createContext({ input: 'keyboard', reduced: false });
const reducedQuery = '(prefers-reduced-motion: reduce)';
function subscribeReducedMotion(notify) {
  const media = window.matchMedia(reducedQuery);
  media.addEventListener('change', notify);
  return () => media.removeEventListener('change', notify);
}
const readReducedMotion = () => window.matchMedia(reducedQuery).matches;
const serverReducedMotion = () => false;

export function MotionProvider({ children }) {
  const [input, setInput] = useState('keyboard');
  const lastPress = useRef(null);
  const reduced = useSyncExternalStore(
    subscribeReducedMotion,
    readReducedMotion,
    serverReducedMotion,
  );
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
      const button = event.target.closest?.('.btn, .animated-tabs > button');
      if (button && !button.disabled) {
        const bounds = button.getBoundingClientRect();
        button.style.setProperty('--drop-x', `${event.clientX - bounds.left}px`);
        button.style.setProperty('--drop-y', `${event.clientY - bounds.top}px`);
      }
      update('pointer');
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
        transition={{ duration: 0.16, ease: easeOut }}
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

// Keep form DOM mounted; hide it only after exit, but remove interaction immediately.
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
          duration: duration(open ? enterDuration : 0.12),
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
  return { controls, present, motionDuration: duration(open ? enterDuration : 0.12) };
}

export const PersistentReveal = forwardRef(function PersistentReveal(
  { open, children, className = '', ...props },
  ref,
) {
  const { controls, present, motionDuration } = usePersistentMotion(open, 'y', -6, -4, 0.2);
  return (
    <motion.div
      {...props}
      ref={ref}
      hidden={!open && !present}
      inert={!open}
      aria-hidden={!open || undefined}
      initial={false}
      animate={controls}
      className={className}
      data-motion-duration={motionDuration}
    >
      {children}
    </motion.div>
  );
});

// Reveal from the last press without remounting the form or clipping the resting page.
function useInkReveal(value, visible = true) {
  const element = useRef(null);
  const previous = useRef(value);
  const { input, reduced, lastPress } = useContext(InteractionContext);
  useLayoutEffect(() => {
    const changed = previous.current !== value;
    previous.current = value;
    if (!changed || !visible || input !== 'pointer' || reduced || !lastPress?.current) return;
    const node = element.current;
    if (!node?.animate || !window.CSS?.registerProperty) return;
    const { left, top, width, height } = node.getBoundingClientRect();
    const x = Math.max(0, Math.min(width, lastPress.current.x - left));
    const y = Math.max(0, Math.min(height, lastPress.current.y - top));
    const maskImage = `radial-gradient(ellipse farthest-corner at ${x}px ${y}px, black var(--ink-front), rgb(0 0 0 / 34%) calc(var(--ink-front) + 32%))`;
    const wash = node.animate(
      [
        { maskImage, '--ink-front': '0%' },
        { maskImage, '--ink-front': '102%' },
      ],
      { duration: 360, easing: 'cubic-bezier(.2,.65,.3,1)' },
    );
    return () => wash.cancel();
  }, [value, visible, input, reduced, lastPress]);
  return element;
}

// The outgoing view leaves the flow; the active workspace alone determines page height.
export function WorkspaceView({ active, children }) {
  const { controls, present, motionDuration } = usePersistentMotion(active, 'y', 0, 0, 0.28);
  const reveal = useInkReveal(active, active);
  return (
    <motion.div
      ref={reveal}
      hidden={!active && !present}
      inert={!active}
      aria-hidden={!active || undefined}
      initial={false}
      animate={controls}
      className={`workspace-view ${active ? 'relative z-10' : 'absolute inset-x-0 top-0 z-0'}`}
      data-motion-duration={motionDuration}
    >
      {children}
    </motion.div>
  );
}

export function ContentTransition({ value, children, className = '' }) {
  const reveal = useInkReveal(value);
  return (
    <div ref={reveal} className={className}>
      {children}
    </div>
  );
}
