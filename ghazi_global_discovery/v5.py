"""Historical prints and quote audit. Price location is not aggressor or dealer inventory."""
import argparse
import bisect
import datetime as dt
import json
import math
import re
from collections import Counter
from pathlib import Path

from .v4 import MAX_ROWS, read_json

CATALOG = Path(__file__).with_name("liquidity_sources_20261230.json")
EPOCH = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
ISO = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})\Z")


def ns(value):
    """Explicit epoch nanoseconds or timezone-qualified RFC3339; no float timestamp."""
    if type(value) is int and 0 <= value <= 2**63 - 1:
        return value
    match = ISO.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError("timestamp")
    base, fraction, zone = match.groups()
    delta = dt.datetime.fromisoformat(base + zone.replace("Z", "+00:00")) - EPOCH
    result = (delta.days * 86400 + delta.seconds) * 10**9 + int((fraction or "").ljust(9, "0"))
    if not 0 <= result <= 2**63 - 1:
        raise ValueError("timestamp range")
    return result


def positive(value):
    return type(value) in (int, float) and 0 < value <= 10**12 and math.isfinite(value)


def normalize(rows, start, end, kind):
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("invalid input rows")
    valid, issues, prev, seen, ambiguous = [], Counter(), None, set(), set()
    for row in rows:
        try:
            if not isinstance(row, dict):
                raise ValueError("row")
            t = ns(row.get("t"))
        except (ValueError, TypeError, OverflowError):
            issues["invalid_timestamp"] += 1
            continue
        if not start <= t < end:
            issues["outside_window"] += 1
            continue
        if prev is not None and t < prev:
            issues["out_of_order"] += 1
        prev = t
        if kind == "trade":
            p, size = row.get("p"), row.get("s")
            if not positive(p) or type(size) is not int or not 0 < size <= 10**9:
                issues["invalid_trade"] += 1
                continue
            # Without trade IDs identical prints might be distinct; report, never deduplicate volume.
            key = (t, p, size, str(row.get("x", "")), str(row.get("c", "")))
            if key in seen:
                issues["identical_print_unresolved"] += 1
            seen.add(key)
            valid.append((t, p, size))
        else:
            bid, ask = row.get("bid"), row.get("ask")
            bs, az = row.get("bid_size"), row.get("ask_size")
            if not positive(bid) or not positive(ask) or bid > ask or not positive(bs) or not positive(az):
                issues["invalid_quote"] += 1
                ambiguous.add(t)
                continue
            if t in seen:
                issues["same_timestamp_quote_unresolved"] += 1
                ambiguous.add(t)
            seen.add(t)
            valid.append((t, bid, ask))
    valid.sort(key=lambda item: item[0])
    if kind == "quote":
        # A duplicate or invalid update at t blocks prior quote carry-forward as well.
        valid = [row for row in valid if row[0] not in ambiguous]
        valid.extend((t, None, None) for t in ambiguous)
        valid.sort(key=lambda item: item[0])
    return valid, issues


def audit(payload):
    if not isinstance(payload, dict):
        raise ValueError("object required")
    symbol = payload.get("symbol")
    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Z0-9.:-]{1,32}", symbol):
        raise ValueError("symbol")
    start, end = ns(payload["start"]), ns(payload["end"])
    age_ms = payload.get("max_quote_age_ms", 1000)
    if not 0 < end - start <= 86400 * 10**9 or type(age_ms) is not int or not 1 <= age_ms <= 10000:
        raise ValueError("invalid bounded window")
    trade_rows, quote_rows = payload.get("trades", []), payload.get("quotes", [])
    trades, trade_issues = normalize(trade_rows, start, end, "trade")
    quotes, quote_issues = normalize(quote_rows, start, end, "quote")
    ts = [q[0] for q in quotes]
    location = Counter()
    for t, p, _ in trades:
        insertion = bisect.bisect_left(ts, t)
        if insertion < len(ts) and ts[insertion] == t:
            location["no_usable_prior_quote"] += 1
            continue  # Simultaneous update has unknown ordering; do not fall back.
        i = insertion - 1
        if i < 0 or t - quotes[i][0] > age_ms * 10**6 or quotes[i][1] is None:
            location["no_usable_prior_quote"] += 1
            continue
        _, bid, ask = quotes[i]
        if bid == ask:
            location["locked_quote"] += 1
        elif p >= ask:
            location["at_or_above_ask"] += 1
        elif p <= bid:
            location["at_or_below_bid"] += 1
        else:
            location["inside_spread"] += 1
    return {"symbol": symbol, "received_trades": len(trade_rows), "valid_trades": len(trades),
            "received_quotes": len(quote_rows), "valid_quotes": sum(q[1] is not None for q in quotes),
            "trade_issues": dict(trade_issues), "quote_issues": dict(quote_issues),
            "price_location_counts": dict(location), "max_quote_age_ms": age_ms,
            "pagination_complete_claimed": payload.get("pagination_complete") is True,
            "pagination_independently_verified": False,
            "trade_conditions_reconciled": False, "buyer_seller_initiation_verified": False,
            "institutional_flow_verified": False, "dealer_gamma_verified": False,
            "gamma_flip": None, "open_interest_verified": False,
            "rights_verified": False, "execution_grade": False, "research_only": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", help="Authorized local JSON prints/quotes; aggregate QC only")
    args = parser.parse_args()
    try:
        result = audit(read_json(args.audit)) if args.audit else read_json(CATALOG)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        parser.error("invalid local audit input")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
