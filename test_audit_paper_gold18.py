import copy
import json
import unittest
from datetime import date
from pathlib import Path

from audit_paper_gold18 import audit


class PaperAuditTests(unittest.TestCase):
    def setUp(self):
        self.name = "2026-12-17.json"
        self.row = json.loads((Path(__file__).parent / "analysis/paper-gold18" / self.name).read_text())

    def test_confirmed_first_capture_does_not_invent_performance(self):
        r = audit([(self.name, self.row)], date(2026,12,17))
        self.assertTrue(r["ok"])
        self.assertFalse(r["missing_calendar_dates"])
        self.assertIsNone(r["summary"]["rules"]["williams15"]["net_return"])

    def test_same_day_future_stale_and_conflicting_records_fail(self):
        for name,value in (("entry_not_before","2026-12-17"),
                           ("last_input_date",{**self.row["last_input_date"],"usd":"2026-12-17"}),
                           ("last_input_date",{**self.row["last_input_date"],"usd":"2026-12-14"}),
                           ("valuation_filter",False), ("round_trip_cost",.02),
                           ("gold_closes",[{"date":"2026-12-17","close":1}])):
            row = copy.deepcopy(self.row)
            row[name] = value
            if name == "valuation_filter":
                row["choices"]["williams15"] = True
            with self.subTest(field=name):
                self.assertFalse(audit([(self.name,row)])["ok"])

    def test_duplicate_and_gap_are_distinguished(self):
        self.assertFalse(audit([(self.name,self.row),(self.name,self.row)])["ok"])
        r = audit([(self.name,self.row)],date(2026,12,19))
        self.assertTrue(r["ok"])
        self.assertEqual(r["missing_calendar_dates"],["2026-12-18","2026-12-19"])

    def test_insufficient_data_cannot_vote(self):
        row = dict(self.row,state="insufficient_data",choices={"williams15":True,"sma20":None})
        self.assertFalse(audit([(self.name,row)])["ok"])


if __name__ == "__main__":
    unittest.main()
