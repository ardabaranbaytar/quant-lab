import { useMemo } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useI18n } from '../../i18n/context'
import type { ChecksRisk, ChecksRun, ResearchChecks } from '../../lib/api'
import { AXIS, TD, TH, methodColor, signClass, variantName, yearTicks } from '../../lib/research'
import { Card } from '../ui'
import { CORE, runsOf, useP } from '../../lib/checks'
import { ChartTooltip, Legend, SectionNote } from './shared'

const FLAGS = ['covid', 'rates2022', 'spy_drawdown', 'spy_volatility']
const LINES = ['eg_raw', 'd_same', 'd_gatev', 'd_all']

function Shape({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const p = useP()
  const r = t.research.ext.checks.risk
  const base = data.runs.filter((x) => x.group === 'base' && x.risk)
  const rows: { id: string; name: string; risk: ChecksRisk }[] = [
    ...base.map((x) => ({ id: x.id, name: variantName(t, x.id), risk: x.risk as ChecksRisk })),
    { id: 'spy', name: r.market, risk: data.benchmark.risk },
  ]
  const cols: { key: string; label: string; get: (k: ChecksRisk) => string; tone?: (k: ChecksRisk) => string }[] = [
    { key: 'sharpe', label: r.sharpe, get: (k) => f.num(k.sharpe), tone: (k) => signClass(k.sharpe) },
    { key: 'sortino', label: r.sortino, get: (k) => f.num(k.sortino), tone: (k) => signClass(k.sortino) },
    { key: 'omega', label: r.omega, get: (k) => f.num(k.omega) },
    { key: 'calmar', label: r.calmar, get: (k) => f.num(k.calmar), tone: (k) => signClass(k.calmar) },
    { key: 'dd', label: r.worstFall, get: (k) => f.pct(k.max_drawdown, 1), tone: () => 'text-critical' },
    { key: 'skewD', label: r.skewDay, get: (k) => f.num(k.daily.skew, 1) },
    { key: 'skewM', label: r.skewMonth, get: (k) => f.num(k.monthly.skew, 1) },
    { key: 'kurt', label: r.tails, get: (k) => f.num(k.daily.kurtosis, 1) },
    { key: 'jbD', label: r.normalDay, get: (k) => p(k.daily.jb_p) },
    { key: 'jbM', label: r.normalMonth, get: (k) => p(k.monthly.jb_p) },
  ]
  return (
    <Card title={r.shapeTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {cols.map((c) => (
                <th key={c.key} scope="col" className={TH}>{c.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{row.name}</th>
                {cols.map((c) => (
                  <td key={c.key} className={`${TD} ${c.tone ? c.tone(row.risk) : 'text-ink-2'}`}>{c.get(row.risk)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.shapeNote}</SectionNote>
    </Card>
  )
}

function Rolling({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.risk
  const series = useMemo(() => {
    const out: Record<string, Map<string, number>> = {}
    for (const run of runsOf(data, LINES)) {
      if (run.rolling) out[run.id] = new Map(run.rolling.points)
    }
    out.spy = new Map(data.benchmark.rolling.points)
    return out
  }, [data])
  const dates = useMemo(() => data.benchmark.rolling.points.map(([d]) => d), [data])
  const rows = useMemo(
    () => dates.map((date) => ({ date, ...Object.fromEntries(Object.entries(series).map(([id, m]) => [id, m.get(date) ?? null])) })),
    [dates, series],
  )
  const ticks = useMemo(() => yearTicks(dates), [dates])
  const names: Record<string, string> = { ...Object.fromEntries(LINES.map((id) => [id, variantName(t, id)])), spy: r.market }
  if (dates.length === 0) return null
  return (
    <Card title={r.rollingTitle(data.benchmark.rolling.years)}>
      <Legend items={Object.keys(names).map((id) => ({ key: id, label: names[id] ?? id, stroke: methodColor(id), dashed: id === 'spy' }))} />
      <div className="mt-2 h-64" role="img" aria-label={r.rollingTitle(data.benchmark.rolling.years)}>
        <ResponsiveContainer>
          <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="date" ticks={ticks} tickFormatter={(d: string) => d.slice(0, 4)} minTickGap={24} {...AXIS} />
            <YAxis {...AXIS} width={36} tickFormatter={(v: number) => f.num(v, 1)} />
            <ReferenceLine y={0} stroke="var(--axis)" />
            <Tooltip
              cursor={{ stroke: 'var(--muted)', strokeWidth: 1 }}
              isAnimationActive={false}
              content={(p) => (
                <ChartTooltip
                  active={p.active}
                  label={p.label as string}
                  payload={p.payload as unknown as { dataKey: string; value: number }[]}
                  names={names}
                  format={(v) => f.num(v)}
                  title={f.longDate}
                />
              )}
            />
            {Object.keys(names).map((id) => (
              <Line key={id} dataKey={id} stroke={methodColor(id)} strokeWidth={2} strokeDasharray={id === 'spy' ? '4 3' : undefined} dot={false} isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <SectionNote>{r.rollingNote}</SectionNote>
    </Card>
  )
}

function Drawdowns({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.risk
  const rows = runsOf(data, CORE).filter((x) => x.drawdown)
  return (
    <Card title={r.drawdownTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {[r.depth, r.period, r.daysDown, r.daysBack, r.openTrades, r.neverBack].map((label) => (
                <th key={label} scope="col" className={TH}>{label}</th>
              ))}
              <th scope="col" className="py-2 pr-4 text-left font-medium">{r.worstGroups}</th>
              <th scope="col" className="py-2 pr-4 text-left font-medium">{r.worstTrades}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((run) => {
              const d = run.drawdown as NonNullable<ChecksRun['drawdown']>
              return (
                <tr key={run.id} className="border-b border-line/40 align-top last:border-0">
                  <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, run.id)}</th>
                  <td className={`${TD} text-critical`}>{f.pct(d.depth, 1)}</td>
                  <td className={`${TD} text-ink-2`}>{f.shortDate(d.peak)} → {f.shortDate(d.trough)}</td>
                  <td className={`${TD} text-ink-2`}>{f.num(d.days_down, 0)}</td>
                  <td className={`${TD} text-ink-2`}>{d.days_back == null ? r.notYet : f.num(d.days_back, 0)}</td>
                  <td className={`${TD} text-ink-2`}>{f.num(d.sources.trips, 0)}</td>
                  <td className={`${TD} text-ink-2`}>{f.pct(d.sources.not_converged ?? null, 0)}</td>
                  <td className="py-2 pr-4 text-left text-ink-2">
                    {d.sources.groups.filter((g) => g.group !== 'all').slice(0, 2).map((g) => (
                      <div key={g.group}>{g.group} <span className="tabular text-critical">{f.signedPct(g.pnl, 1)}</span></div>
                    ))}
                  </td>
                  <td className="py-2 pr-4 text-left text-ink-2">
                    {d.sources.worst.slice(0, 2).map((w) => (
                      <div key={`${w.pair}${w.entry}`}>{w.pair} <span className="tabular text-critical">{f.signedPct(w.pnl, 1)}</span></div>
                    ))}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.drawdownNote}</SectionNote>
    </Card>
  )
}

function Costs({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.risk
  const rows = runsOf(data, CORE)
  return (
    <Card title={r.costsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted">
              <th scope="col" className="pb-1 pr-4 font-medium" />
              <th scope="colgroup" colSpan={5} className="border-b border-line px-2 pb-1 text-center font-medium">{r.costGroup}</th>
              <th scope="colgroup" colSpan={4} className="border-b border-line px-2 pb-1 text-center font-medium">{r.cashGroup}</th>
            </tr>
            <tr className="border-b border-line text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {[r.at10, r.at29, r.annual29, r.costShare, r.breakeven, r.idle, r.rate, r.extra, r.withCash].map((label) => (
                <th key={label} scope="col" className={TH}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((run) => (
              <tr key={run.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, run.id)}</th>
                <td className={`${TD} ${signClass(run.sharpe_net)}`}>{f.num(run.sharpe_net)}</td>
                <td className={`${TD} ${signClass(run.sharpe_at_29)}`}>{f.num(run.sharpe_at_29)}</td>
                <td className={`${TD} ${signClass(run.annual_at_29)}`}>{f.signedPct(run.annual_at_29, 2)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(run.cost_share, 0)}</td>
                <td className={`${TD} text-ink-2`}>{run.breakeven_bps == null ? '—' : `${f.num(run.breakeven_bps, 0)} bp`}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(run.cash?.idle ?? null, 0)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(run.cash?.avg_rf ?? null, 1)}</td>
                <td className={`${TD} text-ink-2`}>{f.signedPct(run.cash?.extra ?? null, 2)}</td>
                <td className={`${TD} text-ink`}>
                  {f.signedPct(run.cash?.annual_return_with_cash ?? null, 2)}
                  <div className={`text-xs ${signClass(run.cash?.over_rf)}`}>{r.overRf(f.signedPct(run.cash?.over_rf ?? null, 2))}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.costsNote}</SectionNote>
    </Card>
  )
}

function Factors({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.risk
  const rows = runsOf(data, CORE).filter((x) => x.factors)
  const names = ['Mkt-RF', 'MOM', 'STR']
  return (
    <Card title={r.factorsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              <th scope="col" className={TH}>{r.spyBeta}</th>
              {names.map((n) => (
                <th key={n} scope="col" className={TH}>{r.factorNames[n] ?? n}</th>
              ))}
              <th scope="col" className={TH}>{r.alpha}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((run) => {
              const fit = run.factors as NonNullable<ChecksRun['factors']>
              return (
                <tr key={run.id} className="border-b border-line/40 last:border-0">
                  <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, run.id)}</th>
                  <td className={`${TD} text-ink-2`}>{f.num(run.beta_to_spy, 3)}</td>
                  {names.map((n) => {
                    const b = fit.betas[n]
                    const strong = b != null && Math.abs(b.t) >= 2
                    return (
                      <td key={n} className={`${TD} ${strong ? 'font-semibold text-ink' : 'text-ink-2'}`}>
                        {f.num(b?.beta ?? null, 3)}
                        <div className="text-xs font-normal text-muted">t = {f.num(b?.t ?? null, 1)}</div>
                      </td>
                    )
                  })}
                  <td className={`${TD} ${Math.abs(fit.alpha_t) >= 2 ? 'font-semibold text-ink' : 'text-ink-2'}`}>
                    {f.signedPct(fit.alpha_annual, 2)}
                    <div className="text-xs font-normal text-muted">t = {f.num(fit.alpha_t, 1)}</div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.factorsNote}</SectionNote>
    </Card>
  )
}

function Liquidity({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.risk
  const rows = runsOf(data, CORE).filter((x) => x.liquidity)
  if (rows.length === 0) return null
  const names = ['Mkt-RF', 'MOM', 'LIQ_V']
  return (
    <Card title={r.liqTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {names.map((n) => (
                <th key={n} scope="col" className={TH}>{r.factorNames[n] ?? n}</th>
              ))}
              <th scope="col" className={TH}>{r.alpha}</th>
              <th scope="col" className={TH}>{r.months}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((run) => {
              const fit = run.liquidity as NonNullable<ChecksRun['liquidity']>
              return (
                <tr key={run.id} className="border-b border-line/40 last:border-0">
                  <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, run.id)}</th>
                  {names.map((n) => {
                    const b = fit.betas[n]
                    const strong = b != null && Math.abs(b.t) >= 2
                    return (
                      <td key={n} className={`${TD} ${strong ? 'font-semibold text-ink' : 'text-ink-2'}`}>
                        {f.num(b?.beta ?? null, 3)}
                        <div className="text-xs font-normal text-muted">t = {f.num(b?.t ?? null, 1)}</div>
                      </td>
                    )
                  })}
                  <td className={`${TD} ${Math.abs(fit.alpha_t) >= 2 ? 'font-semibold text-ink' : 'text-ink-2'}`}>
                    {f.signedPct(fit.alpha_annual, 2)}
                    <div className="text-xs font-normal text-muted">t = {f.num(fit.alpha_t, 1)}</div>
                  </td>
                  <td className={`${TD} text-ink-2`}>{f.num(fit.n_obs, 0)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.liqNote}</SectionNote>
    </Card>
  )
}

function Crises({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.risk
  const rows = runsOf(data, CORE).filter((x) => x.flags)
  const flags = FLAGS.filter((k) => data.benchmark.flags[k])
  return (
    <Card title={r.crisesTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted">
              <th scope="col" className="pb-1 pr-4 font-medium" />
              {flags.map((k) => (
                <th key={k} scope="colgroup" colSpan={2} className="border-b border-line px-2 pb-1 text-center font-medium">
                  {r.flags[k] ?? k}
                  <div className="font-normal">{r.flagDays(f.pct(data.benchmark.flags[k]?.share ?? null, 0))}</div>
                </th>
              ))}
            </tr>
            <tr className="border-b border-line text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {flags.flatMap((k) => [r.yearly, r.sharpe].map((label) => (
                <th key={`${k}${label}`} scope="col" className={TH}>{label}</th>
              )))}
            </tr>
          </thead>
          <tbody>
            {[...rows.map((x) => ({ id: x.id, name: variantName(t, x.id), get: (k: string) => x.flags?.[k]?.returns.inside })),
              { id: 'spy', name: r.market, get: (k: string) => data.benchmark.flags[k]?.returns.inside }].map((row) => (
              <tr key={row.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{row.name}</th>
                {flags.flatMap((k) => {
                  const s = row.get(k)
                  return [
                    <td key={`${k}a`} className={`${TD} ${signClass(s?.annual_return)}`}>{f.signedPct(s?.annual_return ?? null, 1)}</td>,
                    <td key={`${k}s`} className={`${TD} ${signClass(s?.sharpe)}`}>{f.num(s?.sharpe ?? null)}</td>,
                  ]
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.crisesNote}</SectionNote>
    </Card>
  )
}

export function RiskTab({ data }: { data: ResearchChecks }) {
  return (
    <div className="space-y-5">
      <Shape data={data} />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Rolling data={data} />
        <Crises data={data} />
      </div>
      <Drawdowns data={data} />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Costs data={data} />
        <div className="space-y-5">
          <Factors data={data} />
          <Liquidity data={data} />
        </div>
      </div>
    </div>
  )
}
