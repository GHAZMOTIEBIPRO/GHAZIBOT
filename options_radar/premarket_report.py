"""Owner-private pre-open report: session-relative slots and Arabic Telegram messages.

Slots follow the XNYS session of the day (New York time, DST and holidays from the
calendar, never fixed Riyadh offsets):
  EARLY  due 08:30 New York, window until 09:00
  FINAL  due 09:00 New York, window until the 09:30 open
A run outside both windows sends nothing. A send later than LATE_AFTER past the due time
is labelled late in the message and in the delivery marker; a slot whose window passed
with no run is recorded as MISSED, never sent afterwards.

Messages are built only from options_radar.premarket_map maps (computed once). Order:
1. summary: date, slot, data time, coverage, SPX/NDX status, index funds, every leader as
   one row (symbol, reference, frames, state, next levels) or its unavailable reason;
2. detailed cards: index funds first, then up to five WATCH names (none are forced).
Each message stays under Telegram's limit and is split only between rows.
"""
from __future__ import annotations

import html
import math
import re
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from options_radar import owner_flow
from options_radar.analysis_card import scope_ar
from options_radar.telegram_ar import LRM, check_html, date_ar, rtl_line

NY = ZoneInfo("America/New_York")
SLOTS = (("EARLY", (8, 30), (9, 0)), ("FINAL", (9, 0), (9, 30)))
LATE_AFTER = timedelta(minutes=10)
MAX_CHARS = 3900
SLOT_AR = {"EARLY": "التقرير المبكر قبل الافتتاح", "FINAL": "التقرير النهائي قبل الافتتاح"}
TREND_ARROW = {"UP": "↑", "DOWN": "↓", "MIXED": "↔"}
FRAME_SHORT = (("daily", "يومي"), ("1h", "ساعة"), ("15m", "15د"), ("5m", "5د"))
POSITION_AR = {"ABOVE_CALL_TRIGGER": "فوق محفز CALL قبل الافتتاح — يلزم تأكيد بعد الافتتاح",
               "BELOW_PUT_TRIGGER": "تحت محفز PUT قبل الافتتاح — يلزم تأكيد بعد الافتتاح",
               "INSIDE_WAIT_BAND": "داخل نطاق الانتظار"}
DOT = " • "
INDEX_BLOCKED_AR = "SPX / NDX: لا مصدر مرخص للقيمة النقدية؛ SPY وQQQ صناديق مستقلة وليست بديلًا عن المؤشر."


def _at(day: datetime, hm: tuple[int, int]) -> datetime:
    return day.astimezone(NY).replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)


