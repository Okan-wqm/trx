"""Experiment 3. The rules are fixed in research/003-ucuz-saglam.md; do not tune them here."""
from pathlib import Path

import pandas as pd

from trx import french, journal
from trx.engine import Account, Result
from trx.research import (MIN_SHARPE, SIGNIFICANCE, alpha_test, detectable_sharpe, summary)

START, COST = "2014-01-01", 0.003


def result(excess: pd.Series) -> Result:
    return Result((1 + excess).cumprod(), Account(), 1.0)


def line(name: str, r: pd.Series, market: pd.Series) -> str:
    s, (alpha, p) = summary(result(r)), alpha_test(r, market.loc[r.index])
    return (f"{name:34}{s['cagr']:>8.1%}{s['sharpe']:>8.2f}{s['max_dd']:>9.1%}"
            f"{alpha:>+8.1%} (p={p:.3f})  kazanç p={s['p']:.3f}")


def main() -> None:
    value_weighted = "Average Value Weighted Returns -- Monthly"
    grid = french.fetch("25_Portfolios_BEME_OP_5x5", value_weighted)
    factors = french.fetch("F-F_Research_Data_Factors")
    losers = french.fetch("10_Portfolios_Prior_60_13", "Value Weight")
    print("sütunlar:", list(grid.columns), "\n", list(losers.columns), "\n")
    market, rf = factors["Mkt-RF"], factors["RF"]

    # Columns run through profitability within each value quintile.
    def cells(value: range, profit: range) -> pd.Series:
        part = grid.iloc[:, [5 * v + p for v in value for p in profit]]
        return (part.mean(axis=1) - rf - COST / 12).dropna()

    good = cells(range(3, 5), range(3, 5))
    series = {"Ucuz + sağlam": good, "Ucuz + kârsız": cells(range(3, 5), range(0, 2)),
              "Sadece çok düşmüş": (losers.iloc[:, 3] - rf - COST / 12).dropna(), "Piyasa": market}
    for label, window in (("2014 sonrası (asıl test)", slice(START, None)), ("1963-2013 (bilgi)", slice("1963-07", "2013-12"))):
        print(f"== {label}\n{'':34}{'Yıllık':>8}{'Sharpe':>8}{'Düşüş':>9}{'Alfa':>8}")
        for name, r in series.items():
            print(line(name, r.loc[window], market))
        print()

    r = good.loc[START:]
    m = market.loc[r.index]
    s, b, (_, alpha_p) = summary(result(r)), summary(result(m)), alpha_test(r, m)
    years = (r.index[-1] - r.index[0]).days / 365.25

    def outcome(trials: int) -> dict:
        level = SIGNIFICANCE / trials
        checks = {f"Sharpe {s['sharpe']:.2f} < {MIN_SHARPE}": s["sharpe"] < MIN_SHARPE,
                  f"kazanç p={s['p']:.3f} > {level:.4f}": s["p"] > level,
                  f"alfa p={alpha_p:.3f} > {level:.4f}": alpha_p > level,
                  f"piyasa daha iyi (Sharpe {b['sharpe']:.2f})": s["sharpe"] <= b["sharpe"],
                  f"düşüş piyasadan derin ({s['max_dd']:.0%} / {b['max_dd']:.0%})": s["max_dd"] < b["max_dd"]}
        reasons = [k for k, failed in checks.items() if failed]
        return {"passed": not reasons, "sharpe": round(s["sharpe"], 3), "reasons": reasons}

    config = {"start": START, "cost": COST, "cells": "BM4-5 x OP4-5"}
    trials, out = journal.record(Path("research/journal.jsonl"), "Ucuz + sağlam", config, outcome)
    print(f"{r.index[0].date()} - {r.index[-1].date()} | deneme no {trials} | fark edilebilecek en küçük "
          f"Sharpe {detectable_sharpe(years, SIGNIFICANCE / trials):.2f}")
    print("KARAR:", "GEÇTİ" if out["passed"] else "KALDI - " + "; ".join(out["reasons"]))


if __name__ == "__main__":
    main()
