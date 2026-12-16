import unittest
from datetime import date, timedelta

from backtest_gold18_williams import compared_votes, ranges, williams15


class WilliamsTests(unittest.TestCase):
    def test_formula_and_zero_range(self):
        rows = [{"date": str(i), "close": 80} for i in range(15)]
        bars = {r["date"]: (50, 100) for r in rows}
        self.assertAlmostEqual(williams15(rows, bars), -40)
        self.assertIsNone(williams15(rows, {"1": (50, 100)}))
        self.assertIsNone(williams15(rows, {r["date"]: (80, 80) for r in rows}))

    def test_invalid_archive_row_does_not_replace_close(self):
        rows = [{"date": "2026-12-15", "close": 10.}]
        good = ["100", "90", "120", "100", "", "", "2026/12/15"]
        bad = ["100", "120", "90", "100", "", "", "2026/12/15"]
        self.assertEqual(ranges([good], rows), {"2026-12-15": (9., 12.)})
        self.assertEqual(ranges([good, bad], rows), {})

    def test_no_entry_day_leakage_and_matched_missingness(self):
        days = [(date(2026, 1, 1)+timedelta(days=i)).isoformat() for i in range(60)]
        data = {k: [{"date": d, "close": i+100} for i, d in enumerate(days)]
                for k in ("gold18", "ounce", "usd")}
        hl = {d: (i+98, i+101) for i, d in enumerate(days)}
        before = compared_votes(data, hl)
        self.assertEqual(before["williams15_trend"][50], "BUY")
        self.assertEqual(before["williams15_recovery"][50], "HOLD")
        hl[days[50]] = (1, 999)
        after = compared_votes(data, hl)
        self.assertEqual({k:v[50] for k,v in before.items()}, {k:v[50] for k,v in after.items()})
        del hl[days[49]]
        self.assertTrue(all(50 not in v for v in compared_votes(data, hl).values()))


if __name__ == "__main__":
    unittest.main()
