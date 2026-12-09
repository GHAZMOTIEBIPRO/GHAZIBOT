"""Radar levels as one pasteable line for the GHAZI RADAR TradingView indicator.

Pine Script cannot fetch data from the internet, so the indicator
(`tradingview/ghazi_radar_levels.pine`) reads the radar's levels from a text
input that the owner pastes. This module writes that line from a computed
daily plan (`daily_plan.plan_for_symbol`) and parses it back with the same
rules and the same error codes as the Pine parser (the `GR-PARSER` block).
Both parsers are checked against one set of cases,
`tradingview/fixtures/gr1_cases.json`: pytest runs the Python side, and
`scripts/tv_parity_harness.py` builds the Pine side for TradingView's runner.

Format (version 1)::

    GR1|NVDA|2026-12-08|PDH=145.2;PDL=140.1;PDC=143;PWH=150;PWL=138;BINV=144.1;SINV=141.2;ATR=4.4

- ``GR1``: format version. Any other version is refused.
- symbol, then the completed session the levels were measured on. The levels
  are valid for the next session on the chart's own calendar only (the
  indicator works that out from its bars, so holidays and early closes count).
- only levels the plan actually measured are written; a missing level is
  left out, never filled with zero.
- index and futures roots (SPX, NDX, SPXW, NDXP, ES, NQ, VIX) are refused: the
  plan measures ETFs and stocks, and an ETF's levels are not an index's.

The line carries prices measured on the radar's own bar source; TradingView's
feed for the same symbol can differ slightly. No probability, signal strength
or execution authority is written into it.
"""
from __future__ import annotations

import html
import math
import re
from datetime import date
from typing import Any

VERSION = "GR1"
# key -> Arabic label used by the indicator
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
# Rules shared with the Pine GR-PARSER block; change both together.
# Pine has no "\r" escape (TradingView's runner reads it as the letter r), so a carriage
# return cannot be removed there; it is not removed here either, and the line is refused.
STRIPPED = (" ", "\t", "\n")
BLOCKED_SYMBOLS = frozenset({"SPX", "NDX", "SPXW", "NDXP", "ES", "NQ", "VIX"})
_SYMBOL_RE = re.compile(r"[A-Za-z][A-Za-z0-9.\-]{0,11}")
_DATE_RE = re.compile(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}")
_VALUE_RE = re.compile(r"[0-9]{1,8}(\.[0-9]{1,6})?")
MAX_LINE = 400
MAX_VALUE = 10_000_000
# In the order the parser checks them; "" means the line is valid.
ERROR_CODES = ("E_EMPTY", "E_LENGTH", "E_FORMAT", "E_VERSION", "E_SYMBOL", "E_DATE", "E_PAIR", "E_KEY",
               "E_DUP", "E_VALUE", "E_REQUIRED", "E_ORDER")


class LineError(ValueError):
    """A pasted line the indicator would refuse; `code` is one of ERROR_CODES."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _num(value: Any) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    text = f"{float(value):.4f}".rstrip("0").rstrip(".")
    return text if text not in ("", "0") else None  # too small to write: left out, never zero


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
    """The pasteable line, or None when the plan has nothing the indicator would accept."""
    if not plan or plan.get("available") is not True:
        return None
    symbol = str(plan.get("symbol") or "").strip().upper()
    session = str(plan.get("last_closed_session") or "").strip()
    levels = levels_from_plan(plan)
    body = ";".join(f"{key}={levels[key]}" for key in KEYS if key in levels)
    line = f"{VERSION}|{symbol}|{session}|{body}"
    return line if check_line(line) == "" else None  # never write a line the indicator refuses


def _valid_date(text: str) -> bool:
    if not _DATE_RE.fullmatch(text):
        return False
    try:
        date(int(text[:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        return False
    return True


def _out_of_order(lv: dict[str, float]) -> bool:
    pdh, pdl = lv["PDH"], lv["PDL"]
    return (pdh < pdl
            or ("PDC" in lv and not pdl <= lv["PDC"] <= pdh)
            or ("PWH" in lv and "PWL" in lv and lv["PWH"] < lv["PWL"])
            or ("BINV" in lv and lv["BINV"] >= pdh)
            or ("SINV" in lv and lv["SINV"] <= pdl))


def parse_line(line: str) -> dict[str, Any]:
    """Parse a pasted line exactly as the Pine indicator does; raises LineError(code)."""
    text = str(line or "")
    for ch in STRIPPED:  # removed anywhere, as Pine's str.replace_all does
        text = text.replace(ch, "")
    if not text:
        raise LineError("E_EMPTY")
    if len(text) > MAX_LINE:
        raise LineError("E_LENGTH")
    if text.count("|") != 3:
        raise LineError("E_FORMAT")
    version, raw_symbol, session, body = text.split("|")
    if version != VERSION:
        raise LineError("E_VERSION")
    symbol = raw_symbol.upper()
    if not _SYMBOL_RE.fullmatch(raw_symbol) or symbol in BLOCKED_SYMBOLS:
        raise LineError("E_SYMBOL")
    if not _valid_date(session):
        raise LineError("E_DATE")
    levels: dict[str, float] = {}
    for pair in body.split(";"):
        if not pair:
            continue
        if pair.count("=") != 1:
            raise LineError("E_PAIR")
        key, raw = pair.split("=")
        if key not in KEYS:
            raise LineError("E_KEY")
        if key in levels:
            raise LineError("E_DUP")
        if not _VALUE_RE.fullmatch(raw):
            raise LineError("E_VALUE")
        value = float(raw)
        if not 0 < value <= MAX_VALUE:
            raise LineError("E_VALUE")
        levels[key] = value
    if "PDH" not in levels or "PDL" not in levels:
        raise LineError("E_REQUIRED")
    if _out_of_order(levels):
        raise LineError("E_ORDER")
    return {"version": VERSION, "symbol": symbol, "session": session, "levels": levels}


def check_line(line: str) -> str:
    """The parser's error code for a line, or "" when it is valid."""
    try:
        parse_line(line)
    except LineError as exc:
        return exc.code
    return ""


def telegram_lines_message(plans: dict[str, Any], *, session_date: str, limit: int = 40) -> str | None:
    """One owner-private Telegram HTML message with a copyable line per available plan.

    Each line sits in <code> so a tap copies it. Plans without a valid line, or
    with a measurement session after `session_date`, are skipped, never padded.
    Returns None when there is nothing to send.
    """
    lines = []
    for symbol in sorted(plans or {}):
        plan = plans[symbol] or {}
        line = plan.get("tradingview_levels") or pine_levels_line(plan)
        if not line or check_line(line):
            continue
        if parse_line(line)["session"] > str(session_date):  # never a line from a later session
            continue
        lines.append(f"<code>{html.escape(line)}</code>")  # the line names its symbol
        if len(lines) >= limit:
            break
    if not lines:
        return None
    head = (f"📐 <b>سطور مؤشر غازي رادار على TradingView</b> — جلسة {html.escape(session_date)}\n"
            "اضغط على السطر لنسخه، ثم الصقه في إعدادات المؤشر «مستويات غازي رادار» على شارت الرمز نفسه.\n"
            "المستويات من آخر جلسة مكتملة على مصدر الرادار، وتصلح للجلسة التالية لها فقط، "
            "وقد تختلف قليلًا عن بيانات TradingView. عرض وتنبيه فقط، وليست توصية.")
    text = head + "\n\n" + "\n\n".join(lines)
    while len(text) > 4000 and len(lines) > 1:  # Telegram limit; drop whole lines, never cut one
        lines.pop()
        text = head + "\n\n" + "\n\n".join(lines)
    return text
