import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, BookOpen, Boxes, BrainCircuit, Cpu, Database, GraduationCap, HardDrive, Layers, Radio, Server, Table2, Users } from 'lucide-react'
import type { ReactNode } from 'react'
import { Badge, Card, CardHeader, PageHeader } from '@/components/ui'
import { api, type MlModel } from '@/lib/api'
import { fmt } from '@/lib/utils'

const STACK: { icon: ReactNode; name: string; role: string; detail: string }[] = [
  { icon: <Boxes size={16} />, name: 'Python 3.12 · Pandas · NumPy', role: 'Data generation & ingestion', detail: 'Synthetic, cross-correlated datasets; Kafka producers (kafka-python).' },
  { icon: <Radio size={16} />, name: 'Apache Kafka 3.9 (KRaft)', role: 'Event streaming', detail: '4 topics × 3 partitions, messages keyed by area_id, acks=all.' },
  { icon: <Cpu size={16} />, name: 'Spark 3.5 Structured Streaming', role: 'Stream processing', detail: 'Kafka source, explicit JSON schemas, quarantine, HDFS checkpoints, 10 s micro-batches.' },
  { icon: <Layers size={16} />, name: 'Spark SQL', role: 'Cleaning, joins, aggregation', detail: 'De-duplication, interpolation, 4-way join, window functions, correlations.' },
  { icon: <HardDrive size={16} />, name: 'Hadoop HDFS 3.4', role: 'Distributed storage', detail: 'NameNode + DataNode; Parquet (Snappy) partitioned by month.' },
  { icon: <Table2 size={16} />, name: 'Apache Hive 4.0', role: 'SQL data warehouse', detail: 'External tables over HDFS Parquet; HiveServer2 + Tez; metastore.' },
  { icon: <BrainCircuit size={16} />, name: 'Spark MLlib', role: 'Machine learning', detail: 'Random Forest, GBT and RF classifier pipelines; chronological evaluation.' },
  { icon: <Server size={16} />, name: 'FastAPI · Pydantic', role: 'REST API', detail: 'Analytics, predictions, alerts, live service health, Hive console, reports.' },
  { icon: <Database size={16} />, name: 'React · TypeScript · Vite', role: 'Dashboard', detail: 'Tailwind, Radix/shadcn-style UI, Recharts, MapLibre GL, Framer Motion.' },
]

