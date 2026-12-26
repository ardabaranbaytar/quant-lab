import { useMemo } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useI18n } from '../../i18n/context'
import type { ResearchChecks } from '../../lib/api'
import { AXIS, TD, TH, methodColor, signClass, variantName } from '../../lib/research'
import { Card } from '../ui'
import { CORE, runsOf } from '../../lib/checks'
import { ChartTooltip, Legend, SectionNote } from './shared'

const TRADE_ROWS = ['eg_raw', 'eg_raw_monitor', 'eg_bh', 'd_same', 'd_gatev', 'd_gatev_monitor', 'd_all']
const CRISIS_ROWS = ['eg_raw', 'd_gatev']
const FLAGS = ['covid', 'rates2022', 'spy_drawdown', 'spy_volatility']

function Outcomes({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.trades
  const rows = runsOf(data, TRADE_ROWS)
  return (
    <Card title={r.outcomesTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted">
              <th scope="col" className="pb-1 pr-4 font-medium" />
              <th scope="col" className="pb-1" />
              <th scope="colgroup" colSpan={5} className="border-b border-line px-2 pb-1 text-center font-medium">{r.backGroup}</th>
              <th scope="colgroup" colSpan={3} className="border-b border-line px-2 pb-1 text-center font-medium">{r.stuckGroup}</th>
            </tr>
            <tr className="border-b border-line text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {[r.trades, r.share, r.days, r.profitable, r.perTrade, r.share, r.perTrade, r.days].map((label, i) => (
                <th key={`${label}${i}`} scope="col" className={TH}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((run) => {
              const b = run.trips.converged
              const s = run.trips.not_converged
              return (
                <tr key={run.id} className="border-b border-line/40 last:border-0">
                  <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, run.id)}</th>
                  <td className={`${TD} text-ink-2`}>{f.num(run.trips.trips, 0)}</td>
                  <td className={`${TD} font-medium text-ink`}>{f.pct(b?.share ?? null, 0)}</td>
                  <td className={`${TD} text-ink-2`}>{f.num(b?.days_mean ?? null, 0)} / {f.num(b?.days_median ?? null, 0)}</td>
                  <td className={`${TD} text-ink`}>{f.pct(b?.profitable_net ?? null, 0)}</td>
                  <td className={`${TD} ${signClass(b?.net_mean)}`}>{f.signedPct(b?.net_mean ?? null, 2)}</td>
                  <td className={`${TD} font-medium text-ink`}>{f.pct(s?.share ?? null, 0)}</td>
                  <td className={`${TD} ${signClass(s?.net_mean)}`}>{f.signedPct(s?.net_mean ?? null, 2)}</td>
                  <td className={`${TD} text-ink-2`}>{f.num(s?.days_mean ?? null, 0)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.outcomesNote}</SectionNote>
    </Card>
  )
}

function Endings({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.trades
  const rows = runsOf(data, TRADE_ROWS)
  const reasons = ['period_end', 'risk_exit', 'stop', 'delisted']
  return (
    <Card title={r.endingsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {reasons.map((k) => (
                <th key={k} scope="col" className={TH}>{r.reasons[k] ?? k}</th>
              ))}
              <th scope="col" className={TH}>{r.again}</th>
              <th scope="col" className={TH}>{r.againDayOne}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((run) => (
              <tr key={run.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, run.id)}</th>
                {reasons.map((k) => (
                  <td key={k} className={`${TD} text-ink-2`}>{f.pct(run.trips.reasons?.[k] ?? null, 0)}</td>
                ))}
                <td className={`${TD} text-ink`}>{f.pct(run.fate.again, 0)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(run.fate.again_day_one, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.endingsNote}</SectionNote>
    </Card>
  )
}

function PerYear({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.trades
  const runs = runsOf(data, CORE.filter((id) => id !== 'eg_bh'))
  const years = useMemo(() => [...new Set(runs.flatMap((x) => Object.keys(x.trend.per_year)))].sort(), [runs])
  const rows = useMemo(
    () => years.map((y) => ({ year: y, ...Object.fromEntries(runs.map((x) => [x.id, x.trend.per_year[y] ?? null])) })),
    [years, runs],
  )
  const names = Object.fromEntries(runs.map((x) => [x.id, variantName(t, x.id)]))
  return (
    <Card title={r.perYearTitle}>
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th scope="col" className="py-2 pr-4 font-medium" />
                <th scope="col" className={TH}>{r.average}</th>
                <th scope="col" className={TH}>{r.slope}</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((x) => (
                <tr key={x.id} className="border-b border-line/40 last:border-0">
                  <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{names[x.id]}</th>
                  <td className={`${TD} text-ink-2`}>{f.num(x.trend.mean, 0)}</td>
                  <td className={`${TD} text-ink-2`}>
                    {f.num(x.trend.slope, 1)}
                    <div className="text-xs text-muted">{f.num(x.trend.ci[0] ?? null, 1)} … {f.num(x.trend.ci[1] ?? null, 1)}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="space-y-2">
          <Legend items={runs.map((x) => ({ key: x.id, label: names[x.id] ?? x.id, stroke: methodColor(x.id) }))} />
          <div className="h-56" role="img" aria-label={r.perYearTitle}>
            <ResponsiveContainer>
              <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="var(--grid)" vertical={false} />
                <XAxis dataKey="year" {...AXIS} />
                <YAxis {...AXIS} width={36} tickFormatter={(v: number) => f.num(v, 0)} />
                <Tooltip
                  cursor={{ stroke: 'var(--muted)', strokeWidth: 1 }}
                  isAnimationActive={false}
                  content={(p) => (
                    <ChartTooltip
                      active={p.active}
                      label={p.label as string}
                      payload={p.payload as unknown as { dataKey: string; value: number }[]}
                      names={names}
                      format={(v) => f.num(v, 0)}
                      title={(l) => l}
                    />
                  )}
                />
                {runs.map((x) => (
                  <Line key={x.id} dataKey={x.id} stroke={methodColor(x.id)} strokeWidth={2} dot={false} isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
      <SectionNote>{r.perYearNote}</SectionNote>
    </Card>
  )
}

function CrisisTrades({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.trades
  const rows = runsOf(data, CRISIS_ROWS).filter((x) => x.flags)
  const flags = FLAGS.filter((k) => data.benchmark.flags[k])
  const sides = ['inside', 'outside'] as const
  return (
    <Card title={r.crisisTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted">
              <th scope="col" className="pb-1 pr-4 font-medium" />
              <th scope="col" className="pb-1" />
              <th scope="colgroup" colSpan={2} className="border-b border-line px-2 pb-1 text-center font-medium">{r.perYear}</th>
              <th scope="colgroup" colSpan={2} className="border-b border-line px-2 pb-1 text-center font-medium">{r.perTradeGross}</th>
              <th scope="colgroup" colSpan={2} className="border-b border-line px-2 pb-1 text-center font-medium">{r.cameBack}</th>
            </tr>
            <tr className="border-b border-line text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              <th scope="col" className="py-2 pr-4 text-left font-medium" />
              {[0, 1, 2].flatMap((g) => sides.map((s) => (
                <th key={`${g}${s}`} scope="col" className={TH}>{r.sides[s]}</th>
              )))}
            </tr>
          </thead>
          <tbody>
            {rows.flatMap((run) => flags.map((k, i) => {
              const inside = run.flags?.[k]?.trips.inside
              const outside = run.flags?.[k]?.trips.outside
              return (
                <tr key={`${run.id}${k}`} className={`${i === flags.length - 1 ? 'border-b border-line' : 'border-b border-line/40'}`}>
                  <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{i === 0 ? variantName(t, run.id) : ''}</th>
                  <td className="py-2 pr-4 text-left text-ink-2">{r.flags[k] ?? k}</td>
                  <td className={`${TD} text-ink`}>{f.num(inside?.per_year ?? null, 0)}</td>
                  <td className={`${TD} text-ink-2`}>{f.num(outside?.per_year ?? null, 0)}</td>
                  <td className={`${TD} ${signClass(inside?.gross_mean)}`}>{f.signedPct(inside?.gross_mean ?? null, 2)}</td>
                  <td className={`${TD} ${signClass(outside?.gross_mean)}`}>{f.signedPct(outside?.gross_mean ?? null, 2)}</td>
                  <td className={`${TD} text-ink`}>{f.pct(inside?.converged ?? null, 0)}</td>
                  <td className={`${TD} text-ink-2`}>{f.pct(outside?.converged ?? null, 0)}</td>
                </tr>
              )
            }))}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.crisisNote}</SectionNote>
    </Card>
  )
}

export function TradesTab({ data }: { data: ResearchChecks }) {
  return (
    <div className="space-y-5">
      <Outcomes data={data} />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Endings data={data} />
        <PerYear data={data} />
      </div>
      <CrisisTrades data={data} />
    </div>
  )
}

