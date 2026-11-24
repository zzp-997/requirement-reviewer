import * as SelectPrimitive from '@radix-ui/react-select';
import * as AccordionPrimitive from '@radix-ui/react-accordion';
import { Children, isValidElement, useEffect, useState } from 'react';
import { PersistentReveal } from '../lib/motion.jsx';
import OverflowTooltip from './OverflowTooltip.jsx';

const EMPTY_OPTION = '__workbench_empty_option__';
const plainText = (children) =>
  Children.toArray(children)
    .map((child) => (isValidElement(child) ? plainText(child.props.children) : String(child)))
    .join('');

function Chevron({ className = '' }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      aria-hidden="true"
      className={`size-4 shrink-0 ${className}`}
    >
      <path d="m5 7 5 5 5-5" />
    </svg>
  );
}

export function Select({
  value = '',
  onValueChange,
  children,
  id,
  name,
  disabled = false,
  required = false,
  className = '',
  ...props
}) {
  const [expanded, setExpanded] = useState(false);
  const selected = Children.toArray(children).find(
    (child) => isValidElement(child) && String(child.props.value) === String(value),
  );
  const selectedText = selected ? plainText(selected.props.children) : undefined;
  return (
    <SelectPrimitive.Root
      open={expanded}
      onOpenChange={setExpanded}
      value={value === '' ? EMPTY_OPTION : String(value)}
      onValueChange={(next) => onValueChange?.(next === EMPTY_OPTION ? '' : next)}
      disabled={disabled}
      required={required}
      name={name}
    >
      <OverflowTooltip text={selectedText} disabled={expanded || disabled}>
        <SelectPrimitive.Trigger
          id={id}
          className={`group flex min-h-9 min-w-0 w-full items-center justify-between gap-2 rounded-paper border border-line bg-surface px-3 py-1.5 text-left text-sm leading-5 font-normal whitespace-nowrap text-ink transition-colors duration-150 outline-none hover:border-ink/45 focus-visible:border-ink focus-visible:ring-2 focus-visible:ring-ink/12 disabled:cursor-not-allowed disabled:opacity-45 [@media(pointer:coarse)]:min-h-11 [&>[data-overflow-text]]:block [&>[data-overflow-text]]:min-w-0 [&>[data-overflow-text]]:flex-1 [&>[data-overflow-text]]:truncate ${className}`}
          {...props}
        >
          <SelectPrimitive.Value
            data-overflow-text
            className="block min-w-0 flex-1 truncate text-left"
          />
          <SelectPrimitive.Icon className="shrink-0 text-secondary">
            <Chevron className="transition-transform duration-200 ease-ui group-data-[state=open]:rotate-180 motion-reduce:transition-none" />
          </SelectPrimitive.Icon>
        </SelectPrimitive.Trigger>
      </OverflowTooltip>
      <SelectPrimitive.Portal>
        <SelectPrimitive.Content
          position="popper"
          sideOffset={4}
          collisionPadding={12}
          className="select-popover z-[70] max-h-[min(280px,var(--radix-select-content-available-height))] w-[var(--radix-select-trigger-width)] min-w-44 max-w-[calc(100vw-24px)] origin-[var(--radix-select-content-transform-origin)] overflow-hidden rounded-paper border border-ink/25 bg-surface text-ink shadow-ink-float outline-none"
        >
          <SelectPrimitive.ScrollUpButton className="flex h-5 items-center justify-center bg-surface text-muted">
            <Chevron className="rotate-180" />
          </SelectPrimitive.ScrollUpButton>
          <SelectPrimitive.Viewport className="p-1">{children}</SelectPrimitive.Viewport>
          <SelectPrimitive.ScrollDownButton className="flex h-5 items-center justify-center bg-surface text-muted">
            <Chevron />
          </SelectPrimitive.ScrollDownButton>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  );
}

export function SelectOption({ value, children, disabled = false }) {
  const textValue = plainText(children);
  return (
    <OverflowTooltip text={textValue} disabled={disabled} side="right">
      <SelectPrimitive.Item
        value={value === '' ? EMPTY_OPTION : String(value)}
        disabled={disabled}
        textValue={textValue || undefined}
        className="relative flex min-h-8.5 min-w-0 max-w-full cursor-default items-center rounded-paper py-1.5 pr-7 pl-2.5 text-sm leading-5 font-normal whitespace-nowrap text-ink transition-colors duration-100 outline-none select-none data-[disabled]:pointer-events-none data-[disabled]:opacity-40 data-[state=checked]:bg-mist/80 data-[state=checked]:font-semibold data-[state=checked]:text-ink data-[highlighted]:bg-ink! data-[highlighted]:text-paper! [@media(pointer:coarse)]:min-h-11"
      >
        <SelectPrimitive.ItemText asChild>
          <span data-overflow-text className="block min-w-0 flex-1 truncate">
            {children}
          </span>
        </SelectPrimitive.ItemText>
        <SelectPrimitive.ItemIndicator
          className="absolute right-2 inline-flex size-4 items-center justify-center font-mono text-xs"
          aria-hidden="true"
        >
          ✓
        </SelectPrimitive.ItemIndicator>
      </SelectPrimitive.Item>
    </OverflowTooltip>
  );
}

export function Details({ title = '高级设置', children, open = false }) {
  const [expanded, setExpanded] = useState(open);
  useEffect(() => setExpanded(open), [open]);
  return (
    <AccordionPrimitive.Root
      type="single"
      collapsible
      value={expanded ? 'content' : ''}
      className="details mt-4 border-t border-line/70 text-xs"
      onValueChange={(value) => setExpanded(!!value)}
    >
      <AccordionPrimitive.Item value="content">
        <AccordionPrimitive.Header className="m-0 text-inherit">
          <AccordionPrimitive.Trigger className="accordion-trigger group flex w-full items-center justify-between gap-3 py-3.5 text-left text-[13.5px] font-medium text-secondary transition-colors duration-150 outline-none hover:text-ink focus-visible:text-ink">
            <span>{title}</span>
            <Chevron className="text-muted transition-transform duration-200 ease-ui group-data-[state=open]:rotate-180 motion-reduce:transition-none" />
          </AccordionPrimitive.Trigger>
        </AccordionPrimitive.Header>
        <AccordionPrimitive.Content forceMount asChild>
          <PersistentReveal open={expanded} className="details-body pb-4">
            {children}
          </PersistentReveal>
        </AccordionPrimitive.Content>
      </AccordionPrimitive.Item>
    </AccordionPrimitive.Root>
  );
}
