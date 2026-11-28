/* Small shadcn-style component set built on Radix primitives + Tailwind tokens. */
import * as SelectPrimitive from '@radix-ui/react-select'
import * as TabsPrimitive from '@radix-ui/react-tabs'
import * as SliderPrimitive from '@radix-ui/react-slider'
import * as TooltipPrimitive from '@radix-ui/react-tooltip'
import { cva, type VariantProps } from 'class-variance-authority'
import { AlertTriangle, Check, ChevronDown, Info, Inbox, OctagonAlert } from 'lucide-react'
import type { ComponentProps, ReactNode } from 'react'
import { cn } from '@/lib/utils'

export function Card({ className, ...p }: ComponentProps<'div'>) {
  return <div className={cn('card', className)} {...p} />
}

export function CardHeader({ title, subtitle, action, icon }: { title: ReactNode; subtitle?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 px-5 pt-4 pb-2">
      <div className="min-w-0">
        <h3 className="flex items-center gap-2 text-[14px] font-semibold text-ink">{icon}{title}</h3>
        {subtitle && <p className="mt-0.5 text-[12px] text-ink-3">{subtitle}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 rounded-lg text-[13px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-50 disabled:pointer-events-none cursor-pointer',
  {
    variants: {
      variant: {
        primary: 'bg-accent text-[var(--bg)] hover:brightness-110',
        secondary: 'bg-surface-2 text-ink border border-line hover:bg-surface-3',
        ghost: 'text-ink-2 hover:bg-surface-2 hover:text-ink',
        danger: 'bg-critical text-white hover:brightness-110',
      },
      size: { sm: 'h-8 px-3', md: 'h-9 px-3.5', icon: 'h-9 w-9' },
    },
    defaultVariants: { variant: 'secondary', size: 'md' },
  },
)
export function Button({ className, variant, size, ...p }: ComponentProps<'button'> & VariantProps<typeof buttonVariants>) {
  return <button className={cn(buttonVariants({ variant, size }), className)} {...p} />
}

export function Badge({ className, tone = 'neutral', children }: { className?: string; tone?: 'neutral' | 'good' | 'warning' | 'serious' | 'critical' | 'accent'; children: ReactNode }) {
  const tones = {
    neutral: 'bg-surface-3 text-ink-2 border-line',
    good: 'text-good border-good/30 bg-good/10',
    warning: 'text-warning border-warning/30 bg-warning/10',
    serious: 'text-serious border-serious/30 bg-serious/10',
    critical: 'text-critical border-critical/30 bg-critical/10',
    accent: 'text-accent border-accent/30 bg-accent/10',
  }
  return <span className={cn('inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap', tones[tone], className)}>{children}</span>
}

/* Status badge always pairs colour with an icon + label (never colour alone). */
export function SeverityBadge({ severity }: { severity: 'critical' | 'warning' | 'info' }) {
  if (severity === 'critical') return <Badge tone="critical"><OctagonAlert size={12} />Critical</Badge>
  if (severity === 'warning') return <Badge tone="warning"><AlertTriangle size={12} />Warning</Badge>
  return <Badge tone="accent"><Info size={12} />Info</Badge>
}

export function StatusDot({ status }: { status: string }) {
  const up = status === 'UP' || status === 'RUNNING'
  const color = up ? 'var(--good)' : status === 'DOWN' ? 'var(--critical)' : 'var(--warning)'
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] font-medium" style={{ color }}>
      <span className={cn('h-2 w-2 rounded-full', up && 'pulse-dot')} style={{ background: color }} />
      {status}
    </span>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('skeleton', className)} />
}

export function EmptyState({ title, message, icon }: { title: string; message?: string; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-10 text-center">
      <div className="rounded-full border border-line bg-surface-2 p-3 text-ink-3">{icon ?? <Inbox size={20} />}</div>
      <p className="text-[14px] font-medium text-ink">{title}</p>
      {message && <p className="max-w-sm text-[12px] text-ink-3">{message}</p>}
    </div>
  )
}

export function ErrorState({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error)
  return <EmptyState title="Couldn't load this data" message={msg} icon={<AlertTriangle size={20} className="text-serious" />} />
}

/* ---------- Select ---------- */
export function Select({ value, onValueChange, options, className, label }: {
  value: string; onValueChange: (v: string) => void; options: { value: string; label: string; color?: string }[]; className?: string; label?: string
}) {
  return (
    <SelectPrimitive.Root value={value} onValueChange={onValueChange}>
      <SelectPrimitive.Trigger aria-label={label}
        className={cn('inline-flex h-9 items-center justify-between gap-2 rounded-lg border border-line bg-surface-2 px-3 text-[13px] text-ink hover:bg-surface-3 focus-visible:outline-2 focus-visible:outline-accent cursor-pointer', className)}>
        <SelectPrimitive.Value />
        <SelectPrimitive.Icon><ChevronDown size={14} className="text-ink-3" /></SelectPrimitive.Icon>
      </SelectPrimitive.Trigger>
      <SelectPrimitive.Portal>
        <SelectPrimitive.Content position="popper" sideOffset={6}
          className="z-50 min-w-[var(--radix-select-trigger-width)] overflow-hidden rounded-lg border border-line bg-surface-1 p-1 shadow-xl">
          <SelectPrimitive.Viewport>
            {options.map((o) => (
              <SelectPrimitive.Item key={o.value} value={o.value}
                className="relative flex cursor-pointer select-none items-center gap-2 rounded-md py-1.5 pr-8 pl-2.5 text-[13px] text-ink-2 outline-none data-[highlighted]:bg-surface-3 data-[highlighted]:text-ink">
                {o.color && <span className="h-2.5 w-2.5 rounded-full" style={{ background: o.color }} />}
                <SelectPrimitive.ItemText>{o.label}</SelectPrimitive.ItemText>
                <SelectPrimitive.ItemIndicator className="absolute right-2"><Check size={14} className="text-accent" /></SelectPrimitive.ItemIndicator>
              </SelectPrimitive.Item>
            ))}
          </SelectPrimitive.Viewport>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  )
}

/* ---------- Segmented control (tabs) ---------- */
export function Segmented<T extends string>({ value, onChange, options, size = 'md' }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; size?: 'sm' | 'md'
}) {
  return (
    <div role="tablist" className="inline-flex rounded-lg border border-line bg-surface-2 p-0.5">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}
          className={cn('rounded-md font-medium transition-colors cursor-pointer', size === 'sm' ? 'px-2 py-1 text-[11px]' : 'px-3 py-1.5 text-[12px]',
            value === o.value ? 'bg-surface-1 text-ink shadow-sm border border-line' : 'text-ink-3 hover:text-ink border border-transparent')}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export const Tabs = TabsPrimitive.Root
export function TabsList({ className, ...p }: ComponentProps<typeof TabsPrimitive.List>) {
  return <TabsPrimitive.List className={cn('inline-flex rounded-lg border border-line bg-surface-2 p-0.5', className)} {...p} />
}
export function TabsTrigger({ className, ...p }: ComponentProps<typeof TabsPrimitive.Trigger>) {
  return <TabsPrimitive.Trigger className={cn('cursor-pointer rounded-md border border-transparent px-3 py-1.5 text-[12px] font-medium text-ink-3 hover:text-ink data-[state=active]:border-line data-[state=active]:bg-surface-1 data-[state=active]:text-ink', className)} {...p} />
}
export const TabsContent = TabsPrimitive.Content

export function Slider({ value, onChange, min = 0, max = 100, step = 1, label }: { value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number; label: string }) {
  return (
    <SliderPrimitive.Root aria-label={label} className="relative flex h-5 w-full touch-none select-none items-center" value={[value]} min={min} max={max} step={step}
      onValueChange={(v) => onChange(v[0])}>
      <SliderPrimitive.Track className="relative h-1.5 grow overflow-hidden rounded-full bg-surface-3">
        <SliderPrimitive.Range className="absolute h-full bg-accent" />
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb className="block h-4 w-4 rounded-full border-2 border-accent bg-surface-1 shadow focus-visible:outline-2 focus-visible:outline-accent cursor-grab" />
    </SliderPrimitive.Root>
  )
}

export function Tip({ content, children }: { content: ReactNode; children: ReactNode }) {
  return (
    <TooltipPrimitive.Root delayDuration={200}>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content sideOffset={6} className="z-50 max-w-xs rounded-md border border-line bg-surface-1 px-2.5 py-1.5 text-[12px] text-ink-2 shadow-lg">
          {content}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  )
}
export const TipProvider = TooltipPrimitive.Provider

export function PageHeader({ title, description, icon, actions }: { title: string; description: string; icon: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 rounded-xl border border-line bg-surface-2 p-2.5 text-accent">{icon}</div>
        <div>
          <h1 className="text-[22px] font-semibold tracking-tight text-ink">{title}</h1>
          <p className="mt-0.5 max-w-3xl text-[13px] text-ink-3">{description}</p>
        </div>
      </div>
      {actions}
    </div>
  )
}
