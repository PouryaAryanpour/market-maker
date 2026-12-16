#!/usr/bin/env python3
"""Compare the five-session exit against a fixed 1.5% net profit trigger."""
import argparse
import json
from pathlib import Path
from statistics import median

from backtest_gold18 import ARCHIVE_END, COSTS, WARMUP, drawdown, strategy
from backtest_gold18_indicators import HORIZON, SOURCES
from backtest_gold18_williams import compared_votes, ranges
from fetch_iran_gold import parse_history

TARGET = .015


def choose_exit(prices, i, cost, use_target):
    deadline = i + HORIZON
    # Observe a completed close then exit on the next recorded close.
    # An intraday high is not evidence that a sell quote was fillable.
    if use_target:
        for j in range(i+1, deadline):
            if prices[j] / prices[i] * (1-cost) - 1 >= TARGET - 1e-12:
                return j+1, j
    return deadline, None


def replay(prices, votes, start, stop, cost, use_target):
    equity = [1.0]
    cash = 1.0
    active = None
    trades = []
    for i in range(start, stop):
        if active is not None:
            base, enter, exit_idx, trigger_idx = active
            marked = base * prices[i] / prices[enter] * (1-cost)
            if i == exit_idx:
                trades.append({"entry": enter, "exit": i, "trigger": trigger_idx,
                               "net": marked/base-1})
                cash, active = marked, None
            equity.append(marked)
        elif votes.get(i) == "BUY" and i + HORIZON < stop:
            exit_idx, trigger_idx = choose_exit(prices, i, cost, use_target)
            active = (cash, i, exit_idx, trigger_idx)
            equity.append(cash * (1-cost))
        else:
            equity.append(cash)
    n = len(trades)
    return {"net_return": cash-1, "max_drawdown": drawdown(equity), "trades": n,
            "win_rate": sum(t["net"] > 0 for t in trades) / n if n else None,
            "realized_1_5_pct_or_more": sum(t["net"] >= TARGET - 1e-12 for t in trades),
            "target_observed": sum(t["trigger"] is not None for t in trades),
            "shortened_exits": sum(t["exit"]-t["entry"] < HORIZON for t in trades),
            "median_holding_sessions": median(t["exit"]-t["entry"] for t in trades) if n else None}


def study(data, raw_gold):
    gold = data["gold18"]
    prices = [r["close"] for r in gold]
    votes = compared_votes(data, ranges(raw_gold, gold))["williams15_trend"]
    cut = WARMUP + int((len(gold)-WARMUP) * .70)
    periods = {"earlier": (WARMUP, cut), "later": (cut, len(gold))}
    out = {"entry_rule": "Williams15 > -50 and fixed FX×ounce gate", "target_net": TARGET,
           "exit_observable_at": "next daily close after trigger, or D+5 cap", "periods": {}}
    for name, (start, stop) in periods.items():
        p = {"first": gold[start]["date"], "last": gold[stop-1]["date"], "costs": {}}
        out["periods"][name] = p
        for c in COSTS:
            fixed = replay(prices, votes, start, stop, c, False)
            primary = strategy(prices, votes, HORIZON, start, stop, c)
            for k in ("net_return", "max_drawdown", "trades"):
                if fixed[k] != primary[k]:
                    raise RuntimeError(f"baseline mismatch: {name} {c} {k}")
            p["costs"][str(c)] = {"fixed5": fixed,
                                   "target_1_5_net": replay(prices, votes, start, stop, c, True)}
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive-dir", type=Path, required=True)
    args = p.parse_args()
    raw = {k: json.loads((args.archive_dir / f"{sym}.json").read_text())["data"]
           for k, (sym, _) in SOURCES.items()}
    data = {k: sorted(parse_history(raw[k], before=ARCHIVE_END, divisor=div)[:1200],
                      key=lambda row: row["date"])
            for k, (_, div) in SOURCES.items()}
    if min(map(len, data.values())) < 300:
        p.error("need at least 300 valid daily closes per series")
    print(json.dumps(study(data, raw["gold18"]), indent=2, allow_nan=False))
