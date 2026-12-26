import numpy as np
import pandas as pd

from quantlab.db import init_db, session_scope
from quantlab.db import repository as repo
from quantlab.db.session import get_engine


def _frame() -> pd.DataFrame:
    idx = pd.bdate_range("1962-01-02", periods=30)
    frame = pd.DataFrame({"AAA": np.linspace(1, 2, 30), "BBB": np.linspace(5, 4, 30)}, index=idx)
    frame.loc[frame.index < "1962-01-10", "BBB"] = np.nan                           # BBB lists a week later
    return frame


def test_history_is_stored_apart_from_the_bots_prices_and_read_back(tmp_path):
    eng = get_engine(f"sqlite:///{tmp_path / 'h.db'}")
    init_db(eng)
    with session_scope(eng) as s:
        assert repo.save_price_history(s, _frame()) == int(_frame().notna().sum().sum())
    with session_scope(eng) as s:
        back = repo.load_price_history(s)
        assert list(back.columns) == ["AAA", "BBB"] and back.index[0] == pd.Timestamp("1962-01-02")
        assert back["BBB"].first_valid_index() == pd.Timestamp("1962-01-10")       # missing days are not stored
        np.testing.assert_allclose(back["AAA"].to_numpy(), _frame()["AAA"].to_numpy())
        assert repo.load_prices(s, ["AAA"], "1900-01-01", "2100-01-01").empty        # the bot's table is untouched
        cov = repo.history_coverage(s)
        assert cov["days"].tolist() == [30, int(_frame()["BBB"].notna().sum())]
        sub = repo.load_price_history(s, ["AAA"], start="1962-01-15", end="1962-01-19")
        assert list(sub.columns) == ["AAA"] and len(sub) == 5


def test_saving_again_replaces_a_tickers_history_instead_of_mixing_two_downloads(tmp_path):
    eng = get_engine(f"sqlite:///{tmp_path / 'h2.db'}")
    init_db(eng)
    with session_scope(eng) as s:
        repo.save_price_history(s, _frame())
        repo.save_price_history(s, _frame()[["AAA"]].iloc[10:] * 10)               # a later, shorter, rescaled download
    with session_scope(eng) as s:
        back = repo.load_price_history(s)
        assert back["AAA"].first_valid_index() == _frame().index[10]
        assert back["AAA"].dropna().iloc[0] == _frame()["AAA"].iloc[10] * 10
        assert back["BBB"].notna().sum() == _frame()["BBB"].notna().sum()          # BBB was not re-downloaded: kept


def test_volume_history_round_trips_apart_from_prices_and_replaces_whole_tickers(tmp_path):
    eng = get_engine(f"sqlite:///{tmp_path / 'v.db'}")
    init_db(eng)
    vol = _frame() * 1000
    with session_scope(eng) as s:
        assert repo.save_volume_history(s, vol) == int(vol.notna().sum().sum())
        repo.save_volume_history(s, vol[["AAA"]].iloc[10:] * 2)
    with session_scope(eng) as s:
        back = repo.load_volume_history(s)
        assert back["AAA"].dropna().iloc[0] == vol["AAA"].iloc[10] * 2 and back["BBB"].notna().sum() == vol["BBB"].notna().sum()
        assert repo.load_price_history(s).empty                                      # prices are a separate table
        assert list(repo.load_volume_history(s, ["BBB"]).columns) == ["BBB"]
