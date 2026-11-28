import { AnimatePresence, motion } from 'framer-motion'
import { ChevronLeft, ChevronRight, Pause, Play, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from './ui'

/* Guided presentation mode: walks through the platform in the order of the data flow,
   with a short talking point for each step. */
const STEPS = [
  { to: '/', title: '1 · City overview', text: 'SmartCity IQ integrates traffic, air pollution, weather and energy for five Lahore areas. Every KPI on this page comes from the FastAPI backend, which serves Spark-computed results. The data is synthetic (175,200 hourly records for 2025).' },
  { to: '/map', title: '2 · City Intelligence Map', text: 'Each marker is an area centroid. Switch layers to compare congestion, AQI, energy demand or the composite City Condition score. Clicking an area opens its detail panel and filters the rest of the dashboard to that area.' },
  { to: '/air-quality', title: '3 · Traffic and pollution relationship', text: 'Cross-domain intelligence: traffic drives NO2 (r ~ 0.95). Its link to PM2.5 is hidden by the season. Once Spark removes the shared seasonal and time-of-day pattern, traffic and PM2.5 correlate at r ~ +0.26, a confounding effect.' },
  { to: '/pipeline', title: '4 · Kafka streaming', text: 'Python producers publish every reading as JSON to four Kafka topics (3 partitions each, keyed by area). The topic offsets and the lag on this page come live from the Kafka broker. Use Historical Playback to stream a chosen day in simulated real time.' },
  { to: '/pipeline', title: '5 · Spark processing and HDFS storage', text: 'Spark Structured Streaming consumes the topics in micro-batches with explicit schemas, quarantines malformed messages and writes Parquet to HDFS (raw → processed → integrated → analytics). The HDFS figures come from the NameNode JMX API.' },
  { to: '/reports', title: '6 · Hive analytics', text: 'Hive external tables sit on the Parquet files in HDFS. The Hive SQL console sends live HiveQL to HiveServer2 (Tez engine), so joins, aggregations and correlations run inside Hive itself.' },
  { to: '/predictions', title: '7 · ML predictions (Spark MLlib)', text: 'Four Spark MLlib models (Random Forest, GBT and an RF classifier) were trained on a chronological split and compared with naive baselines. Actual vs predicted, feature importance and real test-set metrics are shown. Nothing here is hard-coded.' },
  { to: '/alerts', title: '8 · Anomalies and alerts', text: 'A statistical detector (hour-of-day z-score combined with a local spike test) was evaluated against anomalies deliberately injected into the data, giving real precision and recall. Threshold alerts are grouped into episodes and can be resolved.' },
  { to: '/assistant', title: '9 · AI assistant', text: 'The assistant answers in plain language using only the analytical functions and model outputs. It does not invent numbers, and every answer names its data source.' },
]

export function DemoTour({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [i, setI] = useState(0)
  const [playing, setPlaying] = useState(false)
  const nav = useNavigate()

  useEffect(() => { if (open) { setI(0); nav(STEPS[0].to) } }, [open]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (open) nav(STEPS[i].to) }, [i]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!open || !playing) return
    const t = setTimeout(() => (i < STEPS.length - 1 ? setI(i + 1) : setPlaying(false)), 12000)
    return () => clearTimeout(t)
  }, [open, playing, i])
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') setI((x) => Math.min(x + 1, STEPS.length - 1))
      if (e.key === 'ArrowLeft') setI((x) => Math.max(x - 1, 0))
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const s = STEPS[i]
  return (
    <AnimatePresence>
      {open && (
        <motion.div initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 24 }}
          className="fixed right-4 bottom-4 z-50 w-[min(440px,calc(100vw-2rem))] rounded-2xl border border-accent/40 bg-surface-1 p-4 shadow-2xl"
          role="dialog" aria-label="Guided demo">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-[11px] font-semibold tracking-wider text-accent uppercase">Guided demo · {i + 1}/{STEPS.length}</span>
            <button onClick={onClose} className="text-ink-3 hover:text-ink" aria-label="Close demo"><X size={16} /></button>
          </div>
          <AnimatePresence mode="wait">
            <motion.div key={i} initial={{ opacity: 0, x: 8 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -8 }} transition={{ duration: 0.18 }}>
              <h4 className="text-[15px] font-semibold text-ink">{s.title}</h4>
              <p className="mt-1.5 text-[12.5px] leading-relaxed text-ink-2">{s.text}</p>
            </motion.div>
          </AnimatePresence>
          <div className="mt-3 h-1 overflow-hidden rounded-full bg-surface-3">
            <motion.div className="h-full bg-accent" animate={{ width: `${((i + 1) / STEPS.length) * 100}%` }} />
          </div>
          <div className="mt-3 flex items-center justify-between">
            <Button size="sm" variant="ghost" onClick={() => setPlaying((p) => !p)}>{playing ? <Pause size={14} /> : <Play size={14} />}{playing ? 'Pause' : 'Auto-play'}</Button>
            <div className="flex gap-1.5">
              <Button size="sm" onClick={() => setI(Math.max(i - 1, 0))} disabled={i === 0}><ChevronLeft size={14} />Back</Button>
              {i < STEPS.length - 1
                ? <Button size="sm" variant="primary" onClick={() => setI(i + 1)}>Next<ChevronRight size={14} /></Button>
                : <Button size="sm" variant="primary" onClick={onClose}>Finish</Button>}
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
