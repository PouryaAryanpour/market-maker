#!/usr/bin/env python3
"""Offline walk-forward test for the archive-verifiable subset of the 18k card."""
import argparse
import hashlib
import json
from bisect import bisect_left
from datetime import date, datetime, time
from pathlib import Path

from fetch_iran_gold import fetch_series, parse_history, stats
from signal_engine import W_GOLD18, D_GOLD18, blend, s_trend, s_ma
from signal_freshness import DAILY, IRAN, evaluate, expiry, observed

SOURCES = {"gold18_trend": ("geram18", 10), "coin_trend": ("sekee", 10),
           "gold_trend": ("ons", 1)}
HORIZONS = (1, 5)
COSTS = (.005, .01, .02)  # illustrative total round trip
WARMUP = 50
ARCHIVE_END = date(2026, 12, 17)  # immutable study cutoff; exclusive, Asia/Tehran


def labels(entry_price, exit_price, cost):
    gross = exit_price / entry_price - 1
    return "BUY" if gross > cost else "SELL" if gross < -cost else "HOLD"


def signals(datasets, entry_index):
    entries = datasets["gold18_trend"]
    entry_day = entries[entry_index]["date"]
    now = datetime.combine(date.fromisoformat(entry_day), time.min, tzinfo=IRAN)
    values, deadlines = {}, {}
    baseline = None
    for key, rows in datasets.items():
        # Never use the trade entry session or later to make a signal.
        end = bisect_left(rows, entry_day, key=lambda row: row["date"])
        if end < WARMUP:
            continue
        block = stats(list(reversed(rows[end-WARMUP:end])))
        deadlines[key] = expiry(observed(block["last_date"], date_tz=IRAN), now, DAILY)
        values[key] = blend(s_trend(block, "chg_20d_pct"), s_trend(block, "chg_5d_pct"), s_ma(block))
        if key == "gold18_trend" and deadlines[key] is not None:
            baseline = ("BUY" if block["last"] > block["ma20"]
                        else "SELL" if block["last"] < block["ma20"] else "HOLD")
    card = evaluate("asset_gold18", W_GOLD18, D_GOLD18, values, deadlines, now)
    if card["verdict"] == "INSUFFICIENT_DATA" or baseline is None:
        return None
    return card["verdict"], baseline, tuple(card["inputs_used"])


def drawdown(equity):
    peak, worst = 1.0, 0.0
    for value in equity:
        peak = max(peak, value)
        worst = min(worst, value / peak - 1)
    return worst


def strategy(prices, votes, horizon, start, stop, cost):
    # Long or cash: SELL is not modeled as a short. Only complete trades
    # inside the segment; value is marked on each invested session.
    equity = [1.0]
    cash = 1.0
    active = None
    trade_returns = []
    invested = 0
    for i in range(start, stop):
        # Do not exit and reenter on the same close.
        if active is not None:
            invested += 1
            base, enter_price, exit_index = active
            marked = base * prices[i] / enter_price * (1 - cost)
            if i == exit_index:
                trade_returns.append(marked / base - 1)
                cash, active = marked, None
            equity.append(marked)
        elif votes.get(i) == "BUY" and i + horizon < stop:
            active = (cash, prices[i], i + horizon)
            equity.append(cash * (1 - cost))
        else:
            equity.append(cash)
    return {"net_return": cash - 1, "max_drawdown": drawdown(equity),
            "trades": len(trade_returns), "invested_sessions": invested,
            "win_rate": (sum(x > 0 for x in trade_returns) / len(trade_returns)) if trade_returns else None}


def classification(prices, votes, horizon, start, stop, cost):
    counts = {k: 0 for k in ("BUY", "SELL", "HOLD")}
    hits = dict(counts)
    target = dict(counts)
    for i, pred in votes.items():
        if not (start <= i and i + horizon < stop):
            continue
        actual = labels(prices[i], prices[i + horizon], cost)
        target[actual] += 1
        counts[pred] += 1
        hits[pred] += pred == actual
    examples = sum(counts.values())
    return {"eligible": examples, "match": sum(hits.values()) / examples if examples else None,
            "predicted": counts, "observed": target, "hits": hits}


def run(datasets):
    rows = datasets["gold18_trend"]
    if min(map(len, datasets.values())) < 300:
        raise ValueError("need at least 300 valid daily closes per series")
    prices = [r["close"] for r in rows]
    valid = {i: value for i in range(WARMUP, len(rows))
             if (value := signals(datasets, i)) is not None}
    votes = {name: {i: v[pos] for i, v in valid.items()}
             for pos, name in enumerate(("market_maker_subset", "sma20"))}
    cut = WARMUP + int((len(rows)-WARMUP) * .70)
    periods = {"earlier": (WARMUP, cut), "holdout": (cut, len(rows))}
    result = {"cutoff_exclusive": ARCHIVE_END.isoformat(), "input_spans": {}, "periods": {},
              "all_three_present": sum(len(x[2]) == len(SOURCES) for x in valid.values()),
              "eligible_signal_sessions": len(valid), "cost_model": "one equivalent haircut on sale",
              "included_weights": {k: W_GOLD18[k] for k in SOURCES}}
    for key, items in datasets.items():
        result["input_spans"][key] = {
            "count": len(items), "first": items[0]["date"], "last": items[-1]["date"],
            "sha256": hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()}
    for name, (start, stop) in periods.items():
        p = {"first": rows[start]["date"], "last": rows[stop-1]["date"], "sessions": stop-start}
        result["periods"][name] = p
        for h in HORIZONS:
            p[str(h)] = {}
            for cost in COSTS:
                wealth = [price / prices[start] * (1-cost) for price in prices[start:stop]]
                p[str(h)][str(cost)] = {
                    "buy_and_hold": {"net_return": wealth[-1]-1, "max_drawdown": drawdown(wealth)},
                    **{label: {"strategy": strategy(prices, signal, h, start, stop, cost),
                               "classification": classification(prices, signal, h, start, stop, cost)}
                       for label, signal in votes.items()}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", type=Path, help="directory with geram18.json, sekee.json, ons.json raw TGJU responses")
    args = parser.parse_args()
    datasets = {}
    for key, (symbol, divisor) in SOURCES.items():
        if args.archive_dir:
            raw = json.loads((args.archive_dir / f"{symbol}.json").read_text())
            points = parse_history(raw["data"], before=ARCHIVE_END, divisor=divisor)
        else:
            # Allow for bars added after the fixed cutoff; one daily close
            # per calendar date. Provider revisions/limits still affect reruns.
            extra = max(0, (datetime.now(IRAN).date() - ARCHIVE_END).days + 1)
            points = fetch_series(symbol, length=1200 + extra, before=ARCHIVE_END, divisor=divisor)[:1200]
        datasets[key] = sorted(points, key=lambda row: row["date"])
    print(json.dumps(run(datasets), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
