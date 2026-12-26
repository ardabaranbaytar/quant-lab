import { useMemo } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useI18n } from '../../i18n/context'
import type { HistoryEra, HistoryRule, ResearchHistory } from '../../lib/api'
import { AXIS, TD, TH, methodColor, signClass, variantName, yearTicks } from '../../lib/research'
import { Card } from '../ui'
import { ChartTooltip, Legend, SectionNote } from './shared'

const WIDE = 'd_all_wide'
const DETAIL = ['eg_raw', 'd_gatev']
const COVERAGE_YEARS = [1962, 1970, 1980, 1990, 1996, 2000, 2005, 2010, 2015, 2020, 2025]

function useRuleName() {
  const { t } = useI18n()
  return (id: string) => (id === WIDE ? t.research.ext.history.wide : variantName(t, id))
}

const colorOf = (id: string) => methodColor(id === WIDE ? 'd_all' : id)

function Warning({ data }: { data: ResearchHistory }) {
  const { t, f } = useI18n()
  const h = t.research.ext.history
  const first = data.coverage[0]
  const at = (year: number) => data.coverage.find((c) => c.year === year)?.tickers_with_price ?? null
  return (
    <div className="rounded-lg border border-warning/40 bg-warning/10 px-4 py-3 text-sm text-ink">
      {h.warning(
        f.shortDate(data.meta.data_start),
        f.num(data.meta.tickers, 0),
        f.num(first?.tickers_with_price ?? null, 0),
        f.num(at(1980), 0),
        data.protocol.membership_from.slice(0, 4),
      )}
    </div>
  )
}

