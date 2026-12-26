// Typed client for the FastAPI backend.

const BASE = import.meta.env.VITE_API_URL ?? '/api'

export type ParamValue = number | string | boolean | null

export interface StrategyInfo {
  name: string
  description: string
  params: Record<string, ParamValue>
  min_tickers: number
}

export interface Point {
  date: string
  equity: number
  drawdown: number
}

export type Metrics = Record<string, number | null>

export interface BacktestSummary {
  id: number
  strategy: string
  params: Record<string, ParamValue>
  tickers: string[]
  start_date: string
  end_date: string
  cost_rate: number
  metrics: Metrics
  created_at: string | null
}

export interface BacktestDetail extends BacktestSummary {
  points: Point[]
  benchmark: Point[] | null
  benchmark_metrics: Metrics | null
}

export interface BacktestRequest {
  strategy: string
  tickers: string[]
  start: string
  end: string
  params: Record<string, ParamValue>
  cost_rate: number
  risk_free_rate: number
  benchmark: string | null
}

export interface PairRow {
  pair: string
  asset_a: string
  asset_b: string
  correlation: number
  coint_pvalue: number
  hedge_ratio: number
  half_life: number | null
}

export interface PairScanResult {
  pairs: PairRow[]
  skipped: string[]
}

// ---------------------------------------------------------- paper bots

export interface BotSummary {
  name: string
  last_date: string | null
  equity: number | null
  open_pairs: number | null
  updated_at: string | null
}

export interface BotEquityPoint {
  date: string
  equity: number
  cash: number
  gross_exposure: number
  open_pairs: number
}

export interface BotFill {
  order_date: string
  fill_date: string
  ticker: string
  qty: number
  price: number
  cost: number
}

export interface BotTrade {
  pair: string
  /** the day the exit was decided: the date of its event */
  close_date: string
  entry_date: string
  exit_date: string
  pnl: number
}

export interface BotEvent {
  date: string
  pair: string
  event: string
  z: number | null
  detail: string | null
}

export interface BotOpenPair {
  pair: string
  /** +1 = long spread (long A, short B), -1 = short spread */
  pos: 1 | -1
  shares_a: number
  shares_b: number
  entry_date: string | null
}

export interface BotPendingOrder {
  ticker: string
  qty: number
  order_date: string
}

export interface BotStatus {
  name: string
  last_date: string | null
  updated_at: string | null
  cash: number
  positions: Record<string, number>
  pending_orders: BotPendingOrder[]
  days_in_period: number
  pairs: string[]
  open_pairs: BotOpenPair[]
  config: BotConfig
}

/** Mirrors quantlab.bot.BotConfig (ticker maps replaced by universe_size). */
export interface BotConfig {
  universe_size: number
  capital: number
  cost_rate: number
  formation_days: number
  reselect_every: number
  top_k: number
  max_pvalue: number
  half_life_range: [number, number]
  max_pairs_per_stock: number
  entry_z: number
  exit_z: number
  stop_z: number | null
  break_monitor: boolean
  monitor_thresholds: Record<string, number> | null
  break_votes: number
  min_order_value: number
}

// ------------------------------------------------------------ research
// Mirrors reports/research.json (python -m studies.research).

export interface ResearchVariant {
  id: string
  correction: 'none' | 'bh' | 'bonferroni'
  monitor: boolean
  risk_exits: number
  sharpe_net: number | null
  /** 95% block-bootstrap interval of the net Sharpe ratio: [low, high] */
  sharpe_net_ci: (number | null)[]
  sharpe_gross: number | null
  cagr: number | null
  total_return: number | null
  volatility: number | null
  max_drawdown: number | null
  beta_to_spy: number | null
  avg_gross_exposure: number | null
  annual_turnover: number | null
  yearly: Record<string, number | null>
  /** Weekly growth of 1 dollar, aligned with ResearchReport.dates */
  equity: (number | null)[]
}

