import { useQuery } from '@tanstack/react-query'
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApp } from '@/context/AppContext'
import { api, type MlModel } from '@/lib/api'
import { fmt, shortDate } from '@/lib/utils'
import { ChartCard, ChartTip } from './charts'
import { Badge, Segmented } from './ui'
import { useState } from 'react'

/* Actual vs predicted on the chronological hold-out set, with the persistence baseline for honesty. */
export function ActualVsPredicted({ model, title, unit, defaultArea = 'A01', height = 280 }: {
  model: string; title: string; unit: string; defaultArea?: string; height?: number
}) {
  const { area } = useApp()
  const a = area !== 'all' ? area : defaultArea
  const [days, setDays] = useState<'3' | '7' | '14'>('7')
  const { data: meta } = useQuery({ queryKey: ['model', model], queryFn: () => api.get<MlModel>(`/ml/models/${model}`) })
  const { data, isLoading } = useQuery({
    queryKey: ['pred', model, a, days],
    queryFn: () => api.get<{ data: any[] }>(`/ml/models/${model}/predictions`, { area: a, start: `2025-12-${String(32 - Number(days)).padStart(2, '0')}`, limit: 2000 }),
  })
  const m = meta?.metrics
  return (
    <ChartCard title={title} height={height} loading={isLoading}
      subtitle={meta ? `${meta.algorithm} (Spark MLlib) · test period, ${data?.data[0]?.area_name ?? ''} · next-hour forecasts` : 'Loading model…'}
      action={<Segmented size="sm" value={days} onChange={setDays} options={[{ value: '3', label: '3d' }, { value: '7', label: '7d' }, { value: '14', label: '14d' }]} />}
      footer={m && (
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="accent">MAE {fmt(m.mae, 2)} {unit}</Badge><Badge tone="accent">RMSE {fmt(m.rmse, 2)}</Badge>
          <Badge tone="accent">R² {fmt(m.r2, 3)}</Badge><Badge>MAPE {fmt(m.mape_pct, 1)}%</Badge>
          <span>Persistence baseline MAE {fmt(meta!.baselines.persistence.mae, 2)} → model is <b className="text-good">{meta!.improvement_vs_best_baseline_pct}%</b> better than the best baseline.</span>
        </div>
      )}>
      {data && (
        <div className="flex h-full flex-col">
          <div className="flex gap-3 px-2 pb-1 text-[11.5px] text-ink-2">
            <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded" style={{ background: 'var(--text-secondary)' }} />Actual</span>
            <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded" style={{ background: 'var(--accent)' }} />Predicted</span>
            <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded border-t border-dashed" style={{ borderColor: 'var(--series-4)' }} />Persistence baseline</span>
          </div>
          <div className="min-h-0 flex-1">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.data} margin={{ top: 6, right: 12, bottom: 0, left: -8 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="ts" tickLine={false} axisLine={false} tickFormatter={shortDate} minTickGap={40} />
                <YAxis tickLine={false} axisLine={false} width={50} domain={['auto', 'auto']} tickFormatter={(v) => fmt(v, 0)} />
                <Tooltip content={<ChartTip unit={unit} labelFormatter={(l) => shortDate(String(l))} />} cursor={{ stroke: 'var(--axis)', strokeDasharray: '3 3' }} />
                <Line dataKey="actual" name="Actual" stroke="var(--text-secondary)" strokeWidth={2} dot={false} type="monotone" />
                <Line dataKey="persistence" name="Persistence" stroke="var(--series-4)" strokeWidth={1.5} strokeDasharray="4 4" dot={false} type="monotone" />
                <Line dataKey="predicted" name="Predicted" stroke="var(--accent)" strokeWidth={2} dot={false} type="monotone" activeDot={{ r: 4, stroke: 'var(--surface-1)', strokeWidth: 2 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </ChartCard>
  )
}
