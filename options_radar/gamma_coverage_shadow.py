"""Research shadow of the SPX/NDX 0DTE gamma quality gate: what each loss costs in coverage. Counts only.

The production gate (`spx_intelligence_shadow.assess`, called from `spx_runtime.context`) is not changed by this
module and never reads its output. This module reads the gate's own rows for the same ±5 % band (gamma, IV,
contract size, open interest and its date, as the gate saw them) plus each contract's quote, and reports, per
root:

- where the open interest (OI) of the band contracts that carry one is dated: the prior session (what the gate
  requires, compared as the same string), the one earlier publication date (the provider lag measured in
  docs/omega/SPX_GAMMA_OI_DATE_2026-12-09.md), another date or an unreadable one, or missing;
- why a contract with OI has no gamma the gate can use: no two-sided quote, a relative spread above 25 %, a
  premium at or below intrinsic value, at or above the upper bound, a vol outside the solver's bracket, no
  contract size, or none of these (`no_gamma`). `rounded_zero` counts valid contracts whose positive gamma the
  old six-decimal rounding in `black76.greeks` turned into 0; greeks now keeps six significant digits, so the
  count measures what that fix changed in the gate;
- the coverage the gate would read under three variants, each with the gate's own validity rule:
  - `prod`: the production rule, so the shadow can be checked against the gate's own counts;
  - `lag_oi`: OI dated the prior session or the one earlier date is accepted. Research only. Any level built
    this way would not be standard gamma exposure and is never computed here;
  - `lag_oi_edge`: `lag_oi`, and a contract whose own mid is at or below intrinsic value (no implied vol
    exists for it) takes the vol of the other side at the same strike when that side has a valid gamma of its
    own. On one forward, a call and a put at one strike have the same Black-76 gamma. Nothing else is
    borrowed: a missing or wide quote, a premium above the upper bound or a vol outside the bracket stays
    invalid, so the gate's quote rule is never bypassed.

No level, wall, exposure, price or contract name is returned. Nothing here reaches Telegram, the site,
bot-state or an artifact; the counts go to the run log only.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any

from options_radar import black76

MAX_SPREAD = 0.25  # the runtime's quote rule for a gamma (relative spread of the mid)
MAX_LAG_DAYS = 4  # the session before the expected one: 1 day, 3 over a weekend, 4 over a weekend and a holiday
VARIANTS = ("prod", "lag_oi", "lag_oi_edge")
MIN_COVERAGE = 0.95
BORROW_REASONS = ("below_intrinsic",)  # the only Black-76 edge case where the other side's vol is used


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _iso(value: Any) -> date | None:
    """A date written exactly YYYY-MM-DD, the form the gate compares as a string; anything else is None."""
    if not isinstance(value, str):
        return None
    try:
        stamp = date.fromisoformat(value)
    except ValueError:
        return None
    return stamp if stamp.isoformat() == value else None


def own_gamma_reason(row: dict[str, Any], forward: float, years: float) -> tuple[str, float | None]:
    """(reason, sigma) from the contract's own quote, as the runtime prices it: "ok" with sigma, or why no vol."""
    quote = row.get("quote")
    if not quote:
        return "no_quote", None
    mid, spread = quote
    if spread > MAX_SPREAD:
        return "wide_quote", None
    strike = _num(row.get("strike"))
    if strike is None or strike <= 0 or not mid or mid <= 0:
        return "no_input", None
    sigma, reason = black76.implied_vol_status(mid, forward, strike, years, 0.0, row.get("type") == "CALL")
    return ("ok", sigma) if sigma is not None else (reason.lower(), None)


def gate_valid(row: dict[str, Any], gamma: Any, oi: float, forward: float) -> bool:
    """The gate's rule for a contract whose OI date is accepted (spx_intelligence_shadow.assess)."""
    g, size = _num(gamma), _num(row.get("contract_size"))
    if g is None or g <= 0 or size is None or size <= 0 or row.get("type") not in ("CALL", "PUT"):
        return False
    if row.get("greeks_source", black76.SOURCE) != black76.SOURCE:
        return False
    return math.isfinite(g * oi * size * forward * forward * 0.01)


