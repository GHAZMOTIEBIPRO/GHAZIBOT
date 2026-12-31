"""Offline historical market-data quality audit. Never authorizes trading or redistribution."""
import argparse
import datetime as dt
import json
import math
from collections import Counter
from pathlib import Path
import re

MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 20000
FIELDS = ("o", "h", "l", "c", "v")
CATALOG = Path(__file__).with_name("market_sources_20261230.json")


def timestamp(value):
    if type(value) is int:  # Massive milliseconds since epoch
        return dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc)
    if not isinstance(value, str):
        raise ValueError("missing timestamp")
    out = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if out.tzinfo is None:
        raise ValueError("timezone required")
    return out.astimezone(dt.timezone.utc)


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def audit_bars(rows, start, end):
    """Audit 1-minute bars over inclusive UTC bounds; no interpolation."""
    start, end = timestamp(start), timestamp(end)
    minutes = (end - start).total_seconds() / 60
    if (start.second or start.microsecond or end.second or end.microsecond
            or not 0 <= minutes < MAX_ROWS or not isinstance(rows, list)
            or len(rows) > MAX_ROWS):
        raise ValueError("invalid bounded minute range")
    valid, seen, issues = {}, set(), Counter()
    previous = None
    for row in rows:
        try:
            if not isinstance(row, dict):
                raise ValueError("row")
            when = timestamp(row.get("t"))
        except (ValueError, TypeError, OverflowError, OSError):
            issues["invalid_timestamp"] += 1
            continue
        if when.second or when.microsecond or not start <= when <= end:
            issues["out_of_window_or_unaligned"] += 1
            continue
        if previous is not None and when < previous:
            issues["out_of_order"] += 1
        previous = when
        if when in seen:
            issues["duplicate_timestamp"] += 1
            valid.pop(when, None)
            continue
        seen.add(when)
        if not all(number(row.get(k)) for k in FIELDS):
            issues["invalid_numbers"] += 1
            continue
        o, h, low, c, v = (row[k] for k in FIELDS)
        if min(o, h, low, c) <= 0 or v < 0 or not low <= min(o, c) <= max(o, c) <= h:
            issues["invalid_ohlcv"] += 1
            continue
        valid[when] = {k: row[k] for k in FIELDS}
    expected = int(minutes) + 1
    summary = {"received": len(rows), "valid": len(valid), "expected_minutes": expected,
               "missing_minutes": expected - len(valid), "issues": dict(issues),
               "complete_window": len(valid) == expected and not issues,
               "complete_5m_windows": complete_windows(valid, start, end, 5),
               "complete_15m_windows": complete_windows(valid, start, end, 15),
               "execution_grade": False}
    return summary, valid


def complete_windows(rows, start, end, width):
    """Count only clock-aligned, fully observed windows inside requested range."""
    keys = set(rows)
    count = 0
    for when in keys:
        if when.minute % width == 0 and when + dt.timedelta(minutes=width - 1) <= end:
            if when >= start and all(when + dt.timedelta(minutes=i) in keys for i in range(width)):
                count += 1
    return count


def compare(first, second):
    common = set(first) & set(second)
    matched = sum(all(math.isclose(first[t][k], second[t][k], rel_tol=0,
                                  abs_tol=1e-8 if k != "v" else 0)
                      for k in FIELDS) for t in common)
    return {"overlap_minutes": len(common), "matching_ohlcv_minutes": matched,
            "mismatch_minutes": len(common) - matched,
            "only_first": len(set(first) - set(second)),
            "only_second": len(set(second) - set(first)),
            "independent_source_confirmation": False,
            "execution_grade": False}


def audit(payload):
    if not isinstance(payload, dict):
        raise ValueError("expected object")
    symbol = payload.get("symbol")
    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Z0-9.:-]{1,32}", symbol):
        raise ValueError("invalid symbol")
    start, end = payload["start"], payload["end"]
    series = payload.get("series")
    if not isinstance(series, dict) or not 1 <= len(series) <= 2:
        raise ValueError("one or two named series required")
    reports, normalized = {}, []
    for source, rows in series.items():
        if not isinstance(source, str) or not re.fullmatch(r"[a-z0-9_-]{1,40}", source):
            raise ValueError("invalid source label")
        report, valid = audit_bars(rows, start, end)
        reports[source] = report
        normalized.append(valid)
    return {"symbol": symbol, "start": start, "end": end, "series": reports,
            "comparison": compare(*normalized) if len(normalized) == 2 else None,
            "research_only": True, "execution_grade": False,
            "rights_verified": False, "quote_quality_verified": False}


def read_json(path):
    with Path(path).open("rb") as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds size limit")
    return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", help="Local JSON of minute bars; aggregate output only")
    args = parser.parse_args()
    try:
        report = audit(read_json(args.audit)) if args.audit else read_json(CATALOG)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        parser.error("invalid local audit input")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
