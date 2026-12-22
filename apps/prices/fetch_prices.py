#!/usr/bin/env python3
"""Fetch Estonian day-ahead electricity prices from Elering and save them as CSV.

By default fetches tomorrow's prices (Estonian calendar day) into /tmp/prices.csv.
If HISTORY_SERVER_URI is set (or --history-server is given), the prices are also
POSTed as JSON to <uri>/api/prices?day=<day> (lab 5 history server).
Uses only the Python standard library.
"""
import argparse
import datetime as dt
import json
import os
import sys
import tempfile
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

API_URL = "https://dashboard.elering.ee/api/nps/price/csv"
JSON_API_URL = "https://dashboard.elering.ee/api/nps/price"
LOCAL_TZ = ZoneInfo("Europe/Tallinn")


def day_range_utc(day: dt.date) -> tuple[str, str]:
    """Return start and end of an Estonian calendar day as ISO UTC strings."""
    start = dt.datetime.combine(day, dt.time.min, tzinfo=LOCAL_TZ)
    end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time.min, tzinfo=LOCAL_TZ)
    end -= dt.timedelta(milliseconds=1)
    fmt = "%Y-%m-%dT%H:%M:%S.%f"
    to_utc = lambda t: t.astimezone(dt.timezone.utc).strftime(fmt)[:-3] + "Z"
    return to_utc(start), to_utc(end)


def fetch(day: dt.date, field: str, timeout: int) -> bytes:
    start, end = day_range_utc(day)
    query = urllib.parse.urlencode({"start": start, "end": end, "fields": field})
    with urllib.request.urlopen(f"{API_URL}?{query}", timeout=timeout) as resp:
        data = resp.read()
    if data.count(b"\n") < 2:
        raise RuntimeError(f"no price rows returned for {day}")
    return data


def fetch_records(day: dt.date, field: str, timeout: int) -> list[dict]:
    """Prices for one day as [{"estonian_time", "price", "timestamp"}, ...]."""
    start, end = day_range_utc(day)
    query = urllib.parse.urlencode({"start": start, "end": end})
    with urllib.request.urlopen(f"{JSON_API_URL}?{query}", timeout=timeout) as resp:
        payload = json.load(resp)
    rows = payload.get("data", {}).get(field) or []
    if not payload.get("success") or not rows:
        raise RuntimeError(f"no JSON price rows returned for {day}")
    return [
        {
            "estonian_time": dt.datetime.fromtimestamp(row["timestamp"], LOCAL_TZ).isoformat(),
            "price": row["price"],
            "timestamp": row["timestamp"],
        }
        for row in rows
    ]


def post_history(base_uri: str, day: dt.date, records: list[dict], timeout: int) -> int:
    """POST the records to the history server; returns the HTTP status."""
    url = f"{base_uri.rstrip('/')}/api/prices?{urllib.parse.urlencode({'day': day.isoformat()})}"
    req = urllib.request.Request(
        url,
        data=json.dumps(records).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status


def write_atomic(path: str, data: bytes) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".prices-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def main() -> int:
    tomorrow = dt.datetime.now(LOCAL_TZ).date() + dt.timedelta(days=1)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-o", "--output", default="/tmp/prices.csv")
    parser.add_argument("-d", "--date", type=dt.date.fromisoformat, default=tomorrow,
                        help="Estonian calendar day, YYYY-MM-DD (default: tomorrow)")
    parser.add_argument("-f", "--field", default="ee", help="price area (default: ee)")
    parser.add_argument("-t", "--timeout", type=int, default=30)
    parser.add_argument("--history-server", default=os.environ.get("HISTORY_SERVER_URI"),
                        help="history server base URI (default: $HISTORY_SERVER_URI)")
    args = parser.parse_args()

    try:
        data = fetch(args.date, args.field, args.timeout)
        write_atomic(args.output, data)
        rows = data.count(b"\n") - 1
        print(f"fetch_prices: saved {rows} rows for {args.date} to {args.output}")

        if args.history_server:
            records = fetch_records(args.date, args.field, args.timeout)
            status = post_history(args.history_server, args.date, records, args.timeout)
            print(f"fetch_prices: posted {len(records)} records for {args.date} "
                  f"to {args.history_server} (HTTP {status})")
    except Exception as exc:  # noqa: BLE001 - report any failure to cron log / job log
        print(f"fetch_prices: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
