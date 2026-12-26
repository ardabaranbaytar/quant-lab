import { useI18n } from '../../i18n/context'
import type { DiagVariant, ResearchDiagnostics, ShiftShare, SubIndustryLoss } from '../../lib/api'
import { TD, TH, signClass, variantName } from '../../lib/research'
import { Card } from '../ui'
import { SectionNote, Shaded } from './shared'

const TABLE1 = ['eg_raw_monitor', 'eg_raw', 'eg_bh', 'd_same', 'd_gatev', 'd_all']
const SHIFT = ['eg_raw_monitor', 'eg_raw', 'd_gatev', 'd_all']
const REGIMES = ['normal', 'covid', 'rates2022']
const NUMBERS = ['mean', 'median', 'sharpe', 'negative'] as const

function pick(data: ResearchDiagnostics, ids: string[]): DiagVariant[] {
  return ids.map((id) => data.variants.find((v) => v.id === id)).filter((v): v is DiagVariant => !!v)
}

function Table1({ data }: { data: ResearchDiagnostics }) {
  const { t, f } = useI18n()
  const r = t.research.ext.regimes
  const labels = { mean: r.mean, median: r.median, sharpe: r.sharpe, negative: r.negative }
  const rows = [...pick(data, TABLE1).map((v) => ({ id: v.id, name: variantName(t, v.id), regimes: v.regimes })),
    { id: 'spy', name: r.market, regimes: data.benchmark.regimes }]
  const regimeName = (k: string) => (k === 'normal' ? r.normal : (r.crises[k] ?? k))
  const first = rows[0]?.regimes
  return (
    <Card title={r.table1Title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted">
              <th scope="col" className="pb-1 pr-4 font-medium" />
              {REGIMES.map((k) => (
                <th key={k} scope="colgroup" colSpan={4} className="border-b border-line px-2 pb-1 text-center font-medium">
                  {regimeName(k)}
                  <div className="font-normal">{r.months(first?.[k]?.months ?? 0)}</div>
                </th>
              ))}
            </tr>
            <tr className="border-b border-line text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {REGIMES.flatMap((k) => NUMBERS.map((n) => (
                <th key={`${k}${n}`} scope="col" className={TH}>{labels[n]}</th>
              )))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{row.name}</th>
                {REGIMES.flatMap((k) => {
                  const s = row.regimes[k]
                  return [
                    <td key={`${k}m`} className={`${TD} ${signClass(s?.mean)}`}>{f.signedPct(s?.mean, 2)}</td>,
                    <td key={`${k}d`} className={`${TD} ${signClass(s?.median)}`}>{f.signedPct(s?.median, 2)}</td>,
                    <td key={`${k}s`} className={`${TD} ${signClass(s?.sharpe)}`}>{f.num(s?.sharpe)}</td>,
                    <td key={`${k}n`} className={`${TD} text-ink-2`}>{f.pct(s?.negative, 0)}</td>,
                  ]
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.table1Note}</SectionNote>
    </Card>
  )
}