export interface ResearchPairPeriod {
  period_start: string
  n_tested: number
  n_raw: number
  n_bh: number
  n_bonferroni: number
  n_selected_raw: number
  n_selected_bh: number
  raw_selected_not_bh: number
}

export interface ResearchReport {
  meta: {
    generated_at: string
    data_start: string
    data_end: string
    trading_start: string
    trading_end: string
    n_tickers: number
  }
  protocol: { primary: string; alpha: number; variants: { id: string; correction: string; monitor: boolean }[] }
  dates: string[]
  variants: ResearchVariant[]
  benchmark: {
    sharpe_net: number | null
    cagr: number | null
    max_drawdown: number | null
    total_return: number | null
    equity: (number | null)[]
  }
  pairs: {
    periods: ResearchPairPeriod[]
    summary: {
      n_periods: number
      avg_tested: number | null
      avg_by_luck_alone: number | null
      avg_raw: number | null
      avg_bh: number | null
      avg_bonferroni: number | null
      avg_selected_raw: number | null
      avg_selected_bh: number | null
      periods_without_bh_pairs: number
      share_raw_selected_not_bh: number | null
    }
  }
  coverage: { avg_members_tradable: number | null; min_members_tradable: number | null }
  verdict: 'edge' | 'no_evidence' | 'negative' | 'no_trades'
}

// Mirrors reports/research_extended.json (python -m studies.research_extended).

type Num = number | null

export interface ExtCostRow {
  bps: number
  sharpe: Num
  annual_return: Num
}

export interface ExtBorrowRow {
  pct: number
  sharpe: Num
  annual_return: Num
}

export interface ExtFactors {
  alpha_annual: Num
  alpha_t: Num
  betas: Record<string, { beta: Num; t: Num }>
  r2: Num
  r2_without_str: Num
  corr_str: Num
  n_obs: number
  from: string
  to: string
}

export interface ExtWindow {
  days: number
  total_return: Num
  max_drawdown: Num
}

export interface ExtVariant {
  id: string
  method: 'engle_granger' | 'distance'
  formation: number
  trading: number
  universe: 'sub_industry' | 'all'
  correction: 'none' | 'bh'
  monitor: boolean
  own_trading_start: string
  avg_pairs: Num
  sharpe_net: Num
  sharpe_net_ci: Num[]
  sharpe_gross: Num
  cagr: Num
  total_return: Num
  volatility: Num
  max_drawdown: Num
  beta_to_spy: Num
  avg_gross_exposure: Num
  annual_turnover: Num
  costs: { costs: ExtCostRow[]; borrow: ExtBorrowRow[]; base_bps: number; breakeven_bps: Num }
  capital: {
    capital_in_use: Num
    annual_return_committed: Num
    annual_return_in_use: Num
    volatility_committed: Num
    volatility_in_use: Num
  }
  legs: { long: Num; short: Num; total: Num }
  time: {
    yearly: Record<string, Num>
    halves: Record<string, { from: string; to: string; sharpe: Num; annual_return: Num }>
    trend_per_year: Num
    trend_ci: Num[]
    windows: Record<string, ExtWindow>
  }
  delisting: {
    events: number
    exposure: Num
    writedown: number
    effect: Num
    effect_total_loss: Num
    left_index_share: Num
    sensitivity?: Record<string, Num>
  }
  factors: ExtFactors | null
  sectors: { sector: string; annual_return: Num; exposure_share: Num }[] | null
  /** Weekly growth of 1 dollar, aligned with ResearchExtended.dates */
  equity: Num[]
}

export interface ExtNull {
  id: string
  compared_with: string
  model: 'ols' | 'distance'
  formation: number
  trading: number
  draws: number
  selected_net: Num
  selected_gross: Num
  random_net: Record<string, Num>
  random_gross: Record<string, Num>
  share_random_at_least_selected_net: Num
  share_random_at_least_selected_gross: Num
  hist: { counts: number[]; edges: number[] }
}

export interface ExtGridCell {
  formation: number
  entry: number
  half_life?: string
  sharpe: Num
  default: boolean
}

