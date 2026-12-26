import { useState } from 'react'
import { useI18n } from '../../i18n/context'
import type { ExtVariant, ResearchExtended } from '../../lib/api'
import { Card } from '../ui'
import { METHODS, TD, TH, signClass, variantName } from '../../lib/research'
import { SectionNote } from './shared'

const SECTOR_METHODS = ['eg_raw', 'd_same', 'd_gatev', 'd_all']

function rows(data: ResearchExtended): ExtVariant[] {
  return METHODS.map((id) => data.variants.find((v) => v.id === id)).filter((v): v is ExtVariant => !!v)
}

function Legs({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  return (
    <Card title={t.research.ext.sources.legsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.version}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.long}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.short}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.total}</th>
            </tr>
          </thead>
          <tbody>
            {rows(data).map((v) => (
              <tr key={v.id} className="border-b border-line/50 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, v.id)}</th>
                <td className={`${TD} ${signClass(v.legs.long)}`}>{f.signedPct(v.legs.long, 2)}</td>
                <td className={`${TD} ${signClass(v.legs.short)}`}>{f.signedPct(v.legs.short, 2)}</td>
                <td className={`${TD} font-medium ${signClass(v.legs.total)}`}>{f.signedPct(v.legs.total, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.sources.legsNote}</SectionNote>
    </Card>
  )
}

function Sectors({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const [id, setId] = useState('eg_raw')
  const variant = data.variants.find((v) => v.id === id)
  const sectors = variant?.sectors ?? []
  const biggest = Math.max(...sectors.map((s) => Math.abs(s.annual_return ?? 0)), 1e-9)
  return (
    <Card
      title={t.research.ext.sources.sectorsTitle}
      action={
        <select aria-label={t.research.ext.sources.sectorsTitle} value={id} onChange={(e) => setId(e.target.value)} className="!w-auto">
          {SECTOR_METHODS.map((m) => (
            <option key={m} value={m}>{variantName(t, m)}</option>
          ))}
        </select>
      }
    >
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.sector}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.sectorReturn}</th>
              <th scope="col" className="w-1/3 py-2 pr-4" />
              <th scope="col" className={TH}>{t.research.ext.col.exposure}</th>
            </tr>
          </thead>
          <tbody>
            {sectors.map((s) => {
              const v = s.annual_return ?? 0
              return (
                <tr key={s.sector} className="border-b border-line/50 last:border-0">
                  <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{t.common.groups[s.sector] ?? s.sector}</th>
                  <td className={`${TD} ${signClass(v)}`}>{f.signedPct(v, 2)}</td>
                  <td className="py-2 pr-4">
                    <div className="h-2 rounded bg-surface-2">
                      <div
                        className={`h-2 rounded ${v < 0 ? 'bg-critical' : 'bg-good'}`}
                        style={{ width: `${(Math.abs(v) / biggest) * 100}%` }}
                      />
                    </div>
                  </td>
                  <td className={`${TD} text-ink-2`}>{f.pct(s.exposure_share, 0)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.sources.sectorNote}</SectionNote>
    </Card>
  )
}

function Factors({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const withFit = rows(data).filter((v) => v.factors)
  const first = withFit[0]?.factors
  const beta = (v: ExtVariant, name: string) => v.factors?.betas[name]?.beta ?? null
  return (
    <Card title={t.research.ext.sources.factorsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.version}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.alpha}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.tValue}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.market}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.momentum}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.reversal}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.explained}</th>
              <th scope="col" className={TH}>{t.research.ext.sources.withoutReversal}</th>
            </tr>
          </thead>
          <tbody>
            {withFit.map((v) => (
              <tr key={v.id} className="border-b border-line/50 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, v.id)}</th>
                <td className={`${TD} font-medium ${signClass(v.factors?.alpha_annual)}`}>{f.signedPct(v.factors?.alpha_annual ?? null, 2)}</td>
                <td className={`${TD} ${Math.abs(v.factors?.alpha_t ?? 0) >= 2 ? 'font-medium text-ink' : 'text-ink-2'}`}>{f.num(v.factors?.alpha_t ?? null)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(beta(v, 'Mkt-RF'))}</td>
                <td className={`${TD} text-ink-2`}>{f.num(beta(v, 'MOM'))}</td>
                <td className={`${TD} text-ink-2`}>{f.num(beta(v, 'STR'))}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(v.factors?.r2 ?? null, 0)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(v.factors?.r2_without_str ?? null, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {first && <SectionNote>{t.research.ext.sources.factorsNote(f.longDate(first.from), f.longDate(first.to), first.n_obs)}</SectionNote>}
    </Card>
  )
}

export function SourcesTab({ data }: { data: ResearchExtended }) {
  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Legs data={data} />
        <Sectors data={data} />
      </div>
      <Factors data={data} />
    </div>
  )
}
