"""Owner-only session evidence gates. No quote, volume or identifier is persisted here."""
from __future__ import annotations

from datetime import datetime

from options_radar.activity_context import NY, positive, same_day, stamp
from options_radar.budget_screen import MAX_QUOTE_AGE_S


def bounds(at: datetime):
    """XNYS open, close, and actual previous session (holidays and early closes included)."""
    import exchange_calendars as xcals

    calendar = xcals.get_calendar("XNYS")
    day = at.astimezone(NY).date().isoformat()
    if not calendar.is_session(day):
        return None
    start = calendar.session_open(day).to_pydatetime()
    end = calendar.session_close(day).to_pydatetime()
    if start <= at < end:
        return start, end, calendar.previous_session(day).date().isoformat()
    return None


def current(row, at, window):
    if not window or not window[0] <= at < window[1]:
        return False
    quote = stamp(row.get("quote_time"))
    if not quote or quote < window[0] or not 0 <= (at - quote).total_seconds() <= MAX_QUOTE_AGE_S:
        return False
    if row.get("class") == "CONFIRMED_BY_AVAILABLE_DATA":
        trade = row.get("confirmation_at")
        if not trade or trade < window[0] or not 0 <= (at - trade).total_seconds() <= 300:
            return False
    return True


def screened(rows, chains, at, window, stocks):
    """Drop unusable activity before peer medians. Missing OI must not disable volume-only evidence."""
    kept = []
    for row in rows:
        if not current(row, at, window) or row.get("dte", -1) < 0:
            continue
        root = row["underlying"]
        snap = chains.get(root, {}).get(row["contract"]) or {}
        bar = snap.get("dailyBar") or {}
        if (not isinstance(bar, dict) or not same_day(bar.get("t"), at)
                or not positive(bar.get("v")) or bar["v"] != row.get("volume")):
            continue
        entry = {**row, "confirmation_at": stocks.get(root, {}).get("trade_time")}
        if row.get("open_interest_date") != window[2] or not positive(row.get("open_interest")):
            entry.update(open_interest=None, open_interest_date=None, vol_to_oi_ratio=None)
        kept.append(entry)
    return kept


def recheck(result, at):
    """Recheck at rendering, even when a different contract has a newer quote."""
    if not result.get("in_session") or "session_bounds" not in result:
        return result
    window = result["session_bounds"]
    live = bool(window and window[0] <= at < window[1])
    ranked = {k: [r for r in rows if current(r, at, window)] for k, rows in result["ranked"].items()}
    out = {**result, "ranked": ranked, "in_session": live}
    if not live:
        out["gamma_contexts"] = []
    if result.get("budget"):
        budget = dict(result["budget"])
        for k in ("today_0dte", "later"):
            budget[k] = [r for r in budget.get(k, []) if current(r, at, window)]
        if not live:
            budget.update(decision="HISTORICAL", in_session=False, stopped_at=None)
        elif budget.get("decision") == "CANDIDATES" and not (budget["today_0dte"] or budget["later"]):
            budget.update(decision="WAIT", stopped_at=None)
        out["budget"] = budget
    return out