export interface ExtGridSummary {
  cells: number
  min: Num
  median: Num
  max: Num
  share_positive: Num
  default: Num
  default_rank: number
}

export interface ExtDepth {
  id: string
  offset: number
  avg_pairs_top: Num
  avg_pairs_deep: Num
  sharpe_top: Num
  sharpe_deep: Num
  corr_daily: Record<string, Num>
  corr_monthly: Num
  /** Weekly 1-year rolling correlation, aligned with ResearchExtended.dates (leading values are null) */
  rolling: Num[]
}

export interface ResearchExtended {
  meta: { generated_at: string; data_end: string; trading_start: string; trading_end: string; factors_end: string }
  protocol: {
    exploratory: boolean
    looks: string
    costs_bps: number[]
    borrow: number[]
    draws: number
    crises: Record<string, [string, string]>
    split: string
    deep_offset: number
  }
  dates: string[]
  variants: ExtVariant[]
  benchmark: { sharpe_net: Num; crises: Record<string, ExtWindow> }
  overlap: {
    periods: { period_start: string; n_a: number; n_b: number; shared: number; jaccard: Num }[]
    avg_a: Num
    avg_b: Num
    avg_shared: Num
    avg_jaccard: Num
    periods_with_overlap: number
  }
  depth: ExtDepth[]
  bootstrap: ExtNull[]
  grid: {
    engle_granger: { cells: ExtGridCell[]; summary: ExtGridSummary }
    distance: { cells: ExtGridCell[]; summary: ExtGridSummary }
  }
  live: {
    variant: string
    min_days: number
    band: Record<string, { windows: number } & Record<string, Num>>
    sharpe_ci: Num[]
  }
}

export type PairGroup = 'no_trade' | 'no_convergence' | 'single' | 'multi'

export interface PairGroupStat {
  share: number
  /** Gross return per pair and period, before costs */
  pnl: Num
  entries: Num
  days_in_trade: Num
  /** Share still holding a trade when the period ended */
  still_open: Num
  trip_days: Num
}

export interface PairTrend {
  slope: number
  ci: [number, number]
  p: Num
  points: number
}

export interface PairPeriod {
  period_start: string
  pairs: number
  no_trade: number
  no_convergence: number
  single: number
  multi: number
  trips: number
  trip_days: Num
  pnl: Num
}

export interface PairsVariant {
  id: string
  method: string
  formation: number
  trading: number
  universe: string
  monitor: boolean
  own_trading_start: string
  check: { ledger_gross: number; engine_gross: number }
  summary: {
    periods_per_year: number
    overall: { pairs: number; trips: number; trip_days: Num; pnl: Num }
    groups: Record<PairGroup, PairGroupStat>
    reversion: { mean: Num; share_positive: Num; observations: number }
    trend: { no_convergence: PairTrend | null; no_trade: PairTrend | null; multi: PairTrend | null; trip_days: PairTrend | null }
    halves: Record<string, { pairs: number; trips: number; trip_days: Num; pnl: Num; no_convergence: Num }>
    periods: PairPeriod[]
  }
}

export interface ResearchPairs {
  meta: { generated_at: string; data_end: string; trading_start: string; trading_end: string }
  protocol: { exploratory: boolean; variants: string[]; groups: PairGroup[]; split: string; looks: string }
  variants: PairsVariant[]
}

export interface DiagBin {
  lo: number
  hi: Num
  pairs: number
  traded: Num
  /** Share that came back to their mean, of the pairs that traded */
  converged: Num
  pnl: Num
}

export interface DiagIc {
  ic: Num
  t: Num
  periods: number
}

export interface DiagRegression {
  n: number
  periods: number
  r2: Num
  coefs: Record<string, { coef: number; t: number }>
}

export interface DiagQuality {
  pairs: number
  periods: number
  rank_bins: DiagBin[]
  p_bins?: DiagBin[]
  ic: Record<string, { pnl: DiagIc; converged: DiagIc; converged_if_traded: DiagIc }>
  half_life_vs_crossings: DiagIc
  regression: { pnl: DiagRegression; converged_if_traded: DiagRegression }
}

