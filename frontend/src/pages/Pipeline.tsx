import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { ArrowRight, Boxes, Cpu, Database, HardDrive, Layers, Play, RefreshCw, Radio, ShieldCheck, Square, Table2, Workflow } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { toast } from 'sonner'
import { ChartTip, DataTable } from '@/components/charts'
import { Badge, Button, Card, CardHeader, ErrorState, PageHeader, Select, Skeleton, StatusDot } from '@/components/ui'
import { AREA_COLOR, AREA_NAME } from '@/context/AppContext'
import { api } from '@/lib/api'
import { aqiBand, cn, fmt } from '@/lib/utils'

const bytes = (b?: number) => (b == null ? '—' : b > 1e9 ? `${(b / 1e9).toFixed(1)} GB` : b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${(b / 1e3).toFixed(0)} KB`)

function FlowNode({ icon, title, sub, status, active }: { icon: ReactNode; title: string; sub: string; status?: string; active?: boolean }) {
  return (
    <div className={cn('relative flex min-w-[104px] flex-1 flex-col items-center gap-1.5 rounded-xl border bg-surface-2 px-2 py-3 text-center',
      status === 'DOWN' ? 'border-critical/50' : active ? 'border-accent/50' : 'border-line')}>
      <div className={cn('rounded-lg p-2', status === 'DOWN' ? 'bg-critical/10 text-critical' : 'bg-accent/10 text-accent')}>{icon}</div>
      <div className="text-[12.5px] font-semibold text-ink">{title}</div>
      <div className="text-[10.5px] leading-tight text-ink-3">{sub}</div>
      {status && <StatusDot status={status} />}
    </div>
  )
}
function FlowArrow({ live }: { live?: boolean }) {
  return (
    <div className="relative hidden w-5 shrink-0 items-center justify-center md:flex">
      <ArrowRight size={16} className="text-ink-3" />
      {live && <motion.span className="absolute h-1.5 w-1.5 rounded-full bg-accent" initial={{ x: -14, opacity: 0 }} animate={{ x: 14, opacity: [0, 1, 0] }} transition={{ duration: 1.1, repeat: Infinity }} />}
    </div>
  )
}

function Playback() {
  const qc = useQueryClient()
  const [start, setStart] = useState('2025-11-15T06:00')
  const [hours, setHours] = useState('12')
  const [speed, setSpeed] = useState('2')
  const { data: live } = useQuery({ queryKey: ['stream-live'], queryFn: () => api.get<any>('/stream/live'), refetchInterval: 2000 })
  const startM = useMutation({
    mutationFn: () => api.post('/replay/start', { start: start.replace('T', ' ') + ':00', hours: Number(hours), hour_seconds: Number(speed) }),
    onSuccess: () => { toast.success('Playback started: publishing to Kafka'); qc.invalidateQueries({ queryKey: ['stream-live'] }) },
    onError: (e: Error) => toast.error(e.message),
  })
  const stopM = useMutation({ mutationFn: () => api.post('/replay/stop'), onSuccess: () => toast('Stopping playback…') })
  const r = live?.replay ?? {}
  const running = r.status === 'running' || r.status === 'starting'
  const progress = r.hours ? (100 * (r.hours_sent ?? 0)) / r.hours : 0
  const latest = live?.latest ?? {}
  const sparkActive = live?.spark?.status === 'RUNNING'

  return (
    <Card>
      <CardHeader title="Historical playback (simulated real time)" icon={<Radio size={15} className="text-ink-3" />}
        subtitle="Re-publishes a window of the dataset to Kafka hour by hour. With the Spark streaming job running, each micro-batch lands in HDFS and updates this live view."
        action={<StatusDot status={running ? 'RUNNING' : (r.status ?? 'idle').toUpperCase()} />} />
      <div className="grid gap-4 px-5 pb-5 lg:grid-cols-[300px_1fr]">
        <div className="space-y-3">
          <label className="block text-[11px] text-ink-3">Simulated start
            <input type="datetime-local" min="2025-01-01T00:00" max="2025-12-31T23:00" step={3600} value={start} onChange={(e) => setStart(e.target.value)}
              className="mt-1 h-9 w-full rounded-lg border border-line bg-surface-2 px-2 text-[12.5px] text-ink outline-none focus:border-accent" />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <div className="text-[11px] text-ink-3">Duration<Select label="Duration" value={hours} onValueChange={setHours} className="mt-1 w-full"
              options={[['6', '6 hours'], ['12', '12 hours'], ['24', '24 hours'], ['48', '48 hours']].map(([v, l]) => ({ value: v, label: l }))} /></div>
            <div className="text-[11px] text-ink-3">Speed<Select label="Speed" value={speed} onValueChange={setSpeed} className="mt-1 w-full"
              options={[['5', '1 h / 5 s'], ['2', '1 h / 2 s'], ['1', '1 h / 1 s'], ['0.5', '1 h / 0.5 s']].map(([v, l]) => ({ value: v, label: l }))} /></div>
          </div>
          {running
            ? <Button variant="danger" className="w-full" onClick={() => stopM.mutate()}><Square size={14} />Stop playback</Button>
            : <Button variant="primary" className="w-full" onClick={() => startM.mutate()} disabled={startM.isPending}><Play size={14} />Start playback</Button>}
          <div className="rounded-lg border border-line bg-surface-2 p-3 text-[11.5px]">
            <div className="flex justify-between text-ink-3"><span>Simulated time</span><span className="tabular text-ink">{r.current_simulated_time ?? '—'}</span></div>
            <div className="mt-1 flex justify-between text-ink-3"><span>Hours sent</span><span className="tabular text-ink">{r.hours_sent ?? 0}/{r.hours ?? '—'}</span></div>
            <div className="mt-1 flex justify-between text-ink-3"><span>Messages → Kafka</span><span className="tabular text-ink">{fmt(r.stats?.total_sent ?? 0)}</span></div>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-3"><motion.div className="h-full bg-accent" animate={{ width: `${progress}%` }} /></div>
            {!sparkActive && <p className="mt-2 text-[11px] text-warning">Spark streaming job not detected as running. Start it with <code>scripts/start_streaming.sh</code> to see HDFS ingestion live.</p>}
          </div>
        </div>
        <div>
          <div className="mb-2 flex items-center justify-between text-[12px]">
            <span className="font-medium text-ink-2">Latest records processed by Spark Structured Streaming</span>
            <span className="text-ink-3">{live?.spark?.last_batch ? `batch #${live.spark.last_batch.batch_id} · ${live.spark.last_batch.input_rows} rows · ${live.spark.last_batch.duration_seconds}s` : 'no batches yet'}</span>
          </div>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
            {Object.keys(AREA_NAME).map((id) => {
              const t = latest.traffic?.[id], p = latest.pollution?.[id], w = latest.weather?.[id], e = latest.energy?.[id]
              return (
                <motion.div key={id + (t?.timestamp ?? '')} initial={{ opacity: 0.4, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }}
                  className="rounded-lg border border-line bg-surface-2 p-2.5 text-[11.5px]">
                  <div className="mb-1 flex items-center gap-1.5 font-semibold text-ink"><span className="h-2 w-2 rounded-full" style={{ background: AREA_COLOR[id] }} />{AREA_NAME[id]}</div>
                  <div className="tabular text-[10.5px] text-ink-3">{t?.timestamp ?? '—'}</div>
                  <div className="mt-1.5 space-y-0.5 text-ink-2">
                    <div className="flex justify-between"><span>Vehicles</span><b className="tabular text-ink">{t ? fmt(t.vehicle_count) : '—'}</b></div>
                    <div className="flex justify-between"><span>AQI</span><b className="tabular" style={{ color: p ? aqiBand(p.aqi).color : undefined }}>{p ? p.aqi : '—'}</b></div>
                    <div className="flex justify-between"><span>Temp</span><b className="tabular text-ink">{w ? `${fmt(w.temperature, 1)}°` : '—'}</b></div>
                    <div className="flex justify-between"><span>Energy</span><b className="tabular text-ink">{e ? fmt(e.energy_consumption, 1) : '—'}</b></div>
                  </div>
                </motion.div>
              )
            })}
          </div>
          <div className="mt-3 h-[150px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={(live?.recent_batches ?? []).map((b: any) => ({ ...b, id: `#${b.batch_id}`, quarantined: b.quarantined }))} margin={{ left: -10, right: 8, top: 6 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="id" tickLine={false} axisLine={false} minTickGap={12} />
                <YAxis tickLine={false} axisLine={false} width={50} />
                <Tooltip content={<ChartTip digits={0} unit="rows" />} cursor={{ fill: 'var(--surface-3)', opacity: 0.5 }} />
                <Bar dataKey="input_rows" name="Rows in micro-batch" fill="var(--accent)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="text-center text-[11px] text-ink-3">Rows per Spark micro-batch (last 30 batches)</div>
        </div>
      </div>
    </Card>
  )
}

