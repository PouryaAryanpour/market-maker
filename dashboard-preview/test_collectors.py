import importlib.util
import sys
import unittest
from pathlib import Path
from datetime import datetime, date, timezone
from unittest.mock import patch

ROOT=Path(__file__).parent
def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
wallex=load('fetch_wallex_closes')
public=load('fetch_public_closes')

class Collectors(unittest.TestCase):
    def test_exact_wallex_close(self):
        day=date(2026,12,22);start=wallex.minute_start(day)
        self.assertEqual(datetime.fromtimestamp(start,timezone.utc).isoformat(),'2026-12-22T20:29:00+00:00')
        self.assertEqual(wallex.parse_close({'s':'ok','t':[start-60,start,start+60],'c':[100,101,102]},start),101)
        self.assertIsNone(wallex.parse_close({'s':'ok','t':[start-60],'c':[100]},start))
        with self.assertRaises(ValueError): wallex.parse_close({'s':'ok','t':[start,start],'c':[100,101]},start)
    def test_wallex_dates_and_failure_isolation(self):
        captured=[]
        def fetch(day):
            captured.append(day.isoformat())
            return None if len(captured)==2 else 100
        out=wallex.collect(datetime(2026,12,23,1,tzinfo=timezone.utc),fetch)
        self.assertEqual(captured,['2026-12-22','2026-12-21','2026-12-15','2026-11-22'])
        self.assertEqual(len(out['closes']),3)
        self.assertEqual(out['errors'][0]['date'],'2026-12-21')
    def test_coinbase_daily_close_excludes_current_day(self):
        before=date(2026,12,23);t=int(datetime(2026,12,22,tzinfo=timezone.utc).timestamp())
        bars=[[t,10,120,100,110,1],[t+86400,10,120,100,999,1]]
        self.assertEqual(public.coinbase(bars,before),[{'date':'2026-12-22','close':110}])
        with self.assertRaises(ValueError): public.coinbase([[t+1,10,12,11,11]],before)
        with self.assertRaises(ValueError): public.coinbase(bars+[[t,10,120,100,101,1]],before)
    def test_fred_missing_not_zero(self):
        raw='observation_date,DCOILWTICO\n2026-12-20,.\n2026-12-21,80.5\n2026-12-22,\n2026-12-23,81\n'
        self.assertEqual(public.fred(raw,date(2026,12,23)),[{'date':'2026-12-21','close':80.5}])
        with self.assertRaises(ValueError):public.fred('DATE,WRONG\n2026-12-22,80\n',date(2026,12,23))
    def test_source_error_does_not_block_coinbase(self):
        def get(url):
            if 'fred' in url:raise OSError('blocked')
            return '[[1797897600,1,200,100,110,2]]' # Dec 22 UTC
        rows,errors=public.collect(datetime(2026,12,23,1,tzinfo=timezone.utc),get)
        self.assertIn('oil',errors)
        self.assertIn('btc',rows)

if __name__=='__main__':unittest.main()
