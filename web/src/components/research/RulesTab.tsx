import { useI18n } from '../../i18n/context'
import type { ChecksRun, ResearchChecks } from '../../lib/api'
import { TD, TH, variantName } from '../../lib/research'
import { Card } from '../ui'
import { runOf } from '../../lib/checks'
import { RunTable, type RunRow } from './checksShared'
import { SectionNote } from './shared'

function useRows(data: ResearchChecks) {
  return (items: [string, string][]): RunRow[] =>
    items.flatMap(([id, label]) => {
      const run = runOf(data, id)
      return run ? [{ run, label }] : []
    })
}

function Overlaps({ data, pairs, title, note }: { data: ResearchChecks; pairs: [string, string][]; title: string; note?: string }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.rules
  const name = (id: string) => r.names[id] ?? variantName(t, id)
  const rows = pairs.flatMap(([a, b]) => {
    const o = data.overlaps.find((x) => x.a === a && x.b === b)
    return o ? [{ a, b, o }] : []
  })
  if (rows.length === 0) return null
  return (
    <Card title={title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              <th scope="col" className={TH}>{r.shared}</th>
              <th scope="col" className={TH}>{r.jaccard}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ a, b, o }) => (
              <tr key={`${a}${b}`} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{name(a)} · {name(b)}</th>
                <td className={`${TD} text-ink`}>{f.num(o.avg_shared, 1)} <span className="text-xs text-muted">/ {f.num(o.avg_a, 0)}</span></td>
                <td className={`${TD} text-ink-2`}>{f.num(o.avg_jaccard, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {note && <SectionNote>{note}</SectionNote>}
    </Card>
  )
}

function TestVerdicts({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.rules
  const rows = (['reverse_log', 'min_p_log', 'alpha_index'] as const).flatMap((k) => {
    const x = data.tests[k]
    return x && x.periods ? [{ k, x }] : []
  })
  if (rows.length === 0) return null
  return (
    <Card title={r.verdictsTitle}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th scope="col" className="py-2 pr-4 font-medium" />
              <th scope="col" className={TH}>{r.sig}</th>
              <th scope="col" className={TH}>{r.sigAlt}</th>
              <th scope="col" className={TH}>{r.flip}</th>
              <th scope="col" className={TH}>{r.rankCorr}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ k, x }) => (
              <tr key={k} className="border-b border-line/40 last:border-0">
                <th scope="row" className="py-2 pr-4 text-left font-normal text-ink">{r.testNames[k] ?? k}</th>
                <td className={`${TD} text-ink-2`}>{f.pct(x.sig ?? null, 1)}</td>
                <td className={`${TD} text-ink-2`}>{f.pct(x.sig_alt ?? null, 1)}</td>
                <td className={`${TD} text-ink`}>{f.pct(x.flip ?? null, 1)}</td>
                <td className={`${TD} text-ink-2`}>{f.num(x.rank_corr ?? null, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SectionNote>{r.verdictsNote}</SectionNote>
    </Card>
  )
}

function NegativeBeta({ run }: { run: ChecksRun | undefined }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.rules
  if (!run) return null
  return <p className="mt-3 text-sm text-ink-2">{r.negativeBeta(f.pct(run.negative_beta.negative, 1), f.pct(run.negative_beta.periods_with_any, 0))}</p>
}

export function RulesTab({ data }: { data: ResearchChecks }) {
  const { t, f } = useI18n()
  const r = t.research.ext.checks.rules
  const rows = useRows(data)
  const eg = r.egShort
  const d = r.dShort
  const entry = (tag: string, z: number) => `${tag} · ${r.entry(f.plain(z))}`
  const stop = (z: number) => r.stop(f.plain(z))
  const floor = (tag: string, v: number) => `${tag} · ${r.minVol(f.pct(v, 1))}`
  const sharpeCols = ['sharpe', 'range', 'at29', 'annual', 'pairs', 'trades', 'back', 'perTrade'] as const
  const entryCols = ['sharpe', 'range', 'annual', 'trades', 'perYear', 'trend', 'back', 'perTrade'] as const
  const grids = data.protocol
  const volEg = grids.min_vol.engle_granger ?? []
  const volD = grids.min_vol.distance ?? []
  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <RunTable
          title={r.pipelinesTitle}
          cols={[...sharpeCols]}
          rows={rows([['eg_raw', r.names.eg_raw ?? ''], ['eg_hl', r.names.eg_hl ?? ''], ['ssd_eg', r.names.ssd_eg ?? ''], ['d_same', r.names.d_same ?? '']])}
          note={r.pipelinesNote(grids.prefilter)}
        />
        <Overlaps
          data={data}
          title={r.overlapTitle}
          pairs={[['eg_raw', 'ssd_eg'], ['eg_raw', 'eg_hl'], ['ssd_eg', 'eg_hl'], ['eg_raw', 'd_same'], ['ssd_eg', 'd_same']]}
          note={r.overlapNote}
        />
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-2">
        <RunTable
          title={r.testsTitle}
          cols={[...sharpeCols, 'persist']}
          rows={rows([['eg_raw', r.names.eg_raw_test ?? ''], ['eg_reverse', r.names.eg_reverse ?? ''], ['eg_minp', r.names.eg_minp ?? ''], ['eg_index', r.names.eg_index ?? '']])}
          note={r.testsNote}
        />
        <TestVerdicts data={data} />
      </div>

      <RunTable
        title={r.betaTitle}
        cols={[...sharpeCols]}
        rows={rows([['eg_raw', r.names.eg_raw_beta ?? ''], ['eg_posbeta', r.names.eg_posbeta ?? ''], ['eg_equal', r.names.eg_equal ?? '']])}
        note={r.betaNote}
      >
        <NegativeBeta run={runOf(data, 'eg_raw')} />
      </RunTable>

      <RunTable
        title={r.stopTitle}
        cols={[...sharpeCols]}
        rows={rows([
          ['eg_raw', `${eg} · ${r.noStop}`], ['eg_raw_monitor', `${eg} · ${r.monitor}`],
          ...grids.stop_grid.map((z): [string, string] => [`eg_stop${z}`, `${eg} · ${stop(z)}`]),
          ['d_gatev', `${d} · ${r.noStop}`], ['d_gatev_monitor', `${d} · ${r.monitor}`],
          ...grids.stop_grid.map((z): [string, string] => [`d_stop${z}`, `${d} · ${stop(z)}`]),
        ])}
        note={r.stopNote}
      />

      <RunTable
        title={r.entryTitle}
        cols={[...entryCols]}
        rows={rows([
          ...[...grids.entry_grid].sort((a, b) => a - b).map((z): [string, string] => [z === 2 ? 'eg_raw' : `eg_entry${Math.round(z * 100)}`, entry(eg, z)]),
          ...[...grids.entry_grid].sort((a, b) => a - b).map((z): [string, string] => [z === 2 ? 'd_gatev' : `d_entry${Math.round(z * 100)}`, entry(d, z)]),
        ])}
        note={r.entryNote}
      />

      <RunTable
        title={r.volTitle}
        cols={[...sharpeCols]}
        rows={rows([
          ['eg_raw', `${eg} · ${r.noFloor}`],
          ...volEg.map((v): [string, string] => [`eg_minvol${Math.round(v * 1000)}`, floor(eg, v)]),
          ['d_gatev', `${d} · ${r.noFloor}`],
          ...volD.map((v): [string, string] => [`d_minvol${Math.round(v * 1000)}`, floor(d, v)]),
        ])}
        note={r.volNote}
      />
    </div>
  )
}
