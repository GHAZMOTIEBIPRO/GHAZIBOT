"""Private historical bars. No quotes, orders, fill assumptions or publication."""
from __future__ import annotations

import csv
import io
import math
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UTC = timezone.utc
STEP = timedelta(minutes=5)
OPTION = re.compile(r"(SPY|QQQ)([0-9]{6})[CP][0-9]{8}")


def window(day):
    start = datetime.combine(day, time(9, 30), NY).astimezone(UTC)
    # Common equity window only. Exclude the extra 15 minutes on eligible options.
    # A window is a filter, not a claim that the exchange opened that day.
    short = ((day.month, day.day) in {(7, 3), (12, 24)}
             or (day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29))
    return start, start + (42 if short else 78) * STEP


def parse_rows(rows, day):
    """Reject corrupt series, retain genuine gaps. Short days never count as 78 bars."""
    start, end = window(day)
    result = {}
    if not isinstance(rows, list):
        return {}
    try:
        for row in rows:
            stamp = datetime.fromisoformat(row["t"].replace("Z", "+00:00"))
            if stamp.tzinfo is None or not start <= stamp < end or (stamp-start) % STEP:
                return {}
            stamp = stamp.astimezone(UTC)
            values = [row[k] for k in "ohlcv"]
            if any(type(x) not in (float, int) or not math.isfinite(x) or x <= 0 for x in values):
                return {}
            o, h, low, c, _ = values
            if stamp in result or low > min(o, c) or h < max(o, c):
                return {}
            result[stamp] = values
    except (AttributeError, TypeError, KeyError, ValueError, OverflowError):
        return {}
    return dict(sorted(result.items()))


def fifteen(bars):
    out = {}
    for stamp in bars:
        if stamp.minute % 15:
            continue
        group = [bars.get(stamp + n * STEP) for n in range(3)]
        if all(group):
            out[stamp] = [group[0][0], max(x[1] for x in group), min(x[2] for x in group),
                          group[-1][3], sum(x[4] for x in group)]
    return out


def massive_csv(raw, day):
    """Optional local Basic export for a single symbol/day. Ignore extended hours."""
    if not isinstance(raw, str) or len(raw) > 150000:
        return {}
    start, end = window(day)
    rows = []
    try:
        for item in csv.DictReader(io.StringIO(raw), strict=True):
            stamp = datetime.fromtimestamp(int(item["t"]) / 1000, UTC)
            if start <= stamp < end:
                rows.append(dict(t=stamp.isoformat(), **{k: float(item[k]) for k in "ohlcv"}))
    except (KeyError, TypeError, ValueError, OverflowError, OSError, csv.Error):
        return {}
    return parse_rows(rows, day)


def compare_closes(first, second):
    common = first.keys() & second.keys()
    return {"matched_times": len(common),
            "equal_closes": sum(first[t][3] == second[t][3] for t in common),
            "independence_proven": False, "execution_eligible": False}


def history(symbol, day, *, now, key, secret, authorized, client):
    if __package__:
        from .alpaca_delayed_research import BASE, MAX_RESPONSE_BYTES
    else:
        from alpaca_delayed_research import BASE, MAX_RESPONSE_BYTES
    import requests

    if (authorized is not True or not key or not secret or now.tzinfo is None
            or type(day) is not date or day.weekday() >= 5 or not isinstance(symbol, str)):
        return {}
    start, end = window(day)
    if end + timedelta(minutes=16) > now:
        return {}
    params = {"timeframe": "5Min", "start": start.isoformat(), "end": (end-timedelta(seconds=1)).isoformat(),
              "limit": 100, "sort": "asc", "symbols": symbol}
    if symbol in ("SPY", "QQQ"):
        route = "/v2/stocks/bars"
        params.update(feed="sip", adjustment="raw")
    else:
        match = OPTION.fullmatch(symbol)
        if not match or match[2] != day.strftime("%y%m%d") or int(symbol[-8:]) == 0:
            return {}
        route = "/v1beta1/options/bars"
    try:
        response = client.get(BASE + route, params=params, allow_redirects=False, timeout=8,
                              headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        if response.status_code != 200 or len(response.content) > MAX_RESPONSE_BYTES:
            return {}
        body = response.json()
        if (not isinstance(body, dict) or body.get("next_page_token")
                or not isinstance(body.get("bars"), dict)):
            return {}
        return parse_rows(body["bars"].get(symbol), day)
    except (requests.RequestException, TypeError, ValueError, OverflowError):
        return {}


def coverage(day, **kwargs):
    """At most four requests. Opening nearest integer strikes are data probes, never signals."""
    report = {"day": day.isoformat(), "execution_eligible": False, "redistribution": False}
    for symbol, right in (("SPY", "C"), ("QQQ", "P")):
        bars = history(symbol, day, **kwargs)
        report[symbol] = [len(bars), len(fifteen(bars))]
        opening = bars.get(window(day)[0])
        if not opening:
            continue
        strike = math.floor(opening[0] + 0.5) * 1000
        contract = f"{symbol}{day:%y%m%d}{right}{strike:08d}"
        options = history(contract, day, **kwargs)
        report[symbol + "_0dte"] = [len(options), len(fifteen(options))]
    return report
