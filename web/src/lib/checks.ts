import { useI18n } from '../i18n/context'
import type { ChecksRun, ResearchChecks } from './api'

/** The five selection rules shown on most tables (the bot's rule first), each with the break monitor off. */
export const CORE = ['eg_raw', 'eg_bh', 'd_same', 'd_gatev', 'd_all']

export function runOf(data: ResearchChecks, id: string): ChecksRun | undefined {
  return data.runs.find((r) => r.id === id)
}

export function runsOf(data: ResearchChecks, ids: string[]): ChecksRun[] {
  return ids.map((id) => runOf(data, id)).filter((r): r is ChecksRun => !!r)
}

/** A p-value for a table: "<0.001" below that, three decimals otherwise. */
export function useP() {
  const { f } = useI18n()
  return (p: number | null | undefined) => (p == null ? '—' : p < 0.001 ? `<${f.num(0.001, 3)}` : f.num(p, 3))
}