export default function About() {
  const { data: meta } = useQuery({ queryKey: ['meta'], queryFn: () => api.get<any>('/meta') })
  const { data: ml } = useQuery({ queryKey: ['ml-models'], queryFn: () => api.get<{ models: MlModel[] }>('/ml/models') })
  return (
    <>
      <PageHeader icon={<BookOpen size={20} />} title="Methodology & About" description="Objective, architecture, data, methods and limitations of SmartCity IQ." />
      <div className="grid gap-4 xl:grid-cols-[1.3fr_1fr]">
        <Card className="p-6">
          <div className="text-[11px] font-semibold tracking-wider text-accent uppercase">Smart City Big Data Intelligence & Predictive Urban Analytics Platform</div>
          <h2 className="mt-1 text-[24px] font-semibold tracking-tight text-ink">SmartCity IQ: Lahore, Pakistan</h2>
          <p className="mt-3 text-[13.5px] leading-relaxed text-ink-2">
            SmartCity IQ is an integrated Big Data platform that streams, processes, stores, analyses and predicts urban conditions by combining
            <b className="text-ink"> traffic, air pollution, weather and electricity consumption</b> data for five Lahore areas. It shows how the four
            domains interact (cross-domain intelligence), detects unusual conditions, forecasts the next hour and presents everything in an
            interactive operations dashboard.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Badge tone="accent"><Users size={12} />Ayesha Ufaq</Badge><Badge tone="accent"><Users size={12} />Rida Akram</Badge>
            <Badge><GraduationCap size={12} />Big Data Analytics project</Badge>
          </div>
        </Card>
        <Card className="border-warning/40 p-6">
          <div className="flex items-center gap-2 text-[14px] font-semibold text-warning"><AlertTriangle size={16} />Synthetic data disclaimer</div>
          <p className="mt-2 text-[13px] leading-relaxed text-ink-2">{meta?.disclaimer ?? 'All data is synthetic.'}</p>
          <p className="mt-2 text-[12.5px] leading-relaxed text-ink-3">
            The generator models published patterns: Lahore's monthly climate normals, July–August monsoon, the November–January smog season,
            morning and evening rush hours, the Friday-prayer dip, Sunday weekends and air-conditioning load. The streaming is a <b className="text-ink-2">replay</b> of
            historical records, not live city sensors. Models show the engineering pipeline; they make no claim about predicting real Lahore conditions.
          </p>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader title="System architecture" subtitle="Each technology has one clear responsibility" />
        <div className="px-5 pb-5">
          <svg viewBox="0 0 1100 170" className="h-auto w-full" role="img" aria-label="Architecture: CSV to producers to Kafka to Spark Streaming to HDFS to Hive and Spark MLlib to FastAPI to React">
            {[
              ['CSV datasets', '175,200 records'], ['Python producers', 'JSON · keyed'], ['Apache Kafka', '4 topics × 3 part.'], ['Spark Streaming', 'parse · validate'],
              ['HDFS (Parquet)', 'raw→processed→int.'], ['Hive + Spark SQL', 'warehouse · joins'], ['Spark MLlib', '4 models'], ['FastAPI', 'REST API'], ['React dashboard', '12 pages'],
            ].map(([t, s], i) => {
              const x = 8 + i * 121
              return (
                <g key={t}>
                  <rect x={x} y={50} width={106} height={70} rx={10} fill="var(--surface-2)" stroke="var(--border-strong)" />
                  <text x={x + 53} y={80} textAnchor="middle" fontSize={12} fontWeight={600} fill="var(--text-primary)">{t}</text>
                  <text x={x + 53} y={99} textAnchor="middle" fontSize={10} fill="var(--text-muted)">{s}</text>
                  {i < 8 && <path d={`M ${x + 108} 85 L ${x + 119} 85`} stroke="var(--accent)" strokeWidth={2} markerEnd="url(#arr)" />}
                </g>
              )
            })}
            <defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 L10 5 L0 10z" fill="var(--accent)" /></marker></defs>
            <text x={8} y={30} fontSize={11} fill="var(--text-muted)">INGEST</text><text x={250} y={30} fontSize={11} fill="var(--text-muted)">STREAM</text>
            <text x={492} y={30} fontSize={11} fill="var(--text-muted)">STORE &amp; QUERY</text><text x={734} y={30} fontSize={11} fill="var(--text-muted)">LEARN</text>
            <text x={855} y={30} fontSize={11} fill="var(--text-muted)">SERVE &amp; VISUALISE</text>
            <text x={550} y={155} textAnchor="middle" fontSize={11} fill="var(--text-muted)">All services run as Docker containers on one machine (single-node demo cluster)</text>
          </svg>
        </div>
      </Card>

      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {STACK.map((s) => (
          <Card key={s.name} className="p-4">
            <div className="flex items-center gap-2"><span className="rounded-lg bg-accent/10 p-1.5 text-accent">{s.icon}</span><span className="text-[13px] font-semibold text-ink">{s.name}</span></div>
            <div className="mt-2 text-[11px] font-medium tracking-wide text-accent uppercase">{s.role}</div>
            <p className="mt-1 text-[12px] leading-relaxed text-ink-3">{s.detail}</p>
          </Card>
        ))}
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="Datasets" subtitle="Hourly, 1 Jan – 31 Dec 2025, 5 areas, 43,800 records each" />
          <div className="px-5 pb-5 text-[12.5px]">
            <table className="w-full">
              <thead><tr className="text-left text-[11px] text-ink-3"><th className="py-1.5 font-medium">Dataset</th><th className="font-medium">Fields</th></tr></thead>
              <tbody className="text-ink-2">
                {[['Traffic', 'vehicle_count, average_speed, congestion_level'], ['Pollution', 'pm25, pm10, no2, aqi, air_quality'],
                  ['Weather', 'temperature, humidity, wind_speed, rainfall'], ['Energy', 'energy_consumption, demand_level']].map(([d, f]) => (
                  <tr key={d} className="border-t border-line"><td className="py-2 font-medium text-ink">{d}</td><td className="font-mono text-[11.5px]">area_id, area_name, timestamp, {f}</td></tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 text-[12px] leading-relaxed text-ink-3">The generator injects 45 known anomalies and about 200 missing values (0.05%) so that cleaning and anomaly detection can be measured honestly.
              The AQI uses US EPA 2024 PM2.5 breakpoints applied to hourly values (simplification: the official method uses 24-hour averages).</p>
          </div>
        </Card>
        <Card>
          <CardHeader title="Machine learning methodology" subtitle="Spark MLlib · chronological evaluation" />
          <div className="space-y-2 px-5 pb-5 text-[12.5px] leading-relaxed text-ink-2">
            <p><b className="text-ink">Features</b> use only information available at time t: lags (t−1, t−2), the same hour yesterday and last week, 3-hour rolling means, current weather and calendar features. The <b className="text-ink">label</b> is the value at t+1.</p>
            <p><b className="text-ink">Split</b>: train 8 Jan – 19 Oct 2025, test 20 Oct – 31 Dec 2025. There is no random shuffling, so no future data leaks into training.</p>
            <p><b className="text-ink">Baselines</b>: persistence (next = now) and seasonal-naive (same hour yesterday). A model is only useful if it beats them.</p>
            <div className="mt-2 space-y-1">
              {ml?.models.map((m) => (
                <div key={m.name} className="flex items-center justify-between rounded-md border border-line bg-surface-2 px-3 py-1.5 text-[12px]">
                  <span className="text-ink">{m.title} <span className="text-ink-3">· {m.algorithm}</span></span>
                  <span className="tabular text-ink-2">{m.kind === 'regression' ? `R² ${fmt(m.metrics.r2, 3)} · MAE ${fmt(m.metrics.mae, 2)}` : `Acc ${fmt(100 * m.metrics.accuracy, 1)}%`}</span>
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader title="Known limitations" subtitle="Stated openly" />
        <ul className="grid gap-x-8 gap-y-2 px-5 pb-5 text-[12.5px] leading-relaxed text-ink-2 md:grid-cols-2">
          {['The data is synthetic; relationships reflect the generator\'s design, so results are not evidence about the real city.',
            'Single-node cluster (1 Kafka broker, 1 DataNode, replication factor 1): it demonstrates the technologies but gives no production fault tolerance.',
            'Streaming is a replay of historical records, not live sensors.',
            'Forecast horizon is one hour; longer horizons would need forecast weather inputs.',
            'Area markers are approximate neighbourhood centroids, not sensor sites.',
            'The City Condition score is project-defined, not an official index.',
            'Hive metastore uses embedded Derby (fine for one HiveServer2; production would use PostgreSQL/MySQL).',
            'The assistant is rule-based (grounded intents); questions outside its intents get suggestions.',
          ].map((l) => <li key={l} className="flex gap-2"><span className="text-warning">•</span>{l}</li>)}
        </ul>
      </Card>
    </>
  )
}
