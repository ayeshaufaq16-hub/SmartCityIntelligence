import { useQuery } from '@tanstack/react-query'
import { BrainCircuit, CheckCircle2, Clock, Database, Layers } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartCard, ChartTip } from '@/components/charts'
import { ActualVsPredicted } from '@/components/Prediction'
import { Badge, Card, CardHeader, ErrorState, PageHeader, Segmented, Skeleton } from '@/components/ui'
import { AREA_COLOR, useApp } from '@/context/AppContext'
import { api, type MlModel } from '@/lib/api'
import { aqiBand, cn, fmt } from '@/lib/utils'

const UNIT: Record<string, string> = { traffic_volume: 'veh/h', air_quality: 'µg/m³', energy_demand: 'MWh' }

function ModelCard({ m, active, onClick }: { m: MlModel; active: boolean; onClick: () => void }) {
  const reg = m.kind === 'regression'
  return (
    <button onClick={onClick} className={cn('card w-full p-4 text-left transition-all hover:border-line-strong', active && 'border-accent/60 ring-1 ring-accent/40')}>
      <div className="flex items-center justify-between">
        <Badge tone="good"><CheckCircle2 size={11} />Trained</Badge>
        <span className="text-[10.5px] text-ink-3">v{m.version}</span>
      </div>
      <div className="mt-2 text-[14px] font-semibold text-ink">{m.title}</div>
      <div className="text-[11.5px] text-ink-3">{m.algorithm}</div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        {reg ? (<>
          <div><div className="text-[10.5px] text-ink-3">R²</div><div className="tabular text-[18px] font-semibold text-ink">{fmt(m.metrics.r2, 3)}</div></div>
          <div><div className="text-[10.5px] text-ink-3">vs baseline</div><div className="tabular text-[18px] font-semibold text-good">−{m.improvement_vs_best_baseline_pct}%</div></div>
        </>) : (<>
          <div><div className="text-[10.5px] text-ink-3">Accuracy</div><div className="tabular text-[18px] font-semibold text-ink">{fmt(100 * m.metrics.accuracy, 1)}%</div></div>
          <div><div className="text-[10.5px] text-ink-3">Baseline</div><div className="tabular text-[18px] font-semibold text-ink-2">{fmt(100 * m.baselines.persistence.accuracy, 1)}%</div></div>
        </>)}
      </div>
    </button>
  )
}

