import json

import pytest
from fastapi.testclient import TestClient

import quantlab.data
from quantlab.db.session import get_engine


@pytest.fixture
def client(tmp_path, monkeypatch, prices, cointegrated_pair):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api.db'}")
    get_engine.cache_clear()

    universe = prices.rename(columns={"A": "AAA", "B": "BBB", "C": "CCC", "D": "SPY"})
    universe = universe.join(cointegrated_pair.rename(columns={"A": "PA", "B": "PB"}), how="left")

    def fake_yahoo(tickers, start, end, cache_dir=None):
        # Mimic yfinance: unknown tickers are silently absent, all-unknown raises.
        known = [t for t in tickers if t in universe.columns]
        if not known:
            raise ValueError(f"No price data returned for {tickers}")
        return universe.loc[start:end, known].dropna(how="all")

    monkeypatch.setattr(quantlab.data, "load_prices", fake_yahoo)

    from api.main import app

    with TestClient(app) as c:
        yield c
    get_engine.cache_clear()


def test_health_and_strategies(client):
    assert client.get("/health").json() == {"status": "ok"}
    strategies = {s["name"]: s for s in client.get("/strategies").json()}
    assert strategies["ts_momentum"]["params"] == {"lookback": 60}
    assert strategies["pairs_trading"]["min_tickers"] == 2


def test_backtest_is_run_saved_and_listed(client):
    body = {
        "strategy": "ts_momentum",
        "tickers": ["aaa", "BBB"],
        "start": "2020-01-01",
        "end": "2022-11-15",
        "params": {"lookback": 40},
    }
    res = client.post("/backtests", json=body)
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["tickers"] == ["AAA", "BBB"]
    assert data["params"] == {"lookback": 40}
    assert len(data["points"]) == len(data["benchmark"])
    assert "sharpe" in data["metrics"]

    listed = client.get("/backtests").json()
    assert [r["id"] for r in listed] == [data["id"]]
    assert "points" not in listed[0]
    saved = client.get(f"/backtests/{data['id']}").json()
    assert len(saved["points"]) == len(data["points"])
    assert saved["benchmark"] == data["benchmark"]
    assert saved["benchmark_metrics"] == data["benchmark_metrics"]


@pytest.mark.parametrize(
    "patch,fragment",
    [
        ({"strategy": "nope"}, "Unknown strategy"),
        ({"params": {"bogus": 1}}, "Unknown params"),
        ({"strategy": "pairs_trading", "tickers": ["AAA"]}, "at least 2"),
        ({"start": "2023-01-01", "end": "2022-01-01"}, "start must be before end"),
    ],
)
def test_backtest_validation_errors(client, patch, fragment):
    body = {"strategy": "ts_momentum", "tickers": ["AAA"], "start": "2020-01-01", "end": "2022-01-01"}
    res = client.post("/backtests", json={**body, **patch})
    assert res.status_code in (404, 422)
    assert fragment in res.text


@pytest.mark.parametrize(
    "patch",
    [
        {"tickers": ["AAA; DROP TABLE prices"]},
        {"tickers": ["A" * 40]},
        {"benchmark": "../../etc/passwd"},
        {"params": {"lookback": 10**9}},
        {"params": {"lookback": 1e30}},
        {"params": {"lookback": {"nested": 1}}},
        {"params": {"lookback": [1, 2]}},
        {"params": {f"p{i}": 1 for i in range(25)}},
        {"start": "1900-01-01", "end": "2022-01-01"},
    ],
)
def test_backtest_rejects_out_of_bounds_input(client, patch):
    body = {"strategy": "ts_momentum", "tickers": ["AAA"], "start": "2020-01-01", "end": "2022-01-01"}
    res = client.post("/backtests", json={**body, **patch})
    assert res.status_code == 422, res.text
    assert client.get("/backtests").json() == []  # nothing was stored


