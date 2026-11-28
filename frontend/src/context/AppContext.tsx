import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, type Meta } from '@/lib/api'

/* Global filters shared by every page: area + date range (relative to the dataset's last timestamp). */

export type RangePreset = '24h' | '7d' | '30d' | '90d' | 'q4' | 'year' | 'custom'
export const RANGE_LABELS: Record<RangePreset, string> = {
  '24h': 'Last 24 hours', '7d': 'Last 7 days', '30d': 'Last 30 days', '90d': 'Last 90 days',
  q4: 'Q4 2025', year: 'Full year 2025', custom: 'Custom range',
}

/* Colour follows the area (entity), never its rank: fixed slot per area id. */
export const AREA_COLOR: Record<string, string> = {
  A01: 'var(--series-1)', A02: 'var(--series-2)', A03: 'var(--series-3)', A04: 'var(--series-4)', A05: 'var(--series-5)',
}
export const AREA_NAME: Record<string, string> = {
  A01: 'Gulberg', A02: 'Johar Town', A03: 'DHA', A04: 'Model Town', A05: 'Wapda Town',
}

interface Ctx {
  theme: 'dark' | 'light'
  toggleTheme: () => void
  area: string
  setArea: (a: string) => void
  preset: RangePreset
  setPreset: (p: RangePreset) => void
  custom: { start: string; end: string }
  setCustom: (c: { start: string; end: string }) => void
  start?: string
  end?: string
  meta?: Meta
  metaError?: Error | null
  filters: { area?: string; start?: string; end?: string }
}

const AppContext = createContext<Ctx | null>(null)

const iso = (d: Date) => d.toISOString().slice(0, 10)

export function AppProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<'dark' | 'light'>(() => (localStorage.getItem('sciq-theme') as 'dark' | 'light') ?? 'dark')
  const [area, setArea] = useState('all')
  const [preset, setPreset] = useState<RangePreset>('30d')
  const [custom, setCustom] = useState({ start: '2025-12-01', end: '2025-12-31' })
  const { data: meta, error: metaError } = useQuery({ queryKey: ['meta'], queryFn: () => api.get<Meta>('/meta'), staleTime: 60_000 })

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('sciq-theme', theme)
  }, [theme])

  const { start, end } = useMemo(() => {
    const last = meta ? new Date(meta.date_range.end.replace(' ', 'T') + ':00Z') : new Date('2025-12-31T23:00:00Z')
    const endDate = iso(last)
    const back = (days: number) => iso(new Date(last.getTime() - (days - 1) * 86400_000))
    switch (preset) {
      case '24h': return { start: endDate, end: endDate }
      case '7d': return { start: back(7), end: endDate }
      case '30d': return { start: back(30), end: endDate }
      case '90d': return { start: back(90), end: endDate }
      case 'q4': return { start: '2025-10-01', end: '2025-12-31' }
      case 'year': return { start: undefined, end: undefined }
      case 'custom': return custom
    }
  }, [preset, custom, meta])

  const value: Ctx = {
    theme, toggleTheme: () => setTheme((t) => (t === 'dark' ? 'light' : 'dark')),
    area, setArea, preset, setPreset, custom, setCustom, start, end, meta, metaError: metaError as Error | null,
    filters: { area: area === 'all' ? undefined : area, start, end },
  }
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useApp() {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp must be used inside AppProvider')
  return ctx
}
