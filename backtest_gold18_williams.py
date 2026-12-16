#!/usr/bin/env python3
"""Williams %R(15) vs. SMA20 on matched TGJU sessions."""
import argparse
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path

from backtest_gold18 import ARCHIVE_END, COSTS, WARMUP, strategy
from backtest_gold18_indicators import HORIZON, SOURCES, signal_votes, valuation_filter
from fetch_iran_gold import _num, parse_history

PERIOD = 15


def ranges(raw, closes):
    expected = {r["date"]: r["close"] for r in closes}
    good, conflicts = {}, set()
    for r in raw:
        if not isinstance(r, list) or len(r) < 7 or not isinstance(r[6], str):
            continue
        try:
            day = datetime.strptime(r[6], "%Y/%m/%d").date().isoformat()
        except ValueError:
            continue
        if day not in expected:
            continue
        low, high, close = map(_num, r[1:4])
        if any(x is None or not math.isfinite(x) for x in (low, high, close)):
            conflicts.add(day)
            continue
        low, high, close = low / 10, high / 10, close / 10
        if not 0 < low <= close <= high or close != expected[day]:
            conflicts.add(day)
            continue
        pair = (low, high)
        if day in good and good[day] != pair:
            conflicts.add(day)
        good[day] = pair
    return {d: pair for d, pair in good.items() if d not in conflicts}


def williams15(rows, hi_lo):
    if len(rows) != PERIOD or any(r["date"] not in hi_lo for r in rows):
        return None
    lo = min(hi_lo[r["date"]][0] for r in rows)
    hi = max(hi_lo[r["date"]][1] for r in rows)
    return -100 * (hi - rows[-1]["close"]) / (hi - lo) if hi > lo else None


def compared_votes(data, hi_lo):
    gold = data["gold18"]
    baseline = signal_votes(data)["sma20"]
    decisions = {k: {} for k in ("williams15_trend", "williams15_recovery", "sma20")}
    for i, gate in valuation_filter(data).items():
        cur = williams15(gold[i-PERIOD:i], hi_lo)
        prev = williams15(gold[i-PERIOD-1:i-1], hi_lo)
        # Match all comparators on availability of both windows.
        if cur is None or prev is None:
            continue
        decisions["williams15_trend"][i] = "BUY" if gate and cur > -50 else "HOLD"
        decisions["williams15_recovery"][i] = "BUY" if gate and prev <= -80 < cur else "HOLD"
        decisions["sma20"][i] = baseline[i]
    return decisions


def run(data, hi_lo):
    gold = data["gold18"]
    prices = [r["close"] for r in gold]
    cut = WARMUP + int((len(gold)-WARMUP) * .70)
    votes = compared_votes(data, hi_lo)
    result = {"cutoff_exclusive": ARCHIVE_END.isoformat(), "gold_sessions": len(gold),
              "gold_without_valid_high_low": [r["date"] for r in gold if r["date"] not in hi_lo],
              "range_sha256": hashlib.sha256(json.dumps(hi_lo, sort_keys=True).encode()).hexdigest(),
              "close_sha256": {k: hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()
                               for k, v in data.items()}, "periods": {}}
    for name, (start, stop) in {"earlier": (WARMUP, cut), "later": (cut, len(gold))}.items():
        p = {"first": gold[start]["date"], "last": gold[stop-1]["date"],
             "eligible": sum(start <= i and i+HORIZON < stop for i in votes["sma20"]), "costs": {}}
        result["periods"][name] = p
        for c in COSTS:
            p["costs"][str(c)] = {}
            for rule, decisions in votes.items():
                m = strategy(prices, decisions, HORIZON, start, stop, c)
                m["entry_conditions_met"] = sum(
                    v == "BUY" for i, v in decisions.items() if start <= i and i+HORIZON < stop)
                p["costs"][str(c)][rule] = m
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", type=Path, required=True)
    args = parser.parse_args()
    raw = {k: json.loads((args.archive_dir / f"{sym}.json").read_text())["data"]
           for k, (sym, _) in SOURCES.items()}
    data = {k: sorted(parse_history(raw[k], before=ARCHIVE_END, divisor=div)[:1200],
                      key=lambda row: row["date"])
            for k, (_, div) in SOURCES.items()}
    if min(map(len, data.values())) < 300:
        parser.error("need at least 300 valid daily closes per series")
    hi_lo = ranges(raw["gold18"], data["gold18"])
    print(json.dumps(run(data, hi_lo), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
