"""Owner-private market scan: universe -> today's movers -> liquidity -> momentum -> setup conditions.

No single endpoint is required. Stages, each reported with its own status:
1. Universe: the account's active, tradable U.S. equities (Alpaca Trading API
   assets) -> FULL_MARKET. If that call fails, a declared LIMITED_LIST
   (index ETFs, the site's watch lists, official-catalyst symbols) plus the
   Alpaca screener's top gainers, top losers and most actives.
2. Today first (IEX snapshots, labelled IEX, ~20 calls for the whole market):
   change vs the prior close. The PREFILTER symbols with the largest absolute
   move (up or down, price >= 1) go on, plus every official-catalyst symbol.
   Fetching history for the whole market first took ~110 sequential calls
   and ran past the job limit (run 42053590350, cancelled at 8 minutes).
   If snapshots are unavailable, history is fetched for at most
   MAX_HISTORY_SYMBOLS of the universe and the shortlist uses liquidity order.
3. Daily history for that subset (batched, consolidated tape when allowed):
   20-session average dollar volume, last close; symbols with too little
   history, a stale last bar, low price or low liquidity are excluded with a
   reason.
4. Shortlist by absolute move (5-minute bars, one feed per symbol): same-time
   relative volume, change, prior-day high and low, and data-quality checks
   (duplicates, pre-market excluded, bars seen vs minutes elapsed, last-bar age).
5. Setup conditions on both sides: explicit booleans; no probability, no
   order, no target.

Official catalysts (public catalyst_watchlist.json) are context only. The
result goes to the owner's personal Telegram chat only
(output_policy.deliver_private). The log and the status carry stage
statuses and fetch success rates only: no symbols, prices or rankings.
Nothing is cached across runs (Alpaca data stays inside the run).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import exchange_calendars as xcals
import pandas as pd

from options_radar.bar_providers import AlpacaBars
from options_radar.discovery_providers import AlpacaScreenerDiscovery
from options_radar.output_policy import deliver_private

PRIOR_SESSIONS = 10
SHORTLIST = 30
PREFILTER = 400            # largest absolute movers from the snapshots that get daily history
MAX_HISTORY_SYMBOLS = 600  # cap when snapshots are unavailable (keeps the job inside its limit)
MIN_PRICE = 1.0
MIN_AVG_DOLLAR_VOLUME = 2_000_000
MIN_DAILY_BARS = 15
SETUP_AR = {"above_prior_day_high": "فوق قمة أمس", "below_prior_day_low": "تحت قاع أمس",
            "same_time_rvol_at_least_2": "حجم نسبي ≥ 2 بنفس الوقت",
            "change_at_least_5pct": "صعود ≥ 5%", "change_at_most_minus_5pct": "هبوط ≥ 5%"}
LIMITED_LIST = ("SPY", "QQQ", "IWM", "DIA", "NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL", "TSLA", "AVGO", "AMD",
                "MU", "ORCL", "BAC", "SOUN", "RGTI", "IONQ", "RKLB", "ASTS", "PLTR", "SOFI", "RGC", "BNAI")


def sessions(now: datetime, days: int = 25) -> list[tuple[datetime, datetime]]:
    cal = xcals.get_calendar("XNYS")
    sched = cal.schedule.loc[str((now - timedelta(days=days)).date()):str(now.date())]
    return [(pd.Timestamp(r["open"]).to_pydatetime(), pd.Timestamp(r["close"]).to_pydatetime())
            for _, r in sched.iterrows() if pd.Timestamp(r["open"]).to_pydatetime() <= now]


def universe(provider: AlpacaBars, catalysts: Any, screener: Any = None, now: datetime | None = None) -> dict[str, Any]:
    assets = provider.assets()
    if assets["status"] == "OK" and assets["symbols"]:
        return {"mode": "FULL_MARKET", "symbols": assets["symbols"], "excluded": assets["excluded"], "status": "OK"}
    extra = [e.get("symbol") for e in (catalysts or {}).get("watchlist") or [] if isinstance(e, dict)]
    found = screener.candidates(now or datetime.now(timezone.utc)) if screener is not None else {"status": "NOT_USED"}
    movers = [c["symbol"] for c in found.get("candidates") or [] if isinstance(c, dict) and c.get("symbol")]
    symbols = list(dict.fromkeys([*LIMITED_LIST, *[s for s in extra if isinstance(s, str)], *movers]))
    return {"mode": "LIMITED_LIST", "symbols": symbols, "excluded": {}, "status": assets["status"],
            "screener": found.get("status"), "screener_symbols": len(movers)}


def _change(snap: dict[str, Any]) -> float | None:
    prev = snap.get("prev_close") or 0.0
    return snap["price"] / prev - 1 if prev > 0 else None


def prefilter(symbols: list[str], snaps: dict[str, Any], keep: list[str]) -> list[str]:
    """Largest absolute moves today (price >= MIN_PRICE), plus symbols that must stay (catalysts)."""
    moved = [(abs(c), s) for s in symbols if (snap := snaps.get(s)) and snap["price"] >= MIN_PRICE
             and (c := _change(snap)) is not None]
    top = [s for _, s in sorted(moved, reverse=True)[:PREFILTER]]
    universe_set = set(symbols)
    return list(dict.fromkeys([*top, *[s for s in keep if s in universe_set]]))


def _dedupe(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    by_time = {r["t"]: r for r in rows}
    return [by_time[t] for t in sorted(by_time)], len(rows) - len(by_time)


def daily_screen(data: dict[str, Any], symbols: list[str], last_closed: datetime) -> tuple[dict[str, Any], dict[str, int]]:
    liquid, excluded = {}, {}

    def drop(reason: str) -> None:
        excluded[reason] = excluded.get(reason, 0) + 1

    for sym in symbols:
        rows, _ = _dedupe(data["bars"].get(sym) or [])
        if not rows:
            drop("NO_DAILY_BARS")
            continue
        if len(rows) < MIN_DAILY_BARS:
            drop("SHORT_HISTORY")
            continue
        if rows[-1]["t"].date() < last_closed.date():
            drop("STALE_LAST_BAR")
            continue
        recent = rows[-20:]
        avg_dollar = statistics.fmean(r["c"] * r["v"] for r in recent)
        if rows[-1]["c"] < MIN_PRICE:
            drop("PRICE_BELOW_1")
            continue
        if avg_dollar < MIN_AVG_DOLLAR_VOLUME:
            drop("LOW_LIQUIDITY")
            continue
        liquid[sym] = {"avg_dollar_volume": avg_dollar, "prior_close": rows[-1]["c"], "prior_high": rows[-1]["h"],
                       "feed": data["feed"].get(sym)}
    return liquid, excluded


def measure(bars: list[dict[str, Any]], sess: list[tuple[datetime, datetime]], cutoff: datetime) -> dict[str, Any]:
    """Momentum facts from completed 5-minute bars of today's session and prior sessions (one feed)."""
    if len(sess) < 2:
        return {"status": "NO_SESSION"}
    today_open, today_close = sess[-1]
    if not today_open <= cutoff:
        return {"status": "SESSION_NOT_STARTED"}
    rows, duplicates = _dedupe(bars)
    done = [b for b in rows if b["t"] + timedelta(minutes=5) <= cutoff]
    regular = [b for b in done if any(o <= b["t"] < c for o, c in sess)]
    today = [b for b in regular if today_open <= b["t"] < today_close]
    if not today:
        return {"status": "NO_COMPLETED_BARS_TODAY"}
    elapsed = today[-1]["t"] + timedelta(minutes=5) - today_open
    prior_volumes, prior_day = [], None
    for open_, close in sess[-1 - PRIOR_SESSIONS:-1]:
        day = [b for b in regular if open_ <= b["t"] < close]
        if day:
            prior_volumes.append(sum(b["v"] for b in day if b["t"] < open_ + elapsed))
            prior_day = day
    if not prior_day:
        return {"status": "NO_PRIOR_SESSION"}
    prior_close, prior_high = prior_day[-1]["c"], max(b["h"] for b in prior_day)
    prior_low = min(b["l"] for b in prior_day)
    last = today[-1]["c"]
    median = statistics.median(prior_volumes) if len(prior_volumes) >= 5 else None
    rvol = round(sum(b["v"] for b in today) / median, 2) if median else None
    last_end = today[-1]["t"] + timedelta(minutes=5)
    return {"status": "OK", "last_bar_end": last_end.isoformat(),
            "change_pct": round((last / prior_close - 1) * 100, 2), "rvol_same_time": rvol,
            "rvol_basis": (f"median of {len(prior_volumes)} prior sessions at the same elapsed time, same feed"
                           if median else "INSUFFICIENT (fewer than 5 prior sessions)"),
            "above_prior_high": last > prior_high, "prior_high": prior_high,
            "below_prior_low": last < prior_low, "prior_low": prior_low, "last": last,
            "quality": {"duplicates_removed": duplicates, "outside_session_excluded": len(done) - len(regular),
                        "bars_today": len(today), "five_minute_slots_elapsed": int(elapsed.total_seconds() // 300),
                        "last_bar_age_min": round((cutoff - last_end).total_seconds() / 60 + 16, 1),
                        "note": "a missing 5-minute bar means no qualifying trade (Alpaca bar rules)"}}


def setup_conditions(m: dict[str, Any]) -> dict[str, bool]:
    """Both sides. The two sides exclude each other, so at most three can be true at once."""
    change = m.get("change_pct") or 0
    return {"above_prior_day_high": bool(m.get("above_prior_high")),
            "below_prior_day_low": bool(m.get("below_prior_low")),
            "same_time_rvol_at_least_2": (m.get("rvol_same_time") or 0) >= 2,
            "change_at_least_5pct": change >= 5,
            "change_at_most_minus_5pct": change <= -5}


def direction(m: dict[str, Any]) -> str:
    change = m.get("change_pct") or 0
    return "UP" if change > 0 else "DOWN" if change < 0 else "FLAT"


EVENT_AR = {
    "GOV_CONTRACT_ACTION": "إجراء عقد حكومي", "MERGER_OR_ACQUISITION": "اندماج أو استحواذ",
    "MATERIAL_AGREEMENT": "اتفاق جوهري", "FDA_APPROVAL": "موافقة دوائية",
    "FDA_SUPPLEMENT": "تحديث دوائي", "IR_GUIDANCE": "توقعات الشركة",
    "IR_M_AND_A": "اندماج أو استحواذ", "IR_FINANCING": "تمويل",
}
NEWS_SLOTS = 10


def news_context(symbol, entry, now):
    """Seven calendar dates, dated issuer events only. No headline injection or sentiment guess."""
    risk = bool(entry.get("dilution_risk") or entry.get("charter_or_reverse_split_review")
                or entry.get("risk_flags"))
    recent = []
    for event in entry.get("catalysts") or []:
        if not isinstance(event, dict) or event.get("symbol") != symbol:
            continue
        kind = str(event.get("kind"))
        if event.get("impact") == "RISK" or kind in {"DILUTION_RISK", "IR_FINANCING"}:
            risk = True
        try:
            day = date.fromisoformat(str(event.get("date")))
            if event.get("first_seen_at") and datetime.fromisoformat(
                str(event["first_seen_at"]).replace("Z", "+00:00")) > now:
                continue
        except (TypeError, ValueError):
            continue
        if kind in EVENT_AR and 0 <= (now.date() - day).days < 7:
            recent.append((day.isoformat(), EVENT_AR[kind]))
    return {"event": max(recent) if recent else None, "risk": risk,
            "dilution": bool(entry.get("dilution_risk") or any(
                isinstance(e, dict) and e.get("symbol") == symbol and e.get("kind") == "DILUTION_RISK"
                for e in entry.get("catalysts") or []))}


def recent_under20(snap, now):
    try:
        age = now - datetime.fromisoformat(snap["trade_time"].replace("Z", "+00:00"))
        return timedelta(0) <= age <= timedelta(minutes=15) and MIN_PRICE <= snap["price"] < 20
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def news_breakout(row, snapshot_ok):
    m = row["momentum"]
    return bool(snapshot_ok and MIN_PRICE <= m["last"] < 20 and row["news"]["event"]
                and not row["news"]["risk"] and m["quality"]["last_bar_age_min"] <= 26
                and m["above_prior_high"] and m["change_pct"] >= 5 and (m["rvol_same_time"] or 0) >= 2)


def run(now: datetime, env: Mapping[str, str], catalysts: Any, *, session: Any = None,
        send_private: Callable[[str], str] | None = None) -> dict[str, Any]:
    status: dict[str, Any] = {"schema": "ghazi.private_scan_status.v2", "checked_at": now.isoformat(),
                              "public_output": "STATUS_ONLY"}
    provider = AlpacaBars(env, now=now, **({"session": session} if session is not None else {}))
    ready = provider.status()
    if ready != "READY":
        return {**status, "status": ready}
    sess = sessions(now)
    if not sess or not sess[-1][0] <= now <= sess[-1][1] + timedelta(minutes=20):
        return {**status, "status": "OUTSIDE_SESSION"}
    timings: dict[str, float] = {}
    clock = time.monotonic()

    def lap(stage: str) -> None:
        nonlocal clock
        timings[stage] = round(time.monotonic() - clock, 2)
        clock = time.monotonic()

    status["stage_seconds"] = timings
    screener = AlpacaScreenerDiscovery(env, **({"session": session} if session is not None else {}))
    uni = universe(provider, catalysts, screener, now)
    status["universe"] = {"mode": uni["mode"], "status": uni["status"]}
    if uni["mode"] == "LIMITED_LIST":
        status["universe"]["screener"] = uni.get("screener")
    lap("universe")
    official = {e.get("symbol"): e for e in (catalysts or {}).get("watchlist") or [] if isinstance(e, dict)}
    snaps = provider.snapshots(uni["symbols"])
    status["snapshots"] = snaps["status"]
    lap("snapshots")
    if snaps["status"] == "OK":
        candidates = prefilter(uni["symbols"], snaps["snapshots"], list(official))
        pick_basis = "absolute change vs prior close (IEX last trade), both directions"
    else:
        candidates = uni["symbols"][:MAX_HISTORY_SYMBOLS]
        pick_basis = "liquidity only (snapshots unavailable)"
    history = provider.multi_bars(candidates, "1d", now - timedelta(days=45), sess[-2][1] + timedelta(minutes=1))
    status["daily_batches"] = {"batches": history["batches"], "failed": history["failed_batches"]}
    lap("daily_history")
    if history["status"] != "OK":
        return {**status, "status": "DAILY_" + history["status"]}
    liquid, excluded = daily_screen(history, candidates, sess[-2][0])
    moves = {}
    if snaps["status"] == "OK":
        moves = {s: _change(snaps["snapshots"][s]) for s in liquid if s in snaps["snapshots"]}
        movers = sorted((s for s, c in moves.items() if c is not None), key=lambda s: abs(moves[s]), reverse=True)
    else:
        movers = sorted(liquid, key=lambda s: liquid[s]["avg_dollar_volume"], reverse=True)
    # Reserve part of the same request budget for rising, news-linked low-priced names.
    context = {s: news_context(s, official.get(s) or {}, now) for s in movers}
    under20 = {s for s in movers if recent_under20(snaps["snapshots"].get(s, {}), now)}
    priority = [s for s in movers if s in under20 and context[s]["event"]
                and not context[s]["risk"] and (moves.get(s) or 0) > 0]
    shortlist = list(dict.fromkeys([*priority[:NEWS_SLOTS], *movers]))[:SHORTLIST]
    minute = provider.multi_bars(shortlist, "5m", sess[-1 - PRIOR_SESSIONS][0], now, batch=10)
    lap("intraday_bars")
    rows, failed = [], 0
    for sym in shortlist:
        m = measure(minute["bars"].get(sym) or [], sess, now - timedelta(minutes=16))
        if m["status"] != "OK":
            failed += 1
            continue
        rows.append({"symbol": sym, "feed": minute["feed"].get(sym), "liquidity": liquid[sym], "momentum": m,
                     "direction": direction(m), "setup": setup_conditions(m),
                     "news": context[sym], "official_catalyst": (official.get(sym) or {}).get("latest_date")})
        rows[-1]["news_breakout"] = news_breakout(rows[-1], sym in under20)
    coverage = {"mode": uni["mode"], "universe": len(uni["symbols"]), "with_snapshots": len(snaps["snapshots"]),
                "history_requested": len(candidates), "with_daily_bars": len(history["bars"]),
                "liquid": len(liquid), "excluded": excluded, "shortlist": len(shortlist), "measured": len(rows),
                "pick_basis": pick_basis, "calls": provider.calls}
    status["fetch_success"] = {"snapshot_symbols_pct": round(100 * len(snaps["snapshots"]) / max(1, len(uni["symbols"])), 1),
                               "daily_symbols_pct": round(100 * len(history["bars"]) / max(1, len(candidates)), 1),
                               "intraday_measured_pct": round(100 * len(rows) / max(1, len(shortlist)), 1)}
    status["calls"] = provider.calls
    if not rows:
        return {**status, "status": "NO_MEASURABLE_CANDIDATES"}
    rows.sort(key=lambda r: (r["news_breakout"], not r["news"]["risk"], sum(r["setup"].values()), r["momentum"].get("rvol_same_time") or 0), reverse=True)
    text = message(rows, coverage)
    delivery = send_private(text) if send_private else "NOT_ATTEMPTED"
    return {**status, "status": "MEASURED", "delivery": delivery, "_private": {"rows": rows, "coverage": coverage,
                                                                               "message": text}}


EXCLUDE_AR = {"NO_DAILY_BARS": "بلا شموع يومية", "SHORT_HISTORY": "تاريخ قصير", "STALE_LAST_BAR": "آخر شمعة قديمة",
              "PRICE_BELOW_1": "سعر أقل من 1$", "LOW_LIQUIDITY": "سيولة منخفضة"}
MAX_ROWS = 5  # the message carries the five strongest setups; the count of the rest is stated


def message(rows: list[dict[str, Any]], coverage: dict[str, Any]) -> str:
    from options_radar import tg_layout as ui
    from options_radar.telegram_ar import LRM, rtl_line

    excl = "، ".join(f"{EXCLUDE_AR.get(k, k.replace('_', ' ').lower())} {v}"
                     for k, v in sorted(coverage["excluded"].items())) or "لا شيء"
    scope = "السوق كامل" if coverage["mode"] == "FULL_MARKET" else "قائمة محدودة (تعذر جلب قائمة السوق)"
    pick = ("أكبر تغير مطلق صعوداً وهبوطاً" if coverage["pick_basis"].startswith("absolute")
            else "السيولة فقط (لقطات اليوم غير متاحة)")
    head = "\n".join([
        ui.line("🛰 <b>GHAZI MASTER Ω | فحص السوق الخاص</b>"),
        ui.line(f"اختراقات دون 20$ مع حدث حديث ضمن العينة: {sum(bool(r.get('news_breakout')) for r in rows)}"),
        ui.line(f"📊 {scope}: {coverage['universe']:,}", f"بلقطة اليوم: {coverage.get('with_snapshots', 0):,}"),
        ui.line(f"سيولة كافية: {coverage['liquid']:,}", f"مختصرة: {coverage['shortlist']}", f"مقاسة: {coverage['measured']}"),
        ui.line(f"تاريخ يومي: {coverage['with_daily_bars']}/{coverage.get('history_requested', 0)}", f"الاختيار: {pick}"),
        ui.field("الاستبعاد", excl)])
    note = ui.note("شموع 5د مكتملة أقدم من 16 دقيقة؛ استخدام شخصي لا يُعاد نشره؛ الشروط وصف لا احتمال نجاح ولا أمر تداول.")
    # one message: when the rows do not fit, fewer are shown and the count of the rest is stated (never cut)
    for shown in range(min(MAX_ROWS, len(rows)), -1, -1):
        parts = ui.pack(_row_blocks(rows, shown, ui, rtl_line, LRM), head, note)
        if len(parts) == 1:
            return parts[0]
    raise ValueError("the scan header alone exceeds one Telegram message")


def _bar_time(value: Any) -> str:
    """'11:35 ص الرياض' (display time is Riyadh); the raw value when it is not a timestamp."""
    from options_radar.telegram_ar import RIYADH, clock_ar, parse_time

    moment = parse_time(str(value))
    return f"{clock_ar(moment, RIYADH)} الرياض" if moment else str(value)


def _row_blocks(rows: list[dict[str, Any]], shown: int, ui: Any, rtl_line: Any, LRM: str) -> list[str]:
    blocks = []
    for r in rows[:shown]:
        m, s_ = r["momentum"], r["setup"]
        met = [SETUP_AR.get(k, k) for k, v in s_.items() if v]
        arrow = {"UP": "▲ صاعد", "DOWN": "▼ هابط"}.get(r.get("direction"), "—")
        context = r.get("news") or {}
        event = context.get("event")
        warning = ("⚠ خطر تخفيف الملكية" if context.get("dilution") else
                   "⚠ راجع الإفصاح ومخاطر التمويل أو الإدراج" if context.get("risk") else "")
        blocks.append(ui.block(
            ui.line("🔎 اختراق دون 20$ مع حدث حديث") if r.get("news_breakout") else "",
            ui.subject(f"{r['symbol']}{LRM} • {arrow} • {m['change_pct']}%"),
            ui.line(f"إغلاق 5د: {m['last']:.3f}$",
                    f"متوسط التداول اليومي: {r['liquidity']['avg_dollar_volume'] / 1e6:.1f} مليون $")
            if "liquidity" in r else "",
            ui.line(warning) if warning else "",
            ui.line(f"حدث رسمي: {event[1]} • {event[0]} • الأثر غير محسوم") if event else "",
            ui.line(f"RVOL بنفس الوقت: {m['rvol_same_time'] or 'غير كافٍ'}",
                    "حجم كل البورصات" if r["feed"] == "sip" else "حجم IEX فقط"),
            ui.line(f"قمة أمس: {m['prior_high']}", f"قاع أمس: {m.get('prior_low', '—')}",
                    f"آخر شمعة {_bar_time(m['last_bar_end'])}"),
            ui.field("الشروط المتحققة", "، ".join(met) if met else "لا شيء"),
            ui.field("محفز رسمي", str(r["official_catalyst"])) if r.get("official_catalyst") and not event else ""))
    if len(rows) > shown:
        blocks.append(ui.block(rtl_line(f"➕ و{len(rows) - shown} رموز أخرى مقاسة")))
    return blocks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalysts", type=Path)
    parser.add_argument("--status-output", type=Path, required=True)
    args = parser.parse_args()
    try:
        catalysts = json.loads(args.catalysts.read_text(encoding="utf-8")) if args.catalysts else None
    except (OSError, ValueError):
        catalysts = None
    from scripts.telegram_transport import get_chat, send_html_message

    def send_private(text: str) -> str:
        return deliver_private(text, sources=["alpaca_iex"], env=os.environ, get_chat=get_chat,
                               send=lambda body, chat: send_html_message(body, chat_id=chat))

    result = run(datetime.now(timezone.utc), os.environ, catalysts, send_private=send_private)
    result.pop("_private", None)  # private rows never leave the process
    args.status_output.parent.mkdir(parents=True, exist_ok=True)
    args.status_output.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Private scan:", json.dumps({k: result.get(k) for k in ("status", "delivery", "universe", "snapshots",
                                                                   "fetch_success", "stage_seconds", "calls")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
