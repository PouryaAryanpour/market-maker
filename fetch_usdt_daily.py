"""Record one dated Wallex USDT/Toman observation per refresh.

Wallex's public trades endpoint only returns the latest ~50 trades (a few
minutes), so no free endpoint gives daily USDT closes. Instead, every
scheduled refresh stores the latest timestamped trade under its Asia/Tehran
date; signal_engine aligns that series by date with TGJU's dated free-dollar
closes to form the daily USD/USDT wedge. Run: python3 fetch_usdt_daily.py
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen

URL = "https://api.wallex.ir/v1/trades?symbol=USDTTMN"
OUTPUT = Path(__file__).resolve().parent / "data" / "usdt_daily.json"
IRAN = timezone(timedelta(hours=3, minutes=30))
MAX_BYTES = 2_000_000
KEEP_DAYS = 120


def fetch_payload():
    with urlopen(URL, timeout=12) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("Wallex response exceeded the size limit")
    return payload


def parse_latest_trade(payload):
    data = json.loads(payload)
    trades = (data.get("result") or {}).get("latestTrades") or []
    best = None
    for row in trades:
        if not isinstance(row, dict) or row.get("symbol") != "USDTTMN":
            continue
        try:
            stamp = row.get("timestamp")
            at = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
            price = float(row.get("price"))
        except (TypeError, ValueError):
            continue
        if at.utcoffset() is None or not math.isfinite(price) or price <= 0:
            continue
        if best is None or at > best[0]:
            best = (at, price)
    if best is None:
        raise ValueError("Wallex returned no dated USDTTMN trade")
    return best


def refresh(output, fetch=fetch_payload):
    at, price = parse_latest_trade(fetch())
    day = at.astimezone(IRAN).date().isoformat()
    entry = {"price": price, "observed_at": at.isoformat()}

    observations = {}
    if output.exists():
        saved = json.loads(output.read_text(encoding="utf-8"))
        existing = saved.get("observations")
        if not isinstance(existing, dict):
            raise ValueError("Existing USDT daily series has no observations object")
        observations = existing

    current = observations.get(day)
    if isinstance(current, dict):
        try:
            kept_at = datetime.fromisoformat(str(current.get("observed_at")).replace("Z", "+00:00"))
        except ValueError:
            kept_at = None
        if kept_at is not None and kept_at > at:
            return {"source": "wallex_latest_trade", "unit": "toman_per_usdt",
                    "observations": observations}
        if kept_at == at and current.get("price") == price:
            return {"source": "wallex_latest_trade", "unit": "toman_per_usdt",
                    "observations": observations}

    observations[day] = entry
    for stale in sorted(observations)[:-KEEP_DAYS]:
        del observations[stale]
    result = {"source": "wallex_latest_trade", "unit": "toman_per_usdt",
              "updated_at": datetime.now(timezone.utc).isoformat(),
              "observations": observations}

    output.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent,
                                         delete=False) as handle:
            temp_name = handle.name
            json.dump(result, handle, indent=2, allow_nan=False, sort_keys=True)
            handle.write("\n")
        os.replace(temp_name, output)
    finally:
        if temp_name is not None:
            Path(temp_name).unlink(missing_ok=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    try:
        result = refresh(args.output)
        latest = max(result["observations"].items())
        print(json.dumps({"date": latest[0], **latest[1]}))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"USDT daily refresh failed; output was not updated: {exc}\n")


if __name__ == "__main__":
    main()