def test_pair_scan_rejects_bad_tickers_and_span(client):
    bad_ticker = {"tickers": ["PA", "x y"], "start": "2020-01-01", "end": "2022-01-01"}
    assert client.post("/research/pairs", json=bad_ticker).status_code == 422
    too_long = {"tickers": ["PA", "PB"], "start": "1900-01-01", "end": "2022-01-01"}
    assert client.post("/research/pairs", json=too_long).status_code == 422


def test_list_limits_are_bounded(client):
    assert client.get("/backtests?limit=200").status_code == 200
    assert client.get("/backtests?limit=201").status_code == 422
    assert client.get("/backtests?limit=0").status_code == 422


def test_stored_runs_are_pruned_to_the_newest(client, monkeypatch):
    import api.main

    monkeypatch.setattr(api.main, "MAX_STORED_RUNS", 2)
    body = {"strategy": "buy_and_hold", "tickers": ["AAA"], "start": "2020-01-01", "end": "2021-12-31"}
    ids = [client.post("/backtests", json=body).json()["id"] for _ in range(4)]
    listed = [r["id"] for r in client.get("/backtests").json()]
    assert listed == ids[:1:-1]  # newest two, newest first
    assert client.get(f"/backtests/{ids[0]}").status_code == 404


def test_pair_scan_ranks_cointegrated_pair_first(client):
    res = client.post(
        "/research/pairs",
        json={"tickers": ["PA", "PB", "AAA", "NOPE"], "start": "2020-01-01", "end": "2022-11-15"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["pairs"][0]["pair"] == "PA-PB"
    assert res.json()["skipped"] == ["NOPE"]


def test_missing_backtest_returns_404(client):
    assert client.get("/backtests/999").status_code == 404


def test_heavy_endpoints_return_429_when_busy(client, monkeypatch):
    import threading

    import api.main

    monkeypatch.setattr(api.main, "_HEAVY_JOBS", threading.BoundedSemaphore(1))
    api.main._HEAVY_JOBS.acquire()  # one job already running
    body = {"strategy": "buy_and_hold", "tickers": ["AAA"], "start": "2020-01-01", "end": "2021-12-31"}
    assert client.post("/backtests", json=body).status_code == 429
    assert client.post("/research/pairs", json={"tickers": ["PA", "PB"], "start": "2019-01-01",
                                                "end": "2022-12-31"}).status_code == 429
    assert client.get("/bots").status_code == 200  # read-only endpoints are never limited
    api.main._HEAVY_JOBS.release()
    assert client.post("/backtests", json=body).status_code == 201


ADMIN_KEY = "k" * 32
RUN_BODY = {"strategy": "buy_and_hold", "tickers": ["AAA"], "start": "2020-01-01", "end": "2021-12-31"}


def _admin(key: str | None = ADMIN_KEY) -> dict[str, str]:
    return {"X-Admin-Token": key} if key else {}


def test_deleting_history_is_off_without_a_key(client, monkeypatch):
    monkeypatch.delenv("QUANTLAB_ADMIN_TOKEN", raising=False)
    run_id = client.post("/backtests", json=RUN_BODY).json()["id"]
    assert client.get("/admin/session").json() == {"enabled": False, "authorized": False}
    res = client.post("/admin/backtests/delete", json={"ids": [run_id]}, headers=_admin())
    assert res.status_code == 404
    assert client.get(f"/backtests/{run_id}").status_code == 200


def test_a_short_key_does_not_enable_deleting(client, monkeypatch):
    monkeypatch.setenv("QUANTLAB_ADMIN_TOKEN", "short")
    assert client.get("/admin/session", headers=_admin("short")).json() == {"enabled": False, "authorized": False}
    assert client.post("/admin/backtests/delete", json={"delete_all": True}, headers=_admin("short")).status_code == 404


def test_session_reports_whether_the_key_is_right(client, monkeypatch):
    monkeypatch.setenv("QUANTLAB_ADMIN_TOKEN", ADMIN_KEY)
    assert client.get("/admin/session").json() == {"enabled": True, "authorized": False}
    assert client.get("/admin/session", headers=_admin("x" * 32)).json() == {"enabled": True, "authorized": False}
    assert client.get("/admin/session", headers=_admin()).json() == {"enabled": True, "authorized": True}


def test_delete_needs_the_right_key(client, monkeypatch):
    monkeypatch.setenv("QUANTLAB_ADMIN_TOKEN", ADMIN_KEY)
    run_id = client.post("/backtests", json=RUN_BODY).json()["id"]
    for headers in ({}, _admin("x" * 32)):
        res = client.post("/admin/backtests/delete", json={"ids": [run_id]}, headers=headers)
        assert res.status_code == 401
    assert client.get(f"/backtests/{run_id}").status_code == 200  # still there


def test_delete_removes_the_chosen_runs_and_their_curves(client, monkeypatch):
    monkeypatch.setenv("QUANTLAB_ADMIN_TOKEN", ADMIN_KEY)
    first, second, third = (client.post("/backtests", json=RUN_BODY).json()["id"] for _ in range(3))
    res = client.post("/admin/backtests/delete", json={"ids": [first, third, 999]}, headers=_admin())
    assert res.status_code == 200
    assert res.json() == {"deleted": 2}  # the unknown id is ignored
    assert [r["id"] for r in client.get("/backtests").json()] == [second]
    assert client.get(f"/backtests/{first}").status_code == 404

    from sqlalchemy import func, select

    from quantlab.db.models import BacktestPoint
    from quantlab.db.session import session_scope

    with session_scope() as session:
        left = session.scalar(select(func.count()).select_from(BacktestPoint).where(BacktestPoint.run_id == first))
    assert left == 0


def test_delete_all_empties_the_history(client, monkeypatch):
    monkeypatch.setenv("QUANTLAB_ADMIN_TOKEN", ADMIN_KEY)
    for _ in range(3):
        client.post("/backtests", json=RUN_BODY)
    res = client.post("/admin/backtests/delete", json={"delete_all": True}, headers=_admin())
    assert res.json() == {"deleted": 3}
    assert client.get("/backtests").json() == []


@pytest.mark.parametrize("body", [{}, {"ids": []}, {"ids": ["a"]}, {"ids": list(range(501))}])
def test_delete_rejects_an_empty_or_oversized_request(client, monkeypatch, body):
    monkeypatch.setenv("QUANTLAB_ADMIN_TOKEN", ADMIN_KEY)
    assert client.post("/admin/backtests/delete", json=body, headers=_admin()).status_code == 422


@pytest.fixture
def yahoo(monkeypatch):
    """Stands in for Yahoo's "which of these symbols exist?" and records every question."""
    import api.main

    monkeypatch.setattr(api.main, "_CHECKED", {})
    asked: list[list[str]] = []
    known: set[str] = set()

    def fake(symbols):
        asked.append(list(symbols))
        return {s for s in symbols if s in known}

    monkeypatch.setattr(quantlab.data, "symbols_with_history", fake)
    return known, asked


def test_ticker_check_trusts_stored_prices_without_asking_yahoo(client, yahoo):
    _, asked = yahoo
    client.post("/backtests", json=RUN_BODY)  # stores AAA prices
    res = client.post("/tickers/check", json={"symbols": ["aaa"]})
    assert res.json() == {"results": {"AAA": True}}
    assert asked == []


def test_ticker_check_asks_yahoo_about_the_rest_and_remembers(client, yahoo):
    known, asked = yahoo
    known.add("NEWCO")
    body = {"symbols": ["NEWCO", "DDDDD"]}
    expected = {"results": {"NEWCO": True, "DDDDD": False}}
    assert client.post("/tickers/check", json=body).json() == expected
    assert client.post("/tickers/check", json=body).json() == expected
    assert asked == [["NEWCO", "DDDDD"]]  # the second answer came from memory


def test_ticker_check_asks_again_once_an_answer_has_expired(client, yahoo):
    import api.main

    _, asked = yahoo
    client.post("/tickers/check", json={"symbols": ["DDDDD"]})
    api.main._CHECKED["DDDDD"] = (False, 0.0)  # long past
    client.post("/tickers/check", json={"symbols": ["DDDDD"]})
    assert len(asked) == 2


def test_ticker_check_says_unknown_when_yahoo_does_not_answer(client, monkeypatch):
    import api.main

    monkeypatch.setattr(api.main, "_CHECKED", {})

    def broken(symbols):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(quantlab.data, "symbols_with_history", broken)
    res = client.post("/tickers/check", json={"symbols": ["DDDDD"]})
    assert res.status_code == 200
    assert res.json() == {"results": {"DDDDD": None}}
    assert api.main._CHECKED == {}  # a failure is not remembered as "does not exist"


def test_ticker_check_says_unknown_when_busy(client, yahoo, monkeypatch):
    import threading

    import api.main

    _, asked = yahoo
    busy = threading.BoundedSemaphore(1)
    busy.acquire()
    monkeypatch.setattr(api.main, "_CHECK_JOBS", busy)
    assert client.post("/tickers/check", json={"symbols": ["DDDDD"]}).json() == {"results": {"DDDDD": None}}
    assert asked == []


def test_ticker_check_memory_is_bounded(client, yahoo, monkeypatch):
    import api.main

    monkeypatch.setattr(api.main, "_CHECK_CACHE_MAX", 3)
    client.post("/tickers/check", json={"symbols": [f"X{i}" for i in range(5)]})
    assert list(api.main._CHECKED) == ["X2", "X3", "X4"]  # the oldest answers went first


@pytest.mark.parametrize(
    "body",
    [{}, {"symbols": []}, {"symbols": ["bad symbol!"]}, {"symbols": ["A" * 40]}, {"symbols": [f"A{i}" for i in range(51)]}],
)
def test_ticker_check_rejects_bad_input(client, yahoo, body):
    assert client.post("/tickers/check", json=body).status_code == 422


@pytest.fixture
def yahoo_search(monkeypatch):
    """Stands in for Yahoo's name search and records the queries it was asked."""
    import api.main

    monkeypatch.setattr(api.main, "_SEARCHED", {})
    asked: list[str] = []
    answers: dict[str, list[tuple[str, str, str, str]]] = {}

    def fake(query, limit=6):
        asked.append(query)
        return answers.get(query, [])[:limit]

    monkeypatch.setattr(quantlab.data, "search_symbols", fake)
    return answers, asked


def test_search_answers_from_the_local_list_without_yahoo(client, yahoo_search):
    _, asked = yahoo_search
    res = client.get("/tickers/search", params={"q": "apple", "limit": 1})
    assert res.status_code == 200
    assert res.json() == [{"symbol": "AAPL", "name": "Apple Inc.", "kind": "stock", "group": "Information Technology"}]
    assert asked == []  # the local list already filled the limit


def test_search_two_letters_never_goes_to_yahoo(client, yahoo_search):
    _, asked = yahoo_search
    assert client.get("/tickers/search", params={"q": "zz"}).json() == []
    assert asked == []


def test_search_falls_back_to_yahoo_for_what_the_list_lacks(client, yahoo_search):
    answers, asked = yahoo_search
    answers["thyao"] = [("THYAO.IS", "Turk Hava Yollari", "stock", "IST")]
    res = client.get("/tickers/search", params={"q": "thyao"})
    assert res.json() == [{"symbol": "THYAO.IS", "name": "Turk Hava Yollari", "kind": "stock", "group": "IST"}]
    client.get("/tickers/search", params={"q": "thyao"})
    assert asked == ["thyao"]  # the second answer came from memory


def test_search_does_not_repeat_a_symbol_it_already_has(client, yahoo_search):
    answers, _ = yahoo_search
    answers["apple"] = [("AAPL", "Apple Inc.", "stock", "NASDAQ"), ("APLE", "Apple Hospitality REIT", "stock", "NYSE")]
    symbols = [h["symbol"] for h in client.get("/tickers/search", params={"q": "apple"}).json()]
    assert symbols.count("AAPL") == 1
    assert "APLE" in symbols


def test_search_survives_yahoo_failing(client, monkeypatch):
    import api.main

    monkeypatch.setattr(api.main, "_SEARCHED", {})

    def broken(query, limit=6):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(quantlab.data, "search_symbols", broken)
    res = client.get("/tickers/search", params={"q": "thyao"})
    assert res.status_code == 200
    assert res.json() == []
    assert api.main._SEARCHED == {}  # a failure is not remembered as "no results"


def test_search_skips_yahoo_when_busy(client, yahoo_search, monkeypatch):
    import threading

    import api.main

    _, asked = yahoo_search
    busy = threading.BoundedSemaphore(1)
    busy.acquire()
    monkeypatch.setattr(api.main, "_CHECK_JOBS", busy)
    assert client.get("/tickers/search", params={"q": "thyao"}).json() == []
    assert asked == []


@pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "x" * 41}, {"q": "app", "limit": 0}, {"q": "app", "limit": 16}])
def test_search_rejects_bad_input(client, params):
    assert client.get("/tickers/search", params=params).status_code == 422


