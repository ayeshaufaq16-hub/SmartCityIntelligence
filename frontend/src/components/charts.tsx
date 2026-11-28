/* Shared chart building blocks. Thin marks, recessive grid, hover tooltips on every chart,
   legends for >=2 series, colour follows the area (fixed slot), one y-axis per chart. */
import { animate, motion } from 'framer-motion'
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
  type TooltipProps,
} from 'recharts'
import { AREA_COLOR, AREA_NAME } from '@/context/AppContext'
import { cn, fmt, hourLabel, shortDate } from '@/lib/utils'
import { Card, CardHeader, Skeleton } from './ui'

/* ---------------- Animated number ----------------
   Counts up when the page is visible; always lands on the exact value (a timer fallback covers
   hidden tabs, screen-sharing throttles and reduced-motion users). */
export function AnimatedNumber({ value, digits = 0 }: { value: number; digits?: number }) {
  const [text, setText] = useState(() => fmt(value, digits))
  useEffect(() => {
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (reduce || document.hidden) { setText(fmt(value, digits)); return }
    const c = animate(0, value, { duration: 0.8, ease: [0.16, 1, 0.3, 1], onUpdate: (v) => setText(fmt(v, digits)) })
    const t = setTimeout(() => setText(fmt(value, digits)), 1000)
    return () => { c.stop(); clearTimeout(t); setText(fmt(value, digits)) }
  }, [value, digits])
  return <span>{text}</span>
}

/* ---------------- KPI card ---------------- */
export function KpiCard({ label, value, display, unit, digits = 0, change, invert, neutral, icon, hint, loading, accent }: {
  label: string; value?: number | null; display?: string; unit?: string; digits?: number; change?: number | null; invert?: boolean; neutral?: boolean
  icon?: ReactNode; hint?: ReactNode; loading?: boolean; accent?: string
}) {
  const good = change == null ? null : invert ? change < 0 : change > 0
  return (
    <Card className="relative overflow-hidden p-4">
      <div className="flex items-center justify-between">
        <span className="truncate text-[12px] font-medium text-ink-3" title={label}>{label}</span>
        <span className="text-ink-3" style={accent ? { color: accent } : undefined}>{icon}</span>
      </div>
      {loading || (value == null && display == null) ? <Skeleton className="mt-3 h-7 w-24" /> : (
        <div className="mt-2 flex items-baseline gap-1.5">
          <span className="tabular text-[26px] font-semibold tracking-tight text-ink">{display ?? <AnimatedNumber value={value!} digits={digits} />}</span>
          {unit && <span className="text-[12px] text-ink-3">{unit}</span>}
        </div>
      )}
      <div className="mt-1.5 flex min-h-[18px] items-center gap-2 text-[11.5px]">
        {change != null && (
          <span className={cn('inline-flex items-center gap-0.5 font-medium', neutral ? 'text-ink-2' : good ? 'text-good' : 'text-serious')}>
            {change > 0 ? <ArrowUpRight size={13} /> : change < 0 ? <ArrowDownRight size={13} /> : <Minus size={13} />}
            {Math.abs(change).toFixed(1)}%
          </span>
        )}
        {hint && <span className="truncate text-ink-3">{hint}</span>}
      </div>
    </Card>
  )
}

/* ---------------- Tooltip ---------------- */
export function ChartTip({ active, payload, label, unit, labelFormatter, digits = 1 }: TooltipProps<number, string> & {
  unit?: string; labelFormatter?: (l: string | number) => string; digits?: number; payload?: any[]; label?: any
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-line bg-surface-1 px-3 py-2 shadow-xl">
      <div className="mb-1 text-[11px] font-medium text-ink-3">{labelFormatter ? labelFormatter(label) : label}</div>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center justify-between gap-4 text-[12px]">
          <span className="flex items-center gap-1.5 text-ink-2">
            <span className="h-2 w-2 rounded-full" style={{ background: p.color ?? p.fill }} />{p.name}
          </span>
          <span className="tabular font-medium text-ink">{fmt(p.value as number, digits)}{unit ? ` ${unit}` : ''}</span>
        </div>
      ))}
    </div>
  )
}

