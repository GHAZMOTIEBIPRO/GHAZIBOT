"""Owner digest only. Conservative display filters, never execution authority."""
from __future__ import annotations

import math

from options_radar import occ
from options_radar.activity_context import NY, positive, stamp
from options_radar.budget_screen import BUDGET_USD

MAX_AGE_SECONDS = 60
MAX_SPREAD_FRACTION = 0.08


def watch_row(row, at, window):
    """Require a standard, identified contract and two contemporaneous sides."""
    if not window or not window[0] <= at < window[1]:
        return None
    quote = stamp(row.get("quote_time"))
    if quote is None or quote < window[0] or not 0 <= (at - quote).total_seconds() <= MAX_AGE_SECONDS:
        return None
    if row.get("feed") != "indicative" or row.get("execution_grade") is not False:
        return None
    identity = occ.parse(row.get("contract"))
    if not identity or not positive(row.get("strike")) or identity["adjusted"] or row.get("contract_size") != 100:
        return None
    if (row.get("underlying") != identity["root"] or row.get("expiry") != identity["expiry"].isoformat()
            or any(row.get(k) != identity[k] for k in ("type", "root", "strike"))):
        return None
    dte = (identity["expiry"] - at.astimezone(NY).date()).days
    if dte < 0 or type(row.get("dte")) is not int or row["dte"] != dte:
        return None
    bid, ask = row.get("bid"), row.get("ask")
    if not positive(bid) or not positive(ask) or bid > ask or not positive(row.get("volume")):
        return None
    spread = 2 * (ask - bid) / (ask + bid)
    if spread > MAX_SPREAD_FRACTION + 1e-12 or row.get("class") not in ("UNUSUAL_ACTIVITY", "CONFIRMED_BY_AVAILABLE_DATA"):
        return None
    if not BUDGET_USD[0] <= ask * 100 <= BUDGET_USD[1]:
        return None
    trade = stamp(row.get("confirmation_at"))
    move = row.get("underlying_change_pct")
    fresh = (trade is not None and trade >= window[0] and 0 <= (at - trade).total_seconds() <= MAX_AGE_SECONDS
             and type(move) in (int, float) and math.isfinite(move))
    if not fresh and row["class"] == "CONFIRMED_BY_AVAILABLE_DATA":
        return None
    clean = {**row, "spread_pct": spread, "cost_usd": round(ask * 100, 2),
             "quote_age_s": (at - quote).total_seconds()}
    if not fresh:
        clean["underlying_change_pct"] = None
        clean.pop("owner_context", None)
    return clean


def shortlist(result, at):
    """Do not substitute lower-ranked or out-of-budget names when a pick expires."""
    budget = result.get("budget") or {}
    if result.get("in_session") is not True or budget.get("decision") != "CANDIDATES":
        return []
    kept = []
    seen = set()
    for key in ("today_0dte", "later"):
        for row in budget.get(key, []):
            item = watch_row(row, at, result.get("session_bounds"))
            if item and item["contract"] not in seen and (item["dte"] == 0) == (key == "today_0dte"):
                kept.append(item)
                seen.add(item["contract"])
    return kept
