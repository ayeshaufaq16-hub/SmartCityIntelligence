/* Typed client for the FastAPI backend. Every number on screen comes through here. */

const BASE = import.meta.env.VITE_API_BASE ?? '/api'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { headers: { 'Content-Type': 'application/json' }, ...init })
  if (!res.ok) {
    let msg = res.statusText
    try {
      const body = await res.json()
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch { /* not json */ }
    throw new ApiError(res.status, msg)
  }
  return res.json() as Promise<T>
}

export const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '' && v !== 'all') p.set(k, String(v))
  })
  const s = p.toString()
  return s ? `?${s}` : ''
}

export const api = {
  get: <T,>(path: string, params: Record<string, string | number | boolean | undefined | null> = {}) =>
    request<T>(`${path}${qs(params)}`),
  post: <T,>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body: JSON.stringify(body ?? {}) }),
  put: <T,>(path: string, body?: unknown) => request<T>(path, { method: 'PUT', body: JSON.stringify(body ?? {}) }),
  url: (path: string, params: Record<string, string | number | boolean | undefined | null> = {}) => `${BASE}${path}${qs(params)}`,
}

/* ---------------- Types (mirror the FastAPI responses) ---------------- */
export interface Area { area_id: string; name: string; lat: number; lon: number; type: string }
export interface Meta {
  areas: Area[]; date_range: { start: string; end: string }; synthetic: boolean; disclaimer: string
  records: { integrated: number; per_domain: number; total_raw: number }; last_processed?: string
  metrics: Record<string, { label: string; unit: string; domain: string }>
}
export interface Kpi { value: number; latest: number; change_pct: number | null }
export interface AreaSnapshot {
  area_id: string; area_name: string; name: string; lat: number; lon: number; type: string
  avg_vehicles: number; avg_speed: number; avg_pm25: number; avg_aqi: number; avg_temperature: number
  total_energy: number; avg_risk: number; congested_pct: number
  avg_traffic_score: number; avg_pollution_score: number; avg_energy_score: number
  latest?: {
    vehicle_count: number; average_speed: number; congestion_level: string; pm25: number; aqi: number; air_quality: string
    temperature: number; energy_consumption: number; demand_level: string; risk_score: number; risk_level: string
  }
}
export interface Alert {
  id: string; source: 'threshold' | 'anomaly'; category: string; severity: 'critical' | 'warning' | 'info'
  metric: string; area_id: string; area_name: string; title: string; message: string; start: string; end: string
  timestamp: string; duration_hours: number; peak_value: number; expected?: number; score?: number
  status: 'open' | 'resolved'; resolved_at: string | null
}
export interface Overview {
  period: { start: string; end: string; hours: number; granularity: string }
  kpis: {
    monitored_areas: number; vehicle_count: Kpi; average_speed: Kpi; congested_hours_pct: number; pm25: Kpi; aqi: Kpi
    temperature: Kpi; energy_consumption: Kpi; risk_score: Kpi; latest_vehicle_volume: number; latest_aqi_category: string
  }
  trend: Record<string, number | string>[]
  areas: AreaSnapshot[]
  weather_now: { area_id: string; area_name: string; temperature: number; humidity: number; wind_speed: number; rainfall: number }[]
  recent_alerts: Alert[]
  latest_timestamp: string
}
export type Row = Record<string, number | string | null>
export interface DomainData {
  domain: string; granularity: string
  stats: Record<string, { mean: number; min: number; max: number; p95: number; total: number }>
  trend: Row[]; trend_by_area: Row[]; hourly_profile: Row[]; weekday_profile: Row[]; monthly: Row[]; by_area: Row[]
  congestion_distribution?: { level: string; hours: number }[]; heatmap?: Row[]; peak_hours?: number[]
  aqi_distribution?: { category: string; hours: number }[]; aqi_method?: string
  rain_hours?: number; temp_vs_energy?: Row[]; rain_vs_speed?: Row[]
  peak?: { area_name: string; timestamp: string; value: number }; demand_distribution?: { level: string; hours: number }[]
}
export interface MlModel {
  name: string; title: string; kind: 'regression' | 'classification'; algorithm: string; library: string; version: string
  target: string; horizon: string; unit: string; features: string[]; hyperparameters: Record<string, number>
  train_rows: number; test_rows: number; train_period: string[]; test_period: string[]; split: string
  target_transform?: string
  feature_importance: { feature: string; importance: number }[]
  metrics: Record<string, number>; baselines: Record<string, Record<string, number>>
  improvement_vs_best_baseline_pct?: number; trained_at: string; training_seconds: number
  confusion_matrix?: { actual: string; predicted: string; count: number }[]; classes?: string[]
  forecast: { area_id: string; area_name: string; based_on: string; forecast_for: string; current_value: number | string; predicted: number | string }[]
  model_path_hdfs: string
}
export interface ServiceStatus { service: string; status: 'UP' | 'DOWN' | 'DEGRADED'; latency_ms?: number; error?: string; [k: string]: unknown }
