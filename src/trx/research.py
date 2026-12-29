"""Metrics and walk-forward validation."""
from __future__ import annotations

from dataclasses import dataclass, replace
from statistics import NormalDist

import numpy as np
import pandas as pd

from .engine import Costs, Result, Risk, run
from .strategies import CANDIDATES, Candidate, Sizing, bars_per_year, target_weights


SIGNIFICANCE = 0.05
MIN_SHARPE = 0.5


def sharpe(returns: pd.Series) -> float:
    std = returns.std()
    if len(returns) < 2 or not std > 0:
        return 0.0
    return float(returns.mean() / std * np.sqrt(bars_per_year(returns.index)))


def p_value(returns: pd.Series, block: int = 20, reps: int = 2000, seed: int = 0) -> float:
    """Chance of a mean this high if the true mean were zero (block bootstrap)."""
    x = returns.to_numpy()
    if len(x) < 2 * block or x.std() == 0:
        return 1.0
    centered = x - x.mean()
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, len(x), size=(reps, int(np.ceil(len(x) / block))))
    offsets = np.arange(block)
    hits = 0
    for row in starts:
        sample = centered[(row[:, None] + offsets).ravel()[: len(x)] % len(x)]
        hits += sample.mean() >= x.mean()
    return (hits + 1) / (reps + 1)


def alpha_test(returns: pd.Series, benchmark: pd.Series) -> tuple[float, float]:
    """Yearly return not explained by the benchmark, and its one-sided p-value.

    Regression with Newey-West errors, which allow for autocorrelation and
    changing volatility.
    """
    y = returns.to_numpy()
    x = np.column_stack([np.ones(len(y)), benchmark.to_numpy()])
    if y.std() == 0 or x[:, 1].std() == 0:
        return 0.0, 1.0
    bread = np.linalg.inv(x.T @ x)
    coef = bread @ x.T @ y
    score = x * (y - x @ coef)[:, None]
    lags = int(4 * (len(y) / 100) ** (2 / 9))
    meat = score.T @ score
    for lag in range(1, lags + 1):
        cross = score[lag:].T @ score[:-lag]
        meat += (1 - lag / (lags + 1)) * (cross + cross.T)
    error = np.sqrt((bread @ meat @ bread)[0, 0])
    return (float(coef[0] * bars_per_year(returns.index)),
            1 - NormalDist().cdf(float(coef[0] / error)))


def detectable_sharpe(years: float, level: float, power: float = 0.8) -> float:
    """Smallest true Sharpe that this much data would reveal `power` of the time."""
    z = NormalDist().inv_cdf
    return (z(1 - level) + z(power)) / np.sqrt(years)


def summary(result: Result) -> dict:
    eq, r = result.equity, result.returns
    years = max((eq.index[-1] - eq.index[0]).total_seconds() / (365.25 * 86400), 1e-9)
    path = np.concatenate([[result.start], eq.to_numpy()])
    total = path[-1] / path[0] - 1
    return {
        "total": total,
        "cagr": (1 + total) ** (1 / years) - 1 if total > -1 else -1.0,
        "sharpe": sharpe(r),
        "max_dd": float((path / np.maximum.accumulate(path) - 1).min()),
        "p": p_value(r),
        "trades": result.account.trades,
        "costs": result.account.costs_paid / result.start,
    }


def pick(df, weights, costs, risk, begin, end) -> tuple[Candidate | None, float]:
    """Best candidate on [begin, end), or None if nothing made money after costs."""
    best, best_score = None, 0.0
    for candidate, w in weights:
        score = sharpe(run(df, w, costs, risk, begin=begin, end=end).returns)
        if score > best_score:
            best, best_score = candidate, score
    return best, best_score


def _all_weights(df, sizing, candidates):
    return [(c, target_weights(df, c, sizing)) for c in candidates]


@dataclass
class WalkForward:
    result: Result  # without the permanent stop, so the whole period is measured
    benchmark: Result
    halted_on: str  # when the drawdown limit would have stopped a real account
    picks: list
    in_sample: float | None  # None when nothing was fitted

    def verdict(self, trials: int = 1) -> tuple[bool, list[str]]:
        """Pass or fail. `trials` is how many experiments were tried so far;
        the significance level is divided by it (Bonferroni)."""
        level = SIGNIFICANCE / trials
        s, b = summary(self.result), summary(self.benchmark)
        _, alpha_p = alpha_test(self.result.returns, self.benchmark.returns)
        reasons = []
        if s["sharpe"] < MIN_SHARPE:
            reasons.append(f"Sharpe {s['sharpe']:.2f} < {MIN_SHARPE:.2f}")
        if s["p"] > level:
            reasons.append(f"kazanç anlamlı değil (p={s['p']:.3f} > {level:.4f})")
        if alpha_p > level:
            reasons.append(f"alfa anlamlı değil (p={alpha_p:.3f} > {level:.4f})")
        if s["sharpe"] <= b["sharpe"]:
            reasons.append(f"al-tut daha iyi (Sharpe {b['sharpe']:.2f})")
        if self.halted_on:
            reasons.append(f"azami kayıp sınırı {self.halted_on} tarihinde dolardı")
        return not reasons, reasons


def walk_forward(df: pd.DataFrame, costs: Costs, risk: Risk, sizing: Sizing,
                 train: int, test: int, candidates=CANDIDATES) -> WalkForward:
    """Choose on the past `train` bars, trade the next `test` bars, roll forward.

    Only the unseen bars count. The stitched weights run through one account, so
    switching strategies pays its costs.
    """
    warmup = 1 + max(sizing.vol_window, *(max(int(v) for v in c.params.values()) for c in candidates))
    if len(df) < warmup + train + test:
        raise ValueError(f"need at least {warmup + train + test} bars, got {len(df)}")
    weights = _all_weights(df, sizing, candidates)
    measure = replace(risk, max_drawdown=1.0)
    stitched = pd.Series(0.0, index=df.index)
    first = warmup + train
    picks, scores = [], []
    for begin in range(first, len(df), test):
        end = min(begin + test, len(df))
        chosen, score = pick(df, weights, costs, measure, begin - train, begin)
        scores.append(score)
        picks.append((df.index[begin], chosen))
        if chosen is not None:
            w = next(w for c, w in weights if c is chosen)
            # The decision for bar i is made at bar i-1's close.
            stitched.iloc[begin - 1 : end - 1] = w.iloc[begin - 1 : end - 1]
    result = run(df, stitched, costs, measure, begin=first)
    halted_on = run(df, stitched, costs, risk, begin=first).account.halted_on
    hold = pd.Series(1.0, index=df.index)
    no_limits = Risk(max_drawdown=1.0, daily_loss=1.0, band=0.1)
    benchmark = run(df, hold, costs, no_limits, begin=first)
    return WalkForward(result, benchmark, halted_on, picks, float(np.mean(scores)))


def current_pick(df, costs, risk, sizing, train, candidates=CANDIDATES) -> Candidate | None:
    """The candidate walk-forward would trade next."""
    weights = _all_weights(df, sizing, candidates)
    measure = replace(risk, max_drawdown=1.0)
    return pick(df, weights, costs, measure, max(1, len(df) - train), len(df))[0]
