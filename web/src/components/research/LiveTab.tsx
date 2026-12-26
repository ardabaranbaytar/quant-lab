import { useEffect, useState } from 'react'
import { useI18n } from '../../i18n/context'
import { api, type BotEquityPoint, type ResearchExtended } from '../../lib/api'
import { Card } from '../ui'
import { TD, TH, signClass } from '../../lib/research'
import { BulletList } from './shared'

const LENGTHS = ['63', '126', '252']

/** The live bot's track record so far, or null when there is no bot. */
function useLiveRecord(): { loaded: boolean; points: BotEquityPoint[] } {
  const [state, setState] = useState<{ loaded: boolean; points: BotEquityPoint[] }>({ loaded: false, points: [] })
  useEffect(() => {
    let cancelled = false
    api
      .bots()
      .then((bots) => (bots.length ? api.botEquity(bots[0].name) : []))
      .then((points) => !cancelled && setState({ loaded: true, points }))
      .catch(() => !cancelled && setState({ loaded: true, points: [] }))
    return () => {
      cancelled = true
    }
  }, [])
  return state
}

export function LiveTab({ data }: { data: ResearchExtended }) {
  const { t, f } = useI18n()
  const live = useLiveRecord()
  const { band, min_days: minDays } = data.live
  const days = Math.max(0, live.points.length - 1)
  const first = live.points[0]?.equity
  const last = live.points[live.points.length - 1]?.equity
  const ret = first && last ? last / first - 1 : null
  // Judge against the longest window length the live record already covers.
  const length = [...LENGTHS].reverse().find((n) => days >= Number(n))
  const range = length ? band[length] : undefined
  const inside = ret != null && range ? ret >= (range.q5 ?? -Infinity) && ret <= (range.q95 ?? Infinity) : null

  return (
    <div className="grid items-start gap-5 xl:grid-cols-2">
      <Card title={t.research.ext.live.title}>
        <BulletList rows={t.research.ext.live.rule} />
        <div className="mt-4 rounded-lg bg-surface-2 px-4 py-3 text-sm text-ink">
          <div className="mb-1 text-xs text-muted">{t.research.ext.live.status}</div>
          {!live.loaded ? (
            '…'
          ) : live.points.length === 0 ? (
            t.research.ext.live.none
          ) : length && ret != null && inside != null ? (
            t.research.ext.live.verdict(days, f.signedPct(ret, 2), inside)
          ) : (
            t.research.ext.live.tooEarly(days, minDays)
          )}
        </div>
      </Card>
      <Card title={t.research.ext.live.bandTitle}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th scope="col" className="py-2 pr-4 font-medium" />
                <th scope="col" className={TH}>{t.research.ext.live.worst}</th>
                <th scope="col" className={TH}>{t.research.ext.live.low}</th>
                <th scope="col" className={TH}>{t.research.ext.live.mid}</th>
                <th scope="col" className={TH}>{t.research.ext.live.high}</th>
                <th scope="col" className={TH}>{t.research.ext.live.best}</th>
              </tr>
            </thead>
            <tbody>
              {LENGTHS.map((n) => (
                <tr key={n} className={`border-b border-line/50 last:border-0 ${n === length ? 'bg-surface-2' : ''}`}>
                  <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{t.research.ext.live.window(Number(n))}</th>
                  {['q5', 'q25', 'q50', 'q75', 'q95'].map((q) => (
                    <td key={q} className={`${TD} ${signClass(band[n]?.[q])}`}>{f.signedPct(band[n]?.[q] ?? null, 2)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}
