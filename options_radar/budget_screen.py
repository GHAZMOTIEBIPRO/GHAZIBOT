"""Research screen for the owner's per-contract budget (200-300 $), kept apart from the general activity radar.

The funnel is counted stage by stage, so "eligible" is never mistaken for "a trade":
  scanned       every contract snapshot returned for the scan
  two_sided     bid > 0 and ask >= bid (the chain rows already carry only these)
  screenable    not expired, spread <= 25 % of mid, and its OWN quote no older than MAX_QUOTE_AGE_S
                at the decision time (the chain's newest quote proves nothing about each contract)
  in_budget     official contract size known and ask x size inside the band (the band is never widened)
  with_activity the activity classifier marks it (early watch, unusual, confirmed by available data)
When nothing passes every stage the decision is WAIT; no contract is forced. Outside the regular session
the quotes are historical: nothing is presented as a current candidate.

Ranking is transparent and has no hidden score: class (confirmed, unusual, early watch), then the narrower
spread, then the fresher quote, then the larger volume. It orders candidates; it is not a probability.
Prices are indicative (Alpaca), not execution prices; the buyer/seller side is unknown.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

BUDGET_USD = (200.0, 300.0)
MAX_QUOTE_AGE_S = 900.0
MAX_SPREAD = 0.25
CLASS_ORDER = ("CONFIRMED_BY_AVAILABLE_DATA", "UNUSUAL_ACTIVITY", "EARLY_WATCH")
STAGES = ("scanned", "two_sided", "screenable", "in_budget", "with_activity")


def quote_age_s(r: dict[str, Any], at: datetime) -> float | None:
    """Age of this contract's own quote at `at`; None when unknown or in the future."""
    try:
        stamp = datetime.fromisoformat(str(r.get("quote_time")).replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        return None
    age = (at - stamp).total_seconds()
    return round(age, 1) if age >= 0 else None


def cost(r: dict[str, Any]) -> float | None:
    """ask x official contract size; None when the size is unknown (100 is never assumed)."""
    try:
        size, ask = float(r.get("contract_size") or 0), float(r.get("ask") or 0)
    except (TypeError, ValueError):
        return None
    return round(ask * size, 2) if size > 0 and ask > 0 else None


def _rank_key(r: dict[str, Any]) -> tuple:
    return (CLASS_ORDER.index(r["class"]), r["spread_pct"], r["quote_age_s"], -float(r.get("volume") or 0),
            r["contract"])


def _trigger(reasons: list[str]) -> str:
    """Which rule fired first: Vol/OI or volume relative to the baseline (the off-session note is skipped)."""
    for x in reasons or []:
        if x.startswith("Vol/OI"):
            return "vol_oi"
        if x.startswith("volume"):
            return "volume"
    return "other"


ClassifyRow = Callable[[dict[str, Any], float | None], tuple[str, list[str]]]


def activity_shadow(in_budget: list[dict[str, Any]], active: list[dict[str, Any]], shadow_classify_row: ClassifyRow,
                    extra_shadows: dict[str, ClassifyRow] | None = None,
                    before_move: Callable[[dict[str, Any]], bool] | None = None) -> dict:
    """Counts only, for the public log: how the production rule and the shadow rules label the same in-budget
    contracts, and which trigger (Vol/OI or relative volume) fired. Nothing here is sent or ranked.
    `before_move` (the paper session's early-detection test) adds, per rule, how many flags came while the
    underlying and the premium had not moved yet."""
    def flagged(classify_row: ClassifyRow) -> list[tuple[dict[str, Any], str, list[str]]]:
        out = []
        for r in in_budget:
            cls, reasons = classify_row(r, r["quote_age_s"])
            if cls in CLASS_ORDER:
                out.append((r, cls, reasons))
        return out

    def block(flags: list[tuple[dict[str, Any], str, list[str]]]) -> dict[str, Any]:
        out = {"active": len(flags), "by_class": _tally(c for _, c, _ in flags),
               "by_trigger": _tally(_trigger(x) for _, _, x in flags)}
        if before_move is not None:
            out["before_move"] = sum(1 for r, _, _ in flags if before_move(r))
        return out

    base = [(r, r["class"], r["class_reasons"]) for r in active]
    base_ids = {r["contract"] for r in active}
    first = flagged(shadow_classify_row)
    first_ids = {r["contract"] for r, _, _ in first}
    result = {"in_budget": len(in_budget), "production": block(base),
              "shadow_peer_delta_band": {**block(first),
                                         "also_in_production": sum(1 for r, _, _ in first if r["contract"] in base_ids)}}
    for name, classify_row in (extra_shadows or {}).items():
        flags = flagged(classify_row)
        result[name] = {**block(flags),
                        "also_in_production": sum(1 for r, _, _ in flags if r["contract"] in base_ids),
                        "also_in_peer_delta_band": sum(1 for r, _, _ in flags if r["contract"] in first_ids)}
    return result


def _tally(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items()))


