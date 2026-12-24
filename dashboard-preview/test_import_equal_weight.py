import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parent))
import import_equal_weight as subject

NOW = datetime(2026, 12, 24, 15, 20, tzinfo=timezone.utc)
RECEIPT = '2026-12-24T15:00:52Z'
# All levels are synthetic, never from Servatmandi or another index.
CSV = 'date,close\n2026-12-21,110\n2026-11-21,100\n2026-12-14,100\n2026-12-20,100\n'

class ImportEqualWeight(unittest.TestCase):
    def entry(self, raw=CSV, receipt=RECEIPT):
        return subject.parse_points(raw, receipt, NOW)

    def test_exact_identity_scope_and_sorted_points(self):
        item = self.entry()
        self.assertEqual(item['source'], 'Servatmandi')
        self.assertEqual(item['scope'], 'private_personal_research')
        self.assertEqual(item['symbol'], '67130298613737946')
        self.assertEqual(item['method'], 'manual_public_chart_sample')
        self.assertEqual([x['date'] for x in item['closes']],
                         ['2026-11-21', '2026-12-14', '2026-12-20', '2026-12-21'])

    def test_invalid_input_rejected(self):
        for raw in ['date,price\n2026-12-21,100',
                    CSV+'2026-12-21,110\n',
                    CSV+'2026-12-24,999\n',
                    CSV+'2026-12-18,999\n',
                    CSV+'2026-12-22,nan\n',
                    CSV+'2026-12-22,0\n',
                    CSV+'2026-12-22,1,2\n',
                    CSV+'2026-12-22\n',
                    'date,close\n']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                self.entry(raw)
        for receipt in ['2026-12-24T15:00:52', '2026-12-24T15:25:00Z']:
            with self.assertRaises(ValueError):
                self.entry(receipt=receipt)

    def test_merge_preserves_other_sources_and_rejects_regressions_or_conflicts(self):
        base={'schema':subject.SCHEMA,'series':{'oil':{'source':'EIA'}}}
        entry=self.entry()
        first=subject.merge(base,entry)
        self.assertEqual(first['series']['oil'],base['series']['oil'])
        self.assertNotIn('equal',base['series'])
        self.assertEqual(subject.merge(first,entry),first)
        new=self.entry('date,close\n2026-12-23,111\n')
        self.assertEqual(len(subject.merge(first,new)['series']['equal']['closes']),5)
        with self.assertRaises(ValueError):
            subject.merge(first,self.entry(CSV.replace('2026-12-21,110\n','')))
        with self.assertRaises(ValueError):
            subject.merge(first,self.entry(CSV.replace('2026-12-21,110','2026-12-21,90')))
        with self.assertRaises(ValueError):
            subject.merge(first,self.entry(receipt='2026-12-24T14:00:00Z'))

if __name__ == '__main__':
    unittest.main()
