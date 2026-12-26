import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { CostsTab } from '../components/research/CostsTab'
import { HistoryTab } from '../components/research/HistoryTab'
import { LiveTab } from '../components/research/LiveTab'
import { MainTab } from '../components/research/MainTab'
import { MethodsTab } from '../components/research/MethodsTab'
import { PairsTab } from '../components/research/PairsTab'
import { RegimesTab } from '../components/research/RegimesTab'
import { RiskTab } from '../components/research/RiskTab'
import { RobustnessTab } from '../components/research/RobustnessTab'
import { RulesTab } from '../components/research/RulesTab'
import { SelectionTab } from '../components/research/SelectionTab'
import { SourcesTab } from '../components/research/SourcesTab'
import { TimeTab } from '../components/research/TimeTab'
import { TradesTab } from '../components/research/TradesTab'
import { Card, ErrorBanner, Segmented, Spinner } from '../components/ui'
import { useI18n } from '../i18n/context'
import {
  ApiError,
  api,
  type ResearchChecks,
  type ResearchDiagnostics,
  type ResearchExtended,
  type ResearchHistory,
  type ResearchPairs,
  type ResearchReport,
} from '../lib/api'

const TABS = ['main', 'methods', 'robustness', 'costs', 'sources', 'time', 'pairs', 'selection', 'regimes', 'risk', 'trades', 'rules', 'history', 'live'] as const

/** The tabs that read the checks study; like the others they hide when that study is not published. */
const CHECKS_TABS: readonly string[] = ['risk', 'trades', 'rules']
const OWN_NOTE_TABS: readonly string[] = ['main', 'pairs', 'selection', 'regimes', 'history', ...CHECKS_TABS]
type Tab = (typeof TABS)[number]

const isTab = (v: string | null): v is Tab => TABS.includes(v as Tab)

export function ResearchPage() {
  const { t } = useI18n()
  const [search, setSearch] = useSearchParams()
  const [report, setReport] = useState<ResearchReport | null>(null)
  const [error, setError] = useState<Error | null>(null)
  // null while loading, 'missing' when that study has not been published
  const [ext, setExt] = useState<ResearchExtended | 'missing' | null>(null)
  const [pairs, setPairs] = useState<ResearchPairs | 'missing' | null>(null)
  const [diag, setDiag] = useState<ResearchDiagnostics | 'missing' | null>(null)
  const [checks, setChecks] = useState<ResearchChecks | 'missing' | null>(null)
  const [history, setHistory] = useState<ResearchHistory | 'missing' | null>(null)

  useEffect(() => {
    api.research().then(setReport).catch(setError)
    api.researchExtended().then(setExt).catch(() => setExt('missing'))
    api.researchPairs().then(setPairs).catch(() => setPairs('missing'))
    api.researchDiagnostics().then(setDiag).catch(() => setDiag('missing'))
    api.researchChecks().then(setChecks).catch(() => setChecks('missing'))
    api.researchHistory().then(setHistory).catch(() => setHistory('missing'))
  }, [])

  if (error) {
    if (error instanceof ApiError && error.status === 404) {
      return (
        <Card>
          <p className="py-10 text-center text-sm text-muted">{t.research.notPublished}</p>
        </Card>
      )
    }
    return <ErrorBanner error={error} />
  }
  if (!report) return <Spinner />

  const extended = ext && ext !== 'missing' ? ext : null
  const pairsData = pairs && pairs !== 'missing' ? pairs : null
  const diagData = diag && diag !== 'missing' ? diag : null
  const checksData = checks && checks !== 'missing' ? checks : null
  const historyData = history && history !== 'missing' ? history : null
  const sources: Record<Tab, unknown> = {
    main: report, methods: extended, robustness: extended, costs: extended, sources: extended, time: extended,
    pairs: pairsData, selection: diagData, regimes: diagData, risk: checksData, trades: checksData, rules: checksData, history: historyData, live: extended,
  }
  const available = (id: Tab) => sources[id] != null
  const asked = search.get('tab')
  const tab: Tab = isTab(asked) && available(asked) ? asked : 'main'
  const options = TABS.filter(available).map((id) => ({ value: id, label: t.research.ext.tabs[id] }))

  return (
    <div className="space-y-5">
      <div>
        <p className="text-sm text-ink-2">
          {t.research.scope(report.meta.trading_start.slice(0, 4), report.meta.trading_end.slice(0, 4))}
        </p>
      </div>

      {options.length > 1 && (
        <div className="overflow-x-auto pb-1">
          <Segmented
            value={tab}
            onChange={(next) => setSearch(next === 'main' ? {} : { tab: next }, { replace: true })}
            options={options}
          />
        </div>
      )}
      {(ext === null || pairs === null || diag === null || checks === null || history === null) && <Spinner />}
      {!OWN_NOTE_TABS.includes(tab) && extended && (
        <p className="text-xs text-muted">
          {t.research.ext.exploratory(
            extended.variants.length,
            extended.depth.length,
            extended.protocol.draws * extended.bootstrap.length,
            extended.grid.engle_granger.cells.length + extended.grid.distance.cells.length,
            extended.variants.filter((v) => v.factors).length,
          )}
        </p>
      )}
      {CHECKS_TABS.includes(tab) && checksData && (
        <p className="text-xs text-muted">{t.research.ext.checks.exploratory(checksData.protocol.runs)}</p>
      )}
      {tab === 'pairs' && pairsData && (
        <p className="text-xs text-muted">{t.research.ext.pairsExploratory(pairsData.variants.length)}</p>
      )}
      {(tab === 'selection' || tab === 'regimes') && diagData && (
        <p className="text-xs text-muted">
          {t.research.ext.diagExploratory(diagData.variants.length, Object.keys(diagData.quality).length)}
        </p>
      )}

      {tab === 'main' && <MainTab report={report} />}
      {extended && tab === 'methods' && <MethodsTab data={extended} />}
      {extended && tab === 'robustness' && <RobustnessTab data={extended} />}
      {extended && tab === 'costs' && <CostsTab data={extended} />}
      {extended && tab === 'sources' && <SourcesTab data={extended} />}
      {extended && tab === 'time' && <TimeTab data={extended} />}
      {pairsData && tab === 'pairs' && <PairsTab data={pairsData} />}
      {diagData && tab === 'selection' && <SelectionTab data={diagData} />}
      {diagData && tab === 'regimes' && <RegimesTab data={diagData} />}
      {checksData && tab === 'risk' && <RiskTab data={checksData} />}
      {checksData && tab === 'trades' && <TradesTab data={checksData} />}
      {checksData && tab === 'rules' && <RulesTab data={checksData} />}
      {historyData && tab === 'history' && <HistoryTab data={historyData} />}
      {extended && tab === 'live' && <LiveTab data={extended} />}
    </div>
  )
}