/* ---------------- Card wrapper with loading ---------------- */
export function ChartCard({ title, subtitle, action, height = 260, loading, children, className, footer, icon }: {
  title: ReactNode; subtitle?: ReactNode; action?: ReactNode; height?: number; loading?: boolean; children: ReactNode
  className?: string; footer?: ReactNode; icon?: ReactNode
}) {
  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader title={title} subtitle={subtitle} action={action} icon={icon} />
      <div className="px-3 pb-3" style={{ height }}>
        {loading ? <Skeleton className="h-full w-full" /> : children}
      </div>
      {footer && <div className="border-t border-line px-5 py-2.5 text-[11.5px] text-ink-3">{footer}</div>}
    </Card>
  )
}

const axisProps = { tickLine: false, axisLine: false, tick: { fontSize: 11 } } as const

/* Single-series (or few named series) trend line/area chart */
export function TrendChart({ data, series, unit, area = true, height = '100%', digits = 1, yDomain }: {
  data: Record<string, any>[]; series: { key: string; name: string; color: string }[]; unit?: string; area?: boolean
  height?: number | string; digits?: number; yDomain?: [number | string, number | string]
}) {
  const id = useMemo(() => Math.random().toString(36).slice(2), [])
  const Chart = area ? AreaChart : LineChart
  return (
    <ResponsiveContainer width="100%" height={height as any}>
      <Chart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -8 }}>
        <defs>
          {series.map((s) => (
            <linearGradient key={s.key} id={`g-${id}-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity={0.22} />
              <stop offset="100%" stopColor={s.color} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid vertical={false} strokeDasharray="0" />
        <XAxis dataKey="ts" {...axisProps} tickFormatter={shortDate} minTickGap={36} />
        <YAxis {...axisProps} width={52} tickFormatter={(v) => fmt(v, v < 10 ? 1 : 0)} domain={yDomain ?? ['auto', 'auto']} />
        <Tooltip content={<ChartTip unit={unit} labelFormatter={(l) => shortDate(String(l))} digits={digits} />}
          cursor={{ stroke: 'var(--axis)', strokeWidth: 1, strokeDasharray: '3 3' }} />
        {series.map((s) =>
          area ? (
            <Area key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2}
              fill={`url(#g-${id}-${s.key})`} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface-1)' }} isAnimationActive />
          ) : (
            <Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2} dot={false}
              activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface-1)' }} />
          ),
        )}
      </Chart>
    </ResponsiveContainer>
  )
}

/* Pivot long-format rows [{ts, area_id, metric}] to wide [{ts, A01, A02...}] */
export function pivotByArea(rows: Record<string, any>[], metric: string) {
  const map = new Map<string, Record<string, any>>()
  rows.forEach((r) => {
    const o = map.get(r.ts) ?? { ts: r.ts }
    o[r.area_id] = r[metric]
    map.set(r.ts, o)
  })
  return [...map.values()]
}

export function AreaLegend({ ids, active, onToggle }: { ids: string[]; active?: Set<string>; onToggle?: (id: string) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      {ids.map((id) => {
        const on = !active || active.has(id)
        return (
          <button key={id} onClick={() => onToggle?.(id)} disabled={!onToggle}
            className={cn('flex items-center gap-1.5 text-[11.5px] transition-opacity', on ? 'text-ink-2' : 'text-ink-3 opacity-50', onToggle && 'cursor-pointer hover:text-ink')}>
            <span className="h-2 w-2 rounded-full" style={{ background: AREA_COLOR[id] }} />{AREA_NAME[id]}
          </button>
        )
      })}
    </div>
  )
}