def _research_report() -> dict:
    variant = {
        "id": "bh_monitor", "correction": "bh", "monitor": True, "risk_exits": 3, "sharpe_net": 0.04,
        "sharpe_net_ci": [-0.4, 0.5], "sharpe_gross": 0.08, "cagr": 0.001, "total_return": 0.01,
        "volatility": 0.02, "max_drawdown": -0.03, "beta_to_spy": 0.0, "avg_gross_exposure": 0.1,
        "annual_turnover": 0.5, "yearly": {"2013": 0.001}, "equity": [1.0, 1.001],
    }
    return {
        "meta": {"generated_at": "2026-01-01", "data_start": "2010-01-01", "data_end": "2025-12-31",
                 "trading_start": "2013-01-04", "trading_end": "2025-12-31", "n_tickers": 700},
        "protocol": {"formation_days": 756, "trading_days": 63, "top_k": 20, "max_pvalue": 0.05,
                     "half_life_range": [5.0, 60.0], "max_pairs_per_stock": 2, "entry_z": 2.0, "exit_z": 0.0,
                     "stop_z": None, "cost_rate": 0.001, "alpha": 0.05, "delisting_writedown": 0.3,
                     "primary": "bh_monitor",
                     "variants": [{"id": "bh_monitor", "correction": "bh", "monitor": True}]},
        "dates": ["2013-01-04", "2013-01-11"],
        "variants": [variant],
        "benchmark": {"id": "spy", "sharpe_net": 0.9, "cagr": 0.14, "max_drawdown": -0.3, "total_return": 4.0,
                      "yearly": {"2013": 0.3}, "equity": [1.0, 1.01]},
        "pairs": {"periods": [{"period_start": "2013-01-04", "n_tested": 900, "n_raw": 60, "n_bh": 2,
                               "n_bonferroni": 1, "n_selected_raw": 20, "n_selected_bh": 2,
                               "raw_selected_not_bh": 18}],
                  "summary": {"n_periods": 1, "avg_tested": 900.0, "avg_by_luck_alone": 45.0, "avg_raw": 60.0,
                              "avg_bh": 2.0, "avg_bonferroni": 1.0, "avg_selected_raw": 20.0,
                              "avg_selected_bh": 2.0, "periods_without_bh_pairs": 0,
                              "share_raw_selected_not_bh": 0.9}},
        "coverage": {"avg_members_tradable": 0.6, "min_members_tradable": 0.5},
        "verdict": "no_evidence",
    }


