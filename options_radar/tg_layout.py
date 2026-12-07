"""BLACK BOX Telegram layout: one visual grammar for every message (mobile first, Arabic first).

Grammar (owner, Telegram UX brief):
  line 1  icon + "BLACK BOX Ω | <message kind>"       - what this is
  line 2  the subject in bold (ticker, CALL 620 ...)  - what it is about
  then    short sections separated by one blank line, at most 2-3 facts per line, labels in Arabic
  last    ONE short note (indicative / not a recommendation) - never repeated per item
English is kept only where it is the name itself: tickers, CALL/PUT, IV, OI, RVOL.
"""
from __future__ import annotations

import html
import re
from datetime import date, datetime
from typing import Any

from options_radar.telegram_ar import MONTHS_AR, NEW_YORK, RIYADH, clock_ar, rtl_line

DOT = " • "
BRAND = "BLACK BOX Ω"


def title(icon: str, kind: str) -> str:
    return rtl_line(f"{icon} <b>{BRAND} | {kind}</b>")


def subject(text: str) -> str:
    return rtl_line(f"<b>{text}</b>")


def line(*parts: str) -> str:
    """One line of up to three short facts joined by a dot; empty parts are dropped."""
    return rtl_line(DOT.join(p for p in parts if p))


def field(label: str, value: str) -> str:
    return rtl_line(f"{label}: {value}")


def note(text: str) -> str:
    return rtl_line(f"ℹ️ <i>{text}</i>")


def code(text: str) -> str:
    return f"<code>{html.escape(str(text))}</code>"


def block(*lines: str) -> str:
    """A section: its lines, preceded by one blank line (the packer keeps a block whole)."""
    return "\n\n" + "\n".join(x for x in lines if x)


def times(moment: datetime) -> str:
    """10:15 ص نيويورك • 6:15 م الرياض"""
    return f"{clock_ar(moment, NEW_YORK)} نيويورك{DOT}{clock_ar(moment, RIYADH)} الرياض"


def clock_ny(moment: datetime) -> str:
    return f"{clock_ar(moment, NEW_YORK)} نيويورك"


def num(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def signed_pct(value: Any, digits: int = 1) -> str:
    try:
        return f"{float(value):+.{digits}f}%"
    except (TypeError, ValueError):
        return "—"


def usd(value: float) -> str:
    return f"{value:,.0f}$"


def day_ar(value: date | str) -> str:
    """15 يناير 2027"""
    d = date.fromisoformat(value) if isinstance(value, str) else value
    return f"{d.day} {MONTHS_AR[d.month - 1]} {d.year}"


def days_left_ar(dte: int) -> str:
    if dte <= 0:
        return "ينتهي اليوم (0DTE)"
    if dte == 1:
        return "ينتهي غداً"
    if dte == 2:
        return "بعد يومين"
    return f"بعد {dte} {'أيام' if dte <= 10 else 'يوماً'}"


_REASONS = (
    (re.compile(r"^Vol/OI ([\d.]+)$"), lambda m: f"الحجم {m.group(1)}× العقود المفتوحة"),
    # the bucket median is the median volume of the contract's maturity/moneyness bucket in the SAME
    # snapshot, not a historical norm: never call it "usual"
    (re.compile(r"^volume ([\d.]+)x bucket median$"), lambda m: f"الحجم {m.group(1)}× وسيط فئته في اللقطة نفسها"),
    (re.compile(r"^underlying ([+-][\d.]+)% in the same direction$"), lambda m: f"الأصل {m.group(1)}% بنفس الاتجاه"),
    (re.compile(r"^mid already >= 2x the prior close.*$"), lambda m: "السعر تضاعف عن إغلاق أمس: الحركة حدثت"),
    (re.compile(r"^outside the session: historical snapshot.*$"), lambda m: "خارج الجلسة: لقطة تاريخية لا تأكيد"),
)


def reason_text(reason: str) -> str:
    """The classifier's English reason in Arabic, as plain text (same numbers, no new facts)."""
    for pattern, fmt in _REASONS:
        m = pattern.match(str(reason))
        if m:
            return fmt(m)
    return str(reason)


def reason_ar(reason: str) -> str:
    """reason_text, escaped for Telegram HTML."""
    return html.escape(reason_text(reason), quote=False)


FLAG_AR = {
    "FLOAT_UNVERIFIED": "الأسهم الحرة غير مؤكدة", "CHASE_RISK": "خطر مطاردة: تحرك كثيراً",
    "RVOL_BELOW_2": "حجم نسبي أقل من 2×", "DOLLAR_LIQUIDITY_BELOW_250K": "سيولة أقل من 250 ألف$",
    "MARKET_CAP_ABOVE_1B": "قيمة سوقية فوق مليار", "PRICE_OUTSIDE_MICROCAP_PROFILE": "السعر خارج نطاق الأسهم الصغيرة",
    "FLOAT_TOO_LARGE_FOR_MICROCAP_HUNTER": "أسهم حرة كبيرة", "reverse_split_recent": "تقسيم عكسي حديث",
}


MAX_CHARS = 3900


def pack(blocks: list[str], header: str, footer: str = "") -> list[str]:
    """Whole blocks into as few messages as fit; every message keeps the header and the one-line footer,
    so each one stands alone; with more than one, each says its page (1/2, 2/2 (تابع)). Raises if a single
    block cannot fit."""
    from options_radar.telegram_ar import check_html

    tail = f"\n\n{footer}" if footer else ""
    messages, body = [], []
    for b in blocks:
        trial = header + "".join(body) + b + tail
        if body and len(trial) > MAX_CHARS:
            messages.append(body)
            body = []
        body.append(b)
    messages.append(body)
    out, n = [], len(messages)
    for i, part in enumerate(messages):
        page = f"صفحة {i + 1}/{n}" + (" (تابع)" if i else "")
        head = header if n == 1 else header + "\n" + rtl_line(f"<i>{page}</i>")
        text = head + "".join(part) + tail
        if len(text) > 4096:
            raise ValueError("a single block exceeds Telegram's limit")
        check_html(text)
        out.append(text)
    return out


def flag_ar(flag: str) -> str:
    return FLAG_AR.get(str(flag), html.escape(str(flag).replace("_", " ").lower()))