export interface ShiftShare {
  a: number
  b: number
  total: number
  mix: number
  rate: number
  groups: Record<PairGroup, { share_a: number; share_b: number; pnl_a: number; pnl_b: number; mix: number; rate: number }>
}

export interface RegimeStats {
  months: number
  mean: Num
  median: Num
  sharpe: Num
  negative: Num
}

export interface SectorVol {
  n: number
  bins: { lo: number; hi: number; pairs: number; pnl: number }[]
  quadratic: { linear: number; squared: number; t_squared: number; peak: Num } | null
  inverted_u: boolean
}

export interface SubIndustryLoss {
  groups: number
  pairs?: number
  best: { group: string; pnl: number; pairs: number }[]
  worst: { group: string; pnl: number; pairs: number }[]
  p_best: Num
  p_worst: Num
}

export interface DiagVariant {
  id: string
  method: string
  formation: number
  trading: number
  universe: string
  monitor: boolean
  base: string
  change: Record<string, number | string>
  sharpe_net: Num
  sharpe_net_ci: Num[]
  sharpe_gross: Num
  avg_pairs: number
  capital_in_use: Num
  groups: Record<PairGroup, PairGroupStat>
  regimes: Record<string, RegimeStats>
  crisis_vs_calm: ShiftShare | null
  halves: ShiftShare | null
  crisis_periods: number
  sector_vol: SectorVol
}

export interface ResearchDiagnostics {
  meta: { generated_at: string; data_end: string; trading_start: string; trading_end: string }
  protocol: {
    exploratory: boolean
    looks: string
    crises: Record<string, [string, string]>
    split: string
    groups: PairGroup[]
    criteria: string[]
  }
  quality: { engle_granger: DiagQuality; distance: DiagQuality }
  variants: DiagVariant[]
  benchmark: { regimes: Record<string, RegimeStats> }
  sector_vol: { engle_granger: SectorVol; distance: SectorVol }
  sub_industry: { engle_granger: SubIndustryLoss; distance: SubIndustryLoss }
}

export interface ChecksTripBlock {
  trips: number
  share: number
  days_mean: Num
  days_median: Num
  gross_mean: Num
  gross_median: Num
  net_mean: Num
  profitable_gross: Num
  profitable_net: Num
  entry_position: Num
}

export interface ChecksTrips {
  trips: number
  converged?: ChecksTripBlock
  not_converged?: ChecksTripBlock
  reasons?: Record<string, number>
  gross_mean?: Num
  net_mean?: Num
  gross_total?: Num
  net_total?: Num
  profitable_net?: Num
}

export interface ChecksShape {
  n: number
  skew: Num
  kurtosis: Num
  jb: Num
  jb_p: Num
}

export interface ChecksRisk {
  sharpe: Num
  sortino: Num
  calmar: Num
  omega: Num
  max_drawdown: Num
  cagr: Num
  volatility: Num
  active_days: Num
  daily: ChecksShape
  monthly: ChecksShape
}

export interface ChecksDrawdown {
  depth: number
  peak: string
  trough: string
  recovered: string | null
  days_down: number
  days_back: number | null
  sources: {
    trips: number
    total?: Num
    not_converged?: Num
    worst: { pair: string; group: string; entry: string; exit: string; reason: string; pnl: number }[]
    groups: { group: string; pnl: number; trips: number }[]
  }
}

export interface ChecksRolling {
  years: number
  points: [string, number][]
  first: Num
  last: Num
  min: Num
  max: Num
}

export interface ChecksCash {
  avg_rf: Num
  idle: Num
  extra: Num
  annual_return: Num
  annual_return_with_cash: Num
  over_rf: Num
}

export interface ChecksSide {
  days: number
  annual_return: Num
  volatility: Num
  sharpe: Num
}

export interface ChecksTripSide {
  trips: number
  per_year: Num
  gross_mean: Num
  converged: Num
}