def test_research_is_served_from_the_published_file(client, tmp_path, monkeypatch):
    import api.main

    path = tmp_path / "research.json"
    path.write_text(json.dumps(_research_report()), encoding="utf-8")
    monkeypatch.setattr(api.main, "RESEARCH_FILE", path)
    res = client.get("/research")
    assert res.status_code == 200, res.text
    assert res.json() == _research_report()


def test_research_is_404_until_a_result_is_published(client, tmp_path, monkeypatch):
    import api.main

    monkeypatch.setattr(api.main, "RESEARCH_FILE", tmp_path / "missing.json")
    assert client.get("/research").status_code == 404


def test_extended_research_is_served_as_published_and_404_before(client, tmp_path, monkeypatch):
    import api.main

    doc = {"meta": {"generated_at": "2026-11-01"}, "protocol": {"exploratory": True}, "dates": ["2013-01-04"],
           "variants": [{"id": "eg_raw", "sharpe_net": 0.04}], "benchmark": {"sharpe_net": 0.9},
           "overlap": {"avg_jaccard": 0.07}, "depth": [], "bootstrap": [], "grid": {}, "live": {"band": {}}}
    monkeypatch.setattr(api.main, "RESEARCH_EXTENDED_FILE", tmp_path / "missing.json")
    assert client.get("/research/extended").status_code == 404
    path = tmp_path / "research_extended.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(api.main, "RESEARCH_EXTENDED_FILE", path)
    res = client.get("/research/extended")
    assert res.status_code == 200, res.text
    assert res.json() == doc


