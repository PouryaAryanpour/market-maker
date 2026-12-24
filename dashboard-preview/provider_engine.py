"""Research-only provider router. No production writes, keys, or trading.

Inspired by TickWire's provider contract: source identity, capabilities, explicit
fallback and validation. Existing preview JSON format is preserved.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Callable
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
import fetch_public_closes as legacy

ROOT=Path(__file__).resolve().parent
SCHEMA='public_daily_closes_v1'
UTC=timezone.utc

@dataclass(frozen=True)
class Provider:
    id:str
    key:str
    source:str
    symbol:str
    zone:str
    meaning:str
    unit:str
    url:Callable[[date],str]
    parse:Callable
    max_age_days:int
    license:str|None=None

FRED_PERSONAL_LICENSE='FRED-personal-noncommercial-only'
def fred_index_csv(raw,before,symbol):
    import csv,io
    if symbol not in ('SP500','NASDAQ100'):raise ValueError('unknown index')
    reader=csv.DictReader(io.StringIO(raw))
    fields=reader.fieldnames or []
    if fields not in [['observation_date',symbol],['DATE',symbol]]:raise ValueError('wrong index CSV schema')
    seen=set();rows=[]
    for row in reader:
        if None in row or len(seen)>=180:raise ValueError('invalid CSV extent')
        day=date.fromisoformat(row[fields[0]])
        if day in seen:raise ValueError('duplicate index date')
        seen.add(day)
        value=row[symbol]
        if value in ('','.'):continue
        number=float(value)
        if not math.isfinite(number) or number<=0:raise ValueError('invalid index level')
        if day<before:rows.append((day,number))
    return legacy.normalize(rows,before)

def fred_index_url(today,symbol):
    return 'https://fred.stlouisfed.org/graph/fredgraph.csv?'+urlencode({'id':symbol,'cosd':(today-timedelta(days=140)).isoformat()})

PROVIDERS=(
    Provider('eia-rwtc','oil','EIA','RWTC','America/New_York','wti_cushing_spot_daily','usd_per_barrel',lambda _:legacy.EIA_URL,legacy.eia_json,3),
    Provider('fred-eia-rwtc','oil','EIA via FRED','DCOILWTICO','America/New_York','wti_cushing_spot_daily','usd_per_barrel',
             lambda today:'https://fred.stlouisfed.org/graph/fredgraph.csv?'+urlencode({'id':'DCOILWTICO','cosd':(today-timedelta(days=140)).isoformat()}),legacy.fred,3),
    Provider('coinmetrics-priceusd','btc','Coin Metrics Community','btc:PriceUSD','UTC','btc_usd_reference_daily','usd_per_btc',
             lambda today:legacy.CM_URL+'?'+urlencode({'assets':'btc','metrics':'PriceUSD','frequency':'1d','start_time':(today-timedelta(days=90)).isoformat(),'end_time':today.isoformat(),'page_size':100}),
             lambda raw,before:legacy.coinmetrics(json.loads(raw),before),1,legacy.CM_LICENSE),
    Provider('coinmetrics-eth-priceusd','eth','Coin Metrics Community','eth:PriceUSD','UTC','eth_usd_reference_daily','usd_per_eth',
             lambda today:legacy.CM_URL+'?'+urlencode({'assets':'eth','metrics':'PriceUSD','frequency':'1d','start_time':(today-timedelta(days=90)).isoformat(),'end_time':today.isoformat(),'page_size':100}),
             lambda raw,before:legacy.coinmetrics(json.loads(raw),before,'eth'),1,legacy.CM_LICENSE),
    Provider('fred-sp500','spx','S&P DJI via FRED','SP500','America/New_York','sp500_price_index_daily','index_points',
             lambda today:fred_index_url(today,'SP500'),lambda raw,before:fred_index_csv(raw,before,'SP500'),3,FRED_PERSONAL_LICENSE),
    Provider('fred-nasdaq100','nq','Nasdaq via FRED','NASDAQ100','America/New_York','nasdaq100_price_index_daily','index_points',
             lambda today:fred_index_url(today,'NASDAQ100'),lambda raw,before:fred_index_csv(raw,before,'NASDAQ100'),3,FRED_PERSONAL_LICENSE),
)
CONTRACTS={'oil':('wti_cushing_spot_daily','usd_per_barrel'),'btc':('btc_usd_reference_daily','usd_per_btc'),'eth':('eth_usd_reference_daily','usd_per_eth'),'spx':('sp500_price_index_daily','index_points'),'nq':('nasdaq100_price_index_daily','index_points')}

def policy_load():return json.loads((ROOT/'source-rights.json').read_text())
def allowed(p,policy,noncommercial):
    if policy.get('schema')!='market-maker-source-rights-v1':return False
    state=policy.get('sources',{}).get(p.source,{})
    if state.get('status') in ('public_with_attribution','official_public','licensed_for_public_display'):return True
    if state.get('status')=='personal_only':return noncommercial and policy.get('noncommercial_use_confirmed') is True and p.license==state.get('license')==FRED_PERSONAL_LICENSE
    return state.get('status')=='noncommercial_only' and noncommercial and state.get('license')==p.license=='CC-BY-NC-4.0'

def validate(rows,today):
    if not isinstance(rows,list) or not 1<=len(rows)<=90:raise ValueError('invalid history size')
    seen=set();prev=None
    for row in rows:
        day=date.fromisoformat(row['date']);v=row['close']
        if day>=today or day in seen or (prev is not None and day<=prev):raise ValueError('future, duplicate or unaligned date')
        if type(v) not in (int,float) or not math.isfinite(v) or v<=0:raise ValueError('invalid close')
        seen.add(day);prev=day
    return prev

def spec_for(item,key,providers,policy,noncommercial):
    for p in providers:
        if p.license==FRED_PERSONAL_LICENSE and (item.get('scope')!='private_personal_research' or item.get('meaning')!=p.meaning or item.get('unit')!=p.unit):continue
        if p.key==key and p.source==item.get('source') and p.symbol==item.get('symbol') and p.zone==item.get('date_basis') and p.license==item.get('license') and (p.meaning,p.unit)==CONTRACTS[key] and allowed(p,policy,noncommercial):
            return p
    return None

def refresh(previous=None,*,keys=('oil','btc'),providers=PROVIDERS,policy=None,noncommercial=False,get=legacy.fetch,clock=lambda:datetime.now(UTC)):
    """One bounded fetch per eligible provider, fallback only within same contract.
    Last good series retained whole with its original receipt and source. No merging
    or substituting a BTC exchange price for a cross-exchange reference rate.
    """
    policy=policy_load() if policy is None else policy
    previous=previous or {}
    old=previous.get('series',{}) if previous.get('schema')==SCHEMA else {}
    output,attempts,errors={},[],{}
    for key in dict.fromkeys(keys):
        if key not in CONTRACTS:raise ValueError('unknown instrument')
        candidates=[]
        saved=old.get(key)
        if isinstance(saved,dict):
            p=spec_for(saved,key,providers,policy,noncommercial)
            if p is not None:
                try:
                    received=datetime.fromisoformat(saved['fetched_at'].replace('Z','+00:00'))
                    if received.tzinfo is None or received>clock():raise ValueError('invalid receipt')
                    end=validate(saved['closes'],received.astimezone(ZoneInfo(p.zone)).date())
                    candidates.append((end,saved,p,False))
                except (KeyError,ValueError,TypeError):pass
        for p in providers:
            if p.key!=key:continue
            if (p.meaning,p.unit)!=CONTRACTS[key] or not allowed(p,policy,noncommercial):
                attempts.append({'provider':p.id,'status':'not_allowed'});continue
            try:
                started=clock();today=started.astimezone(ZoneInfo(p.zone)).date()
                url=p.url(today);rows=p.parse(get(url),today);received=clock()
                if received<started or received.astimezone(ZoneInfo(p.zone)).date()!=today:raise ValueError('capture boundary')
                end=validate(rows,today)
                entry={'source':p.source,'symbol':p.symbol,'date_basis':p.zone,'source_url':url,'fetched_at':received.isoformat(),'closes':rows,'provider_id':p.id,'meaning':p.meaning,'unit':p.unit}
                if p.license:entry.update(license=p.license,license_url='https://fred.stlouisfed.org/legal/' if p.license==FRED_PERSONAL_LICENSE else 'https://creativecommons.org/licenses/by-nc/4.0/')
                if p.license==FRED_PERSONAL_LICENSE:entry.update(scope='private_personal_research',attribution=p.source,source_page='https://fred.stlouisfed.org/series/'+p.symbol)
                candidates.append((end,entry,p,True))
                age=(today-end).days
                attempts.append({'provider':p.id,'status':'verified' if age<=p.max_age_days else 'stale','end':end.isoformat()})
                # Do not call fallbacks after a fresh and non-regressive result.
                if age<=p.max_age_days and end>=max(c[0] for c in candidates):break
            except (OSError,ValueError,TypeError,KeyError,OverflowError) as exc:
                attempts.append({'provider':p.id,'status':'failed','reason':type(exc).__name__})
        if candidates:
            end,entry,p,fresh=max(candidates,key=lambda c:(c[0],c[3]))
            output[key]=entry
            age=(clock().astimezone(ZoneInfo(p.zone)).date()-end).days
            if not fresh or age>p.max_age_days:errors[key]='last_good_stale' if age>p.max_age_days else 'last_good_retained'
        else:errors[key]='no_authorized_verified_source'
    return {'schema':SCHEMA,'series':output,'errors':errors,'provider_attempts':attempts,'mode':'research_only'}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--live',action='store_true');parser.add_argument('--noncommercial',action='store_true');parser.add_argument('--output',type=Path);parser.add_argument('--personal-indices',action='store_true',help='Opt in to private FRED index downloads; no publication');args=parser.parse_args()
    if not args.live:parser.error('Explicit --live required for network; tests are offline')
    if not args.output:parser.error('Separate research --output required')
    dest=args.output.resolve()
    if dest.is_relative_to(ROOT.parent):parser.error('Research output must remain outside checkout')
    old=json.loads(dest.read_text()) if dest.exists() else None
    if old is not None and (not isinstance(old,dict) or old.get('schema')!=SCHEMA or not isinstance(old.get('series'),dict)):
        parser.error('Existing output is not the expected snapshot; untouched')
    if args.personal_indices and not args.noncommercial:parser.error('Personal indices require --noncommercial')
    keys=('oil','btc','eth') if args.noncommercial else ('oil','btc')
    if args.personal_indices:keys+=('spx','nq')
    outcome=refresh(old,keys=keys,noncommercial=args.noncommercial)
    if not outcome['series']:raise SystemExit('No verified authorized history; previous file untouched')
    with tempfile.NamedTemporaryFile(mode='w',dir=dest.parent,delete=False) as handle:
        name=handle.name;json.dump(outcome,handle,indent=2,allow_nan=False);handle.write('\n')
    try:os.replace(name,dest)
    finally:Path(name).unlink(missing_ok=True)
    print(json.dumps({'series':{key:{'source':v['source'],'rows':len(v['closes']),'end':v['closes'][-1]['date']} for key,v in outcome['series'].items()},'errors':outcome['errors'],'attempts':outcome['provider_attempts']},indent=2))
if __name__=='__main__':main()
