import type { Messages } from '../i18n/en'

export const REPORTS = 'https://github.com/ardabaranbaytar/quant-lab/blob/main/reports/'
export const AXIS = { stroke: 'var(--axis)', fontSize: 11, tickLine: false, tick: { fill: 'var(--muted)' } }

/** First date of each year, thinned so labels never collide. */
export function yearTicks(dates: string[]): string[] {
  const seen = new Set<string>()
  const ticks = dates.filter((d) => !seen.has(d.slice(0, 4)) && seen.add(d.slice(0, 4)))
  const step = Math.ceil(ticks.length / 8)
  return ticks.filter((_, i) => i % step === 0)
}

/** Text colour for a number that can be good or bad: red when negative, plain otherwise. */
export const signClass = (v: number | null | undefined) => (v != null && v < 0 ? 'text-critical' : 'text-ink')

export const TH = 'py-2 pr-4 text-right font-medium'
export const TD = 'py-2 pr-4 text-right tabular'

/** The five selection rules, each shown with the break monitor off (the monitor has its own comparison). */
export const METHODS = ['eg_raw', 'eg_bh', 'd_same', 'd_gatev', 'd_all']

/** A stable colour per rule across every chart on the extended tabs. */
export const METHOD_SLOT: Record<string, number> = { eg_raw: 1, d_same: 2, d_gatev: 3, d_all: 4 }
export const methodColor = (id: string) => {
  const slot = METHOD_SLOT[id.replace(/_monitor$/, '')]
  return slot ? `var(--series-${slot})` : 'var(--muted)'
}

export function variantName(t: Messages, id: string) {
  const monitor = id.endsWith('_monitor')
  const base = monitor ? id.slice(0, -'_monitor'.length) : id
  const name = t.research.ext.methodLabels[base] ?? base
  return monitor ? `${name} ${t.research.ext.withMonitor}` : name
}

/** Name of a version on the selection tabs: the extra versions have their own, the rest reuse the method names. */
export function diagName(t: Messages, id: string) {
  return t.research.ext.selection.names[id] ?? variantName(t, id)
}
