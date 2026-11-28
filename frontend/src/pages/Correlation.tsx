import { useQuery } from '@tanstack/react-query'
import { GitCompareArrows } from 'lucide-react'
import { useMemo, useState } from 'react'
import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts'
import { Badge, Card, CardHeader, Select, Skeleton } from '@/components/ui'
import { api } from '@/lib/api'
import { fmt } from '@/lib/utils'

const LABEL: Record<string, string> = {
  vehicle_count: 'Vehicles/h', pm25: 'PM2.5 (µg/m³)', no2: 'NO₂ (µg/m³)', temperature: 'Temperature (°C)',
  energy_consumption: 'Energy (MWh)', rainfall: 'Rainfall (mm)', average_speed: 'Speed (km/h)', wind_speed: 'Wind (m/s)', humidity: 'Humidity (%)',
}
const SEASON_COLOR: Record<string, string> = { Winter: 'var(--series-1)', Spring: 'var(--series-3)', Summer: 'var(--series-2)' }

/* Cross-domain intelligence: scatter + Spark's raw and controlled correlation. Season is the colour
   (3 slots only, the all-pairs-safe limit for scatter); other seasons fold into "Other". */
export function CorrelationPanel({ defaultPair, compact }: { defaultPair: string; compact?: boolean }) {
  const [pair, setPair] = useState(defaultPair)
  const [x, y] = pair.split('|')
  const { data: corr } = useQuery({ queryKey: ['corr'], queryFn: () => api.get<any>('/correlations') })
  const { data, isLoading } = useQuery({ queryKey: ['scatter', x, y], queryFn: () => api.get<any>('/scatter', { x, y }) })
  const c = corr?.pairs.find((p: any) => p.x === x && p.y === y)
  const groups = useMemo(() => {
    const g: Record<string, any[]> = { Winter: [], Summer: [], Spring: [], Other: [] }
    data?.points.forEach((p: any) => (g[p.season] ?? g.Other).push(p))
    return g
  }, [data])
  const xs = data?.points.map((p: any) => p.x) ?? [0]
  const lo = Math.min(...xs), hi = Math.max(...xs)

  return (
    <Card className="flex flex-col">
      <CardHeader icon={<GitCompareArrows size={15} className="text-ink-3" />} title="Cross-domain relationship"
        subtitle="Sampled area-hours (1 in 20) · correlation computed by Spark on all 43,800"
        action={corr && <Select label="Variable pair" value={pair} onValueChange={setPair} className="w-[230px]"
          options={corr.pairs.map((p: any) => ({ value: `${p.x}|${p.y}`, label: `${LABEL[p.x] ?? p.x} vs ${LABEL[p.y] ?? p.y}`.replace(/ \(.*?\)/g, '') }))} />} />
      <div className={`grid gap-4 px-5 pb-4 ${compact ? '' : 'lg:grid-cols-[1fr_280px]'}`}>
        <div style={{ height: compact ? 220 : 300 }}>
          {isLoading || !data ? <Skeleton className="h-full" /> : (
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 8, right: 12, bottom: 18, left: -4 }}>
                <CartesianGrid />
                <XAxis type="number" dataKey="x" name={LABEL[x]} tickLine={false} axisLine={false} domain={['auto', 'auto']}
                  label={{ value: LABEL[x], position: 'insideBottom', offset: -10, fill: 'var(--text-muted)', fontSize: 11 }} />
                <YAxis type="number" dataKey="y" name={LABEL[y]} tickLine={false} axisLine={false} width={48} domain={['auto', 'auto']} />
                <ZAxis range={[14, 14]} />
                <Tooltip cursor={{ strokeDasharray: '3 3' }} content={({ active, payload }: any) => active && payload?.length ? (
                  <div className="rounded-lg border border-line bg-surface-1 px-3 py-2 text-[12px] shadow-xl">
                    <div className="text-ink-3">{payload[0].payload.ts} · {payload[0].payload.season}</div>
                    <div className="text-ink">{LABEL[x]}: <b>{fmt(payload[0].payload.x, 1)}</b></div>
                    <div className="text-ink">{LABEL[y]}: <b>{fmt(payload[0].payload.y, 1)}</b></div>
                  </div>) : null} />
                {Object.entries(groups).map(([s, pts]) => (
                  <Scatter key={s} name={s} data={pts} fill={SEASON_COLOR[s] ?? 'var(--text-muted)'} fillOpacity={s === 'Other' ? 0.35 : 0.6} isAnimationActive={false} />
                ))}
                {data.trend.slope != null && (
                  <ReferenceLine segment={[{ x: lo, y: data.trend.intercept + data.trend.slope * lo }, { x: hi, y: data.trend.intercept + data.trend.slope * hi }]}
                    stroke="var(--text-primary)" strokeWidth={1.5} strokeDasharray="5 4" ifOverflow="extendDomain" />
                )}
              </ScatterChart>
            </ResponsiveContainer>
          )}
        </div>
        {c && (
          <div className="flex flex-col gap-3 text-[12px]">
            <div className="flex flex-wrap gap-3 text-[11px] text-ink-2">
              {['Winter', 'Summer', 'Spring', 'Other'].map((s) => <span key={s} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: SEASON_COLOR[s] ?? 'var(--text-muted)' }} />{s}{s === 'Other' ? ' (Monsoon, Autumn)' : ''}</span>)}
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg border border-line bg-surface-2 p-3"><div className="text-[11px] text-ink-3">Pearson r (raw)</div><div className="tabular text-[22px] font-semibold text-ink">{c.pearson_r > 0 ? '+' : ''}{c.pearson_r.toFixed(2)}</div></div>
              <div className="rounded-lg border border-accent/40 bg-accent/5 p-3"><div className="text-[11px] text-ink-3">Controlled r</div><div className="tabular text-[22px] font-semibold text-accent">{c.controlled_r > 0 ? '+' : ''}{c.controlled_r.toFixed(2)}</div></div>
            </div>
            {!compact && (
              <>
                <p className="leading-relaxed text-ink-3"><b className="text-ink-2">Controlled r</b> removes the shared area × month × hour-of-day pattern (residual correlation).
                  {Math.abs(c.pearson_r - c.controlled_r) > 0.25 && <> The large gap points to <b className="text-ink-2">confounding</b>: both variables follow the same seasonal or daily cycle.</>}</p>
                <div>
                  <div className="mb-1 text-[11px] text-ink-3">By season</div>
                  <div className="flex flex-wrap gap-1.5">{Object.entries(c.by_season).map(([s, v]: any) => <Badge key={s}>{s} {v > 0 ? '+' : ''}{v.toFixed(2)}</Badge>)}</div>
                </div>
              </>
            )}
            <p className="text-[11px] text-ink-3">Correlation does not imply causation.</p>
          </div>
        )}
      </div>
    </Card>
  )
}
