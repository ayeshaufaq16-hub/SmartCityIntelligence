import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, MapPin, RotateCcw, Settings2, Siren, Target } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { KpiCard } from '@/components/charts'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, PageHeader, Segmented, Select, SeverityBadge, Skeleton } from '@/components/ui'
import { AREA_COLOR, AREA_NAME, useApp } from '@/context/AppContext'
import { api, type Alert } from '@/lib/api'
import { fmt } from '@/lib/utils'

function Thresholds() {
  const qc = useQueryClient()
  const { data } = useQuery({ queryKey: ['thresholds'], queryFn: () => api.get<Record<string, number>>('/alerts/thresholds') })
  const [form, setForm] = useState<Record<string, number>>({})
  useEffect(() => { if (data) setForm(data) }, [data])
  const save = useMutation({
    mutationFn: () => api.put('/alerts/thresholds', form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['alerts'] }); toast.success('Thresholds saved, alerts re-evaluated') },
    onError: (e: Error) => toast.error(e.message),
  })
  const fields: [string, string][] = [['aqi_warning', 'AQI warning ≥'], ['aqi_critical', 'AQI critical ≥'], ['speed_warning', 'Speed warning ≤ (km/h)'],
    ['speed_critical', 'Speed critical ≤ (km/h)'], ['energy_pct_warning', 'Energy warning ≥ (% of p95)'], ['energy_pct_critical', 'Energy critical ≥ (% of p95)'],
    ['risk_critical', 'City score critical ≥'], ['window_days', 'Evaluation window (days)'], ['min_episode_hours', 'Min. episode length (h)']]
  return (
    <Card>
      <CardHeader title="Alert thresholds" subtitle="Configurable rules · evaluated over the latest window" icon={<Settings2 size={15} className="text-ink-3" />} />
      <div className="grid grid-cols-2 gap-2.5 px-5 pb-4">
        {fields.map(([k, l]) => (
          <label key={k} className="text-[11px] text-ink-3">{l}
            <input type="number" value={form[k] ?? ''} onChange={(e) => setForm({ ...form, [k]: Number(e.target.value) })}
              className="mt-1 h-8 w-full rounded-md border border-line bg-surface-2 px-2 text-[12.5px] text-ink outline-none focus:border-accent" />
          </label>
        ))}
        <Button variant="primary" size="sm" className="col-span-2 mt-1" onClick={() => save.mutate()} disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save & re-evaluate'}</Button>
      </div>
    </Card>
  )
}

