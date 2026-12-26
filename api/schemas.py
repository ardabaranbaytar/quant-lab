"""Request/response models."""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# The API is public, so request values are bounded here rather than trusted downstream.
# Yahoo-style symbols: letters, digits and . - = ^  (BRK-B, ^GSPC, EURUSD=X); 16 = column width.
_TICKER_RE = re.compile(r"^[A-Z0-9^][A-Z0-9.\-=]{0,15}$")
MAX_SPAN_DAYS = 366 * 30
MAX_PARAMS = 20
MAX_PARAM_ABS = 10_000  # windows/thresholds: ~27 years of daily bars is far beyond any real use
MAX_PARAM_TEXT = 16


def _ticker(value: str) -> str:
    symbol = value.strip().upper()
    if not _TICKER_RE.fullmatch(symbol):
        raise ValueError(f"invalid ticker symbol {symbol[:20]!r}")
    return symbol


def _check_span(start: date, end: date) -> None:
    if (end - start).days > MAX_SPAN_DAYS:
        raise ValueError("date range is longer than 30 years")


class TickerCheckRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=50)

    @field_validator("symbols")
    @classmethod
    def normalise_symbols(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(_ticker(s) for s in v))


class TickerCheckResponse(BaseModel):
    # symbol -> True (has price history), False (Yahoo does not know it), None (could not tell)
    results: dict[str, bool | None]


class SecurityHit(BaseModel):
    symbol: str
    name: str
    kind: str  # "stock" | "etf" | "index"
    group: str  # sector / category, or the exchange for names found on Yahoo


class AdminSession(BaseModel):
    enabled: bool  # a delete key is configured on the server
    authorized: bool  # the key sent with this request is the right one


class DeleteBacktestsRequest(BaseModel):
    ids: list[int] = Field(default_factory=list, max_length=500)
    delete_all: bool = False

    @model_validator(mode="after")
    def need_a_target(self) -> DeleteBacktestsRequest:
        if not self.delete_all and not self.ids:
            raise ValueError("give ids or set delete_all")
        return self


class DeleteResult(BaseModel):
    deleted: int


class StrategyInfo(BaseModel):
    name: str
    description: str
    params: dict[str, Any]  # param name -> default value
    min_tickers: int


class BacktestRequest(BaseModel):
    strategy: str
    tickers: list[str] = Field(min_length=1, max_length=100)
    start: date
    end: date
    params: dict[str, Any] = {}
    cost_rate: float = Field(0.001, ge=0, le=0.05)
    risk_free_rate: float = Field(0.0, ge=0, le=0.2)
    benchmark: str | None = "SPY"

    @field_validator("tickers")
    @classmethod
    def normalise_tickers(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(_ticker(t) for t in v if t.strip()))

    @field_validator("benchmark")
    @classmethod
    def normalise_benchmark(cls, v: str | None) -> str | None:
        return _ticker(v) if v and v.strip() else None

    @field_validator("params")
    @classmethod
    def scalar_params(cls, v: dict[str, Any]) -> dict[str, Any]:
        if len(v) > MAX_PARAMS:
            raise ValueError(f"at most {MAX_PARAMS} params")
        for name, value in v.items():
            if len(name) > 32:
                raise ValueError("param name is too long")
            if value is None or isinstance(value, bool):
                continue
            if isinstance(value, (int, float)):
                if not math.isfinite(value) or abs(value) > MAX_PARAM_ABS:
                    raise ValueError(f"param {name!r} is out of range")
            elif isinstance(value, str):
                if len(value) > MAX_PARAM_TEXT:
                    raise ValueError(f"param {name!r} is too long")
            else:
                # ValueError on purpose: pydantic turns it into a 422, a TypeError would be a 500.
                raise ValueError(f"param {name!r} must be a number, text or null")  # noqa: TRY004
        return v

    @model_validator(mode="after")
    def limit_span(self) -> BacktestRequest:
        _check_span(self.start, self.end)
        return self


