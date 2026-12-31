"""Read-only audit for the options auditor and optional private shadow replays.

--report takes the bot-state options_performance_report.json (summary only).
--events takes a separate local JSON array of closed, one-standard-contract
long observations. See tests/test_v10_contracts.py for the complete input.
Require explicit cost assumptions, rights attestations from a trusted collector,
and actual quote times. Attestations are not independent proof of licensing.
Never publish identifiers, quotes, training labels or execution instructions.
"""
import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


def instant(s):
    if not isinstance(s, str) or 'T' not in s:
        raise ValueError
    dt = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError
    return dt.astimezone(timezone.utc)


def summary(report):
    if (report.get("schema_version") != 1 or report.get("path") != "options_performance_auditor"
            or report.get("decision_authority") is not False
            or report.get("independent_from_stock_radar") is not True):
        raise ValueError("unsupported auditor schema")
    stamp = instant(report["generated_at"])
    counts = {key: report["counts"][key] for key in
              ("tracked_total", "open", "closed", "expired_unobserved")}
    if (any(type(v) is not int or v < 0 for v in counts.values())
            or counts["tracked_total"] != counts["open"] + counts["closed"] + counts["expired_unobserved"]):
        raise ValueError("inconsistent ledger")
    return {"as_of": stamp.isoformat(), "counts": counts, "decision_authority": False,
            "qualified_closed": None if counts["closed"] else 0,
            "status": "requires_row_evidence" if counts["closed"] else "no_closed_sample"}


def amount(x):
    n = Decimal(str(x))
    if not n.is_finite() or n <= 0 or n > 1000000 or n.as_tuple().exponent < -8:
        raise ValueError
    return n


def replay(row, now):
    """Yield reason and simulated USD P&L. 5s and 10% are research filters."""
    if row["status"] != "closed" or row["standard_100"] is not True:
        return "unsupported", None
    if (row["feed"] != "opra" or row["research_permitted"] is not True
            or not isinstance(row["rights_ref"], str) or not row["rights_ref"].strip()):
        return "rights_or_feed", None
    if row["barrier_status"] not in ("time_exit", "target_first", "stop_first"):
        return "ambiguous_barriers", None
    a, b = row["entry"], row["exit"]
    occ = re.fullmatch(r"[A-Z]{1,6}([0-9]{6})[CP]([0-9]{8})", a["contract"])
    if not occ or not int(occ[2]) or a["contract"] != b["contract"]:
        return "contract", None
    start, end, cutoff = instant(a["at"]), instant(b["at"]), instant(row["last_trade_at"])
    expiry = datetime.strptime("20" + occ[1], "%Y%m%d").date()
    if not (start < end <= now and end < cutoff and cutoff.date() <= expiry):
        return "timing", None
    prices = []
    for leg, at in ((a, start), (b, end)):
        quoted = instant(leg["quoted_at"])
        if not 0 <= (at - quoted).total_seconds() <= 5 or (leg is b and quoted <= start):
            return "stale_or_future", None
        bid, ask = amount(leg["bid"]), amount(leg["ask"])
        if not bid < ask or (ask - bid) * 20 > (ask + bid):
            return "crossed_locked_or_wide", None
        if any(type(leg[k]) is not int or leg[k] < 1 for k in ("bid_size", "ask_size")):
            return "liquidity", None
        prices.append((bid, ask))
    slip = amount(row["slippage_per_share_per_side"])
    if slip >= prices[1][0]:
        return "slippage", None
    return "simulated", (prices[1][0] - prices[0][1] - 2 * slip) * 100 - amount(row["round_trip_fees_usd"])


def audit(rows, now):
    if not isinstance(rows, list) or now.tzinfo is None:
        raise ValueError("expected observations and aware audit time")
    ids = [row.get("signal_id") if isinstance(row, dict) else None for row in rows]
    ids = [i.strip() if isinstance(i, str) else "" for i in ids]
    seen, counts, net = Counter(ids), Counter(), Decimal(0)
    for i, row in zip(ids, rows):
        if not i or seen[i] != 1:
            counts["missing_or_duplicate_id"] += 1
            continue
        try:
            reason, pnl = replay(row, now)
        except (KeyError, TypeError, ValueError, OverflowError, InvalidOperation):
            reason, pnl = "invalid", None
        counts[reason] += 1
        if pnl is not None:
            net += pnl
    return {"observations": len(rows), "reasons": dict(counts),
            "simulated_net_usd": str(net) if counts["simulated"] else None,
            "decision_authority": False, "independence_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--events", type=Path)
    args = parser.parse_args()
    try:
        result = summary(json.loads(args.report.read_text(encoding="utf-8")))
        if args.events:
            rows = json.loads(args.events.read_text(encoding="utf-8"))
            result["separate_shadow_replay"] = audit(rows, datetime.now(timezone.utc))
    except (KeyError, ValueError, OSError, TypeError, AttributeError, OverflowError):
        parser.error("unreadable or inconsistent evidence")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
