import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import fetch_usdt_daily as f


def payload(*trades):
    rows = [{"symbol": "USDTTMN", "price": str(px), "timestamp": ts} for ts, px in trades]
    return json.dumps({"result": {"latestTrades": rows}}).encode()


class UsdtDailyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.output = Path(self.tmp.name) / "usdt_daily.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_latest_trade_wins_and_date_is_tehran(self):
        result = f.refresh(self.output, fetch=lambda: payload(
            ("2026-12-19T08:00:00Z", 290000),
            ("2026-12-19T19:00:00Z", 293000),  # 22:30 Tehran, same date
        ))
        entry = result["observations"]["2026-12-19"]
        self.assertEqual(entry["price"], 293000.0)
        self.assertEqual(entry["observed_at"], "2026-12-19T19:00:00+00:00")

    def test_trade_after_utc_evening_belongs_to_next_tehran_date(self):
        result = f.refresh(self.output, fetch=lambda: payload(
            ("2026-12-19T21:00:00Z", 294000),  # 00:30 Tehran on Dec 20
        ))
        self.assertIn("2026-12-20", result["observations"])
        self.assertNotIn("2026-12-19", result["observations"])

    def test_older_observation_does_not_overwrite_newer_same_day(self):
        f.refresh(self.output, fetch=lambda: payload(("2026-12-19T19:00:00Z", 293000)))
        before = self.output.read_bytes()
        result = f.refresh(self.output, fetch=lambda: payload(("2026-12-19T08:00:00Z", 290000)))
        self.assertEqual(result["observations"]["2026-12-19"]["price"], 293000.0)
        self.assertEqual(self.output.read_bytes(), before)

    def test_invalid_payload_preserves_existing_file(self):
        f.refresh(self.output, fetch=lambda: payload(("2026-12-19T09:00:00Z", 291000)))
        before = self.output.read_bytes()
        with self.assertRaises(ValueError):
            f.refresh(self.output, fetch=lambda: payload(("2026-12-19T20:00:00Z", "bad")))
        self.assertEqual(self.output.read_bytes(), before)

    def test_series_is_pruned_to_keep_days(self):
        start = date(2026, 1, 1)
        observations = {
            (start + timedelta(days=i)).isoformat(): {
                "price": 100000.0 + i,
                "observed_at": f"{(start + timedelta(days=i)).isoformat()}T12:00:00+00:00",
            }
            for i in range(130)
        }
        self.output.write_text(json.dumps({"observations": observations}), encoding="utf-8")
        result = f.refresh(self.output, fetch=lambda: payload(("2026-12-19T09:00:00Z", 293000)))
        self.assertEqual(len(result["observations"]), f.KEEP_DAYS)
        self.assertIn("2026-12-19", result["observations"])
        self.assertNotIn("2026-01-01", result["observations"])


if __name__ == "__main__":
    unittest.main()
