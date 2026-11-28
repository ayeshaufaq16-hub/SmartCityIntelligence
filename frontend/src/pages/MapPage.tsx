import { useQuery } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import { Car, Map as MapIcon, SlidersHorizontal, Thermometer, Wind, X, Zap } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartTip, HourBars, TrendChart } from '@/components/charts'
import { CityMap, layerValue, type MapLayer } from '@/components/CityMap'
import { Badge, Card, CardHeader, ErrorState, PageHeader, Segmented, SeverityBadge, Skeleton, Slider } from '@/components/ui'
import { AREA_COLOR, useApp } from '@/context/AppContext'
import { api, type AreaSnapshot } from '@/lib/api'
import { aqiBand, fmt, riskColor } from '@/lib/utils'

const LAYERS: { value: MapLayer; label: string; legend: { label: string; color: string }[] }[] = [
  { value: 'risk', label: 'City score', legend: [{ label: '<30 Low', color: 'var(--good)' }, { label: '30–50 Moderate', color: 'var(--warning)' }, { label: '50–70 High', color: 'var(--serious)' }, { label: '≥70 Critical', color: 'var(--critical)' }] },
  { value: 'traffic', label: 'Congestion', legend: [{ label: '<8% hours', color: 'var(--good)' }, { label: '8–18%', color: 'var(--warning)' }, { label: '18–30%', color: 'var(--serious)' }, { label: '≥30%', color: 'var(--critical)' }] },
  { value: 'aqi', label: 'Air quality', legend: [{ label: 'Moderate', color: '#c9b100' }, { label: 'Sensitive', color: '#fab219' }, { label: 'Unhealthy', color: '#ec835a' }, { label: 'Very unhealthy', color: '#d03b3b' }] },
  { value: 'energy', label: 'Energy demand', legend: [{ label: '<45% of peak', color: 'var(--good)' }, { label: '45–60%', color: 'var(--warning)' }, { label: '60–75%', color: 'var(--serious)' }, { label: '≥75%', color: 'var(--critical)' }] },
]

function AreaPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const { start, end } = useApp()
  const { data, isLoading } = useQuery({ queryKey: ['area', id, start, end], queryFn: () => api.get<any>(`/areas/${id}`, { start, end }) })
  return (
    <motion.div initial={{ x: 40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 40, opacity: 0 }}
      className="card absolute top-3 right-3 bottom-3 z-10 flex w-[min(380px,calc(100%-24px))] flex-col overflow-hidden">
      <div className="flex items-start justify-between border-b border-line px-4 py-3">
        <div>
          <div className="flex items-center gap-2 text-[15px] font-semibold text-ink"><span className="h-2.5 w-2.5 rounded-full" style={{ background: AREA_COLOR[id] }} />{data?.area_name ?? '…'}</div>
          <div className="text-[11.5px] text-ink-3">{data?.type} · approx. centroid {data && `${data.lat.toFixed(3)}, ${data.lon.toFixed(3)}`}</div>
        </div>
        <button onClick={onClose} className="text-ink-3 hover:text-ink" aria-label="Close panel"><X size={16} /></button>
      </div>
      {isLoading || !data ? <div className="p-4"><Skeleton className="h-64" /></div> : (
        <div className="scrollbar-thin flex-1 space-y-4 overflow-y-auto p-4">
          <div className="grid grid-cols-2 gap-2">
            {[
              { l: 'Vehicles (latest)', v: fmt(data.latest.vehicle_count), s: data.latest.congestion_level, i: <Car size={13} /> },
              { l: 'AQI (latest)', v: fmt(data.latest.aqi), s: data.latest.air_quality, i: <Wind size={13} />, c: aqiBand(data.latest.aqi).color },
              { l: 'Temperature', v: `${fmt(data.latest.temperature, 1)} °C`, s: `avg ${fmt(data.avg_temperature, 1)} °C`, i: <Thermometer size={13} /> },
              { l: 'Energy (latest)', v: `${fmt(data.latest.energy_consumption, 1)} MWh`, s: `${data.latest.demand_level} demand`, i: <Zap size={13} /> },
            ].map((x) => (
              <div key={x.l} className="rounded-lg border border-line bg-surface-2 p-2.5">
                <div className="flex items-center gap-1 text-[10.5px] text-ink-3">{x.i}{x.l}</div>
                <div className="tabular mt-0.5 text-[16px] font-semibold text-ink">{x.v}</div>
                <div className="truncate text-[11px]" style={{ color: x.c ?? 'var(--text-muted)' }}>{x.s}</div>
              </div>
            ))}
          </div>
          <div className="rounded-lg border border-line bg-surface-2 p-3">
            <div className="flex items-center justify-between text-[12px]"><span className="text-ink-3">Period City score</span>
              <span className="tabular font-semibold" style={{ color: riskColor(data.avg_risk) }}>{fmt(data.avg_risk, 1)} / 100</span></div>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface-3"><div className="h-full rounded-full" style={{ width: `${data.avg_risk}%`, background: riskColor(data.avg_risk) }} /></div>
            <div className="mt-2 grid grid-cols-3 text-center text-[11px] text-ink-3">
              <span>Traffic <b className="text-ink">{fmt(data.avg_traffic_score, 0)}</b></span>
              <span>Pollution <b className="text-ink">{fmt(data.avg_pollution_score, 0)}</b></span>
              <span>Energy <b className="text-ink">{fmt(data.avg_energy_score, 0)}</b></span>
            </div>
          </div>
          <div>
            <div className="mb-1 text-[12px] font-medium text-ink-2">Average hourly traffic profile</div>
            <div className="h-[130px]"><HourBars rows={data.hourly_profile} metric="vehicle_count" unit="veh/h" color={AREA_COLOR[id]} /></div>
          </div>
          <div>
            <div className="mb-1 text-[12px] font-medium text-ink-2">PM2.5 trend</div>
            <div className="h-[120px]"><TrendChart data={data.trend} series={[{ key: 'pm25', name: 'PM2.5', color: AREA_COLOR[id] }]} unit="µg/m³" /></div>
          </div>
          <div>
            <div className="mb-1.5 text-[12px] font-medium text-ink-2">Recent anomalies</div>
            {data.recent_anomalies.length === 0 ? <p className="text-[12px] text-ink-3">None detected.</p> :
              data.recent_anomalies.slice(0, 4).map((a: any) => (
                <div key={a.id} className="mb-1.5 flex items-center gap-2 text-[11.5px]"><SeverityBadge severity={a.severity} /><span className="truncate text-ink-2">{a.timestamp} · {a.metric} {fmt(a.observed, 1)}</span></div>
              ))}
          </div>
        </div>
      )}
    </motion.div>
  )
}

