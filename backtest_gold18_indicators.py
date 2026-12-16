#!/usr/bin/env python3
"""Compare entry rules for 18k gold using an identical daily FX×ounce filter."""
import argparse
import hashlib
import json
from bisect import bisect_left
from datetime import date, datetime, time
from pathlib import Path
from statistics import mean

from backtest_gold18 import ARCHIVE_END, COSTS, WARMUP, strategy
from fetch_iran_gold import fetch_series, parse_history
from signal_freshness import DAILY, IRAN, expiry, observed

SOURCES = {"gold18": ("geram18", 10), "ounce": ("ons", 1), "usd": ("price_dollar_rl", 10)}
N = 20
HORIZON = 5
NAMES = ("sma20", "ema20", "momentum20", "sma20_unfiltered_reference")


def ema_series(values, n=N):
    if len(values) < n:
        return [None] * len(values)
    result = [None] * (n - 1) + [mean(values[:n])]
    alpha = 2 / (n + 1)
    for value in values[n:]:
        result.append(alpha * value + (1 - alpha) * result[-1])
    return result


def valuation_filter(data):
    """Common date-aligned daily FX×ounce gate; missing means ineligible."""
    gold = data["gold18"]
    by_usd = {r["date"]: r["close"] for r in data["usd"]}
    by_ounce = {r["date"]: r["close"] for r in data["ounce"]}
    joint = sorted(by_usd.keys() & by_ounce.keys())
    implied = [by_usd[d] * by_ounce[d] for d in joint]
    gate = {}
    for i in range(WARMUP, len(gold)):
        day = gold[i]["date"]
        now = datetime.combine(date.fromisoformat(day), time.min, tzinfo=IRAN)
        j = bisect_left(joint, day)  # exclude entry session from both legs
        if j < N:
            continue
        def usable(d):
            return expiry(observed(d, date_tz=IRAN), now, DAILY) is not None
        if not usable(gold[i-1]["date"]) or not usable(joint[j-1]):
            continue
        # Same valuation filter for every experimental rule. Date-only
        # archive matching is not a guarantee of matching intraday times.
        filt = implied[j-1] > mean(implied[j-N:j])
        gate[i] = filt
    return gate


def signal_votes(data):
    gold = data["gold18"]
    gate = valuation_filter(data)
    prices = [r["close"] for r in gold]
    ema = ema_series(prices)
    votes = {name: {} for name in NAMES}
    for i, filt in gate.items():
        close = prices[i-1]
        trend = close > mean(prices[i-N:i])
        passes = {
            "sma20": trend and filt,
            "ema20": close > ema[i-1] and filt,
            "momentum20": close > prices[i-1-N] and filt,
            "sma20_unfiltered_reference": trend,
        }
        for name, valid in passes.items():
            votes[name][i] = "BUY" if valid else "HOLD"
    return votes


def run(data):
    gold = data["gold18"]
    if min(map(len, data.values())) < 300:
        raise ValueError("need at least 300 valid daily closes per series")
    prices = [r["close"] for r in gold]
    votes = signal_votes(data)
    cut = WARMUP + int((len(gold)-WARMUP) * .70)
    periods = {"earlier": (WARMUP, cut), "later": (cut, len(gold))}
    out = {"cutoff_exclusive": ARCHIVE_END.isoformat(), "input_spans": {}, "periods": {}}
    for name, points in data.items():
        out["input_spans"][name] = {
            "count": len(points), "first": points[0]["date"], "last": points[-1]["date"],
            "sha256": hashlib.sha256(json.dumps(points, sort_keys=True).encode()).hexdigest()}
    for name, (start, stop) in periods.items():
        eligible = sum(start <= i and i+HORIZON < stop for i in votes["sma20"])
        p = {"first": gold[start]["date"], "last": gold[stop-1]["date"],
             "sessions": stop-start, "eligible": eligible, "costs": {}}
        out["periods"][name] = p
        for c in COSTS:
            p["costs"][str(c)] = {}
            for rule, decisions in votes.items():
                m = strategy(prices, decisions, HORIZON, start, stop, c)
                m["entry_conditions_met"] = sum(
                    v == "BUY" for i, v in decisions.items() if start <= i and i+HORIZON < stop)
                p["costs"][str(c)][rule] = m
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", type=Path, help="directory with the three raw TGJU responses")
    args = parser.parse_args()
    data = {}
    for key, (symbol, divisor) in SOURCES.items():
        if args.archive_dir:
            raw = json.loads((args.archive_dir / f"{symbol}.json").read_text())
            points = parse_history(raw["data"], before=ARCHIVE_END, divisor=divisor)
        else:
            extra = max(0, (datetime.now(IRAN).date() - ARCHIVE_END).days + 1)
            points = fetch_series(symbol, length=1200+extra, before=ARCHIVE_END, divisor=divisor)
        data[key] = sorted(points[:1200], key=lambda row: row["date"])
    print(json.dumps(run(data), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
