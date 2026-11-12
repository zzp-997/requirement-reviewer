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
    const pointer = () => update('pointer');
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
    <InteractionContext.Provider value={{ input, reduced }}>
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

// The outgoing view leaves the flow; the active workspace alone determines page height.
export function WorkspaceView({ active, children }) {
  const { controls, present, motionDuration } = usePersistentMotion(active, 'x', 24, -12, 0.24);
  return (
    <motion.div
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
  const controls = useAnimationControls();
  const previous = useRef(value);
  const { movement, duration, keyboard } = useInteractionMotion();
  useLayoutEffect(() => {
    if (previous.current !== value) {
      controls.set({ opacity: keyboard ? 1 : 0, y: movement ? 10 : 0 });
      controls.start({ opacity: 1, y: 0, transition: { duration: duration(0.2), ease: easeOut } });
    }
    previous.current = value;
  }, [value, controls, movement]);
  return (
    <motion.div initial={false} animate={controls} className={className}>
      {children}
    </motion.div>
  );
}
