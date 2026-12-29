"""Multi-asset time-series momentum (Moskowitz, Ooi, Pedersen 2012).

Once a month, hold each asset long if it beat cash over the past year and short
(or not at all) otherwise, sized by inverse volatility. Nothing is fitted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import Account, Result


def month_ends(index: pd.DatetimeIndex) -> np.ndarray:
    """True on the last bar of each month. The final bar is never one: whether
    the month is over is not known yet."""
    months = index.to_period("M")
    return np.append(months[1:] != months[:-1], False)


def trend_weights(close: pd.DataFrame, cash: pd.Series, gross: float, short: bool,
                  passive: bool = False, lookback: int = 252, vol_window: int = 60,
                  asset_vol: float = 0.40) -> pd.DataFrame:
    """Month-end target weights. `passive` holds every asset long: the benchmark."""
    excess = close.div(cash, axis=0)
    signal = np.sign(excess / excess.shift(lookback) - 1)
    if passive:
        signal = signal.where(signal.isna(), 1.0)
    elif not short:
        signal = signal.clip(lower=0.0)
    vol = close.pct_change().rolling(vol_window).std() * np.sqrt(252)
    weights = signal * asset_vol / vol / close.shape[1]
    total = weights.abs().sum(axis=1)
    weights = weights.mul((gross / total.where(total > gross)).fillna(1.0), axis=0)
    return weights[month_ends(close.index)].dropna()


def simulate(open_: pd.DataFrame, close: pd.DataFrame, weights: pd.DataFrame, cash: pd.Series,
             start: str, trade_bps: float = 5.0, borrow: float = 0.01) -> Result:
    """Trade each month-end target at the next open. Returns wealth relative to
    cash, so its returns are excess returns.

    Idle cash earns the T-bill rate. Shorts and borrowed cash cost `borrow` a year more.
    """
    o, c, bank = open_.to_numpy(), close.to_numpy(), cash.to_numpy()
    index = close.index
    targets = {index.get_loc(t) + 1: w for t, w in zip(weights.index, weights.to_numpy())}
    begin = index.searchsorted(pd.Timestamp(start))
    # Start in the position decided at the last month-end before `start`.
    earlier = [i for i in targets if i <= begin]
    if earlier:
        targets[begin] = targets[max(earlier)]
    units, money, wealth = np.zeros(c.shape[1]), 1.0, []
    trades, paid = 0, 0.0
    for i in range(begin, len(index)):
        if i > begin:
            years = (index[i] - index[i - 1]).days / 365.25
            debt = -np.minimum(units, 0) @ c[i - 1] + max(-money, 0.0)
            money = money * bank[i] / bank[i - 1] - debt * borrow * years
            paid += debt * borrow * years
        if i in targets:
            wanted = targets[i] * (money + units @ o[i]) / o[i]
            fee = np.abs(wanted - units) @ o[i] * trade_bps / 1e4
            money -= (wanted - units) @ o[i] + fee
            trades += int(np.count_nonzero(np.abs(wanted - units) * o[i] > 1e-6))
            paid += fee
            units = wanted
        wealth.append((money + units @ c[i]) * bank[begin] / bank[i])
    return Result(pd.Series(wealth, index=index[begin:]), Account(trades=trades, costs_paid=paid), 1.0)
