"""Freshness gates for the five composite Market Maker cards."""
import math
import re
from datetime import datetime, timedelta, timezone

# Daily series can span weekends; this is a conservative age limit, not
# an exchange holiday calendar. A snapshot expires sooner if refreshes stop.
DAILY = timedelta(hours=96)
QUOTE = timedelta(hours=36)
BTC = timedelta(minutes=15)
NEWS = timedelta(hours=48)
FX = timedelta(minutes=10)
FX_SKEW = timedelta(minutes=2)
SNAPSHOT = timedelta(hours=18)
IRAN = timezone(timedelta(hours=3, minutes=30))

REQUIRED = {
    "asset_dollar": "usdt_wedge",
    "asset_gold": "gold_trend",
    "asset_coin": "coin_trend",
    "asset_meshgal": "mesghal_trend",
    "asset_gold18": "gold18_trend",
}


def observed(value, *, date_tz=None):
    if not isinstance(value, str) or not value:
        return None
    try:
        if re.fullmatch(r"\d{4}[-/]\d{2}[-/]\d{2}", value):
            if date_tz is None:
                return None
            return datetime.fromisoformat(value.replace("/", "-")).replace(tzinfo=date_tz)
        if not re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", value):
            return None
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.utcoffset() is not None else None
    except (ValueError, OverflowError):
        return None


def epoch_time(value, divisor=1):
    try:
        if isinstance(value, bool):
            return None
        return datetime.fromtimestamp(float(value) / divisor, timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def expiry(as_of, now, max_age):
    if as_of is None or as_of > now or as_of + max_age <= now:
        return None
    return as_of + max_age


def evaluate(asset, weights, directions, inputs, expiries, now, threshold=0.16,
             validity_expiries=None):
    # ``expiries`` gate which inputs may enter a verdict *at generation
    # time*. ``validity_expiries`` cap how long the published verdict may
    # be displayed; intraday sources (Binance ticker, FX wedge) pass None
    # there so a 10-15 minute freshness window cannot expire a verdict
    # that is only republished twice a day. Defaults to ``expiries``.
    if validity_expiries is None:
        validity_expiries = expiries
    used = [
        k for k in weights
        if isinstance(inputs.get(k), (int, float)) and math.isfinite(inputs[k])
        and expiries.get(k) is not None and expiries[k] > now
    ]
    used_weight = sum(weights[k] for k in used)
    coverage = used_weight / sum(weights.values())
    result = {
        "data_coverage": round(coverage, 3),
        "inputs_used": used,
        "inputs_total": len(weights),
        "missing_or_stale": [k for k in weights if k not in used],
        "valid_until": None,
        "score": None,
        "verdict": "INSUFFICIENT_DATA",
    }
    if REQUIRED[asset] not in used:
        return {**result, "reason": "required input missing, unverified or stale: " + REQUIRED[asset]}
    if coverage < 0.30:
        return {**result, "reason": "less than 30% fresh weighted input coverage"}
    score = sum(inputs[k] * directions.get(k, 1.0) * weights[k] for k in used) / used_weight
    verdict = "BUY" if score >= threshold else "SELL" if score <= -threshold else "HOLD"
    caps = [now + SNAPSHOT]
    caps += [validity_expiries[k] for k in used if validity_expiries.get(k) is not None]
    deadline = min(caps)
    return {**result, "verdict": verdict, "score": round(score, 3),
            "reason": f"score {score:+.2f}", "valid_until": deadline.isoformat()}