def slot_for(now: datetime, session_today: bool) -> dict[str, Any] | None:
    """The slot whose window contains `now` (New York time) on a session day, else None."""
    if not session_today:
        return None
    for name, due, until in SLOTS:
        due_at, end_at = _at(now, due), _at(now, until)
        if due_at <= now < end_at:
            return {"slot": name, "due_at": due_at.isoformat(), "window_end": end_at.isoformat(),
                    "late": now - due_at > LATE_AFTER, "late_minutes": int((now - due_at).total_seconds() // 60)}
    return None


def missed_slots(now: datetime, session_today: bool, done: set[str]) -> list[str]:
    """Slots whose window has fully passed today without a delivered report."""
    if not session_today:
        return []
    return [name for name, _, until in SLOTS if now >= _at(now, until) and name not in done]


def _p(value: Any) -> str:
    return f"{float(value):,.2f}" if isinstance(value, (int, float)) and not isinstance(value, bool) else "—"


def _sym(symbol: str) -> str:
    return f"<b>{html.escape(symbol)}</b>{LRM}"


def _frames(m: dict[str, Any]) -> str:
    if m.get("intraday_validated") is not True:
        return "جودة الأطر اللحظية غير متحققة"
    frames = m.get("frames") or {}
    return " ".join(f"{label}{TREND_ARROW.get(frames.get(k), '؟')}" for k, label in FRAME_SHORT)


# Reasons arrive in English from daily_plan / analysis_card / premarket_map and the bar provider. The
# message is Arabic: known reasons are translated with their own numbers and dates (no new facts); an
# unrecognised reason is not printed raw, it points to /map where the full record is shown.
_REASON_AR = (
    (re.compile(r"^fewer than two completed daily sessions$"), lambda m: "أقل من جلستين يوميتين مكتملتين"),
    (re.compile(r"^fewer than (\d+) completed daily bars$"), lambda m: f"أقل من {m.group(1)} شمعة يومية مكتملة"),
    (re.compile(r"^stale: last daily bar (\S+) is not the last closed session (\S+)$"),
     lambda m: f"بيانات قديمة: آخر شمعة يومية {m.group(1)} وآخر جلسة مغلقة {m.group(2)}"),
    (re.compile(r"^prior-session levels unavailable$"), lambda m: "مستويات الجلسة السابقة غير متاحة"),
    (re.compile(r"^ATR14 unavailable \(fewer than (\d+) completed sessions\)$"),
     lambda m: f"ATR14 غير متاح: أقل من {m.group(1)} جلسة مكتملة"),
    (re.compile(r"^daily bar quality checks did not pass$"), lambda m: "الشموع اليومية لم تجتز فحوص الجودة"),
    (re.compile(r"^provider supplies no completed bars for this frame$"), lambda m: "المزود لا يقدم شموعاً مكتملة لهذا الفريم"),
    (re.compile(r"^no completed reading$"), lambda m: "لا قراءة مكتملة"),
    (re.compile(r"^not fetched within the run's time budget$"), lambda m: "لم يُجلب ضمن مهلة التشغيل"),
    (re.compile(r"^no bars$"), lambda m: "لا شموع لهذا الرمز"),
    (re.compile(r"^DATA_USE_PERMISSION_REQUIRED$"), lambda m: "استخدام البيانات غير مأذون بعد (موافقة المالك مطلوبة)"),
    (re.compile(r"^ACCOUNT_CREDENTIALS_NOT_CONFIGURED$"), lambda m: "مفاتيح حساب المزود غير مضبوطة"),
    (re.compile(r"^NO_CLOSED_SESSION$"), lambda m: "لا جلسة مغلقة بعد"),
    (re.compile(r"^needs (\d+) completed bars for EMA(\d+) and its slope, has (\d+)$"),
     lambda m: f"يلزم {m.group(1)} شمعة مكتملة لـ EMA{m.group(2)} وميله، والمتاح {m.group(3)}"),
)


REASON_EMPTY_AR = "سبب غير معروف"
REASON_PUSHED_FALLBACK_AR = "تعذّر الحساب (التفاصيل في /map)"
REASON_ON_DEMAND_FALLBACK_AR = "سبب غير مصنّف، نصّه الأصلي:"


def unavailable_reason_ar(reason: Any, *, on_demand: bool = False) -> str:
    """The unavailable reason in Arabic, as PLAIN text (the caller escapes it; unlike tg_layout.reason_ar, which
    returns HTML). An unrecognised reason is never printed raw: a pushed row points to /map; on demand (/map
    itself) the caller shows the raw reason escaped right after this text."""
    text = str(reason or "").strip()
    if not text:
        return REASON_EMPTY_AR
    for pattern, fmt in _REASON_AR:
        m = pattern.match(text)
        if m:
            return fmt(m)
    return REASON_ON_DEMAND_FALLBACK_AR if on_demand else REASON_PUSHED_FALLBACK_AR


def _instrument(m: dict[str, Any]) -> str:
    symbol = m["symbol"]
    benchmark = {"SPY": "SPX", "QQQ": "NDX", "IWM": "RUT", "DIA": "DJI"}.get(symbol)
    return _sym(symbol) + (f" صندوق يتتبع {benchmark}" if benchmark else "")


def _evidence(m: dict[str, Any]) -> str:
    if m.get("breakout_volume_confirmed") is True:
        return "تجاوز المستوى بحجم مؤكد في الشموع"
    return "لا تأكيد بالحجم"


def row(m: dict[str, Any]) -> str:
    """Two short lines per symbol; an unavailable symbol keeps its row with the reason."""
    if m.get("state") == "NO_DATA":
        return rtl_line(f"{_sym(m['symbol'])} — لا بيانات: {html.escape(unavailable_reason_ar(m.get('reason')))}")
    ref = m["reference"]
    gap = f" ({ref['gap_pct']:+.2f}%)" if isinstance(ref.get("gap_pct"), (int, float)) else ""
    return "\n".join([rtl_line(f"{_instrument(m)} {_p(ref['price'])}{gap}{DOT}{m['state_ar']}{DOT}{_frames(m)}"),
                      rtl_line(f"   CALL فوق {_p(m['call']['trigger'])}{DOT}PUT تحت {_p(m['put']['trigger'])}{DOT}{_evidence(m)}")])


def _targets(side: dict[str, Any], methods: bool = False) -> list[str]:
    """Pushed cards: one line of targets. On demand (/map): one target per line with how it was measured."""
    targets = side.get("targets") or []
    if not targets:
        return ["لا هدف مقاس بعد المحفز"]
    if methods:
        return [f"{t['name']} {_p(t['value'])} ({t['method_ar']})" for t in targets]
    return [DOT.join(f"{t['name']} {_p(t['value'])}" for t in targets)]


def card(m: dict[str, Any], methods: bool = False) -> str:
    """The full map of one symbol, one fact group per line (mobile); methods=True names each target's method."""
    ref, pd, call, put = m["reference"], m["prior_day"], m["call"], m["put"]
    lines = [
        f"{_instrument(m)} — {m['state_ar']}",
        f"{_frames(m)}{DOT}{_evidence(m)}",
        POSITION_AR[m["position"]],
        f"المرجع {_p(ref['price'])}{DOT}{ref['type_ar']}، {html.escape(ref['time_ar'])}",
        f"أمس {html.escape(str(pd['date']))}: قمة {_p(pd['high'])}{DOT}قاع {_p(pd['low'])}{DOT}ATR14 {_p(m['atr14'])}",
        f"🟢 CALL فوق {_p(call['trigger'])}{DOT}إبطال {_p(call['invalidation'])}",
        *(f"   {x}" for x in _targets(call, methods)),
        f"🔴 PUT تحت {_p(put['trigger'])}{DOT}إبطال {_p(put['invalidation'])}",
        *(f"   {x}" for x in _targets(put, methods)),
        f"⏸ انتظار {_p(m['wait_band']['low'])} – {_p(m['wait_band']['high'])}{DOT}الأطر المتوافقة {m['aligned_frames']}/4",
    ]
    flow = owner_flow.lines(m.get("owner_flow") or {})
    if flow:
        lines.extend(["شموع مكتملة متأخرة • ضغط سعري لا يحدد هوية المتداول", *flow])
    sr = m.get("levels_sr") or {}
    parts = [f"{word} {_p(sr[key]['value'])} ({sr[key]['basis_ar']})"
             for key, word in (("resistance", "مقاومة"), ("support", "دعم")) if sr.get(key)]
    if parts:
        lines.append(DOT.join(parts))
    return "\n".join(rtl_line(x) for x in lines)


TRIGGER_RULE_AR = "التنبيه المبكر: إغلاق 5د خلف المحفز بحجم ≥1.5×؛ التأكيد بإغلاق 30د؛ طريقة كل هدف في /map."


def pack_items(items: list[tuple[list[str], str]], header: str) -> list[tuple[str, list[str]]]:
    """Like _pack, but each message keeps the ids of the items it carries (for per-message ledgers)."""
    out: list[tuple[str, list[str]]] = []
    current, ids = header, []
    for item_ids, block in items:
        candidate = f"{current}\n{block}"
        if len(candidate) > MAX_CHARS and current != header:
            out.append((current, ids))
            candidate, ids = f"{header} (تابع)\n{block}", []
        current = candidate
        ids = ids + list(item_ids)
    out.append((current, ids))
    for text, _ in out:
        if len(text) > 4096:
            raise ValueError("a single block exceeds Telegram's limit")
        check_html(text)
    return out


def _pack(blocks: list[str], header: str) -> list[str]:
    """Greedy packing of whole blocks; a continuation message repeats a short header."""
    messages, current = [], header
    for block in blocks:
        candidate = f"{current}\n{block}"
        if len(candidate) > MAX_CHARS and current != header:
            messages.append(current)
            candidate = f"{header} (تابع)\n{block}"
        current = candidate
    messages.append(current)
    for text in messages:
        if len(text) > 4096:
            raise ValueError("a single block exceeds Telegram's limit")
        check_html(text)
    return messages


INDEX_NAME = {"SPXW": "SPX", "NDXP": "NDX"}
FORWARD_STATUS_AR = {"OK": "جودة مطابقة مقبولة", "LOW_QUALITY": "جودة مطابقة منخفضة — لا يُعتمد",
                     "TOO_FEW_VALID_STRIKES": "عروض حديثة غير كافية", "NO_PAIRED_QUOTES": "لا عروض متقابلة",
                     "UNAVAILABLE": "غير متاح الآن"}


def index_reference_lines(forwards: dict[str, dict[str, Any]] | None) -> list[str]:
    """SPX/NDX as an implied forward from SPXW/NDXP parity: never the cash index, never a level source."""
    lines = []
    for root, f in (forwards or {}).items():
        name = INDEX_NAME.get(root, root)
        status = f.get("status") or "UNAVAILABLE"
        if status == "OK" and f.get("forward"):
            lines.append(f"{name}: آجل ضمني ≈ {f['forward']:,.2f} من تكافؤ {root} {f['expiry']} "
                         f"(نصف السبريد {f['half_spread_bp']} نقطة أساس، {f['strikes_used']} سترايك) — "
                         "ليس المؤشر النقدي ولا تُشتق منه مستويات نقدية")
        else:
            lines.append(f"{name}: الآجل الضمني — {FORWARD_STATUS_AR.get(status, status)}")
    return lines


MAIN_WATCHES = 5  # the main pre-open message carries the best five; the rest by name, details in message two


def render(maps: dict[str, dict[str, Any]], *, slot: dict[str, Any], now: datetime, session_date: str,
           index_funds: tuple[str, ...], detail_symbols: list[str], fetched: int, attempted: int,
           changed_since_early: int | None = None, index_forwards: dict[str, dict[str, Any]] | None = None) -> list[str]:
    from options_radar import tg_layout as ui

    as_of = sorted({str(m.get("data_as_of")) for m in maps.values() if m.get("data_as_of")})
    scopes = sorted({scope_ar(m.get("feed_scope")) for m in maps.values() if m.get("feed_scope")})
    head = "\n".join([ui.title("🌅", SLOT_AR[slot["slot"]]), rtl_line(f"{date_ar(session_date)}{DOT}{ui.clock_ny(now)}")]
                     + ([rtl_line(f"⚠️ <b>متأخر {slot['late_minutes']} دقيقة عن موعده</b>")] if slot.get("late") else []))
    blocks = [ui.block(rtl_line("<b>📊 المؤشرات</b>"),
                       rtl_line("أسعار الأصل متأخرة 16 دقيقة على الأقل. الكول والبوت سيناريوهات للأصل، لا تدفقات عقود."), *(row(maps[s]) for s in index_funds if s in maps),
                       *(rtl_line(x) for x in (index_reference_lines(index_forwards) or [INDEX_BLOCKED_AR])))]
    lead = leadership(maps)
    if lead:
        blocks.append(ui.block(*lead))
    leaders = [s for s in maps if s not in index_funds]
    watch = [s for s in leaders if maps[s].get("state") in ("CALL_WATCH", "PUT_WATCH")]
    order = sorted(leaders, key=lambda s: (s not in watch, detail_symbols.index(s) if s in detail_symbols else 999))
    top, rest = order[:MAIN_WATCHES], order[MAIN_WATCHES:]
    blocks.append(ui.block(rtl_line("<b>🎯 أبرز الرموز</b>"), *(row(maps[s]) for s in top)))
    if rest:
        by_state: dict[str, list[str]] = {}
        for s in rest:
            by_state.setdefault(maps[s].get("state_ar") or "لا بيانات", []).append(f"{s}{LRM}")
        blocks.append(ui.block(*(rtl_line(f"{k}: {'، '.join(v)}") for k, v in by_state.items()),
                               rtl_line("التفاصيل: /map ثم الرمز")))
    footer = ui.note(f"مراقبة مشروطة، لا توصية ولا احتمال نجاح؛ شموع مكتملة حتى {html.escape(', '.join(as_of) or 'غير متاح')} "
                     f"(Alpaca {html.escape('; '.join(scopes) or 'غير مسمى')})؛ التغطية {fetched}/{attempted}.")
    summary = ui.pack(blocks, head, footer)
    cards = [ui.block(card(maps[s])) for s in detail_symbols if (maps.get(s) or {}).get("state") not in (None, "NO_DATA")]
    watches = [s for s, m in maps.items() if m.get("state") in ("CALL_WATCH", "PUT_WATCH")]
    if changed_since_early is not None:
        note = (f"تغيّرت منذ التقرير المبكر: {changed_since_early}"
                if changed_since_early else "لا تغيير جوهري منذ التقرير المبكر")
    else:
        note = (f"توافق كامل للأطر الأربعة: {len(watches)}؛ البقية انتظار ولا فرص مفروضة"
                if watches else "لا توافق كامل للأطر الأربعة اليوم؛ لا فرص مفروضة")
    detail_header = "\n".join([ui.title("📋", "البطاقات التفصيلية"), rtl_line(f"{date_ar(session_date)}{DOT}{note}")])
    details = ui.pack(cards, detail_header, ui.note(TRIGGER_RULE_AR + " ليست توصية.")) if cards else []
    if changed_since_early == 0:
        details = [detail_header]
    return summary + details


def chart_caption(m: dict[str, Any]) -> str:
    """Short caption under a chart (Telegram limit 1024): state, reference, the two scenarios."""
    call, put = m["call"], m["put"]

    def first(side: dict[str, Any]) -> str:
        t = (side.get("targets") or [{}])[0]
        return f"{t['name']} {_p(t['value'])}" if t.get("value") else "لا هدف مقاس"

    lines = [f"{_sym(m['symbol'])} — {m['state_ar']} — المرجع {_p(m['reference']['price'])}",
             f"سيناريو CALL: إغلاق 5د بحجم مرتفع فوق {_p(call['trigger'])} ← {first(call)}؛ إبطال {_p(call['invalidation'])}",
             f"سيناريو PUT: إغلاق 5د بحجم مرتفع تحت {_p(put['trigger'])} ← {first(put)}؛ إبطال {_p(put['invalidation'])}",
             "مسار افتراضي مشروط، ليس توصية."]
    text = "\n".join(rtl_line(x) for x in lines)
    check_html(text)
    return text[:1024]


def leadership(maps: dict[str, dict[str, Any]], benchmark: str = "QQQ", n: int = 3) -> list[str]:
    """Who led and who lagged in the prior session relative to the benchmark fund (relative strength,
    from our own bars). Not an index-weight contribution: no authorized weight source is wired yet."""
    reference = maps.get(benchmark) or {}
    bench = reference.get("prior_change_pct")
    if reference.get("state") == "NO_DATA" or type(bench) not in (int, float) or not math.isfinite(bench):
        return []
    rows = [(s, m["prior_change_pct"]) for s, m in maps.items()
            if m.get("state") != "NO_DATA" and m.get("data_as_of") == reference.get("data_as_of")
            and m.get("feed_scope") == reference.get("feed_scope")
            and type(m.get("prior_change_pct")) in (int, float) and math.isfinite(m["prior_change_pct"])
            and s not in (benchmark, "SPY", "QQQ", "IWM", "DIA", "SPX", "NDX")]
    if not rows or n < 1:
        return []
    rows.sort(key=lambda x: -x[1])
    lead = "، ".join(f"{s} {c:+.2f}%" for s, c in rows[:n])
    lag = "، ".join(f"{s} {c:+.2f}%" for s, c in rows[n:][-n:][::-1])
    stronger = sum(c > bench for _, c in rows)
    weaker = sum(c < bench for _, c in rows)
    against = [s for s, c in rows if c * bench < 0 and abs(c) >= 0.5]
    lines = [f"<b>🏆 قيادة الجلسة السابقة</b> (مقابل {html.escape(benchmark)} {bench:+.2f}%؛ قوة نسبية لا أوزان)",
             f"من {len(rows)} سهمًا بنفس التغطية: {stronger} تفوّقت على الصندوق و{weaker} تراجعت عنه.",
             f"الأقوى: {lead}"]
    if lag:
        lines.append(f"الأضعف: {lag}")
    if against:
        lines.append("عكس السوق: " + "، ".join(against[:6]))
    return [rtl_line(html.escape(x) if "<b>" not in x else x) for x in lines]
