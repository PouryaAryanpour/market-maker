import unittest
from datetime import datetime, timedelta

from signal_freshness import IRAN
from paper_gold18 import snapshot, summary


class PaperTest(unittest.TestCase):
    def raw(self, n=65):
        dates = [(datetime(2026, 12, 17) - timedelta(days=i)).strftime("%Y/%m/%d") for i in range(n)]
        return {k: [[str(200-i), str(199-i), str(201-i), str(200-i), "", "", d]
                    for i,d in enumerate(dates)] for k in ("gold18", "ounce", "usd")}

    def test_capture_excludes_same_day_and_future_entry(self):
        at = datetime(2026, 12, 17, 9, tzinfo=IRAN)
        data = self.raw()
        out = snapshot(data, at)
        self.assertEqual(out["last_input_date"]["gold18"], "2026-12-16")
        self.assertEqual(out["entry_not_before"], "2026-12-18")
        self.assertEqual(out["state"], "ready")
        before = out["choices"]
        for rows in data.values():
            rows[0][3] = "0.001"
        self.assertEqual(snapshot(data, at)["choices"], before)

    def test_missing_data_has_no_paper_vote(self):
        out = snapshot({}, datetime(2026, 12, 17, 9, tzinfo=IRAN))
        self.assertEqual(out["state"], "insufficient_data")
        self.assertEqual(out["choices"], {"williams15": None, "sma20": None})

    def test_entry_strictly_after_signal_and_revisions_do_not_change_price(self):
        def rec(day, close, vote):
            at = datetime(2026,12,17,9,tzinfo=IRAN) + timedelta(days=day)
            r = snapshot({}, at)
            r["state"] = "ready"
            r["choices"] = {"williams15": vote, "sma20": False}
            r["gold_closes"] = close
            return r
        marks = [{"date": f"2026-12-{n:02d}", "close": 100+n} for n in range(17,24)]
        j = [rec(0, [], True), rec(1, marks[:1], False), rec(8, marks, False),
             rec(9, [{"date":"2026-12-23", "close":999}], False)]
        # 18 Dec has a more recent capture (18 Dec) than 17 Dec for
        # 19 Dec, but it does not overwrite the 17 Dec vote for 18 Dec.
        s = summary(j)
        t = s["rules"]["williams15"]["settled_trades"][0]
        self.assertEqual((t["entry"], t["exit"]), ("2026-12-18","2026-12-23"))
        self.assertAlmostEqual(t["net_return"], 123/118*.99-1)
        self.assertFalse(s["rules"]["sma20"]["settled_trades"])
        self.assertIsNone(s["rules"]["sma20"]["net_return"])


if __name__ == "__main__":
    unittest.main()