def test_pair_diagnostics_are_served_as_published_and_404_before(client, tmp_path, monkeypatch):
    import api.main

    doc = {"meta": {"trading_start": "2013-01-04"}, "protocol": {"exploratory": True},
           "variants": [{"id": "eg_raw", "summary": {"groups": {"multi": {"share": 0.2}}}}]}
    monkeypatch.setattr(api.main, "RESEARCH_PAIRS_FILE", tmp_path / "missing.json")
    assert client.get("/research/pairs").status_code == 404
    path = tmp_path / "research_pairs.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(api.main, "RESEARCH_PAIRS_FILE", path)
    res = client.get("/research/pairs")
    assert res.status_code == 200, res.text
    assert res.json() == doc


def test_selection_diagnostics_are_served_as_published_and_404_before(client, tmp_path, monkeypatch):
    import api.main

    doc = {"meta": {"trading_start": "2013-01-04"}, "protocol": {"exploratory": True}, "quality": {"engle_granger": {"pairs": 1}},
           "variants": [{"id": "eg_cross", "sharpe_net": 0.1}], "benchmark": {"regimes": {}}, "sector_vol": {}, "sub_industry": {}}
    monkeypatch.setattr(api.main, "RESEARCH_DIAGNOSTICS_FILE", tmp_path / "missing.json")
    assert client.get("/research/diagnostics").status_code == 404
    path = tmp_path / "research_diagnostics.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(api.main, "RESEARCH_DIAGNOSTICS_FILE", path)
    res = client.get("/research/diagnostics")
    assert res.status_code == 200, res.text
    assert res.json() == doc