class Point(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    equity: float
    drawdown: float


class BacktestSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    strategy: str
    params: dict[str, Any]
    tickers: list[str]
    start_date: date
    end_date: date
    cost_rate: float
    metrics: dict[str, float | None]
    created_at: datetime | None = None


class BacktestDetail(BacktestSummary):
    points: list[Point]
    benchmark: list[Point] | None = None
    benchmark_metrics: dict[str, float | None] | None = None


class PairScanRequest(BaseModel):
    tickers: list[str] = Field(min_length=2, max_length=40)
    start: date
    end: date

    @field_validator("tickers")
    @classmethod
    def normalise_tickers(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(_ticker(t) for t in v))

    @model_validator(mode="after")
    def limit_span(self) -> PairScanRequest:
        _check_span(self.start, self.end)
        return self


class PairScanRow(BaseModel):
    pair: str
    asset_a: str
    asset_b: str
    correlation: float
    coint_pvalue: float
    hedge_ratio: float
    half_life: float | None


class PairScanResponse(BaseModel):
    pairs: list[PairScanRow]
    skipped: list[str]  # tickers with no price data


# ------------------------------------------------------------ paper bot


class BotSummary(BaseModel):
    name: str
    last_date: date | None
    equity: float | None
    open_pairs: int | None
    updated_at: datetime | None = None


class BotEquityPoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    equity: float
    cash: float
    gross_exposure: float
    open_pairs: int


class BotFill(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_date: date
    fill_date: date
    ticker: str
    qty: float
    price: float
    cost: float


class BotTradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    pair: str
    pos: int
    reason: str
    entry_date: date
    close_date: date
    exit_date: date
    shares_a: float
    shares_b: float
    entry_price_a: float
    entry_price_b: float
    exit_price_a: float
    exit_price_b: float
    cost: float
    pnl: float


class BotEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    pair: str
    event: str
    z: float | None
    detail: str | None


class BotOpenPair(BaseModel):
    pair: str
    pos: int
    shares_a: float
    shares_b: float
    entry_date: str | None


class BotPendingOrder(BaseModel):
    ticker: str
    qty: float
    order_date: date


class BotStatus(BaseModel):
    name: str
    last_date: date | None
    updated_at: datetime | None
    cash: float
    positions: dict[str, float]
    pending_orders: list[BotPendingOrder]  # decided on last_date, fill at the next close
    days_in_period: int                    # trading days since the last pair re-selection
    pairs: list[str]
    open_pairs: list[BotOpenPair]
    config: dict[str, Any]


# ------------------------------------------------------------- research
# Mirrors reports/research.json, written by `python -m studies.research`.


class ResearchMeta(BaseModel):
    generated_at: str
    data_start: str
    data_end: str
    trading_start: str
    trading_end: str
    n_tickers: int


class ResearchVariantSpec(BaseModel):
    id: str
    correction: Literal["none", "bh", "bonferroni"]
    monitor: bool


class ResearchProtocol(BaseModel):
    formation_days: int
    trading_days: int
    top_k: int
    max_pvalue: float
    half_life_range: list[float]
    max_pairs_per_stock: int
    entry_z: float
    exit_z: float
    stop_z: float | None
    cost_rate: float
    alpha: float
    delisting_writedown: float
    primary: str
    variants: list[ResearchVariantSpec]


class ResearchVariant(BaseModel):
    id: str
    correction: Literal["none", "bh", "bonferroni"]
    monitor: bool
    risk_exits: int
    sharpe_net: float | None
    sharpe_net_ci: list[float | None]
    sharpe_gross: float | None
    cagr: float | None
    total_return: float | None
    volatility: float | None
    max_drawdown: float | None
    beta_to_spy: float | None
    avg_gross_exposure: float | None
    annual_turnover: float | None
    yearly: dict[str, float | None]
    equity: list[float | None]  # weekly, aligned with ResearchReport.dates


class ResearchBenchmark(BaseModel):
    id: str
    sharpe_net: float | None
    cagr: float | None
    max_drawdown: float | None
    total_return: float | None
    yearly: dict[str, float | None]
    equity: list[float | None]


class ResearchPairPeriod(BaseModel):
    period_start: str
    n_tested: int
    n_raw: int
    n_bh: int
    n_bonferroni: int
    n_selected_raw: int
    n_selected_bh: int
    raw_selected_not_bh: int


class ResearchPairSummary(BaseModel):
    n_periods: int
    avg_tested: float | None
    avg_by_luck_alone: float | None
    avg_raw: float | None
    avg_bh: float | None
    avg_bonferroni: float | None
    avg_selected_raw: float | None
    avg_selected_bh: float | None
    periods_without_bh_pairs: int
    share_raw_selected_not_bh: float | None


class ResearchPairs(BaseModel):
    periods: list[ResearchPairPeriod]
    summary: ResearchPairSummary


class ResearchCoverage(BaseModel):
    avg_members_tradable: float | None
    min_members_tradable: float | None


class ResearchReport(BaseModel):
    meta: ResearchMeta
    protocol: ResearchProtocol
    dates: list[str]
    variants: list[ResearchVariant]
    benchmark: ResearchBenchmark
    pairs: ResearchPairs
    coverage: ResearchCoverage
    verdict: Literal["edge", "no_evidence", "negative", "no_trades"]


class ResearchExtended(BaseModel):
    """reports/research_extended.json (python -m studies.research_extended).

    Typed at the top level only: the sections are wide tables the Research page reads as they are.
    """

    meta: dict[str, Any]
    protocol: dict[str, Any]
    dates: list[str]
    variants: list[dict[str, Any]]
    benchmark: dict[str, Any]
    overlap: dict[str, Any]
    depth: list[dict[str, Any]]
    bootstrap: list[dict[str, Any]]
    grid: dict[str, Any]
    live: dict[str, Any]


class ResearchPairsReport(BaseModel):
    """reports/research_pairs.json (python -m studies.research_pairs): what each pair did, by period."""

    meta: dict[str, Any]
    protocol: dict[str, Any]
    variants: list[dict[str, Any]]


class ResearchHistoryReport(BaseModel):
    """reports/research_history.json (python -m studies.research_history): the rules on the longest free history, by era."""

    meta: dict[str, Any]
    protocol: dict[str, Any]
    coverage: list[dict[str, Any]]
    rules: list[dict[str, Any]]
    check: dict[str, Any]


class ResearchChecksReport(BaseModel):
    """reports/research_checks.json (python -m studies.research_checks): method, position, risk, trade and threshold checks."""

    meta: dict[str, Any]
    protocol: dict[str, Any]
    runs: list[dict[str, Any]]
    benchmark: dict[str, Any]
    overlaps: list[dict[str, Any]]
    tests: dict[str, Any]


class ResearchDiagnosticsReport(BaseModel):
    """reports/research_diagnostics.json (python -m studies.research_diagnostics): which pairs work and when."""

    meta: dict[str, Any]
    protocol: dict[str, Any]
    quality: dict[str, Any]
    variants: list[dict[str, Any]]
    benchmark: dict[str, Any]
    sector_vol: dict[str, Any]
    sub_industry: dict[str, Any]
