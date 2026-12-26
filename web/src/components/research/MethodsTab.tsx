import { useMemo } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useI18n } from '../../i18n/context'
import type { ExtVariant, ResearchExtended } from '../../lib/api'
import { Card } from '../ui'
import { AXIS, METHODS, TH, methodColor, variantName, yearTicks } from '../../lib/research'
import { ChartTooltip, Legend, SectionNote, Tile } from './shared'

const CHART = ['eg_raw', 'd_same', 'd_gatev', 'd_all']

function MethodTable({ variants }: { variants: ExtVariant[] }) {
  const { t, f } = useI18n()
  return (
    <Card title={t.research.ext.methods.title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.version}</th>
              <th scope="col" className={TH}>{t.research.ext.col.afterCosts}</th>
              <th scope="col" className={TH}>{t.research.ext.col.range}</th>
              <th scope="col" className={TH}>{t.research.ext.col.beforeCosts}</th>
              <th scope="col" className={TH}>{t.research.ext.col.pairs}</th>
              <th scope="col" className={TH}>{t.research.ext.col.capital}</th>
            </tr>
          </thead>
          <tbody className="tabular">
            {variants.map((v) => {
              const [lo, hi] = v.sharpe_net_ci
              return (
                <tr key={v.id} className="border-b border-line/50 last:border-0">
                  <th scope="row" className="py-2.5 pr-4 text-left font-normal">
                    <div className="flex items-center gap-1.5 font-medium text-ink">
                      <span aria-hidden className="h-0.5 w-3 rounded" style={{ background: methodColor(v.id) }} />
                      {variantName(t, v.id)}
                    </div>
                    <div className="mt-0.5 pl-[18px] text-xs text-muted">
                      {t.research.ext.windows(v.formation, v.trading)}
                    </div>
                  </th>
                  <td className="py-2.5 pr-4 text-right font-medium text-ink">{f.num(v.sharpe_net)}</td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">{f.num(lo)} … {f.num(hi)}</td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">{f.num(v.sharpe_gross)}</td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">{f.num(v.avg_pairs, 1)}</td>
                  <td className="py-2.5 pr-4 text-right text-ink-2">{f.pct(v.capital.capital_in_use, 0)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.methods.explain}</SectionNote>
    </Card>
  )
}

function Growth({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const shown = data.variants.filter((v) => CHART.includes(v.id))
  const rows = useMemo(
    () => data.dates.map((date, i) => ({ date, ...Object.fromEntries(shown.map((v) => [v.id, v.equity[i]])) })),
    [data.dates, shown],
  )
  const ticks = useMemo(() => yearTicks(data.dates), [data.dates])
  const names = Object.fromEntries(shown.map((v) => [v.id, variantName(t, v.id)]))
  return (
    <Card title={t.research.ext.methods.growth}>
      <div className="space-y-3">
        <Legend items={shown.map((v) => ({ key: v.id, label: names[v.id], stroke: methodColor(v.id) }))} />
        <div className="h-72" role="img" aria-label={t.research.ext.methods.growth}>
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
              {shown.map((v) => (
                <Line
                  key={v.id}
                  dataKey={v.id}
                  stroke={methodColor(v.id)}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--surface)' }}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </Card>
  )
}

function SamePairs({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const o = data.overlap
  return (
    <Card title={t.research.ext.methods.sameTitle}>
      <div className="grid gap-3 sm:grid-cols-3">
        <Tile label={t.research.ext.methods.cointegration} value={f.num(o.avg_a, 1)} detail={t.research.ext.methods.perPeriod} />
        <Tile label={t.research.ext.methods.distance} value={f.num(o.avg_b, 1)} detail={t.research.ext.methods.perPeriod} />
        <Tile label={t.research.ext.methods.shared} value={f.num(o.avg_shared, 2)} detail={t.research.ext.methods.perPeriod} />
      </div>
      <SectionNote>{t.research.ext.methods.quarters(o.periods_with_overlap, o.periods.length)}</SectionNote>
    </Card>
  )
}

export function MethodsTab({ data }: { data: ResearchExtended }) {
  const variants = METHODS.map((id) => data.variants.find((v) => v.id === id)).filter((v): v is ExtVariant => !!v)
  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <MethodTable variants={variants} />
        <Growth data={data} />
      </div>
      <SamePairs data={data} />
    </div>
  )
}
