"""CoinMarketCap official API candidate: keyless evaluation and keyed quote history.

No public archive or production route is enabled. Latest quotes are never
treated as historical closes. Basic historical quotes are not OHLCV candles.
"""
from __future__ import annotations
import argparse
from datetime import date, datetime, timedelta, timezone
import json
import math
import os
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

UTC=timezone.utc
HOST='https://pro-api.coinmarketcap.com'
LATEST='/public-api/v2/simple/price'
HISTORY='/v3/cryptocurrency/quotes/historical'
ASSETS={1:'BTC',1027:'ETH'}
MAX_BYTES=524288

class CMCError(Exception):pass
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def get_json(path,params,key=None):
    if path not in (LATEST,HISTORY):raise CMCError('unsupported API route')
    if path==HISTORY and not key:raise CMCError('key required')
    if path==LATEST and key:raise CMCError('keyless route does not use a secret')
    headers={'Accept':'application/json','User-Agent':'Market-Maker-research/1.0'}
    if key:headers['X-CMC_PRO_API_KEY']=key
    req=Request(HOST+path+'?'+urlencode(params),headers=headers)
    try:
        # Never forward a key to another host on redirect; no raw response or
        # exception body is printed, and no secret in query params.
        with build_opener(NoRedirect()).open(req,timeout=15) as result:
            raw=result.read(MAX_BYTES+1)
    except HTTPError as exc:raise CMCError(f'HTTP {exc.code}') from None
    except (URLError,TimeoutError):raise CMCError('network or timeout') from None
    if len(raw)>MAX_BYTES:raise CMCError('unexpected response size')
    try:return json.loads(raw)
    except (ValueError,TypeError):raise CMCError('invalid JSON') from None

def stamp(value):
    if not isinstance(value,str):raise CMCError('missing timestamp')
    try:out=datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError:raise CMCError('invalid timestamp') from None
    if out.utcoffset()!=timedelta(0):raise CMCError('UTC timestamp required')
    return out.astimezone(UTC)

def number(value,*,positive=False):
    if type(value) not in (int,float) or not math.isfinite(value) or (positive and value<=0):raise CMCError('invalid numeric field')
    return value

def envelope(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('status'),dict):raise CMCError('invalid API envelope')
    status=payload['status']
    if type(status.get('error_code')) not in (int,str) or str(status['error_code'])!='0':raise CMCError('provider rejected request')
    return payload.get('data')

def parse_latest(payload,now,ids=(1,1027)):
    rows=envelope(payload)
    if not isinstance(rows,list):raise CMCError('invalid latest response')
    seen=set();out=[]
    for row in rows:
        if not isinstance(row,dict) or type(row.get('id')) is not int or row['id'] not in ids or row['id'] in seen or row.get('symbol')!=ASSETS.get(row['id']):raise CMCError('wrong or duplicate asset')
        seen.add(row['id'])
        quotes=row.get('quotes')
        if not isinstance(quotes,list) or len(quotes)!=1 or not isinstance(quotes[0],dict) or quotes[0].get('symbol')!='USD':raise CMCError('wrong quote currency')
        q=quotes[0];at=stamp(q.get('last_updated'));age=(now-at).total_seconds()
        if age<0:raise CMCError('future quote')
        entry={'id':row['id'],'symbol':row['symbol'],'currency':'USD','observed_at':at.isoformat(),'status':'verified' if age<=300 else 'stale'}
        if entry['status']=='verified':
            entry['price']=number(q.get('price'),positive=True)
            for field in ('market_cap','volume_24h','percent_change_24h'):
                entry[field]=number(q[field]) if q.get(field) is not None else None
                if field in ('market_cap','volume_24h') and entry[field] is not None and entry[field]<0:raise CMCError('negative market field')
        else:entry['price']=None
        out.append(entry)
    if seen!=set(ids):raise CMCError('missing requested asset')
    return out

def latest_probe(request=get_json,clock=lambda:datetime.now(UTC)):
    payload=request(LATEST,{'id':'1,1027','convert':'USD','include_all':'true','skip_invalid':'false'})
    return parse_latest(payload,clock())

