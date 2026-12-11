"""Research shadow of the SPX/NDX 0DTE gamma quality gate: what each loss costs in coverage. Counts only.

The production gate (`spx_intelligence_shadow.assess`, called from `spx_runtime.context`) is not changed by this
module and never reads its output. This module re-reads the same ±5 % band contracts and reports, per root:

- where the eligible contracts' open interest is dated: the prior session (what the gate requires), the one
  earlier publication date (the provider lag measured in docs/omega/SPX_GAMMA_OI_DATE_2026-12-09.md), older,
  or missing;
- why a contract with open interest has no gamma: no two-sided quote, a relative spread above 25 %, a premium at
  or below intrinsic value, at or above the upper bound, or a vol outside the solver's bracket. `rounded_zero`
  counts contracts with a positive gamma that the old six-decimal rounding in `black76.greeks` turned into 0:
  greeks now keeps six significant digits, so these are valid in every variant and the count measures what
  that fix changed in the gate;
- the coverage the gate would read under three variants:
  - `prod`: the production rule, so the shadow can be checked against the gate's own counts;
  - `lag_oi`: open interest dated the prior session or the one earlier date is accepted. Research only. Any
    level built this way would not be standard gamma exposure and is never computed here;
  - `lag_oi_edge`: `lag_oi` plus a Black-76 edge treatment. A contract whose own quote gives no implied vol
    takes the vol of the other side at the same strike: on one forward, a call and a put at one strike have the
    same Black-76 gamma.

No level, wall, exposure, price or contract name is computed or returned. Nothing here reaches Telegram, the
site, bot-state or an artifact; the counts go to the run log only.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any

from options_radar import black76

MAX_SPREAD = 0.25  # the runtime's quote rule for a gamma (relative spread of the mid)
MAX_LAG_DAYS = 4  # one earlier publication: a Friday date seen on a Monday is 3 calendar days back
VARIANTS = ("prod", "lag_oi", "lag_oi_edge")
MIN_COVERAGE = 0.95


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def own_gamma_reason(row: dict[str, Any], forward: float, years: float) -> tuple[str, float | None]:
    """(reason, sigma) from the contract's own quote. reason is "ok", "rounded_zero" (positive gamma below
    5e-7, which six-decimal rounding made 0), or why there is no gamma; sigma is set whenever a vol exists."""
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
    if sigma is None:
        return reason.lower(), None
    if round(black76.gamma_raw(forward, strike, years, sigma), 6) <= 0:
        return "rounded_zero", sigma
    return "ok", sigma


def lag_date(rows: list[dict[str, Any]], expected_oi_date: str) -> date | None:
    """The newest open-interest date before the expected one, within MAX_LAG_DAYS; None when there is none."""
    expected = date.fromisoformat(expected_oi_date)
    best = None
    for row in rows:
        stamp = _date(row.get("open_interest_date"))
        if stamp and stamp < expected and (expected - stamp).days <= MAX_LAG_DAYS and (best is None or stamp > best):
            best = stamp
    return best


def _floor(valid: int, eligible: int) -> float | None:
    return (valid * 1000 // eligible) / 1000 if eligible else None


def coverage(rows: list[dict[str, Any]], *, forward: float, years: float, expected_oi_date: str) -> dict[str, Any]:
    """rows: the band contracts of one root and expiry, each with type, strike, open_interest,
    open_interest_date and quote = (mid, relative spread) or None. Returns counts only."""
    expected = date.fromisoformat(expected_oi_date)
    lag = lag_date(rows, expected_oi_date)
    accepted = {"prod": {expected}, "lag_oi": {expected, lag} - {None}, "lag_oi_edge": {expected, lag} - {None}}
    own = [own_gamma_reason(r, forward, years) for r in rows]
    sigma_at: dict[tuple[float | None, str], float] = {}
    for row, (_, sigma) in zip(rows, own):
        if sigma is not None:
            sigma_at[(_num(row.get("strike")), str(row.get("type")))] = sigma

    eligible = dict.fromkeys(VARIANTS, 0)
    valid = dict.fromkeys(VARIANTS, 0)
    outside = dict.fromkeys(VARIANTS, 0)
    dates = {"prior_session": 0, "lag": 0, "older": 0, "missing": 0}
    reasons: dict[str, int] = {}
    missing = pair_used = 0
    for row, (reason, _) in zip(rows, own):
        oi = _num(row.get("open_interest"))
        stamp = _date(row.get("open_interest_date"))
        has_oi = oi is not None and oi >= 0
        if not has_oi:
            dates["missing"] += 1
        else:
            dates["prior_session" if stamp == expected else "lag" if lag and stamp == lag else "older"] += 1
        for variant in VARIANTS:
            if oi == 0 and stamp in accepted[variant]:
                continue  # known zero open interest carries no exposure and is not eligible (as in the gate)
            eligible[variant] += 1
            if not has_oi:
                continue
            if stamp not in accepted[variant]:
                outside[variant] += 1
                continue
            if reason in ("ok", "rounded_zero"):
                valid[variant] += 1
            elif variant == "lag_oi_edge":
                strike = _num(row.get("strike"))
                other = "PUT" if row.get("type") == "CALL" else "CALL"
                sigma = sigma_at.get((strike, other))
                if sigma is not None and strike and black76.gamma_raw(forward, strike, years, sigma) > 0:
                    valid[variant] += 1
                    pair_used += 1
        if has_oi and not (oi == 0 and stamp == expected):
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
        "lag_days": (expected - lag).days if lag else None,
        "gamma_reasons": dict(sorted(reasons.items())),
        "pair_iv_used": pair_used,
    }
