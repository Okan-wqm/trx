"""Find US companies whose price has fallen while the business is healthy and growing.

Fundamentals come from SEC filings, prices from Yahoo. This produces a research
list, not buy signals: research/003-ucuz-saglam.md shows the idea has not beaten
the market since 2014.
"""
from __future__ import annotations

import json
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import data

SEC = "https://data.sec.gov"
MIN_REVENUE, MIN_CAP, MIN_PRICE = 500e6, 2e9, 5.0
MIN_FSCORE, MIN_GROWTH, MIN_DROP, MIN_YIELD = 6, 0.05, 0.30, 0.04

REVENUE = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"]
COST = ["CostOfRevenue", "CostOfGoodsAndServicesSold"]
CAPEX = ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"]
SHARES = ["WeightedAverageNumberOfDilutedSharesOutstanding"]


def _sec(path: str) -> dict:
    # SEC allows 10 requests a second.
    time.sleep(0.35)
    return json.loads(data._download(f"{SEC}/{path}", agent="trx-research/0.1"))


def frame(tags: list[str], period: str, unit: str = "USD") -> pd.Series:
    """One reported number for every company. With several tags, the largest wins,
    because totals are at least as large as their parts."""
    parts = []
    for tag in tags:
        try:
            rows = _sec(f"api/xbrl/frames/us-gaap/{tag}/{unit}/{period}.json")["data"]
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            continue
        parts.append(pd.Series({r["cik"]: float(r["val"]) for r in rows}))
    return pd.concat(parts, axis=1).max(axis=1) if parts else pd.Series(dtype=float)


def fundamentals(year: int, quarter: str) -> pd.DataFrame:
    y, prev = f"CY{year}", f"CY{year - 1}"
    last_year_quarter = f"CY{int(quarter[:4]) - 1}{quarter[4:]}"
    columns = {}
    for suffix, period in (("", y), ("_prev", prev)):
        columns |= {
            "revenue" + suffix: frame(REVENUE, period),
            "cost" + suffix: frame(COST, period),
            "gross" + suffix: frame(["GrossProfit"], period),
            "income" + suffix: frame(["NetIncomeLoss"], period),
            "cash_flow" + suffix: frame(["NetCashProvidedByUsedInOperatingActivities"], period),
            "shares" + suffix: frame(SHARES, period, "shares"),
            "assets" + suffix: frame(["Assets"], period + "Q4I"),
            "current_assets" + suffix: frame(["AssetsCurrent"], period + "Q4I"),
            "current_debts" + suffix: frame(["LiabilitiesCurrent"], period + "Q4I"),
            "debt" + suffix: frame(["LongTermDebtNoncurrent", "LongTermDebt"], period + "Q4I"),
        }
    columns |= {
        "operating": frame(["OperatingIncomeLoss"], y),
        "capex": frame(CAPEX, y),
        "stock_pay": frame(["ShareBasedCompensation"], y),
        "revenue_3y": frame(REVENUE, f"CY{year - 3}"),
        "revenue_q": frame(REVENUE, f"CY{quarter}"),
        "revenue_q_prev": frame(REVENUE, last_year_quarter),
        "operating_q": frame(["OperatingIncomeLoss"], f"CY{quarter}"),
        "shares_q": frame(SHARES, f"CY{quarter}", "shares"),
    }
    return pd.DataFrame(columns)


def fscore(f: pd.DataFrame) -> pd.Series:
    """Piotroski (2000): nine yes/no checks of financial health. Missing data scores 0."""
    def ratios(s):
        gross = f["gross" + s].fillna(f["revenue" + s] - f["cost" + s])
        return (f["income" + s] / f["assets" + s], f["debt" + s].fillna(0) / f["assets" + s],
                f["current_assets" + s] / f["current_debts" + s],
                gross / f["revenue" + s], f["revenue" + s] / f["assets" + s])

    roa, debt, liquidity, margin, turnover = ratios("")
    roa0, debt0, liquidity0, margin0, turnover0 = ratios("_prev")
    checks = [roa > 0, f["cash_flow"] > 0, roa > roa0, f["cash_flow"] / f["assets"] > roa,
              debt <= debt0, liquidity > liquidity0, f["shares"] <= f["shares_prev"],
              margin > margin0, turnover > turnover0]
    return sum(c.astype(int) for c in checks)


def healthy(f: pd.DataFrame) -> pd.DataFrame:
    """Companies that pass every test which needs no price."""
    f = f.assign(
        fscore=fscore(f),
        # Pay in shares is a real cost to owners, so it is not free cash.
        free_cash=f["cash_flow"] - f["capex"] - f["stock_pay"].fillna(0),
        growth_3y=(f["revenue"] / f["revenue_3y"]).where(f["revenue_3y"] > 0) ** (1 / 3) - 1,
        growth_q=f["revenue_q"] / f["revenue_q_prev"].where(f["revenue_q_prev"] > 0) - 1,
    )
    keep = ((f["revenue"] >= MIN_REVENUE) & (f["fscore"] >= MIN_FSCORE) & (f["operating"] > 0)
            & (f["operating_q"] > 0) & (f["free_cash"] > 0) & (f["growth_3y"] >= MIN_GROWTH)
            & (f["growth_q"] > 0) & (f["shares_q"] > 0))
    return f[keep]


