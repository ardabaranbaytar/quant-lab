import { useI18n } from '../../i18n/context'
import type { ExtVariant, ResearchExtended } from '../../lib/api'
import { Card } from '../ui'
import { METHODS, TD, TH, signClass, variantName } from '../../lib/research'
import { SectionNote, Shaded } from './shared'

const SCALE = 0.5

function methodRows(data: ResearchExtended): ExtVariant[] {
  return METHODS.map((id) => data.variants.find((v) => v.id === id)).filter((v): v is ExtVariant => !!v)
}

function Name({ id }: { id: string }) {
  const { t } = useI18n()
  return <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, id)}</th>
}

function CostTable({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  return (
    <Card title={t.research.ext.costs.costsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.version}</th>
              {data.protocol.costs_bps.map((b) => (
                <th key={b} scope="col" className={TH}>{t.research.ext.costs.bps(b)}</th>
              ))}
              <th scope="col" className={TH}>{t.research.ext.costs.breakEven}</th>
            </tr>
          </thead>
          <tbody>
            {methodRows(data).map((v) => (
              <tr key={v.id} className="border-b border-line/50 last:border-0">
                <Name id={v.id} />
                {v.costs.costs.map((c) => (
                  <Shaded key={c.bps} value={c.sharpe} scale={SCALE} className={`tabular ${c.bps === v.costs.base_bps ? 'font-medium text-ink' : 'text-ink-2'}`}>
                    {f.num(c.sharpe)}
                  </Shaded>
                ))}
                <td className={`${TD} text-ink-2`}>
                  {v.costs.breakeven_bps != null && v.costs.breakeven_bps > 0 ? t.research.ext.costs.bps(Math.round(v.costs.breakeven_bps * 10) / 10) : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.costs.costNote}</SectionNote>
    </Card>
  )
}

function BorrowTable({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  return (
    <Card title={t.research.ext.costs.borrowTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.version}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.noFee}</th>
              {data.protocol.borrow.map((b) => (
                <th key={b} scope="col" className={TH}>{t.research.ext.costs.perYear(f.pct(b, 1))}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {methodRows(data).map((v) => {
              const base = v.costs.costs.find((c) => c.bps === v.costs.base_bps)
              return (
                <tr key={v.id} className="border-b border-line/50 last:border-0">
                  <Name id={v.id} />
                  <Shaded value={base?.sharpe ?? null} scale={SCALE} className="tabular text-ink-2">{f.num(base?.sharpe ?? null)}</Shaded>
                  {v.costs.borrow.map((b) => (
                    <Shaded key={b.pct} value={b.sharpe} scale={SCALE} className="tabular text-ink-2">{f.num(b.sharpe)}</Shaded>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.costs.borrowNote}</SectionNote>
    </Card>
  )
}

function CapitalTable({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  return (
    <Card title={t.research.ext.costs.capitalTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.version}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.onAll}</th>
              <th scope="col" className={TH}>{t.research.ext.col.capital}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.onUse}</th>
            </tr>
          </thead>
          <tbody>
            {methodRows(data).map((v) => (
              <tr key={v.id} className="border-b border-line/50 last:border-0">
                <Name id={v.id} />
                <td className={`${TD} ${signClass(v.capital.annual_return_committed)}`}>{f.pct(v.capital.annual_return_committed, 2)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(v.capital.capital_in_use, 0)}</td>
                <td className={`${TD} ${signClass(v.capital.annual_return_in_use)}`}>{f.pct(v.capital.annual_return_in_use, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.costs.capitalNote}</SectionNote>
    </Card>
  )
}

function Delistings({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const rows = data.variants.filter((v) => v.delisting.sensitivity)
  return (
    <Card title={t.research.ext.costs.delistTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.version}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.events}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.exposure}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.lastPrice}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.shumway}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.totalLoss}</th>
              <th scope="col" className={TH}>{t.research.ext.costs.leftIndex}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((v) => (
              <tr key={v.id} className="border-b border-line/50 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{t.research.ext.costs.delistRows[v.id] ?? v.id}</th>
                <td className={`${TD} text-ink-2`}>{v.delisting.events}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(v.delisting.exposure, 1)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(v.delisting.sensitivity?.last_price ?? null)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(v.delisting.sensitivity?.shumway ?? null)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(v.delisting.sensitivity?.total_loss ?? null)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(v.delisting.left_index_share, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.costs.delistNote}</SectionNote>
    </Card>
  )
}

export function CostsTab({ data }: { data: ResearchExtended }) {
  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <CostTable data={data} />
        <BorrowTable data={data} />
      </div>
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <CapitalTable data={data} />
        <Delistings data={data} />
      </div>
    </div>
  )
}
