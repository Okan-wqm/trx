"""Experiment 1. The rules are fixed in research/001-tsmom.md; do not tune them here."""
from pathlib import Path

import pandas as pd

from trx import data, journal
from trx.cli import report
from trx.portfolio import simulate, trend_weights
from trx.research import WalkForward, summary

UNIVERSE = ["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "LQD",
            "GLD", "SLV", "USO", "DBC", "FXE", "FXY", "FXB", "FXA", "FXC", "FXF"]
START = "2013-01-01"
VARIANTS = {"long/short": {"gross": 2.0, "short": True}, "sadece long": {"gross": 1.0, "short": False}}
CACHE = Path("data/tsmom")


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    CACHE.mkdir(parents=True, exist_ok=True)
    bars = {}
    for symbol in UNIVERSE:
        path = CACHE / f"{symbol}.csv"
        if not path.exists():
            data.fetch_yahoo(symbol, 20).to_csv(path)
        bars[symbol] = data.load_csv(path)
    if not (CACHE / "tbill.csv").exists():
        data.fetch_tbill().to_csv(CACHE / "tbill.csv", index_label="date")
    close = pd.DataFrame({s: b["close"] for s, b in bars.items()}).dropna()
    open_ = pd.DataFrame({s: b["open"] for s, b in bars.items()}).reindex(close.index)
    rate = pd.read_csv(CACHE / "tbill.csv", index_col=0, parse_dates=True)["tbill"]
    rate = rate.reindex(close.index, method="ffill").bfill()
    days = close.index.to_series().diff().dt.days.fillna(0)
    return open_, close, (1 + rate.shift(1).fillna(0) * days / 365).cumprod()


def main() -> None:
    open_, close, cash = load()
    print(f"{close.shape[1]} varlık, {close.index[0].date()} - {close.index[-1].date()}, {len(close)} gün")
    for name, rules in VARIANTS.items():
        result = simulate(open_, close, trend_weights(close, cash, **rules), cash, START)
        passive = simulate(open_, close, trend_weights(close, cash, rules["gross"], False, passive=True), cash, START)
        drop = result.equity / result.equity.cummax().clip(lower=1.0) - 1
        halted = str(drop.index[drop <= -0.20][0].date()) if (drop <= -0.20).any() else ""
        wf = WalkForward(result, passive, halted, [], None)

        def evaluate(trials: int) -> dict:
            ok, reasons = wf.verdict(trials)
            return {"passed": ok, "sharpe": round(summary(result)["sharpe"], 3), "reasons": reasons}

        config = {"start": START, "universe": UNIVERSE, **rules}
        trials, _ = journal.record(Path("research/journal.jsonl"), f"TSMOM {name}", config, evaluate)
        print(report(f"TSMOM 12 ay, {name}", wf, trials), "\n")


if __name__ == "__main__":
    main()
