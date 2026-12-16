#!/usr/bin/env python3
"""Read-only validation of the Gold18 prospective paper journal."""
import argparse
import json
import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from paper_gold18 import COST, HORIZON, RULES, START, summary
from signal_freshness import IRAN


def audit(rows, through=None):
    errors, warnings, good, seen = [], [], [], set()
    for filename, row in rows:
        try:
            day = date.fromisoformat(row["signal_date"])
            at = datetime.fromisoformat(row["captured_at"])
            if at.utcoffset() is None or at.astimezone(IRAN).date() != day:
                raise ValueError("capture timestamp disagrees with Tehran date")
            if filename != f"{day}.json" or day.isoformat() < START:
                raise ValueError("unexpected filename or pre-trial date")
            if day in seen:
                raise ValueError("duplicate signal date")
            seen.add(day)
            if through and day > through:
                raise ValueError("capture dated after the audited window")
            if (row["schema"], row["hold_sessions"], row["round_trip_cost"]) != ("gold18-paper-v1", HORIZON, COST):
                raise ValueError("paper rules changed")
            if date.fromisoformat(row["entry_not_before"]) != day+timedelta(days=1):
                raise ValueError("same-day or backdated entry allowed")
            inputs = row["last_input_date"]
            if set(inputs) != {"gold18","usd","ounce"}:
                raise ValueError("missing source names")
            stamps = [date.fromisoformat(d) for d in inputs.values() if d is not None]
            if any(d >= day for d in stamps):
                raise ValueError("uses entry-day or future observations")
            hashes = row["input_sha256"]
            if set(hashes) != set(inputs) or any(not re.fullmatch(r"[a-f0-9]{64}", s) for s in hashes.values()):
                raise ValueError("missing archive fingerprints")
            votes = row["choices"]
            if set(votes) != set(RULES):
                raise ValueError("unknown or missing paper rule")
            state, filt, wr = row["state"], row["valuation_filter"], row["williams15"]
            if state == "ready":
                if len(stamps) != 3 or any((day-d).days >= 3 for d in stamps):
                    raise ValueError("ready with missing or stale input")
                if not all(type(votes[k]) is bool for k in RULES) or type(filt) is not bool:
                    raise ValueError("missing ready vote or valuation filter")
                if not isinstance(wr, (float,int)) or not -100 <= wr <= 0:
                    raise ValueError("missing/invalid Williams value")
                if not filt and any(votes.values()):
                    raise ValueError("positive vote despite failed valuation filter")
                # Stored Williams reading is rounded to six decimals.
                if abs(wr+50) > 1e-6 and votes["williams15"] != (filt and wr > -50):
                    raise ValueError("Williams vote disagrees with recorded filter/value")
            elif state != "insufficient_data" or any(v is not None for v in votes.values()):
                raise ValueError("non-ready snapshot has a vote or invalid state")
            marks = set()
            for mark in row["gold_closes"]:
                d, value = date.fromisoformat(mark["date"]), mark["close"]
                if d >= day or d.isoformat() < START or d in marks:
                    raise ValueError("future or duplicate close")
                if not math.isfinite(value) or value <= 0:
                    raise ValueError("invalid paper close")
                marks.add(d)
            good.append(row)
        except (KeyError, ValueError, TypeError, AttributeError) as err:
            errors.append(f"{filename}: {err}")
    if through:
        expected = [date.fromisoformat(START)+timedelta(days=i)
                    for i in range((through - date.fromisoformat(START)).days+1)]
        missing = [d.isoformat() for d in expected if d not in seen]
    else:
        missing = []

    out = None
    if not errors:
        out = summary(good)
        close = {}
        for rec in sorted(good, key=lambda x:x["captured_at"]):
            for row in rec["gold_closes"]:
                if row["date"] in close and close[row["date"]] != row["close"]:
                    msg = f"{row['date']}: revised archive close; first recorded value retained"
                    if msg not in warnings:
                        warnings.append(msg)
                close.setdefault(row["date"], row["close"])
        line = sorted(close)
        for rule, metrics in out["rules"].items():
            prev = ""
            for t in metrics["settled_trades"]:
                a,b = t["entry"],t["exit"]
                if a <= prev or line.index(b)-line.index(a) != HORIZON:
                    errors.append(f"{rule}: overlap or non-five-session settlement at {a}")
                if not math.isclose(t["net_return"], close[b]/close[a]*(1-COST)-1):
                    errors.append(f"{rule}: net return mismatch at {a}")
                prev = b
    return {"ok": not errors, "snapshots_valid": len(good), "missing_calendar_dates": missing,
            "errors": errors, "warnings": warnings, "summary": out}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("--through", type=date.fromisoformat, help="date through which captures were expected")
    args = parser.parse_args()
    rows = []
    for p in sorted(args.journal.glob("????-??-??.json")):
        try:
            rows.append((p.name, json.loads(p.read_text())))
        except (ValueError, OSError):
            rows.append((p.name, {}))
    report = audit(rows, args.through)
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
