import type { ReactNode } from 'react'
import { useI18n } from '../../i18n/context'
import type { DiagBin, DiagIc, DiagRegression, DiagVariant, ResearchDiagnostics } from '../../lib/api'
import { TD, TH, diagName, signClass } from '../../lib/research'
import { Card } from '../ui'
import { SectionNote } from './shared'

const CRITERIA = ['pvalue', 'formation_crossings', 'half_life', 'spread_std']
const AB = ['eg_raw', 'eg_cross', 'eg_raw_monitor', 'eg_cross_monitor']
const BREADTH = ['eg_raw', 'eg_top50', 'eg_top100', 'd_gatev', 'd_top50', 'd_top100']

function BinsTable({ title, bins, label }: { title: string; bins: DiagBin[]; label: (b: DiagBin) => string }) {
  const { t, f } = useI18n()
  const s = t.research.ext.selection
  return (
    <Card title={title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              <th scope="col" className={TH}>{s.colPairs}</th>
              <th scope="col" className={TH}>{s.colTraded}</th>
              <th scope="col" className={TH}>{s.colBack}</th>
              <th scope="col" className={TH}>{s.colRet}</th>
            </tr>
          </thead>
          <tbody>
            {bins.map((b) => (
              <tr key={b.lo} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink-2">{label(b)}</th>
                <td className={`${TD} text-ink-2`}>{f.num(b.pairs, 0)}</td>
                <td className={`${TD} text-ink`}>{f.pct(b.traded, 0)}</td>
                <td className={`${TD} text-ink`}>{f.pct(b.converged, 0)}</td>
                <td className={`${TD} ${signClass(b.pnl)}`}>{f.signedPct(b.pnl, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function IcCell({ ic }: { ic: DiagIc }) {
  const { f } = useI18n()
  const strong = ic.t != null && Math.abs(ic.t) >= 2
  return (
    <td className={`${TD} ${strong ? 'font-semibold text-ink' : 'text-ink-2'}`}>
      {f.num(ic.ic, 2)}
      <div className="text-xs font-normal text-muted">t = {f.num(ic.t, 1)}</div>
    </td>
  )
}

function Predict({ data }: { data: ResearchDiagnostics }) {
  const { t, f } = useI18n()
  const s = t.research.ext.selection
  const { engle_granger: eg, distance: d } = data.quality
  return (
    <Card title={s.predictTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-muted">
              <th scope="col" className="pb-1 pr-4 font-medium" />
              <th scope="colgroup" colSpan={2} className="border-b border-line pb-1 text-center font-medium">{s.egCol}</th>
              <th scope="colgroup" colSpan={2} className="border-b border-line pb-1 text-center font-medium">{s.dCol}</th>
            </tr>
            <tr className="border-b border-line text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {[s.retCol, s.backCol, s.retCol, s.backCol].map((label, i) => (
                <th key={i} scope="col" className={TH}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {CRITERIA.map((c) => (
              <tr key={c} className="border-b border-line/40">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{s.criteria[c]}</th>
                <IcCell ic={eg.ic[c].pnl} />
                <IcCell ic={eg.ic[c].converged_if_traded} />
                <IcCell ic={d.ic[c].pnl} />
                <IcCell ic={d.ic[c].converged_if_traded} />
              </tr>
            ))}
            <tr>
              <th scope="row" className="py-2 pr-4 text-left font-normal text-ink-2">{s.halfVsCross}</th>
              <td colSpan={2} className={`${TD} text-ink-2`}>{f.num(eg.half_life_vs_crossings.ic, 2)} <span className="text-xs text-muted">t = {f.num(eg.half_life_vs_crossings.t, 1)}</span></td>
              <td colSpan={2} className={`${TD} text-ink-2`}>{f.num(d.half_life_vs_crossings.ic, 2)} <span className="text-xs text-muted">t = {f.num(d.half_life_vs_crossings.t, 1)}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
      <SectionNote>{s.predictNote}</SectionNote>
    </Card>
  )
}

function Regression({ data }: { data: ResearchDiagnostics }) {
  const { t, f } = useI18n()
  const s = t.research.ext.selection
  const { engle_granger: eg, distance: d } = data.quality
  const cols: { fit: DiagRegression; key: 'pnl' | 'converged_if_traded'; method: string }[] = [
    { fit: eg.regression.pnl, key: 'pnl', method: s.egCol },
    { fit: eg.regression.converged_if_traded, key: 'converged_if_traded', method: s.egCol },
    { fit: d.regression.pnl, key: 'pnl', method: s.dCol },
    { fit: d.regression.converged_if_traded, key: 'converged_if_traded', method: s.dCol },
  ]
  return (
    <Card title={s.regTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {cols.map((c, i) => (
                <th key={i} scope="col" className={TH}>
                  {c.method}
                  <div className="font-normal">{s.outcomes[c.key]}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {CRITERIA.map((name) => (
              <tr key={name} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{s.criteria[name]}</th>
                {cols.map((c, i) => {
                  const coef = c.fit.coefs[name]
                  const strong = coef != null && Math.abs(coef.t) >= 2
                  return (
                    <td key={i} className={`${TD} ${strong ? 'font-semibold text-ink' : 'text-ink-2'}`}>
                      {coef ? f.signedPct(coef.coef, c.key === 'pnl' ? 2 : 1) : '—'}
                      <div className="text-xs font-normal text-muted">t = {coef ? f.num(coef.t, 1) : '—'}</div>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{s.regNote(eg.regression.pnl.periods)}</SectionNote>
    </Card>
  )
}

function VersionTable({ title, ids, data, note }: { title: string; ids: string[]; data: ResearchDiagnostics; note?: string }) {
  const { t, f } = useI18n()
  const s = t.research.ext.selection
  const rows = ids.map((id) => data.variants.find((v) => v.id === id)).filter((v): v is DiagVariant => !!v)
  return (
    <Card title={title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {[t.research.ext.col.afterCosts, t.research.ext.col.range, t.research.ext.col.beforeCosts, t.research.ext.col.pairs, t.research.ext.col.capital, s.neverBack].map((label) => (
                <th key={label} scope="col" className={TH}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((v) => (
              <tr key={v.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{diagName(t, v.id)}</th>
                <td className={`${TD} ${signClass(v.sharpe_net)}`}>{f.num(v.sharpe_net)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(v.sharpe_net_ci[0] ?? null)} … {f.num(v.sharpe_net_ci[1] ?? null)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(v.sharpe_gross)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(v.avg_pairs, 1)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(v.capital_in_use, 0)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(v.groups.no_convergence.share, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {note && <SectionNote>{note}</SectionNote>}
    </Card>
  )
}

export function SelectionTab({ data }: { data: ResearchDiagnostics }) {
  const { t, f } = useI18n()
  const s = t.research.ext.selection
  const { engle_granger: eg, distance: d } = data.quality
  const rankLabel = (b: DiagBin) => (b.hi == null ? `${f.num(b.lo, 0)}+` : `${f.num(b.lo, 0)}–${f.num(b.hi - 1, 0)}`)
  const pLabel = (b: DiagBin): ReactNode => (b.hi == null ? `${f.num(b.lo, 2)}+` : `${f.num(b.lo, 2)}–${f.num(b.hi, 2)}`)
  return (
    <div className="space-y-5">
      <div>
        <div className="mb-2 text-sm font-medium text-ink">{s.rankTitle}</div>
        <div className="grid items-start gap-5 xl:grid-cols-3">
          <BinsTable title={s.tables.egRank} bins={eg.rank_bins} label={rankLabel} />
          <BinsTable title={s.tables.egP} bins={eg.p_bins ?? []} label={pLabel as (b: DiagBin) => string} />
          <BinsTable title={s.tables.dRank} bins={d.rank_bins} label={rankLabel} />
        </div>
        <SectionNote>{s.rankNote}</SectionNote>
      </div>
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Predict data={data} />
        <Regression data={data} />
      </div>
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <VersionTable title={s.abTitle} ids={AB} data={data} />
        <VersionTable title={s.breadthTitle} ids={BREADTH} data={data} note={s.breadthNote} />
      </div>
    </div>
  )
}
