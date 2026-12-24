"""Private, network-free import of manually observed Servatmandi daily closes.

Points are not a complete daily history. Never export to a checkout or Pages.
The receipt is the actual time the operator recorded the displayed chart.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, timezone
import json
import math
import os
from pathlib import Path
import tempfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = 'public_daily_closes_v1'
SOURCE = 'Servatmandi'
PAGE = 'https://servatmandi.com/TsetmcIndex/Chart/67130298613737946'
SYMBOL = '67130298613737946'
ZONE = ZoneInfo('Asia/Tehran')


def parse_points(raw, observed_at, now=None):
    now = now or datetime.now(timezone.utc)
    receipt = datetime.fromisoformat(observed_at.replace('Z', '+00:00'))
    if receipt.tzinfo is None or receipt > now:
        raise ValueError('receipt must be the actual, nonfuture zoned capture time')
    today = receipt.astimezone(ZONE).date()
    reader = csv.DictReader(raw.splitlines())
    if reader.fieldnames != ['date', 'close']:
        raise ValueError('expected date,close CSV with Gregorian ISO dates')
    points = {}
    for row in reader:
        if None in row or None in row.values() or len(points) >= 90:
            raise ValueError('invalid row or too many points')
        day = date.fromisoformat(row['date'])
        if day.isoformat() != row['date'] or day >= today or day.weekday() in (3, 4):
            raise ValueError('uncompleted or invalid trading date')
        value = float(row['close'])
        if not math.isfinite(value) or value <= 0 or day in points:
            raise ValueError('invalid close or duplicate date')
        points[day] = value
    if not points:
        raise ValueError('empty manual sample')
    return {'source': SOURCE, 'source_url': PAGE, 'symbol': SYMBOL,
            'meaning': 'tse_total_equal_weight_daily_index', 'unit': 'index_points',
            'date_basis': str(ZONE), 'scope': 'private_personal_research',
            'method': 'manual_public_chart_sample', 'fetched_at': receipt.isoformat(),
            'closes': [{'date': day.isoformat(), 'close': points[day]} for day in sorted(points)]}


def merge(snapshot, entry):
    if not isinstance(snapshot, dict) or snapshot.get('schema') != SCHEMA or not isinstance(snapshot.get('series'), dict):
        raise ValueError('invalid research snapshot')
    # Never erase or silently regress a previously captured sample.
    old = snapshot['series'].get('equal')
    if old is not None:
        if not isinstance(old, dict) or old.get('source') != SOURCE or old.get('scope') != 'private_personal_research' or old.get('symbol') != SYMBOL or old.get('method') != 'manual_public_chart_sample':
            raise ValueError('existing equal-weight snapshot has unexpected provenance')
        old_receipt = datetime.fromisoformat(old['fetched_at'])
        new_receipt = datetime.fromisoformat(entry['fetched_at'])
        if new_receipt < old_receipt or entry['closes'][-1]['date'] < old['closes'][-1]['date']:
            raise ValueError('regressive sample; prior snapshot untouched')
        old_rows = {r['date']: r['close'] for r in old['closes']}
        if any(r['date'] in old_rows and r['close'] != old_rows[r['date']] for r in entry['closes']):
            raise ValueError('conflicting overlapping observations; review manually')
        points = {**old_rows, **{r['date']: r['close'] for r in entry['closes']}}
        entry = {**entry, 'closes': [{'date': day, 'close': points[day]} for day in sorted(points)[-90:]]}
    return {**snapshot, 'series': {**snapshot['series'], 'equal': entry},
            'mode': 'research_only'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--personal', action='store_true', required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--observed-at', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--base', type=Path)
    args = parser.parse_args()
    dest = args.output.resolve()
    if dest.is_relative_to(ROOT) or args.input.resolve().is_relative_to(ROOT) or (args.base and args.base.resolve().is_relative_to(ROOT)):
        parser.error('manual sample, base and output must remain outside checkout')
    if args.input.resolve() == dest:
        parser.error('input and output must be separate')
    if args.input.stat().st_size > 16384:
        parser.error('sample too large')
    entry = parse_points(args.input.read_text(encoding='utf-8'), args.observed_at)
    base = args.base or (dest if dest.exists() else None)
    if args.base and dest.exists() and args.base.resolve() != dest:
        parser.error('existing output must be used as its own base')
    snapshot = json.loads(base.read_text()) if base else {'schema': SCHEMA, 'series': {}}
    result = merge(snapshot, entry)
    with tempfile.NamedTemporaryFile(mode='w', dir=dest.parent, delete=False, encoding='utf-8') as f:
        name = f.name
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')
    try:
        os.replace(name, dest)
    finally:
        Path(name).unlink(missing_ok=True)
    print(json.dumps({'source': SOURCE, 'points': len(entry['closes']), 'end': entry['closes'][-1]['date'], 'mode': 'private_manual_sample'}))


if __name__ == '__main__':
    main()
