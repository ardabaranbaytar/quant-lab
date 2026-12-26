import { useMemo, useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useI18n } from '../../i18n/context'
import type { PairGroup, PairTrend, PairsVariant, ResearchPairs } from '../../lib/api'
import { AXIS, TD, TH, signClass, variantName, yearTicks } from '../../lib/research'
import { Card, Segmented } from '../ui'
import { ChartTooltip, Legend, SectionNote } from './shared'

const GROUP_COLOR: Record<PairGroup, string> = {
  no_trade: 'color-mix(in srgb, var(--muted) 45%, transparent)',
  no_convergence: 'var(--critical)',
  single: 'var(--series-1)',
  multi: 'var(--series-3)',
}

function GroupsTable({ data }: { data: ResearchPairs }) {
  const { t, f } = useI18n()
  const p = t.research.ext.pairs
  const { variants } = data
  const extra: [string, (v: PairsVariant) => string, (v: PairsVariant) => string | null][] = [
    [p.notBack, (v) => f.pct(v.summary.groups.no_convergence.share / (1 - v.summary.groups.no_trade.share), 0), () => null],
    [p.stillOpen, (v) => f.pct(v.summary.groups.no_convergence.still_open, 0), () => null],
    [p.tripDays, (v) => f.num(v.summary.overall.trip_days, 1), () => null],
    [p.nextDay, (v) => f.pct(v.summary.reversion.share_positive, 0), (v) => p.nextDayDetail(v.summary.reversion.observations)],
  ]
  return (
    <Card title={p.groupsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-normal">{p.share} · {p.ret}</th>
              {variants.map((v) => (
                <th key={v.id} scope="col" className={TH}>{variantName(t, v.id)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.protocol.groups.map((g) => (
              <tr key={g} className="border-b border-line/40">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">
                  <span className="flex items-center gap-2">
                    <span aria-hidden className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: GROUP_COLOR[g] }} />
                    {p.groups[g]}
                  </span>
                  <div className="ml-[18px] max-w-xs text-xs font-normal text-muted">{p.hints[g]}</div>
                </th>
                {variants.map((v) => {
                  const stat = v.summary.groups[g]
                  return (
                    <td key={v.id} className={TD}>
                      <div className="text-ink">{f.pct(stat.share, 0)}</div>
                      <div className={`text-xs ${g === 'no_trade' ? 'text-muted' : signClass(stat.pnl)}`}>{f.signedPct(stat.pnl, 1)}</div>
                    </td>
                  )
                })}
              </tr>
            ))}
            {extra.map(([label, value, detail], i) => (
              <tr key={label} className={`border-b border-line/40 last:border-0 ${i === 0 ? 'border-t border-line' : ''}`}>
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink-2">{label}</th>
                {variants.map((v) => (
                  <td key={v.id} className={`${TD} text-ink`}>
                    {value(v)}
                    {detail(v) && <div className="text-xs text-muted">{detail(v)}</div>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{p.groupsNote}</SectionNote>
    </Card>
  )
}

function Mix({ variant, groups }: { variant: PairsVariant; groups: PairGroup[] }) {
  const { t, f } = useI18n()
  const p = t.research.ext.pairs
  const rows = variant.summary.periods
  const ticks = useMemo(() => yearTicks(rows.map((r) => r.period_start)), [rows])
  return (
    <div className="space-y-2">
      <Legend items={groups.map((g) => ({ key: g, label: p.groups[g], stroke: GROUP_COLOR[g] }))} />
      <div className="h-56" role="img" aria-label={p.mixTitle}>
        <ResponsiveContainer>
          <BarChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }} barCategoryGap={1}>
            <CartesianGrid stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="period_start" ticks={ticks} tickFormatter={(d: string) => d.slice(0, 4)} minTickGap={24} {...AXIS} />
            <YAxis {...AXIS} width={40} domain={[0, 1]} tickFormatter={(v: number) => f.pct(v, 0)} />
            <Tooltip
              cursor={{ fill: 'var(--grid)', opacity: 0.4 }}
              isAnimationActive={false}
              content={(tip) => (
                <ChartTooltip
                  active={tip.active}
                  label={tip.label as string}
                  payload={tip.payload as unknown as { dataKey: string; value: number }[]}
                  names={p.groups}
                  format={(v) => f.pct(v, 0)}
                  title={f.longDate}
                />
              )}
            />
            {groups.map((g) => (
              <Bar key={g} dataKey={g} stackId="mix" fill={GROUP_COLOR[g]} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

function TripLength({ variant }: { variant: PairsVariant }) {
  const { t, f } = useI18n()
  const p = t.research.ext.pairs
  const rows = variant.summary.periods
  const ticks = useMemo(() => yearTicks(rows.map((r) => r.period_start)), [rows])
  return (
    <div className="space-y-2">
      <div className="text-xs text-muted">{p.tripTitle}</div>
      <div className="h-44" role="img" aria-label={p.tripTitle}>
        <ResponsiveContainer>
          <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="period_start" ticks={ticks} tickFormatter={(d: string) => d.slice(0, 4)} minTickGap={24} {...AXIS} />
            <YAxis {...AXIS} width={40} domain={[0, 'auto']} tickFormatter={(v: number) => f.num(v, 0)} />
            <Tooltip
              cursor={{ stroke: 'var(--muted)', strokeWidth: 1 }}
              isAnimationActive={false}
              content={(tip) => (
                <ChartTooltip
                  active={tip.active}
                  label={tip.label as string}
                  payload={tip.payload as unknown as { dataKey: string; value: number }[]}
                  names={{ trip_days: p.tripDays }}
                  format={(v) => f.num(v, 1)}
                  title={f.longDate}
                />
              )}
            />
            <Line dataKey="trip_days" stroke="var(--series-1)" strokeWidth={2} dot={{ r: 2.5 }} connectNulls={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <SectionNote>{p.tripNote}</SectionNote>
    </div>
  )
}

function Trends({ data }: { data: ResearchPairs }) {
  const { t, f } = useI18n()
  const p = t.research.ext.pairs
  const year = data.protocol.split.slice(0, 4)
  // a slope too small to show at one decimal reads "0,0", never "-0,0"
  const signed = (v: number) => (Math.abs(v) < 0.05 ? f.num(0, 1) : `${v > 0 ? '+' : ''}${f.num(v, 1)}`)
  const trend = (tr: PairTrend | null) =>
    tr ? (
      <>
        {signed(tr.slope)}
        <div className="text-xs text-muted">{signed(tr.ci[0])} … {signed(tr.ci[1])}</div>
      </>
    ) : (
      '—'
    )
  const rows: [string, (v: PairsVariant) => ReactNode][] = [
    [p.before(year), (v) => f.pct(v.summary.halves.first?.no_convergence ?? null, 0)],
    [p.from(year), (v) => f.pct(v.summary.halves.second?.no_convergence ?? null, 0)],
    [p.trendShare, (v) => trend(v.summary.trend.no_convergence)],
    [p.trendTrip, (v) => trend(v.summary.trend.trip_days)],
  ]
  return (
    <Card title={p.trendTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {data.variants.map((v) => (
                <th key={v.id} scope="col" className={TH}>{variantName(t, v.id)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, value]) => (
              <tr key={label} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink-2">{label}</th>
                {data.variants.map((v) => (
                  <td key={v.id} className={`${TD} text-ink`}>{value(v)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{p.trendNote}</SectionNote>
    </Card>
  )
}

export function PairsTab({ data }: { data: ResearchPairs }) {
  const { t } = useI18n()
  const [pick, setPick] = useState(data.variants[0]?.id ?? '')
  const variant = data.variants.find((v) => v.id === pick) ?? data.variants[0]
  if (!variant) return null
  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <GroupsTable data={data} />
        <Card title={t.research.ext.pairs.mixTitle}>
          <div className="mb-3 overflow-x-auto">
            <Segmented value={variant.id} onChange={setPick} options={data.variants.map((v) => ({ value: v.id, label: variantName(t, v.id) }))} />
          </div>
          <div className="space-y-5">
            <Mix variant={variant} groups={data.protocol.groups} />
            <TripLength variant={variant} />
          </div>
        </Card>
      </div>
      <Trends data={data} />
    </div>
  )
}
