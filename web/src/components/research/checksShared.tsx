import { useI18n } from '../../i18n/context'
import type { ChecksRun } from '../../lib/api'
import { TD, TH, signClass } from '../../lib/research'
import { Card } from '../ui'
import { SectionNote } from './shared'

export type RunCol =
  | 'sharpe'
  | 'range'
  | 'at29'
  | 'annual'
  | 'pairs'
  | 'trades'
  | 'perYear'
  | 'trend'
  | 'back'
  | 'perTrade'
  | 'persist'

export interface RunRow {
  run: ChecksRun
  label: string
}

/** One row per run, the same measures everywhere, so the answer to each question reads off the same columns. */
export function RunTable({ title, rows, cols, note, children }: {
  title: string
  rows: RunRow[]
  cols: RunCol[]
  note?: string
  children?: React.ReactNode
}) {
  const { t, f } = useI18n()
  const c = t.research.ext.checks.col
  const label: Record<RunCol, string> = {
    sharpe: t.research.ext.col.afterCosts,
    range: t.research.ext.col.range,
    at29: c.at29,
    annual: c.annual,
    pairs: t.research.ext.col.pairs,
    trades: c.trades,
    perYear: c.perYear,
    trend: c.trend,
    back: c.back,
    perTrade: c.perTrade,
    persist: c.persist,
  }
  const cell = (run: ChecksRun, col: RunCol) => {
    switch (col) {
      case 'sharpe':
        return <td className={`${TD} font-medium ${signClass(run.sharpe_net)}`}>{f.num(run.sharpe_net)}</td>
      case 'range':
        return <td className={`${TD} text-ink-2`}>{f.num(run.sharpe_net_ci[0] ?? null)} … {f.num(run.sharpe_net_ci[1] ?? null)}</td>
      case 'at29':
        return <td className={`${TD} ${signClass(run.sharpe_at_29)}`}>{f.num(run.sharpe_at_29)}</td>
      case 'annual':
        return <td className={`${TD} ${signClass(run.annual_return)}`}>{f.signedPct(run.annual_return, 2)}</td>
      case 'pairs':
        return <td className={`${TD} text-ink-2`}>{f.num(run.avg_pairs, 1)}</td>
      case 'trades':
        return <td className={`${TD} text-ink-2`}>{f.num(run.trips.trips, 0)}</td>
      case 'perYear':
        return <td className={`${TD} text-ink-2`}>{f.num(run.trend.mean, 0)}</td>
      case 'trend':
        return (
          <td className={`${TD} text-ink-2`}>
            {f.num(run.trend.slope, 1)}
            <div className="text-xs text-muted">{f.num(run.trend.ci[0] ?? null, 1)} … {f.num(run.trend.ci[1] ?? null, 1)}</div>
          </td>
        )
      case 'back':
        return <td className={`${TD} text-ink`}>{f.pct(run.trips.converged?.share ?? null, 0)}</td>
      case 'perTrade':
        return <td className={`${TD} ${signClass(run.trips.net_mean)}`}>{f.signedPct(run.trips.net_mean ?? null, 2)}</td>
      case 'persist':
        return <td className={`${TD} text-ink-2`}>{f.pct(run.persistence, 0)}</td>
    }
  }
  return (
    <Card title={title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              {cols.map((col) => (
                <th key={col} scope="col" className={TH}>{label[col]}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ run, label: name }) => (
              <tr key={run.id} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{name}</th>
                {cols.map((col) => (
                  <Cell key={col}>{cell(run, col)}</Cell>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {children}
      {note && <SectionNote>{note}</SectionNote>}
    </Card>
  )
}

/** The cell functions above already return a <td>; this keeps the keyed list tidy. */
function Cell({ children }: { children: React.ReactNode }) {
  return <>{children}</>
}
