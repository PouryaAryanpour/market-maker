#!/usr/bin/env python3
"""
Iranian gold instruments — history + melt-value / premium analysis.

Sources
-------
TGJU summary-table API (no key):
    https://api.tgju.org/v1/market/indicator/summary-table-data/{symbol}
    Row layout (newest first):
        [open, close, high, low, change_html, pct_html, greg_date, shamsi_date]
    Values are in RIALS -> divide by 10 for Toman.

Verified symbol ids (Oct 2026):
    sekee    = سکه امامی (Emami coin)
    sekeb    = سکه بهار آزاد
    geram18  = طلا ۱۸ (18k gold per gram)
    mesghal  = مثقال (Mesghal, 4.608g of 17k gold)

Melt value (ارزش ذوب)
----------------------
    gold18_melt = ounce_usd * usd_toman * (0.75 / 31.1035)      # 18k = 75% purity
    mesghal_melt = ounce_usd * usd_toman * (0.705 / 31.1035) * 4.608  # 17k mesghal
    coin_melt    = gold18_melt * 8.133                            # Emami = 8.133g of 18k

Premium (حاشیه بازار)
---------------------
    premium % = (domestic_price / melt_value - 1) * 100
    A shrinking premium = the market is pricing less local stress -> bearish for
    the domestic instrument (less panic bid), a growing premium = more stress.
"""
import json
import math
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
IRAN_TZ = timezone(timedelta(hours=3, minutes=30))
HISTORY_SYMBOLS = {"usd_free": ("price_dollar_rl", 10), "gold_oz": ("ons", 1)}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iran_gold.json")

SYMBOLS = {
    "coin_emami": "sekee",     # سکه امامی
    "coin_bahar": "sekeb",     # سکه بهار آزاد
    "gold18": "geram18",       # طلا ۱۸ هر گرم
    "mesghal": "mesghal",      # مثقال
}

GRAM_18K_PER_OUNCE = 0.75 / 31.1035          # 18k gold per troy ounce in grams
GRAM_17K_PER_OUNCE = 0.705 / 31.1035
MESGHAL_GRAMS = 4.608                        # 4.608g of 17k
EMAMI_GRAMS = 8.133                          # Emami coin = 8.133g of 18k


def _get(url, timeout=30, tries=2):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            if i < tries - 1:
                time.sleep(2)
    raise last


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("٬", "").strip())
    except (TypeError, ValueError):
        return None


def parse_history(rows, *, before, divisor):
    closes = {}
    conflicts = set()
    for row in rows:
        if not isinstance(row, list) or len(row) < 7 or not isinstance(row[6], str):
            continue
        try:
            day = datetime.strptime(row[6], "%Y/%m/%d").date()
        except ValueError:
            continue
        # The source columns are open, low, high, CLOSE. Reject today's
        # provisional row even if it is already present in the archive.
        close = _num(row[3])
        if close is None or not math.isfinite(close) or close <= 0 or day >= before:
            continue
        value = close / divisor
        if day in closes and closes[day] != value:
            conflicts.add(day)
        closes[day] = value
    return [{"date": d.isoformat(), "close": closes[d]}
            for d in sorted(closes.keys() - conflicts, reverse=True)]


def fetch_series(symbol, length=180, *, before=None, divisor=10):
    """Get TGJU's dated closes; divisor 10 for IRR, 1 for USD/oz."""
    url = (f"https://api.tgju.org/v1/market/indicator/summary-table-data/{symbol}"
           f"?lang=fa&order_dir=desc&draw=1&start=0&length={length}")
    rows = json.loads(_get(url)).get("data") or []
    return parse_history(rows, before=before or datetime.now(IRAN_TZ).date(), divisor=divisor)


def stats(series):
    """Trend statistics from a newest-first close list."""
    if not series or len(series) < 6:
        return None
    closes = [s["close"] for s in series]
    last = closes[0]
    def chg(n):
        return (last / closes[n] - 1) * 100 if len(closes) > n else None
    ma20 = sum(closes[:20]) / min(20, len(closes))
    ma50 = sum(closes[:50]) / min(50, len(closes))
    return {
        "last": round(last, 1),
        "last_date": series[0].get("date"),
        "price_field": "close",
        "chg_5d_pct": round(chg(5), 3) if chg(5) is not None else None,
        "chg_20d_pct": round(chg(20), 3) if chg(20) is not None else None,
        "chg_60d_pct": round(chg(60), 3) if chg(60) is not None else None,
        "ma20": round(ma20, 1),
        "ma50": round(ma50, 1),
        "above_ma20": last > ma20,
        "above_ma50": last > ma50,
        "n": len(closes),
    }


def build():
    now = datetime.now(IRAN_TZ)
    out = {"fetched_at": now.isoformat(), "instruments": {}, "close_history": {}, "errors": []}

    for key, sym in SYMBOLS.items():
        try:
            s = fetch_series(sym, before=now.date())
            summary = stats(s)
            if summary:
                out["instruments"][key] = {"symbol": sym, **summary}
                if key != "coin_bahar":
                    out["close_history"][key] = s[:100]
                st = out["instruments"][key]
                print(f"  OK    {key:<12} {sym:<9} last={st['last']:>14,.0f} "
                      f"20d={st['chg_20d_pct']}% >ma20={st['above_ma20']} >ma50={st['above_ma50']}")
            else:
                out["errors"].append(f"{sym}: empty")
                print(f"  EMPTY {key:<12} {sym}")
        except Exception as e:
            out["errors"].append(f"{sym}: {type(e).__name__}: {e}")
            print(f"  FAIL  {key:<12} {sym}  {type(e).__name__}")

    for key, (symbol, divisor) in HISTORY_SYMBOLS.items():
        try:
            series = fetch_series(symbol, 100, before=now.date(), divisor=divisor)
            if series:
                out["close_history"][key] = series
            else:
                out["errors"].append(f"{symbol}: empty")
        except Exception as e:
            out["errors"].append(f"{symbol}: {type(e).__name__}: {e}")
    return out


def main():
    out = build()
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"\nwrote {OUT}")
    if out["errors"]:
        print("errors:", out["errors"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
