"""Fetch the latest official Treasury par yields. Run: python3 fetch_treasury_yields.py."""
import argparse
from datetime import date, datetime, timezone
import json
import math
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen
import xml.etree.ElementTree as ET

BASE = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
NS = {"m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata",
      "d": "http://schemas.microsoft.com/ado/2007/08/dataservices"}
FIELDS = {"3m": "BC_3MONTH", "2y": "BC_2YEAR", "5y": "BC_5YEAR", "10y": "BC_10YEAR"}
OUTPUT = Path(__file__).resolve().parent / "data" / "treasury_yields.json"
MAX_BYTES = 2_000_000


def fetch_month(day):
    url = f"{BASE}?data=daily_treasury_yield_curve&field_tdr_date_value_month={day:%Y%m}"
    with urlopen(url, timeout=12) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("Treasury response exceeded the size limit")
    return payload


def parse_month(payload, month, today):
    root = ET.fromstring(payload)
    if root.tag != "{http://www.w3.org/2005/Atom}feed":
        raise ValueError("Unexpected Treasury XML document")
    entries = root.findall("{http://www.w3.org/2005/Atom}entry")
    rows = {}
    for entry in entries:
        props = entry.find(".//m:properties", NS)
        if props is None:
            raise ValueError("Treasury XML entry has no properties")
        stamp = props.findtext("d:NEW_DATE", namespaces=NS) or ""
        day = datetime.fromisoformat(stamp).date()
        if day.strftime("%Y%m") != month.strftime("%Y%m") or day > today or day in rows:
            raise ValueError(f"Unexpected or duplicate Treasury date: {day}")
        rows[day] = props
    if not rows:
        return None
    day = max(rows)
    rates = {}
    for key, field in FIELDS.items():
        raw = rows[day].findtext(f"d:{field}", namespaces=NS)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"{day}: missing or invalid {key} yield") from None
        if not math.isfinite(value):
            raise ValueError(f"{day}: non-finite {key} yield")
        rates[key] = value
    return day, rates


def refresh(output, today, fetch=fetch_month):
    row = parse_month(fetch(today), today, today)
    if row is None:
        previous = date.fromordinal(today.replace(day=1).toordinal() - 1)
        row = parse_month(fetch(previous), previous, today)
    if row is None:
        raise ValueError("No official Treasury yield rows")
    day, rates = row
    result = {"source": "us_treasury_par_yield_curve", "as_of": day.isoformat(),
              "fetched_at": datetime.now(timezone.utc).isoformat(),
              "unit": "percent", "yields": rates}
    if output.exists():
        saved = json.loads(output.read_text(encoding="utf-8"))
        existing = date.fromisoformat(saved["as_of"])
        if day < existing:
            raise ValueError(f"Refusing to replace {existing} with older data from {day}")
        # A new check time alone is not a new curve. Keep the existing bytes.
        keys = ("source", "as_of", "unit", "yields")
        if all(saved.get(key) == result[key] for key in keys):
            return saved
    output.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent,
                                         delete=False) as handle:
            temp_name = handle.name
            json.dump(result, handle, indent=2, allow_nan=False)
            handle.write("\n")
        os.replace(temp_name, output)
    finally:
        if temp_name is not None:
            Path(temp_name).unlink(missing_ok=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    try:
        print(json.dumps(refresh(args.output, datetime.now(timezone.utc).date())))
    except (OSError, ValueError, ET.ParseError, KeyError) as exc:
        parser.exit(1, f"Treasury refresh failed; output was not updated: {exc}\n")


if __name__ == "__main__":
    main()