export default function Alerts() {
  const { area, setArea } = useApp()
  const qc = useQueryClient()
  const [status, setStatus] = useState<'open' | 'resolved' | 'all'>('open')
  const [severity, setSeverity] = useState('all')
  const [category, setCategory] = useState('all')
  const [source, setSource] = useState('all')
  const params = { status, severity, category, source, area, limit: 300 }
  const { data, isLoading, error } = useQuery({ queryKey: ['alerts', params], queryFn: () => api.get<{ total: number; summary: Record<string, number>; items: Alert[] }>('/alerts', params) })
  const { data: ev } = useQuery({ queryKey: ['anomaly-eval'], queryFn: () => api.get<any>('/anomalies/evaluation') })
  const resolve = useMutation({
    mutationFn: ({ id, resolved }: { id: string; resolved: boolean }) => api.post(`/alerts/${encodeURIComponent(id)}/resolve`, { resolved }),
    onSuccess: (_, v) => { qc.invalidateQueries({ queryKey: ['alerts'] }); qc.invalidateQueries({ queryKey: ['overview'] }); toast.success(v.resolved ? 'Alert resolved' : 'Alert re-opened') },
  })
  if (error) return <ErrorState error={error} />

  return (
    <>
      <PageHeader icon={<Siren size={20} />} title="Anomalies & Alerts"
        description="Threshold alerts (grouped into multi-hour episodes) plus anomalies found by the Spark detector. The detector is scored against anomalies deliberately injected into the synthetic data." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <KpiCard label="Critical" value={data?.summary.critical} icon={<Siren size={16} />} accent="var(--critical)" loading={isLoading} hint="matching filters" />
        <KpiCard label="Warning" value={data?.summary.warning} icon={<Siren size={16} />} accent="var(--warning)" loading={isLoading} />
        <KpiCard label="Informational" value={data?.summary.info} icon={<Siren size={16} />} accent="var(--accent)" loading={isLoading} />
        <KpiCard label="Detector precision" value={ev ? ev.precision * 100 : undefined} digits={1} unit="%" icon={<Target size={16} />} hint={ev && `${ev.true_positives}/${ev.flagged_spikes} flagged were real`} />
        <KpiCard label="Detector recall" value={ev ? ev.recall * 100 : undefined} digits={1} unit="%" icon={<Target size={16} />} hint={ev && `${ev.true_positives}/${ev.injected_anomalies} injected found`} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_330px]">
        <Card className="flex flex-col">
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
            <Segmented value={status} onChange={setStatus} options={[{ value: 'open', label: 'Open' }, { value: 'resolved', label: 'Resolved' }, { value: 'all', label: 'All' }]} />
            <Select label="Severity" value={severity} onValueChange={setSeverity} className="w-[130px]" options={[{ value: 'all', label: 'All severities' }, { value: 'critical', label: 'Critical' }, { value: 'warning', label: 'Warning' }, { value: 'info', label: 'Info' }]} />
            <Select label="Category" value={category} onValueChange={setCategory} className="w-[140px]" options={[{ value: 'all', label: 'All categories' }, ...['traffic', 'pollution', 'energy', 'weather', 'risk'].map((c) => ({ value: c, label: c[0].toUpperCase() + c.slice(1) }))]} />
            <Select label="Source" value={source} onValueChange={setSource} className="w-[140px]" options={[{ value: 'all', label: 'All sources' }, { value: 'threshold', label: 'Threshold rules' }, { value: 'anomaly', label: 'Anomaly detector' }]} />
            <span className="ml-auto text-[12px] text-ink-3">{data ? `${fmt(data.total)} alerts` : ''}{area !== 'all' && ` · ${AREA_NAME[area]}`}</span>
          </div>
          <div className="scrollbar-thin max-h-[720px] divide-y divide-[var(--border)] overflow-y-auto">
            {isLoading && <div className="p-4"><Skeleton className="h-60" /></div>}
            {data && data.items.length === 0 && <EmptyState title="No alerts match these filters" message="Try another status, severity or area, or relax the thresholds." icon={<CheckCircle2 size={20} className="text-good" />} />}
            {data?.items.map((a) => (
              <div key={a.id} className="flex flex-wrap items-start gap-3 px-4 py-3 hover:bg-surface-2">
                <SeverityBadge severity={a.severity} />
                <div className="min-w-[240px] flex-1">
                  <div className="flex flex-wrap items-center gap-2 text-[13px] font-medium text-ink">{a.title}
                    <Badge>{a.source === 'anomaly' ? 'Anomaly detector' : 'Threshold rule'}</Badge>
                    {a.status === 'resolved' && <Badge tone="good"><CheckCircle2 size={11} />Resolved</Badge>}
                  </div>
                  <p className="mt-0.5 text-[12px] leading-relaxed text-ink-2">{a.message}</p>
                  <div className="mt-1 flex flex-wrap gap-3 text-[11px] text-ink-3">
                    <span className="flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-full" style={{ background: AREA_COLOR[a.area_id] }} />{a.area_name}</span>
                    <span>{a.start === a.end ? a.start : `${a.start} → ${a.end}`}</span>
                    {a.expected != null && <span>observed {fmt(a.peak_value, 1)} · expected ~{fmt(a.expected, 1)}</span>}
                  </div>
                </div>
                <div className="flex gap-1.5">
                  <Link to="/map" onClick={() => setArea(a.area_id)} className="inline-flex h-8 items-center gap-1 rounded-lg px-2.5 text-[12px] text-ink-3 hover:bg-surface-3 hover:text-ink"><MapPin size={13} />Location</Link>
                  {a.status === 'open'
                    ? <Button size="sm" onClick={() => resolve.mutate({ id: a.id, resolved: true })}><CheckCircle2 size={13} />Resolve</Button>
                    : <Button size="sm" variant="ghost" onClick={() => resolve.mutate({ id: a.id, resolved: false })}><RotateCcw size={13} />Re-open</Button>}
                </div>
              </div>
            ))}
          </div>
        </Card>
        <div className="flex flex-col gap-4">
          <Thresholds />
          {ev && (
            <Card>
              <CardHeader title="Anomaly detector evaluation" subtitle="Against injected ground truth" icon={<Target size={15} className="text-ink-3" />} />
              <div className="space-y-2 px-5 pb-4 text-[12px]">
                <p className="text-ink-3">{ev.method}; flag when score ≥ {ev.threshold}.</p>
                {Object.entries(ev.per_metric).map(([k, v]: any) => (
                  <div key={k}>
                    <div className="mb-1 flex justify-between text-ink-2"><span>{k.replace('_', ' ')}</span><span className="tabular">{v.detected}/{v.injected} detected</span></div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-surface-3"><div className="h-full rounded-full bg-accent" style={{ width: `${(100 * v.detected) / v.injected}%` }} /></div>
                  </div>
                ))}
                <div className="flex gap-2 pt-1"><Badge tone="accent">F1 {ev.f1}</Badge><Badge>{ev.total_anomalies_including_weather} total incl. weather</Badge></div>
              </div>
            </Card>
          )}
        </div>
      </div>
    </>
  )
}
