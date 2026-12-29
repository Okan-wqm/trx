"""Load, validate and download OHLC bars."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["open", "high", "low", "close"]


def validate(df: pd.DataFrame) -> pd.DataFrame:
    """Return clean OHLC bars, or raise if the data cannot be trusted."""
    df = df.rename(columns=lambda c: str(c).strip().lower())
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    df = df[COLUMNS].astype(float)
    if not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)
    if df.empty:
        raise ValueError("no bars")
    if df.index.has_duplicates:
        raise ValueError("duplicate timestamps")
    df = df.sort_index()
    if not np.isfinite(df.to_numpy()).all() or (df <= 0).any().any():
        raise ValueError("prices must be finite and positive")
    # Tolerance absorbs rounding in adjusted prices.
    tol = 1e-6 * df["close"]
    bad = (df["high"] + tol < df[["open", "close", "low"]].max(axis=1)) | (
        df["low"] - tol > df[["open", "close", "high"]].min(axis=1)
    )
    if bad.any():
        raise ValueError(f"inconsistent OHLC in {int(bad.sum())} bars, first: {df.index[bad][0]}")
    df.index.name = "date"
    return df


def load_csv(path: str | Path) -> pd.DataFrame:
    return validate(pd.read_csv(path, index_col=0, parse_dates=True))


def parse_yahoo(payload: dict, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Turn a Yahoo chart response into split/dividend-adjusted daily bars.

    The bar of the current day is dropped: it is still changing, and trading on
    it would not match what the backtest measured.
    """
    result = payload["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    tz = result["meta"].get("exchangeTimezoneName", "UTC")
    index = pd.to_datetime(result["timestamp"], unit="s", utc=True).tz_convert(tz)
    df = pd.DataFrame({c: quote[c] for c in COLUMNS}, index=index, dtype=float)
    adj = result["indicators"].get("adjclose")
    if adj:
        ratio = pd.Series(adj[0]["adjclose"], index=index, dtype=float) / df["close"]
        df = df.mul(ratio, axis=0)
    df = df.dropna()
    df.index = df.index.normalize().tz_localize(None)
    today = (now or pd.Timestamp.now(tz="UTC")).tz_convert(tz).normalize().tz_localize(None)
    df = df[df.index < today]
    return validate(df[~df.index.duplicated(keep="first")])


def fetch_yahoo(symbol: str, years: int = 15) -> pd.DataFrame:
    """Download daily bars. Examples: SPY, AAPL, THYAO.IS, EURUSD=X, USDTRY=X."""
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}"
        f"?range={years}y&interval=1d"
    )
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return parse_yahoo(json.load(response))
