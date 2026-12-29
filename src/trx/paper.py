"""Paper trading: replays each new bar through the same engine as the backtest."""
from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from .engine import Account, Costs, Risk, step
from .strategies import Candidate, Sizing, target_weights


def create(path: Path, df: pd.DataFrame, candidate: Candidate, costs: Costs,
           risk: Risk, sizing: Sizing, cash: float) -> dict:
    if path.exists():
        raise FileExistsError(f"{path} already exists")
    state = {
        "strategy": candidate.name, "params": candidate.params,
        "costs": asdict(costs), "risk": asdict(risk), "sizing": asdict(sizing),
        "start_cash": cash, "cursor": df.index[-1].isoformat(),
        "account": asdict(Account(cash=cash, peak=cash)), "history": [],
    }
    save(path, state)
    return state


def save(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    os.replace(tmp, path)


def update(path: Path, df: pd.DataFrame) -> tuple[dict, float]:
    """Process bars newer than the last run. Returns the state and the next target."""
    state = json.loads(path.read_text())
    acct = Account(**state["account"])
    costs, risk = Costs(**state["costs"]), Risk(**state["risk"])
    candidate = Candidate(state["strategy"], state["params"])
    weights = target_weights(df, candidate, Sizing(**state["sizing"]))
    cursor = pd.Timestamp(state["cursor"])
    if cursor not in df.index:
        raise ValueError(f"data has no bar for the last processed time {cursor}")
    # Adjusted prices are rewritten after a dividend or split; rescale the holding.
    if acct.last_close:
        acct.units *= acct.last_close / float(df["close"].loc[cursor])
        acct.last_close = float(df["close"].loc[cursor])
    for i in range(df.index.get_loc(cursor) + 1, len(df)):
        equity = step(acct, df.index[i], float(df["open"].iloc[i]), float(df["close"].iloc[i]),
                      float(weights.iloc[i - 1]), costs, risk)
        state["history"].append([df.index[i].isoformat(), round(equity, 2), acct.units])
    state["account"], state["cursor"] = asdict(acct), df.index[-1].isoformat()
    save(path, state)
    return state, 0.0 if acct.halted else float(weights.iloc[-1])
