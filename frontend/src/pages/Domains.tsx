import { useQuery } from '@tanstack/react-query'
import { Car, CloudRain, CloudSun, Droplets, Gauge, Info, Thermometer, Wind, Zap } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AreaBars, AreaLines, ChartCard, ChartTip, DataTable, Heatmap, HourBars, KpiCard, StackedShare, TrendChart } from '@/components/charts'
import { ActualVsPredicted } from '@/components/Prediction'
import { Card, CardHeader, ErrorState, PageHeader, Segmented } from '@/components/ui'
import { useApp } from '@/context/AppContext'
import { api, type DomainData } from '@/lib/api'
import { AQI_BANDS, fmt, hourLabel } from '@/lib/utils'
import { CorrelationPanel } from './Correlation'

function useDomain(domain: string) {
  const { filters } = useApp()
  return useQuery({ queryKey: ['domain', domain, filters], queryFn: () => api.get<DomainData>(`/domain/${domain}`, filters) })
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function SimpleBars({ rows, x, y, unit, color = 'var(--series-1)', xFormat, colors }: {
  rows: any[]; x: string; y: string; unit?: string; color?: string; xFormat?: (v: any) => string; colors?: string[]
}) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -12 }} barCategoryGap="18%">
        <CartesianGrid vertical={false} />
        <XAxis dataKey={x} tickLine={false} axisLine={false} tickFormatter={xFormat} />
        <YAxis tickLine={false} axisLine={false} width={48} tickFormatter={(v) => fmt(v, v < 10 ? 1 : 0)} />
        <Tooltip content={<ChartTip unit={unit} labelFormatter={(l) => (xFormat ? xFormat(l) : String(l))} />} cursor={{ fill: 'var(--surface-3)', opacity: 0.5 }} />
        <Bar dataKey={y} name={y.replace(/_/g, ' ')} radius={[4, 4, 0, 0]} fill={color}>
          {colors && rows.map((_, i) => <Cell key={i} fill={colors[i % colors.length]} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

/* ============================== TRAFFIC ============================== */
export function TrafficPage() {
  const { data: d, isLoading, error } = useDomain('traffic')
  const [view, setView] = useState<'chart' | 'table'>('chart')
  if (error) return <ErrorState error={error} />
  const s = d?.stats
  const congested = d?.congestion_distribution
  const severePct = congested ? (100 * (congested[2].hours + congested[3].hours)) / congested.reduce((a, b) => a + b.hours, 0) : undefined
  return (
    <>
      <PageHeader icon={<Car size={20} />} title="Traffic Intelligence" description="Vehicle volume, speed and congestion from the traffic stream, with next-hour volume forecasts from a Spark MLlib Random Forest." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Avg vehicles / hour" value={s?.vehicle_count.mean} unit="veh/h" icon={<Car size={16} />} hint={s && `peak ${fmt(s.vehicle_count.max)}`} loading={isLoading} />
        <KpiCard label="Average speed" value={s?.average_speed.mean} digits={1} unit="km/h" icon={<Gauge size={16} />} hint={s && `slowest ${fmt(s.average_speed.min, 1)} km/h`} loading={isLoading} />
        <KpiCard label="High/Severe congestion" value={severePct} digits={1} unit="% of hours" icon={<Car size={16} />} loading={isLoading} />
        <KpiCard label="Peak hour" display={d?.peak_hours ? hourLabel(d.peak_hours[0]) : undefined} icon={<Info size={16} />} hint={d && `then ${d.peak_hours!.slice(1).map(hourLabel).join(', ')}`} loading={isLoading} />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <ChartCard title="Vehicle volume by area" subtitle={`Average vehicles/h · ${d?.granularity}`} height={300} loading={isLoading}
          action={<Segmented size="sm" value={view} onChange={setView} options={[{ value: 'chart', label: 'Chart' }, { value: 'table', label: 'Table' }]} />}>
          {d && (view === 'chart' ? <AreaLines rows={d.trend_by_area} metric="vehicle_count" unit="veh/h" digits={0} /> :
            <DataTable rows={d.by_area} columns={[{ key: 'area_name', label: 'Area' }, { key: 'vehicle_count', label: 'Avg vehicles/h' }, { key: 'average_speed', label: 'Avg speed km/h' }]} max={280} />)}
        </ChartCard>
        <Card>
          <CardHeader title="Congestion distribution" subtitle="Share of area-hours by congestion level" />
          <div className="px-5 pb-5">
            {congested && <StackedShare items={congested.map((c, i) => ({ label: c.level, value: c.hours, color: ['var(--good)', 'var(--warning)', 'var(--serious)', 'var(--critical)'][i] }))} />}
            <p className="mt-4 text-[11.5px] leading-relaxed text-ink-3">Levels come from speed: Low ≥ 45 km/h, Moderate 30–45, High 18–30, Severe &lt; 18. Speed follows a BPR-style volume–delay curve and drops further in rain.</p>
          </div>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <ChartCard title="Weekly congestion pattern" subtitle="Average vehicles/h by weekday and hour (Sunday is the weekend in this model)" height={250} loading={isLoading}>
          {d?.heatmap && <Heatmap rows={d.heatmap} valueKey="vehicle_count" unit="veh/h" />}
        </ChartCard>
        <ChartCard title="Hourly profile" subtitle="Average vehicles/h by hour of day · peaks highlighted" height={250} loading={isLoading}>
          {d && <HourBars rows={d.hourly_profile} metric="vehicle_count" unit="veh/h" highlight={d.peak_hours} />}
        </ChartCard>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <ActualVsPredicted model="traffic_volume" title="Traffic prediction: actual vs predicted" unit="veh/h" />
        <ChartCard title="Area comparison" subtitle="Average vehicles/h" height={280} loading={isLoading}>
          {d && <AreaBars rows={d.by_area} metric="vehicle_count" unit="veh/h" digits={0} />}
        </ChartCard>
      </div>
    </>
  )
}

/* ============================== AIR QUALITY ============================== */
export function AirQualityPage() {
  const { data: d, isLoading, error } = useDomain('pollution')
  const [metric, setMetric] = useState<'pm25' | 'pm10' | 'no2' | 'aqi'>('pm25')
  if (error) return <ErrorState error={error} />
  const s = d?.stats
  const units = { pm25: 'µg/m³', pm10: 'µg/m³', no2: 'µg/m³', aqi: '' }
  return (
    <>
      <PageHeader icon={<Wind size={20} />} title="Air Quality" description="PM2.5, PM10, NO₂ and AQI, including the winter smog season, the traffic–pollution relationship and next-hour PM2.5 forecasts." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Average PM2.5" value={s?.pm25.mean} digits={1} unit="µg/m³" icon={<Wind size={16} />} hint={s && `max ${fmt(s.pm25.max)} · WHO 24h guideline 15`} loading={isLoading} />
        <KpiCard label="Average PM10" value={s?.pm10.mean} digits={1} unit="µg/m³" icon={<Wind size={16} />} hint={s && `p95 ${fmt(s.pm10.p95)}`} loading={isLoading} />
        <KpiCard label="Average NO₂" value={s?.no2.mean} digits={1} unit="µg/m³" icon={<Car size={16} />} hint="traffic-related" loading={isLoading} />
        <KpiCard label="Average AQI" value={s?.aqi.mean} unit="" icon={<Info size={16} />} hint={s && `max ${fmt(s.aqi.max)}`} loading={isLoading} />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <ChartCard title="Pollutant trends by area" subtitle={`${metric.toUpperCase()} · ${d?.granularity}`} height={300} loading={isLoading}
          action={<Segmented size="sm" value={metric} onChange={setMetric} options={[{ value: 'pm25', label: 'PM2.5' }, { value: 'pm10', label: 'PM10' }, { value: 'no2', label: 'NO₂' }, { value: 'aqi', label: 'AQI' }]} />}>
          {d && (metric === 'pm25' ? <AreaLines rows={d.trend_by_area} metric="pm25" unit="µg/m³" /> :
            <TrendChart data={d.trend} series={[{ key: metric, name: metric.toUpperCase(), color: 'var(--series-2)' }]} unit={units[metric]} />)}
        </ChartCard>
        <Card>
          <CardHeader title="AQI category distribution" subtitle="Share of area-hours (US EPA categories)" />
          <div className="px-5 pb-4">
            {d?.aqi_distribution && <StackedShare items={d.aqi_distribution.map((c, i) => ({ label: c.category, value: c.hours, color: AQI_BANDS[i].color }))} />}
            <div className="mt-4 flex gap-2 rounded-lg border border-line bg-surface-2 p-3 text-[11.5px] leading-relaxed text-ink-3">
              <Info size={14} className="mt-0.5 shrink-0 text-accent" />{d?.aqi_method}
            </div>
          </div>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <ChartCard title="Monthly PM2.5" subtitle="Seasonal pattern: winter smog (Nov–Jan), monsoon washout (Jul–Aug)" height={250} loading={isLoading}>
          {d && <SimpleBars rows={d.monthly} x="month_num" y="pm25" unit="µg/m³" color="var(--series-2)" xFormat={(m) => MONTHS[Number(m) - 1]} />}
        </ChartCard>
        <ChartCard title="Hourly PM2.5 profile" subtitle="Night-time inversion traps particles, so PM2.5 peaks overnight" height={250} loading={isLoading}>
          {d && <HourBars rows={d.hourly_profile} metric="pm25" unit="µg/m³" color="var(--series-2)" />}
        </ChartCard>
      </div>
      <div className="mt-4"><CorrelationPanel defaultPair="vehicle_count|pm25" /></div>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <ActualVsPredicted model="air_quality" title="PM2.5 prediction: actual vs predicted" unit="µg/m³" />
        <ChartCard title="Pollution risk by area" subtitle="Average AQI for the period" height={280} loading={isLoading}>
          {d && <AreaBars rows={d.by_area} metric="aqi" digits={0} />}
        </ChartCard>
      </div>
    </>
  )
}

/* ============================== WEATHER ============================== */
export function WeatherPage() {
  const { data: d, isLoading, error } = useDomain('weather')
  const [metric, setMetric] = useState<'temperature' | 'humidity' | 'wind_speed' | 'rainfall'>('temperature')
  if (error) return <ErrorState error={error} />
  const s = d?.stats
  const units = { temperature: '°C', humidity: '%', wind_speed: 'm/s', rainfall: 'mm' }
  return (
    <>
      <PageHeader icon={<CloudSun size={20} />} title="Weather Analytics" description="Temperature, humidity, wind and rainfall, and how weather relates to traffic speed and energy demand." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Average temperature" value={s?.temperature.mean} digits={1} unit="°C" icon={<Thermometer size={16} />} hint={s && `${fmt(s.temperature.min, 1)} to ${fmt(s.temperature.max, 1)} °C`} loading={isLoading} />
        <KpiCard label="Average humidity" value={s?.humidity.mean} digits={0} unit="%" icon={<Droplets size={16} />} loading={isLoading} />
        <KpiCard label="Average wind speed" value={s?.wind_speed.mean} digits={1} unit="m/s" icon={<Wind size={16} />} hint={s && `max ${fmt(s.wind_speed.max, 1)}`} loading={isLoading} />
        <KpiCard label="Rainfall (all areas)" value={s?.rainfall.total} digits={0} unit="mm" icon={<CloudRain size={16} />} hint={d && `${fmt(d.rain_hours)} rainy area-hours`} loading={isLoading} />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <ChartCard title="Weather trend" subtitle={`${metric.replace('_', ' ')} · ${d?.granularity}`} height={300} loading={isLoading}
          action={<Segmented size="sm" value={metric} onChange={setMetric} options={[{ value: 'temperature', label: 'Temp' }, { value: 'humidity', label: 'Humidity' }, { value: 'wind_speed', label: 'Wind' }, { value: 'rainfall', label: 'Rain' }]} />}>
          {d && (metric === 'temperature' ? <AreaLines rows={d.trend_by_area} metric="temperature" unit="°C" /> :
            <TrendChart data={d.trend} series={[{ key: metric, name: metric, color: 'var(--series-3)' }]} unit={units[metric]} area={metric !== 'rainfall'} />)}
        </ChartCard>
        <ChartCard title="Monthly climate" subtitle="Average temperature by month" height={300} loading={isLoading}>
          {d && <SimpleBars rows={d.monthly} x="month_num" y="temperature" unit="°C" color="var(--series-3)" xFormat={(m) => MONTHS[Number(m) - 1]} />}
        </ChartCard>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <ChartCard title="Weather × traffic: rainfall vs average speed" subtitle="Heavier rain means slower traffic (Spark-joined weather + traffic)" height={250} loading={isLoading}>
          {d?.rain_vs_speed && <SimpleBars rows={d.rain_vs_speed} x="band" y="average_speed" unit="km/h" color="var(--series-1)" xFormat={(b) => (b === 'Dry' ? 'Dry' : `${b} mm`)} />}
        </ChartCard>
        <ChartCard title="Weather × energy: temperature vs consumption" subtitle="Air-conditioning load rises steeply above about 25 °C" height={250} loading={isLoading}>
          {d?.temp_vs_energy && <SimpleBars rows={d.temp_vs_energy} x="band" y="energy_consumption" unit="MWh" color="var(--series-4)" xFormat={(b) => `${b} °C`} />}
        </ChartCard>
      </div>
      <div className="mt-4"><CorrelationPanel defaultPair="wind_speed|pm25" /></div>
    </>
  )
}

/* ============================== ENERGY ============================== */
export function EnergyPage() {
  const { data: d, isLoading, error } = useDomain('energy')
  if (error) return <ErrorState error={error} />
  const s = d?.stats
  return (
    <>
      <PageHeader icon={<Zap size={20} />} title="Energy Analytics" description="Electricity consumption and demand patterns, peak periods and next-hour demand forecasts from a Spark MLlib Gradient-Boosted Tree model." />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Total consumption" value={s ? s.energy_consumption.total / 1000 : undefined} digits={1} unit="GWh" icon={<Zap size={16} />} loading={isLoading} />
        <KpiCard label="Average per area-hour" value={s?.energy_consumption.mean} digits={1} unit="MWh" icon={<Zap size={16} />} loading={isLoading} />
        <KpiCard label="Peak demand" value={d?.peak?.value} digits={1} unit="MWh" icon={<Zap size={16} />} hint={d?.peak && `${d.peak.area_name} · ${d.peak.timestamp}`} loading={isLoading} />
        <KpiCard label="Peak-demand hours" value={d?.demand_distribution?.[3].hours} unit="h" icon={<Info size={16} />} hint="top 5% city-wide" loading={isLoading} />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <ChartCard title="Consumption by area" subtitle={`MWh · ${d?.granularity} totals per area`} height={300} loading={isLoading}>
          {d && <AreaLines rows={d.trend_by_area} metric="energy_consumption" unit="MWh" digits={0} />}
        </ChartCard>
        <ChartCard title="Area comparison" subtitle="Total MWh in period" height={300} loading={isLoading}>
          {d && <AreaBars rows={d.by_area} metric="energy_consumption" unit="MWh" digits={0} />}
        </ChartCard>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <ChartCard title="Daily load curve" subtitle="Average MWh by hour of day" height={240} loading={isLoading}>
          {d && <HourBars rows={d.hourly_profile} metric="energy_consumption" unit="MWh" color="var(--series-3)" />}
        </ChartCard>
        <ChartCard title="Monthly consumption" subtitle="Summer cooling drives demand" height={240} loading={isLoading}>
          {d && <SimpleBars rows={d.monthly} x="month_num" y="energy_consumption" unit="MWh" color="var(--series-3)" xFormat={(m) => MONTHS[Number(m) - 1]} />}
        </ChartCard>
        <Card>
          <CardHeader title="Demand levels" subtitle="City-wide percentile bands" />
          <div className="px-5 pb-5">
            {d?.demand_distribution && <StackedShare items={d.demand_distribution.map((c, i) => ({ label: c.level, value: c.hours, color: ['var(--good)', 'var(--warning)', 'var(--serious)', 'var(--critical)'][i] }))} />}
            <p className="mt-4 text-[11.5px] text-ink-3">Low ≤ median, Medium ≤ 80th, High ≤ 95th percentile, Peak = top 5%.</p>
          </div>
        </Card>
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <ActualVsPredicted model="energy_demand" title="Energy forecast: actual vs predicted" unit="MWh" defaultArea="A03" />
        <CorrelationPanel defaultPair="temperature|energy_consumption" compact />
      </div>
    </>
  )
}
