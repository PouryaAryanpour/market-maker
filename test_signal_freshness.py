import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import signal_engine as s
from signal_freshness import DAILY, evaluate, expiry, observed

NOW = datetime(2026, 12, 16, 10, tzinfo=timezone.utc)
ROOT = Path(__file__).parent
ASSETS = ("asset_dollar", "asset_gold", "asset_coin", "asset_meshgal", "asset_gold18")


def build(*, history=None, iran=None, fx=None, wallex=None, cnbc=None, binance=None):
    if history is None:
        history = {}
    if iran is None:
        iran = {}
    mocks = {
        "fetch_wallex": wallex or {},
        "fetch_tgju": fx or {},
        "fetch_cnbc": cnbc or {},
        "fetch_twelvedata": None,
        "fetch_binance": binance,
        "fetch_headlines": {},
    }
    with patch.multiple(s, **{k: lambda *a, value=v: value for k, v in mocks.items()}), \
         patch.object(s, "load_json", side_effect=lambda p, key=None: history if key == "series" else {"instruments": iran}):
        return s.build_signal(now=NOW)


class FreshnessTests(unittest.TestCase):
    def test_exact_expiry_and_future_are_rejected(self):
        self.assertIsNone(expiry(NOW - DAILY, NOW, DAILY))
        self.assertIsNone(expiry(NOW + timedelta(seconds=1), NOW, DAILY))
        self.assertEqual(expiry(NOW, NOW, DAILY), NOW + DAILY)

    def test_timestamp_strictness_and_tgju_calendar_date(self):
        self.assertIsNone(observed("2026-12-16 10:00"))
        self.assertIsNone(observed("2026-12-16T10:00:00"))
        self.assertIsNone(observed("2026-02-31", date_tz=timezone.utc))
        self.assertEqual(observed("2026/12/16", date_tz=timezone.utc).date(), NOW.date())

    def test_regression_one_year_old_fixture_never_gives_a_verdict(self):
        history = json.loads((ROOT / "market_history.json").read_text())["series"]
        iran = json.loads((ROOT / "iran_gold.json").read_text())["instruments"]
        for block in history.values():
            block["bar_at"] = "2025-01-01T00:00:00Z"
        for block in iran.values():
            block["last_date"] = "2025/01/01"
            block["price_field"] = "close"
        out = build(history=history, iran=iran)
        for key in ASSETS:
            self.assertEqual(out[key]["verdict"], "INSUFFICIENT_DATA", key)
            self.assertEqual(out[key]["data_coverage"], 0, key)
            self.assertIsNone(out[key]["score"], key)

    def test_undated_and_stale_required_input_cannot_be_rescued(self):
        trend = {"last": 5000, "bar_at": "2026-12-15T12:00:00Z",
                 "chg_20d_pct": 12, "chg_5d_pct": 12}
        out = build(history={"gold": trend, "dxy": trend, "oil": trend, "brent": trend},
                    iran={"gold18": {"last": 1, "chg_20d_pct": 12, "price_field": "close"}})
        self.assertEqual(out["asset_gold18"]["verdict"], "INSUFFICIENT_DATA")
        self.assertEqual(out["asset_gold"]["verdict"], "BUY")
        self.assertIn("gold18_trend", out["asset_gold18"]["missing_or_stale"])

    def test_coverage_normalized_and_hold_distinct(self):
        a = evaluate("asset_gold", s.W_GOLD, s.D_GOLD,
                     {k: 0.0 for k in s.W_GOLD}, {k: NOW + DAILY for k in s.W_GOLD}, NOW)
        self.assertEqual(a["data_coverage"], 1.0)
        self.assertEqual(a["verdict"], "HOLD")
        self.assertEqual(a["valid_until"], (NOW + timedelta(hours=18)).isoformat())

    def test_daily_deadline_expires_whole_verdict(self):
        # A daily input whose own deadline is imminent still caps display.
        times = {"gold18_trend": NOW + DAILY, "coin_trend": NOW + timedelta(minutes=5)}
        a = evaluate("asset_gold18", s.W_GOLD18, s.D_GOLD18,
                     {"gold18_trend": -.8, "coin_trend": 0.0}, times, NOW,
                     validity_expiries=times)
        self.assertEqual(a["verdict"], "SELL")
        self.assertEqual(a["data_coverage"], round(.41 / sum(s.W_GOLD18.values()), 3))
        self.assertEqual(a["valid_until"], times["coin_trend"].isoformat())

    def test_intraday_expiry_does_not_shorten_display_validity(self):
        # Freshness gates at generation; intraday deadlines (validity None)
        # must not expire a twice-daily verdict minutes later.
        times = {k: NOW + DAILY for k in s.W_GOLD}
        times["btc"] = NOW + timedelta(minutes=5)
        times["usdt_wedge"] = NOW + timedelta(minutes=9)
        validity = dict(times, btc=None, usdt_wedge=None)
        a = evaluate("asset_gold", s.W_GOLD, s.D_GOLD,
                     {k: 0.0 for k in s.W_GOLD}, times, NOW,
                     validity_expiries=validity)
        self.assertEqual(a["verdict"], "HOLD")
        self.assertEqual(a["valid_until"], (NOW + timedelta(hours=18)).isoformat())

    def test_fresh_binance_does_not_expire_gold_verdict_in_minutes(self):
        # End-to-end wiring: a fresh Binance ticker enters the gold card
        # at generation, but display validity stays at the snapshot cap.
        trend = {"last": 5000, "bar_at": "2026-12-15T12:00:00Z",
                 "chg_20d_pct": 12, "chg_5d_pct": 12}
        history = {k: trend for k in ("gold", "dxy", "oil", "brent", "vix", "spx", "btc")}
        binance = {"ok": True, "last": 90000, "chg_24h_pct": 1.0,
                   "observed_at": NOW.isoformat()}
        out = build(history=history, binance=binance)
        gold = out["asset_gold"]
        self.assertIn("btc", gold["inputs_used"])
        self.assertIn(gold["verdict"], ("BUY", "SELL", "HOLD"))
        self.assertEqual(gold["valid_until"], (NOW + timedelta(hours=18)).isoformat())

    def test_usd_tether_undated_or_out_of_sync_does_not_count(self):
        w = {"ok": True, "usdt_toman": 300000}
        fx = {"ok": True, "usd_toman": 290000, "usd_observed_at": NOW.isoformat()}
        for w_stamp in (None, (NOW - timedelta(minutes=5)).isoformat()):
            a = build(fx=fx, wallex={**w, "usdt_observed_at": w_stamp})["asset_dollar"]
            self.assertNotIn("usdt_wedge", a["inputs_used"])
            self.assertEqual(a["verdict"], "INSUFFICIENT_DATA")
        a = build(fx=fx, wallex={**w, "usdt_observed_at": NOW.isoformat()})["asset_dollar"]
        self.assertIn("usdt_wedge", a["inputs_used"])
        self.assertEqual(a["verdict"], "INSUFFICIENT_DATA")  # not enough total coverage

    def test_headlines_require_publication_date(self):
        xml = """<rss><channel>
           <item><title>Iran peace</title></item>
           <item><title>Iran war</title><pubDate>Wed, 01 Jan 2025 09:00:00 GMT</pubDate></item>
           <item><title>Iran agreement</title><pubDate>Wed, 16 Dec 2026 09:00:00 GMT</pubDate></item>
           </channel></rss>"""
        with patch.object(s, "_get", return_value=xml), patch.object(s, "RSS_FEEDS", [("test", "https://example.test")]):
            h = s.fetch_headlines(NOW)
        self.assertEqual(h["score"], -1.0)
        self.assertEqual(h["n_titles"], 1)


if __name__ == "__main__":
    unittest.main()
