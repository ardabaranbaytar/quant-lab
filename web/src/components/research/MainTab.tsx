import { useMemo } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useI18n } from '../../i18n/context'
import type { ResearchReport, ResearchVariant } from '../../lib/api'
import type { Tone } from '../../lib/bot'
import { Badge } from '../bot/Badge'
import { Card } from '../ui'
import { AXIS, REPORTS, yearTicks } from '../../lib/research'
import { BulletList, ChartTooltip, Legend, Tile } from './shared'

/** One colour per version, whatever the order of the rows. */
const SLOT: Record<string, number> = { raw: 1, raw_monitor: 2, bh: 3, bh_monitor: 4 }
const color = (id: string) => `var(--series-${SLOT[id] ?? 1})`

const VERDICT_TONE: Record<ResearchReport['verdict'], Tone> = {
  edge: 'good',
  negative: 'critical',
  no_evidence: 'neutral',
  no_trades: 'neutral',
}

function Versions({ report, primary }: { report: ResearchReport; primary: ResearchVariant }) {
  const { t, f } = useI18n()
  const s = report.pairs.summary
  const th = 'py-2 pr-4 text-right font-medium'
  return (
    <Card title={t.research.versions.title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.versions.version}</th>
              <th scope="col" className={th}>{t.research.versions.afterCosts}</th>
              <th scope="col" className={th}>{t.research.versions.range}</th>
              <th scope="col" className={th}>{t.research.versions.beforeCosts}</th>
              <th scope="col" className={th}>{t.research.versions.drop}</th>
              <th scope="col" className={th}>{t.research.versions.pairsPerQuarter}</th>
              <th scope="col" className={th}>{t.research.versions.capitalInUse}</th>
            </tr>
          </thead>
          <tbody className="tabular">
            {report.variants.map((v) => {
              const [lo, hi] = v.sharpe_net_ci
              return (
                <tr key={v.id} className="border-b border-line/50">
                  <th scope="row" className="py-2.5 pr-4 text-left font-normal">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="flex items-center gap-1.5 font-medium text-ink">
                        <span aria-hidden className="h-0.5 w-3 rounded" style={{ background: color(v.id) }} />
                        {t.research.versions.labels[v.id] ?? v.id}
                      </span>
                      {v.id === primary.id && <Badge tone="info">{t.research.versions.mainBadge}</Badge>}
                      {v.id === 'raw_monitor' && <Badge tone="neutral">{t.research.versions.liveBadge}</Badge>}
                    </div>
                    <div className="mt-0.5 pl-[18px] text-xs text-muted">{t.research.versions.rules[v.id]}</div>
                  </th>
                  <td className="py-2.5 pr-4 text-right font-medium text-ink">{f.num(v.sharpe_net)}</td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">{f.num(lo)} … {f.num(hi)}</td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">{f.num(v.sharpe_gross)}</td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">{f.pct(v.max_drawdown)}</td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">
                    {f.num(v.correction === 'none' ? s.avg_selected_raw : s.avg_selected_bh, 1)}
                  </td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">{f.pct(v.avg_gross_exposure, 0)}</td>
                </tr>
              )
            })}
            <tr>
              <th scope="row" className="py-2.5 pr-4 text-left font-medium text-ink">{t.research.versions.market}</th>
              <td className="py-2.5 pr-4 text-right font-medium text-ink">{f.num(report.benchmark.sharpe_net)}</td>
              <td className="py-2.5 pr-4 text-right text-muted">—</td>
              <td className="py-2.5 pr-4 text-right text-muted">—</td>
              <td className="py-2.5 pr-4 text-right text-ink-2">{f.pct(report.benchmark.max_drawdown)}</td>
              <td className="py-2.5 pr-4 text-right text-muted">—</td>
              <td className="py-2.5 pr-4 text-right text-ink-2">{f.pct(1, 0)}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Growth({ report }: { report: ResearchReport }) {
  const { t, f } = useI18n()
  const rows = useMemo(
    () =>
      report.dates.map((date, i) => ({
        date,
        ...Object.fromEntries(report.variants.map((v) => [v.id, v.equity[i]])),
      })),
    [report],
  )
  const ticks = useMemo(() => yearTicks(report.dates), [report.dates])
  const names = Object.fromEntries(report.variants.map((v) => [v.id, t.research.versions.labels[v.id] ?? v.id]))
  const market = report.benchmark.equity[report.benchmark.equity.length - 1]

  return (
    <Card title={t.research.growth.title}>
      <div className="space-y-3">
        <Legend items={report.variants.map((v) => ({ key: v.id, label: names[v.id], stroke: color(v.id) }))} />
        <div className="h-72" role="img" aria-label={t.research.growth.title}>
          <ResponsiveContainer>
            <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="var(--grid)" vertical={false} />
              <XAxis dataKey="date" ticks={ticks} tickFormatter={(d: string) => d.slice(0, 4)} minTickGap={24} {...AXIS} />
              <YAxis {...AXIS} width={48} domain={['auto', 'auto']} tickFormatter={(v: number) => `${f.num(v, 2)}×`} />
              <ReferenceLine y={1} stroke="var(--axis)" />
              <Tooltip
                cursor={{ stroke: 'var(--muted)', strokeWidth: 1 }}
                isAnimationActive={false}
                content={(p) => (
                  <ChartTooltip
                    active={p.active}
                    label={p.label as string}
                    payload={p.payload as unknown as { dataKey: string; value: number }[]}
                    names={names}
                    format={(v) => `${f.num(v, 3)}×`}
                    title={f.longDate}
                  />
                )}
              />
              {report.variants.map((v) => (
                <Line
                  key={v.id}
                  dataKey={v.id}
                  stroke={color(v.id)}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)' }}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
        <p className="text-xs text-muted">{t.research.growth.caption(f.num(market, 1))}</p>
      </div>
    </Card>
  )
}

function LuckCheck({ report }: { report: ResearchReport }) {
  const { t, f } = useI18n()
  const s = report.pairs.summary
  const rows = useMemo(
    () =>
      report.pairs.periods.map((p) => ({
        date: p.period_start,
        raw: p.n_raw,
        corrected: p.n_bh,
        luck: Math.round(p.n_tested * report.protocol.alpha * 10) / 10,
      })),
    [report],
  )
  const ticks = useMemo(() => yearTicks(rows.map((r) => r.date)), [rows])
  const names = { raw: t.research.luck.before, corrected: t.research.luck.after, luck: t.research.luck.byLuck }
  const lines = [
    { key: 'raw', stroke: color('raw'), dashed: false },
    { key: 'corrected', stroke: color('bh'), dashed: false },
    { key: 'luck', stroke: 'var(--muted)', dashed: true },
  ]

  return (
    <Card title={t.research.luck.title}>
      <div className="space-y-3">
        <Legend items={lines.map((l) => ({ ...l, label: names[l.key as keyof typeof names] }))} />
        <div className="h-64" role="img" aria-label={t.research.luck.title}>
          <ResponsiveContainer>
            <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="var(--grid)" vertical={false} />
              <XAxis dataKey="date" ticks={ticks} tickFormatter={(d: string) => d.slice(0, 4)} minTickGap={24} {...AXIS} />
              <YAxis {...AXIS} width={36} allowDecimals={false} domain={[0, 'auto']} />
              <Tooltip
                cursor={{ stroke: 'var(--muted)', strokeWidth: 1 }}
                isAnimationActive={false}
                content={(p) => (
                  <ChartTooltip
                    active={p.active}
                    label={p.label as string}
                    payload={p.payload as unknown as { dataKey: string; value: number }[]}
                    names={names}
                    format={(v) => f.num(v, Number.isInteger(v) ? 0 : 1)}
                    title={f.longDate}
                  />
                )}
              />
              {lines.map((l) => (
                <Line
                  key={l.key}
                  dataKey={l.key}
                  stroke={l.stroke}
                  strokeWidth={2}
                  strokeDasharray={l.dashed ? '5 4' : undefined}
                  dot={false}
                  activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)' }}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
        <ul className="space-y-1 text-sm text-ink-2">
          <li>{t.research.luck.none(s.periods_without_bh_pairs, s.n_periods)}</li>
          {s.share_raw_selected_not_bh != null && (
            <li>{t.research.luck.share(f.pct(s.share_raw_selected_not_bh, 0))}</li>
          )}
        </ul>
      </div>
    </Card>
  )
}

function Failed({ report }: { report: ResearchReport }) {
  const { t, f } = useI18n()
  const off = report.variants.find((v) => v.id === 'raw')?.sharpe_net ?? null
  const on = report.variants.find((v) => v.id === 'raw_monitor')?.sharpe_net ?? null
  const items = [
    ...t.research.failed.items,
    {
      title: t.research.failed.monitor.title,
      text: t.research.failed.monitor.text(f.num(off), f.num(on)),
      report: t.research.failed.monitor.report,
    },
  ]
  return (
    <Card title={t.research.failed.title}>
      <ul className="divide-y divide-line/60">
        {items.map((item) => (
          <li key={item.title} className="py-3 first:pt-0 last:pb-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <span className="text-sm font-medium text-ink">{item.title}</span>
              <a
                href={`${REPORTS}${item.report}`}
                target="_blank"
                rel="noreferrer"
                className="text-xs text-muted hover:text-ink"
              >
                {t.research.failed.report}
              </a>
            </div>
            <p className="mt-0.5 text-sm text-ink-2">{item.text}</p>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function Limits({ report }: { report: ResearchReport }) {
  const { t, f } = useI18n()
  const years = (Date.parse(report.meta.trading_end) - Date.parse(report.meta.trading_start)) / (365.25 * 86_400_000)
  return (
    <Card title={t.research.limits.title}>
      <BulletList
        rows={[
          t.research.limits.warmup(f.longDate(report.meta.trading_start)),
          t.research.limits.survivors(f.pct(report.coverage.avg_members_tradable, 0)),
          t.research.limits.clusters,
          t.research.limits.costs,
          t.research.limits.onePath(f.num(years, 0)),
        ]}
      />
    </Card>
  )
}

function Method({ report }: { report: ResearchReport }) {
  const { t, f } = useI18n()
  return (
    <Card title={t.research.method.title}>
      <BulletList rows={[t.research.method.fixed, t.research.method.walkForward]} />
      <div className="mt-4 text-xs text-muted">{t.research.method.repeat}</div>
      <pre className="mt-1 overflow-x-auto rounded-lg bg-surface-2 px-4 py-3 text-xs text-ink">python -m studies.research</pre>
      <div className="mt-3 flex flex-wrap items-baseline justify-between gap-x-3 text-xs text-muted">
        <span>{t.research.method.data(f.longDate(report.meta.data_end), f.longDate(report.meta.generated_at))}</span>
        <a href={`${REPORTS}research.md`} target="_blank" rel="noreferrer" className="hover:text-ink">
          {t.research.method.fullReport}
        </a>
      </div>
    </Card>
  )
}

export function MainTab({ report }: { report: ResearchReport }) {
  const { t, f } = useI18n()
  const primary = report.variants.find((v) => v.id === report.protocol.primary) ?? report.variants[0]
  const s = report.pairs.summary
  const [lo, hi] = primary.sharpe_net_ci

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile
          label={t.research.answer.label}
          value={t.research.answer[report.verdict]}
          detail={t.research.answer.detail(f.num(primary.sharpe_net), f.num(lo), f.num(hi))}
          tone={VERDICT_TONE[report.verdict]}
        />
        <Tile
          label={t.research.tiles.pairs}
          value={t.research.tiles.pairsValue(f.num(s.avg_raw, 0), f.num(s.avg_bh, 1))}
          detail={t.research.tiles.pairsDetail(f.num(s.avg_tested, 0), f.num(s.avg_by_luck_alone, 0))}
        />
        <Tile
          label={t.research.tiles.drawdown}
          value={f.pct(primary.max_drawdown)}
          detail={t.research.tiles.drawdownDetail(f.pct(primary.avg_gross_exposure, 0))}
        />
        <Tile
          label={t.research.tiles.market}
          value={t.research.tiles.marketValue(f.num(report.benchmark.sharpe_net))}
          detail={t.research.tiles.marketDetail(f.pct(report.benchmark.cagr))}
        />
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Versions report={report} primary={primary} />
        <Growth report={report} />
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-2">
        <LuckCheck report={report} />
        <Failed report={report} />
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Limits report={report} />
        <Method report={report} />
      </div>
    </div>
  )
}
