from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fetch_treasury_yields import refresh

DAY = date(2026, 12, 14)
VALUES = {"BC_3MONTH": "4.39", "BC_2YEAR": "4.72", "BC_5YEAR": "4.70", "BC_10YEAR": "4.86"}


def feed(*rows):
    entries = []
    for day, yields in rows:
        fields = "".join(f"<d:{k}>{v}</d:{k}>" for k, v in yields.items())
        entries.append(f"<entry><content><m:properties><d:NEW_DATE>{day}T00:00:00</d:NEW_DATE>{fields}</m:properties></content></entry>")
    return ('<feed xmlns="http://www.w3.org/2005/Atom" '
            'xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices" '
            'xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata">'
            + "".join(entries) + "</feed>").encode()


class TreasuryTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name) / "data" / "treasury_yields.json"

    def test_latest_date_and_units(self):
        result = refresh(self.output, DAY, lambda _: feed(
            ("2026-12-14", VALUES), ("2026-12-11", {})))
        self.assertEqual(result["as_of"], "2026-12-14")
        self.assertEqual(result["yields"], {"3m": 4.39, "2y": 4.72, "5y": 4.70, "10y": 4.86})
        self.assertEqual(json.loads(self.output.read_text()), result)

    def test_unchanged_curve_preserves_bytes_and_same_date_correction_writes(self):
        first = refresh(self.output, DAY, lambda _: feed(("2026-12-14", VALUES)))
        before = self.output.read_bytes()
        same = refresh(self.output, DAY, lambda _: feed(("2026-12-14", VALUES)))
        self.assertEqual(same, first)
        self.assertEqual(self.output.read_bytes(), before)
        corrected = dict(VALUES, BC_10YEAR="4.87")
        result = refresh(self.output, DAY, lambda _: feed(("2026-12-14", corrected)))
        self.assertEqual(result["yields"]["10y"], 4.87)
        self.assertNotEqual(self.output.read_bytes(), before)

    def test_incomplete_latest_preserves_output(self):
        original = refresh(self.output, DAY, lambda _: feed(("2026-12-11", VALUES)))
        incomplete = dict(VALUES, BC_10YEAR="")
        with self.assertRaises(ValueError):
            refresh(self.output, DAY, lambda _: feed(("2026-12-14", incomplete), ("2026-12-11", VALUES)))
        self.assertEqual(json.loads(self.output.read_text()), original)

    def test_network_failure_preserves_bytes(self):
        refresh(self.output, DAY, lambda _: feed(("2026-12-11", VALUES)))
        before = self.output.read_bytes()

        def unavailable(_):
            raise OSError("timeout")

        with self.assertRaises(OSError):
            refresh(self.output, DAY, unavailable)
        self.assertEqual(self.output.read_bytes(), before)

    def test_month_rollover(self):
        result = refresh(self.output, date(2027, 1, 1), lambda day:
                         feed() if day.month == 1 else feed(("2026-12-31", VALUES)))
        self.assertEqual(result["as_of"], "2026-12-31")

    def test_older_response_does_not_replace_data(self):
        refresh(self.output, DAY, lambda _: feed(("2026-12-14", VALUES)))
        before = self.output.read_bytes()
        with self.assertRaises(ValueError):
            refresh(self.output, DAY, lambda _: feed(("2026-12-11", VALUES)))
        self.assertEqual(self.output.read_bytes(), before)

    def test_invalid_or_duplicate_first_run_does_not_write(self):
        for rows in [(("2026-12-14", dict(VALUES, BC_2YEAR="NaN")),),
                     (("2026-12-14", VALUES), ("2026-12-14", VALUES))]:
            with self.assertRaises(ValueError):
                refresh(self.output, DAY, lambda _: feed(*rows))
        self.assertFalse(self.output.exists())