export interface ChecksFlag {
  returns: Record<'inside' | 'outside', ChecksSide>
  trips: Partial<Record<'inside' | 'outside', ChecksTripSide>>
}

export interface ChecksRun {
  id: string
  group: string
  base: string
  change: Record<string, number | string>
  method: string
  formation: number
  trading: number
  universe: string
  monitor: boolean
  sharpe_net: Num
  sharpe_net_ci: Num[]
  sharpe_gross: Num
  annual_return: Num
  annual_return_gross: Num
  total_return: Num
  max_drawdown: Num
  beta_to_spy: Num
  annual_turnover: Num
  cost_share: Num
  sharpe_at_29: Num
  annual_at_29: Num
  breakeven_bps: Num
  avg_pairs: number
  capital_in_use: Num
  persistence: Num
  negative_beta: { pairs: number; negative: Num; periods_with_any: Num }
  trips: ChecksTrips
  trend: { per_year: Record<string, number>; slope: Num; ci: Num[]; points: number; mean: Num }
  fate: { trips: number; again: Num; again_day_one: Num }
  risk?: ChecksRisk
  drawdown?: ChecksDrawdown
  rolling?: ChecksRolling
  cash?: ChecksCash
  factors?: { alpha_annual: number; alpha_t: number; betas: Record<string, { beta: number; t: number }>; r2: number } | null
  liquidity?: {
    alpha_annual: number
    alpha_t: number
    betas: Record<string, { beta: number; t: number }>
    r2: number
    n_obs: number
    from: string
    to: string
  } | null
  flags?: Record<string, ChecksFlag>
}

export interface ResearchChecks {
  meta: { generated_at: string; data_end: string; trading_start: string; trading_end: string }
  protocol: {
    exploratory: boolean
    runs: number
    costs_bps: number[]
    prefilter: number
    entry_grid: number[]
    stop_grid: number[]
    min_vol: Record<string, number[]>
    crises: Record<string, [string, string]>
    flags: string[]
  }
  runs: ChecksRun[]
  benchmark: {
    risk: ChecksRisk
    rolling: ChecksRolling
    flags: Record<string, { returns: Record<'inside' | 'outside', ChecksSide>; share: number }>
  }
  overlaps: { a: string; b: string; avg_a: Num; avg_b: Num; avg_shared: Num; avg_jaccard: Num; periods_with_overlap: number }[]
  tests: Record<string, { tests?: number; flip?: number; sig?: number; sig_alt?: number; rank_corr?: number; periods?: number }>
}

export interface HistoryEra {
  from: string
  to: string
  days: number
  sharpe_net: Num
  sharpe_net_ci: Num[]
  /** Lowest and highest Sharpe of the single re-selection grids that the result blends */
  sharpe_single: Num[]
  sharpe_gross: Num
  annual_net: Num
  annual_gross: Num
  max_drawdown: Num
  volatility: Num
  avg_pairs?: Num
  avg_eligible?: Num
  trades_per_year?: Num
  converged?: Num
  trade_net_mean?: Num
  /** Sharpe at each trading cost (bps per unit traded, as text keys) and the cost that eats the era's whole return */
  costs?: { sharpe: Record<string, Num>; break_even_bps: Num }
}

export interface HistoryRule {
  id: string
  base: string
  method: string
  formation: number
  trading: number
  universe: string
  first_trade: string
  grids: number
  eras: Record<string, HistoryEra | null>
  /** The same, counting only stocks that traded on most days of their formation window */
  eras_filtered: Record<string, HistoryEra | null>
  yearly: Record<string, number>
  growth: [string, number][]
  capital_in_use: Num
  eligible: Record<string, number>
}

export interface ResearchHistory {
  meta: { generated_at: string; data_start: string; data_end: string; tickers: number; with_sub_industry: number }
  protocol: {
    exploratory: boolean
    upper_bound: boolean
    membership_from: string
    eras: { id: string; start: string | null; end: string; membership: boolean }[]
    rules: string[]
    cost_bps: number
    grids: number
    costs_bps: number[]
    max_thin: number
    renamed_recovered: number
  }
  coverage: { year: number; tickers_with_price: number; members: number | null; with_prices: number | null; share: Num }[]
  rules: HistoryRule[]
  check: Record<string, { earlier: Num; exact: Num; blend: Num; range: Num[] | null }>
}