def _reason(row: dict[str, Any], own: str) -> str:
    gamma = _num(row.get("gamma"))
    if gamma is not None and gamma > 0:
        size = _num(row.get("contract_size"))
        if size is None or size <= 0:
            return "no_size"
        return "rounded_zero" if round(gamma, 6) == 0 else "ok"
    return own if own != "ok" else "no_gamma"


def lag_date(rows: list[dict[str, Any]], expected_oi_date: str) -> str | None:
    """The newest exactly written OI date before the expected one, within MAX_LAG_DAYS; None when there is none."""
    expected = date.fromisoformat(expected_oi_date)
    best = None
    for row in rows:
        stamp = _iso(row.get("open_interest_date"))
        if stamp and stamp < expected and (expected - stamp).days <= MAX_LAG_DAYS and (best is None or stamp > best):
            best = stamp
    return best.isoformat() if best else None


def _floor(valid: int, eligible: int) -> float | None:
    return (valid * 1000 // eligible) / 1000 if eligible else None


def coverage(rows: list[dict[str, Any]], *, forward: float, years: float, expected_oi_date: str) -> dict[str, Any]:
    """rows: the gate's band rows of one root and expiry (type, strike, contract_size, open_interest,
    open_interest_date, gamma, greeks_source) each with quote = (mid, relative spread) or None. Counts only."""
    lag = lag_date(rows, expected_oi_date)
    accepted = {"prod": {expected_oi_date}, "lag_oi": {expected_oi_date, lag} - {None},
                "lag_oi_edge": {expected_oi_date, lag} - {None}}
    own = [own_gamma_reason(r, forward, years) for r in rows]
    reasons_of = [_reason(r, o[0]) for r, o in zip(rows, own)]
    sigma_at: dict[tuple[float | None, str], float] = {}
    for row, (_, sigma), reason in zip(rows, own, reasons_of):
        if sigma is not None and reason in ("ok", "rounded_zero"):
            sigma_at[(_num(row.get("strike")), str(row.get("type")))] = sigma

    eligible = dict.fromkeys(VARIANTS, 0)
    valid = dict.fromkeys(VARIANTS, 0)
    outside = dict.fromkeys(VARIANTS, 0)
    dates = {"prior_session": 0, "lag": 0, "other": 0, "missing": 0}
    reasons: dict[str, int] = {}
    pair_used = dict.fromkeys(BORROW_REASONS, 0)
    missing = 0
    for row, reason in zip(rows, reasons_of):
        oi = _num(row.get("open_interest"))
        stamp = row.get("open_interest_date")
        has_oi = oi is not None and oi >= 0
        if not has_oi:
            dates["missing"] += 1
        else:
            dates["prior_session" if stamp == expected_oi_date else "lag" if lag and stamp == lag else "other"] += 1
        for variant in VARIANTS:
            if oi == 0 and stamp in accepted[variant]:
                continue  # known zero OI carries no exposure and is not eligible (as in the gate)
            eligible[variant] += 1
            if not has_oi:
                continue
            if stamp not in accepted[variant]:
                outside[variant] += 1
                continue
            if gate_valid(row, row.get("gamma"), oi, forward):
                valid[variant] += 1
            elif variant == "lag_oi_edge" and reason in BORROW_REASONS:
                strike = _num(row.get("strike"))
                other = "PUT" if row.get("type") == "CALL" else "CALL"
                sigma = sigma_at.get((strike, other))
                if sigma is not None and strike:
                    borrowed = black76.significant(black76.gamma_raw(forward, strike, years, sigma))
                    if gate_valid(row, borrowed, oi, forward):
                        valid[variant] += 1
                        pair_used[reason] += 1
        if has_oi and not (oi == 0 and stamp == expected_oi_date):
            reasons[reason] = reasons.get(reason, 0) + 1
        missing += not has_oi
    return {
        "research_only": True,
        "eligible": eligible,
        "valid": valid,
        "coverage": {v: _floor(valid[v], eligible[v]) for v in VARIANTS},
        "would_pass": {v: bool(eligible[v]) and valid[v] / eligible[v] >= MIN_COVERAGE and not missing and not outside[v]
                       for v in VARIANTS},
        "oi_dates": dates,
        "lag_days": (date.fromisoformat(expected_oi_date) - date.fromisoformat(lag)).days if lag else None,
        "gamma_reasons": dict(sorted(reasons.items())),
        "pair_iv_used": pair_used,
    }
