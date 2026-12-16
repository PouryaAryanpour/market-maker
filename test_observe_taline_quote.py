import unittest
from datetime import datetime
from observe_taline_quote import observe
from signal_freshness import IRAN


def page(buy, sell):
    return "".join(f'<span>قیمت {k} هر گرم:</span></div><div><div class="elementor-shortcode">'
                   f'<!-- lscwp esi-shortcode -->{v}<!-- Block cached by LiteSpeed Cache 7.8.1 on 2026-12-17 02:10:40 -->'
                   '</div></div>' for k,v in (("خرید",buy),("فروش",sell)))


class PublicQuoteTest(unittest.TestCase):
    def setUp(self):
        self.at = datetime(2026,12,17,11,tzinfo=IRAN)

    def test_indicative_pair_and_fees(self):
        d = observe(page("۲۵,۴۳۷,۲۰۰","۲۵,۲۳۴,۵۰۰"),self.at)
        self.assertEqual(d["status"],"public_indicative_pair")
        self.assertEqual(d["display_buy_toman"],25437200)
        self.assertAlmostEqual(d["if_fee_separate_cost_pct"],.836013)
        self.assertAlmostEqual(d["same_display_cost_pct"],.796864)
        self.assertIsNone(d["quote_at"])
        self.assertFalse(d["execution_verified"])

    def test_blank_or_missing_is_not_a_zero_cost(self):
        for value in ("—","۰","[tlyn_price3 name='gold18_buy']",""):
            d = observe(page("۲۵,۴۳۷,۲۰۰",value),self.at)
            self.assertEqual(d["status"], "unavailable")
            self.assertIsNone(d["if_fee_separate_cost_pct"])
            self.assertIsNone(d["display_sell_toman"])

    def test_crossed_and_ambiguous_pairs_are_rejected(self):
        for s in (page("۲۵۰,۰۰۰", "۲۶۰,۰۰۰"), page("۲۵۰,۰۰۰", "۲۴۰,۰۰۰")*2):
            self.assertEqual(observe(s,self.at)["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
