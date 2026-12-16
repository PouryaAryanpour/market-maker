import unittest

from backtest_gold18 import strategy
from backtest_gold18_exit import choose_exit, replay


class ExitTest(unittest.TestCase):
    def test_confirm_at_close_exit_at_next_close_not_target_quote(self):
        prices = [100, 103, 99, 100, 100, 100]
        self.assertEqual(choose_exit(prices, 0, .01, True), (2,1))
        m = replay(prices, {0: "BUY"}, 0, len(prices), .01, True)
        self.assertEqual(m["target_observed"], 1)
        self.assertEqual(m["realized_1_5_pct_or_more"], 0)
        self.assertAlmostEqual(m["net_return"], -.0199)

    def test_fixed_cap_without_qualified_close(self):
        p = [100, 102, 102, 98, 102.50, 106]
        self.assertEqual(choose_exit(p, 0, .01, True), (5,None))

    def test_headline_target_is_net_not_gross(self):
        self.assertEqual(choose_exit([100, 102.53, 100, 100, 100, 100], 0, .01, True), (2,1))
        self.assertEqual(choose_exit([100, 102.52, 100, 100, 100, 100], 0, .01, True), (5,None))

    def test_baseline_metrics_match_and_no_open_tail(self):
        p = [100,103,105,104,101,99,100,103,97]
        votes = {i:"BUY" for i in range(len(p))}
        simple = strategy(p,votes,5,0,len(p),.01)
        fixed = replay(p,votes,0,len(p),.01,False)
        dynamic = replay(p,votes,0,len(p),.01,True)
        for k in ("net_return","max_drawdown","trades"):
            self.assertEqual(fixed[k], simple[k])
        self.assertEqual(dynamic["trades"], 2)


if __name__ == "__main__":
    unittest.main()
