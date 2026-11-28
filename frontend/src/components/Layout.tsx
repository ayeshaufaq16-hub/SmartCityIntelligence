import { useQuery } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import {
  Activity, BookOpen, Bot, BrainCircuit, CalendarRange, Car, ChevronsLeft, ChevronsRight, CloudSun, Database, FileBarChart,
  LayoutDashboard, Map as MapIcon, Menu, Moon, PlayCircle, Siren, Sun, Wind, X, Zap,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { AREA_COLOR, AREA_NAME, RANGE_LABELS, useApp, type RangePreset } from '@/context/AppContext'
import { api } from '@/lib/api'
import { cn } from '@/lib/utils'
import { DemoTour } from './DemoTour'
import { Button, Select, Tip } from './ui'

export const NAV: { section: string; items: { to: string; label: string; icon: ReactNode }[] }[] = [
  { section: 'Command', items: [
    { to: '/', label: 'Overview', icon: <LayoutDashboard size={17} /> },
    { to: '/map', label: 'City Intelligence Map', icon: <MapIcon size={17} /> },
  ] },
  { section: 'Urban domains', items: [
    { to: '/traffic', label: 'Traffic Intelligence', icon: <Car size={17} /> },
    { to: '/air-quality', label: 'Air Quality', icon: <Wind size={17} /> },
    { to: '/weather', label: 'Weather Analytics', icon: <CloudSun size={17} /> },
    { to: '/energy', label: 'Energy Analytics', icon: <Zap size={17} /> },
  ] },
  { section: 'Intelligence', items: [
    { to: '/predictions', label: 'Predictive Intelligence', icon: <BrainCircuit size={17} /> },
    { to: '/alerts', label: 'Anomalies & Alerts', icon: <Siren size={17} /> },
    { to: '/assistant', label: 'AI Assistant', icon: <Bot size={17} /> },
  ] },
  { section: 'Platform', items: [
    { to: '/pipeline', label: 'Data Pipeline', icon: <Database size={17} /> },
    { to: '/reports', label: 'Reports & Analytics', icon: <FileBarChart size={17} /> },
    { to: '/about', label: 'Methodology & About', icon: <BookOpen size={17} /> },
  ] },
]

function Logo({ collapsed }: { collapsed: boolean }) {
  return (
    <div className="flex items-center gap-2.5 px-1">
      <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden className="shrink-0">
        <rect width="32" height="32" rx="9" fill="var(--surface-3)" />
        <path d="M8 23V13l4-3v13M14 23V8l5 3v12M21 23v-8l4 2v6" fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" />
        <circle cx="24" cy="9" r="2.2" fill="var(--accent-2)" />
      </svg>
      {!collapsed && (
        <div className="leading-tight">
          <div className="text-[15px] font-semibold tracking-tight text-ink">SmartCity <span className="text-accent">IQ</span></div>
          <div className="text-[10.5px] text-ink-3">Lahore Urban Intelligence</div>
        </div>
      )}
    </div>
  )
}

function Sidebar({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  return (
    <nav className="flex h-full flex-col gap-4 overflow-y-auto px-3 py-4 scrollbar-thin" aria-label="Main">
      <Logo collapsed={collapsed} />
      <div className="flex flex-col gap-4">
        {NAV.map((g) => (
          <div key={g.section}>
            {!collapsed && <div className="mb-1 px-2.5 text-[10.5px] font-semibold tracking-wider text-ink-3 uppercase">{g.section}</div>}
            <div className="flex flex-col gap-0.5">
              {g.items.map((i) => {
                const link = (
                  <NavLink key={i.to} to={i.to} end={i.to === '/'} onClick={onNavigate} data-tour={`nav-${i.to}`}
                    className={({ isActive }) => cn('group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors',
                      collapsed && 'justify-center', isActive ? 'bg-accent/10 text-ink' : 'text-ink-3 hover:bg-surface-2 hover:text-ink')}>
                    {({ isActive }) => (<>
                      {isActive && <motion.span layoutId="nav-active" className="absolute top-1.5 bottom-1.5 left-0 w-[3px] rounded-full bg-accent" />}
                      <span className={cn(isActive ? 'text-accent' : 'text-ink-3 group-hover:text-ink-2')}>{i.icon}</span>
                      {!collapsed && i.label}
                    </>)}
                  </NavLink>
                )
                return collapsed ? <Tip key={i.to} content={i.label}>{link}</Tip> : link
              })}
            </div>
          </div>
        ))}
      </div>
      {!collapsed && (
        <div className="mt-auto rounded-xl border border-line bg-surface-2 p-3 text-[11px] leading-relaxed text-ink-3">
          <div className="mb-1 font-semibold text-ink-2">Synthetic data</div>
          All readings are simulated for 2025 and modelled on public Lahore patterns. They are not real sensor measurements.
        </div>
      )}
    </nav>
  )
}

function LiveIndicator() {
  const { data } = useQuery({
    queryKey: ['stream-live-mini'], queryFn: () => api.get<any>('/stream/live'), refetchInterval: 4000,
  })
  const running = data?.replay?.status === 'running'
  return (
    <NavLink to="/pipeline" className="hidden items-center gap-2 rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 text-[12px] md:flex hover:bg-surface-3">
      <span className={cn('h-2 w-2 rounded-full', running ? 'pulse-dot bg-good' : 'bg-ink-3')} />
      <span className="text-ink-2">{running ? `Streaming · ${data.replay.current_simulated_time?.slice(5, 16) ?? ''}` : 'Stream idle'}</span>
    </NavLink>
  )
}

function Filters() {
  const { area, setArea, preset, setPreset, custom, setCustom } = useApp()
  return (
    <div className="flex flex-wrap items-center gap-2" data-tour="filters">
      <Select label="Area" value={area} onValueChange={setArea} className="w-[150px]"
        options={[{ value: 'all', label: 'All areas' }, ...Object.entries(AREA_NAME).map(([v, l]) => ({ value: v, label: l, color: AREA_COLOR[v] }))]} />
      <Select label="Date range" value={preset} onValueChange={(v) => setPreset(v as RangePreset)} className="w-[150px]"
        options={Object.entries(RANGE_LABELS).map(([v, l]) => ({ value: v, label: l }))} />
      {preset === 'custom' && (
        <div className="flex items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-2 py-1">
          <CalendarRange size={14} className="text-ink-3" />
          <input type="date" min="2025-01-01" max="2025-12-31" value={custom.start} onChange={(e) => setCustom({ ...custom, start: e.target.value })}
            className="bg-transparent text-[12px] text-ink outline-none [color-scheme:inherit]" aria-label="Start date" />
          <span className="text-ink-3">–</span>
          <input type="date" min="2025-01-01" max="2025-12-31" value={custom.end} onChange={(e) => setCustom({ ...custom, end: e.target.value })}
            className="bg-transparent text-[12px] text-ink outline-none" aria-label="End date" />
        </div>
      )}
    </div>
  )
}

export function Layout() {
  const { theme, toggleTheme } = useApp()
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [tour, setTour] = useState(false)
  const loc = useLocation()

  return (
    <div className="app-bg flex h-full">
      <aside className={cn('hidden shrink-0 border-r border-line bg-surface-1/70 backdrop-blur transition-[width] duration-200 lg:block', collapsed ? 'w-[68px]' : 'w-[248px]')}>
        <Sidebar collapsed={collapsed} />
      </aside>
      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div className="fixed inset-0 z-40 bg-black/50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setMobileOpen(false)} />
            <motion.aside className="fixed inset-y-0 left-0 z-50 w-[260px] border-r border-line bg-surface-1 lg:hidden"
              initial={{ x: -280 }} animate={{ x: 0 }} exit={{ x: -280 }} transition={{ type: 'spring', damping: 30, stiffness: 300 }}>
              <button className="absolute top-4 right-3 text-ink-3" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18} /></button>
              <Sidebar collapsed={false} onNavigate={() => setMobileOpen(false)} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center gap-2 border-b border-line bg-[color-mix(in_srgb,var(--bg)_82%,transparent)] px-4 py-2.5 backdrop-blur md:px-6">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu size={18} /></Button>
          <Button variant="ghost" size="icon" className="hidden lg:inline-flex" onClick={() => setCollapsed((c) => !c)} aria-label="Collapse sidebar">
            {collapsed ? <ChevronsRight size={17} /> : <ChevronsLeft size={17} />}
          </Button>
          <Filters />
          <div className="ml-auto flex items-center gap-2">
            <LiveIndicator />
            <Button variant="secondary" size="sm" onClick={() => setTour(true)} data-tour="demo-btn"><PlayCircle size={15} className="text-accent" />Guided demo</Button>
            <Tip content={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>
              <Button variant="ghost" size="icon" onClick={toggleTheme} aria-label="Toggle theme">{theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}</Button>
            </Tip>
          </div>
        </header>
        <main className="min-w-0 flex-1 overflow-y-auto scrollbar-thin" id="main">
          <motion.div key={loc.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }}
            className="mx-auto max-w-[1520px] px-4 py-6 md:px-6">
            <Outlet />
          </motion.div>
          <footer className="mx-auto flex max-w-[1520px] flex-wrap items-center justify-between gap-2 px-6 pb-6 text-[11px] text-ink-3">
            <span>SmartCity IQ · Big Data Intelligence & Predictive Urban Analytics · Ayesha Ufaq & Rida Akram</span>
            <span className="flex items-center gap-1.5"><Activity size={12} />Kafka → Spark → HDFS → Hive → MLlib → FastAPI → React</span>
          </footer>
        </main>
      </div>
      <DemoTour open={tour} onClose={() => setTour(false)} />
    </div>
  )
}
