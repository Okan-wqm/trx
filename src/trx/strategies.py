"""Strategies. Each returns a signal in [-1, 1] per bar, using only bars up to and
including that bar. The engine trades it at the NEXT bar's open."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


def bars_per_year(index: pd.DatetimeIndex) -> float:
    years = (index[-1] - index[0]).total_seconds() / (365.25 * 86400)
    return (len(index) - 1) / years if years > 0 else 252.0


def sma_trend(df: pd.DataFrame, fast: int, slow: int) -> pd.Series:
    """Long while the fast average is above the slow one, short below."""
    f, s = df["close"].rolling(fast).mean(), df["close"].rolling(slow).mean()
    return np.sign(f - s).fillna(0.0)


def momentum(df: pd.DataFrame, lookback: int) -> pd.Series:
    """Follow the sign of the past return."""
    return np.sign(df["close"].pct_change(lookback)).fillna(0.0)


def donchian(df: pd.DataFrame, entry: int) -> pd.Series:
    """Breakout: flip when the close leaves the previous `entry`-bar range."""
    upper = df["high"].rolling(entry).max().shift(1)
    lower = df["low"].rolling(entry).min().shift(1)
    signal = pd.Series(np.nan, index=df.index)
    signal[df["close"] > upper] = 1.0
    signal[df["close"] < lower] = -1.0
    return signal.ffill().fillna(0.0)


def reversion(df: pd.DataFrame, window: int, z: float) -> pd.Series:
    """Fade moves of more than `z` standard deviations; exit at the average."""
    mean, std = df["close"].rolling(window).mean(), df["close"].rolling(window).std()
    score = ((df["close"] - mean) / std.where(std > 0)).to_numpy()
    out = np.zeros(len(df))
    position = 0.0
    for i, s in enumerate(score):
        if np.isfinite(s):
            if s <= -z:
                position = 1.0
            elif s >= z:
                position = -1.0
            elif position * s >= 0:
                position = 0.0
        out[i] = position
    return pd.Series(out, index=df.index)


STRATEGIES = {
    "sma_trend": sma_trend,
    "momentum": momentum,
    "donchian": donchian,
    "reversion": reversion,
}


@dataclass(frozen=True)
class Candidate:
    name: str
    params: dict = field(default_factory=dict)

    def __str__(self) -> str:
        return f"{self.name}({', '.join(f'{k}={v}' for k, v in self.params.items())})"


# Deliberately small: every extra combination raises the odds of a lucky winner.
CANDIDATES = [
    Candidate("sma_trend", {"fast": 10, "slow": 50}),
    Candidate("sma_trend", {"fast": 20, "slow": 100}),
    Candidate("sma_trend", {"fast": 50, "slow": 200}),
    Candidate("momentum", {"lookback": 60}),
    Candidate("momentum", {"lookback": 120}),
    Candidate("momentum", {"lookback": 250}),
    Candidate("donchian", {"entry": 20}),
    Candidate("donchian", {"entry": 55}),
    Candidate("reversion", {"window": 5, "z": 1.5}),
    Candidate("reversion", {"window": 20, "z": 2.0}),
]


@dataclass(frozen=True)
class Sizing:
    target_vol: float = 0.10  # yearly volatility aimed for
    vol_window: int = 60
    max_leverage: float = 1.0
    allow_short: bool = True


def target_weights(df: pd.DataFrame, candidate: Candidate, sizing: Sizing) -> pd.Series:
    """Signal scaled so that calm and wild markets carry similar risk."""
    signal = STRATEGIES[candidate.name](df, **candidate.params)
    if not sizing.allow_short:
        signal = signal.clip(lower=0.0)
    vol = df["close"].pct_change().rolling(sizing.vol_window).std()
    # Trailing bar count, so the scale never depends on future bars.
    elapsed = df.index.to_series().diff(sizing.vol_window).dt.total_seconds()
    yearly = sizing.vol_window * 365.25 * 86400 / elapsed
    vol = vol * np.sqrt(yearly)
    scale = (sizing.target_vol / vol.where(vol > 0)).clip(upper=sizing.max_leverage)
    return (signal * scale).fillna(0.0)
