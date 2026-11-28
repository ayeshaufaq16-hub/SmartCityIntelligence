import { useMutation, useQuery } from '@tanstack/react-query'
import { Download, FileBarChart, FileText, Loader2, Play, Table2, TerminalSquare } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartCard, ChartTip, DataTable } from '@/components/charts'
import { Badge, Button, Card, CardHeader, ErrorState, PageHeader, Segmented, Skeleton } from '@/components/ui'
import { RANGE_LABELS, useApp } from '@/context/AppContext'
import { api } from '@/lib/api'
import { fmt, shortDate } from '@/lib/utils'

const METRICS = [['vehicle_count', 'Vehicles'], ['average_speed', 'Speed'], ['pm25', 'PM2.5'], ['pm10', 'PM10'], ['no2', 'NO₂'], ['aqi', 'AQI'],
  ['temperature', 'Temp'], ['humidity', 'Humidity'], ['wind_speed', 'Wind'], ['rainfall', 'Rain'], ['energy_consumption', 'Energy'], ['risk_score', 'Score']]

function HiveConsole() {
  const { data: queries } = useQuery({ queryKey: ['hive-queries'], queryFn: () => api.get<{ id: string; title: string; sql: string }[]>('/hive/queries') })
  const [sql, setSql] = useState('SELECT area_name, ROUND(AVG(pm25),1) AS avg_pm25\nFROM pollution\nWHERE month = \'2025-11\'\nGROUP BY area_name\nORDER BY avg_pm25 DESC')
  const [active, setActive] = useState<string | null>(null)
  const run = useMutation({ mutationFn: (body: object) => api.post<any>('/hive/query', body) })
  return (
    <Card>
      <CardHeader title="Hive SQL console" icon={<TerminalSquare size={15} className="text-ink-3" />}
        subtitle="Runs live HiveQL on HiveServer2 against the external tables over Parquet in HDFS (read-only: SELECT / WITH / SHOW / DESCRIBE)" />
      <div className="grid gap-4 px-5 pb-5 lg:grid-cols-[260px_1fr]">
        <div className="scrollbar-thin max-h-[420px] space-y-1 overflow-y-auto">
          {queries?.map((q) => (
            <button key={q.id} onClick={() => { setSql(q.sql); setActive(q.id); run.mutate({ query_id: q.id }) }}
              className={`w-full rounded-lg border px-3 py-2 text-left text-[12px] transition-colors ${active === q.id ? 'border-accent/50 bg-accent/10 text-ink' : 'border-line bg-surface-2 text-ink-2 hover:bg-surface-3'}`}>
              <span className="mr-1.5 font-mono text-[10.5px] text-accent">{q.id}</span>{q.title}
            </button>
          ))}
        </div>
        <div className="min-w-0">
          <textarea value={sql} onChange={(e) => { setSql(e.target.value); setActive(null) }} spellCheck={false} rows={7}
            className="w-full resize-y rounded-lg border border-line bg-[var(--bg)] p-3 font-mono text-[12px] leading-relaxed text-ink outline-none focus:border-accent" aria-label="HiveQL query" />
          <div className="mt-2 flex items-center gap-3">
            <Button variant="primary" size="sm" onClick={() => run.mutate({ sql })} disabled={run.isPending}>
              {run.isPending ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}{run.isPending ? 'Running on Hive…' : 'Run query'}</Button>
            {run.data && <span className="text-[11.5px] text-ink-3">{run.data.row_count} rows · {run.data.elapsed_seconds}s · {run.data.engine}</span>}
            {run.isPending && <span className="text-[11.5px] text-ink-3">Aggregations launch a Tez job (a few seconds)</span>}
          </div>
          <div className="mt-3">
            {run.error && <div className="rounded-lg border border-critical/40 bg-critical/10 p-3 text-[12px] text-critical">{(run.error as Error).message}</div>}
            {run.data && (
              <DataTable max={300} rows={run.data.rows.map((r: any[]) => Object.fromEntries(r.map((v, i) => [run.data.columns[i], v])))}
                columns={run.data.columns.map((c: string) => ({ key: c, label: c, digits: 2 }))} />
            )}
          </div>
        </div>
      </div>
    </Card>
  )
}