/** `code` marks the errors the UI shows in the visitor's language; other messages come from the server as-is. */
export class ApiError extends Error {
  code?: 'network' | 'busy'
  status?: number

  constructor(message: string, code?: 'network' | 'busy', status?: number) {
    super(message)
    this.code = code
    this.status = status
  }
}

export interface SecurityHit {
  symbol: string
  name: string
  kind: 'stock' | 'etf' | 'index'
  /** Sector or category; the exchange for names found only on Yahoo. */
  group: string
}

export interface AdminSession {
  enabled: boolean
  authorized: boolean
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new ApiError('Cannot reach the API. Is the backend running?', 'network')
  }
  if (!res.ok) {
    // The proxy answers for a backend that is down; to the visitor that is the same as no connection.
    if ([502, 503, 504].includes(res.status)) {
      throw new ApiError('Cannot reach the API. Is the backend running?', 'network')
    }
    if (res.status === 429) throw new ApiError('Server busy', 'busy')
    let message = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join('; ')
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, undefined, res.status)
  }
  return res.json() as Promise<T>
}

export const api = {
  strategies: () => request<StrategyInfo[]>('/strategies'),
  runBacktest: (body: BacktestRequest) =>
    request<BacktestDetail>('/backtests', { method: 'POST', body: JSON.stringify(body) }),
  backtests: () => request<BacktestSummary[]>('/backtests'),
  backtest: (id: number) => request<BacktestDetail>(`/backtests/${id}`),
  scanPairs: (tickers: string[], start: string, end: string) =>
    request<PairScanResult>('/research/pairs', {
      method: 'POST',
      body: JSON.stringify({ tickers, start, end }),
    }),
  searchTickers: (query: string) =>
    request<SecurityHit[]>(`/tickers/search?q=${encodeURIComponent(query)}`),
  /** Which symbols have price history: true, false (unknown to Yahoo), or null (could not tell). */
  checkTickers: (symbols: string[]) =>
    request<{ results: Record<string, boolean | null> }>('/tickers/check', {
      method: 'POST',
      body: JSON.stringify({ symbols }),
    }),
  adminSession: (key?: string | null) =>
    request<AdminSession>('/admin/session', { headers: adminHeader(key) }),
  deleteBacktests: (key: string, target: { ids: number[] } | { delete_all: true }) =>
    request<{ deleted: number }>('/admin/backtests/delete', {
      method: 'POST',
      body: JSON.stringify(target),
      headers: adminHeader(key),
    }),
  research: () => request<ResearchReport>('/research'),
  researchExtended: () => request<ResearchExtended>('/research/extended'),
  researchPairs: () => request<ResearchPairs>('/research/pairs'),
  researchDiagnostics: () => request<ResearchDiagnostics>('/research/diagnostics'),
  researchChecks: () => request<ResearchChecks>('/research/checks'),
  researchHistory: () => request<ResearchHistory>('/research/history'),
  bots: () => request<BotSummary[]>('/bots'),
  bot: (name: string) => request<BotStatus>(botPath(name)),
  botEquity: (name: string) => request<BotEquityPoint[]>(botPath(name, '/equity')),
  botFills: (name: string, limit = 500) => request<BotFill[]>(botPath(name, `/fills?limit=${limit}`)),
  botTrades: (name: string, limit = 500) => request<BotTrade[]>(botPath(name, `/trades?limit=${limit}`)),
  botEvents: (name: string, limit = 500) => request<BotEvent[]>(botPath(name, `/events?limit=${limit}`)),
}

function adminHeader(key?: string | null): Record<string, string> {
  return key ? { 'X-Admin-Token': key } : {}
}

function botPath(name: string, suffix = '') {
  return `/bots/${encodeURIComponent(name)}${suffix}`
}
