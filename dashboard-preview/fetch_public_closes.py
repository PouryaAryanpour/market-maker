"""Independent daily archives: Coinbase BTC/USD and EIA WTI spot directly.
Source-specific dates, no mixing with the existing signal model.
"""
import csv
import io
import json
import math
import os
import tempfile
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

OUT = Path(__file__).with_name('public-closes.json')
UTC = timezone.utc


def fetch(url):
    with urlopen(Request(url, headers={'User-Agent':'Market-Maker-dashboard-preview/1.0'}), timeout=15) as result:
        raw = result.read(524289)
    if len(raw) > 524288:
        raise ValueError('Response too large')
    return raw.decode('utf-8')


def normalize(rows, before):
    valid = {}
    for day, close in rows:
        if day >= before:
            continue
        if isinstance(close, bool) or not math.isfinite(close) or close <= 0:
            raise ValueError('Invalid close')
        if day in valid and valid[day] != close:
            raise ValueError('Conflicting date')
        valid[day] = close
    if not valid:
        raise ValueError('Empty history')
    return [{'date': d.isoformat(), 'close': valid[d]} for d in sorted(valid)[-90:]]


def coinbase(data, before):
    if not isinstance(data, list):
        raise ValueError('Expected candles')
    rows = []
    for bar in data:
        if not isinstance(bar, list) or len(bar) < 5 or type(bar[0]) is not int or bar[0] % 86400:
            raise ValueError('Invalid daily candle')
        if type(bar[4]) not in (int,float):
            raise ValueError('Invalid price')
        rows.append((datetime.fromtimestamp(bar[0], UTC).date(), bar[4]))
    return normalize(rows, before)


def fred(raw, before):
    reader = csv.DictReader(io.StringIO(raw))
    if not reader.fieldnames or 'DCOILWTICO' not in reader.fieldnames:
        raise ValueError('Invalid EIA WTI CSV')
    daykey = 'observation_date' if 'observation_date' in reader.fieldnames else 'DATE'
    if daykey not in reader.fieldnames:
        raise ValueError('No date column')
    rows = []
    for row in reader:
        val = row['DCOILWTICO']
        if val in ('.',''):
            continue
        rows.append((date.fromisoformat(row[daykey]),float(val)))
    return normalize(rows,before)


EIA_URL='https://www.eia.gov/petroleum/prices/data/12_series/D/history/PET_PRI_SPT_S1_D/RWTC.json'

def eia_json(raw,before):
    obj=json.loads(raw)
    series=obj.get('series') if isinstance(obj,dict) else None
    if not isinstance(series,dict) or series.get('name')!='Daily Cushing, OK WTI Spot Price FOB (Dollars per Barrel)' or series.get('f')!='D':
        raise ValueError('Wrong EIA series')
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


def collect(now, get=fetch):
    today=now.date(); start=today-timedelta(days=90)
    ny=now.astimezone(ZoneInfo('America/New_York')).date()
    urls={
        'btc':('Coinbase Exchange','BTC-USD','UTC', 'https://api.exchange.coinbase.com/products/BTC-USD/candles?'+urlencode({'granularity':86400,'start':start.isoformat()+'T00:00:00Z','end':today.isoformat()+'T00:00:00Z'}),lambda raw:coinbase(json.loads(raw),today)),
        'oil':('EIA','RWTC','America/New_York',EIA_URL,lambda raw:eia_json(raw,ny)),
    }
    series,errors={},{}
    for key,(source,symbol,basis,url,parse) in urls.items():
        try:
            rows=parse(get(url))
            series[key]={'source':source,'symbol':symbol,'date_basis':basis,'source_url':url,'fetched_at':datetime.now(UTC).isoformat(),'closes':rows}
        except (OSError,ValueError,TypeError,KeyError,OverflowError) as exc:
            errors[key]=type(exc).__name__
    return series,errors


def main():
    series, errors = collect(datetime.now(UTC))
    print({k:(len(v['closes']),v['closes'][-1]) for k,v in series.items()}, errors)
    if not series:
        raise SystemExit('No verified closes; previous data retained')
    old=json.loads(OUT.read_text()) if OUT.exists() else {}
    saved=old.get('series',{}) if old.get('schema')=='public_daily_closes_v1' else {}
    for k,v in series.items():
        if saved.get(k,{}).get('closes',[{'date':''}])[-1]['date']<=v['closes'][-1]['date']:
            saved[k]=v
    with tempfile.NamedTemporaryFile(mode='w',dir=OUT.parent,delete=False) as handle:
        name=handle.name
        json.dump({'schema':'public_daily_closes_v1','series':saved,'errors':errors},handle,indent=2,allow_nan=False)
        handle.write('\n')
    try: os.replace(name,OUT)
    finally: Path(name).unlink(missing_ok=True)

if __name__=='__main__': main()
