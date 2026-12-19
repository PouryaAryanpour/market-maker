#!/usr/bin/env python3
"""
Macro Signal Engine — Iran market / geopolitics / economics
=========================================================
One verdict per asset: BUY / SELL / HOLD, or insufficient verified data.

Assets covered
--------------
  dollar    USD & USDT in Toman      (market, macro, geopolitics)
  gold      18k gold gram + ounce  (global + local)
  coin      سکه امامی (Emami coin)
  mesghal   مثقال (17k mesghal)
  gold18    طلا ۱۸ per gram (domestic)

Design rules
------------
* Each asset requires its primary input; optional inputs must be dated and fresh.
* Each input becomes a normalized score in [-1, +1]:
      +1 = strongly bullish (buy)
      -1 = strongly bearish (sell)
  A weighted blend maps to the final verdict.
* Coverage is the share of total input weight with usable data, not a probability.

Verified sources (tested on this box, 2026-10-20)
---------------------------------------------------
  TradingView  websocket (no key, no limit) — gold, DXY, oil, brent, VIX, SPX, BTC
  Wallex       api.wallex.ir/v1/trades     — timestamped USDT/toman
  TGJU         tgju.org + api.tgju.org      — free USD, sekee, sekeb, geram18, mesghal
  CNBC         quote.cnbc.com/.../restQuote — US10Y, .DXY, @CL.1, @GC.1
  TwelveData   api.twelvedata.com           — secondary, 8 credits/min (often spent)
  Binance      api.binance.com              — BTC 24h
  BBC / AJ / Guardian RSS                    — geopolitics headlines
  REJECTED: Yahoo Finance (timeout), GDELT (429), public CORS proxies (520/522/401)

Run:  python3 signal_engine.py            # writes signal.json
      python3 signal_engine.py --print    # human-readable summary
"""
import json
import math
import os
import re
import sys
import gzip
import html
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from signal_freshness import (BTC, DAILY, NEWS, QUOTE,
                              epoch_time, evaluate, expiry, observed)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "signal.json")
