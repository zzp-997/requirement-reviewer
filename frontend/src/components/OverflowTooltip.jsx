import * as Tooltip from '@radix-ui/react-tooltip';
import { cloneElement, forwardRef, useEffect, useRef, useState } from 'react';
import { motion } from 'motion/react';
import { easeOut, useInteractionMotion } from '../lib/motion.jsx';

// Select owns data-state (open/checked); Tooltip must not overwrite it through Slot.
const TooltipTarget = forwardRef(function TooltipTarget(
  { children, focusEnabled, onFocus, 'data-state': tooltipState, type: tooltipType, ...props },
  ref,
) {
  const describedBy =
    [children.props['aria-describedby'], props['aria-describedby']].filter(Boolean).join(' ') ||
    undefined;
  return cloneElement(children, {
    ...props,
    ref,
    'aria-describedby': describedBy,
    onFocus: (event) => {
      children.props.onFocus?.(event);
      if (focusEnabled) onFocus?.(event);
    },
  });
});

export function TooltipProvider({ children }) {
  return (
    <Tooltip.Provider delayDuration={450} skipDelayDuration={150}>
      {children}
    </Tooltip.Provider>
  );
}

export default function OverflowTooltip({ text, disabled = false, side = 'top', children }) {
  const target = useRef(null);
  const [open, setOpen] = useState(false);
  const { movement, duration, keyboard } = useInteractionMotion();
  const clipped = () => {
    return [...(target.current?.querySelectorAll('[data-overflow-text]') || [])].some(
      (node) => node.clientWidth > 0 && node.scrollWidth > node.clientWidth + 1,
    );
  };
  useEffect(() => {
    setOpen(false);
    const observer = new ResizeObserver(() => {
      if (!clipped()) setOpen(false);
    });
    if (target.current) observer.observe(target.current);
    return () => observer.disconnect();
  }, [text, disabled]);
  return (
    <Tooltip.Root
      open={open && !disabled}
      onOpenChange={(next) => setOpen(next && !disabled && !!text && clipped())}
    >
      <Tooltip.Trigger asChild>
        <TooltipTarget ref={target} focusEnabled={keyboard}>
          {children}
        </TooltipTarget>
      </Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content asChild side={side} sideOffset={7} collisionPadding={12}>
          <motion.div
            data-overflow-tooltip
            initial={{ opacity: 0, scale: movement ? 0.97 : 1 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: duration(0.14), ease: easeOut }}
            className="z-[80] max-w-[min(340px,calc(100vw-24px))] origin-[var(--radix-tooltip-content-transform-origin)] rounded-paper bg-ink px-2.5 py-2 text-xs font-medium leading-5 text-paper shadow-ink-float whitespace-normal wrap-anywhere"
          >
            {text}
            <Tooltip.Arrow className="fill-ink" width={8} height={4} />
          </motion.div>
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}