def screen(rows: list[dict[str, Any]], *, contracts_seen: int, at: datetime, in_session: bool,
           classify_row: Callable[[dict[str, Any], float | None], tuple[str, list[str]]],
           budget: tuple[float, float] = BUDGET_USD, max_age_s: float = MAX_QUOTE_AGE_S,
           per_section: int = 3,
           shadow_classify_row: Callable[[dict[str, Any], float | None], tuple[str, list[str]]] | None = None,
           keep_in_budget: bool = False, extra_shadows: dict[str, ClassifyRow] | None = None,
           before_move: Callable[[dict[str, Any]], bool] | None = None) -> dict[str, Any]:
    """`keep_in_budget` adds `in_budget_rows` (every in-budget row with its production class and, when a shadow
    rule is given, its shadow class) for the in-memory paper session only. The key holds contracts and prices:
    it is never logged, stored or sent."""
    lo, hi = budget
    two_sided = [r for r in rows if r.get("bid") and r.get("ask") and 0 < r["bid"] <= r["ask"]]
    screenable = []
    for r in two_sided:
        age = quote_age_s(r, at)
        if r.get("dte", -1) >= 0 and r.get("spread_pct", 1) <= MAX_SPREAD and age is not None and age <= max_age_s:
            screenable.append({**r, "quote_age_s": age})
    in_budget = [{**r, "cost_usd": cost(r)} for r in screenable if cost(r) is not None and lo <= cost(r) <= hi]
    active = []
    labelled = []
    for r in in_budget:
        cls, reasons = classify_row(r, r["quote_age_s"])
        if cls in CLASS_ORDER:
            active.append({**r, "class": cls, "class_reasons": reasons})
        if keep_in_budget:
            shadow = shadow_classify_row(r, r["quote_age_s"])[0] if shadow_classify_row is not None else None
            labelled.append({**r, "class": cls, "class_reasons": reasons, "shadow_class": shadow})
    active.sort(key=_rank_key)
    counts = dict(zip(STAGES, (contracts_seen, len(two_sided), len(screenable), len(in_budget), len(active)),
                      strict=True))
    out: dict[str, Any] = {"budget_usd": list(budget), "max_quote_age_s": max_age_s, "decided_at": at.isoformat(),
                           "in_session": in_session, "funnel": counts, "today_0dte": [], "later": []}
    if shadow_classify_row is not None:
        out["activity_shadow"] = activity_shadow(in_budget, active, shadow_classify_row,
                                                 extra_shadows=extra_shadows, before_move=before_move)
    if keep_in_budget:
        out["in_budget_rows"] = labelled
    if not in_session:
        return {**out, "decision": "HISTORICAL", "stopped_at": None}
    if not active:
        stopped = next(s for s in STAGES if counts[s] == 0)
        return {**out, "decision": "WAIT", "stopped_at": stopped}
    out["today_0dte"] = [r for r in active if r["dte"] == 0][:per_section]
    out["later"] = [r for r in active if r["dte"] > 0][:per_section]
    return {**out, "decision": "CANDIDATES", "stopped_at": None}
