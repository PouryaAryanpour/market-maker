"""Read exact closing-minute candles for the four calendar-return endpoints.
Independent of trading signals; run from any directory. No orders or keys.
"""
import json
import math
import os
import tempfile
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen

IRAN = timezone(timedelta(hours=3, minutes=30))
URL = 'https://api.wallex.ir/v1/udf/history?symbol=USDTTMN&resolution=1'
OUTPUT = Path(__file__).with_name('wallex-closes.json')


def minute_start(day):
    return int(datetime.combine(day + timedelta(days=1), time(), IRAN).timestamp()) - 60


def parse_close(data, start):
    if not isinstance(data, dict):
        raise ValueError('Invalid response')
    if data.get('s') == 'no_data':
        return None
    t, c = data.get('t'), data.get('c')
    if data.get('s') != 'ok' or not isinstance(t, list) or not isinstance(c, list) or len(t) != len(c):
        raise ValueError('Invalid candles')
    matches = []
    for stamp, value in zip(t, c):
        if type(stamp) is not int:
            raise ValueError('Invalid candle timestamp')
        if stamp == start:
            if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                raise ValueError('Invalid close')
            v = float(value)
            if not math.isfinite(v) or v <= 0:
                raise ValueError('Invalid close')
            matches.append(v)
    if len(set(matches)) > 1:
        raise ValueError('Conflicting candles')
    return matches[0] if matches else None


def get_close(day):
    start = minute_start(day)
    with urlopen(f'{URL}&from={start}&to={start+59}', timeout=12) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError('Oversized response')
    return parse_close(json.loads(raw), start)


def collect(now, fetch=get_close):
    end = now.astimezone(IRAN).date() - timedelta(days=1)
    rows, errors = [], []
    for offset in (0, 1, 7, 30):
        day = end - timedelta(days=offset)
        try:
            value = fetch(day)
            if value is not None:
                rows.append({'date': day.isoformat(), 'close': value})
            else:
                errors.append({'date': day.isoformat(), 'reason': 'no_exact_closing_minute'})
        except (OSError, ValueError, TypeError, OverflowError) as exc:
            errors.append({'date': day.isoformat(), 'reason': type(exc).__name__})
    return {'source': 'wallex_udf_closing_minute', 'symbol': 'USDTTMN', 'unit': 'toman_per_usdt',
            'date_basis': 'Asia/Tehran', 'requested_end': end.isoformat(), 'closes': rows, 'errors': errors,
            'fetched_at': datetime.now(timezone.utc).isoformat()}


def main():
    result = collect(datetime.now(timezone.utc))
    print(json.dumps(result, indent=2, allow_nan=False))
    if not result['closes'] or result['closes'][0]['date'] != result['requested_end']:
        raise SystemExit('No verified endpoint close; previous snapshot retained')
    with tempfile.NamedTemporaryFile(mode='w', dir=OUTPUT.parent, delete=False) as handle:
        name = handle.name
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write('\n')
    try:
        os.replace(name, OUTPUT)
    finally:
        Path(name).unlink(missing_ok=True)


if __name__ == '__main__':
    main()
