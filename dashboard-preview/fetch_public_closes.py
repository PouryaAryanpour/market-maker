"""EIA market archive and optional non-commercial Coin Metrics reference-price research.
Public API access does not imply publication rights. This script never fetches Coinbase.
"""
import argparse
import csv
import io
import json
import math
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
OUT=Path(__file__).with_name('public-closes.json')
UTC=timezone.utc
EIA_URL='https://www.eia.gov/petroleum/prices/data/12_series/D/history/PET_PRI_SPT_S1_D/RWTC.json'
CM_URL='https://community-api.coinmetrics.io/v4/timeseries/asset-metrics'
CM_LICENSE='CC-BY-NC-4.0'

def fetch(url):
    with urlopen(Request(url,headers={'User-Agent':'Market-Maker-dashboard-preview/1.0'}),timeout=15) as result:
        raw=result.read(524289)
    if len(raw)>524288:raise ValueError('Response too large')
    return raw.decode('utf-8')

def normalize(rows,before):
    valid={}
    for day,close in rows:
        if day>=before:continue
        if isinstance(close,bool) or not math.isfinite(close) or close<=0:raise ValueError('Invalid close')
        if day in valid and valid[day]!=close:raise ValueError('Conflicting date')
        valid[day]=close
    if not valid:raise ValueError('Empty history')
    return [{'date':d.isoformat(),'close':valid[d]} for d in sorted(valid)[-90:]]

def coinmetrics(data,before,asset="btc"):
    # PriceUSD daily timestamps mark the BEGINNING of the day described; the
    # value is its UTC end-of-day reference price, not a Coinbase trade close.
    if asset not in ('btc','eth'):raise ValueError('Unsupported reference asset')
    if not isinstance(data,dict) or data.get('next_page_url') or not isinstance(data.get('data'),list) or len(data['data'])>100:raise ValueError('Invalid or partial reference prices')
    rows=[]; seen=set()
    for r in data['data']:
        if not isinstance(r,dict) or r.get('asset')!=asset or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T00:00:00(?:\.0+)?Z',str(r.get('time'))):raise ValueError('Wrong asset or daily timestamp')
        if not isinstance(r.get('PriceUSD'),str) or not re.fullmatch(r'\d+(?:\.\d+)?',r['PriceUSD']):raise ValueError('Invalid reference price')
        day=date.fromisoformat(r['time'][:10])
        if day in seen:raise ValueError('Duplicate reference date')
        seen.add(day);rows.append((day,float(r['PriceUSD'])))
    return normalize(rows,before)

def fred(raw,before):
    reader=csv.DictReader(io.StringIO(raw))
    if not reader.fieldnames or 'DCOILWTICO' not in reader.fieldnames:raise ValueError('Invalid EIA WTI CSV')
    daykey='observation_date' if 'observation_date' in reader.fieldnames else 'DATE'
    if daykey not in reader.fieldnames:raise ValueError('No date column')
    return normalize([(date.fromisoformat(row[daykey]),float(row['DCOILWTICO'])) for row in reader if row['DCOILWTICO'] not in ('.','')],before)

def eia_json(raw,before):
    obj=json.loads(raw);series=obj.get('series') if isinstance(obj,dict) else None
    if not isinstance(series,dict) or series.get('name')!='Daily Cushing, OK WTI Spot Price FOB (Dollars per Barrel)' or series.get('f')!='D':raise ValueError('Wrong EIA series')
    release=datetime.strptime(series['release_date'],'%m/%d/%Y').date()
    if release>before:raise ValueError('Future EIA release')
    data=series.get('data')
    if not isinstance(data,list) or len(data)>20000:raise ValueError('Invalid EIA observations')
    rows=[]
    for row in data:
        if not isinstance(row,list) or len(row)!=2:raise ValueError('Invalid EIA row')
        day=datetime.strptime(row[0],'%Y%m%d').date()
        if day<before-timedelta(days=140) or day>=before:continue
        if row[1] is None:continue
        if type(row[1]) not in (int,float):raise ValueError('Invalid EIA value')
        rows.append((day,row[1]))
    return normalize(rows,before)

def collect(now,get=fetch,*,noncommercial=False):
    today=now.astimezone(UTC).date();start=today-timedelta(days=90);ny=now.astimezone(ZoneInfo('America/New_York')).date()
    urls={'oil':('EIA','RWTC','America/New_York',EIA_URL,lambda raw:eia_json(raw,ny))}
    if noncommercial:
        url=CM_URL+'?'+urlencode({'assets':'btc','metrics':'PriceUSD','frequency':'1d','start_time':start.isoformat(),'end_time':today.isoformat(),'page_size':100})
        urls['btc']=('Coin Metrics Community','btc:PriceUSD','UTC',url,lambda raw:coinmetrics(json.loads(raw),today))
    series,errors={},{}
    for key,(source,symbol,basis,url,parse) in urls.items():
        try:
            rows=parse(get(url))
            series[key]={'source':source,'symbol':symbol,'date_basis':basis,'source_url':url,'fetched_at':datetime.now(UTC).isoformat(),'closes':rows}
            if key=='btc':series[key].update(license=CM_LICENSE,license_url='https://creativecommons.org/licenses/by-nc/4.0/',meaning='end_of_utc_day_reference_price')
        except (OSError,ValueError,TypeError,KeyError,OverflowError) as exc:errors[key]=type(exc).__name__
    return series,errors

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--noncommercial',action='store_true',help='Opt-in to CC-BY-NC-4.0 reference data for noncommercial research only');parser.add_argument('--output',type=Path,default=OUT);args=parser.parse_args()
    # Optional NC source writes only a separate local candidate, not tracked data.
    if args.noncommercial and args.output.resolve()==OUT.resolve():parser.error('Noncommercial research must use a separate --output file outside the tracked snapshot')
    series,errors=collect(datetime.now(UTC),noncommercial=args.noncommercial)
    print({k:(len(v['closes']),v['closes'][-1]['date']) for k,v in series.items()},errors)
    if not series:raise SystemExit('No verified closes; previous data retained')
    old=json.loads(args.output.read_text()) if args.output.exists() else {}
    saved=old.get('series',{}) if old.get('schema')=='public_daily_closes_v1' else {}
    saved={k:v for k,v in saved.items() if k=='oil' or (args.noncommercial and k=='btc' and v.get('source')=='Coin Metrics Community')}
    for k,v in series.items():
        if saved.get(k,{}).get('closes',[{'date':''}])[-1]['date']<=v['closes'][-1]['date']:saved[k]=v
    with tempfile.NamedTemporaryFile(mode='w',dir=args.output.parent,delete=False) as handle:
        name=handle.name;json.dump({'schema':'public_daily_closes_v1','series':saved,'errors':errors},handle,indent=2,allow_nan=False);handle.write('\n')
    try:os.replace(name,args.output)
    finally:Path(name).unlink(missing_ok=True)
if __name__=='__main__':main()
