import unittest
from datetime import date, timedelta

from backtest_gold18_indicators import ema_series, signal_votes


def sample(n=65):
    days = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(n)]
    return {k: [{"date": d, "close": 100+i} for i, d in enumerate(days)]
            for k in ("gold18", "ounce", "usd")}


class IndicatorTest(unittest.TestCase):
    def test_ema_sma_seed_and_update(self):
        values = ema_series([1., 2., 3., 5., 6.], 3)
        self.assertEqual(values, [None, None, 2., 3.5, 4.75])

    def test_common_filter_gates_all_three_but_not_unfiltered_reference(self):
        data = sample()
        for row in data["usd"]:
            row["close"] = 1 / row["close"] ** 2
        votes = signal_votes(data)
        for k in ("sma20", "ema20", "momentum20"):
            self.assertEqual(votes[k][50], "HOLD")
        self.assertEqual(votes["sma20_unfiltered_reference"][50], "BUY")
        self.assertEqual({tuple(v) for v in votes.values()}, {tuple(votes["sma20"])})

    def test_entry_and_future_rows_never_change_a_vote(self):
        data = sample()
        before = {k: v[52] for k, v in signal_votes(data).items()}
        for rows in data.values():
            for row in rows[52:]:
                row["close"] = 0.1
        self.assertEqual({k: v[52] for k, v in signal_votes(data).items()}, before)

    def test_usd_missing_or_stale_blocks_all_comparable_entries(self):
        data = sample()
        data["usd"] = data["usd"][:25]
        self.assertTrue(all(not v for v in signal_votes(data).values()))


if __name__ == "__main__":
    unittest.main()
