"""Operational status of the current ORACLE delivery paths, judged against the XNYS session calendar.

One evaluator (the data hub calls it; it is loaded by path, so the package __init__ is never imported).
Inputs are the public ``oracle_status.json`` (slot statuses and message counts only, no market values)
and the clock. The windows are the acceptance windows of ``scripts/verify_session_day.py``:
EARLY by 09:00 NY, FINAL by 09:30, OPENING open+31..open+60 min, LASTHOUR the last hour, POSTCLOSE
close+20..close+120 min; early closes and holidays come from the exchange calendar.

Rules (fail-closed):
- ``evaluated_at`` is the time of this evaluation only; each slot keeps its own delivery time.
- A closed market is not a fault: on a weekend or holiday the paths show MARKET_CLOSED only when the last
  session's due slots were delivered. A failure, a missing record or an unconfirmed send in that session
  stays visible until the next session.
- A slot is FAILED for a missing record only when the tracker evaluated after its window closed;
  otherwise the record is STALE (nobody looked), never a guessed failure.
- A future timestamp in the source is not trusted (STALE).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
SLOTS = ("EARLY", "FINAL", "OPENING", "LASTHOUR", "POSTCLOSE")
REPORT_SLOTS = ("EARLY", "FINAL")
SLOT_AR = {"EARLY": "تقرير ما قبل الافتتاح (مبكر)", "FINAL": "تقرير ما قبل الافتتاح (نهائي)",
           "OPENING": "تحديث الافتتاح", "LASTHOUR": "قراءة الساعة الأخيرة", "POSTCLOSE": "حصيلة ما بعد الإغلاق"}
STATES = {
    "DELIVERED": "سُلِّم في موعده", "LATE": "سُلِّم متأخرًا", "PARTIAL": "تسليم جزئي",
    "UNCONFIRMED": "إرسال غير مؤكد (لا يُعاد تلقائيًا)", "FAILED": "فشل أو لم يُسجَّل",
    "NO_SIGNAL": "لا إشارات مؤهلة", "SKIPPED": "تُخطّي لعدم توفر البيانات",
    "BLOCKED": "محجوب بإعداد أو صلاحية", "STALE": "لم يُقيَّم بعد موعده",
    "NOT_DUE": "لم يحن موعده", "MARKET_CLOSED": "السوق مغلق",
}
# worst first; the overall state of the paths is the worst slot state
SEVERITY = ("FAILED", "UNCONFIRMED", "PARTIAL", "BLOCKED", "STALE", "LATE", "SKIPPED", "NO_SIGNAL",
            "DELIVERED", "NOT_DUE", "MARKET_CLOSED")
# marker status -> slot state (verify_session_day.OUTCOME, same classes)
MARKER = {"DELIVERED": "DELIVERED", "UNCONFIRMED": "UNCONFIRMED", "MISSED": "FAILED", "SEND_FAILED": "FAILED",
          "PARTIAL": "PARTIAL", "EMPTY": "NO_SIGNAL", "NO_DATA": "SKIPPED",
          **{k: "BLOCKED" for k in ("DATA_USE_PERMISSION_REQUIRED", "OWNER_CHAT_NOT_CONFIGURED",
                                    "DESTINATION_UNVERIFIED", "DESTINATION_NOT_PRIVATE", "OWNER_IDENTITY_MISMATCH",
                                    "NOT_AUTHORIZED")}}
FUTURE_SKEW = timedelta(minutes=5)


def _parse(value: Any) -> datetime | None:
    try:
        stamp = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else None


class Calendar:
    """XNYS sessions (open/close in UTC) from exchange_calendars, cached per instance."""

    def __init__(self, first: date, last: date):
        import exchange_calendars as xcals
        import pandas as pd

        sched = xcals.get_calendar("XNYS").schedule.loc[str(first):str(last)]
        self.sessions: dict[date, tuple[datetime, datetime]] = {
            label.date(): (pd.Timestamp(row["open"]).to_pydatetime(), pd.Timestamp(row["close"]).to_pydatetime())
            for label, row in sched.iterrows()}

    def is_session(self, day: date) -> bool:
        return day in self.sessions

    def previous_session(self, day: date) -> date | None:
        earlier = [d for d in self.sessions if d < day]
        return max(earlier) if earlier else None

    def next_session(self, day: date) -> date | None:
        later = [d for d in self.sessions if d > day]
        return min(later) if later else None


def calendar_for(now: datetime, days_back: int = 20, days_ahead: int = 10) -> Calendar:
    today = now.astimezone(NY).date()
    return Calendar(today - timedelta(days=days_back), today + timedelta(days=days_ahead))


def windows(cal: Calendar, day: date) -> dict[str, tuple[datetime, datetime]]:
    if not cal.is_session(day):
        return {}
    open_at, close_at = cal.sessions[day]

    def at(h: int, m: int) -> datetime:
        return datetime.combine(day, time(h, m), NY).astimezone(timezone.utc)

    return {"EARLY": (at(8, 30), at(9, 0)), "FINAL": (at(9, 0), at(9, 30)),
            "OPENING": (open_at + timedelta(minutes=31), open_at + timedelta(minutes=60)),
            "LASTHOUR": (close_at - timedelta(minutes=60), close_at),
            "POSTCLOSE": (close_at + timedelta(minutes=20), close_at + timedelta(minutes=120))}


def market(cal: Calendar, now: datetime) -> dict[str, Any]:
    today = now.astimezone(NY).date()
    prev, nxt = cal.previous_session(today), cal.next_session(today)
    out: dict[str, Any] = {"date_ny": today.isoformat(), "previous_session": prev.isoformat() if prev else None,
                           "next_session": nxt.isoformat() if nxt else None}
    if not cal.is_session(today):
        weekend = today.weekday() >= 5
        out.update(state="CLOSED_WEEKEND" if weekend else "CLOSED_HOLIDAY",
                   state_ar="عطلة أسبوعية" if weekend else "عطلة رسمية للسوق", session_today=False)
        return out
    open_at, close_at = cal.sessions[today]
    early = close_at.astimezone(NY).time() < time(16, 0)
    state = "PRE_MARKET" if now < open_at else "OPEN" if now < close_at else "POST_MARKET"
    out.update(state=state, state_ar={"PRE_MARKET": "قبل الافتتاح", "OPEN": "مفتوح",
                                      "POST_MARKET": "بعد الإغلاق"}[state] + (" (إغلاق مبكر)" if early else ""),
               session_today=True, open_utc=open_at.isoformat(), close_utc=close_at.isoformat(), early_close=early)
    return out


def reference_session(cal: Calendar, now: datetime) -> date | None:
    """The session whose slots are judged: today once its first window has started, else the previous one."""
    today = now.astimezone(NY).date()
    if cal.is_session(today) and now >= windows(cal, today)["EARLY"][0]:
        return today
    return cal.previous_session(today)


def _slot(slot: str, record: dict[str, Any] | None, window: tuple[datetime, datetime], now: datetime,
          evaluated: datetime | None) -> dict[str, Any]:
    start, end = window
    row: dict[str, Any] = {"window_start": start.isoformat(), "window_end": end.isoformat()}
    if record:
        raw = str(record.get("status") or "")
        state = MARKER.get(raw, "FAILED")
        sent = _parse(record.get("sent_at"))
        messages, accepted = record.get("messages"), record.get("accepted")
        if state == "DELIVERED":
            if isinstance(messages, int) and isinstance(accepted, int) and accepted < messages:
                state = "PARTIAL"
            elif record.get("late") is True or (sent is not None and sent > end):
                state = "LATE"
        row.update(state=state, marker=raw or None, sent_at=sent.isoformat() if sent else None,
                   messages=messages, accepted=accepted)
    elif now < end:
        row["state"] = "NOT_DUE"
    elif evaluated is not None and evaluated >= end:
        row.update(state="FAILED", marker="MISSING")
    else:
        row["state"] = "STALE"
    row["state_ar"] = STATES[row["state"]]
    return row


def evaluate(oracle: Any, now: datetime, cal: Calendar | None = None) -> dict[str, Any]:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    cal = cal or calendar_for(now)
    mkt = market(cal, now)
    ref = reference_session(cal, now)
    oracle = oracle if isinstance(oracle, dict) else {}
    evaluated = _parse(oracle.get("generated_at"))
    problems = []
    if evaluated is not None and evaluated > now + FUTURE_SKEW:
        problems.append("source_generated_at_in_future")
        evaluated = None
    day = oracle.get("day") if isinstance(oracle.get("day"), dict) else {}
    records: dict[str, Any] = {}
    if ref is not None and day.get("date") == ref.isoformat():
        records = {**(day.get("reports") or {}), **(day.get("session") or {})}
    slots = {}
    for slot, window in (windows(cal, ref) if ref else {}).items():
        record = records.get(slot) if isinstance(records.get(slot), dict) else None
        slots[slot] = {"label_ar": SLOT_AR[slot], **_slot(slot, record, window, now, evaluated)}
    states = [s["state"] for s in slots.values()]
    worst = min(states, key=SEVERITY.index) if states else "STALE"
    closed_now = not mkt["session_today"] or ref is None or ref.isoformat() != mkt["date_ny"]
    healthy = worst in ("DELIVERED", "NO_SIGNAL", "NOT_DUE")
    overall = "MARKET_CLOSED" if closed_now and healthy else worst
    delivered = sorted(s["sent_at"] for s in slots.values() if s.get("sent_at"))
    return {
        "evaluated_at": now.isoformat(),
        "market": mkt,
        "reference_session": ref.isoformat() if ref else None,
        "source": {"file": "oracle_status.json", "generated_at": oracle.get("generated_at"),
                   "day": day.get("date"), "problems": problems},
        "slots": slots,
        "overall": overall, "overall_ar": STATES[overall],
        "last_delivery_at": delivered[-1] if delivered else None,
        "counts": {k: states.count(k) for k in SEVERITY if k in states},
        "judged": "ORACLE owner-private delivery slots only; event-driven engines keep private state (/status)",
    }
