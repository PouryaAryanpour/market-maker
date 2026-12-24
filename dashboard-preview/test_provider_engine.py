import importlib.util
import sys
import unittest
from pathlib import Path
from datetime import datetime,timezone
import json
ROOT=Path(__file__).parent
sys.path.insert(0,str(ROOT))
import provider_engine as engine
NOW=datetime(2026,12,24,12,tzinfo=timezone.utc)
def eia(day='20261223',value=80):
    return json.dumps({'series':{'name':'Daily Cushing, OK WTI Spot Price FOB (Dollars per Barrel)','f':'D','release_date':'12/24/2026','data':[[day,value],['20261222',79]]}})
def cm():
    return json.dumps({'data':[{'asset':'btc','time':'2026-12-23T00:00:00Z','PriceUSD':'110'}]})
class Providers(unittest.TestCase):
    def run_engine(self,get,**kw):return engine.refresh(get=get,clock=lambda:NOW,**kw)
    def test_primary_fresh_and_nc_not_called_by_default(self):
        calls=[]
        def get(url):calls.append(url);return eia()
        r=self.run_engine(get)
        self.assertEqual(len(calls),1);self.assertEqual(r['series']['oil']['source'],'EIA');self.assertNotIn('btc',r['series'])
        self.assertEqual(r['errors']['btc'],'no_authorized_verified_source')
    def test_failed_primary_uses_same_series_fallback(self):
        def get(url):
            if 'eia.gov' in url:raise OSError()
            return 'observation_date,DCOILWTICO\n2026-12-23,80\n2026-12-22,79\n'
        r=self.run_engine(get,keys=('oil',))
        self.assertEqual(r['series']['oil']['source'],'EIA via FRED');self.assertEqual(len(r['series']['oil']['closes']),2)
        self.assertEqual(r['provider_attempts'][0]['status'],'failed')
    def test_opt_in_nc_is_reference_price_not_exchange_spot(self):
        r=self.run_engine(lambda _:cm(),keys=('btc',),noncommercial=True)
        self.assertEqual(r['series']['btc']['meaning'],'btc_usd_reference_daily');self.assertEqual(r['series']['btc']['license'],'CC-BY-NC-4.0')
    def test_wrong_semantics_and_unknown_rights_never_fetch(self):
        called=[]
        p=engine.Provider('wrong','btc','Coin Metrics Community','btc:PriceUSD','UTC','exchange_spot','usd_per_btc',lambda _: 'bad',lambda *_:[],1,'CC-BY-NC-4.0')
        expected=self.run_engine(lambda u:called.append(u),keys=('btc',),providers=(p,),noncommercial=True)
        self.assertEqual(called,[]);self.assertEqual(expected['series'],{})
    def test_failure_retains_complete_series_original_receipt(self):
        old=self.run_engine(lambda _:eia(),keys=('oil',))
        def broken(_):raise OSError()
        current=self.run_engine(broken,keys=('oil',),previous=old)
        self.assertEqual(current['series']['oil'],old['series']['oil']);self.assertEqual(current['errors']['oil'],'last_good_retained')
    def test_regressive_or_malformed_never_replaces(self):
        old=self.run_engine(lambda _:eia(),keys=('oil',))
        def get(url):return eia('20261221',70) if 'eia.gov' in url else 'bad'
        r=self.run_engine(get,keys=('oil',),previous=old)
        self.assertEqual(r['series']['oil'],old['series']['oil'])
    def test_restricted_old_provider_not_rescued(self):
        old={'schema':engine.SCHEMA,'series':{'btc':{'source':'Coinbase Exchange','symbol':'BTC-USD','date_basis':'UTC','fetched_at':NOW.isoformat(),'closes':[{'date':'2026-12-23','close':100}]}}}
        r=self.run_engine(lambda _:self.fail('unexpected fetch'),keys=('btc',),previous=old)
        self.assertEqual(r['series'],{})
    def test_eth_reference_requires_opt_in_and_correct_asset(self):
        calls=[]
        def get(url):
            calls.append(url)
            return cm().replace('"btc"','"eth"')
        self.assertEqual(self.run_engine(get,keys=('eth',))['series'],{})
        self.assertEqual(calls,[])
        current=self.run_engine(get,keys=('eth',),noncommercial=True)
        self.assertEqual(current['series']['eth']['symbol'],'eth:PriceUSD')
        self.assertEqual(current['series']['eth']['meaning'],'eth_usd_reference_daily')
        self.assertEqual(current['series']['eth']['unit'],'usd_per_eth')
        self.assertEqual(self.run_engine(lambda _:cm(),keys=('eth',),noncommercial=True)['series'],{})
    def test_crypto_duplicates_and_partial_page_rejected(self):
        duplicate=json.loads(cm());duplicate['data']*=2
        self.assertEqual(self.run_engine(lambda _:json.dumps(duplicate),keys=('btc',),noncommercial=True)['series'],{})
        partial=json.loads(cm());partial['next_page_url']='https://example.invalid/'
        self.assertEqual(self.run_engine(lambda _:json.dumps(partial),keys=('btc',),noncommercial=True)['series'],{})
    def test_fred_index_private_only_exact_identity_and_missing_holidays(self):
        calls=[]
        data='observation_date,SP500\n2026-12-21,100\n2026-12-22,.\n2026-12-23,110\n2026-12-24,999\n'
        def get(url):calls.append(url);return data
        self.assertEqual(self.run_engine(get,keys=('spx',))['series'],{})
        self.assertEqual(calls,[])
        current=self.run_engine(get,keys=('spx',),noncommercial=True)
        self.assertEqual(current['series']['spx']['closes'],[{'date':'2026-12-21','close':100.0},{'date':'2026-12-23','close':110.0}])
        self.assertEqual(current['series']['spx']['scope'],'private_personal_research')
        self.assertEqual(current['series']['spx']['license'],engine.FRED_PERSONAL_LICENSE)
        self.assertEqual(self.run_engine(get,keys=('nq',),noncommercial=True)['series'],{})
    def test_fred_rejects_duplicate_wrong_column_or_invalid_level(self):
        for bad in ['observation_date,SP500\n2026-12-23,100\n2026-12-23,100\n','observation_date,QQQ\n2026-12-23,100\n','observation_date,SP500\n2026-12-23,0\n']:
            self.assertEqual(self.run_engine(lambda _:bad,keys=('spx',),noncommercial=True)['series'],{})
if __name__=='__main__':unittest.main()
