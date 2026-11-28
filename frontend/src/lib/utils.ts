import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs))

export const fmt = (v: number | null | undefined, digits = 0) =>
  v == null || Number.isNaN(v) ? '—' : v.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits })

export const compact = (v: number | null | undefined) =>
  v == null ? '—' : Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 }).format(v)

export const pct = (v: number | null | undefined, digits = 1) => (v == null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(digits)}%`)

export const shortDate = (s: string) => {
  const d = new Date(s.replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return s
  return s.length > 10 && !s.endsWith('00:00')
    ? d.toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' })
}

export const hourLabel = (h: number) => `${String(h).padStart(2, '0')}:00`

export const AQI_BANDS = [
  { max: 50, label: 'Good', color: '#0ca30c' },
  { max: 100, label: 'Moderate', color: '#c9b100' },
  { max: 150, label: 'Unhealthy for Sensitive Groups', color: '#fab219' },
  { max: 200, label: 'Unhealthy', color: '#ec835a' },
  { max: 300, label: 'Very Unhealthy', color: '#d03b3b' },
  { max: 999, label: 'Hazardous', color: '#8b1e3f' },
]
export const aqiBand = (aqi: number) => AQI_BANDS.find((b) => aqi <= b.max) ?? AQI_BANDS[5]

export const riskColor = (score: number) =>
  score >= 70 ? 'var(--critical)' : score >= 50 ? 'var(--serious)' : score >= 30 ? 'var(--warning)' : 'var(--good)'
export const riskLevel = (score: number) => (score >= 70 ? 'Critical' : score >= 50 ? 'High' : score >= 30 ? 'Moderate' : 'Low')