IRAN_GOLD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iran_gold.json")
TV_HISTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "market_history.json")
USDT_DAILY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "usdt_daily.json")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json,text/html,application/xml,*/*"}
TIMEOUT = 25
IRAN_TZ = timezone(timedelta(hours=3, minutes=30))
TWELVE_KEY = os.environ.get("TWELVE_DATA_KEY", "")  # env/secret only — never hardcode

# ---------------------------------------------------------------- melt math ---
GRAM_18K = 0.75 / 31.1035       # grams of 18k gold per troy ounce
GRAM_17K = 0.705 / 31.1035
MESGHAL_GRAMS = 4.608          # مثقال = 4.608g of 17k
EMAMI_GRAMS = 8.136            # standard full coin weight (g), rounded
EMAMI_PURITY = 0.900

# ------------------------------------------------------------------ weights ---
# Weights per asset; the sign of each input's contribution is separate (the
# D_* tables) so the weight table stays readable.
W_USD = {
    "usdt_wedge": 0.15,     # USDT premium over free USD (premium high = sell)
    "us10y": 0.11,          # rising yields = risk-off = dollar bid
    "gold_trend": 0.09,     # gold up = flight to safety = toman-dollar up
    "dxy": 0.10,            # dollar index
    "oil": 0.07,            # oil up = Iran risk premium
    "brent": 0.04,
    "vix": 0.09,            # fear = dollar bid
    "spx": 0.04,
    "btc": 0.07,
    "iran_escalation": 0.11,  # war = capital flight into USD
    "coin_trend": 0.06,     # coin melting rate up = rial weak
    "mesghal_trend": 0.04,
}
W_GOLD = {
    "usdt_wedge": 0.05,
    "us10y": 0.07,          # inverse
    "gold_trend": 0.20,     # primary driver
    "dxy": 0.10,            # inverse
    "oil": 0.05,
    "brent": 0.03,
    "vix": 0.07,            # fear = safe haven
    "spx": 0.03,
    "btc": 0.05,
    "iran_escalation": 0.15,  # war = gold safe haven
    "coin_trend": 0.08,
    "mesghal_trend": 0.05,
}
# Coin / mesghal / gold18 are domestic: they follow the LOCAL gold trend and
# the local market premium, with the global drivers as secondary context.
W_COIN = {
    "coin_trend": 0.30,        # own trend is the main driver
    "coin_premium": 0.16,     # premium momentum = local stress
    "gold18_trend": 0.13,     # local gold market
    "usdt_wedge": 0.08,
    "us10y": 0.05,
    "gold_trend": 0.06,
    "iran_escalation": 0.09,
    "vix": 0.04,
}
W_MESHGAL = {
    "mesghal_trend": 0.32,
    "coin_trend": 0.08,
    "usdt_wedge": 0.08,
    "us10y": 0.05,
    "gold_trend": 0.10,
    "iran_escalation": 0.13,
    "vix": 0.05,
    "dxy": 0.04,
}
W_GOLD18 = {
    "gold18_trend": 0.34,
    "coin_trend": 0.07,
    "usdt_wedge": 0.08,
    "us10y": 0.05,
    "gold_trend": 0.14,
    "iran_escalation": 0.12,
    "vix": 0.05,
    "dxy": 0.03,
}

# sign of each input's contribution per asset
D_USD = {"usdt_wedge": +1, "us10y": +1, "gold_trend": -0.5,
         "dxy": +1, "oil": +0.6, "brent": +0.6, "vix": +0.8,
         "spx": +0.5, "btc": +0.5, "iran_escalation": +1,
         "coin_trend": +0.8, "mesghal_trend": +0.6}
D_GOLD = {"usdt_wedge": -0.3, "us10y": -1, "gold_trend": +1,
          "dxy": -1, "oil": +0.3, "brent": +0.3, "vix": +0.7,
          "spx": -0.4, "btc": +0.3, "iran_escalation": +0.8,
          "coin_trend": +0.7, "mesghal_trend": +0.6}
# premium momentum: a RISING premium means more local panic -> bullish for the
# domestic instrument (people bid coins up); a FALLING premium = the stress is
# fading -> bearish.
D_COIN = {"coin_trend": +1, "coin_premium": +1, "gold18_trend": +0.9,
          "mesghal_trend": +0.7, "usdt_wedge": -0.4, "us10y": -0.8,
          "gold_trend": +0.5, "iran_escalation": +0.7, "vix": +0.4, "dxy": -0.5}
D_MESHGAL = {"mesghal_trend": +1, "coin_trend": +0.6,
             "usdt_wedge": -0.4, "us10y": -0.8, "gold_trend": +0.6,
             "iran_escalation": +0.7, "vix": +0.4, "dxy": -0.5}
D_GOLD18 = {"gold18_trend": +1, "coin_trend": +0.5,
            "usdt_wedge": -0.4, "us10y": -0.8, "gold_trend": +0.7,
            "iran_escalation": +0.7, "vix": +0.4, "dxy": -0.5}

ESCALATION = {
    "attack": 2, "strike": 2, "airstrike": 3, "missile": 2, "drone": 1,
    "nuclear": 3, "enrichment": 2, "sanction": 1, "war": 2, "escalat": 2,
    "hormuz": 3, "retaliat": 2, "invasion": 3, "explosion": 2, "coup": 2,
    "blockade": 2, "shutdown": 2, "threat": 1, "ultimatum": 2, "seize": 1,
}
DEESCALATION = {
    "ceasefire": 3, "truce": 3, "agreement": 2, "peace": 3, "diplomat": 1,
    "negotiat": 1, "easing": 1, "reopen": 2, "resolved": 2, "de-escalat": 3,
    "amnesty": 1, "pact": 2, "accord": 2, "withdraw": 2, "easing tensions": 3,
}
NEGATIVE_CONTEXT = ("stock market", "s&p", "nasdaq", "dow jones", "tech stocks",
                    "earnings", "layoff", "strike action")


def _get(url, timeout=TIMEOUT, headers=None):
    h = dict(UA)
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        enc = (r.headers.get("Content-Encoding") or "").lower()
        if enc == "gzip" or data[:2] == b"\x1f\x8b":
            try:
                data = gzip.decompress(data)
            except OSError:
                pass
    return data.decode("utf-8", "ignore")


def _num(v, default=None):
    try:
        return float(str(v).replace(",", "").replace("٬", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return default


def clamp(x):
    return max(-1.0, min(1.0, x))


# ------------------------------------------------------------------ Wallex ---
def fetch_wallex():
    """Latest timestamped trade in the exact USDT/Toman market."""
    out = {"ok": False}
    try:
        data = json.loads(_get("https://api.wallex.ir/v1/trades?symbol=USDTTMN"))
        trades = []
        for row in (data.get("result") or {}).get("latestTrades", []):
            if not isinstance(row, dict) or row.get("symbol") != "USDTTMN":
                continue
            at = observed(row.get("timestamp"))
            px = _num(row.get("price"))
            if at is not None and px is not None and math.isfinite(px) and px > 0:
                trades.append((at, px))
        if not trades:
            return {**out, "error": "Wallex returned no dated USDTTMN trade"}
        at = max(t[0] for t in trades)
        # Preserve provider order for multiple trades stamped in one second.
        px = next(px for dt, px in trades if dt == at)
        return {"ok": True, "usdt_toman": px, "usdt_observed_at": at.isoformat()}
    except Exception as e:
        return {**out, "error": f"wallex: {type(e).__name__}: {e}"}


# -------------------------------------------------------------------- TGJU ---
def fetch_tgju():
    out = {"ok": False}
    try:
        url = ("https://api.tgju.org/v1/market/indicator/today-table-data/price_dollar_rl"
               "?lang=fa&draw=1&start=0&length=1")
        rows = json.loads(_get(url)).get("data") or []
        row = rows[0] if rows else []
        price = _num(row[0]) if row else None
        if price is None or not math.isfinite(price) or price <= 0:
            return {**out, "error": "TGJU returned no positive free-market dollar quote"}
        # Time of day is raw context only, not a fully dated observation.
        return {"ok": True, "usd_toman": price / 10, "usd_reported_clock": row[1] if len(row) > 1 else None}
    except Exception as e:
        return {**out, "error": f"tgju: {type(e).__name__}: {e}"}


# -------------------------------------------------------------------- CNBC ---
CNBC = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
        "?symbols={sym}&requestMethod=quick&partnerId=2&fund=1&exthrs=1&output=json")


def fetch_cnbc(symbols):
    out = {}
    for label, sym in symbols.items():
        try:
            d = json.loads(_get(CNBC.format(sym=urllib.parse.quote(sym, safe=""))))
            q = (d.get("FormattedQuoteResult", {}).get("FormattedQuote") or [{}])[0]
            last = _num(q.get("last"))
            chg_pct = _num(q.get("change_pct"))
            if chg_pct is None:
                abschg = _num(q.get("change"))
                prev = _num(q.get("previous_day_closing"))
                if abschg is not None and prev:
                    chg_pct = (abschg / prev) * 100
            out[label] = {"last": last, "change_pct": chg_pct,
                          "change": _num(q.get("change")),
                          "prev_close": _num(q.get("previous_day_closing")),
                          "name": q.get("name"), "time": q.get("last_time")}
        except Exception:
            out[label] = None
    return out


# --------------------------------------------------------------- local files ---
def load_json(path, key=None):
    if not os.path.exists(path):
        return None
    try:
        with open(path) as f:
            d = json.load(f)
        return d.get(key) if key else d
    except Exception:
        return None


def series_block(closes):
    if not closes or len(closes) < 6:
        return None
    last = closes[0]
    def chg(n):
        return (last / closes[n] - 1) * 100 if len(closes) > n else None
    ma20 = sum(closes[:20]) / min(20, len(closes))
    ma50 = sum(closes[:50]) / min(50, len(closes))
    return {
        "last": last,
        "chg_5d_pct": chg(5), "chg_20d_pct": chg(20), "chg_60d_pct": chg(60),
        "ma20": ma20, "ma50": ma50,
        "above_ma20": last > ma20, "above_ma50": last > ma50,
        "n": len(closes),
    }


def quote_block(cnbc_row):
    if not cnbc_row or cnbc_row.get("last") is None:
        return None
    chg = cnbc_row.get("change_pct")
    return {"last": cnbc_row["last"], "quote_at": cnbc_row.get("time"), "chg_5d_pct": chg, "chg_20d_pct": None,
            "chg_60d_pct": None, "ma20": None, "ma50": None,
            "above_ma20": None, "above_ma50": None, "n": 1}


def fetch_twelvedata(symbol, days=90):
    if not TWELVE_KEY:
        return None  # optional secondary source; TradingView/CNBC fallback applies
    url = ("https://api.twelvedata.com/time_series"
           f"?symbol={urllib.parse.quote(symbol, safe='')}&interval=1day"
           f"&outputsize={days}&apikey={TWELVE_KEY}")
    try:
        d = json.loads(_get(url))
        if d.get("status") == "error":
            return None
        rows = [v for v in d.get("values", []) if v.get("close")]
        closes = [float(v["close"]) for v in rows]
        if len(closes) >= 15:
            block = series_block(closes)
            block["data_date"] = rows[0].get("datetime")
            return block
        return None
    except Exception:
        return None


# ------------------------------------------------------------------ Binance ---
def fetch_binance():
    # GitHub Actions runners are sometimes geo-blocked by api.binance.com, so
    # try the mirror hosts too.
    hosts = [
        "https://api.binance.com",
        "https://api1.binance.com",
        "https://data-api.binance.vision",
    ]
    for host in hosts:
        try:
            d = json.loads(_get(f"{host}/api/v3/ticker/24hr?symbol=BTCUSDT"))
            last = _num(d.get("lastPrice"))
            chg = _num(d.get("priceChangePercent"))
            if last:
                return {"last": last, "chg_24h_pct": chg, "host": host,
                        "observed_at": epoch_time(d.get("closeTime"), 1000)}
        except Exception:
            continue
    return None


# ----------------------------------------------------------------- Headlines ---
RSS_FEEDS = [
    ("BBC Middle East", "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("Guardian Iran", "https://www.theguardian.com/world/iran/rss"),
]
IRAN_HINTS = ("iran", "iranian", "tehran", "hezbollah", "houthi", "yemen",
              "irgc", "natanz", "fordow", "strait of hormuz", "persian gulf",
              "hamid rezaei", "iaea")


def fetch_headlines(now):
    titles, published = [], []
    for _, url in RSS_FEEDS:
        try:
            xml = _get(url, timeout=18)
            for item in re.findall(r"<item(?:\s[^>]*)?>(.*?)</item>", xml, re.S | re.I):
                title = re.search(r"<title[^>]*>(.*?)</title>", item, re.S | re.I)
                stamp = re.search(r"<pubDate[^>]*>(.*?)</pubDate>", item, re.S | re.I)
                if not title or not stamp:
                    continue
                try:
                    dt = parsedate_to_datetime(stamp[1].strip())
                except (TypeError, ValueError, OverflowError):
                    continue
                if dt.utcoffset() is None or not expiry(dt, now, NEWS):
                    continue
                text = html.unescape(re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", title[1], flags=re.S)).strip()
                if any(h in text.lower() for h in IRAN_HINTS):
                    titles.append(text)
                    published.append(dt)
        except Exception:
            continue
    ok = bool(published)
    observed_at = min(published).isoformat() if ok else None

    hits = degrade = 0
    scored = []
    for t in titles:
        low = t.lower()
        if any(n in low for n in NEGATIVE_CONTEXT):
            continue
        s = 0
        for w, wt in ESCALATION.items():
            if w in low:
                s += wt
        for w, wt in DEESCALATION.items():
            if w in low:
                s -= wt
        if s > 0:
            hits += s
        elif s < 0:
            degrade += abs(s)
        scored.append((s, t))

    if hits + degrade == 0:
        return {"score": 0.0, "ok": ok, "observed_at": observed_at, "n_titles": len(titles),
                "escalation_hits": hits, "deescalation_hits": degrade, "top": []}
    net = (hits - degrade) / float(hits + degrade)
    return {"score": clamp(net), "ok": ok, "observed_at": observed_at, "n_titles": len(titles),
            "escalation_hits": hits, "deescalation_hits": degrade,
            "top": [t for _, t in sorted(scored, key=lambda x: -x[0])[:4]]}


# ------------------------------------------------------------------ Scorers ---
def daily_usdt_wedge(usd_rows, usdt_doc, now):
    """USDT premium over free USD on the latest common dated close.

    TGJU's intraday dollar quote carries no verifiable date, so the wedge
    compares dated closes: TGJU free-dollar closes (iran_gold close_history)
    against Wallex USDT observations accumulated by fetch_usdt_daily.py,
    matched on the latest shared Asia/Tehran date within the daily window.
    """
    def dated(rows, value_key):
        out, conflicts = {}, set()
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            day = observed(row.get("date"), date_tz=IRAN_TZ)
            px = row.get(value_key)
            if day is None or isinstance(px, bool) or not isinstance(px, (int, float)) \
                    or not math.isfinite(px) or px <= 0:
                continue
            if day in out and out[day] != px:
                conflicts.add(day)
            out[day] = px
        return {d: v for d, v in out.items() if d not in conflicts}

    usd = dated(usd_rows, "close")
    observations = (usdt_doc or {}).get("observations") or {}
    usdt = {}
    if isinstance(observations, dict):
        for stamp, entry in observations.items():
            if not isinstance(entry, dict):
                continue
            day = observed(stamp, date_tz=IRAN_TZ)
            at = observed(entry.get("observed_at"))
            px = entry.get("price")
            if day is None or at is None or at.astimezone(IRAN_TZ).date() != day.date() \
                    or isinstance(px, bool) or not isinstance(px, (int, float)) \
                    or not math.isfinite(px) or px <= 0:
                continue
            usdt[day] = px
    common = sorted(set(usd).intersection(usdt), reverse=True)
    if not common:
        return None
    day = common[0]
    deadline = expiry(day, now, DAILY)
    if deadline is None:
        return None
    prem = (usdt[day] / usd[day] - 1.0) * 100
    return {"score": clamp(-prem / 7.0), "premium_pct": prem,
            "date": day.date().isoformat(), "deadline": deadline,
            "usdt_close": usdt[day], "usd_close": usd[day]}


def s_trend(b, key="chg_20d_pct"):
    if not b or b.get(key) is None:
        return None
    return clamp(b[key] / 12.0)


def s_ma(b):
    if not b or b.get("above_ma20") is None:
        return None
    return (0.5 if b["above_ma20"] else -0.5) + (0.5 if b["above_ma50"] else -0.5)


def blend(*parts):
    parts = [p for p in parts if p is not None]
    return sum(parts) / len(parts) if parts else None


def s_yield(cnbc_y):
    if not cnbc_y or cnbc_y.get("change_pct") is None:
        return None
    # Feature measures the rate move itself; direction is applied once per asset.
    change = _num(cnbc_y["change_pct"])
    return clamp(change / 1.2) if change is not None and math.isfinite(change) else None


def s_btc(b):
    if not b or b.get("chg_24h_pct") is None:
        return None
    return clamp(b["chg_24h_pct"] / 6.0)


def s_premium_momentum(premium_now, premium_ref):
    """Score the change in a domestic premium vs its reference value."""
    if premium_now is None or premium_ref is None:
        return None
    d = premium_now - premium_ref
    return clamp(d / 6.0)      # +6pp premium change -> +1.0


# --------------------------------------------------------------- melt/premium ---
def melt_values(oz_usd, usd_toman):
    """Melt (intrinsic) values in Toman for the domestic instruments."""
    if not oz_usd or not usd_toman:
        return {}
    g18 = oz_usd * usd_toman * GRAM_18K
    mesg = oz_usd * usd_toman * GRAM_17K * MESGHAL_GRAMS
    coin = oz_usd * usd_toman * EMAMI_GRAMS * EMAMI_PURITY / 31.1035
    return {"gold18": g18, "mesghal": mesg, "coin_emami": coin}


def aligned_premium(history, instrument, now, lookback=20):
    """Compute premiums at two common completed dates, without forward filling."""

    def closed_points(key):
        out = {}
        conflicts = set()
        for row in history.get(key, []):
            if not isinstance(row, dict):
                continue
            day = observed(row.get("date"), date_tz=IRAN_TZ)
            px = row.get("close")
            if (day is not None and day.date() < now.astimezone(IRAN_TZ).date()
                    and isinstance(px, (int, float)) and math.isfinite(px) and px > 0):
                if day in out and out[day] != px:
                    conflicts.add(day)
                out[day] = px
        return {k: v for k, v in out.items() if k not in conflicts}

    points = [closed_points(k) for k in (instrument, "usd_free", "gold_oz")]
    shared = sorted(set(points[0]).intersection(*points[1:]), reverse=True)
    if len(shared) <= lookback:
        return None
    latest, reference = shared[0], shared[lookback]
    deadline = expiry(latest, now, DAILY)
    # If one leg has a newer published close, allow the latest common
    # completed date within the age guard; show its date explicitly.
    if deadline is None:
        return None

    def snapshot(day):
        px, dollar, ounce = (p[day] for p in points)
        melt = melt_values(ounce, dollar)[instrument]
        return (px / melt - 1) * 100, melt

    current, melt = snapshot(latest)
    prior, _ = snapshot(reference)
    return {"premium_pct": current, "reference_pct": prior, "melt_toman": melt,
            "date": latest.date().isoformat(), "reference_date": reference.date().isoformat(),
            "deadline": deadline}


# ------------------------------------------------------------------- Build ---
def build_signal(now=None):
    now = now or datetime.now(IRAN_TZ)
    errors = []

    def source_time(block):
        block = block or {}
        if "bar_at" in block:
            return observed(block["bar_at"]), DAILY
        if "last_date" in block:
            return observed(block["last_date"], date_tz=IRAN_TZ), DAILY
        if "data_date" in block:
            return observed(block["data_date"], date_tz=timezone.utc), DAILY
        return observed(block.get("quote_at")), QUOTE

    def fresh_block(*blocks):
        return next((block for block in blocks if block and
                     expiry(source_time(block)[0], now, source_time(block)[1])), None)

    wallex = fetch_wallex()
    if not wallex.get("ok"):
        errors.append(wallex.get("error", "wallex failed"))
    tgju = fetch_tgju()
    if not tgju.get("ok"):
        errors.append(tgju.get("error", "tgju failed"))

    cnbc = fetch_cnbc({"us10y": "US10Y", "dxy": ".DXY", "oil": "@CL.1", "gold_fut": "@GC.1"})

    # --- global history (TradingView primary, TwelveData secondary) ---
    gold_block = None
    gold_secondary = fetch_twelvedata("XAU/USD", 90)

    tv = load_json(TV_HISTORY, "series") or {}
    if not tv:
        errors.append("tradingview history missing — run fetch_market.js")
    gold_block = fresh_block(tv.get("gold"), gold_secondary, quote_block(cnbc.get("gold_fut")))
    dxy_block = fresh_block(tv.get("dxy"), quote_block(cnbc.get("dxy")))
    oil_block = fresh_block(tv.get("oil"), quote_block(cnbc.get("oil")))
    brent_block = fresh_block(tv.get("brent"))
    vix_block = fresh_block(tv.get("vix"))
    spx_block = fresh_block(tv.get("spx"))
    btc_tv = fresh_block(tv.get("btc"))

    iran_snapshot = load_json(IRAN_GOLD) or {}
    ig = iran_snapshot.get("instruments") or {}
    if not ig:
        errors.append("iran_gold.json missing — run fetch_iran_gold.py")
    def verified_close(key):
        row = ig.get(key) or {}
        # Do not silently use older snapshots produced by the low-column parser.
        return fresh_block(row) if row.get("price_field") == "close" else None

    coin = verified_close("coin_emami")
    coin_bahar = verified_close("coin_bahar")
    gold18 = verified_close("gold18")
    mesghal = verified_close("mesghal")

    binance = fetch_binance()
    if not expiry(observed((binance or {}).get("observed_at")), now, BTC):
        binance = None
        errors.append("Binance BTC observation unverified or stale; checking TradingView fallback")

    head = fetch_headlines(now)
    if not head.get("ok"):
        errors.append("no verified recent headline observations")

    # --- melt / premium ---
    oz_usd = (gold_block or {}).get("last")
    history = iran_snapshot.get("close_history") or {}
    premiums = {key: aligned_premium(history, key, now) or {}
                for key in ("coin_emami", "mesghal", "gold18")}
    coin_premium = premiums["coin_emami"]
    if not coin_premium:
        errors.append("coin premium unavailable: not enough fresh aligned closes")

    # Daily wedge: accumulated Wallex USDT observations aligned by date
    # with TGJU dated free-dollar closes. Intraday quotes alone never count.
    daily_wedge = daily_usdt_wedge(history.get("usd_free"), load_json(USDT_DAILY), now)
    if daily_wedge is None:
        errors.append("daily USD/USDT wedge unavailable: no common dated closes within 96h")

    # --- input scores ---
    wedge_s = daily_wedge["score"] if daily_wedge else None
    wedge_prem = daily_wedge["premium_pct"] if daily_wedge else None
    gold_trend = blend(s_trend(gold_block, "chg_20d_pct"),
                       s_trend(gold_block, "chg_5d_pct"), s_ma(gold_block))
    dxy_s = blend(s_trend(dxy_block, "chg_20d_pct"),
                  s_trend(dxy_block, "chg_5d_pct"), s_ma(dxy_block))
    oil_s = blend(s_trend(oil_block, "chg_20d_pct"),
                  s_trend(oil_block, "chg_5d_pct"), s_ma(oil_block))
    brent_s = blend(s_trend(brent_block, "chg_20d_pct"),
                    s_trend(brent_block, "chg_5d_pct"), s_ma(brent_block))
    vix_s = s_trend(vix_block, "chg_20d_pct")
    if vix_s is None:
        vix_s = s_trend(vix_block, "chg_5d_pct")
    spx_s = blend(s_trend(spx_block, "chg_20d_pct"), s_ma(spx_block))
    btc_s = s_btc(binance)
    if btc_s is None and btc_tv:
        btc_s = blend(s_trend(btc_tv, "chg_20d_pct"), s_trend(btc_tv, "chg_5d_pct"))
    y10_s = s_yield(cnbc.get("us10y"))
    esc_s = head.get("score") if head.get("ok") else None

    coin_trend = blend(s_trend(coin, "chg_20d_pct"),
                       s_trend(coin, "chg_5d_pct"), s_ma(coin)) if coin else None
    mesghal_trend = blend(s_trend(mesghal, "chg_20d_pct"),
                          s_trend(mesghal, "chg_5d_pct"), s_ma(mesghal)) if mesghal else None
    gold18_trend = blend(s_trend(gold18, "chg_20d_pct"),
                         s_trend(gold18, "chg_5d_pct"), s_ma(gold18)) if gold18 else None
    coin_prem = s_premium_momentum(coin_premium.get("premium_pct"), coin_premium.get("reference_pct"))

    inputs = {
        "usdt_wedge": wedge_s, "us10y": y10_s, "gold_trend": gold_trend,
        "dxy": dxy_s, "oil": oil_s, "brent": brent_s, "vix": vix_s,
        "spx": spx_s, "btc": btc_s, "iran_escalation": esc_s,
        "coin_trend": coin_trend, "mesghal_trend": mesghal_trend,
        "gold18_trend": gold18_trend, "coin_premium": coin_prem,
    }

    dated_blocks = {
        "gold_trend": gold_block, "dxy": dxy_block, "oil": oil_block,
        "brent": brent_block, "vix": vix_block, "spx": spx_block,
        "coin_trend": coin, "mesghal_trend": mesghal, "gold18_trend": gold18,
    }
    deadlines = {}
    for key, block in dated_blocks.items():
        timestamp, limit = source_time(block)
        deadlines[key] = expiry(timestamp, now, limit)
    btc_at, btc_limit = ((observed(binance.get("observed_at")), BTC)
                         if binance and s_btc(binance) is not None else source_time(btc_tv))
    deadlines.update({
        "btc": expiry(btc_at, now, btc_limit),
        "usdt_wedge": (daily_wedge or {}).get("deadline"),
        "us10y": expiry(observed((cnbc.get("us10y") or {}).get("time")), now, QUOTE),
        "iran_escalation": expiry(observed(head.get("observed_at")), now, NEWS),
        "coin_premium": coin_premium.get("deadline"),
    })

    # Display validity is capped separately from the generation gate
    # above: the intraday Binance ticker must be fresh when the signal is
    # built, but must not expire a twice-daily verdict minutes later.
    # Daily/quote/news deadlines (including the daily USD/USDT wedge) and
    # the 18h snapshot cap still apply.
    validity_deadlines = dict(deadlines)
    if binance and s_btc(binance) is not None:
        validity_deadlines["btc"] = None

    ASSETS = [
        ("asset_dollar", "Dollar / Tether", W_USD, D_USD),
        ("asset_gold", "Gold (ounce + 18k)", W_GOLD, D_GOLD),
        ("asset_coin", "Coin (Emami)", W_COIN, D_COIN),
        ("asset_meshgal", "Mesghal", W_MESHGAL, D_MESHGAL),
        ("asset_gold18", "Gold 18k (per gram)", W_GOLD18, D_GOLD18),
    ]

    out = {
        "schema_version": 2,
        "generated_at": now.isoformat(),
        "generated_at_display": now.strftime("%Y-%m-%d %H:%M") + " Iran",
    }
    for key, label, W, D in ASSETS:
        out[key] = {"label": label, **evaluate(key, W, D, inputs, deadlines, now,
                                                validity_expiries=validity_deadlines)}

    def premium_value(instrument, field, digits=2):
        value = premiums[instrument].get(field)
        return round(value, digits) if value is not None else None

    out["raw"] = {
        "usdt_toman": wallex.get("usdt_toman"),
        "usd_free_toman": tgju.get("usd_toman"),
        "usd_reported_clock_unverified": tgju.get("usd_reported_clock"),
        "usd_observed_at": tgju.get("usd_observed_at"),
        "usdt_observed_at": wallex.get("usdt_observed_at"),
        "usd_usdt_alignment_verified": daily_wedge is not None,
        "usdt_premium_pct": round(wedge_prem, 2) if wedge_prem is not None else None,
        "usdt_wedge_as_of": (daily_wedge or {}).get("date"),
        "usdt_wedge_usdt_close": (daily_wedge or {}).get("usdt_close"),
        "usdt_wedge_usd_close": (daily_wedge or {}).get("usd_close"),
        "gold_oz_usd": oz_usd,
        "gold_20d_pct": round(gold_block["chg_20d_pct"], 2) if gold_block and gold_block.get("chg_20d_pct") is not None else None,
        "us10y": cnbc.get("us10y", {}).get("last") if cnbc.get("us10y") else None,
        "dxy": dxy_block.get("last") if dxy_block else None,
        "oil": oil_block.get("last") if oil_block else None,
        "brent": brent_block.get("last") if brent_block else None,
        "vix": vix_block.get("last") if vix_block else None,
        "vix_20d_pct": round(vix_block["chg_20d_pct"], 2) if vix_block and vix_block.get("chg_20d_pct") is not None else None,
        "spx": spx_block.get("last") if spx_block else None,
        "btc": binance.get("last") if binance else (btc_tv.get("last") if btc_tv else None),
        "coin_emami_toman": coin.get("last") if coin else None,
        "coin_emami_20d_pct": coin.get("chg_20d_pct") if coin else None,
        "coin_premium_pct": premium_value("coin_emami", "premium_pct"),
        "coin_premium_20d_ago_pct": premium_value("coin_emami", "reference_pct"),
        "coin_premium_as_of": coin_premium.get("date"),
        "coin_premium_reference_date": coin_premium.get("reference_date"),
        "mesghal_toman": mesghal.get("last") if mesghal else None,
        "mesghal_20d_pct": mesghal.get("chg_20d_pct") if mesghal else None,
        "mesghal_premium_pct": premium_value("mesghal", "premium_pct"),
        "gold18_toman": gold18.get("last") if gold18 else None,
        "gold18_20d_pct": gold18.get("chg_20d_pct") if gold18 else None,
        "gold18_premium_pct": premium_value("gold18", "premium_pct"),
        "coin_bahar_toman": coin_bahar.get("last") if coin_bahar else None,
        "melt_gold18_toman": premium_value("gold18", "melt_toman", 0),
        "melt_coin_toman": premium_value("coin_emami", "melt_toman", 0),
        "melt_meshgal_toman": premium_value("mesghal", "melt_toman", 0),
        "escalation_score": round(head.get("score"), 3) if head.get("ok") else None,
        "headlines_scanned": head.get("n_titles", 0),
    }
    out["headline_samples"] = head.get("top", [])
    out["errors"] = errors
    return out


def main():
    sig = build_signal()
    with open(OUT, "w") as f:
        json.dump(sig, f, indent=2, ensure_ascii=False)
    if "--print" in sys.argv:
        print("=" * 70)
        for k in ("asset_dollar", "asset_gold", "asset_coin", "asset_meshgal", "asset_gold18"):
            a = sig[k]
            score = a["score"]
            print(f"  {a['label']:<24} {a['verdict']:<18} score={score!s}  "
                  f"coverage={a['data_coverage']:.0%}  [{len(a['inputs_used'])}/{a['inputs_total']} inputs]")
        print(f"  {sig['generated_at_display']}")
        print("=" * 70)
        for k, v in sig["raw"].items():
            print(f"  {k:<26} {v}")
        if sig["errors"]:
            print("  ERRORS:", sig["errors"])
        print("  HEADLINES:")
        for t in sig["headline_samples"]:
            print("   -", t[:92])
    else:
        print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
