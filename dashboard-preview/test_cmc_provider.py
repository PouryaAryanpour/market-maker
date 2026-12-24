import os
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from datetime import datetime,date,timezone
sys.path.insert(0,str(Path(__file__).parent))
import cmc_provider as cmc
NOW=datetime(2026,12,24,7,18,tzinfo=timezone.utc)

def quote(asset_id=1,symbol='BTC',at='2026-12-24T07:17:05Z',currency='USD',price=100):
    return {'id':asset_id,'symbol':symbol,'quotes':[{'symbol':currency,'price':price,'market_cap':1000,'volume_24h':100,'percent_change_24h':-1,'last_updated':at}]}
def envelope(rows,code='0'):return {'status':{'error_code':code},'data':rows}
def histrow(day,actual=None,value=100):
    return {'timestamp':day+'T23:59:00Z','quote':{'USD':{'price':value,'timestamp':actual or day+'T23:58:00Z'}}}
def history(rows):return envelope({'1':{'id':1,'symbol':'BTC','quotes':rows}})

class CMC(unittest.TestCase):
    def test_latest_valid_ids_and_freshness(self):
        r=cmc.parse_latest(envelope([quote(),quote(1027,'ETH')]),NOW)
        self.assertEqual([x['status'] for x in r],['verified','verified'])
        self.assertEqual(r[0]['price'],100)
    def test_latest_stale_does_not_expose_price(self):
        r=cmc.parse_latest(envelope([quote(at='2026-12-24T07:00:00Z'),quote(1027,'ETH')]),NOW)
        self.assertEqual(r[0]['status'],'stale');self.assertIsNone(r[0]['price'])
    def test_latest_refuses_wrong_asset_currency_duplicate_or_future(self):
        for rows in ([quote(),quote()],[quote(currency='EUR'),quote(1027,'ETH')],[quote(1,'ETH'),quote(1027,'ETH')],[quote(at='2026-12-24T07:20:00Z'),quote(1027,'ETH')],[quote()]):
            with self.assertRaises(cmc.CMCError):cmc.parse_latest(envelope(rows),NOW)
    def test_latest_envelope_error_and_invalid_number(self):
        with self.assertRaises(cmc.CMCError):cmc.parse_latest(envelope([quote()],code=429),NOW)
        with self.assertRaises(cmc.CMCError):cmc.parse_latest(envelope([quote(price=True),quote(1027,'ETH')]),NOW)
    def test_keyless_probe_uses_documented_path_and_no_secret(self):
        def request(path,params):
            self.assertEqual(path,cmc.LATEST);self.assertEqual(params['id'],'1,1027');return envelope([quote(),quote(1027,'ETH')])
        self.assertEqual(len(cmc.latest_probe(request=request,clock=lambda:NOW)),2)
    def test_basic_history_requests_fixed_utc_time_not_daily_open(self):
        p=cmc.history_params(date(2026,12,24),days=90)
        self.assertEqual(p['interval'],'24h');self.assertEqual(p['time_start'],'2026-09-25T23:59:00Z');self.assertEqual(p['time_end'],'2026-12-23T23:59:59Z')
    def test_history_rejects_cross_day_future_and_early_actual_quote(self):
        rows=[histrow('2026-12-21'),histrow('2026-12-22',actual='2026-12-23T00:01:00Z'),histrow('2026-12-23',actual='2026-12-23T23:20:00Z'),histrow('2026-12-24')]
        r=cmc.parse_history(history(rows),NOW.date(),days=5)
        self.assertEqual(r['meaning'],'near_end_of_utc_day_quote_not_OHLCV')
        self.assertEqual([x['date'] for x in r['quotes']],['2026-12-21']);self.assertEqual(r['skipped'],3)
        self.assertIn('2026-12-23',r['missing_dates'])
    def test_history_conflicts_and_wrong_currency_fail(self):
        with self.assertRaises(cmc.CMCError):cmc.parse_history(history([histrow('2026-12-23'),histrow('2026-12-23',value=101)]),NOW.date())
        row=histrow('2026-12-23');row['quote']={'EUR':row['quote']['USD']}
        with self.assertRaises(cmc.CMCError):cmc.parse_history(history([row]),NOW.date())
    def test_keyed_route_needs_explicit_scope_and_environment_secret(self):
        def forbidden(*_args,**_kwargs):self.fail('unauthorized fetch')
        with self.assertRaises(cmc.CMCError):cmc.history_rehearsal(request=forbidden)
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(cmc.CMCError):cmc.history_rehearsal(authorized=True,request=forbidden)
        def request(path,params,*,key):
            self.assertEqual(path,cmc.HISTORY);self.assertEqual(key,'synthetic');self.assertNotIn('key',params)
            return history([histrow('2026-12-23')])
        with patch.dict(os.environ,{'CMC_PRO_API_KEY':'synthetic'}):
            r=cmc.history_rehearsal(authorized=True,request=request,clock=lambda:NOW)
            self.assertEqual(len(r['quotes']),1);self.assertNotIn('synthetic',str(r))
if __name__=='__main__':unittest.main()
