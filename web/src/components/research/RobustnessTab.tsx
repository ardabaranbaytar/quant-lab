import { useI18n } from '../../i18n/context'
import type { ExtGridCell, ExtGridSummary, ExtNull, ExtVariant, ResearchExtended } from '../../lib/api'
import { Card } from '../ui'
import { METHODS, TD, TH, signClass, variantName } from '../../lib/research'
import { BulletList, SectionNote, Shaded } from './shared'

const GRID_SCALE = 0.5

function GridBlock({ cells, title, formations, entries }: {
  cells: ExtGridCell[]
  title: string
  formations: number[]
  entries: number[]
}) {
  const { t, f } = useI18n()
  return (
    <div>
      <div className="mb-1 text-xs font-medium text-ink-2">{title}</div>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-line text-xs text-muted">
            <th className="py-1.5 pr-3" />
            {entries.map((e) => (
              <th key={e} scope="col" className="py-1.5 pr-3 text-right font-normal">{t.research.ext.robust.entry(f.plain(e))}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {formations.map((form) => (
            <tr key={form} className="border-b border-line/40 last:border-0">
              <th scope="row" className="py-1.5 pr-3 text-left text-xs font-normal text-muted">
                {t.research.ext.robust.years(f.num(form / 252, 0))}
              </th>
              {entries.map((e) => {
                const cell = cells.find((c) => c.formation === form && c.entry === e)
                return (
                  <Shaded
                    key={e}
                    value={cell?.sharpe ?? null}
                    scale={GRID_SCALE}
                    className={`tabular ${cell?.default ? 'font-semibold text-ink outline outline-1 -outline-offset-1 outline-accent' : 'text-ink-2'}`}
                  >
                    {f.num(cell?.sharpe ?? null)}
                  </Shaded>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Summary({ s }: { s: ExtGridSummary }) {
  const { t, f } = useI18n()
  return (
    <p className="mt-3 text-sm text-ink-2">
      {t.research.ext.robust.summary(
        s.cells, f.num(s.min), f.num(s.max), f.num(s.median), f.pct(s.share_positive, 0), s.default_rank,
      )}
    </p>
  )
}

function Grid({ data }: { data: ResearchExtended }) {
  const { t } = useI18n()
  const { engle_granger: eg, distance: dist } = data.grid
  const formations = [...new Set(eg.cells.map((c) => c.formation))].sort((a, b) => a - b)
  const entries = [...new Set(eg.cells.map((c) => c.entry))].sort((a, b) => a - b)
  const halfLives = [...new Set(eg.cells.map((c) => c.half_life ?? ''))]
  return (
    <Card title={t.research.ext.robust.gridTitle}>
      <div className="space-y-6">
        <div>
          <h3 className="mb-2 text-sm font-medium text-ink">{t.research.ext.robust.cointegrationGrid}</h3>
          <div className="grid gap-5 md:grid-cols-3">
            {halfLives.map((hl) => (
              <GridBlock
                key={hl}
                title={t.research.ext.robust.halfLife(hl)}
                cells={eg.cells.filter((c) => c.half_life === hl)}
                formations={formations}
                entries={entries}
              />
            ))}
          </div>
          <Summary s={eg.summary} />
        </div>
        <div>
          <h3 className="mb-2 text-sm font-medium text-ink">{t.research.ext.robust.distanceGrid}</h3>
          <div className="max-w-md">
            <GridBlock title={t.research.ext.robust.gridLegend} cells={dist.cells} formations={formations} entries={entries} />
          </div>
          <Summary s={dist.summary} />
        </div>
      </div>
    </Card>
  )
}

/** Histogram of the random-pairs runs with the chosen pairs' Sharpe ratio marked on it. */
function NullChart({ n }: { n: ExtNull }) {
  const { t, f } = useI18n()
  const { counts, edges } = n.hist
  const selected = n.selected_net ?? 0
  const lo = Math.min(edges[0], selected)
  const hi = Math.max(edges[edges.length - 1], selected)
  const span = hi - lo || 1
  const peak = Math.max(...counts, 1)
  const pos = (x: number) => `${((x - lo) / span) * 100}%`
  return (
    <div>
      <div className="mb-1 text-sm font-medium text-ink">{t.research.ext.robust.nullLabels[n.id] ?? n.id}</div>
      <div className="relative h-28 border-b border-line">
        {counts.map((c, i) => (
          <div
            key={edges[i]}
            className="absolute bottom-0 bg-muted/50"
            style={{ left: pos(edges[i]), width: `calc(${((edges[i + 1] - edges[i]) / span) * 100}% - 1px)`, height: `${(c / peak) * 100}%` }}
          />
        ))}
        <div className="absolute inset-y-0 w-0.5 bg-accent" style={{ left: pos(selected) }} aria-hidden />
      </div>
      <div className="mt-1 flex justify-between text-xs text-muted tabular">
        <span>{f.num(lo)}</span>
        <span className="text-accent">▲ {t.research.ext.robust.marker}</span>
        <span>{f.num(hi)}</span>
      </div>
      <p className="mt-1.5 text-sm text-ink-2">
        {t.research.ext.robust.randomResult(
          f.num(n.selected_net),
          f.num(n.random_net.q50),
          f.pct(n.share_random_at_least_selected_net, 0),
          n.draws,
        )}
      </p>
    </div>
  )
}

function RandomPairs({ data }: { data: ResearchExtended }) {
  const { t } = useI18n()
  return (
    <Card title={t.research.ext.robust.randomTitle}>
      <div className="grid gap-6 md:grid-cols-3">
        {data.bootstrap.map((n) => (
          <NullChart key={n.id} n={n} />
        ))}
      </div>
    </Card>
  )
}

function MonitorTable({ variants }: { variants: ExtVariant[] }) {
  const { t, f } = useI18n()
  const byId = new Map(variants.map((v) => [v.id, v]))
  return (
    <Card title={t.research.ext.robust.monitorTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium">{t.research.ext.col.version}</th>
              <th scope="col" className={TH}>{t.research.ext.col.off}</th>
              <th scope="col" className={TH}>{t.research.ext.col.on}</th>
            </tr>
          </thead>
          <tbody>
            {METHODS.map((id) => (
              <tr key={id} className="border-b border-line/50 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{variantName(t, id)}</th>
                {[byId.get(id), byId.get(`${id}_monitor`)].map((v, i) => (
                  <td key={i} className={`${TD} ${signClass(v?.sharpe_net)}`}>{f.num(v?.sharpe_net ?? null)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{t.research.ext.col.afterCosts}</SectionNote>
    </Card>
  )
}

export function RobustnessTab({ data }: { data: ResearchExtended }) {
  const { t } = useI18n()
  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Card title={t.research.ext.robust.settingsTitle}>
          <BulletList rows={t.research.ext.robust.settings} />
        </Card>
        <MonitorTable variants={data.variants} />
      </div>
      <Grid data={data} />
      <RandomPairs data={data} />
    </div>
  )
}
