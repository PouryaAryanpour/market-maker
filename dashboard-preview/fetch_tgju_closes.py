"""Refresh the isolated TGJU preview archive, retaining last good per source."""
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from fetch_iran_gold import fetch_series, parse_history, IRAN_TZ

OUT=Path(__file__).with_name('tgju-closes.json')
SYMBOLS={'gold18':('geram18',10,'toman_per_gram_18k'),'gold':('ons',1,'usd_per_ounce'),'silver':('silver',1,'usd_per_ounce')}
HISTORY='https://www.tgju.org/profile/{}/history'


class ArchiveTable(HTMLParser):
    """Read only the official archive tbody, never embedded charts or live quotes."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active=False; self.tables=0; self.rows=[]; self.row=None; self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='tbody' and dict(attrs).get('id')=='table-list':
            self.active=True;self.tables+=1
        if not self.active:return
        if tag=='tr':self.row=[]
        if tag=='td' and self.row is not None:self.cell=[]
    def handle_data(self,data):
        if self.active and self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if not self.active:return
        if tag=='td' and self.cell is not None:
            self.row.append(''.join(self.cell).strip());self.cell=None
        if tag=='tr' and self.row is not None:
            self.rows.append(self.row);self.row=None
        if tag=='tbody':self.active=False


def parse_archive_html(raw,symbol,*,before,divisor):
    """Fail closed if the source's archive table identity or column layout changes."""
    marker=f'https://api.tgju.org/v1/market/indicator/summary-table-data/{symbol}?'
    expected='data-target="profile-tour-step-17">پایانی'
    if marker not in raw or expected not in raw:
        raise ValueError('History identity/close header not verified')
    parser=ArchiveTable();parser.feed(raw)
    if parser.tables!=1 or not 1<=len(parser.rows)<=100 or any(len(row)!=8 for row in parser.rows):
        raise ValueError('Invalid archive table')
    # Existing parser rejects current/future days and contradictory duplicate days.
    closes=parse_history(parser.rows,before=before,divisor=divisor)
    if not closes:
        raise ValueError('Empty history')
    return closes


def fetch_html(symbol,*,before,divisor):
    req=Request(HISTORY.format(symbol),headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'})
    with urlopen(req,timeout=15) as result:
        raw=result.read(1500001)
    if len(raw)>1500000:raise ValueError('Archive HTML too large')
    return parse_archive_html(raw.decode('utf-8'),symbol,before=before,divisor=divisor)


def collect(now,fetch=fetch_series,html_fetch=fetch_html):
    before=now.astimezone(IRAN_TZ).date()
    series,errors={},{}
    for key,(symbol,divisor,unit) in SYMBOLS.items():
        try:
            rows=fetch(symbol,length=90,before=before,divisor=divisor)
            if not rows:raise ValueError('Empty history')
            method='archive_api';url=f'https://api.tgju.org/v1/market/indicator/summary-table-data/{symbol}'
        except (OSError,ValueError,TypeError,KeyError):
            try:
                rows=html_fetch(symbol,before=before,divisor=divisor)
                if not rows:raise ValueError('Empty archive')
                method='archive_html';url=HISTORY.format(symbol)
            except (OSError,ValueError,TypeError,KeyError) as exc:
                errors[key]=type(exc).__name__;continue
        series[key]={'symbol':symbol,'unit':unit,'fetched_at':datetime.now(timezone.utc).isoformat(),'source_method':method,'source_url':url,'closes':rows}
    return series,errors


def retain(previous,series):
    """Prefer a newer archive; retain older nonconflicting rows of the SAME symbol."""
    saved=dict(previous)
    for k,v in series.items():
        old=saved.get(k,{})
        if old.get('closes',[{'date':''}])[0]['date']>v['closes'][0]['date']:
            continue
        if old.get('symbol')==v['symbol'] and old.get('unit')==v['unit']:
            points={r['date']:r for r in old.get('closes',[])}
            # Source can revise a prior close; newest verified observation wins.
            points.update({r['date']:r for r in v['closes']})
            v={**v,'closes':[points[d] for d in sorted(points,reverse=True)[:90]]}
        saved[k]=v
    return saved


def main():
    series,errors=collect(datetime.now(timezone.utc))
    print({k:(len(v['closes']),v['closes'][0],v['source_method']) for k,v in series.items()},errors)
    if not series:
        raise SystemExit('No verified closes; previous data retained')
    old=json.loads(OUT.read_text()) if OUT.exists() else {}
    saved=retain(old.get('series',{}) if old.get('source')=='tgju_archive_close' else {},series)
    with tempfile.NamedTemporaryFile(mode='w',dir=OUT.parent,delete=False) as handle:
        name=handle.name
        json.dump({'source':'tgju_archive_close','date_basis':'Asia/Tehran','series':saved,'errors':errors},handle,indent=2,allow_nan=False)
        handle.write('\n')
    try: os.replace(name,OUT)
    finally: Path(name).unlink(missing_ok=True)

if __name__=='__main__':main()