export default function MapPage() {
  const { start, end, area, setArea } = useApp()
  const [layer, setLayer] = useState<MapLayer>('risk')
  const [w, setW] = useState({ t: 35, p: 40, e: 25 })
  const { data: areas, error } = useQuery({ queryKey: ['areas', start, end], queryFn: () => api.get<AreaSnapshot[]>('/areas', { start, end }) })
  const { data: risk } = useQuery({
    queryKey: ['risk', w, start, end, area],
    queryFn: () => api.get<any>('/risk', { w_traffic: w.t / 100, w_pollution: w.p / 100, w_energy: w.e / 100, start, end }),
  })
  // Feed re-weighted scores into the map's "City score" layer
  const mapAreas = useMemo(() => areas?.map((a) => {
    const r = risk?.areas.find((x: any) => x.area_id === a.area_id)
    return r ? { ...a, avg_risk: r.score } : a
  }) ?? [], [areas, risk])
  const selected = area !== 'all' ? area : undefined
  if (error) return <ErrorState error={error} />
  const L = LAYERS.find((l) => l.value === layer)!

  return (
    <>
      <PageHeader icon={<MapIcon size={20} />} title="City Intelligence Map"
        description="Interactive map of the five monitored Lahore areas. Markers sit at approximate neighbourhood centroids, not real sensor locations. Selecting an area filters every page." />
      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card className="relative overflow-hidden p-0">
          <div className="absolute top-3 left-3 z-10 flex flex-col gap-2">
            <Segmented value={layer} onChange={setLayer} options={LAYERS.map((l) => ({ value: l.value, label: l.label }))} />
            <div className="card flex flex-col gap-1 p-2.5 text-[11px]">
              {L.legend.map((x) => <span key={x.label} className="flex items-center gap-1.5 text-ink-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: x.color }} />{x.label}</span>)}
            </div>
          </div>
          <div className="h-[640px]">
            {areas ? <CityMap areas={mapAreas} layer={layer} selected={selected} onSelect={(id) => setArea(id)} /> : <Skeleton className="h-full rounded-none" />}
          </div>
          <AnimatePresence>{selected && <AreaPanel key={selected} id={selected} onClose={() => setArea('all')} />}</AnimatePresence>
        </Card>

        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader title="City Condition score weights" subtitle="Project-defined indicator, recomputed live by the API" icon={<SlidersHorizontal size={15} className="text-ink-3" />} />
            <div className="space-y-4 px-5 pb-4">
              {([['t', 'Traffic congestion'], ['p', 'Air pollution'], ['e', 'Energy demand']] as const).map(([k, label]) => (
                <div key={k}>
                  <div className="mb-1.5 flex justify-between text-[12px]"><span className="text-ink-2">{label}</span><span className="tabular text-ink">{w[k]}%</span></div>
                  <Slider label={label} value={w[k]} onChange={(v) => setW({ ...w, [k]: v })} />
                </div>
              ))}
              {risk && <p className="text-[11px] text-ink-3">Normalised weights: traffic {risk.weights.traffic}, pollution {risk.weights.pollution}, energy {risk.weights.energy}. City average <b className="text-ink">{risk.city_score}</b> ({risk.city_level}).</p>}
            </div>
          </Card>
          <Card className="flex-1">
            <CardHeader title="Area ranking" subtitle={`By ${L.label.toLowerCase()} for the selected period`} />
            <div className="space-y-1.5 px-4 pb-4">
              {[...mapAreas].sort((a, b) => layerValue(b, layer).value - layerValue(a, layer).value).map((a) => {
                const v = layerValue(a, layer)
                return (
                  <button key={a.area_id} onClick={() => setArea(a.area_id)}
                    className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left transition-colors ${selected === a.area_id ? 'border-accent/50 bg-accent/10' : 'border-line bg-surface-2 hover:bg-surface-3'}`}>
                    <span className="flex items-center gap-2 text-[12.5px] font-medium text-ink"><span className="h-2 w-2 rounded-full" style={{ background: AREA_COLOR[a.area_id] }} />{a.area_name}</span>
                    <Badge><span className="h-1.5 w-1.5 rounded-full" style={{ background: v.color }} />{v.label} {v.sub}</Badge>
                  </button>
                )
              })}
            </div>
          </Card>
          {risk && (
            <Card>
              <CardHeader title="Score contribution by area" subtitle="Weighted component points" />
              <div className="h-[200px] px-2 pb-3">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={risk.areas} layout="vertical" margin={{ left: 4, right: 12 }} barCategoryGap={6}>
                    <XAxis type="number" hide /><YAxis type="category" dataKey="area_name" width={80} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: 'var(--text-secondary)' }} />
                    <Tooltip content={<ChartTip unit="pts" />} cursor={{ fill: 'var(--surface-3)', opacity: 0.5 }} />
                    <Bar dataKey="contrib_traffic" name="Traffic" stackId="s" fill="var(--series-1)" stroke="var(--surface-1)" strokeWidth={2} />
                    <Bar dataKey="contrib_pollution" name="Pollution" stackId="s" fill="var(--series-2)" stroke="var(--surface-1)" strokeWidth={2} />
                    <Bar dataKey="contrib_energy" name="Energy" stackId="s" fill="var(--series-3)" stroke="var(--surface-1)" strokeWidth={2} radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="flex gap-3 px-5 pb-3 text-[11px] text-ink-2">
                {[['Traffic', 'var(--series-1)'], ['Pollution', 'var(--series-2)'], ['Energy', 'var(--series-3)']].map(([l, c]) => <span key={l} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm" style={{ background: c }} />{l}</span>)}
              </div>
            </Card>
          )}
        </div>
      </div>
    </>
  )
}