export default function Reports() {
  const { filters, preset, area, meta } = useApp()
  const [metrics, setMetrics] = useState<string[]>(['vehicle_count', 'pm25', 'aqi', 'temperature', 'energy_consumption'])
  const [gran, setGran] = useState<'hour' | 'day' | 'week' | 'month'>('day')
  const { data, isLoading, error } = useQuery({ queryKey: ['report-summary', filters], queryFn: () => api.get<any>('/reports/summary', filters) })
  const toggle = (m: string) => setMetrics((x) => (x.includes(m) ? x.filter((y) => y !== m) : [...x, m]))
  if (error) return <ErrorState error={error} />
  const csvUrl = api.url('/reports/csv', { ...filters, metrics: metrics.join(','), granularity: gran })
  const pdfUrl = api.url('/reports/pdf', filters)

  return (
    <>
      <PageHeader icon={<FileBarChart size={20} />} title="Reports & Analytics"
        description="Choose a period, areas and metrics, then export CSV or generate a PDF report. The live Hive SQL console below queries the data warehouse directly." />
      <Card className="p-5">
        <div className="grid gap-5 lg:grid-cols-[1fr_auto]">
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-[12px] text-ink-3">
              Scope: <Badge tone="accent">{RANGE_LABELS[preset]}</Badge><Badge tone="accent">{area === 'all' ? 'All areas' : meta?.areas.find((a) => a.area_id === area)?.name}</Badge>
              <span>(change with the filters in the top bar)</span>
            </div>
            <div>
              <div className="mb-1.5 text-[12px] font-medium text-ink-2">Metrics for CSV export</div>
              <div className="flex flex-wrap gap-1.5">
                {METRICS.map(([k, l]) => (
                  <button key={k} onClick={() => toggle(k)} aria-pressed={metrics.includes(k)}
                    className={`rounded-md border px-2.5 py-1 text-[12px] transition-colors ${metrics.includes(k) ? 'border-accent/50 bg-accent/10 text-ink' : 'border-line bg-surface-2 text-ink-3 hover:text-ink'}`}>{l}</button>
                ))}
              </div>
            </div>
            <div className="flex items-center gap-2 text-[12px] text-ink-2">Granularity <Segmented size="sm" value={gran} onChange={setGran} options={[{ value: 'hour', label: 'Hourly' }, { value: 'day', label: 'Daily' }, { value: 'week', label: 'Weekly' }, { value: 'month', label: 'Monthly' }]} /></div>
          </div>
          <div className="flex flex-col justify-end gap-2">
            <a href={csvUrl} download><Button variant="secondary" className="w-full"><Download size={15} />Export CSV</Button></a>
            <a href={pdfUrl} download><Button variant="primary" className="w-full"><FileText size={15} />Generate PDF report</Button></a>
            {data && <span className="text-center text-[11px] text-ink-3">{fmt(data.records)} area-hours in scope</span>}
          </div>
        </div>
      </Card>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="Area comparison report" subtitle="Period summary per area" icon={<Table2 size={15} className="text-ink-3" />} />
          <div className="px-5 pb-4">{isLoading ? <Skeleton className="h-40" /> : <DataTable rows={data.by_area} columns={[
            { key: 'area_name', label: 'Area' }, { key: 'avg_vehicles', label: 'Veh/h' }, { key: 'avg_speed', label: 'km/h' }, { key: 'avg_pm25', label: 'PM2.5' },
            { key: 'max_aqi', label: 'Max AQI', digits: 0 }, { key: 'avg_temperature', label: '°C' }, { key: 'total_rainfall', label: 'Rain mm' },
            { key: 'total_energy', label: 'MWh', digits: 0 }, { key: 'avg_risk', label: 'Score' }]} />}</div>
        </Card>
        <ChartCard title="Weekly comparison" subtitle="Average PM2.5 per week (all selected areas)" height={250} loading={isLoading}>
          {data && (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.weekly} margin={{ left: -10, right: 8, top: 8 }}>
                <CartesianGrid vertical={false} /><XAxis dataKey="week" tickLine={false} axisLine={false} tickFormatter={shortDate} minTickGap={20} />
                <YAxis tickLine={false} axisLine={false} width={44} />
                <Tooltip content={<ChartTip unit="µg/m³" labelFormatter={(l) => `Week of ${shortDate(String(l))}`} />} cursor={{ fill: 'var(--surface-3)', opacity: 0.5 }} />
                <Bar dataKey="avg_pm25" name="PM2.5" fill="var(--series-2)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
      </div>
      <Card className="mt-4">
        <CardHeader title="Daily summary" subtitle="Most recent 62 days in scope" />
        <div className="px-5 pb-4">{data && <DataTable max={320} rows={[...data.daily].reverse()} columns={[
          { key: 'date', label: 'Date' }, { key: 'avg_vehicles', label: 'Veh/h' }, { key: 'avg_pm25', label: 'PM2.5' }, { key: 'max_aqi', label: 'Max AQI', digits: 0 },
          { key: 'avg_temperature', label: '°C' }, { key: 'rainfall', label: 'Rain mm' }, { key: 'total_energy', label: 'MWh', digits: 0 }]} />}</div>
      </Card>
      <div className="mt-4"><HiveConsole /></div>
    </>
  )
}
