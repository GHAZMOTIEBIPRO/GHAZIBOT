"""Offline GEX quality pilot; no source, storage, Telegram or execution authority.

Independent implementation of standard signed gamma exposure arithmetic and a
conservative observed-chain coverage check. See docs/SPX_INTELLIGENCE_PILOT.md.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def assess(rows: list[dict[str, Any]], *, root: str, expiry: str,
           reference: float, reference_kind: str, expected_oi_date: str,
           complete_chain: bool = False, band: float = 0.05,
           min_coverage: float = 0.95) -> dict[str, Any]:
    """Assess one root/expiry only. Caller must establish chain completeness.

    Missing OI counts against observed-contract coverage; zero OI carries no
    exposure. The model is a call-positive/put-negative proxy, not dealer positions.
    An index forward is NOT a cash index. No level is output on failed quality.
    """
    out: dict[str, Any] = {
        "status": "INSUFFICIENT_EVIDENCE", "research_only": True,
        "decision_authority": False, "execution_authority": False,
        "root": root, "expiry": expiry, "reference_kind": reference_kind,
        "call_wall": None, "put_wall": None, "gamma_flip": None,
    }
    ref = _finite(reference)
    try:
        date.fromisoformat(expiry)
        date.fromisoformat(expected_oi_date)
    except (TypeError, ValueError):
        return {**out, "reason": "INVALID_DATE"}
    if ref is None or ref <= 0 or reference_kind not in ("cash", "implied_forward", "etf") or not (
            0 < band < 1 and 0 < min_coverage <= 1):
        return {**out, "reason": "INVALID_REFERENCE"}
    selected = [r for r in rows if r.get("root") == root and r.get("expiry") == expiry]
    eligible = valid = missing_oi = stale_oi = 0
    seen: set[str] = set()
    by_strike: dict[float, list[float]] = {}
    for r in selected:
        strike = _finite(r.get("strike"))
        if strike is None or strike <= 0:
            return {**out, "reason": "INVALID_STRIKE"}
        if abs(strike / ref - 1) > band + 1e-12:
            continue
        symbol = str(r.get("contract") or "")
        if not symbol or symbol in seen:
            return {**out, "reason": "DUPLICATE_OR_MISSING_IDENTITY"}
        seen.add(symbol)
        oi = _finite(r.get("open_interest"))
        if oi == 0 and r.get("open_interest_date") == expected_oi_date:
            continue
        eligible += 1
        if oi is None or oi < 0:
            missing_oi += 1
            continue
        if r.get("open_interest_date") != expected_oi_date:
            stale_oi += 1
            continue
        gamma = _finite(r.get("gamma"))
        size = _finite(r.get("contract_size"))
        side = r.get("type")
        if gamma is None or gamma <= 0 or size is None or size <= 0 or side not in ("CALL", "PUT"):
            continue
        if reference_kind == "implied_forward" and r.get("greeks_source") != "model_black76_forward":
            continue
        exposure = gamma * oi * size * ref * ref * 0.01
        if not math.isfinite(exposure):
            continue
        valid += 1
        values = by_strike.setdefault(strike, [0.0, 0.0])
        values[0 if side == "CALL" else 1] += exposure
    ratio = valid / eligible if eligible else 0.0
    out.update(eligible=eligible, valid=valid, observed_coverage=ratio,
               missing_oi=missing_oi, stale_oi=stale_oi)
    if not complete_chain or ratio < min_coverage or missing_oi or stale_oi:
        return {**out, "reason": "CHAIN_OR_OI_QUALITY"}
    calls = {k: v[0] for k, v in by_strike.items() if v[0] > 0}
    puts = {k: v[1] for k, v in by_strike.items() if v[1] > 0}
    gross = sum(sum(v) for v in by_strike.values())
    if not calls or not puts or not math.isfinite(gross) or gross <= 0:
        return {**out, "reason": "ONE_SIDED_OR_NO_EXPOSURE"}
    net = sum(v[0] - v[1] for v in by_strike.values())
    return {**out, "status": "RESEARCH_ONLY", "reason": None,
            "call_wall": max(sorted(calls), key=calls.get),
            "put_wall": max(sorted(puts), key=puts.get),
            "gross_proxy": gross, "net_proxy": net,
            "net_to_gross": net / gross,
            "gross_concentration_hhi": sum((sum(v) / gross) ** 2 for v in by_strike.values()),
            "model": "CALL_POSITIVE_PUT_NEGATIVE_ASSUMPTION",
            "gamma_flip_reason": "requires revaluation over a price grid; not inferred from static strikes"}