def price_facts(cik: int, quarter: str) -> dict | None:
    """Ticker, sector, price and distance from the 3-year high."""
    company = _sec(f"submissions/CIK{cik:010d}.json")
    if not company.get("tickers"):
        return None
    ticker = company["tickers"][0]
    try:
        payload = data._yahoo(ticker, 4)
        close = data.parse_yahoo(payload)["close"]
    except (urllib.error.HTTPError, ValueError, KeyError, TypeError):
        return None
    if (pd.Timestamp.now() - close.index[-1]).days > 10:
        return None  # no longer trades
    window = close[close.index >= close.index[-1] - pd.DateOffset(years=3)]
    splits = payload["chart"]["result"][0].get("events", {}).get("splits", {}).values()
    end = pd.Period(quarter, freq="Q").end_time.timestamp()
    factor = np.prod([s["numerator"] / s["denominator"] for s in splits if s["date"] > end] or [1.0])
    return {"cik": cik, "ticker": ticker, "name": company["name"], "sector": company.get("sicDescription", ""),
            "date": close.index[-1].date().isoformat(), "price": close.iloc[-1],
            "drop": 1 - close.iloc[-1] / window.max(), "split": factor,
            "above_200d": close.iloc[-1] > close.tail(200).mean()}


def run(year: int, quarter: str) -> pd.DataFrame:
    everything = fundamentals(year, quarter)
    f = healthy(everything)
    with ThreadPoolExecutor(4) as pool:
        rows = [r for r in pool.map(lambda c: price_facts(int(c), quarter), f.index) if r]
    table = f.join(pd.DataFrame(rows).set_index("cik"), how="inner")
    table["cap"] = table["price"] * table["shares_q"] * table["split"]
    table["cash_yield"] = table["free_cash"] / table["cap"]
    big = table[(table["cap"] >= MIN_CAP) & (table["price"] >= MIN_PRICE)]
    fallen = big[big["drop"] >= MIN_DROP]
    final = fallen[fallen["cash_yield"] >= MIN_YIELD]
    print(f"{len(everything)} şirket -> sağlam ve büyüyen {len(f)} -> fiyatı bulunan {len(table)} -> "
          f"yeterince büyük {len(big)} -> 3 yıllık zirveden en az %{100 * MIN_DROP:.0f} düşmüş {len(fallen)} -> "
          f"ucuz {len(final)}")
    columns = ["ticker", "name", "sector", "date", "price", "cap", "drop", "cash_yield", "growth_3y",
               "growth_q", "fscore", "above_200d"]
    return final[columns].sort_values("cash_yield", ascending=False).set_index("ticker")


def show(table: pd.DataFrame) -> str:
    rows = [f"{'':7}{'Şirket':30}{'Değer':>8}{'Düşüş':>8}{'NakitGet':>9}{'Büy.3y':>8}{'Büy.Çey':>8}{'F':>3}  Trend"]
    for ticker, r in table.iterrows():
        rows.append(f"{ticker:7}{r['name'][:28]:30}{r['cap'] / 1e9:>7.1f}B{-r['drop']:>8.0%}{r['cash_yield']:>9.1%}"
                    f"{r['growth_3y']:>8.0%}{r['growth_q']:>8.0%}{r['fscore']:>3}  {'yukarı' if r['above_200d'] else 'aşağı'}")
    return "\n".join(rows)


def watch(path: Path) -> str:
    """How a saved list has done since its date, against its own market index."""
    table = pd.read_csv(path, index_col="ticker")
    start = pd.Timestamp(table["date"].iloc[0])

    index = "XU100.IS" if table.index[0].endswith(".IS") else "SPY"
    closes = {t: data.fetch_yahoo(t, 5)["close"] for t in [*table.index, index]}
    # Yahoo can publish the index a day before the shares; compare the same days.
    end = min(c.index[-1] for c in closes.values())
    moves = pd.Series({t: c[:end].iloc[-1] / c[:start].iloc[-1] - 1 for t, c in closes.items()})
    benchmark = moves.pop(index)
    moves = moves.sort_values(ascending=False)
    rows = [f"{t:7}{m:>+8.1%}" for t, m in moves.items()]
    return "\n".join([f"{start.date()} - {end.date()}:", *rows,
                      f"Liste ortalaması {moves.mean():+.1%} | {index} {benchmark:+.1%}"])
