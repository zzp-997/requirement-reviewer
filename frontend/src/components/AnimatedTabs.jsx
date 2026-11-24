import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { motion } from 'motion/react';
import { easeOut, tabSpring, useInteractionMotion } from '../lib/motion.jsx';

// Spring-driven brushstroke & pill indicator: pure GPU transform on line/nav tabs and zero font-weight jitter.
export default function AnimatedTabs({
  items,
  value,
  onChange,
  label,
  variant = 'line',
  disabled = false,
  className = '',
}) {
  const root = useRef(null);
  const [bounds, setBounds] = useState(null);
  const mounted = useRef(false);
  const { movement, duration } = useInteractionMotion();
  const isNav = variant === 'navigation';

  useEffect(() => {
    mounted.current = true;
  }, []);

  useLayoutEffect(() => {
    const measure = () => {
      const container = root.current;
      const selected = container?.querySelector('[data-selected="true"]');
      if (!selected || !selected.offsetWidth) return;
      const inDrawer = !!container.closest?.('.navigation-modal');
      const pad = isNav && !inDrawer ? 14 : 0;
      const next = {
        x: selected.offsetLeft + pad,
        y: selected.offsetTop,
        width: Math.max(12, selected.offsetWidth - pad * 2),
        height: selected.offsetHeight,
        inDrawer,
      };
      setBounds((old) =>
        old && Object.keys(next).every((key) => old[key] === next[key]) ? old : next,
      );
    };
    measure();
    const observer = new ResizeObserver(measure);
    if (root.current) {
      observer.observe(root.current);
      for (const button of root.current.querySelectorAll('button')) observer.observe(button);
    }
    return () => observer.disconnect();
  }, [value, variant, isNav]);

  const Container = isNav ? 'nav' : 'div';
  const indicatorTransition = !mounted.current
    ? { duration: 0 }
    : movement
      ? tabSpring
      : { duration: duration(0.1), ease: easeOut };

  const useBrushLine = variant === 'line' || (isNav && bounds && !bounds.inDrawer);

  return (
    <Container
      ref={root}
      aria-label={label}
      className={`animated-tabs ${
        isNav ? 'navigation' : variant === 'segment' ? 'segmented' : 'tab-row'
      } ${className}`}
    >
      {bounds && (
        <motion.span
          aria-hidden="true"
          className={`tab-indicator indicator-${variant}`}
          initial={false}
          animate={
            useBrushLine
              ? { x: bounds.x, scaleX: bounds.width / 100 }
              : { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height }
          }
          style={useBrushLine ? { width: 100, transformOrigin: '0 50%' } : undefined}
          transition={indicatorTransition}
        />
      )}
      {items.map((item) => {
        const selected = item.id === value;
        const text = typeof item.label === 'string' ? item.label : undefined;
        return (
          <button
            key={item.id}
            type="button"
            disabled={disabled || item.disabled}
            data-selected={selected}
            className={selected ? 'active' : ''}
            aria-pressed={isNav ? undefined : selected}
            aria-current={isNav && selected ? 'page' : undefined}
            onClick={() => onChange(item.id)}
          >
            {item.icon}
            <span className="tab-label" data-text={text}>
              <span>{item.label}</span>
            </span>
            {item.suffix}
          </button>
        );
      })}
    </Container>
  );
}
