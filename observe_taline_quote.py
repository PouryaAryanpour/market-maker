#!/usr/bin/env python3
"""Read only the public two-sided one-gram Taline display; no login or order."""
import argparse
import hashlib
import html
import json
import re
import urllib.request
from datetime import datetime
from pathlib import Path
from statistics import median

from signal_freshness import IRAN

URL = "https://taline.ir/"
FEE = 5000  # publicly stated per side; inclusion in display is not verified
DIR = "analysis/paper-gold18-quotes"
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def read_side(page, title):
    pattern = (re.escape(title) + r"\s*[:：]?\s*</span>"
               r".{0,800}?<div\s+class=[\"']elementor-shortcode[\"'][^>]*>(.*?)</div>")
    matches = re.findall(pattern, page, re.S)
    if len(matches) != 1:
        return None, None
    block = matches[0]
    cache = re.search(r"Block cached by [^<]+? on (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", block)
    cache_clock = cache[1] if cache else None
    value = html.unescape(re.sub(r"<!--.*?-->|<[^>]*>", "", block, flags=re.S))
    value = re.sub(r"[\s,٬،\u200e\u200f\u200c]", "", value.translate(DIGITS))
    if not re.fullmatch(r"[1-9]\d{0,12}", value):
        return None, cache_clock
    return int(value), cache_clock


def observe(page, at, headers=None):
    buy, buy_clock = read_side(page, "قیمت خرید هر گرم")
    sell, sell_clock = read_side(page, "قیمت فروش هر گرم")
    result = {"schema": "taline-public-quote-v1", "observed_at": at.astimezone(IRAN).isoformat(),
              "source": URL, "weight_grams": 1, "karat": 18, "currency": "toman",
              "status": "unavailable", "quote_at": None, "execution_verified": False,
              "display_buy_toman": buy, "display_sell_toman": sell,
              "page_cache_clock": {"buy": buy_clock, "sell": sell_clock},
              "http_cache_age": (headers or {}).get("Age"),
              "page_sha256": hashlib.sha256(page.encode()).hexdigest(),
              "declared_fee_each_side_toman": FEE, "fee_included_in_display": None,
              "same_display_cost_pct": None, "if_fee_separate_cost_pct": None}
    if buy is None or sell is None:
        result["reason"] = "One or both public price slots have no verified numeric value"
    elif sell > buy:
        result["reason"] = "Public sell-to-venue rate exceeds public buy-from-venue rate"
    elif sell <= FEE:
        result["reason"] = "Sale display too small to apply the declared fee"
    else:
        result["status"] = "public_indicative_pair"
        result["same_display_cost_pct"] = round(100*(buy-sell)/buy, 6)
        result["if_fee_separate_cost_pct"] = round(100*(buy-sell+2*FEE)/(buy+FEE), 6)
    return result


def fetch():
    request = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
    with urllib.request.urlopen(request, timeout=15) as response:
        if response.geturl().rstrip("/") != URL.rstrip("/") or response.headers.get_content_type() != "text/html":
            raise ValueError("unexpected URL or content type")
        raw = response.read(3_000_001)
        if len(raw) > 3_000_000:
            raise ValueError("public page unexpectedly large")
        return observe(raw.decode("utf-8"), datetime.now(IRAN), response.headers)


def summarize(directory):
    rows = [json.loads(p.read_text()) for p in sorted(directory.glob("????-??-??-*.json"))]
    valid = [r for r in rows if r["status"] == "public_indicative_pair"]
    figures = [r["if_fee_separate_cost_pct"] for r in valid]
    return {"observations": len(rows), "valid_public_pairs": len(valid),
            "unavailable": len(rows) - len(valid), "execution_verified": 0,
            "if_fee_separate_min_pct": min(figures) if figures else None,
            "if_fee_separate_max_pct": max(figures) if figures else None,
            "if_fee_separate_median_pct": median(figures) if figures else None,
            "observation_dates": sorted(set(r["observed_at"][:10] for r in rows))}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--summarize", type=Path)
    a = p.parse_args()
    print(json.dumps(summarize(a.summarize) if a.summarize else fetch(), indent=2, allow_nan=False))
