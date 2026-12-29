"""Account simulation shared by the backtest and paper trading."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Costs:
    trade_bps: float = 5.0  # commission + half spread + slippage, per side
    long_annual: float = 0.0  # holding cost of long exposure (e.g. FX swap)
    short_annual: float = 0.01  # holding cost of short exposure (borrow or swap)


@dataclass(frozen=True)
class Risk:
    max_drawdown: float = 0.20  # stop trading for good, until a person resets
    daily_loss: float = 0.03  # stay flat for the rest of the day (intraday bars)
    band: float = 0.10  # ignore rebalances smaller than this share of equity


@dataclass
class Account:
    cash: float = 10_000.0
    units: float = 0.0
    peak: float = 0.0
    day: str = ""
    day_start: float = 0.0
    day_blocked: bool = False
    halted_on: str = ""  # set once the drawdown limit is hit
    last_close: float = 0.0
    last_time: str = ""
    trades: int = 0
    costs_paid: float = 0.0

    @property
    def halted(self) -> bool:
        return bool(self.halted_on)

    def equity(self, price: float) -> float:
        return self.cash + self.units * price


def step(acct: Account, time: pd.Timestamp, open_: float, close: float,
         target: float, costs: Costs, risk: Risk) -> float:
    """Process one bar: trade to `target` at the open, then mark at the close."""
    day = str(time.date())
    if acct.last_time:
        previous = pd.Timestamp(acct.last_time)
        if time <= previous:
            raise ValueError("bars must move forward in time")
        years = (time - previous).total_seconds() / (365.25 * 86400)
        rate = costs.long_annual if acct.units > 0 else costs.short_annual
        carry = abs(acct.units) * acct.last_close * rate * years
        acct.cash -= carry
        acct.costs_paid += carry
    if day != acct.day:
        acct.day, acct.day_blocked = day, False
        acct.day_start = acct.equity(acct.last_close) if acct.last_close else acct.cash

    if acct.halted or acct.day_blocked:
        target = 0.0
    equity = acct.equity(open_)
    if equity > 0:
        weight = acct.units * open_ / equity
        closing = target == 0.0 and acct.units != 0.0
        if closing or abs(target - weight) > risk.band:
            units = target * equity / open_
            delta = units - acct.units
            fee = abs(delta) * open_ * costs.trade_bps / 1e4
            acct.cash -= delta * open_ + fee
            acct.units = units
            acct.trades += 1
            acct.costs_paid += fee

    equity = acct.equity(close)
    acct.last_close, acct.last_time = close, time.isoformat()
    acct.peak = max(acct.peak, equity, acct.day_start)
    if not acct.halted and equity <= acct.peak * (1 - risk.max_drawdown):
        acct.halted_on = day
    if equity <= acct.day_start * (1 - risk.daily_loss):
        acct.day_blocked = True
    return equity


@dataclass
class Result:
    equity: pd.Series
    account: Account
    start: float

    @property
    def returns(self) -> pd.Series:
        previous = self.equity.shift(1).fillna(self.start)
        return self.equity / previous - 1


def run(df: pd.DataFrame, weights: pd.Series, costs: Costs, risk: Risk,
        start: float = 10_000.0, begin: int = 1, end: int | None = None) -> Result:
    """Simulate bars [begin, end). Each bar trades the weight known at the prior close."""
    if begin < 1:
        raise ValueError("begin must be >= 1: a bar needs the previous bar's signal")
    end = len(df) if end is None else end
    acct = Account(cash=start, peak=start)
    opens, closes = df["open"].to_numpy(), df["close"].to_numpy()
    targets, times = weights.reindex(df.index).to_numpy(), df.index
    curve = np.empty(end - begin)
    for i in range(begin, end):
        curve[i - begin] = step(acct, times[i], float(opens[i]), float(closes[i]),
                                float(targets[i - 1]), costs, risk)
    return Result(pd.Series(curve, index=times[begin:end]), acct, start)
