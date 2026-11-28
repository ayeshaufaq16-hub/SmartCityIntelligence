import { useMutation, useQuery } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import { Bot, Database, Send, Sparkles, User } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartTip } from '@/components/charts'
import { Badge, Button, Card, PageHeader } from '@/components/ui'
import { api } from '@/lib/api'

interface Msg { role: 'user' | 'bot'; text: string; data?: any }

/* Minimal **bold** + bullet markdown renderer for assistant replies */
function Rich({ text }: { text: string }) {
  const lines = text.split('\n')
  const fmtLine = (l: string): ReactNode[] => l.split(/(\*\*[^*]+\*\*)/g).map((p, i) => p.startsWith('**') ? <b key={i} className="font-semibold text-ink">{p.slice(2, -2)}</b> : p)
  return (
    <div className="space-y-1">
      {lines.map((l, i) => l.startsWith('- ')
        ? <div key={i} className="flex gap-2 pl-1"><span className="text-accent">•</span><span>{fmtLine(l.slice(2))}</span></div>
        : l.trim() ? <p key={i}>{fmtLine(l)}</p> : null)}
    </div>
  )
}

function MiniChart({ chart }: { chart: any }) {
  const data = chart.data.map((d: any) => ({ ...d, label: d.area }))
  return (
    <div className="mt-3 h-[170px] rounded-lg border border-line bg-surface-2 p-2">
      <ResponsiveContainer width="100%" height="100%">
        {chart.type === 'line' ? (
          <LineChart data={data} margin={{ left: -14, right: 8, top: 6 }}>
            <CartesianGrid vertical={false} /><XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={20} /><YAxis tickLine={false} axisLine={false} width={46} domain={['auto', 'auto']} />
            <Tooltip content={<ChartTip />} /><Line dataKey="value" name={chart.y} stroke="var(--accent)" strokeWidth={2} dot={{ r: 3 }} />
          </LineChart>
        ) : (
          <BarChart data={data} margin={{ left: -14, right: 8, top: 6 }}>
            <CartesianGrid vertical={false} /><XAxis dataKey="label" tickLine={false} axisLine={false} /><YAxis tickLine={false} axisLine={false} width={46} />
            <Tooltip content={<ChartTip />} cursor={{ fill: 'var(--surface-3)', opacity: 0.5 }} /><Bar dataKey="value" name={chart.y} fill="var(--accent)" radius={[4, 4, 0, 0]} />
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  )
}

export default function Assistant() {
  const { data: examples } = useQuery({ queryKey: ['examples'], queryFn: () => api.get<string[]>('/assistant/examples') })
  const [msgs, setMsgs] = useState<Msg[]>([{ role: 'bot', text: "Hi, I'm the SmartCity IQ assistant. I answer questions about traffic, air quality, weather, energy, the City Condition score, predictions and alerts. Every number I give comes from the Spark-processed data or the trained MLlib models, and I name the source each time." }])
  const [q, setQ] = useState('')
  const end = useRef<HTMLDivElement>(null)
  const ask = useMutation({
    mutationFn: (question: string) => api.post<any>('/assistant', { question }),
    onSuccess: (d) => setMsgs((m) => [...m, { role: 'bot', text: d.text, data: d }]),
    onError: (e: Error) => setMsgs((m) => [...m, { role: 'bot', text: `Sorry, the request failed: ${e.message}` }]),
  })
  const send = (text: string) => {
    if (!text.trim() || ask.isPending) return
    setMsgs((m) => [...m, { role: 'user', text }])
    setQ('')
    ask.mutate(text)
  }
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs, ask.isPending])

  return (
    <>
      <PageHeader icon={<Bot size={20} />} title="Smart City AI Assistant"
        description="Natural-language questions answered by grounded analytical functions. The question is parsed into an intent (ranking, trend, comparison, correlation, forecast…) and a deterministic query runs on the real data. No external AI service is needed and no numbers are invented." />
      <div className="grid gap-4 xl:grid-cols-[1fr_300px]">
        <Card className="flex h-[calc(100vh-230px)] min-h-[520px] flex-col">
          <div className="scrollbar-thin flex-1 space-y-4 overflow-y-auto p-5">
            <AnimatePresence initial={false}>
              {msgs.map((m, i) => (
                <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={`flex gap-3 ${m.role === 'user' ? 'flex-row-reverse' : ''}`}>
                  <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${m.role === 'user' ? 'bg-surface-3 text-ink-2' : 'bg-accent/15 text-accent'}`}>
                    {m.role === 'user' ? <User size={15} /> : <Bot size={15} />}
                  </div>
                  <div className={`max-w-[78%] rounded-2xl px-4 py-3 text-[13px] leading-relaxed ${m.role === 'user' ? 'bg-accent text-[var(--bg)]' : 'border border-line bg-surface-2 text-ink-2'}`}>
                    {m.role === 'user' ? m.text : <Rich text={m.text} />}
                    {m.data?.chart && <MiniChart chart={m.data.chart} />}
                    {m.data?.suggestions && (
                      <div className="mt-2 flex flex-wrap gap-1.5">{m.data.suggestions.map((s: string) => <button key={s} onClick={() => send(s)} className="rounded-md border border-line bg-surface-1 px-2 py-1 text-[11.5px] text-ink-2 hover:text-ink">{s}</button>)}</div>
                    )}
                    {m.data?.source && (
                      <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-line pt-2 text-[10.5px] text-ink-3">
                        <Database size={11} />{m.data.source}{m.data.intent && <Badge className="ml-auto">intent: {m.data.intent}</Badge>}
                      </div>
                    )}
                  </div>
                </motion.div>
              ))}
            </AnimatePresence>
            {ask.isPending && <div className="flex items-center gap-2 pl-11 text-[12px] text-ink-3"><Sparkles size={13} className="pulse-dot text-accent" />Querying the data…</div>}
            <div ref={end} />
          </div>
          <form className="flex gap-2 border-t border-line p-3" onSubmit={(e) => { e.preventDefault(); send(q) }}>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Which area has the worst air quality in November?" maxLength={500}
              className="h-10 flex-1 rounded-lg border border-line bg-surface-2 px-3 text-[13px] text-ink outline-none placeholder:text-ink-3 focus:border-accent" aria-label="Ask a question" />
            <Button type="submit" variant="primary" className="h-10" disabled={!q.trim() || ask.isPending}><Send size={15} />Ask</Button>
          </form>
        </Card>
        <div className="space-y-4">
          <Card className="p-4">
            <div className="mb-2 text-[13px] font-semibold text-ink">Try asking</div>
            <div className="space-y-1.5">
              {examples?.map((e) => <button key={e} onClick={() => send(e)} className="w-full rounded-lg border border-line bg-surface-2 px-3 py-2 text-left text-[12px] text-ink-2 transition-colors hover:border-accent/40 hover:text-ink">{e}</button>)}
            </div>
          </Card>
          <Card className="p-4 text-[12px] leading-relaxed text-ink-3">
            <div className="mb-1.5 text-[13px] font-semibold text-ink">How it works</div>
            <ol className="list-decimal space-y-1 pl-4">
              <li>The question is parsed for <b className="text-ink-2">areas</b>, a <b className="text-ink-2">metric</b>, a <b className="text-ink-2">time window</b> and an <b className="text-ink-2">intent</b>.</li>
              <li>A matching analytical function runs on the integrated dataset, the correlation results or the model forecasts.</li>
              <li>The answer is phrased from the computed result and cites its source. Unsupported questions get suggestions instead of guesses.</li>
            </ol>
          </Card>
        </div>
      </div>
    </>
  )
}
