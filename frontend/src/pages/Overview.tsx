import { useQuery } from '@tanstack/react-query'
import { Car, CloudSun, Droplets, Gauge as GaugeIcon, LayoutDashboard, MapPin, Siren, Thermometer, Wind, Zap } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AreaBars, ChartCard, Gauge, KpiCard, TrendChart } from '@/components/charts'
import { CityMap, type MapLayer } from '@/components/CityMap'
import { Badge, Card, CardHeader, ErrorState, PageHeader, Segmented, SeverityBadge, Skeleton } from '@/components/ui'
import { AREA_COLOR, useApp } from '@/context/AppContext'
import { api, type Overview as OverviewT } from '@/lib/api'
import { aqiBand, fmt, riskColor, riskLevel } from '@/lib/utils'

export default function Overview() {
  const { filters, setArea, area } = useApp()
  const [layer, setLayer] = useState<MapLayer>('risk')
  const [compare, setCompare] = useState<'avg_risk' | 'avg_aqi' | 'avg_vehicles' | 'total_energy'>('avg_risk')
  const { data, isLoading, error } = useQuery({ queryKey: ['overview', filters], queryFn: () => api.get<OverviewT>('/overview', filters) })
  if (error) return <ErrorState error={error} />
  const k = data?.kpis
  const unit = { avg_risk: '/100', avg_aqi: 'AQI', avg_vehicles: 'veh/h', total_energy: 'MWh' }[compare]

  return (
    <>
      <PageHeader icon={<LayoutDashboard size={20} />} title="City Overview"
        description="Unified view of simulated urban conditions across five Lahore areas. Every figure comes from the Spark-processed integrated dataset through the API."
        actions={data && <Badge tone="accent"><MapPin size={12} />Latest data: {data.latest_timestamp}</Badge>} />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
        <KpiCard label="Monitored areas" value={k?.monitored_areas} icon={<MapPin size={16} />} hint="Lahore neighbourhoods" loading={isLoading} />
        <KpiCard label="Vehicles · latest hour" value={k?.latest_vehicle_volume} unit="veh" icon={<Car size={16} />}
          hint={k && `avg ${fmt(k.vehicle_count.value)} /h per area`} loading={isLoading} />
        <KpiCard label="Congested hours" value={k?.congested_hours_pct} digits={1} unit="%" icon={<GaugeIcon size={16} />}
          hint={k && `avg speed ${fmt(k.average_speed.value, 1)} km/h`} loading={isLoading} />
        <KpiCard label="Average PM2.5" value={k?.pm25.value} digits={1} unit="µg/m³" change={k?.pm25.change_pct} invert icon={<Wind size={16} />}
          hint="vs previous period" loading={isLoading} />
        <KpiCard label="Avg temperature" value={k?.temperature.value} digits={1} unit="°C" change={k?.temperature.change_pct} neutral icon={<Thermometer size={16} />} loading={isLoading} />
        <KpiCard label="Total energy" value={k ? k.energy_consumption.value / 1000 : undefined} digits={1} unit="GWh" change={k?.energy_consumption.change_pct} invert icon={<Zap size={16} />} loading={isLoading} />
        <KpiCard label="City score" value={k?.risk_score.value} digits={1} unit="/100" change={k?.risk_score.change_pct} invert
          icon={<Siren size={16} />} hint={k && riskLevel(k.risk_score.value)} loading={isLoading} accent={k && riskColor(k.risk_score.value)} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[1.35fr_1fr]">
        <Card className="flex flex-col">
          <CardHeader title="City Intelligence Map" subtitle="Click an area to filter the whole dashboard"
            action={<Segmented size="sm" value={layer} onChange={setLayer} options={[
              { value: 'risk', label: 'Score' }, { value: 'traffic', label: 'Congestion' }, { value: 'aqi', label: 'AQI' }, { value: 'energy', label: 'Energy' }]} />} />
          <div className="h-[380px] px-3 pb-3">
            {data ? <CityMap areas={data.areas} layer={layer} selected={area} onSelect={(id) => setArea(area === id ? 'all' : id)} /> : <Skeleton className="h-full" />}
          </div>
        </Card>
        <div className="grid gap-4">
          <Card className="flex items-center gap-5 p-5">
            {data ? <Gauge value={k!.risk_score.value} label={riskLevel(k!.risk_score.value)} color={riskColor(k!.risk_score.value)} /> : <Skeleton className="h-[104px] w-[168px]" />}
            <div className="min-w-0 flex-1">
              <h3 className="text-[14px] font-semibold text-ink">City Condition score</h3>
              <p className="mt-1 text-[12px] leading-relaxed text-ink-3">A project-defined composite (not an official index): 35% traffic, 40% pollution, 25% energy, each scaled 0–100.</p>
              {data && (
                <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                  {(['avg_traffic_score', 'avg_pollution_score', 'avg_energy_score'] as const).map((key, i) => {
                    const v = data.areas.reduce((s, a) => s + a[key], 0) / data.areas.length
                    return (
                      <div key={key} className="rounded-lg border border-line bg-surface-2 p-2">
                        <div className="text-[10.5px] text-ink-3">{['Traffic', 'Pollution', 'Energy'][i]}</div>
                        <div className="tabular text-[15px] font-semibold text-ink">{fmt(v, 1)}</div>
                      </div>
                    )
                  })}
                </div>
              )}
              <Link to="/map" className="mt-2 inline-block text-[12px] font-medium text-accent hover:underline">Adjust weights →</Link>
            </div>
          </Card>
          <ChartCard title="Area comparison" subtitle="Period average · colour = area" height={196} loading={isLoading}
            action={<Segmented size="sm" value={compare} onChange={setCompare} options={[
              { value: 'avg_risk', label: 'Score' }, { value: 'avg_aqi', label: 'AQI' }, { value: 'avg_vehicles', label: 'Traffic' }, { value: 'total_energy', label: 'Energy' }]} />}>
            {data && <AreaBars rows={data.areas} metric={compare} unit={unit} digits={compare === 'total_energy' ? 0 : 1} />}
          </ChartCard>
        </div>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <ChartCard title="Traffic volume" subtitle={`Average vehicles/h per area · ${data?.period.granularity ?? ''}`} loading={isLoading} icon={<Car size={15} className="text-ink-3" />}>
          {data && <TrendChart data={data.trend} series={[{ key: 'vehicle_count', name: 'Vehicles/h', color: 'var(--series-1)' }]} unit="veh/h" digits={0} />}
        </ChartCard>
        <ChartCard title="Air pollution (PM2.5)" subtitle="Mean concentration across selected areas" loading={isLoading} icon={<Wind size={15} className="text-ink-3" />}>
          {data && <TrendChart data={data.trend} series={[{ key: 'pm25', name: 'PM2.5', color: 'var(--series-2)' }]} unit="µg/m³" />}
        </ChartCard>
        <ChartCard title="Energy consumption" subtitle="Total MWh across selected areas" loading={isLoading} icon={<Zap size={15} className="text-ink-3" />}>
          {data && <TrendChart data={data.trend} series={[{ key: 'energy_consumption', name: 'Energy', color: 'var(--series-3)' }]} unit="MWh" digits={0} />}
        </ChartCard>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[1fr_1.2fr]">
        <Card>
          <CardHeader title="Weather now" subtitle={data ? `Readings at ${data.latest_timestamp}` : ''} icon={<CloudSun size={15} className="text-ink-3" />} />
          <div className="grid gap-2 px-5 pb-4 sm:grid-cols-2">
            {data?.weather_now.map((w) => (
              <div key={w.area_id} className="flex items-center justify-between rounded-lg border border-line bg-surface-2 px-3 py-2">
                <span className="flex items-center gap-2 text-[12.5px] font-medium text-ink"><span className="h-2 w-2 rounded-full" style={{ background: AREA_COLOR[w.area_id] }} />{w.area_name}</span>
                <span className="tabular flex items-center gap-3 text-[12px] text-ink-2">
                  <span className="flex items-center gap-1"><Thermometer size={12} />{fmt(w.temperature, 1)}°</span>
                  <span className="flex items-center gap-1"><Droplets size={12} />{fmt(w.humidity)}%</span>
                  <span className="flex items-center gap-1"><Wind size={12} />{fmt(w.wind_speed, 1)}</span>
                </span>
              </div>
            )) ?? <Skeleton className="h-32 sm:col-span-2" />}
            {data && (
              <div className="rounded-lg border border-line bg-surface-2 px-3 py-2 text-[12px] text-ink-2">
                Air quality now: <span className="font-semibold" style={{ color: aqiBand(k!.aqi.latest).color }}>{k!.latest_aqi_category}</span> (AQI {fmt(k!.aqi.latest)})
              </div>
            )}
          </div>
        </Card>
        <Card>
          <CardHeader title="Recent open alerts" subtitle="Threshold episodes and detected anomalies" icon={<Siren size={15} className="text-ink-3" />}
            action={<Link to="/alerts" className="text-[12px] font-medium text-accent hover:underline">View all →</Link>} />
          <div className="divide-y divide-[var(--border)] px-5 pb-3">
            {data?.recent_alerts.map((a) => (
              <div key={a.id} className="flex items-start gap-3 py-2.5">
                <SeverityBadge severity={a.severity} />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[12.5px] font-medium text-ink">{a.title}</div>
                  <div className="truncate text-[11.5px] text-ink-3">{a.message}</div>
                </div>
                <span className="tabular shrink-0 text-[11px] text-ink-3">{a.timestamp.slice(5)}</span>
              </div>
            )) ?? <Skeleton className="my-2 h-40" />}
          </div>
        </Card>
      </div>
    </>
  )
}
