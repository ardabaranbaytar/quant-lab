import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Pnl } from '../components/bot/Pnl'
import { Cover } from '../components/Cover'
import { Button, Card, ErrorBanner, Spinner } from '../components/ui'
import { useI18n } from '../i18n/context'
import { api, type BotEquityPoint, type BotEvent, type BotStatus, type BotTrade } from '../lib/api'
import { eventMeta, pnlByEvent } from '../lib/bot'

const PAGE = 10

interface Data {
  status: BotStatus
  equity: BotEquityPoint[]
  events: BotEvent[]
  closed: BotTrade[]
}

async function load(): Promise<Data> {
  const [first] = await api.bots()
  if (!first) throw new Error('no bot')
  const [status, equity, events, closed] = await Promise.all([
    api.bot(first.name),
    api.botEquity(first.name),
    api.botEvents(first.name),
    api.botTrades(first.name),
  ])
  return { status, equity, events, closed }
}

/** What happened, in words: z above zero means the first stock is the expensive one, so it is sold. */
function Trade({ event, pnl }: { event: BotEvent; pnl?: number }) {
  const { t, f } = useI18n()
  const [a, b] = event.pair.split('/')
  const opened = event.event === 'entry'
  const forced = eventMeta(event.event).group === 'risk'
  const [bought, sold] = (event.z ?? 0) > 0 ? [b, a] : [a, b]
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line py-3 first:border-t-0">
      <span className="w-28 shrink-0 text-sm text-muted tabular-nums">{f.longDate(event.date)}</span>
      <span
        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${opened ? 'bg-accent/10 text-accent' : forced ? 'bg-critical/10 text-critical' : 'bg-good/10 text-good'}`}
      >
        {opened ? t.simple.opened : forced ? t.simple.forced : t.simple.closed}
      </span>
      <span className="text-base text-ink">{opened ? t.simple.buySell(bought, sold) : t.simple.pairClosed(a, b)}</span>
      {pnl !== undefined && <Pnl value={pnl} />}
    </li>
  )
}

function Summary({ data }: { data: Data }) {
  const { t, f } = useI18n()
  const [shown, setShown] = useState(PAGE)
  const capital = data.status.config.capital
  const last = data.equity.at(-1)
  const gain = last ? last.equity - capital : 0
  const trades = data.events.filter((e) => e.event === 'entry' || e.event === 'exit' || e.event === 'period_close' || (eventMeta(e.event).group === 'risk' && e.pair !== '*'))
  const pnlOf = pnlByEvent(data.closed)
  const tone = gain >= 0 ? 'text-good' : 'text-critical'

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 *:min-w-0 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <Card className="flex flex-col justify-center gap-2">
          <p className="text-xs font-semibold tracking-[0.25em] text-muted uppercase">{t.simple.value}</p>
          <p className="font-serif text-5xl font-semibold text-ink tabular-nums">{last ? f.money(last.equity) : '—'}</p>
          {last && (
            <p className={`font-serif text-3xl font-semibold tabular-nums ${tone}`}>
              {gain >= 0 ? '+' : ''}
              {f.money(gain)} · {f.signedPct(gain / capital, 2)}
            </p>
          )}
          <p className="mt-2 text-sm text-ink-2">{t.simple.virtual(f.money(capital), data.equity[0] ? f.longDate(data.equity[0].date) : '')}</p>
          {data.status.last_date && <p className="text-xs text-muted">{t.simple.asOf(f.longDate(data.status.last_date))}</p>}
        </Card>

        <Card title={t.simple.chart}>
          <div className="h-64">
            <ResponsiveContainer>
              <AreaChart data={data.equity} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
                <XAxis dataKey="date" tickFormatter={f.dayLabel} minTickGap={40} tickLine={false} stroke="var(--axis)" tick={{ fill: 'var(--muted)', fontSize: 11 }} />
                <YAxis domain={['auto', 'auto']} width={64} tickLine={false} axisLine={false} tickFormatter={(v: number) => f.money(v)} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
                <ReferenceLine y={capital} stroke="var(--axis)" strokeDasharray="4 4" />
                <Tooltip
                  isAnimationActive={false}
                  formatter={(v) => [f.money(Number(v)), t.simple.value]}
                  labelFormatter={(d) => f.longDate(String(d))}
                  contentStyle={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, color: 'var(--ink)' }}
                />
                <Area dataKey="equity" type="linear" stroke="var(--series-1)" strokeWidth={2.5} fill="var(--series-1)" fillOpacity={0.12} baseValue="dataMin" isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card title={t.simple.trades}>
        {trades.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">{t.simple.none}</p>
        ) : (
          <ul>
            {trades.slice(0, shown).map((e) => (
              <Trade key={`${e.date}-${e.pair}-${e.event}`} event={e} pnl={pnlOf(e)} />
            ))}
          </ul>
        )}
        {shown < trades.length && (
          <div className="mt-3 text-center">
            <Button variant="ghost" onClick={() => setShown(shown + PAGE * 3)}>
              {t.common.showMore(trades.length - shown)}
            </Button>
          </div>
        )}
      </Card>
    </div>
  )
}

/** The home page: the cover, then only money, the line of it, and what was traded. */
export function HomePage() {
  const { t } = useI18n()
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState<Error | null>(null)

  useEffect(() => {
    load().then(setData).catch(setError)
  }, [])

  return (
    <>
      <Cover onSkip={() => document.getElementById('summary')?.scrollIntoView({ behavior: 'smooth' })} />
      <div id="summary" className="mx-auto max-w-6xl scroll-mt-20 space-y-8 py-10">
        {error ? <ErrorBanner error={error} /> : data ? <Summary data={data} /> : <Spinner />}
        <div className="flex justify-center pt-4">
          <Link
            to="/research"
            className="rounded-md bg-ink px-10 py-4 text-base font-semibold tracking-[0.2em] text-page uppercase shadow-[0_6px_0_var(--accent)] transition hover:-translate-y-0.5"
          >
            {t.simple.details} →
          </Link>
        </div>
      </div>
    </>
  )
}
