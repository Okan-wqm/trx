"""Experiment 2. The rules are fixed in research/002-secim.md; do not tune them here."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from trx import data, journal
from trx.cli import report
from trx.engine import Account, Costs, Result, Risk
from trx.research import WalkForward, alpha_test, sharpe, summary, walk_forward
from trx.strategies import Sizing

STOCKS = ["AAPL", "MSFT", "AMZN", "INTC", "IBM", "JPM", "C", "GE", "F", "BA",
          "CAT", "XOM", "JNJ", "PFE", "PG", "KO", "WMT", "DIS", "T", "NKE"]
PAIRS = ["EUR/USD", "USD/JPY", "GBP/USD", "USD/CHF", "AUD/USD", "USD/CAD",
         "NZD/USD", "EUR/GBP", "EUR/JPY", "EUR/CHF", "EUR/SEK", "EUR/NOK"]
SPLIT, TOP, MIN_SHARPE = "2018-12-31", 5, 0.5
CACHE = Path("data/selection")


def evaluate(symbol: str) -> tuple[str, pd.Series, pd.Series]:
    path = CACHE / f"{symbol.replace('/', '')}.csv"
    if not path.exists():
        data.fetch(symbol, 27).to_csv(path)
    fx = "/" in symbol
    costs = Costs(1.0, 0.01, 0.01) if fx else Costs(5.0, 0.0, 0.01)
    wf = walk_forward(data.load_csv(path), costs, Risk(), Sizing(allow_short=fx), 1000, 250)
    return symbol, wf.result.returns, wf.benchmark.returns


def basket(returns: pd.DataFrame) -> Result:
    daily = returns.fillna(0.0).mean(axis=1)
    return Result((1 + daily).cumprod(), Account(), 1.0)


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(evaluate, STOCKS + PAIRS))
    system = pd.DataFrame({s: r for s, r, _ in rows})
    hold = pd.DataFrame({s: b for s, _, b in rows})
    later = system.index > SPLIT

    def stats(symbol, mask):
        r, b = system.loc[mask, symbol].dropna(), hold.loc[mask, symbol].dropna()
        return sharpe(r), *alpha_test(r, b), sharpe(b)

    table = pd.DataFrame([[s, *stats(s, ~later), *stats(s, later)] for s in system.columns],
                         columns=["sembol", "S1", "alfa1", "p1", "altut1", "S2", "alfa2", "p2", "altut2"]).set_index("sembol")
    good = table[(table["S1"] >= MIN_SHARPE) & (table["alfa1"] > 0)]
    chosen = good.nlargest(TOP, "S1").index.tolist()
    print(f"1. dönem {system.index[0].date()} - {SPLIT}, 2. dönem sonrası. S = Sharpe")
    print(table.sort_values("S1", ascending=False).round(2).to_string())
    print(f"\nSıra korelasyonu S1-S2: {table['S1'].rank().corr(table['S2'].rank()):.2f}")
    print(f"Ortalama S2: seçilenler {table.loc[chosen, 'S2'].mean():.2f}, tümü {table['S2'].mean():.2f}")
    print("Seçilenler:", chosen, "\n")
    if not chosen:
        return
    result, bench = basket(system.loc[later, chosen]), basket(hold.loc[later, chosen])
    drop = result.equity / result.equity.cummax().clip(lower=1.0) - 1
    halted = str(drop.index[drop <= -0.20][0].date()) if (drop <= -0.20).any() else ""
    wf = WalkForward(result, bench, halted, [], None)

    def outcome(trials: int) -> dict:
        ok, reasons = wf.verdict(trials)
        return {"passed": ok, "sharpe": round(summary(result)["sharpe"], 3), "reasons": reasons}

    config = {"split": SPLIT, "top": TOP, "universe": STOCKS + PAIRS, "chosen": chosen}
    trials, _ = journal.record(Path("research/journal.jsonl"), "Seçilmiş enstrümanlar", config, outcome)
    print(report("Seçilmiş sepet", wf, trials))


if __name__ == "__main__":
    main()
