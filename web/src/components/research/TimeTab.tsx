import { useMemo } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useI18n } from '../../i18n/context'
import type { ExtDepth, ExtVariant, ResearchExtended } from '../../lib/api'
import { Card } from '../ui'
import { AXIS, METHODS, TD, TH, methodColor, signClass, variantName, yearTicks } from '../../lib/research'
import { ChartTooltip, Legend, SectionNote, Shaded } from './shared'

function rows(data: ResearchExtended): ExtVariant[] {
  return METHODS.map((id) => data.variants.find((v) => v.id === id)).filter((v): v is ExtVariant => !!v)
}

function Yearly({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const variants = rows(data)
  const years = [...new Set(variants.flatMap((v) => Object.keys(v.time.yearly)))].sort()
  const split = data.protocol.split
  return (
    <Card title={t.research.ext.time.yearlyTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.year}</th>
              {variants.map((v) => (
                <th key={v.id} scope="col" className={TH}>{variantName(t, v.id)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {years.map((y) => (
              <tr key={y} className="border-b border-line/40">
                <th scope="row" className="py-1.5 pr-4 text-left font-normal text-ink-2">{y}</th>
                {variants.map((v) => (
                  <Shaded key={v.id} value={v.time.yearly[y] ?? null} scale={0.08} className="py-1.5 tabular text-ink-2">
                    {f.signedPct(v.time.yearly[y] ?? null)}
                  </Shaded>
                ))}
              </tr>
            ))}
            <tr className="border-b border-line/40">
              <th scope="row" className="pt-3 pr-4 text-left font-medium text-ink">{t.research.ext.time.firstHalf(split.slice(0, 4))}</th>
              {variants.map((v) => (
                <td key={v.id} className={`pt-3 pr-4 text-right tabular ${signClass(v.time.halves.first?.sharpe)}`}>{f.num(v.time.halves.first?.sharpe ?? null)}</td>
              ))}
            </tr>
            <tr className="border-b border-line/40">
              <th scope="row" className="py-1.5 pr-4 text-left font-medium text-ink">{t.research.ext.time.secondHalf(split.slice(0, 4))}</th>
              {variants.map((v) => (
                <td key={v.id} className={`py-1.5 pr-4 text-right tabular ${signClass(v.time.halves.second?.sharpe)}`}>{f.num(v.time.halves.second?.sharpe ?? null)}</td>
              ))}
            </tr>
            <tr>
              <th scope="row" className="py-1.5 pr-4 text-left font-medium text-ink">{t.research.ext.time.trend}</th>
              {variants.map((v) => (
                <td key={v.id} className="py-1.5 pr-4 text-right tabular text-ink-2">
                  {f.signedPct(v.time.trend_per_year, 2)}
                  <div className="text-xs text-muted">{f.signedPct(v.time.trend_ci[0] ?? null, 2)} … {f.signedPct(v.time.trend_ci[1] ?? null, 2)}</div>
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.time.trendNote}</SectionNote>
    </Card>
  )
}

function Crises({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const variants = rows(data)
  const keys = Object.keys(data.protocol.crises)
  return (
    <Card title={t.research.ext.time.crisesTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {variants.map((v) => (
                <th key={v.id} scope="col" className={TH}>{variantName(t, v.id)}</th>
              ))}
              <th scope="col" className={TH}>{t.research.ext.time.market}</th>
            </tr>
          </thead>
          <tbody>
            {keys.map((k) => (
              <tr key={k} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">
                  {t.research.ext.time.crises[k] ?? k}
                  <div className="text-xs text-muted">{f.longDate(data.protocol.crises[k][0])} – {f.longDate(data.protocol.crises[k][1])}</div>
                </th>
                {variants.map((v) => (
                  <Shaded key={v.id} value={v.time.windows[k]?.total_return ?? null} scale={0.08} className="tabular text-ink-2">
                    {f.signedPct(v.time.windows[k]?.total_return ?? null)}
                  </Shaded>
                ))}
                <td className={`${TD} ${signClass(data.benchmark.crises[k]?.total_return)}`}>{f.signedPct(data.benchmark.crises[k]?.total_return ?? null)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Depth({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const rowsData = useMemo(
    () => data.dates.map((date, i) => ({ date, ...Object.fromEntries(data.depth.map((d: ExtDepth) => [d.id, d.rolling[i]])) })),
    [data.dates, data.depth],
  )
  const ticks = useMemo(() => yearTicks(data.dates), [data.dates])
  const names = Object.fromEntries(data.depth.map((d) => [d.id, t.research.ext.time.depthRows[d.id] ?? d.id]))
  const crisisKeys = Object.keys(data.protocol.crises)
  return (
    <Card title={t.research.ext.time.depthTitle}>
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th scope="col" className="py-2 pr-4 font-medium" />
                {data.depth.map((d) => (
                  <th key={d.id} scope="col" className={TH}>{names[d.id]}</th>
                ))}
              </tr>
            </thead>
            <tbody className="tabular">
              {[
                [t.research.ext.time.pairsTop, (d: ExtDepth) => f.num(d.avg_pairs_top, 1)],
                [t.research.ext.time.pairsDeep, (d: ExtDepth) => f.num(d.avg_pairs_deep, 1)],
                [t.research.ext.time.sharpeTop, (d: ExtDepth) => f.num(d.sharpe_top)],
                [t.research.ext.time.sharpeDeep, (d: ExtDepth) => f.num(d.sharpe_deep)],
                [`${t.research.ext.time.corr} · ${t.research.ext.time.corrAll}`, (d: ExtDepth) => f.num(d.corr_daily.all)],
                ...crisisKeys.map((k) => [
                  `${t.research.ext.time.corr} · ${t.research.ext.time.crises[k] ?? k}`,
                  (d: ExtDepth) => f.num(d.corr_daily[k] ?? null),
                ] as [string, (d: ExtDepth) => string]),
                [`${t.research.ext.time.corr} · ${t.research.ext.time.corrOther}`, (d: ExtDepth) => f.num(d.corr_daily.other)],
              ].map(([label, get]) => (
                <tr key={label as string} className="border-b border-line/40 last:border-0">
                  <th scope="row" className="py-1.5 pr-4 text-left font-normal text-ink-2">{label as string}</th>
                  {data.depth.map((d) => (
                    <td key={d.id} className="py-1.5 pr-4 text-right text-ink">{(get as (d: ExtDepth) => string)(d)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="space-y-2">
          <div className="text-xs text-muted">{t.research.ext.time.rollingTitle}</div>
          <Legend items={data.depth.map((d) => ({ key: d.id, label: names[d.id], stroke: methodColor(d.id) }))} />
          <div className="h-52" role="img" aria-label={t.research.ext.time.rollingTitle}>
            <ResponsiveContainer>
              <LineChart data={rowsData} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="var(--grid)" vertical={false} />
                <XAxis dataKey="date" ticks={ticks} tickFormatter={(d: string) => d.slice(0, 4)} minTickGap={24} {...AXIS} />
                <YAxis {...AXIS} width={36} domain={[-0.2, 1]} tickFormatter={(v: number) => f.num(v, 1)} />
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
                {data.depth.map((d) => (
                  <Line key={d.id} dataKey={d.id} stroke={methodColor(d.id)} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
      <SectionNote>{t.research.ext.time.depthNote}</SectionNote>
    </Card>
  )
}

export function TimeTab({ data }: { data: ResearchExtended }) {
  return (
    <div className="space-y-5">
      <Yearly data={data} />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Crises data={data} />
        <Depth data={data} />
      </div>
    </div>
  )
}