def test_research_checks_are_served_as_published_and_404_before(client, tmp_path, monkeypatch):
    import api.main

    doc = {"meta": {"trading_start": "2013-01-04"}, "protocol": {"exploratory": True},
           "runs": [{"id": "eg_raw", "group": "base", "sharpe_net": 0.04}], "benchmark": {"risk": {}}, "overlaps": [], "tests": {}}
    monkeypatch.setattr(api.main, "RESEARCH_CHECKS_FILE", tmp_path / "missing.json")
    assert client.get("/research/checks").status_code == 404
    path = tmp_path / "research_checks.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(api.main, "RESEARCH_CHECKS_FILE", path)
    res = client.get("/research/checks")
    assert res.status_code == 200, res.text
    assert res.json() == doc


def test_the_long_history_study_is_served_as_published_and_404_before(client, tmp_path, monkeypatch):
    import api.main

    doc = {"meta": {"data_start": "1962-01-02"}, "protocol": {"upper_bound": True}, "coverage": [{"year": 1962, "tickers_with_price": 27}],
           "rules": [{"id": "eg_raw", "eras": {"1996_2002": None}}], "check": {}}
    monkeypatch.setattr(api.main, "RESEARCH_HISTORY_FILE", tmp_path / "missing.json")
    assert client.get("/research/history").status_code == 404
    path = tmp_path / "research_history.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(api.main, "RESEARCH_HISTORY_FILE", path)
    res = client.get("/research/history")
    assert res.status_code == 200, res.text
    assert res.json() == doc
