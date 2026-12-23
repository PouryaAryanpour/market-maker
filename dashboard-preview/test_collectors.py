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
tgju=load('fetch_tgju_closes')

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
            if 'eia.gov' in url:raise OSError('blocked')
            return '[[1797897600,1,200,100,110,2]]' # Dec 22 UTC
        rows,errors=public.collect(datetime(2026,12,23,1,tzinfo=timezone.utc),get)
        self.assertIn('oil',errors)
        self.assertIn('btc',rows)

    def test_eia_direct_exact_series_and_dates(self):
        obj={'series':{'name':'Daily Cushing, OK WTI Spot Price FOB (Dollars per Barrel)','f':'D','release_date':'12/23/2026','data':[['20261222',86.64],['20261221',84.47],['20261223',999],['20261220',None],['20200420',-36.98]]}}
        self.assertEqual(public.eia_json(__import__('json').dumps(obj),date(2026,12,23)),[{'date':'2026-12-21','close':84.47},{'date':'2026-12-22','close':86.64}])
        obj['series']['name']='Brent';self.assertRaises(ValueError,public.eia_json,__import__('json').dumps(obj),date(2026,12,23))
    def test_tgju_html_only_correct_close_and_symbol(self):
        header='<th data-target="profile-tour-step-17">پایانی</th><script>https://api.tgju.org/v1/market/indicator/summary-table-data/ons?lang=fa</script>'
        def row(day,close):
            return '<tr>'+''.join('<td>'+x+'</td>' for x in ['1','2','999',close,'3','4',day,'1405/10/01'])+'</tr>'
        raw=header+'<tbody id="table-list">'+row('2026/12/23','999')+row('2026/12/22','3,593.79')+'</tbody><tbody>'+row('2026/12/21','666')+'</tbody>'
        self.assertEqual(tgju.parse_archive_html(raw,'ons',before=date(2026,12,23),divisor=1),[{'date':'2026-12-22','close':3593.79}])
        with self.assertRaises(ValueError):tgju.parse_archive_html(raw,'silver',before=date(2026,12,23),divisor=1)
    def test_tgju_outage_falls_back_to_archive(self):
        def bad(*args,**kw):raise OSError('source temporarily unavailable')
        def html(symbol,**kw):
            if symbol=='silver':return [{'date':'2026-12-22','close':42.0}]
            raise OSError('archive unavailable')
        series,errors=tgju.collect(datetime(2026,12,23,1,tzinfo=timezone.utc),bad,html)
        self.assertEqual(series['silver']['source_method'],'archive_html')
        self.assertEqual(set(errors),{'gold18','gold'})
    def test_tgju_archive_retains_history_and_original_timestamp_on_failure(self):
        original={'silver':{'symbol':'silver','unit':'usd_per_ounce','fetched_at':'old','closes':[{'date':'2026-12-21','close':42},{'date':'2026-12-19','close':43}]}}
        self.assertEqual(tgju.retain(original,{}),original)
        fresh={'silver':{'symbol':'silver','unit':'usd_per_ounce','fetched_at':'new','closes':[{'date':'2026-12-22','close':41},{'date':'2026-12-21','close':42.1}]}}
        s=tgju.retain(original,fresh)['silver'];self.assertEqual([x['close'] for x in s['closes']],[41,42.1,43])
        self.assertEqual(s['fetched_at'],'new')

if __name__=='__main__':unittest.main()