function EraTable({ data }: { data: ResearchHistory }) {
  const { t, f } = useI18n()
  const h = t.research.ext.history
  const name = useRuleName()
  const cell = (era: HistoryEra | null | undefined) => {
    if (!era) return <td className={`${TD} text-muted`}>—</td>
    return (
      <td className={`${TD} ${signClass(era.sharpe_net)}`}>
        <span className="font-medium">{f.num(era.sharpe_net)}</span>
        <div className="text-xs font-normal text-muted">{f.num(era.sharpe_net_ci[0] ?? null)} … {f.num(era.sharpe_net_ci[1] ?? null)}</div>
        <div className="text-xs font-normal text-muted">{h.timing} {f.num(era.sharpe_single[0] ?? null)} … {f.num(era.sharpe_single[1] ?? null)}</div>
      </td>
    )
  }
  return (
    <Card title={h.eraTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {data.protocol.eras.map((e) => (
                <th key={e.id} scope="col" className={TH}>
                  {h.eras[e.id] ?? e.id}
                  <div className="font-normal">{e.membership ? h.members : h.noMembers}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rules.map((r) => (
              <tr key={r.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{name(r.id)}</th>
                {data.protocol.eras.map((e) => (
                  <Cell key={e.id}>{cell(r.eras[e.id])}</Cell>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{h.eraNote}</SectionNote>
    </Card>
  )
}

/** The cell above is already a <td>; this keeps the keyed list tidy. */
function Cell({ children }: { children: React.ReactNode }) {
  return <>{children}</>
}

function Growth({ data }: { data: ResearchHistory }) {
  const { t, f } = useI18n()
  const h = t.research.ext.history
  const name = useRuleName()
  const rows = useMemo(() => {
    const byDate = new Map<string, Record<string, number>>()
    for (const r of data.rules) {
      for (const [d, v] of r.growth) byDate.set(d, { ...(byDate.get(d) ?? {}), [r.id]: v })
    }
    return [...byDate.entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([date, v]) => ({ date, ...v }))
  }, [data.rules])
  const dates = useMemo(() => rows.map((r) => r.date), [rows])
  const ticks = useMemo(() => yearTicks(dates), [dates])
  const names = Object.fromEntries(data.rules.map((r) => [r.id, name(r.id)]))
  const cuts = data.protocol.eras.slice(1).map((e) => e.start).filter((d): d is string => !!d)
  return (
    <Card title={h.growthTitle}>
      <Legend items={data.rules.map((r) => ({ key: r.id, label: names[r.id] ?? r.id, stroke: colorOf(r.id), dashed: r.id === WIDE }))} />
      <div className="mt-2 h-72" role="img" aria-label={h.growthTitle}>
        <ResponsiveContainer>
          <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="date" ticks={ticks} tickFormatter={(d: string) => d.slice(0, 4)} minTickGap={24} {...AXIS} />
            <YAxis {...AXIS} width={40} domain={[0.9, 'auto']} tickFormatter={(v: number) => f.num(v, 1)} />
            <ReferenceLine y={1} stroke="var(--axis)" />
            {cuts.map((d) => {
              const near = dates.find((x) => x >= d)
              return near ? <ReferenceLine key={d} x={near} stroke="var(--axis)" strokeDasharray="3 3" /> : null
            })}
            <Tooltip
              cursor={{ stroke: 'var(--muted)', strokeWidth: 1 }}
              isAnimationActive={false}
              content={(p) => (
                <ChartTooltip
                  active={p.active}
                  label={p.label as string}
                  payload={p.payload as unknown as { dataKey: string; value: number }[]}
                  names={names}
                  format={(v) => f.num(v, 2)}
                  title={f.longDate}
                />
              )}
            />
            {data.rules.map((r) => (
              <Line
                key={r.id}
                dataKey={r.id}
                stroke={colorOf(r.id)}
                strokeWidth={2}
                strokeDasharray={r.id === WIDE ? '4 3' : undefined}
                dot={false}
                connectNulls
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <SectionNote>{h.growthNote}</SectionNote>
    </Card>
  )
}

function WhatChanged({ data }: { data: ResearchHistory }) {
  const { t, f } = useI18n()
  const h = t.research.ext.history
  const name = useRuleName()
  const rules = DETAIL.map((id) => data.rules.find((r) => r.id === id)).filter((r): r is HistoryRule => !!r)
  const cols = [h.stocks, h.pairs, h.trades, h.back, h.gross, h.net]
  return (
    <Card title={h.changedTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted">
              <th scope="col" className="pb-1 pr-4 font-medium" />
              {rules.map((r) => (
                <th key={r.id} scope="colgroup" colSpan={cols.length} className="border-b border-line px-2 pb-1 text-center font-medium">
                  {name(r.id)}
                </th>
              ))}
            </tr>
            <tr className="border-b border-line text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {rules.flatMap((r) => cols.map((c) => (
                <th key={`${r.id}${c}`} scope="col" className={TH}>{c}</th>
              )))}
            </tr>
          </thead>
          <tbody>
            {data.protocol.eras.map((e) => (
              <tr key={e.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{h.eras[e.id] ?? e.id}</th>
                {rules.flatMap((r) => {
                  const era = r.eras[e.id]
                  const k = `${r.id}${e.id}`
                  return [
                    <td key={`${k}s`} className={`${TD} text-ink-2`}>{f.num(era?.avg_eligible ?? null, 0)}</td>,
                    <td key={`${k}p`} className={`${TD} text-ink-2`}>{f.num(era?.avg_pairs ?? null, 1)}</td>,
                    <td key={`${k}t`} className={`${TD} text-ink-2`}>{f.num(era?.trades_per_year ?? null, 0)}</td>,
                    <td key={`${k}b`} className={`${TD} text-ink`}>{f.pct(era?.converged ?? null, 0)}</td>,
                    <td key={`${k}g`} className={`${TD} ${signClass(era?.annual_gross)}`}>{f.signedPct(era?.annual_gross ?? null, 2)}</td>,
                    <td key={`${k}n`} className={`${TD} ${signClass(era?.annual_net)}`}>{f.signedPct(era?.annual_net ?? null, 2)}</td>,
                  ]
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{h.changedNote}</SectionNote>
    </Card>
  )
}

function Costs({ data }: { data: ResearchHistory }) {
  const { t, f } = useI18n()
  const h = t.research.ext.history
  const name = useRuleName()
  const [low, high] = [data.protocol.costs_bps[1], data.protocol.costs_bps[2]]
  if (low == null || high == null) return null
  return (
    <Card title={h.costsTitle(f.num(low, 0), f.num(high, 0))}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {data.protocol.eras.map((e) => (
                <th key={e.id} scope="col" className={TH}>{h.eras[e.id] ?? e.id}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rules.map((r) => (
              <tr key={r.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{name(r.id)}</th>
                {data.protocol.eras.map((e) => {
                  const c = r.eras[e.id]?.costs
                  if (!c) return <td key={e.id} className={`${TD} text-muted`}>—</td>
                  const a = c.sharpe[String(low)] ?? null
                  const b = c.sharpe[String(high)] ?? null
                  return (
                    <td key={e.id} className={`${TD} ${signClass(a)}`}>
                      {f.num(a)} <span className="text-muted">/</span> <span className={signClass(b)}>{f.num(b)}</span>
                      <div className="whitespace-nowrap text-xs font-normal text-muted">{h.breakEven} {c.break_even_bps == null ? '—' : f.num(c.break_even_bps, 0)} bp</div>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{h.costsNote(f.num(data.protocol.costs_bps[0] ?? null, 0))}</SectionNote>
    </Card>
  )
}

function Quality({ data }: { data: ResearchHistory }) {
  const { t, f } = useI18n()
  const h = t.research.ext.history
  const name = useRuleName()
  return (
    <Card title={h.qualityTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {data.protocol.eras.map((e) => (
                <th key={e.id} scope="col" className={TH}>{h.eras[e.id] ?? e.id}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rules.map((r) => (
              <tr key={r.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{name(r.id)}</th>
                {data.protocol.eras.map((e) => {
                  const era = r.eras_filtered?.[e.id]
                  if (!era) return <td key={e.id} className={`${TD} text-muted`}>—</td>
                  return (
                    <td key={e.id} className={`${TD} ${signClass(era.sharpe_net)}`}>
                      <span className="font-medium">{f.num(era.sharpe_net)}</span>
                      <div className="whitespace-nowrap text-xs font-normal text-muted">{h.stocks} {f.num(era.avg_eligible ?? null, 0)}</div>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{h.qualityNote(f.pct(1 - data.protocol.max_thin, 0))}</SectionNote>
    </Card>
  )
}

function Coverage({ data }: { data: ResearchHistory }) {
  const { t, f } = useI18n()
  const h = t.research.ext.history
  const rows = COVERAGE_YEARS.map((y) => data.coverage.find((c) => c.year === y)).filter((c) => !!c)
  return (
    <Card title={h.coverageTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {[h.priced, h.indexMembers, h.memberPriced, h.share].map((label) => (
                <th key={label} scope="col" className={TH}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.year} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{c.year}</th>
                <td className={`${TD} text-ink`}>{f.num(c.tickers_with_price, 0)}</td>
                <td className={`${TD} text-ink-2`}>{c.members == null ? '—' : f.num(c.members, 0)}</td>
                <td className={`${TD} text-ink-2`}>{c.with_prices == null ? '—' : f.num(c.with_prices, 0)}</td>
                <td className={`${TD} ${c.share != null && c.share < 0.6 ? 'text-critical' : 'text-ink'}`}>{f.pct(c.share, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{h.coverageNote}</SectionNote>
    </Card>
  )
}

function Check({ data }: { data: ResearchHistory }) {
  const { t, f } = useI18n()
  const h = t.research.ext.history
  const name = useRuleName()
  const ids = Object.keys(data.check)
  if (ids.length === 0) return null
  return (
    <Card title={h.checkTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {[h.earlier, h.exact, h.blend, h.single].map((label) => (
                <th key={label} scope="col" className={TH}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ids.map((id) => (
              <tr key={id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{name(id)}</th>
                <td className={`${TD} text-ink-2`}>{f.num(data.check[id]?.earlier ?? null)}</td>
                <td className={`${TD} font-medium text-ink`}>{f.num(data.check[id]?.exact ?? null)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(data.check[id]?.blend ?? null)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(data.check[id]?.range?.[0] ?? null)} … {f.num(data.check[id]?.range?.[1] ?? null)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{h.checkNote}</SectionNote>
    </Card>
  )
}

export function HistoryTab({ data }: { data: ResearchHistory }) {
  return (
    <div className="space-y-5">
      <Warning data={data} />
      <EraTable data={data} />
      <Growth data={data} />
      <WhatChanged data={data} />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Costs data={data} />
        <Quality data={data} />
      </div>
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Coverage data={data} />
        <Check data={data} />
      </div>
    </div>
  )
}
