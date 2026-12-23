"""Refresh the isolated TGJU preview archive, retaining last good per source."""
import json
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from fetch_iran_gold import fetch_series, IRAN_TZ

OUT=Path(__file__).with_name('tgju-closes.json')
SYMBOLS={'gold18':('geram18',10,'toman_per_gram_18k'),'gold':('ons',1,'usd_per_ounce'),'silver':('silver',1,'usd_per_ounce')}


def collect(now,fetch=fetch_series):
    before=now.astimezone(IRAN_TZ).date()
    series,errors={},{}
    for key,(symbol,divisor,unit) in SYMBOLS.items():
        try:
            rows=fetch(symbol,length=90,before=before,divisor=divisor)
            if not rows:
                raise ValueError('Empty history')
            series[key]={'symbol':symbol,'unit':unit,'fetched_at':datetime.now(timezone.utc).isoformat(),'closes':rows}
        except (OSError,ValueError,TypeError,KeyError) as exc:
            errors[key]=type(exc).__name__
    return series,errors


def main():
    series,errors=collect(datetime.now(timezone.utc))
    print({k:(len(v['closes']),v['closes'][0]) for k,v in series.items()},errors)
    if not series:
        raise SystemExit('No verified closes; previous data retained')
    old=json.loads(OUT.read_text()) if OUT.exists() else {}
    saved=old.get('series',{}) if old.get('source')=='tgju_archive_close' else {}
    for key,v in series.items():
        if saved.get(key,{}).get('closes',[{'date':''}])[0]['date']<=v['closes'][0]['date']:
            saved[key]=v
    with tempfile.NamedTemporaryFile(mode='w',dir=OUT.parent,delete=False) as handle:
        name=handle.name
        json.dump({'source':'tgju_archive_close','date_basis':'Asia/Tehran','series':saved,'errors':errors},handle,indent=2,allow_nan=False)
        handle.write('\n')
    try: os.replace(name,OUT)
    finally: Path(name).unlink(missing_ok=True)

if __name__=='__main__':main()
