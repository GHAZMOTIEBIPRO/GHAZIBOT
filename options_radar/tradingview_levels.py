"""Radar levels as one pasteable line for the GHAZI RADAR TradingView indicator.

Pine Script cannot fetch data from the internet, so the indicator
(`tradingview/ghazi_radar_levels.pine`) reads the radar's levels from a text
input that the owner pastes. This module writes that line from a computed
daily plan (`daily_plan.plan_for_symbol`) and parses it back, with the same
rules the Pine parser applies.

Format (version 1)::

    GR1|NVDA|2026-12-08|PDH=145.2;PDL=140.1;PDC=143;PWH=150;PWL=138;BINV=144.1;SINV=141.2;ATR=4.4

- ``GR1``: format version. The indicator refuses any other version.
- symbol and the last closed session the levels were measured on; the
  indicator warns when the chart symbol differs or the date is old.
- only levels the plan actually measured are written; a missing level is
  left out, never filled with zero.

The line carries prices measured on the radar's own bar source; TradingView's
feed for the same symbol can differ slightly. No probability, signal strength
or execution authority is written into it.
"""
from __future__ import annotations

import html
import math
import re
from typing import Any

VERSION = "GR1"
# key -> (plan level name or scenario field, Arabic label used by the indicator)
KEYS: dict[str, str] = {
    "PDH": "قمة اليوم السابق",
    "PDL": "قاع اليوم السابق",
    "PDC": "إغلاق اليوم السابق",
    "PWH": "قمة الأسبوع السابق",
    "PWL": "قاع الأسبوع السابق",
    "BINV": "إلغاء الصعود",
    "SINV": "إلغاء الهبوط",
    "ATR": "ATR14 يومي",
}
_LEVEL_KEYS = {
    "prior_day_high": "PDH",
    "prior_day_low": "PDL",
    "prior_day_close": "PDC",
    "prior_week_high": "PWH",
    "prior_week_low": "PWL",
}
_SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,11}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_LINE = 400


def _num(value: Any) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    text = f"{float(value):.4f}".rstrip("0").rstrip(".")
    return text or None


def levels_from_plan(plan: dict[str, Any]) -> dict[str, str]:
    """Measured levels of one plan, keyed by the line's short names."""
    out: dict[str, str] = {}
    for level in plan.get("levels") or []:
        key = _LEVEL_KEYS.get(str(level.get("name")))
        num = _num(level.get("value"))
        if key and num:
            out[key] = num
    for scenario in plan.get("scenarios") or []:
        key = {"BULLISH": "BINV", "BEARISH": "SINV"}.get(str(scenario.get("kind")))
        num = _num(scenario.get("invalidation"))
        if key and num:
            out[key] = num
    atr = _num(plan.get("atr14"))
    if atr:
        out["ATR"] = atr
    return out


def pine_levels_line(plan: dict[str, Any]) -> str | None:
    """The pasteable line, or None when the plan has nothing to show."""
    if not plan or plan.get("available") is not True:
        return None
    symbol = str(plan.get("symbol") or "").strip().upper()
    session = str(plan.get("last_closed_session") or "").strip()
    if not _SYMBOL_RE.match(symbol) or not _DATE_RE.match(session):
        return None
    levels = levels_from_plan(plan)
    if "PDH" not in levels or "PDL" not in levels:
        return None
    body = ";".join(f"{key}={levels[key]}" for key in KEYS if key in levels)
    line = f"{VERSION}|{symbol}|{session}|{body}"
    return line if len(line) <= MAX_LINE else None


def telegram_lines_message(plans: dict[str, Any], *, session_date: str, limit: int = 40) -> str | None:
    """One owner-private Telegram HTML message with a copyable line per available plan.

    Each line sits in <code> so a tap copies it. Plans without a line are skipped,
    never padded. Returns None when there is nothing to send.
    """
    lines = []
    for symbol in sorted(plans or {}):
        plan = plans[symbol] or {}
        line = plan.get("tradingview_levels") or pine_levels_line(plan)
        if line:
            lines.append(f"<code>{html.escape(line)}</code>")  # the line names its symbol
        if len(lines) >= limit:
            break
    if not lines:
        return None
    head = (f"📐 <b>سطور مؤشر غازي رادار على TradingView</b> — جلسة {html.escape(session_date)}\n"
            "اضغط على السطر لنسخه، ثم الصقه في إعدادات المؤشر «مستويات غازي رادار» على شارت الرمز نفسه.\n"
            "المستويات من آخر جلسة مكتملة على مصدر الرادار، وقد تختلف قليلًا عن بيانات TradingView. "
            "عرض وتنبيه فقط، وليست توصية.")
    text = head + "\n\n" + "\n\n".join(lines)
    while len(text) > 4000 and len(lines) > 1:  # Telegram limit; drop whole lines, never cut one
        lines.pop()
        text = head + "\n\n" + "\n\n".join(lines)
    return text


def parse_line(line: str) -> dict[str, Any]:
    """Parse a pasted line the way the Pine indicator does; raises ValueError."""
    text = str(line or "").replace(" ", "").strip()
    parts = text.split("|")
    if len(parts) != 4 or parts[0] != VERSION:
        raise ValueError("unsupported format: expected GR1|SYMBOL|YYYY-MM-DD|KEY=VALUE;...")
    symbol, session, body = parts[1].upper(), parts[2], parts[3]
    if not _SYMBOL_RE.match(symbol):
        raise ValueError("invalid symbol")
    if not _DATE_RE.match(session):
        raise ValueError("invalid session date")
    levels: dict[str, float] = {}
    for pair in filter(None, body.split(";")):
        key, sep, raw = pair.partition("=")
        if not sep or key not in KEYS:
            continue
        try:
            value = float(raw)
        except ValueError:
            continue
        if value > 0:
            levels[key] = value
    if "PDH" not in levels or "PDL" not in levels:
        raise ValueError("PDH and PDL are required")
    return {"version": VERSION, "symbol": symbol, "session": session, "levels": levels}
