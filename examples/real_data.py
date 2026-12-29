"""Walk-forward on real history that ships inside two PyPI packages.

pip install -e '.[examples]' && python examples/real_data.py
"""
from pathlib import Path

import arch.data.nasdaq
import arch.data.sp500
from backtesting.test import EURUSD, GOOG

from trx.cli import experiment
from trx.data import validate
from trx.engine import Costs, Risk
from trx.strategies import Sizing

STOCK, FX = Costs(5.0, 0.0, 0.01), Costs(1.0, 0.01, 0.01)
LONG_SHORT, LONG_ONLY = Sizing(), Sizing(allow_short=False)

RUNS = [
    ("S&P 500 günlük, long/short", arch.data.sp500.load(), STOCK, LONG_SHORT, 1000, 250),
    ("S&P 500 günlük, sadece long", arch.data.sp500.load(), STOCK, LONG_ONLY, 1000, 250),
    ("NASDAQ günlük, long/short", arch.data.nasdaq.load(), STOCK, LONG_SHORT, 1000, 250),
    ("NASDAQ günlük, sadece long", arch.data.nasdaq.load(), STOCK, LONG_ONLY, 1000, 250),
    ("GOOG günlük, sadece long", GOOG, STOCK, LONG_ONLY, 750, 250),
    ("EUR/USD saatlik, 1 bps masraf", EURUSD, FX, LONG_SHORT, 1000, 250),
    ("EUR/USD saatlik, masrafsız", EURUSD, Costs(0, 0, 0), LONG_SHORT, 1000, 250),
]

if __name__ == "__main__":
    for name, df, costs, sizing, train, test in RUNS:
        print(experiment(name, validate(df), costs, Risk(), sizing, train, test,
                         Path("research/journal.jsonl")), "\n")
