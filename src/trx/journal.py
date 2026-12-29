"""Experiment journal. Every test is recorded, failures included, because the more
ideas are tried the easier it is for a worthless one to look good by luck."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path


def record(path: Path, name: str, config: dict, evaluate) -> tuple[int, object]:
    """Register the experiment, call `evaluate(trials)`, store and return its outcome.

    Repeating an identical experiment does not raise the count.
    """
    entries = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    config = json.loads(json.dumps(config))
    keys = [(e["name"], e["config"]) for e in entries]
    known = (name, config) in keys
    trials = len(entries) + (not known)
    outcome = evaluate(trials)
    if not known:
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"date": date.today().isoformat(), "name": name, "config": config, "outcome": outcome}
        with path.open("a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return trials, outcome
