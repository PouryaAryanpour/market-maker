import unittest
from datetime import date, timedelta

from backtest_gold18 import classification, drawdown, labels, signals, strategy


class BacktestTests(unittest.TestCase):
    def test_decision_is_invariant_to_entry_and_future_prices(self):
        dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(60)]
        base = [{"date": d.isoformat(), "close": 100 + i} for i, d in enumerate(dates)]
        data = {k: list(base) for k in ("gold18_trend", "coin_trend", "gold_trend")}
        decision = signals(data, 52)
        self.assertIsNotNone(decision)
        for k, rows in data.items():
            data[k] = [{**r, "close": .001} if i >= 52 else r for i, r in enumerate(rows)]
        self.assertEqual(signals(data, 52), decision)

    def test_missing_priority_data_disables_both_comparators(self):
        base = [{"date": (date(2026, 1, 1)+timedelta(days=i)).isoformat(),
                 "close": 100+i} for i in range(60)]
        self.assertIsNone(signals({"gold18_trend": base}, 20))

    def test_next_close_exit_no_overlap_and_cost(self):
        prices = [100, 110, 125, 150]
        votes = {i: "BUY" for i in range(len(prices))}
        out = strategy(prices, votes, 2, 0, len(prices), .01)
        self.assertEqual(out["trades"], 1)
        self.assertEqual(out["invested_sessions"], 2)
        self.assertAlmostEqual(out["net_return"], .2375)

    def test_window_does_not_count_trade_or_label_that_exits_outside(self):
        votes = {0: "BUY", 1: "BUY", 2: "BUY"}
        prices = [100, 90, 110, 120]
        self.assertEqual(classification(prices, votes, 2, 0, 3, .01)["eligible"], 1)
        self.assertEqual(strategy(prices, {1: "BUY"}, 2, 0, 3, .01)["trades"], 0)

    def test_cost_band_and_drawdown(self):
        self.assertEqual(labels(100, 100.5, .01), "HOLD")
        self.assertEqual(labels(100, 98, .01), "SELL")
        self.assertEqual(labels(100, 105, .01), "BUY")
        self.assertAlmostEqual(drawdown([1.2, .9, 1.4]), -.25)


if __name__ == "__main__":
    unittest.main()
