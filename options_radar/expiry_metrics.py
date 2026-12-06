"""Two descriptive single-expiry metrics, each behind its own quality gate (research only, owner-private path).

Max Pain: the settlement price, among the listed strikes, at which listed options of ONE root/expiry would pay
their holders the least (sum over open interest x official contract size x intrinsic value). It describes open
interest as of its own date; it is not a target, a magnet or a probability.

Expected move: the market's implied size of the move to expiry, read from the at-the-money straddle mid
(call mid + put mid at the listed strike nearest the reference), with both legs two-sided and fresh. It is a
size, not a direction and not a probability; indicative quotes are not execution prices.

Neither metric assumes the dealers' actual side. A gate failure returns a reason and no number.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Any

MIN_STRIKES = 5  # strikes carrying open interest; fewer is not a distribution
MAX_STRADDLE_SPREAD = 0.25  # each leg, relative to its mid
MAX_QUOTE_AGE_S = 120.0


def _finite(value: Any) -> float | None:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def max_pain(rows: list[dict[str, Any]], *, root: str, expiry: str, expected_oi_date: str) -> dict[str, Any]:
    """Minimum total intrinsic payout over the listed strikes; ties are reported as a range, never averaged."""
    base = {"metric": "MAX_PAIN", "status": "INSUFFICIENT_EVIDENCE", "max_pain": None, "root": root,
            "expiry": expiry, "open_interest_date": expected_oi_date}
    mine = [r for r in rows if r.get("root") == root and str(r.get("expiry")) == expiry]
    if len(mine) != len(rows):
        return {**base, "reason": "MIXED_ROOT_OR_EXPIRY"}
    legs: list[tuple[str, float, float]] = []
    sizes = set()
    for r in mine:
        oi, strike, size = _finite(r.get("open_interest")), _finite(r.get("strike")), _finite(r.get("contract_size"))
        if oi is None or strike is None or oi < 0 or strike <= 0:
            return {**base, "reason": "MISSING_OR_INVALID_OPEN_INTEREST"}
        if r.get("open_interest_date") != expected_oi_date:
            return {**base, "reason": "OPEN_INTEREST_DATE_MISMATCH"}
        if size is None or size <= 0:
            return {**base, "reason": "UNKNOWN_CONTRACT_SIZE"}
        if r.get("type") not in ("CALL", "PUT"):
            return {**base, "reason": "UNKNOWN_TYPE"}
        sizes.add(size)
        legs.append((r["type"], strike, oi * size))
    if len(sizes) > 1:
        return {**base, "reason": "MIXED_CONTRACT_SIZE"}
    calls = [(k, w) for t, k, w in legs if t == "CALL" and w > 0]
    puts = [(k, w) for t, k, w in legs if t == "PUT" and w > 0]
    if not calls or not puts:
        return {**base, "reason": "ONE_SIDED_OPEN_INTEREST"}
    with_oi = sorted({k for k, _ in calls} | {k for k, _ in puts})
    if len(with_oi) < MIN_STRIKES:
        return {**base, "reason": "TOO_FEW_STRIKES"}
    strikes = sorted({k for _, k, _ in legs})
    pay = {s: sum(w * max(s - k, 0.0) for k, w in calls) + sum(w * max(k - s, 0.0) for k, w in puts)
           for s in strikes}
    low = min(pay.values())
    at_min = [s for s in strikes if math.isclose(pay[s], low, rel_tol=1e-12, abs_tol=1e-9)]
    return {**base, "status": "OK", "max_pain": at_min[0] if len(at_min) == 1 else None,
            "range": [at_min[0], at_min[-1]], "tie": len(at_min) > 1, "strikes_evaluated": len(strikes),
            "strikes_with_oi": len(with_oi), "candidate_set": "listed strikes",
            "payout_at_min_usd": round(low, 2)}


def _leg(r: dict[str, Any], now: datetime, max_age_s: float) -> tuple[float, float, float] | None:
    """(mid, relative spread, age seconds) for a two-sided, fresh quote; None otherwise."""
    bid, ask = _finite(r.get("bid")), _finite(r.get("ask"))
    try:
        stamp = datetime.fromisoformat(str(r.get("quote_time")).replace("Z", "+00:00"))
    except ValueError:
        return None
    if bid is None or ask is None or not 0 < bid <= ask or stamp.tzinfo is None:
        return None
    age = (now - stamp).total_seconds()
    if not 0 <= age <= max_age_s:
        return None
    mid = (bid + ask) / 2
    return mid, (ask - bid) / mid, age


def expected_move(rows: list[dict[str, Any]], *, root: str, expiry: str, reference: float, now: datetime,
                  reference_kind: str, max_age_s: float = MAX_QUOTE_AGE_S) -> dict[str, Any]:
    """ATM straddle mid at the listed strike nearest the reference (both legs two-sided, fresh, spread-limited)."""
    base = {"metric": "EXPECTED_MOVE", "method": "ATM_STRADDLE_MID", "status": "INSUFFICIENT_EVIDENCE",
            "move": None, "root": root, "expiry": expiry, "reference": reference, "reference_kind": reference_kind}
    ref = _finite(reference)
    if ref is None or ref <= 0:
        return {**base, "reason": "NO_REFERENCE"}
    mine = [r for r in rows if r.get("root") == root and str(r.get("expiry")) == expiry]
    if len(mine) != len(rows):
        return {**base, "reason": "MIXED_ROOT_OR_EXPIRY"}
    by_strike: dict[float, dict[str, dict[str, Any]]] = {}
    for r in mine:
        k = _finite(r.get("strike"))
        if k is not None and r.get("type") in ("CALL", "PUT"):
            by_strike.setdefault(k, {})[r["type"]] = r
    pairs = [k for k, legs in by_strike.items() if {"CALL", "PUT"} <= set(legs)]
    if not pairs:
        return {**base, "reason": "NO_ATM_PAIR"}
    nearest = min(abs(k - ref) for k in pairs)
    atm = min(k for k in pairs if abs(k - ref) == nearest)  # a tie between two strikes takes the lower: stated
    call, put = (_leg(by_strike[atm][t], now, max_age_s) for t in ("CALL", "PUT"))
    if call is None or put is None:
        return {**base, "atm_strike": atm, "reason": "ATM_QUOTE_NOT_TWO_SIDED_OR_STALE"}
    if max(call[1], put[1]) > MAX_STRADDLE_SPREAD:
        return {**base, "atm_strike": atm, "reason": "ATM_SPREAD_TOO_WIDE"}
    move = call[0] + put[0]
    return {**base, "status": "OK", "atm_strike": atm, "move": round(move, 2), "move_pct": round(move / ref, 5),
            "lower": round(ref - move, 2), "upper": round(ref + move, 2),
            "max_leg_quote_age_s": round(max(call[2], put[2]), 1), "max_leg_spread": round(max(call[1], put[1]), 4)}
