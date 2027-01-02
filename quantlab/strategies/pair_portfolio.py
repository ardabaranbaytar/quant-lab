"""Multi-pair statistical arbitrage with periodic pair re-selection.

Every ``trading_days`` (a quarter by default):

1. **Formation** — among stocks eligible on that date (point-in-time members
   with a full ``formation_days`` price history), test every same-group pair
   for cointegration (Engle-Granger on log prices). Keep pairs with
   p < ``max_pvalue`` (optionally corrected for the number of pairs tested,
   see ``correction``) and a mean-reversion half-life inside
   ``half_life_range``; take the best ``top_k``, each stock in at most
   ``max_pairs_per_stock`` pairs.
2. **Trading** — for the next period, trade each selected pair on the z-score
   of its spread ``log A - beta log B`` (beta, mean and std frozen from the
   formation window). Each pair gets ``1/top_k`` of capital.
3. **Risk** — an optional :class:`~quantlab.risk.BreakMonitor` closes a pair
   the moment it is flagged BROKEN and blocks entries on WARNING.

Pairs that stop cointegrating simply drop out at the next re-selection —
the main defence against *slow* breaks (a company eroding over many months).
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, fields
from functools import partial
from itertools import combinations
from typing import Any, cast

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint

from quantlab.risk.monitor import BROKEN, NORMAL, WARNING, BreakMonitor

EntryFilter = Callable[[str, str, pd.Timestamp], bool]
# A pair-selection rule: log prices of the eligible tickers over one formation window -> chosen
# pairs as a frame with PAIR_COLUMNS. See quantlab.strategies.pair_selectors.
Selector = Callable[[pd.DataFrame], pd.DataFrame]


@dataclass(frozen=True)
class SelectedPair:
    """A pair chosen in a formation window, with its frozen spread model."""

    a: str
    b: str
    group: str
    pvalue: float
    half_life: float
    beta: float
    alpha: float
    mean: float
    std: float


PAIR_COLUMNS = [f.name for f in fields(SelectedPair)]


def pairs_from_frame(frame: pd.DataFrame) -> list[SelectedPair]:
    rows: list[dict[str, Any]] = cast(list[dict[str, Any]], frame[PAIR_COLUMNS].to_dict("records"))
    return [
        SelectedPair(a=str(r["a"]), b=str(r["b"]), group=str(r["group"]),
                     **{k: float(r[k]) for k in PAIR_COLUMNS[3:]})
        for r in rows
    ]


@dataclass
class PairPortfolioResult:
    weights: pd.DataFrame
    selections: pd.DataFrame = field(default_factory=pd.DataFrame)  # one row per pair per period
    risk_exits: pd.DataFrame = field(default_factory=pd.DataFrame)  # monitor-forced exits
    # One row per period: pairs tested, passing the raw p < max_pvalue, passing the chosen
    # correction, and finally selected (after half-life, top_k and the per-stock cap).
    tests: pd.DataFrame = field(default_factory=pd.DataFrame)
    # One row per pair per period, only with ``ledger=True``: what each pair actually did (see PairTally).
    ledger: pd.DataFrame = field(default_factory=pd.DataFrame)
    # One row per trade (entry to exit), only with ``ledger=True``: when it opened and closed, how it ended
    # (``reason``) and its gross return on the pair's own capital.
    trips: pd.DataFrame = field(default_factory=pd.DataFrame)


@dataclass
class PairTally:
    """What one pair did in one trading period. Diagnostics: it reads the state machine, never steers it.

    A *convergence* is the exit rule firing, i.e. the spread coming back to its formation mean.
    Everything else that ends a trade (stop, break monitor, delisting) or leaves it open when
    the period ends is a trade that did not converge. ``pnl`` is the pair's gross return on its own
    capital, a day-by-day sum that ignores drift between rebalances and costs.
    """

    entries: int = 0
    convergences: int = 0
    forced_exits: int = 0
    delisted: int = 0
    days_in_trade: int = 0
    pnl: float = 0.0
    trip_days: list[int] = field(default_factory=list)
    reversions: list[float] = field(default_factory=list)
    entry_day: int = 0
    mode: str = "beta"  # how the two legs are sized, see :func:`leg_weights`
    trips: list[dict[str, Any]] = field(default_factory=list)  # one per trade: entry_k, exit_k, pnl, reason
    trip_pnl: float = 0.0
    is_open: bool = False

    def step(self, k: int, held: int, event: str | None, z: np.ndarray, beta: float, ret_a: float, ret_b: float) -> None:
        """Record day ``k`` after the state machine moved to position ``held`` (``ret_*`` is the next day's return)."""
        if event == "entry":
            self.entries += 1
            self.entry_day = k
            self.trip_pnl, self.is_open = 0.0, True
            if k + 1 < len(z) and np.isfinite(z[k + 1]):
                self.reversions.append(float(abs(z[k]) - abs(z[k + 1])))  # > 0: the spread moved back
        elif event == "exit":
            self.convergences += 1
            self.trip_days.append(k - self.entry_day)
        elif event in ("stop", "risk_exit"):
            self.forced_exits += 1
        elif event == "delisted":
            self.delisted += 1
        if event in ("exit", "stop", "risk_exit", "delisted") and self.is_open:
            self.trips.append({"entry_k": self.entry_day, "exit_k": k, "pnl": self.trip_pnl, "reason": event})
            self.is_open = False
        if held:
            self.days_in_trade += 1
            wa, wb = leg_weights(held, beta, 1, self.mode)
            day = wa * np.nan_to_num(ret_a) + wb * np.nan_to_num(ret_b)
            self.pnl += day
            self.trip_pnl += day

    def finish(self, k_last: int) -> None:
        """The period ended: a trade still open is closed here, as the next re-selection closes it."""
        if self.is_open:
            self.trips.append({"entry_k": self.entry_day, "exit_k": k_last, "pnl": self.trip_pnl, "reason": "period_end"})
            self.is_open = False

    def row(self, pair: SelectedPair, period_start: pd.Timestamp, crossings: int, open_at_end: bool) -> dict[str, Any]:
        return {
            "period_start": period_start, "a": pair.a, "b": pair.b, "group": pair.group, "pvalue": pair.pvalue,
            "half_life": pair.half_life, "beta": pair.beta, "spread_std": pair.std,
            "formation_crossings": crossings,
            "entries": self.entries, "convergences": self.convergences, "forced_exits": self.forced_exits,
            "delisted": self.delisted, "open_at_end": open_at_end, "days_in_trade": self.days_in_trade,
            "trip_days": float(np.mean(self.trip_days)) if self.trip_days else np.nan,
            "pnl": self.pnl,
            "reversion": float(np.mean(self.reversions)) if self.reversions else np.nan,
        }


def formation_crossings(p: SelectedPair, log_a: np.ndarray, log_b: np.ndarray) -> int:
    """How many times the pair's spread crossed its own mean in the formation window (Gatev's zero crossings)."""
    centred = log_a - p.beta * log_b - p.alpha - p.mean
    return int((np.signbit(centred[1:]) != np.signbit(centred[:-1])).sum())


def pair_zscore(p: SelectedPair, price_a: float, price_b: float) -> float:
    """z-score of the spread ``log A - beta log B - alpha`` under the frozen model."""
    spread = np.log(price_a) - p.beta * np.log(price_b) - p.alpha
    return float((spread - p.mean) / p.std)


LEG_MODES = ("beta", "equal")


def leg_weights(pos: int, beta: float, top_k: int, mode: str = "beta") -> tuple[float, float]:
    """NAV weights of legs A and B for one open pair (1/top_k of capital).

    ``beta`` sizes the legs 1 : beta, the hedge ratio of the spread (the default and the bot's rule).
    ``equal`` puts the same dollars in each leg, on the side the spread needs (opposite sides for a
    positive hedge ratio, the same side for a negative one).
    """
    if mode == "equal":
        side = 1.0 if beta >= 0 else -1.0
        return pos / 2 / top_k, -pos * side / 2 / top_k
    if mode != "beta":
        raise ValueError(f"unknown leg mode '{mode}' (use one of {LEG_MODES})")
    gross = 1 + abs(beta)
    return pos / gross / top_k, -pos * beta / gross / top_k


def next_position(
    pos: int,
    armed: bool,
    z: float,
    state: int,
    entry_z: float,
    exit_z: float,
    stop_z: float | None,
    allow_entry: Callable[[], bool] | None = None,
) -> tuple[int, bool, str | None]:
    """One day of the per-pair state machine -> ``(pos, armed, event)``.

    Shared by the backtest and the paper-trading bot so both make identical
    decisions. ``armed`` is False after a stop/veto until |z| re-enters the
    entry band. Events: entry, exit, stop, risk_exit, delisted, vetoed.
    """
    if np.isnan(z):                    # a leg stopped trading (e.g. delisted)
        return 0, armed, ("delisted" if pos else None)
    if abs(z) < entry_z:
        armed = True
    if pos != 0 and state == BROKEN:
        return 0, armed, "risk_exit"
    if pos == 0:
        if armed and state not in (BROKEN, WARNING) and abs(z) > entry_z:
            if allow_entry is None or allow_entry():
                return (-1 if z > 0 else 1), armed, "entry"
            return 0, False, "vetoed"
        return 0, armed, None
    if stop_z is not None and abs(z) > stop_z:
        return 0, False, "stop"
    if (pos == 1 and z >= -exit_z) or (pos == -1 and z <= exit_z):
        return 0, armed, "exit"
    return pos, armed, None


def _half_life(resid: np.ndarray) -> float:
    x = resid[:-1] - resid[:-1].mean()
    dy = np.diff(resid)
    slope = float((x * (dy - dy.mean())).sum() / (x**2).sum())
    return -np.log(2) / slope if -1 < slope < 0 else np.inf


CORRECTIONS = ("none", "bh", "bonferroni")
RANKINGS = ("pvalue", "crossings", "half_life")
DIRECTIONS = ("alpha", "reverse", "min_p")
TEST_INPUTS = ("log", "index")
PairFilter = Callable[[SelectedPair], bool]


def significant(pvalues: Sequence[float] | np.ndarray, alpha: float, correction: str = "none") -> np.ndarray:
    """Which p-values count as discoveries at level ``alpha`` when all of them were tested together.

    ``none``        p < alpha, every test judged on its own (about alpha of the unrelated
                    pairs pass by luck, and a formation window tests hundreds of pairs)
    ``bonferroni``  p <= alpha / m: the chance of even one false discovery stays below alpha
    ``bh``          Benjamini-Hochberg: the expected share of false discoveries among the
                    discoveries stays below alpha (less strict than Bonferroni)
    """
    if correction not in CORRECTIONS:
        raise ValueError(f"unknown correction '{correction}' (use one of {CORRECTIONS})")
    p = np.asarray(pvalues, dtype=float)
    m = len(p)
    if correction == "none" or m == 0:
        return p < alpha
    if correction == "bonferroni":
        return p <= alpha / m
    order = np.argsort(p)
    below_line = p[order] <= alpha * np.arange(1, m + 1) / m
    if not below_line.any():
        return np.zeros(m, dtype=bool)
    # Everything up to the last p-value under the line passes, even if an earlier one sits above it.
    return p <= p[order][np.flatnonzero(below_line).max()]


def _eg_pvalue(y: np.ndarray, x: np.ndarray) -> float:
    """Engle-Granger p-value; NaN when the test cannot be run (a flat series, or one that is an exact copy of the other)."""
    if not (np.ptp(y) > 0 and np.ptp(x) > 0):
        return float("nan")
    beta, alpha = np.polyfit(x, y, 1)
    if not (y - beta * x - alpha).std() > 1e-9 * y.std():  # a perfect fit: the same series up to a scale and a shift
        return float("nan")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return float(coint(y, x, maxlag=1, autolag=None)[1])
        except ValueError:  # the residual is constant: the two series are the same up to a scale and a shift
            return float("nan")


def cointegration_pvalues(
    log_px: pd.DataFrame,
    groups: dict[str, str],
    max_return_corr: float = 0.97,
    companies: dict[str, str] | None = None,
    direction: str = "alpha",
    test_input: str = "log",
) -> pd.DataFrame:
    """Engle-Granger p-value of every same-group pair in a window (columns a, b, group, pvalue).

    This is the expensive part of a selection, and it is the full list of tests the
    multiple-testing correction has to account for.

    Engle-Granger regresses one stock on the other, and the answer depends a little on which is which.
    ``direction`` picks the dependent stock: ``alpha`` the one first in the alphabet (the default),
    ``reverse`` the other one, ``min_p`` whichever gives the smaller p-value. The returned ``a`` is
    always the dependent stock, so the hedge ratio and spread built from the row follow the test.
    ``test_input`` is the series that is tested: ``log`` prices (the default) or ``index``, each price
    divided by its first price in the window (the cumulative-return index Gatev works with).

    Pairs whose daily returns correlate above ``max_return_corr`` are skipped:
    they are share classes of one company (GOOG/GOOGL, FOX/FOXA), whose
    "spread" is a technicality, not a relative-value bet. ``companies``
    (ticker -> issuer name) excludes share classes explicitly.
    """
    if direction not in DIRECTIONS:
        raise ValueError(f"unknown direction '{direction}' (use one of {DIRECTIONS})")
    if test_input not in TEST_INPUTS:
        raise ValueError(f"unknown test input '{test_input}' (use one of {TEST_INPUTS})")
    rets = log_px.diff().iloc[1:]
    series = log_px if test_input == "log" else cast(pd.DataFrame, np.exp(log_px - log_px.iloc[0]))
    by_group: dict[str, list[str]] = {}
    for t in log_px.columns:
        if t in groups:
            by_group.setdefault(groups[t], []).append(t)

    rows: list[tuple[str, str, str, float]] = []
    for group, members in by_group.items():
        for a, b in combinations(sorted(members), 2):
            if companies and companies.get(a) is not None and companies.get(a) == companies.get(b):
                continue
            if rets[a].corr(rets[b]) > max_return_corr:
                continue
            ya, yb = series[a].to_numpy(), series[b].to_numpy()
            if direction == "alpha":
                row = (a, b, group, _eg_pvalue(ya, yb))
            elif direction == "reverse":
                row = (b, a, group, _eg_pvalue(yb, ya))
            else:
                p_ab, p_ba = _eg_pvalue(ya, yb), _eg_pvalue(yb, ya)
                row = (b, a, group, p_ba) if p_ba < p_ab else (a, b, group, p_ab)
            if np.isfinite(row[3]):  # a pair that cannot be tested is not a candidate
                rows.append(row)
    return pd.DataFrame(rows, columns=["a", "b", "group", "pvalue"])


def select_pairs(
    log_px: pd.DataFrame,
    groups: dict[str, str],
    max_pvalue: float = 0.05,
    half_life_range: tuple[float, float] = (5, 60),
    top_k: int = 20,
    max_pairs_per_stock: int = 2,
    max_return_corr: float = 0.97,
    companies: dict[str, str] | None = None,
    correction: str = "none",
    pvalues: pd.DataFrame | None = None,
    rank_by: str = "pvalue",
    pair_filter: PairFilter | None = None,
) -> pd.DataFrame:
    """Rank same-group pairs in a formation window of log prices.

    A pair needs a significant cointegration p-value at level ``max_pvalue``, judged
    by ``correction`` (see :func:`significant`), and a half-life inside
    ``half_life_range``. ``pvalues`` takes the output of :func:`cointegration_pvalues`
    for this exact window, so several corrections can share one set of tests.
    ``rank_by`` orders the pairs that passed: ``"pvalue"`` (smallest first, the default) or
    ``"crossings"`` (most times the spread crossed its own mean in the formation window, as
    Gatev et al. rank; ties by p-value) or ``"half_life"`` (shortest half-life first).
    ``pair_filter(pair)`` can reject a pair before the ranking (e.g. a negative hedge ratio, a spread too
    quiet to pay its costs); the next best pair takes its place.
    """
    if rank_by not in RANKINGS:
        raise ValueError(f"unknown ranking '{rank_by}' (use one of {RANKINGS})")
    tested = (cointegration_pvalues(log_px, groups, max_return_corr, companies)
              if pvalues is None else pvalues)
    passed = tested[significant(tested["pvalue"].to_numpy(), max_pvalue, correction)]

    candidates: list[SelectedPair] = []
    crossings: dict[tuple[str, str], int] = {}
    for a, b, group, pvalue in zip(passed["a"], passed["b"], passed["group"], passed["pvalue"]):
        ya, yb = log_px[a].to_numpy(), log_px[b].to_numpy()
        beta, alpha = np.polyfit(yb, ya, 1)
        resid = ya - beta * yb - alpha
        hl = _half_life(resid)
        if not half_life_range[0] <= hl <= half_life_range[1]:
            continue
        pair = SelectedPair(
            a=str(a), b=str(b), group=str(group), pvalue=float(pvalue), half_life=hl, beta=float(beta),
            alpha=float(alpha), mean=float(resid.mean()), std=float(resid.std()),
        )
        if pair_filter is not None and not pair_filter(pair):
            continue
        candidates.append(pair)
        if rank_by == "crossings":
            crossings[(pair.a, pair.b)] = formation_crossings(pair, ya, yb)

    def order(p: SelectedPair) -> tuple[float, float, float]:
        if rank_by == "half_life":
            return (p.half_life, p.pvalue, 0.0)
        return (-crossings[(p.a, p.b)] if rank_by == "crossings" else 0, p.pvalue, p.half_life)

    used: dict[str, int] = {}
    chosen: list[SelectedPair] = []
    for pair in sorted(candidates, key=order):
        if used.get(pair.a, 0) >= max_pairs_per_stock or used.get(pair.b, 0) >= max_pairs_per_stock:
            continue
        chosen.append(pair)
        used[pair.a] = used.get(pair.a, 0) + 1
        used[pair.b] = used.get(pair.b, 0) + 1
        if len(chosen) == top_k:
            break
    return pd.DataFrame([asdict(p) for p in chosen], columns=PAIR_COLUMNS)


def _fingerprint(window: pd.DataFrame, groups: dict[str, str], companies: dict[str, str] | None) -> str:
    """Identifies the data and grouping a cached selection was computed from."""
    data = int(pd.util.hash_pandas_object(window).sum())
    return str((tuple(window.columns), data, sorted(groups.items()), sorted((companies or {}).items())))


def _cache_get(cache: dict, key: tuple, context: str) -> pd.DataFrame | None:
    """The cached frame, unless it is known to come from other data or another grouping.

    Entries put into the cache by the caller carry no fingerprint and are trusted.
    """
    if key not in cache or cache.get(("context", *key), context) != context:
        return None
    return cache[key]


def _cache_put(cache: dict, key: tuple, context: str, value: pd.DataFrame) -> None:
    cache[key] = value
    cache[("context", *key)] = context


def _period_selection(
    window: pd.DataFrame,
    groups: dict[str, str],
    start: int,
    *,
    selection_cache: dict | None,
    formation_days: int,
    top_k: int,
    max_pvalue: float,
    half_life_range: tuple[float, float],
    max_pairs_per_stock: int,
    companies: dict[str, str] | None,
    correction: str,
    rank_by: str,
    direction: str,
    test_input: str,
    pair_filter: PairFilter | None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """The cointegration selection of one period and the counts of its tests (cached when a cache is given)."""
    context = "" if selection_cache is None else _fingerprint(window, groups, companies)
    variant = (direction, test_input)
    # Other test settings get their own key, so they never mix with (or get saved as) the default tests.
    test_key = (("pvalues", start, formation_days) if variant == ("alpha", "log")
                else ("pvalues_alt", start, formation_days, *variant))
    tested = None if selection_cache is None else _cache_get(selection_cache, test_key, context)
    if tested is None:
        tested = cointegration_pvalues(window, groups, companies=companies, direction=direction,
                                       test_input=test_input)
        if selection_cache is not None:
            _cache_put(selection_cache, test_key, context, tested)
    key = (start, formation_days, top_k, max_pvalue, half_life_range, max_pairs_per_stock, correction, rank_by,
           *variant)
    cache = selection_cache if pair_filter is None else None
    pairs = None if cache is None else _cache_get(cache, key, context)
    if pairs is None:
        pairs = select_pairs(window, groups, max_pvalue, half_life_range, top_k, max_pairs_per_stock,
                             companies=companies, correction=correction, pvalues=tested, rank_by=rank_by,
                             pair_filter=pair_filter)
        if cache is not None:
            _cache_put(cache, key, context, pairs)
    pv = tested["pvalue"].to_numpy()
    counts = {
        "n_tested": len(tested),
        "n_raw": int((pv < max_pvalue).sum()),
        "n_significant": int(significant(pv, max_pvalue, correction).sum()),
        "n_selected": len(pairs),
    }
    return pairs, counts


def _simulate_pair(
    p: SelectedPair,
    z: np.ndarray,
    state: np.ndarray,
    dates: pd.Index,
    entry_z: float,
    exit_z: float,
    stop_z: float | None,
    entry_filter: EntryFilter | None,
) -> list[tuple[int, str | None]]:
    """Run one pair through the state machine for a period -> ``(position, event)`` per day."""
    days: list[tuple[int, str | None]] = []
    pos, armed = 0, True
    for k, date in enumerate(dates):
        allow = None if entry_filter is None else partial(entry_filter, p.a, p.b, date)
        pos, armed, event = next_position(pos, armed, z[k], int(state[k]), entry_z, exit_z, stop_z, allow)
        days.append((pos, event))
    return days


def run_pair_portfolio(
    prices: pd.DataFrame,
    groups: dict[str, str],
    universe: pd.DataFrame | None = None,
    formation_days: int = 756,
    trading_days: int = 63,
    top_k: int = 20,
    max_pvalue: float = 0.05,
    half_life_range: tuple[float, float] = (5, 60),
    max_pairs_per_stock: int = 2,
    entry_z: float = 2.0,
    exit_z: float = 0.0,
    stop_z: float | None = None,
    break_monitor: BreakMonitor | None = None,
    selection_cache: dict | None = None,
    companies: dict[str, str] | None = None,
    entry_filter: EntryFilter | None = None,
    correction: str = "none",
    selector: Selector | None = None,
    ledger: bool = False,
    rank_by: str = "pvalue",
    direction: str = "alpha",
    test_input: str = "log",
    pair_filter: PairFilter | None = None,
    leg_mode: str = "beta",
) -> PairPortfolioResult:
    """See module docstring. ``selection_cache`` (a dict) memoises formation
    results per period so several risk variants can share one pair selection;
    the cointegration tests themselves are shared across ``correction`` settings.
    ``correction`` is the multiple-testing rule for the p-value gate (:func:`significant`).
    ``selector`` replaces the whole cointegration selection (distance method, random pairs): the
    ``tests`` columns then simply count the pairs it returned, and ``selection_cache`` is not used.
    ``rank_by`` orders the pairs that pass the tests (see :func:`select_pairs`).
    ``ledger=True`` also fills ``PairPortfolioResult.ledger`` (a :class:`PairTally` row per pair
    per period) and ``.trips`` (one row per trade); the weights are the same with it on or off.
    ``direction`` and ``test_input`` change how the cointegration test is run (see
    :func:`cointegration_pvalues`); ``pair_filter`` rejects pairs before the ranking (see
    :func:`select_pairs`), so it skips the per-period selection cache; ``leg_mode`` sizes the two legs
    (see :func:`leg_weights`). The tests of one ``direction``/``test_input`` are cached under their own key.
    ``entry_filter(a, b, date) -> bool`` can veto an entry signal (e.g. an ML
    model); a vetoed signal is skipped until |z| falls back inside ``entry_z``."""
    if leg_mode not in LEG_MODES:
        raise ValueError(f"unknown leg mode '{leg_mode}' (use one of {LEG_MODES})")
    idx, cols = prices.index, list(prices.columns)
    col = {c: i for i, c in enumerate(cols)}
    log_px = cast(pd.DataFrame, np.log(prices))
    target = np.full((len(idx), len(cols)), np.nan)
    if universe is not None:
        universe = universe.reindex(index=idx, columns=cols, fill_value=False)

    state_cache: dict[tuple[str, str], np.ndarray] = {}

    def risk_state(a: str, b: str) -> np.ndarray:
        if break_monitor is None:
            return np.full(len(idx), NORMAL)
        if (a, b) not in state_cache:
            px = prices[[a, b]]
            state_cache[(a, b)] = break_monitor.evaluate_pair(px[a], px[b])["state"].reindex(idx).fillna(0).to_numpy()
        return state_cache[(a, b)]

    selections: list[dict[str, Any]] = []
    exits: list[dict[str, Any]] = []
    test_rows: list[dict[str, Any]] = []
    ledger_rows: list[dict[str, Any]] = []
    trip_rows: list[dict[str, Any]] = []
    daily = prices.pct_change().to_numpy() if ledger else None
    for start in range(formation_days, len(idx), trading_days):
        end = min(start + trading_days, len(idx))
        window = log_px.iloc[start - formation_days + 1 : start + 1]
        eligible = list(window.columns[window.notna().all()])
        if universe is not None:
            eligible = [t for t in eligible if universe.iat[start, col[t]]]
        if selector is not None:
            pairs = selector(window[eligible])
            counts = dict.fromkeys(("n_tested", "n_raw", "n_significant", "n_selected"), len(pairs))
        else:
            pairs, counts = _period_selection(
                window[eligible], groups, start, selection_cache=selection_cache, formation_days=formation_days,
                top_k=top_k, max_pvalue=max_pvalue, half_life_range=half_life_range,
                max_pairs_per_stock=max_pairs_per_stock, companies=companies, correction=correction,
                rank_by=rank_by, direction=direction, test_input=test_input, pair_filter=pair_filter)
        test_rows.append({"period_start": idx[start], **counts})

        book = np.zeros((end - start, len(cols)))
        for p in pairs_from_frame(pairs):
            ia, ib = col[p.a], col[p.b]
            spread = log_px[p.a].iloc[start:end].to_numpy() - p.beta * log_px[p.b].iloc[start:end].to_numpy() - p.alpha
            z = (spread - p.mean) / p.std
            state = risk_state(p.a, p.b)[start:end]
            days = _simulate_pair(p, z, state, idx[start:end], entry_z, exit_z, stop_z, entry_filter)
            tally = PairTally(mode=leg_mode) if daily is not None else None
            for k, (pos, event) in enumerate(days):
                if event == "risk_exit":
                    exits.append({"date": idx[start + k], "pair": f"{p.a}/{p.b}", "z": z[k]})
                if pos:
                    wa, wb = leg_weights(pos, p.beta, top_k, leg_mode)
                    book[k, ia] += wa
                    book[k, ib] += wb
                if tally is not None and daily is not None:
                    nxt = start + k + 1  # the position held after this close earns the next day's return
                    has_next = nxt < len(idx)
                    tally.step(k, pos, event, z, p.beta, daily[nxt, ia] if has_next else 0.0,
                               daily[nxt, ib] if has_next else 0.0)
            if tally is not None:
                tally.finish(end - start - 1)
                crossings = formation_crossings(p, window[p.a].to_numpy(), window[p.b].to_numpy())
                ledger_rows.append(tally.row(p, idx[start], crossings, bool(days[-1][0])))
                for trip in tally.trips:
                    trip_rows.append({
                        "period_start": idx[start], "a": p.a, "b": p.b, "group": p.group, "beta": p.beta,
                        "entry": idx[start + trip["entry_k"]], "exit": idx[start + trip["exit_k"]],
                        "entry_k": trip["entry_k"], "days": trip["exit_k"] - trip["entry_k"],
                        "pnl": trip["pnl"], "reason": trip["reason"], "converged": trip["reason"] == "exit",
                    })
            selections.append({"period_start": idx[start], **asdict(p)})

        # Only emit a target when the book changes (else holdings drift).
        prev: np.ndarray | None = None
        for k in range(end - start):
            if prev is None or not np.allclose(book[k], prev):
                target[start + k] = book[k]
                prev = book[k]

    weights = pd.DataFrame(target, index=idx, columns=cols)
    return PairPortfolioResult(weights, pd.DataFrame(selections), pd.DataFrame(exits), pd.DataFrame(test_rows),
                               pd.DataFrame(ledger_rows), pd.DataFrame(trip_rows))


def pair_portfolio(prices: pd.DataFrame, groups: dict[str, str] | None = None, **kwargs) -> pd.DataFrame:
    """Strategy-interface wrapper: prices -> target weights."""
    if groups is None:  # one group: every pair in the universe is a candidate
        groups = {c: "all" for c in prices.columns}
    return run_pair_portfolio(prices, groups, **kwargs).weights