export default function Pipeline() {
  const { data: s, isLoading, error, refetch, isFetching } = useQuery({ queryKey: ['pipeline'], queryFn: () => api.get<any>('/pipeline/status'), refetchInterval: 10000 })
  if (error) return <ErrorState error={error} />
  const k = s?.kafka, h = s?.hdfs, sp = s?.spark, hv = s?.hive, q = s?.data_quality
  const streaming = sp?.streaming?.status === 'RUNNING'

  return (
    <>
      <PageHeader icon={<Workflow size={20} />} title="Data Pipeline Monitoring"
        description="Live health and throughput of the Big Data stack. Every status below comes from a real request to the service (Kafka admin API, Spark master REST, HDFS NameNode JMX/WebHDFS, HiveServer2) made when the page loads."
        actions={<div className="flex items-center gap-2">{s && <Badge tone={s.overall === 'UP' ? 'good' : 'warning'}><ShieldCheck size={12} />All services {s.overall}</Badge>}
          <Button size="sm" onClick={() => refetch()}><RefreshCw size={13} className={isFetching ? 'animate-spin' : ''} />Re-check</Button></div>} />

      <Card className="p-4">
        <div className="flex flex-col items-stretch gap-2 md:flex-row md:items-center">
          <FlowNode icon={<Database size={18} />} title="CSV datasets" sub="4 × 43,800 hourly records" />
          <FlowArrow live />
          <FlowNode icon={<Boxes size={18} />} title="Python producers" sub="JSON, keyed by area_id" />
          <FlowArrow live />
          <FlowNode icon={<Radio size={18} />} title="Apache Kafka" sub={k ? `${k.topics.length} topics · ${fmt(k.total_messages)} msgs` : '…'} status={k?.status} />
          <FlowArrow live={streaming} />
          <FlowNode icon={<Cpu size={18} />} title="Spark Streaming" sub={sp ? `${fmt(sp.streaming.total_processed)} processed` : '…'} status={sp?.status} active={streaming} />
          <FlowArrow />
          <FlowNode icon={<HardDrive size={18} />} title="Hadoop HDFS" sub={h ? `${bytes(h.used_bytes)} · ${fmt(h.files_total)} files` : '…'} status={h?.status} />
          <FlowArrow />
          <FlowNode icon={<Table2 size={18} />} title="Apache Hive" sub={hv ? `${hv.tables?.length ?? 0} tables` : '…'} status={hv?.status} />
          <FlowArrow />
          <FlowNode icon={<Layers size={18} />} title="MLlib → API" sub="4 models · FastAPI" />
        </div>
      </Card>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="Apache Kafka" subtitle={k?.status === 'UP' ? `Broker ${k.controller_id} · ${k.bootstrap} · ${k.latency_ms} ms` : k?.error} icon={<Radio size={15} className="text-ink-3" />} action={k && <StatusDot status={k.status} />} />
          {isLoading ? <Skeleton className="mx-5 mb-5 h-40" /> : (
            <div className="px-5 pb-4">
              <DataTable rows={k?.topics ?? []} max={260} columns={[
                { key: 'topic', label: 'Topic', render: (r) => <span className="font-medium text-ink">{r.topic}</span> },
                { key: 'partitions', label: 'Partitions', digits: 0 },
                { key: 'messages', label: 'Messages', digits: 0 },
                { key: 'lag', label: 'Spark lag', digits: 0, render: (r) => <span className={r.lag > 0 ? 'text-warning' : 'text-good'}>{fmt(r.lag)}</span> },
                { key: 'partition_detail', label: 'Offsets per partition', render: (r) => <span className="tabular text-ink-3">{r.partition_detail.map((p: any) => `p${p.partition}:${p.end_offset}`).join('  ')}</span> },
              ]} />
              <p className="mt-2 text-[11px] text-ink-3">Lag = latest offset minus the offset Spark has committed in its checkpoint. Messages are keyed by area_id, so each area always maps to the same partition (ordering is preserved per area).</p>
            </div>
          )}
        </Card>
        <Card>
          <CardHeader title="Apache Spark" subtitle={sp?.status === 'UP' ? `${sp.master_url} · ${sp.workers} worker · ${sp.cores_used}/${sp.cores_total} cores · ${fmt(sp.memory_used_mb)}/${fmt(sp.memory_mb)} MB` : sp?.error}
            icon={<Cpu size={15} className="text-ink-3" />} action={sp && <StatusDot status={sp.status} />} />
          {sp && (
            <div className="space-y-3 px-5 pb-4">
              <div className="grid grid-cols-4 gap-2 text-center">
                {[['Streaming', sp.streaming.status], ['Processed', fmt(sp.streaming.total_processed)], ['Quarantined', fmt(sp.streaming.total_quarantined)], ['Invalid values', fmt(sp.streaming.invalid_values)]].map(([l, v]) => (
                  <div key={l} className="rounded-lg border border-line bg-surface-2 p-2"><div className="text-[10.5px] text-ink-3">{l}</div><div className="tabular text-[14px] font-semibold text-ink">{v}</div></div>
                ))}
              </div>
              <div className="text-[12px] font-medium text-ink-2">Applications</div>
              <div className="space-y-1">
                {[...sp.active_apps.map((a: any) => ({ ...a, live: true })), ...sp.completed_apps.slice().reverse().slice(0, 5)].map((a: any) => (
                  <div key={a.id} className="flex items-center justify-between rounded-md border border-line bg-surface-2 px-2.5 py-1.5 text-[11.5px]">
                    <span className="truncate text-ink">{a.name}</span>
                    <span className="flex shrink-0 items-center gap-2 text-ink-3">{a.duration_s}s <Badge tone={a.live ? 'good' : 'neutral'}>{a.live ? 'RUNNING' : a.state}</Badge></span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
        <Card>
          <CardHeader title="Hadoop HDFS" subtitle={h?.status === 'UP' ? `NameNode ${h.version} · ${h.live_datanodes} live DataNode · safe mode ${h.safe_mode ? 'ON' : 'off'}` : h?.error}
            icon={<HardDrive size={15} className="text-ink-3" />} action={h && <StatusDot status={h.status} />} />
          {h?.status === 'UP' && (
            <div className="space-y-3 px-5 pb-4">
              <div>
                <div className="mb-1 flex justify-between text-[11.5px] text-ink-3"><span>Capacity used</span><span className="tabular">{bytes(h.used_bytes)} of {bytes(h.capacity_bytes)}</span></div>
                <div className="h-2 overflow-hidden rounded-full bg-surface-3"><div className="h-full rounded-full bg-accent" style={{ width: `${Math.max(1, (100 * h.used_bytes) / h.capacity_bytes)}%` }} /></div>
              </div>
              <DataTable rows={h.directories} max={220} columns={[
                { key: 'path', label: 'Directory', render: (r) => <code className="text-ink">{r.path}</code> },
                { key: 'files', label: 'Files', digits: 0 }, { key: 'directories', label: 'Dirs', digits: 0 },
                { key: 'bytes', label: 'Size', render: (r) => bytes(r.bytes) },
              ]} />
              <div className="text-[11px] text-ink-3">Blocks {fmt(h.blocks_total)} · under-replicated {h.under_replicated_blocks} · month partitions e.g. <code>{h.example_partitions?.slice(0, 3).join(', ')}</code></div>
            </div>
          )}
        </Card>
        <Card>
          <CardHeader title="Apache Hive" subtitle={hv?.status === 'UP' ? `HiveServer2 ${hv.endpoint} · ${hv.engine} · ${hv.latency_ms} ms` : hv?.error}
            icon={<Table2 size={15} className="text-ink-3" />} action={hv && <StatusDot status={hv.status} />} />
          {hv?.status === 'UP' && (
            <div className="px-5 pb-4">
              <div className="flex flex-wrap gap-1.5">{hv.tables.map((t: string) => <Badge key={t}><Table2 size={11} />smartcity.{t}</Badge>)}</div>
              <p className="mt-3 text-[11.5px] text-ink-3">External tables over Parquet in HDFS; <b className="text-ink-2">traffic</b> has {hv.traffic_partitions} month partitions (partition pruning). Run live HiveQL from <a href="/reports" className="text-accent hover:underline">Reports → Hive SQL console</a>.</p>
              {q && (
                <>
                  <div className="mt-4 mb-1.5 text-[12px] font-medium text-ink-2">Data quality report (Spark cleaning job)</div>
                  <DataTable rows={q.domains} max={200} columns={[
                    { key: 'domain', label: 'Domain', render: (r) => <span className="capitalize text-ink">{r.domain}</span> },
                    { key: 'raw_records', label: 'Raw', digits: 0 }, { key: 'duplicates_removed', label: 'Duplicates', digits: 0 },
                    { key: 'missing', label: 'Missing repaired', render: (r) => fmt(Object.values(r.missing_values_repaired as Record<string, number>).reduce((a, b) => a + b, 0)) },
                    { key: 'clean_records', label: 'Clean', digits: 0 }, { key: 'completeness_pct', label: 'Complete %', digits: 1 },
                  ]} />
                  <p className="mt-2 text-[11px] text-ink-3">{fmt(q.quarantined_messages)} malformed Kafka messages quarantined · integrated rows {fmt(q.integrated_records)} · run {q.generated_at}</p>
                </>
              )}
            </div>
          )}
        </Card>
      </div>

      <div className="mt-4"><Playback /></div>
      {s && <p className="mt-3 text-right text-[11px] text-ink-3">Checked {new Date(s.checked_at).toLocaleTimeString()} · auto-refresh every 10 s</p>}
    </>
  )
}
