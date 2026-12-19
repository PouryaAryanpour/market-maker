#!/usr/bin/env python3
"""Prospective 18k-paper comparison. Prints logs only; never places an order."""
import argparse
import hashlib
import json
from bisect import bisect_right
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

from backtest_gold18_indicators import HORIZON, N, SOURCES, valuation_filter
from backtest_gold18_williams import PERIOD, ranges, williams15
from fetch_iran_gold import _get, parse_history
from signal_freshness import IRAN

COST = .01
START = "2026-12-17"
RULES = ("williams15", "sma20")


def capture():
    started = datetime.now(IRAN)
    raw = {}
    errors = []
    for key, (symbol, _) in SOURCES.items():
        try:
            url = (f"https://api.tgju.org/v1/market/indicator/summary-table-data/{symbol}"
                   "?lang=fa&order_dir=desc&draw=1&start=0&length=100")
            raw[key] = json.loads(_get(url, timeout=12, tries=1))["data"]
            if not isinstance(raw[key], list):
                raise ValueError("not a row array")
        except Exception as exc:
            raw[key] = []
            errors.append(f"{key}: {type(exc).__name__}")
    at = datetime.now(IRAN)
    if at.date() != started.date():
        raise ValueError("capture crossed local midnight; retry with new date")
    out = snapshot(raw, at)
    out["errors"] = errors + out["errors"]
    return out


def snapshot(raw, at):
    at = at.astimezone(IRAN)
    day = at.date()
    tomorrow = (day+timedelta(days=1)).isoformat()
    data = {key: parse_history(raw.get(key, []), before=day, divisor=div)[::-1]
            for key, (_, div) in SOURCES.items()}
    gold = data["gold18"]
    hi_lo = ranges(raw.get("gold18", []), gold)
    # Reserve the following calendar date without providing its price to
    # either rule. If markets are closed, the first later logged close is
    # used in settlement, never a close from the capture's own date.
    mark = {"date": tomorrow, "close": None}
    filter_ok = valuation_filter({**data, "gold18": [*gold, mark]}).get(len(gold))
    wr = williams15(gold[-PERIOD:], hi_lo)
    sma = mean(r["close"] for r in gold[-N:]) if len(gold) >= N else None
    enough = filter_ok is not None and wr is not None and sma is not None
    choices = {"williams15": None, "sma20": None}
    if enough:
        choices = {"williams15": bool(filter_ok and wr > -50),
                   "sma20": bool(filter_ok and gold[-1]["close"] > sma)}
    return {"schema": "gold18-paper-v1", "captured_at": at.isoformat(),
            "signal_date": day.isoformat(), "entry_not_before": tomorrow,
            "state": "ready" if enough else "insufficient_data",
            "choices": choices, "hold_sessions": HORIZON, "round_trip_cost": COST,
            "last_input_date": {k: v[-1]["date"] if v else None for k, v in data.items()},
            "input_sha256": {k: hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()
                             for k, v in raw.items()},
            "williams15": round(wr, 6) if wr is not None else None,
            "gold_sma20": round(sma, 4) if sma is not None else None,
            "valuation_filter": filter_ok, "gold_closes": [r for r in gold if r["date"] >= START],
            "errors": []}


def summary(journal):
    journal = sorted(journal, key=lambda x: x["captured_at"])
    close = {}
    days_logged = set()
    for rec in journal:
        if rec["schema"] != "gold18-paper-v1" or rec["signal_date"] in days_logged:
            raise ValueError("unexpected schema or duplicate capture date")
        if (rec["hold_sessions"], rec["round_trip_cost"]) != (HORIZON, COST):
            raise ValueError("journal protocol changed")
        days_logged.add(rec["signal_date"])
        for row in rec["gold_closes"]:
            close.setdefault(row["date"], row["close"])  # first recorded value
    dates = sorted(close)
    choices = {}
    for rec in journal:
        j = bisect_right(dates, rec["signal_date"])
        if j >= len(dates) or dates[j] < rec["entry_not_before"]:
            continue
        if (datetime.fromisoformat(dates[j]).date() -
                datetime.fromisoformat(rec["signal_date"]).date()).days > 3:
            continue
        choices[j] = rec  # most recent available record before market's daily close date
    out = {"observed_days": len(journal), "marked_sessions": len(dates),
           "eligible_entry_sessions": sum(rec["state"] == "ready" for rec in choices.values()), "rules": {}}
    for key in RULES:
        trades, blocked, equity, pending = [], -1, 1.0, None
        for j, rec in sorted(choices.items()):
            if j <= blocked or rec["state"] != "ready" or rec["choices"].get(key) is not True:
                continue
            exit_j = j + HORIZON
            if exit_j >= len(dates):
                pending = {"entry": dates[j], "signal_date": rec["signal_date"],
                           "sessions_elapsed": len(dates)-j-1}
                break
            gain = close[dates[exit_j]] / close[dates[j]] * (1-COST) - 1
            equity *= 1 + gain
            blocked = exit_j
            trades.append({"entry": dates[j], "exit": dates[exit_j], "net_return": gain})
        out["rules"][key] = {"settled_trades": trades, "net_return": equity-1 if trades else None,
                              "open_paper_position": pending}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summarize", type=Path, help="directory of immutable dated JSON snapshots")
    args = parser.parse_args()
    if args.summarize:
        result = summary([json.loads(f.read_text()) for f in args.summarize.glob("????-??-??.json")])
    else:
        result = capture()
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
