"""Command line: trx fetch | test | paper-start | paper"""
from __future__ import annotations

import argparse
import sys
from dataclasses import asdict
from pathlib import Path

from . import bist, data, journal, paper, screen
from .engine import Costs, Risk
from .research import (SIGNIFICANCE, WalkForward, alpha_test, current_pick, detectable_sharpe,
                       summary, walk_forward)
from .strategies import CANDIDATES, Sizing


def report(name: str, wf: WalkForward, trials: int = 1) -> str:
    index = wf.result.equity.index
    rows = [f"== {name}: {index[0].date()} - {index[-1].date()} (görülmemiş veri)",
            f"{'':10}{'Toplam':>10}{'Yıllık':>9}{'Sharpe':>8}{'MaksKayıp':>11}{'İşlem':>7}{'Masraf':>8}"]
    for label, result in (("Sistem", wf.result), ("Al-tut", wf.benchmark)):
        s = summary(result)
        rows.append(f"{label:10}{s['total']:>10.1%}{s['cagr']:>9.1%}{s['sharpe']:>8.2f}"
                    f"{s['max_dd']:>11.1%}{s['trades']:>7}{s['costs']:>8.1%}")
    alpha, alpha_p = alpha_test(wf.result.returns, wf.benchmark.returns)
    years = (index[-1] - index[0]).days / 365.25
    level = SIGNIFICANCE / trials
    trained = "" if wf.in_sample is None else f"Eğitim Sharpe {wf.in_sample:.2f} | "
    rows.append(f"{trained}alfa {alpha:+.1%}/yıl (p={alpha_p:.3f}) | "
                f"kazanç p={summary(wf.result)['p']:.3f}")
    rows.append(f"Deneme no: {trials} -> anlamlılık eşiği {level:.4f} | bu veriyle fark edilebilecek "
                f"en küçük Sharpe: {detectable_sharpe(years, level):.2f}")
    ok, reasons = wf.verdict(trials)
    rows.append("KARAR: GEÇTİ (sıradaki adım sanal hesap)" if ok else "KARAR: KALDI - " + "; ".join(reasons))
    return "\n".join(rows)


def experiment(name: str, df, costs: Costs, risk: Risk, sizing: Sizing,
               train: int, test: int, path: Path) -> str:
    """Run a walk-forward test, record it in the journal and return the report."""
    wf = walk_forward(df, costs, risk, sizing, train, test)
    config = {"start": str(df.index[0]), "train": train, "test": test, "costs": asdict(costs),
              "risk": asdict(risk), "sizing": asdict(sizing), "candidates": [str(c) for c in CANDIDATES]}

    def evaluate(trials: int) -> dict:
        ok, reasons = wf.verdict(trials)
        return {"passed": ok, "sharpe": round(summary(wf.result)["sharpe"], 3), "reasons": reasons}

    trials, _ = journal.record(path, name, config, evaluate)
    return report(name, wf, trials)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trx", description="Strateji testi ve sanal işlem")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("fetch", help="günlük veri indir (hisse: Yahoo, döviz: ECB)")
    p.add_argument("symbol", help="SPY, THYAO.IS, EUR/USD ...")
    p.add_argument("--out", type=Path)
    p.add_argument("--years", type=int, default=15)

    for name, text in (("test", "walk-forward testi"), ("paper-start", "sanal hesap aç")):
        p = sub.add_parser(name, help=text)
        p.add_argument("csv", type=Path)
        p.add_argument("--train", type=int, default=1000, help="eğitim penceresi (bar)")
        p.add_argument("--cost-bps", type=float, default=5.0, help="işlem başına tek yön masraf")
        p.add_argument("--long-carry", type=float, default=0.0, help="yıllık long taşıma maliyeti")
        p.add_argument("--short-carry", type=float, default=0.01, help="yıllık short taşıma maliyeti")
        p.add_argument("--target-vol", type=float, default=0.10)
        p.add_argument("--max-leverage", type=float, default=1.0)
        p.add_argument("--max-drawdown", type=float, default=0.20)
        p.add_argument("--long-only", action="store_true")
        if name == "test":
            p.add_argument("--test", type=int, default=250, help="test penceresi (bar)")
            p.add_argument("--journal", type=Path, default=Path("research/journal.jsonl"))
        else:
            p.add_argument("--state", type=Path, required=True)
            p.add_argument("--cash", type=float, default=10_000.0)

    p = sub.add_parser("paper", help="sanal hesabı yeni barlarla güncelle")
    p.add_argument("csv", type=Path)
    p.add_argument("--state", type=Path, required=True)

    p = sub.add_parser("screen", help="düşmüş ama sağlam ve büyüyen ABD şirketlerini tara")
    p.add_argument("--year", type=int, required=True, help="son tam mali yıl, ör. 2025")
    p.add_argument("--quarter", required=True, help="son açıklanan çeyrek, ör. 2026Q3")
    p.add_argument("--out", type=Path, required=True)

    p = sub.add_parser("screen-bist", help="aynı taramayı Borsa İstanbul için yap")
    p.add_argument("--year", type=int, required=True, help="son tam mali yıl, ör. 2025")
    p.add_argument("--quarter", required=True, help="son açıklanan çeyreğin son ayı, ör. 2026-09")
    p.add_argument("--out", type=Path, required=True)

    p = sub.add_parser("watch", help="kaydedilmiş listeyi endeksle karşılaştır")
    p.add_argument("csv", type=Path)
    args = parser.parse_args(argv)

    if args.cmd == "screen":
        table = screen.run(args.year, args.quarter)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(args.out)
        print(screen.show(table), f"\n\n{len(table)} şirket -> {args.out}")
        return 0
    if args.cmd == "screen-bist":
        table = bist.run(args.year, args.quarter)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(args.out)
        print(bist.funnel(table) + "\n\n" + bist.show(table[table["passed"] >= len(bist.rules(table)) - 1]))
        return 0
    if args.cmd == "watch":
        print(screen.watch(args.csv))
        return 0
    if args.cmd == "fetch":
        out = args.out or Path("data") / f"{args.symbol.replace('/', '')}.csv"
        df = data.fetch(args.symbol, args.years)
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out)
        print(f"{len(df)} bar -> {out} (son: {df.index[-1].date()})")
        return 0

    df = data.load_csv(args.csv)
    if args.cmd == "paper":
        state, target = paper.update(args.state, df)
        acct = state["account"]
        equity = acct["cash"] + acct["units"] * acct["last_close"]
        print(f"{state['strategy']} {state['params']} | {state['cursor'][:10]}")
        print(f"Bakiye: {equity:,.2f} ({equity / state['start_cash'] - 1:+.2%}) | işlem: {acct['trades']}")
        print("DURDURULDU: azami kayıp sınırı" if acct["halted_on"]
              else f"Sonraki açılış için hedef pozisyon: bakiyenin {target:+.0%}'i")
        return 0

    costs = Costs(args.cost_bps, args.long_carry, args.short_carry)
    risk = Risk(max_drawdown=args.max_drawdown)
    sizing = Sizing(target_vol=args.target_vol, max_leverage=args.max_leverage,
                    allow_short=not args.long_only)
    if args.cmd == "test":
        print(experiment(args.csv.stem, df, costs, risk, sizing, args.train, args.test, args.journal))
        return 0

    chosen = current_pick(df, costs, risk, sizing, args.train)
    if chosen is None:
        print("Hiçbir strateji masraflardan sonra kazandırmadı; hesap açılmadı.")
        return 1
    paper.create(args.state, df, chosen, costs, risk, sizing, args.cash)
    print(f"Sanal hesap açıldı: {chosen} -> {args.state}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