function Confusion({ m }: { m: MlModel }) {
  const classes = ['Low', 'Moderate', 'High', 'Severe']
  const get = (a: string, p: string) => m.confusion_matrix?.find((c) => c.actual === a && c.predicted === p)?.count ?? 0
  const rowTotal = (a: string) => classes.reduce((s, p) => s + get(a, p), 0)
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[12px]">
        <thead><tr><th className="p-2 text-left text-[11px] font-medium text-ink-3">Actual ↓ / Predicted →</th>{classes.map((c) => <th key={c} className="p-2 text-[11px] font-medium text-ink-3">{c}</th>)}</tr></thead>
        <tbody>
          {classes.map((a) => (
            <tr key={a}>
              <td className="p-2 font-medium text-ink-2">{a}</td>
              {classes.map((p) => {
                const v = get(a, p), share = v / (rowTotal(a) || 1)
                return <td key={p} className="tabular rounded p-2 text-center" title={`${(100 * share).toFixed(1)}% of actual ${a}`}
                  style={{ background: `color-mix(in oklab, ${a === p ? 'var(--series-3)' : 'var(--series-2)'} ${Math.round(share * 85)}%, var(--surface-2))`, color: 'var(--text-primary)' }}>{fmt(v)}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Predictions() {
  const { area, setArea } = useApp()
  const { data, error, isLoading } = useQuery({ queryKey: ['ml-models'], queryFn: () => api.get<{ models: MlModel[]; dataset_rows: number; generated_at: string }>('/ml/models') })
  const { data: fc } = useQuery({ queryKey: ['forecast'], queryFn: () => api.get<any>('/ml/forecast') })
  const [sel, setSel] = useState('traffic_volume')
  if (error) return <ErrorState error={error} />
  const m = data?.models.find((x) => x.name === sel)
  const maxImp = m ? Math.max(...m.feature_importance.map((f) => f.importance)) : 1

  return (
    <>
      <PageHeader icon={<BrainCircuit size={20} />} title="Predictive Intelligence"
        description="Spark MLlib models trained on the HDFS integrated dataset with a chronological train/test split, each compared with naive baselines. All metrics come from the held-out test period." />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {isLoading ? Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-[150px]" />) :
          data?.models.map((x) => <ModelCard key={x.name} m={x} active={sel === x.name} onClick={() => setSel(x.name)} />)}
      </div>

      {m && (
        <>
          <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_1.4fr]">
            <Card>
              <CardHeader title={m.title} subtitle={`${m.library} · target: ${m.target.replace('_next', '')} at t+1`} />
              <div className="grid grid-cols-2 gap-3 px-5 pb-3 text-[12px]">
                {[
                  { i: <Layers size={13} />, l: 'Algorithm', v: m.algorithm },
                  { i: <Clock size={13} />, l: 'Horizon', v: m.horizon },
                  { i: <Database size={13} />, l: 'Training rows', v: `${fmt(m.train_rows)} (${m.train_period[0].slice(0, 10)} → ${m.train_period[1].slice(0, 10)})` },
                  { i: <Database size={13} />, l: 'Test rows', v: `${fmt(m.test_rows)} (${m.test_period[0].slice(0, 10)} → ${m.test_period[1].slice(0, 10)})` },
                  { i: <Clock size={13} />, l: 'Trained', v: `${new Date(m.trained_at).toLocaleString()} · ${m.training_seconds}s` },
                  { i: <Layers size={13} />, l: 'Hyperparameters', v: Object.entries(m.hyperparameters).map(([k, v]) => `${k}=${v}`).join(', ') },
                ].map((x) => (
                  <div key={x.l} className="rounded-lg border border-line bg-surface-2 p-2.5">
                    <div className="flex items-center gap-1 text-[10.5px] text-ink-3">{x.i}{x.l}</div>
                    <div className="mt-0.5 text-[12px] font-medium text-ink">{x.v}</div>
                  </div>
                ))}
              </div>
              <div className="px-5 pb-4">
                <div className="mb-2 text-[12px] font-medium text-ink-2">Test-set metrics vs baselines</div>
                <table className="w-full text-[12px]">
                  <thead><tr className="text-ink-3"><th className="py-1 text-left font-medium">Method</th>{Object.keys(m.metrics).map((k) => <th key={k} className="py-1 text-right font-medium uppercase">{k.replace('_pct', ' %').replace('_weighted', '')}</th>)}</tr></thead>
                  <tbody>
                    <tr className="border-t border-line font-semibold text-ink"><td className="py-1.5">{m.algorithm}</td>{Object.values(m.metrics).map((v, i) => <td key={i} className="tabular py-1.5 text-right">{fmt(v, 3)}</td>)}</tr>
                    {Object.entries(m.baselines).map(([b, vals]) => (
                      <tr key={b} className="border-t border-line text-ink-2"><td className="py-1.5 capitalize">{b.replace(/_/g, ' ')}</td>
                        {Object.keys(m.metrics).map((k) => <td key={k} className="tabular py-1.5 text-right">{vals[k] != null ? fmt(vals[k], 3) : '—'}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
                {m.target_transform?.startsWith('differenced') && (
                  <p className="mt-3 rounded-lg border border-line bg-surface-2 p-2.5 text-[11.5px] leading-relaxed text-ink-3">
                    <b className="text-ink-2">Differenced target:</b> this model predicts the hour-to-hour <i>change</i> in PM2.5. Tree ensembles cannot extrapolate beyond their training range, and Nov–Dec smog exceeds anything seen in training. Predicting the change fixes that (R² improved from 0.64 to 0.91).
                  </p>
                )}
              </div>
            </Card>
            <ChartCard title="Feature importance" subtitle="Mean decrease in impurity from the trained ensemble (what drives the prediction)" height={Math.max(260, m.feature_importance.length * 24)}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={m.feature_importance} layout="vertical" margin={{ left: 8, right: 48 }} barCategoryGap={4}>
                  <CartesianGrid horizontal={false} />
                  <XAxis type="number" tickLine={false} axisLine={false} tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} />
                  <YAxis type="category" dataKey="feature" width={170} interval={0} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: 'var(--text-secondary)' }} />
                  <Tooltip content={<ChartTip digits={4} />} cursor={{ fill: 'var(--surface-3)', opacity: 0.5 }} />
                  <Bar dataKey="importance" name="Importance" radius={[0, 4, 4, 0]} maxBarSize={16}
                    label={{ position: 'right', fill: 'var(--text-muted)', fontSize: 10.5, formatter: (v: any) => `${(Number(v) * 100).toFixed(1)}%` }}>
                    {m.feature_importance.map((f) => <Cell key={f.feature} fill="var(--accent)" fillOpacity={0.35 + 0.65 * (f.importance / maxImp)} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-[1.5fr_1fr]">
            {m.kind === 'regression' ? (
              <ActualVsPredicted model={m.name} title="Actual vs predicted (held-out test period)" unit={UNIT[m.name]} height={320} />
            ) : (
              <Card><CardHeader title="Confusion matrix" subtitle="Next-hour congestion level on the test period" /><div className="px-5 pb-5"><Confusion m={m} /></div></Card>
            )}
            <Card>
              <CardHeader title="Next-hour forecast" subtitle={fc ? `From the latest observation (${fc.forecasts[0]?.based_on.slice(0, 16)}) → ${fc.forecasts[0]?.forecast_for.slice(0, 16)}` : ''}
                action={<Segmented size="sm" value={area === 'all' ? 'all' : area} onChange={(v) => setArea(v)} options={[{ value: 'all', label: 'All' }, ...['A01', 'A02', 'A03', 'A04', 'A05'].map((a) => ({ value: a, label: a }))]} />} />
              <div className="space-y-1.5 px-5 pb-4">
                {fc?.forecasts.filter((f: any) => f.model === m.name && (area === 'all' || f.area_id === area)).map((f: any) => {
                  const num = typeof f.predicted === 'number'
                  const delta = num ? f.predicted - f.current_value : 0
                  return (
                    <div key={f.area_id} className="flex items-center justify-between rounded-lg border border-line bg-surface-2 px-3 py-2">
                      <span className="flex items-center gap-2 text-[12.5px] font-medium text-ink"><span className="h-2 w-2 rounded-full" style={{ background: AREA_COLOR[f.area_id] }} />{f.area_name}</span>
                      <span className="flex items-center gap-3 text-[12px]">
                        <span className="text-ink-3">now {num ? fmt(f.current_value, 1) : f.current_value}</span>
                        <span className="tabular font-semibold text-ink">{num ? fmt(f.predicted, 1) : f.predicted} <span className="font-normal text-ink-3">{num ? f.unit : ''}</span></span>
                        {num && <span className={cn('tabular text-[11px]', delta > 0 ? 'text-serious' : 'text-good')}>{delta > 0 ? '▲' : '▼'}{fmt(Math.abs(delta), 1)}</span>}
                        {f.risk_category && <Badge><span className="h-1.5 w-1.5 rounded-full" style={{ background: aqiBand(f.predicted_aqi).color }} />AQI {f.predicted_aqi}</Badge>}
                      </span>
                    </div>
                  )
                })}
                <p className="pt-2 text-[11px] leading-relaxed text-ink-3">The models forecast one hour ahead (t+1), the horizon they were trained and evaluated for. Predictions use only information available at time t, so there is no future leakage.</p>
              </div>
            </Card>
          </div>
        </>
      )}
    </>
  )
}
