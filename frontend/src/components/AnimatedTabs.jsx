import { useLayoutEffect, useRef, useState } from 'react';
import { motion } from 'motion/react';
import { easeInOut, useInteractionMotion } from '../lib/motion.jsx';

// The indicator moves; buttons and their hit targets stay still and respond immediately.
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
  const { duration } = useInteractionMotion();
  const vertical = variant === 'navigation';
  useLayoutEffect(() => {
    const measure = () => {
      const selected = root.current?.querySelector('[data-selected="true"]');
      if (!selected || !selected.offsetWidth) return;
      const next = {
        x: selected.offsetLeft,
        y: selected.offsetTop,
        width: selected.offsetWidth,
        height: selected.offsetHeight,
      };
      setBounds((old) =>
        old && Object.keys(next).every((key) => old[key] === next[key]) ? old : next,
      );
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(root.current);
    for (const button of root.current.querySelectorAll('button')) observer.observe(button);
    return () => observer.disconnect();
  }, [value, variant]);
  const Container = vertical ? 'nav' : 'div';
  return (
    <Container
      ref={root}
      aria-label={label}
      className={`animated-tabs ${vertical ? 'navigation' : variant === 'segment' ? 'segmented' : 'tab-row'} ${className}`}
    >
      {bounds && (
        <motion.span
          aria-hidden="true"
          className={`tab-indicator indicator-${variant}`}
          initial={false}
          animate={
            variant === 'line'
              ? { x: bounds.x, scaleX: bounds.width }
              : { x: bounds.x, y: bounds.y }
          }
          style={variant === 'line' ? { width: 1 } : { width: bounds.width, height: bounds.height }}
          transition={{ duration: duration(0.22), ease: easeInOut }}
        />
      )}
      {items.map((item) => (
        <button
          key={item.id}
          type="button"
          disabled={disabled || item.disabled}
          data-selected={item.id === value}
          className={item.id === value ? 'active' : ''}
          aria-pressed={vertical ? undefined : item.id === value}
          aria-current={vertical && item.id === value ? 'page' : undefined}
          onClick={() => onChange(item.id)}
        >
          {item.icon}
          <span>{item.label}</span>
          {item.suffix}
        </button>
      ))}
    </Container>
  );
}
