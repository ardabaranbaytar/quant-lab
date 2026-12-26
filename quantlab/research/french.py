"""Fama-French factors from Kenneth French's data library, and the factor regression.

Data: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
Daily files: the five factors (2x3), momentum and short-term reversal. They are plain CSVs in
percent inside zip files; the parser takes only the numeric rows and ignores everything else.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Sequence
from pathlib import Path

import pandas as pd
import statsmodels.api as sm

FRENCH_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
FILES = {
    "ff5": "F-F_Research_Data_5_Factors_2x3_daily_CSV.zip",
    "mom": "F-F_Momentum_Factor_daily_CSV.zip",
    "str": "F-F_ST_Reversal_Factor_daily_CSV.zip",
}
CACHE_DIR = Path(".cache/factors")
FACTORS = ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "MOM", "STR"]
MAX_CSV_BYTES = 20_000_000  # the real files are well under 5 MB

_DATE_ROW = re.compile(r"^\s*(\d{8})\s*,")


def _canonical(name: str) -> str:
    n = name.strip()
    if n.lower().startswith("mom"):
        return "MOM"
    if n.lower().startswith("st"):
        return "STR"
    return n


def parse_french_csv(text: str) -> pd.DataFrame:
    """Daily factor returns (decimals, not percent) from one of the library's CSV files.

    The header is the first line that starts with a comma; the data are the rows that start with
    an 8-digit date, up to the first line that does not. -99.99 and -999 mark missing values.
    """
    header: list[str] | None = None
    rows: list[list[str]] = []
    for line in text.splitlines():
        if _DATE_ROW.match(line):
            rows.append([p.strip() for p in line.split(",")])
        elif rows and line.strip():
            break
        elif line.lstrip().startswith(",") and header is None:
            header = [_canonical(c) for c in line.split(",")[1:]]
    if header is None or not rows:
        raise ValueError("not a Fama-French daily CSV: no header or no dated rows found")
    frame = pd.DataFrame([r[1 : 1 + len(header)] for r in rows], columns=header)
    frame.index = pd.to_datetime([r[0] for r in rows], format="%Y%m%d")
    out = frame.apply(pd.to_numeric, errors="coerce")
    return out.where(~out.isin([-99.99, -999.0])) / 100.0


def _fetch_csv(zip_name: str) -> str:
    import time

    import requests

    for attempt in range(3):
        try:
            res = requests.get(FRENCH_URL + zip_name, timeout=30,
                               headers={"User-Agent": "quant-lab research (educational)"})
            res.raise_for_status()
            break
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
        members = [m for m in zf.infolist() if m.filename.lower().endswith(".csv")]
        if len(members) != 1 or members[0].file_size > MAX_CSV_BYTES:
            raise ValueError(f"unexpected contents in {zip_name}")
        return zf.read(members[0]).decode("latin-1").replace("\r\n", "\n")


def load_french_factors(cache_dir: Path | str | None = CACHE_DIR, refresh: bool = False) -> pd.DataFrame:
    """Mkt-RF, SMB, HML, RMW, CMA, RF, MOM and STR as daily decimals, on the dates all three files share."""
    path = Path(cache_dir) if cache_dir else None
    frames = []
    for key, zip_name in FILES.items():
        cached = path / f"{key}.csv" if path else None
        if cached is not None and cached.exists() and not refresh:
            text = cached.read_text(encoding="latin-1")
        else:
            text = _fetch_csv(zip_name)
            if cached is not None:
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text(text, encoding="latin-1", newline="\n")
        frames.append(parse_french_csv(text))
    return pd.concat(frames, axis=1, join="inner")


def factor_regression(
    returns: pd.Series,
    factors: pd.DataFrame,
    use: Sequence[str] = FACTORS,
    lags: int = 5,
    periods_per_year: int = 252,
) -> dict | None:
    """Regress daily strategy returns on factors; Newey-West (HAC) standard errors.

    A long-short portfolio is already an excess return, so it is regressed as it is. Also reports the
    R-squared without the reversal factor, to show how much of the return it explains.
    ``None`` when the strategy never moves.
    """
    data = pd.concat([returns.rename("y"), factors[list(use)]], axis=1, join="inner").dropna()
    if len(data) < 60 or not data["y"].std() > 0:
        return None
    x = sm.add_constant(data[list(use)])
    fit = sm.OLS(data["y"], x).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    without = [f for f in use if f != "STR"]
    r2_without = float(sm.OLS(data["y"], sm.add_constant(data[without])).fit().rsquared) if "STR" in use else None
    return {
        "alpha_annual": float(fit.params["const"] * periods_per_year),
        "alpha_t": float(fit.tvalues["const"]),
        "betas": {f: {"beta": float(fit.params[f]), "t": float(fit.tvalues[f])} for f in use},
        "r2": float(fit.rsquared),
        "r2_without_str": r2_without,
        "corr_str": float(data["y"].corr(data["STR"])) if "STR" in use else None,
        "n_obs": len(data),
        "from": str(data.index[0].date()),
        "to": str(data.index[-1].date()),
    }