def history_params(today,days=90,asset_id=1):
    if type(days) is not int or not 1<=days<=90 or type(asset_id) is not int or asset_id not in ASSETS:raise CMCError('invalid scope')
    end=today-timedelta(days=1);start=today-timedelta(days=days)
    return {'id':str(asset_id),'convert':'USD','interval':'24h','time_start':start.isoformat()+'T23:59:00Z','time_end':end.isoformat()+'T23:59:59Z','aux':'price,quote_timestamp','skip_invalid':'false'}

def parse_history(payload,today,days=90,asset_id=1):
    """Daily near-end-of-day quotes, NOT OHLCV or exact session closing prices.

    Retain actual UTC quote timestamps; discard a nearest match outside the
    requested calendar date or final 15 minutes. No lookahead or invented days.
    """
    if type(days) is not int or not 1<=days<=90 or asset_id not in ASSETS:raise CMCError('invalid scope')
    data=envelope(payload)
    if not isinstance(data,dict) or set(data)!={str(asset_id)}:raise CMCError('invalid historical asset map')
    asset=data[str(asset_id)]
    if not isinstance(asset,dict) or asset.get('id')!=asset_id or asset.get('symbol')!=ASSETS[asset_id]:raise CMCError('wrong historical asset')
    quotes=asset.get('quotes')
    if not isinstance(quotes,list) or len(quotes)>days:raise CMCError('invalid history size')
    seen={};skipped=0
    for row in quotes:
        if not isinstance(row,dict):raise CMCError('invalid quote row')
        target=stamp(row.get('timestamp'));d=target.date()
        q=row.get('quote')
        if not isinstance(q,dict) or set(q)!={'USD'} or not isinstance(q['USD'],dict):raise CMCError('wrong quote currency')
        quote=q['USD'];actual=stamp(quote.get('timestamp'))
        if d<today-timedelta(days=days) or d>=today or actual.date()!=d or target.hour!=23 or target.minute<45 or actual.hour!=23 or actual.minute<45:
            skipped+=1;continue
        point={'date':d.isoformat(),'observed_at':actual.isoformat(),'price':number(quote.get('price'),positive=True)}
        if d in seen and seen[d]!=point:raise CMCError('conflicting duplicate quote')
        seen[d]=point
    required=[today-timedelta(days=i) for i in range(1,days+1)]
    missing=sorted(d.isoformat() for d in required if d not in seen)
    return {'schema':'cmc_eod_quote_research_v1','source':'CoinMarketCap Basic','symbol':ASSETS[asset_id]+'/USD','meaning':'near_end_of_utc_day_quote_not_OHLCV','unit':'usd_per_asset','quotes':[seen[d] for d in sorted(seen)],'skipped':skipped,'missing_dates':missing}

def history_rehearsal(*,authorized=False,request=get_json,clock=lambda:datetime.now(UTC),days=90,asset_id=1):
    # The actual plan's terms and access must be confirmed before a user-authorized
    # private probe. No automatic registration, data publication or default route.
    if not authorized:raise CMCError('private keyed research permission not confirmed')
    key=os.environ.get('CMC_PRO_API_KEY')
    if not key:raise CMCError('missing CMC_PRO_API_KEY')
    started=clock();p=history_params(started.date(),days,asset_id)
    raw=request(HISTORY,p,key=key);received=clock()
    if received<started or received.date()!=started.date():raise CMCError('capture boundary')
    result=parse_history(raw,started.date(),days,asset_id);result['fetched_at']=received.isoformat()
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--probe',action='store_true',help='Keyless latest evaluation, no market value persisted');args=parser.parse_args()
    if not args.probe:parser.error('Explicit --probe required')
    try:rows=latest_probe()
    except CMCError as exc:raise SystemExit(str(exc)) from None
    # Schema/freshness proof only; no raw market data is written or printed.
    print(json.dumps({'mode':'keyless_evaluation','assets':[{k:r[k] for k in ('id','symbol','observed_at','status')} for r in rows]},indent=2))
if __name__=='__main__':main()
