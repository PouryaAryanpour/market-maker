import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import fetch_iran_gold as f
import signal_engine as s
from test_signal_freshness import build

NOW = datetime(2026, 12, 16, 10, tzinfo=timezone.utc)


class FormulaTests(unittest.TestCase):
    def test_rate_direction_applied_once(self):
        for change, polarity in ((.6, 1), (-.6, -1), (0, 0)):
            v = s.s_yield({"change_pct": change})
            self.assertEqual(v, polarity * .5)
            self.assertEqual(v * s.D_USD["us10y"], polarity * .5)
            for direction in (s.D_GOLD, s.D_COIN, s.D_GOLD18, s.D_MESHGAL):
                self.assertLessEqual(v * direction["us10y"] * polarity, 0)
                if polarity:
                    self.assertLess(v * direction["us10y"] * polarity, 0)

    def test_archive_uses_close_drops_today_and_conflicts(self):
        def row(day, close):
            return ["100", "99", "1000", close, "", "", day]
        points = f.parse_history([row("2026/12/14", "111"), row("2026/12/15", "240"),
                                  row("2026/12/14", "112"), row("2026/12/16", "300")],
                                 before=NOW.date(), divisor=10)
        self.assertEqual(points, [{"date": "2026-12-15", "close": 24}])

    def test_premium_uses_actual_historic_fx_and_correct_purity(self):
        history = {"coin_emami": [], "usd_free": [], "gold_oz": []}
        for n in range(1, 23):
            day = (NOW - timedelta(days=n)).date().isoformat()
            if n != 2:
                history["usd_free"].append({"date": day, "close": 200 if n == 1 else 100})
            history["coin_emami"].append({"date": day, "close": 1000})
            history["gold_oz"].append({"date": day, "close": 31.1035})
        v = s.aligned_premium(history, "coin_emami", NOW)
        self.assertEqual(v["date"], "2026-12-15")
        self.assertEqual(v["reference_date"], "2026-11-24")
        self.assertAlmostEqual(v["melt_toman"], 200 * 8.136 * .9)
        self.assertAlmostEqual(v["reference_pct"], (1000 / (100 * 8.136 * .9) - 1) * 100)
        self.assertLess(v["premium_pct"], v["reference_pct"])
        history["usd_free"].pop()
        self.assertIsNone(s.aligned_premium(history, "coin_emami", NOW))

    def test_legacy_low_column_snapshot_not_used(self):
        out = build(iran={"gold18": {"last": 1, "last_date": "2026-12-15", "chg_20d_pct": 12}})
        self.assertEqual(out["asset_gold18"]["verdict"], "INSUFFICIENT_DATA")
        self.assertNotIn("gold18_trend", out["asset_gold18"]["inputs_used"])

    def test_domestic_twin_is_not_weighted_twice(self):
        for weights in (s.W_MESHGAL, s.W_COIN, s.W_GOLD18):
            self.assertFalse({"mesghal_trend", "gold18_trend"} <= set(weights))

    def test_wallex_selects_dated_matching_market(self):
        trades = [
            {"symbol": "BTCUSDT", "timestamp": "2026-12-16T10:00:00Z", "price": "250"},
            {"symbol": "USDTTMN", "timestamp": "2026-12-16T09:00:00Z", "price": "300"},
            {"symbol": "USDTTMN", "timestamp": "2026-12-16T09:59:00Z", "price": "400"},
            {"symbol": "USDTTMN", "timestamp": "12:04", "price": "600"},
        ]
        with patch.object(s, "_get", return_value=json.dumps({"result": {"latestTrades": trades}})):
            obs = s.fetch_wallex()
        self.assertEqual(obs["usdt_toman"], 400)
        self.assertEqual(obs["usdt_observed_at"], "2026-12-16T09:59:00+00:00")

    def test_tgju_clock_does_not_gain_an_assumed_date(self):
        with patch.object(s, "_get", return_value='{"data":[["2,875,000","19:59:58"]]}'):
            usd = s.fetch_tgju()
        self.assertEqual(usd["usd_toman"], 287500)
        self.assertEqual(usd["usd_reported_clock"], "19:59:58")
        self.assertNotIn("usd_observed_at", usd)


if __name__ == "__main__":
    unittest.main()