/* Multi-area line chart with legend toggles */
export function AreaLines({ rows, metric, unit, digits = 1 }: { rows: Record<string, any>[]; metric: string; unit?: string; digits?: number }) {
  const data = useMemo(() => pivotByArea(rows, metric), [rows, metric])
  const ids = useMemo(() => [...new Set(rows.map((r) => r.area_id as string))].sort(), [rows])
  const [hidden, setHidden] = useState<Set<string>>(new Set())
  const active = new Set(ids.filter((i) => !hidden.has(i)))
  return (
    <div className="flex h-full flex-col">
      <div className="px-2 pb-1"><AreaLegend ids={ids} active={active} onToggle={(id) => setHidden((h) => {
        const n = new Set(h); if (n.has(id)) n.delete(id); else n.add(id); return n
      })} /></div>
      <div className="min-h-0 flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 6, right: 12, bottom: 0, left: -8 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="ts" {...axisProps} tickFormatter={shortDate} minTickGap={36} />
            <YAxis {...axisProps} width={52} tickFormatter={(v) => fmt(v, 0)} domain={['auto', 'auto']} />
            <Tooltip content={<ChartTip unit={unit} digits={digits} labelFormatter={(l) => shortDate(String(l))} />}
              cursor={{ stroke: 'var(--axis)', strokeDasharray: '3 3' }} />
            {ids.filter((i) => active.has(i)).map((id) => (
              <Line key={id} dataKey={id} name={AREA_NAME[id]} stroke={AREA_COLOR[id]} strokeWidth={2} dot={false}
                activeDot={{ r: 4, stroke: 'var(--surface-1)', strokeWidth: 2 }} type="monotone" />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

/* Horizontal bar comparison of areas (colour = area identity) */
export function AreaBars({ rows, metric, unit, digits = 1, labelKey = 'area_name' }: {
  rows: Record<string, any>[]; metric: string; unit?: string; digits?: number; labelKey?: string
}) {
  const data = [...rows].sort((a, b) => (b[metric] as number) - (a[metric] as number))
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 56, bottom: 0, left: 4 }} barCategoryGap={6}>
        <XAxis type="number" hide domain={[0, 'dataMax']} />
        <YAxis type="category" dataKey={labelKey} {...axisProps} width={86} tick={{ fontSize: 12, fill: 'var(--text-secondary)' }} />
        <Tooltip content={<ChartTip unit={unit} digits={digits} />} cursor={{ fill: 'var(--surface-3)', opacity: 0.5 }} />
        <Bar dataKey={metric} name={unit ? `${metric.replace(/_/g, ' ')}` : metric} radius={[0, 4, 4, 0]} maxBarSize={22}
          label={{ position: 'right', fill: 'var(--text-secondary)', fontSize: 11, formatter: (v: any) => fmt(Number(v), digits) }}>
          {data.map((r) => <Cell key={r.area_id} fill={AREA_COLOR[r.area_id]} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

/* Hour-of-day profile (columns) */
export function HourBars({ rows, metric, unit, color = 'var(--series-1)', highlight = [] }: {
  rows: Record<string, any>[]; metric: string; unit?: string; color?: string; highlight?: number[]
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -12 }} barCategoryGap={2}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="hour" {...axisProps} tickFormatter={(h) => String(h).padStart(2, '0')} interval={2} />
        <YAxis {...axisProps} width={48} tickFormatter={(v) => fmt(v, v < 10 ? 1 : 0)} />
        <Tooltip content={<ChartTip unit={unit} labelFormatter={(h) => hourLabel(Number(h))} />} cursor={{ fill: 'var(--surface-3)', opacity: 0.5 }} />
        <Bar dataKey={metric} name={metric.replace(/_/g, ' ')} radius={[4, 4, 0, 0]}>
          {rows.map((r) => <Cell key={r.hour} fill={color} fillOpacity={highlight.length && !highlight.includes(r.hour) ? 0.45 : 1} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

/* Weekday x hour heatmap (sequential single-hue ramp) */
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
export function Heatmap({ rows, valueKey, unit }: { rows: Record<string, any>[]; valueKey: string; unit?: string }) {
  const [hover, setHover] = useState<Record<string, any> | null>(null)
  const vals = rows.map((r) => r[valueKey] as number)
  const lo = Math.min(...vals), hi = Math.max(...vals)
  const grid = new Map(rows.map((r) => [`${r.day_of_week}-${r.hour}`, r]))
  return (
    <div className="relative flex h-full flex-col">
      <div className="grid flex-1 gap-[2px]" style={{ gridTemplateColumns: '34px repeat(24, minmax(0, 1fr))' }}>
        {DAYS.map((d, di) => (
          <div key={d} className="contents">
            <div className="flex items-center text-[10.5px] text-ink-3">{d}</div>
            {Array.from({ length: 24 }, (_, h) => {
              const r = grid.get(`${di + 1}-${h}`)
              const t = r ? ((r[valueKey] as number) - lo) / (hi - lo || 1) : 0
              return (
                <div key={h} onMouseEnter={() => setHover(r ?? null)} onMouseLeave={() => setHover(null)}
                  className="rounded-[3px] transition-transform hover:scale-110 hover:ring-2 hover:ring-[var(--surface-1)]"
                  style={{ background: `color-mix(in oklab, var(--series-1) ${Math.round(8 + t * 92)}%, var(--surface-2))` }} />
              )
            })}
          </div>
        ))}
        <div />
        {Array.from({ length: 24 }, (_, h) => (
          <div key={h} className="pt-1 text-center text-[9.5px] text-ink-3">{h % 3 === 0 ? String(h).padStart(2, '0') : ''}</div>
        ))}
      </div>
      <div className="mt-2 flex items-center justify-between text-[11px] text-ink-3">
        <span>{hover ? `${DAYS[(hover.day_of_week as number) - 1]} ${hourLabel(hover.hour as number)} · ${fmt(hover[valueKey] as number)} ${unit ?? ''}` : 'Hover a cell for its value'}</span>
        <span className="flex items-center gap-1.5">{fmt(lo)}
          <span className="h-2 w-24 rounded-full" style={{ background: 'linear-gradient(90deg, color-mix(in oklab, var(--series-1) 8%, var(--surface-2)), var(--series-1))' }} />
          {fmt(hi)}</span>
      </div>
    </div>
  )
}

/* Radial gauge for a 0-100 score */
export function Gauge({ value, label, color, size = 168 }: { value: number; label: string; color: string; size?: number }) {
  const r = 62, c = Math.PI * r
  const frac = Math.max(0, Math.min(1, value / 100))
  return (
    <div className="relative" style={{ width: size, height: size * 0.62 }}>
      <svg viewBox="0 0 160 96" width={size} height={size * 0.6}>
        <path d="M 18 86 A 62 62 0 0 1 142 86" fill="none" stroke="var(--surface-3)" strokeWidth={12} strokeLinecap="round" />
        <motion.path d="M 18 86 A 62 62 0 0 1 142 86" fill="none" stroke={color} strokeWidth={12} strokeLinecap="round"
          strokeDasharray={c} initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - frac) }}
          transition={{ duration: 1.1, ease: [0.16, 1, 0.3, 1] }} />
      </svg>
      <div className="absolute inset-x-0 bottom-0 text-center">
        <div className="tabular text-[28px] leading-none font-semibold text-ink"><AnimatedNumber value={value} digits={1} /></div>
        <div className="mt-1 text-[11px] font-medium" style={{ color }}>{label}</div>
      </div>
    </div>
  )
}

/* Distribution as a single stacked bar with labelled segments (2px surface gaps) */
export function StackedShare({ items }: { items: { label: string; value: number; color: string }[] }) {
  const total = items.reduce((s, i) => s + i.value, 0) || 1
  return (
    <div>
      <div className="flex h-3 w-full gap-[2px] overflow-hidden rounded-full">
        {items.filter((i) => i.value > 0).map((i) => (
          <div key={i.label} title={`${i.label}: ${fmt(i.value)} h (${((100 * i.value) / total).toFixed(1)}%)`}
            style={{ width: `${(100 * i.value) / total}%`, background: i.color }} />
        ))}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5">
        {items.map((i) => (
          <div key={i.label} className="flex items-center justify-between gap-2 text-[12px]">
            <span className="flex min-w-0 items-center gap-1.5 text-ink-2"><span className="h-2 w-2 shrink-0 rounded-sm" style={{ background: i.color }} /><span className="truncate">{i.label}</span></span>
            <span className="tabular text-ink">{((100 * i.value) / total).toFixed(1)}%</span>
          </div>
        ))}
      </div>
    </div>
  )
}

/* Accessible table view toggle content */
export function DataTable({ rows, columns, max = 400 }: { rows: Record<string, any>[]; columns: { key: string; label: string; digits?: number; render?: (r: any) => ReactNode }[]; max?: number }) {
  return (
    <div className="scrollbar-thin overflow-auto" style={{ maxHeight: max }}>
      <table className="w-full text-[12px]">
        <thead className="sticky top-0 bg-surface-2">
          <tr>{columns.map((c) => <th key={c.key} className="px-3 py-2 text-left font-medium whitespace-nowrap text-ink-3">{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-line hover:bg-surface-2">
              {columns.map((c) => (
                <td key={c.key} className="tabular px-3 py-1.5 whitespace-nowrap text-ink-2">
                  {c.render ? c.render(r) : typeof r[c.key] === 'number' ? fmt(r[c.key], c.digits ?? 1) : r[c.key] ?? '—'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
