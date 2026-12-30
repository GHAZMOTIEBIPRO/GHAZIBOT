"""Chronological multi-asset research tournament; no order or alert integration."""
import argparse
import datetime as dt
import json
import math
import sqlite3
from pathlib import Path

from .v4 import read_json
from .v6 import connect, sessions

RULES = ("momentum", "reversal", "breakout", "volume_momentum")
COSTS = (0, 5, 10, 20)
TRAIN_DAYS = 5
TEST_DAYS = 2
MIN_TRAIN_ACTIVE = 20
MIN_TEST_DAYS = 10
PILOT = Path(__file__).with_name("walk_forward_pilot_20261230.json")


def sign(value):
    return int(value > 0) - int(value < 0)


def opportunities(groups, width):
    """Use four completed contiguous bars; proxy outcome is the fifth bar."""
    if width not in (5, 15):
        raise ValueError("supported widths: 5, 15")
    step = dt.timedelta(minutes=width)
    output = {}
    for day, kind, bars in groups:
        if day in output or kind != "stock":
            raise ValueError("unique stock sessions required")
        rows = []
        for i in range(4, len(bars)):
            chunk = bars[i-4:i+1]
            if any(b[0] - a[0] != step for a, b in zip(chunk, chunk[1:])):
                continue
            past, current, future = chunk[:3], chunk[3], chunk[4]
            momentum = sign(current[4] - past[-1][4])
            high, low = max(x[2] for x in past), min(x[3] for x in past)
            breakout = 1 if current[4] > high else -1 if current[4] < low else 0
            average_volume = sum(x[5] for x in past) / 3
            volume_signal = momentum if average_volume > 0 and current[5] >= 1.5 * average_volume else 0
            change = future[4] / future[1] - 1
            if math.isfinite(change):
                rows.append(({"momentum": momentum, "reversal": -momentum,
                              "breakout": breakout, "volume_momentum": volume_signal,
                              "always_long": 1, "flat": 0}, change * 10000))
        output[day] = rows
    return output


def stats(predictions, cost):
    """Equal opportunity weighting; flat has zero contribution. Not portfolio P&L."""
    total = len(predictions)
    active = [(p, y) for p, y in predictions if p]
    correct = sum(p * y > 0 for p, y in active)
    net = sum(p * y - cost for p, y in active)
    return {"opportunities": total, "active": len(active), "correct": correct,
            "directional_accuracy": correct / len(active) if active else None,
            "net_proxy_bps_per_opportunity": net / total if total else None,
            "net_proxy_bps_per_active": net / len(active) if active else None}


def predictions(rows, rule):
    return [(signals[rule], change) for signals, change in rows]


def tournament(groups, width, cost=10):
    """Rolling five-session training, next two sessions test; no reuse as test."""
    if type(cost) not in (int, float) or not math.isfinite(cost) or not 0 <= cost <= 1000:
        raise ValueError("invalid cost")
    days = opportunities(groups, width)
    keys = sorted(days)
    if len(keys) < TRAIN_DAYS + TEST_DAYS:
        return {"status": "insufficient_sessions", "test_days": 0, "execution_grade": False}
    selected, diagnostic = [], {r: [] for r in (*RULES, "always_long", "flat")}
    folds, used_test_days = [], set()
    for i in range(TRAIN_DAYS, len(keys) - TEST_DAYS + 1, TEST_DAYS):
        train_days = keys[i-TRAIN_DAYS:i]
        test_days = keys[i:i+TEST_DAYS]
        train = [row for day in train_days for row in days[day]]
        test = [row for day in test_days for row in days[day]]
        if not train or not test:
            continue
        scores = {r: stats(predictions(train, r), cost) for r in RULES}
        eligible = [r for r in RULES if scores[r]["active"] >= MIN_TRAIN_ACTIVE
                    and scores[r]["net_proxy_bps_per_opportunity"] > 0]
        chosen = max(eligible, key=lambda r: (scores[r]["net_proxy_bps_per_opportunity"], r)) if eligible else "flat"
        holdout = predictions(test, chosen)
        selected.extend(holdout)
        for rule in diagnostic:
            diagnostic[rule].extend(predictions(test, rule))
        used_test_days.update(day for day in test_days if days[day])
        folds.append({"training_days": train_days, "test_days": test_days,
                      "selected_rule": chosen, "training_opportunities": len(train),
                      "holdout": stats(holdout, cost)})
    primary = stats(selected, cost)
    comparisons = {rule: stats(rows, cost) for rule, rows in diagnostic.items()}
    sensitivity = {str(c): stats(selected, c) for c in COSTS}
    # No promotion: even a promising pilot is not independently validated.
    return {"status": "pilot_only" if folds else "insufficient_opportunities",
            "test_days": len(used_test_days), "meets_pilot_day_target": len(used_test_days) >= MIN_TEST_DAYS,
            "folds": folds, "selected_policy": primary,
            "fixed_rule_diagnostics_not_for_selection": comparisons,
            "cost_sensitivity_same_predictions": sensitivity,
            "fixed_rule_cost_sensitivity_not_for_selection": {
                rule: {str(c): stats(rows, c) for c in COSTS} for rule, rows in diagnostic.items()},
            "cost_bps_assumed": cost, "research_only": True,
            "execution_grade": False, "empirically_validated": False,
            "profitability_validated": False, "promotion_allowed": False}


def run_archive(conn, source, feed, symbols, cost=10):
    if not 1 <= len(symbols) <= 20 or len(set(symbols)) != len(symbols):
        raise ValueError("unique symbols required")
    results = {}
    for symbol in symbols:
        results[symbol] = {str(width): tournament(sessions(conn, source, feed, symbol, width), width, cost)
                           for width in (5, 15)}
    return {"source": source, "feed": feed, "results": results,
            "rights_verified": False, "execution_grade": False, "promotion_allowed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true", help="Read saved pilot QC without network")
    parser.add_argument("--db", help="Private V6 archive")
    parser.add_argument("--source")
    parser.add_argument("--feed")
    parser.add_argument("--symbol", action="append")
    parser.add_argument("--cost-bps", type=float, default=10)
    args = parser.parse_args()
    if args.pilot:
        if args.db or args.source or args.feed or args.symbol:
            parser.error("pilot is a saved offline report")
        result = read_json(PILOT)
    else:
        if not all((args.db, args.source, args.feed, args.symbol)):
            parser.error("private archive/source/feed/symbol or --pilot required")
        try:
            with connect(args.db) as conn:
                result = run_archive(conn, args.source, args.feed, args.symbol, args.cost_bps)
        except (OSError, ValueError, TypeError, KeyError, OverflowError, sqlite3.Error):
            parser.error("invalid input or archive")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