function Shift({ title, data, pickShift, left, right }: {
  title: string
  data: ResearchDiagnostics
  pickShift: (v: DiagVariant) => ShiftShare | null
  left: string
  right: string
}) {
  const { t, f } = useI18n()
  const r = t.research.ext.regimes
  const rows = pick(data, SHIFT).map((v) => ({ v, s: pickShift(v) })).filter((x): x is { v: DiagVariant; s: ShiftShare } => x.s != null)
  return (
    <Card title={title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {[`${left} · ${r.perPair}`, `${right} · ${r.perPair}`, r.change, r.mix, r.rate].map((label) => (
                <th key={label} scope="col" className={TH}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ v, s }) => (
              <tr key={v.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, v.id)}</th>
                <td className={`${TD} ${signClass(s.a)}`}>{f.signedPct(s.a, 2)}</td>
                <td className={`${TD} ${signClass(s.b)}`}>{f.signedPct(s.b, 2)}</td>
                <Shaded value={s.total} scale={0.01} className="tabular text-ink">{f.signedPct(s.total, 2)}</Shaded>
                <Shaded value={s.mix} scale={0.01} className="tabular text-ink-2">{f.signedPct(s.mix, 2)}</Shaded>
                <Shaded value={s.rate} scale={0.01} className="tabular text-ink-2">{f.signedPct(s.rate, 2)}</Shaded>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function SectorVolatility({ data }: { data: ResearchDiagnostics }) {
  const { t, f } = useI18n()
  const r = t.research.ext.regimes
  const sets = [
    { id: 'engle_granger', vol: data.sector_vol.engle_granger },
    { id: 'distance', vol: data.sector_vol.distance },
    { id: 'eg_raw', vol: data.variants.find((v) => v.id === 'eg_raw')?.sector_vol },
  ]
  return (
    <Card title={r.sectorTitle}>
      <div className="grid items-start gap-6 xl:grid-cols-3">
        {sets.map(({ id, vol }) => (
          <div key={id} className="space-y-2">
            <div className="text-sm font-medium text-ink">{r.sets[id]}</div>
            {vol && vol.bins.length > 0 ? (
              <>
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-line text-left text-xs text-muted">
                      <th scope="col" className="py-2 pr-4 font-medium">{r.volColumn}</th>
                      <th scope="col" className={TH}>{r.perPair}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {vol.bins.map((b) => (
                      <tr key={b.lo} className="border-b border-line/40 last:border-0">
                        <th scope="row" className="py-1.5 pr-4 text-left font-normal text-ink-2">{f.pct(b.lo, 0)}–{f.pct(b.hi, 0)}</th>
                        <Shaded value={b.pnl} scale={0.006} className="py-1.5 tabular text-ink">{f.signedPct(b.pnl, 2)}</Shaded>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className={`text-xs ${vol.inverted_u ? 'text-ink' : 'text-muted'}`}>
                  {vol.inverted_u ? r.invertedYes : r.invertedNo}
                  {vol.quadratic &&
                    (vol.inverted_u && vol.quadratic.peak != null
                      ? ` · ${r.peak(f.pct(vol.quadratic.peak, 0), f.num(vol.quadratic.t_squared, 1))}`
                      : ` · t = ${f.num(vol.quadratic.t_squared, 1)}`)}
                </div>
              </>
            ) : (
              <div className="text-sm text-muted">—</div>
            )}
          </div>
        ))}
      </div>
    </Card>
  )
}

function SubIndustries({ data }: { data: ResearchDiagnostics }) {
  const { t, f } = useI18n()
  const r = t.research.ext.regimes
  const sets: [string, SubIndustryLoss][] = [
    ['engle_granger', data.sub_industry.engle_granger],
    ['distance', data.sub_industry.distance],
  ]
  const list = (rows: SubIndustryLoss['best']) => (
    <ul className="space-y-1 text-sm">
      {rows.map((row) => (
        <li key={row.group} className="flex items-baseline justify-between gap-3">
          <span className="text-ink-2">{row.group}</span>
          <span className={`tabular ${signClass(row.pnl)}`}>{f.signedPct(row.pnl, 2)} <span className="text-xs text-muted">({f.num(row.pairs, 0)})</span></span>
        </li>
      ))}
    </ul>
  )
  return (
    <Card title={r.subTitle}>
      <div className="grid items-start gap-6 xl:grid-cols-2">
        {sets.map(([id, s]) => (
          <div key={id} className="space-y-3">
            <div className="text-sm font-medium text-ink">{r.subSets[id]}</div>
            <div className="grid gap-6 sm:grid-cols-2">
              <div className="space-y-1.5">
                <div className="text-xs text-muted">{r.best}</div>
                {list(s.best)}
              </div>
              <div className="space-y-1.5">
                <div className="text-xs text-muted">{r.worst}</div>
                {list(s.worst)}
              </div>
            </div>
            <div className="text-xs text-muted">{r.luck(f.pct(s.p_best, 0), f.pct(s.p_worst, 0))}</div>
          </div>
        ))}
      </div>
      <SectionNote>{r.subNote}</SectionNote>
    </Card>
  )
}

export function RegimesTab({ data }: { data: ResearchDiagnostics }) {
  const { t } = useI18n()
  const r = t.research.ext.regimes
  const year = data.protocol.split.slice(0, 4)
  return (
    <div className="space-y-5">
      <Table1 data={data} />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Shift title={r.crisisTitle} data={data} pickShift={(v) => v.crisis_vs_calm} left={r.calm} right={r.crisis} />
        <Shift title={r.halvesTitle(year)} data={data} pickShift={(v) => v.halves} left={r.before(year)} right={r.from(year)} />
      </div>
      <p className="text-xs text-muted">{r.shiftNote}</p>
      <SectorVolatility data={data} />
      <SubIndustries data={data} />
    </div>
  )
}
