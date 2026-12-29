"""Owner-private options hunter on the Alpaca indicative chains (research and watch, never execution).

Underlyings: SPXW and NDXP weeklies (0-7 DTE), SPY and QQQ, the owner's leaders (GOOG and GOOGL as two
classes) and batch 2 (IWM and the secondary list), 0-60 DTE.
Per contract: two-sided indicative quote, spread, day volume, prior-session open interest (Trading API),
Vol/OI, IV and greeks when Alpaca supplies them, strike concentration -> the existing option_explosion
score, best per DTE bucket, and one class (EARLY_WATCH / UNUSUAL_ACTIVITY / CONFIRMED_BY_AVAILABLE_DATA /
EXTENDED / REJECTED, options_radar.alpaca_chain.classify) with its reasons.

Delivery: the owner's private chat as scheduled digests (DIGESTS below) of the contracts currently in
UNUSUAL_ACTIVITY or CONFIRMED_BY_AVAILABLE_DATA; nothing about any alert is stored (no dedupe state).
The public log carries coverage counts only.
Messages say "indicative": not an OPRA quote, not an execution price; buyer/seller intent is unknown.
"""
from __future__ import annotations

import json
import math
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import requests

from options_radar import activity_context as activity
from options_radar import alpaca_chain as ac
from options_radar import black76 as b76
from options_radar import occ, session_evidence
from options_radar import parity_reference as pr
from options_radar import run_window as rw
from options_radar import tg_layout as ui
from options_radar.output_policy import decide
from options_radar.telegram_ar import LRM, rtl_line

NY = ZoneInfo("America/New_York")
DATA = "https://data.alpaca.markets"
TRADING = ("https://paper-api.alpaca.markets", "https://api.alpaca.markets")
INDEX_WEEKLIES = ("SPXW", "NDXP")
CORE = ("SPY", "QQQ", "NVDA", "TSLA", "AMD", "MU", "MSFT", "META", "GOOG", "GOOGL", "AAPL", "AMZN", "AVGO", "BABA")
# Batch 2 (owner, PHASE 4: expand in batches within quota): the most liquid remaining ETF and the existing
# secondary list. GOOG and GOOGL are separate share classes with separate chains, never merged.
BATCH_2 = ("IWM", "NFLX", "PLTR", "JPM", "COST", "ORCL", "QCOM", "XOM")
UNDERLYINGS = (*CORE, *BATCH_2)
ALERT_CLASSES = ("UNUSUAL_ACTIVITY", "CONFIRMED_BY_AVAILABLE_DATA")


def _get(url: str, params: dict[str, Any], headers: dict[str, str]) -> tuple[int, Any]:
    try:
        r = requests.get(url, params=params, headers=headers, timeout=25)
        return r.status_code, (r.json() if r.status_code == 200 else None)
    except (requests.RequestException, ValueError):
        return -1, None


def chain(underlying: str, until: str, headers: dict[str, str], *, audit: dict | None = None) -> tuple[dict[str, Any], int]:
    snaps, token, pages = {}, None, 0
    if audit is not None:
        audit['snapshots_complete'] = False
    for _ in range(15):
        params = {"feed": "indicative", "limit": 1000, "expiration_date_lte": until, **({"page_token": token} if token else {})}
        code, body = _get(f"{DATA}/v1beta1/options/snapshots/{underlying}", params, headers)
        if code != 200 or not isinstance(body, dict):
            break
        pages += 1
        batch = body.get("snapshots")
        if not isinstance(batch, dict):
            break
        snaps.update(batch)
        prior, token = token, body.get("next_page_token")
        if token and token == prior:  # a provider token loop is an incomplete chain, never a complete one
            break
        if not token:
            if audit is not None:
                audit["snapshots_complete"] = True
            break
    return snaps, pages


def open_interest(underlying: str, until: str, headers: dict[str, str], *, audit: dict | None = None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if audit is not None:
        audit['contracts_complete'] = False
        audit['contracts_empty'] = False
    # Index weeklies are listed under the index, not under their root: SPXW contracts carry underlying SPX.
    # Probe 2026-12-08 (run 48004170678): underlying_symbols=SPXW -> 0 contracts; root_symbol=SPXW -> the
    # whole 7-day chain with OI. NDXP has no inventory under any filter (provider gap, not pagination).
    selector = {"root_symbol": underlying} if underlying in INDEX_WEEKLIES else {"underlying_symbols": underlying}
    empty_listing = False
    for base in TRADING:
        token = None
        for _ in range(10):
            params = {**selector, "expiration_date_lte": until, "limit": 10000,
                      **({"page_token": token} if token else {})}
            code, body = _get(f"{base}/v2/options/contracts", params, headers)
            if code != 200 or not isinstance(body, dict):
                break
            batch = body.get("option_contracts")
            if not isinstance(batch, list):
                break
            prior = token
            for c in batch:
                # The official contract fields (strike_price, type, expiration_date, size) win over the symbol.
                out[str(c.get("symbol"))] = {k: c.get(k) for k in (
                    "open_interest", "open_interest_date", "strike_price", "type", "expiration_date", "size",
                    "multiplier", "root_symbol", "underlying_symbol")}
            token = body.get("next_page_token")
            if token and token == prior:  # token loop: incomplete inventory
                break
            if not token:
                if out and audit is not None:
                    audit["contracts_complete"] = True
                empty_listing = empty_listing or not out
                break
        # A host that answered with its whole listing (even an empty one) accepted the key: the other host would
        # refuse it (paper keys get 401 on the live host), so it is not asked. Only a failed host falls through.
        if out or empty_listing:
            break
    if audit is not None:
        # Empty only when no host returned a contract and one host read its whole listing: the provider lists
        # none. A failed page never counts as empty.
        audit["contracts_empty"] = empty_listing and not out
    return out


def underlying_changes(headers: dict[str, str], *, context=None) -> dict[str, float]:
    """An IEX day move is corroboration only during XNYS hours, against the prior session."""
    code, body = _get(f"{DATA}/v2/stocks/snapshots", {"symbols": ",".join(UNDERLYINGS), "feed": "iex"}, headers)
    if code != 200 or not isinstance(body, dict):
        return {}
    return fresh_moves(body, datetime.now(timezone.utc), context=context)


def fresh_moves(body: dict[str, Any], at: datetime, *, context=None) -> dict[str, float]:
    try:
        import exchange_calendars as xcals

        calendar = xcals.get_calendar("XNYS")
        day = at.astimezone(NY).date().isoformat()
        if not calendar.is_session(day):
            return {}
        start = calendar.session_open(day).to_pydatetime()
        if not start <= at < calendar.session_close(day).to_pydatetime():
            return {}
        previous = calendar.previous_session(day).date()
    except (ImportError, ValueError, TypeError, LookupError, OverflowError, OSError):  # missing calendar evidence cannot confirm a direction
        return {}
    out = {}
    for sym, snap in body.items():
        if sym not in UNDERLYINGS or not isinstance(snap, dict):
            continue
        try:
            trade, bar = snap["latestTrade"], snap["prevDailyBar"]
            price, close = trade["p"], bar["c"]
            stamp, prior = (datetime.fromisoformat(str(item["t"]).replace("Z", "+00:00"))
                            for item in (trade, bar))
            if (not all(type(x) in (float, int) and math.isfinite(x) and x > 0 for x in (price, close))
                    or stamp.tzinfo is None or prior.tzinfo is None or prior.astimezone(NY).date() != previous
                    or stamp < start or not 0 <= (at - stamp).total_seconds() <= 300):
                continue
            move = (price / close - 1) * 100
            if math.isfinite(move):
                out[sym] = move
                if context is not None:
                    day_bar = snap.get("dailyBar")
                    vw = (day_bar.get("vw") if isinstance(day_bar, dict)
                          and activity.same_day(day_bar.get("t"), at) else None)
                    context[sym] = {"price": price, "trade_time": stamp, "vwap": vw,
                                    "pressure": activity.range_pressure(day_bar, at),
                                    "previous": previous.isoformat(), "start": start,
                                    "close": calendar.session_close(day).to_pydatetime()}
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    return out


def activity_fields(row: dict[str, Any]) -> tuple[str, ...]:
    """Private context only. Ratios compare contracts in this snapshot, never historical flow."""
    if "peer_multiple" not in row:
        return ()
    ratio = row["peer_multiple"]
    change = row.get("underlying_change_pct")
    origin = "الصندوق" if row["underlying"] in ("SPY", "QQQ", "IWM") else "السهم"
    move = f"{origin} IEX {change:+.2f}%" if change is not None else "حركة الأصل غير موثقة"
    volume = f"الحجم {ratio:.1f}× وسيط الفئة" if ratio is not None else "لا وسيط للحجم"
    return move, volume, f"الفرق {row['spread_pct'] * 100:.1f}%"


def activity_evidence(row: dict[str, Any]) -> str:
    return " • ".join(activity_fields(row))


def model_greeks(rows: list[dict[str, Any]], snaps_by: dict[str, dict], now: datetime) -> dict[str, str]:
    """Black-76 Greeks on the parity forward for SPXW/NDXP rows the provider left without Greeks, in place.

    Settlement: weeklies are PM-settled at the 16:00 New York close of expiry day, so time to expiry runs
    to that instant. Rate 0 (0-7 DTE: discounting moves a weekly premium by well under the indicative
    spread; stated, not hidden). One forward per root/expiry, only when the parity gates pass (status OK).
    Returns root:expiry -> forward status (log-safe: statuses only, no value).
    """
    from datetime import date as _date

    statuses: dict[str, str] = {}
    for root in INDEX_WEEKLIES:
        snaps = snaps_by.get(root) or {}
        for expiry in sorted({r["expiry"] for r in rows if r["root"] == root}):
            exp_close = datetime.combine(_date.fromisoformat(expiry), datetime.min.time(), NY).replace(hour=16)
            years = (exp_close - now).total_seconds() / (365 * 86400)
            if years <= 0:
                continue
            # Every parity leg must itself be fresh by our clock (not only the newest leg of the pair set).
            legs = pr.fresh_only(snaps, now, pr.MAX_AGE_S)
            fwd = pr.implied_forward(legs, root=root, expiry=_date.fromisoformat(expiry), years_to_expiry=years)
            statuses[f"{root}:{expiry}"] = fwd.get("status")
            if fwd.get("status") != "OK":
                continue
            try:
                age = (now - datetime.fromisoformat(fwd["quotes_as_of"])).total_seconds()
            except (KeyError, TypeError, ValueError):
                age = -1
            if not 0 <= age <= pr.MAX_AGE_S:
                statuses[f"{root}:{expiry}"] = "STALE_OR_FUTURE_PARITY"
                continue
            for r in rows:
                if r["root"] == root and r["expiry"] == expiry and r.get("delta") is None:
                    try:
                        quote_age = (now - datetime.fromisoformat(str(r["quote_time"]).replace("Z", "+00:00"))).total_seconds()
                    except (KeyError, TypeError, ValueError):
                        continue
                    if not 0 <= quote_age <= pr.MAX_AGE_S:
                        continue
                    g = b76.greeks(premium=r["mid"], forward=fwd["forward"], strike=r["strike"], years=years,
                                   rate=0.0, call=r["type"] == "CALL")
                    if g["status"] == "OK":
                        r.update(iv=g["iv"], delta=g["delta"], gamma=g["gamma"], vega=g["vega"], theta=g["theta"],
                                 greeks_source=b76.SOURCE, forward_basis="IMPLIED_FORWARD_NOT_CASH_INDEX")
    return statuses


def session_state(now: datetime) -> dict[str, Any]:
    """The regular session from the XNYS calendar (holidays, early closes). Fails closed: when the
    calendar cannot be read nothing is treated as live (`in_session` False, the day itself unknown)."""
    try:
        from options_radar.market_clock import market_clock_state

        s = market_clock_state(now)
        close = datetime.fromisoformat(s.regular_close) if s.regular_close else None
    except Exception:  # noqa: BLE001 - any calendar fault means "not in session", never a guessed session
        return {"in_session": False, "is_session_day": None, "close": None, "calendar": "UNAVAILABLE"}
    return {"in_session": bool(s.is_regular_open), "is_session_day": bool(s.is_session), "close": close,
            "calendar": "XNYS"}


def dte_anchor(now: datetime, close: datetime | None) -> date:
    """Today's contracts settle at the close (13:00 New York on an early close): DTE then counts from the
    next calendar day. Without a close (no session today, or no calendar) 16:00 New York is used."""
    ny = now.astimezone(NY)
    after = now >= close if close is not None else ny.hour >= 16
    return ny.date() + timedelta(days=1 if after else 0)


def attach_flow(selected, headers, at):
    """One bounded IEX request for up to six underlying symbols. Omit failed or incomplete inputs."""
    symbols = list(dict.fromkeys(r["underlying"] for r in selected if r.get("owner_context")))[:6]
    if not symbols:
        return
    from options_radar import owner_flow
    from scripts.build_daily_plan import _sessions

    try:
        sessions = _sessions(at, 18)[-10:]
        if not sessions:
            return
        response = requests.get(f"{DATA}/v2/stocks/bars", headers=headers, timeout=(3, 6),
                                allow_redirects=False, params={
                                    "symbols": ",".join(symbols), "timeframe": "5Min", "feed": "iex",
                                    "start": sessions[0][0].isoformat(), "end": at.isoformat(),
                                    "limit": 10000, "sort": "desc", "adjustment": "split"})
        if response.status_code != 200:
            return
        body = response.json()
        if not isinstance(body, dict) or body.get("next_page_token") or not isinstance(body.get("bars"), dict):
            return
    except (requests.RequestException, ValueError, TypeError, KeyError, OverflowError):
        return
    for symbol in symbols:
        try:
            flow = owner_flow.from_iex(body["bars"].get(symbol, []), sessions, at)
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
            continue
        for row in selected:
            if row.get("owner_context") and row["underlying"] == symbol:
                row["owner_context"]["flow"] = flow


def hunt(env: dict[str, str], now: datetime, *, keep_in_budget: bool = False) -> dict[str, Any]:
    """`keep_in_budget` (paper session only) keeps the in-budget rows in memory; the digest never sets it."""
    headers = {"APCA-API-KEY-ID": env["ALPACA_API_KEY"].strip(), "APCA-API-SECRET-KEY": env["ALPACA_SECRET_KEY"].strip()}
    session = session_state(now)
    today = dte_anchor(now, session["close"])
    in_session = session["in_session"]
    rows: list[dict[str, Any]] = []
    snaps_by: dict[str, dict] = {}
    pages: dict[str, int] = {}
    rejects: dict[str, int] = {}
    gamma_contexts = []
    from options_radar import spx_runtime as gamma_runtime

    for underlying in (*INDEX_WEEKLIES, *UNDERLYINGS):
        until = (today + timedelta(days=7 if underlying in INDEX_WEEKLIES else 60)).isoformat()
        audit: dict = {}
        snaps, pages[underlying] = chain(underlying, until, headers, audit=audit)
        snaps_by[underlying] = snaps
        metadata = open_interest(underlying, until, headers, audit=audit)
        got = ac.rows(snaps, today=today, open_interest=metadata, rejects=rejects)
        if underlying in INDEX_WEEKLIES:
            gamma_contexts.append(gamma_runtime.context(underlying, snaps, metadata, audit, datetime.now(timezone.utc)))
        rows.extend({**r, "underlying": underlying} for r in got)
    stocks = {}
    changes = underlying_changes(headers, context=stocks) if in_session else {}
    # A scan starting before an early close may finish outside the session.
    observed_at = max(now, datetime.now(timezone.utc))
    in_session = in_session and session_state(observed_at)["in_session"]
    if not in_session:
        changes = {}
    index_forwards = model_greeks(rows, snaps_by, observed_at)
    cover = ac.coverage(snaps_by, rows, rejects, pages)
    cover["index_forwards"] = index_forwards
    window = session_evidence.bounds(observed_at) if in_session else None
    if in_session:
        rows = session_evidence.screened(rows, snaps_by, observed_at, window, stocks)
        in_session = window is not None
    medians = ac.group_medians(rows, ac.bucket_key)
    for row in rows:
        median = medians.get(ac.bucket_key(row))
        row["peer_multiple"] = row["volume"] / median if median else None
        row["underlying_change_pct"] = changes.get(row["underlying"])
    peer_medians = ac.group_medians(rows, ac.peer_key)  # shadow H-C1: measured in the log, never sent
    peer_voi = ac.group_median_voi(rows, ac.peer_key)  # shadow H-C2: measured in the log, never sent
    ranked = ac.rank(rows)
    for items in ranked.values():
        for r in items:
            try:
                age = (observed_at - datetime.fromisoformat(str(r["quote_time"]).replace("Z", "+00:00"))).total_seconds()
                if age < 0:
                    age = None
            except (TypeError, ValueError):
                age = None
            r["quote_age_s"] = age
            r["class"], r["class_reasons"] = ac.classify(
                r, bucket_median_volume=medians.get(ac.bucket_key(r), 0.0),
                underlying_change_pct=changes.get(r["underlying"]), quote_age_s=age, in_session=in_session)
    from options_radar import budget_screen
    from options_radar.paper_session import not_moved_yet

    budget = budget_screen.screen(
        rows, contracts_seen=cover["contracts_seen"], at=observed_at, in_session=in_session,
        classify_row=lambda r, age: ac.classify(
            r, bucket_median_volume=medians.get(ac.bucket_key(r), 0.0),
            underlying_change_pct=changes.get(r["underlying"]), quote_age_s=age, in_session=in_session),
        shadow_classify_row=lambda r, age: ac.classify(
            r, bucket_median_volume=peer_medians.get(ac.peer_key(r), 0.0),
            underlying_change_pct=changes.get(r["underlying"]), quote_age_s=age, in_session=in_session),
        extra_shadows={"shadow_peer_band_voi": lambda r, age: ac.classify(
            r, bucket_median_volume=peer_medians.get(ac.peer_key(r), 0.0),
            underlying_change_pct=changes.get(r["underlying"]), quote_age_s=age, in_session=in_session,
            voi_vs_peers=True, peer_median_voi=peer_voi.get(ac.peer_key(r)))},
        before_move=lambda r: not_moved_yet({**r, "underlying_change_pct": changes.get(r["underlying"])}),
        keep_in_budget=keep_in_budget)
    for r in budget.get("in_budget_rows") or []:
        r["underlying_change_pct"] = changes.get(r["underlying"])
    if in_session and stocks:
        selected = [r for group in ranked.values() for r in group]
        selected.extend(budget.get("today_0dte", []))
        selected.extend(budget.get("later", []))
        activity.attach(selected, rows, snaps_by, stocks, observed_at)
        if not keep_in_budget and all(decide("alpaca_iex", use, env).allowed for use in ("fetch", "compute")):
            priority = [*budget.get("today_0dte", []), *budget.get("later", []), *pick(ranked, None)]
            attach_flow(priority, headers, observed_at)
    return {"session_bounds": window, "ranked": ranked, "coverage": cover, "freshness": ac.freshness(rows, observed_at), "in_session": in_session,
            "calendar": session["calendar"], "gamma_contexts": gamma_contexts, "budget": budget}


def public_diagnostics(result: dict[str, Any]) -> dict[str, Any]:
    """Log-safe: gamma status and reason per index root, and the budget funnel's stage counts. No value,
    no contract, no level."""
    budget = result.get("budget") or {}
    contexts = result.get("gamma_contexts") or []
    return {"gamma": {c["root"]: f"{c.get('status')}:{c.get('reason') or '-'}" for c in contexts},
            "gamma_gate": {c["root"]: gate for c in contexts if (gate := gamma_gate_counts(c))},
            # research shadow (options_radar/gamma_coverage_shadow.py): counts and coverage ratios only
            "gamma_shadow": {c["root"]: c["coverage_shadow"] for c in contexts if isinstance(c.get("coverage_shadow"), dict)},
            "budget_funnel": budget.get("funnel"), "activity_shadow": budget.get("activity_shadow")}


def gamma_gate_counts(context: dict[str, Any]) -> dict[str, Any] | None:
    """Which part of the gamma quality gate a root failed: contract counts in the ±5% band only (no strike, price,
    level or exposure). eligible = band contracts with OI not known to be zero; valid = OI dated the prior session
    and a gamma from a two-sided quote with a relative spread of 25% or less; no_gamma = the rest of those with good
    OI (zero bid, wide or stale quote). Coverage must reach 95% with no missing or stale OI."""
    keys = ("eligible", "valid", "missing_oi", "stale_oi")
    if not all(isinstance(context.get(k), int) and not isinstance(context.get(k), bool) for k in keys):
        return None
    eligible, valid, missing, stale = (context[k] for k in keys)
    return {"eligible": eligible, "valid": valid, "missing_oi": missing, "stale_oi": stale,
            "no_gamma": max(eligible - valid - missing - stale, 0),
            "coverage": (valid * 1000 // eligible) / 1000 if eligible else None}  # floored: 0.9458 never reads 0.95


MAX_CARDS = 5  # a scheduled digest shows the best five; /options shows more on demand
BUDGET_USD = (200.0, 300.0)  # the owner's per-contract budget band (indicative cost = ask x contract size)
CLASS_ICON = {"CONFIRMED_BY_AVAILABLE_DATA": "🔷", "UNUSUAL_ACTIVITY": "🔶", "EARLY_WATCH": "👀", "EXTENDED": "⏳"}
GREEKS_SRC = {"model_black76_forward": " (نموذج Black-76 على الآجل الضمني)"}


def contract_name(r: dict[str, Any]) -> str:
    """NFLX — CALL 620; an index root keeps its listing name: SPX (SPXW) — PUT 6,800."""
    root = str(r.get("root") or "")
    index = occ.INDEX_ROOTS.get(root)
    label = f"{index} ({root})" if index and index != root else root
    return f"{label} — {r['type']} {occ.strike_text(r['strike'])}"


def indicative_cost(r: dict[str, Any]) -> float | None:
    """ask x shares per contract from the contracts endpoint; None when the size is unknown (never 100 assumed)."""
    size = r.get("contract_size")
    try:
        return float(r["ask"]) * float(size) if size and r.get("ask") else None
    except (TypeError, ValueError):
        return None


def budget_ar(cost: float | None) -> str:
    lo, hi = BUDGET_USD
    if cost is None:
        return "حجم العقد غير معروف"
    if cost < lo:
        return "أقل من نطاق 200–300$"
    return "✅ ضمن نطاق 200–300$" if cost <= hi else "أعلى من نطاق 200–300$"


def age_ar(seconds: float | None) -> str:
    """This contract's own quote age: 42 ث / 7 د / 3 س; unknown is said, never guessed."""
    if seconds is None:
        return "غير معروف"
    if seconds < 90:
        return f"{seconds:.0f} ث"
    return f"{seconds / 60:.0f} د" if seconds < 5400 else f"{seconds / 3600:.0f} س"


def _quote_age(r: dict[str, Any], now: datetime | None) -> str:
    """At send time when `now` is given (the decision-time age otherwise)."""
    from options_radar.budget_screen import quote_age_s

    return age_ar(quote_age_s(r, now) if now is not None else r.get("quote_age_s"))


def line(r: dict[str, Any], now: datetime | None = None) -> str:
    """One contract card: the human contract name first, the raw OCC symbol last."""
    cost = indicative_cost(r)
    oi = f"{int(r['open_interest']):,}" if r.get("open_interest") else "غير متاح"
    if r.get("delta") is not None and r.get("iv"):
        greeks = ui.line(f"⚡ دلتا: {r['delta']:+.2f}", f"IV: {r['iv'] * 100:.0f}%{GREEKS_SRC.get(r.get('greeks_source'), '')}")
    else:
        greeks = ui.field("⚡ Greeks", "غير متاحة")
    raw = f"الرمز الخام: {ui.code(r['contract'])}" + (" • السترايك من الرمز" if r.get("strike_source") == "symbol" else "")
    return ui.block(
        ui.subject(f"{contract_name(r)}{LRM}"),
        ui.line(f"📅 انتهاء: {ui.day_ar(r['expiry'])}", ui.days_left_ar(int(r["dte"]))),
        ui.field(f"{CLASS_ICON.get(r['class'], '•')} الحالة", ac.CLASS_AR[r["class"]]),
        ui.line(f"💵 عرض/طلب: {r['bid']:.2f} / {r['ask']:.2f}", f"سبريد {r['spread_pct'] * 100:.0f}%",
                f"عمر العرض {_quote_age(r, now)}"),
        *([ui.line(activity_evidence(r))] if "peer_multiple" in r else []),
        ui.line(f"📦 حجم: {int(r['volume']):,}", f"OI: {oi}"),
        greeks,
        ui.line(f"💰 تكلفة تقريبية: {ui.usd(cost) if cost is not None else '—'}", budget_ar(cost)),
        ui.field("🧩 السبب", "؛ ".join(ui.reason_ar(x) for x in r["class_reasons"][:2])),
        *(ui.line(item) for item in activity.describe(r, now)),
        rtl_line(raw),
    )


def compact_line(r: dict[str, Any], now: datetime | None = None) -> str:
    """Mobile digest: identity and cost first; full raw identifier and Greeks remain on /options."""
    cost = indicative_cost(r)
    oi = f"{int(r['open_interest']):,}" if r.get("open_interest") is not None else "—"
    reason = "؛ ".join(ui.reason_ar(x) for x in r["class_reasons"][:2])
    return ui.block(
        ui.subject(f"{contract_name(r)}{LRM}"),
        ui.line(f"انتهاء: {ui.day_ar(r['expiry'])}", ui.days_left_ar(int(r["dte"]))),
        ui.line(f"الطلب {r['ask']:.2f}", f"التكلفة {ui.usd(cost) if cost is not None else 'غير متاحة'}"),
        ui.line(f"العرض {r['bid']:.2f}", f"الفرق {r['spread_pct'] * 100:.1f}%", f"حجم {int(r['volume']):,}"),
        ui.line(f"OI {oi}", ac.CLASS_AR[r["class"]], f"عمر العرض {_quote_age(r, now)}"),
        ui.field("السبب", reason),
    )


def pick(ranked: dict[str, list[dict[str, Any]]], only: tuple[str, ...] | None) -> list[dict[str, Any]]:
    """Confirmed before unusual, then one per expiry bucket in turn, so no single horizon fills the digest."""
    order = ("CONFIRMED_BY_AVAILABLE_DATA", "UNUSUAL_ACTIVITY", "EARLY_WATCH", "EXTENDED")
    out = []
    for cls in order:
        queues = [[r for r in items if r["class"] == cls and (not only or cls in only)] for items in ranked.values()]
        while any(queues):
            for q in queues:
                if q:
                    out.append(q.pop(0))
    return out


STAGE_AR = {"scanned": "فُحصت", "two_sided": "عرض ثنائي", "screenable": "مؤهلة للفحص",
            "in_budget": "ضمن الميزانية", "with_activity": "بحالة نشاط"}
STAGES = tuple(STAGE_AR)
DECISION_AR = {"WAIT": "قرار: انتظار — لا عقد يجتاز كل البوابات الآن",
               "HISTORICAL": "خارج الجلسة: العروض تاريخية، لا مرشح راهن",
               "CANDIDATES": "مرشحون للمتابعة (ليس تأكيد دخول)"}


def budget_blocks(b: dict[str, Any], now: datetime, compact: bool = False) -> list[str]:
    """The budget research screen: the funnel counts, the decision, then 0DTE today apart from later expiries."""
    lo, hi = b["budget_usd"]
    f = b["funnel"]
    head = [ui.subject(f"🎯 فرز ميزانية {lo:,.0f}–{hi:,.0f}$ (بحثي)"),
            ui.line(*(f"{STAGE_AR[s]} {f[s]:,}" for s in ("scanned", "two_sided", "screenable"))),
            ui.line(*(f"{STAGE_AR[s]} {f[s]:,}" for s in ("in_budget", "with_activity"))),
            rtl_line(DECISION_AR[b["decision"]] + (f" (توقف عند: {STAGE_AR[b['stopped_at']]})"
                                                   if b.get("stopped_at") else ""))]
    blocks = [ui.block(*head)]
    if compact:
        return blocks
    for title, rows in (("اليوم 0DTE", b["today_0dte"]), ("انتهاءات لاحقة", b["later"])):
        if rows:
            blocks.append(ui.block(rtl_line(f"<b>{title}</b>")))
            blocks.extend(compact_line(r, now) for r in rows)
    return blocks


# The digest's activity word is about this snapshot only (cross-sectional), never a claim about timing.
ACTIVITY_AR = {"CONFIRMED_BY_AVAILABLE_DATA": "نشاط إرشادي", "UNUSUAL_ACTIVITY": "غير اعتيادي",
               "EARLY_WATCH": "مرتفع في اللقطة", "EXTENDED": "ممتد"}
STATUS_AR = {"WAIT": "انتظار — لا عقد اجتاز حد العمر والفرق والميزانية",
             "HISTORICAL": "خارج الجلسة — لقطة تاريخية، لا مرشح راهن",
             "CANDIDATES": "مراقبة فقط — ضمن الميزانية، ليس تأكيد دخول"}
DIGEST_NOTE = ("رصد لا توصية؛ أسعار Alpaca إرشادية غير تنفيذية وليست OPRA؛ OI من الجلسة السابقة؛ "
               "اتجاه الصفقة غير معروف.")


TYPE_MARK = {"CALL": "🟢", "PUT": "🔴"}
STALE_QUOTE_S = 900


def expiry_short(r: dict[str, Any]) -> str:
    """ينتهي اليوم (0DTE) / ينتهي غداً / ينتهي 18 ديسمبر: the date, never a guessed weekday."""
    dte = int(r["dte"])
    if dte <= 1:
        return ui.days_left_ar(dte)
    d = date.fromisoformat(str(r["expiry"])[:10])
    return f"ينتهي {d.day} {ui.MONTHS_AR[d.month - 1]}"


def card_status(r: dict[str, Any], now: datetime | None) -> str:
    """The activity word for this snapshot; a quote older than 15 minutes at send time is said first."""
    from options_radar.budget_screen import quote_age_s

    word = ACTIVITY_AR.get(r["class"], ac.CLASS_AR.get(r["class"], str(r["class"])))
    age = quote_age_s(r, now) if now is not None else r.get("quote_age_s")
    return f"عرض قديم ({age_ar(age)}) · {word}" if age is not None and age > STALE_QUOTE_S else word


def card_fields(r: dict[str, Any], now: datetime | None, short: bool = False) -> tuple[str, tuple[str, str, str]]:
    """The two-line contract card: who (type mark, symbol, type, strike), then cost • expiry • status.
    short drops the words "التكلفة" and "ينتهي" for the one-line overflow list under labelled cards."""
    cost = r.get("cost_usd") if r.get("cost_usd") is not None else indicative_cost(r)
    first = f"{TYPE_MARK.get(str(r.get('type')), '•')} {contract_name(r).replace(' — ', ' · ')}"
    if short:
        price = ui.usd(cost) if cost is not None else "تكلفة غير متاحة"
        second = (price, expiry_short(r).removeprefix("ينتهي "), card_status(r, now))
    else:
        second = (f"التكلفة {ui.usd(cost) if cost is not None else 'غير متاحة'}", expiry_short(r), card_status(r, now))
    return first, second


def card_lines(r: dict[str, Any], now: datetime | None, short: bool = False) -> tuple[str, str]:
    first, second = card_fields(r, now, short)
    return first, " • ".join(second)


def budget_card(r: dict[str, Any], now: datetime):
    """Separate watch status from cost, expiry and optional evidence."""
    from options_radar.tg_message import Card

    first, (cost, expiry, status) = card_fields(r, now)
    rows = [(cost, expiry, status)]
    if evidence := activity_fields(r):
        move, volume, spread = evidence
        rows.extend([(f"{LRM}{move}{LRM}", spread), (volume,)])
    return Card(subject=f"{LRM}{first}{LRM}", rows=tuple(rows))


def digest_message(result: dict[str, Any], now: datetime, only: tuple[str, ...] | None = ALERT_CLASSES):
    """The scheduled digest as one typed message: the budget decision is read first (WAIT is the status when
    no contract passes age, spread and budget), then the candidates, then the rest folded into short lines."""
    from options_radar.budget_screen import quote_age_s
    from options_radar.tg_message import Message

    result = session_evidence.recheck(result, now)
    fresh = result["freshness"]
    age_s = quote_age_s({"quote_time": fresh["newest_quote"]}, now) if fresh.get("newest_quote") else fresh["age_s"]
    b = result.get("budget") or {}
    lo, hi = b.get("budget_usd") or BUDGET_USD
    decision = b.get("decision") or ("CANDIDATES" if result.get("in_session", True) else "HISTORICAL")
    if not result.get("in_session", True):
        decision = "HISTORICAL"
    facts = [f"الميزانية {lo:,.0f}–{hi:,.0f}$", f"أحدث عرض: {'غير متاح' if age_s is None else 'قبل ' + age_ar(age_s)}"]
    if decision == "WAIT" and b.get("stopped_at"):
        facts.append(f"توقف عند: {STAGE_AR[b['stopped_at']]}")
    if result.get("in_session", True) and (age_s is None or age_s > 900):
        facts.append("⚠️ العروض أقدم من 15 دقيقة")
    picks = [*b.get("today_0dte", []), *b.get("later", [])] if decision == "CANDIDATES" else []
    cards = tuple(budget_card(r, now) for r in picks)
    shown = {r["contract"] for r in picks}
    others = [r for r in pick(result["ranked"], only) if r["contract"] not in shown]
    sections = []
    # Single explanatory block, preserving the existing order, budget and notification policy.
    if result.get("in_session") and decision == "CANDIDATES":
        for r in picks:
            details = activity.describe(r, now)
            if details:
                sections.append((f"🔎 قراءة النشاط • {contract_name(r)} • {r['expiry']}", details))
                break
    if others:
        lines = []
        for r in others[:MAX_CARDS]:
            lines.append(" — ".join(card_lines(r, now, short=True)))
            if evidence := activity_evidence(r):
                lines.append(evidence)
        if len(others) > MAX_CARDS:
            lines.append(f"و{len(others) - MAX_CARDS} عقود أخرى — /options")
        sections.append(("نشاط لافت خارج فرز الميزانية", tuple(lines)))
    if b.get("funnel"):
        f = b["funnel"]
        sections.append(("مراحل الفرز", tuple(" • ".join(f"{STAGE_AR[s]} {f[s]:,}" for s in part)
                                            for part in (STAGES[:3], STAGES[3:]))))
    extra: tuple[str, ...] = ()
    if result.get("gamma_contexts"):
        from options_radar.spx_runtime import compact_context

        extra = tuple(compact_context(c) for c in result["gamma_contexts"])
    return Message(icon="🔎", kind="رادار العقود", at=now, data_kind="بيانات إرشادية", status=STATUS_AR[decision],
                   status_facts=tuple(facts), cards=cards, sections=tuple(sections), actions=("/options", "/gamma"),
                   disclaimer=DIGEST_NOTE, extra_html=extra)


def render(result: dict[str, Any], now: datetime, only: tuple[str, ...] | None = None,
           limit: int = MAX_CARDS, compact: bool = False) -> list[str]:
    if compact:
        from options_radar.tg_message import to_html

        return to_html(digest_message(result, now, only))
    result = session_evidence.recheck(result, now)
    fresh, cover = result["freshness"], result["coverage"]
    from options_radar.budget_screen import quote_age_s

    # the newest quote's age at `now` (the send time), not at collection: chains take many seconds
    age_s = quote_age_s({"quote_time": fresh["newest_quote"]}, now) if fresh.get("newest_quote") else fresh["age_s"]
    stale = age_s is None or age_s > 900
    age = "غير متاح" if age_s is None else f"قبل {age_ar(age_s)}"
    if not result.get("in_session", True):
        warn = [rtl_line("⚠️ <b>خارج الجلسة — العروض لقطة تاريخية، لا تأكيد</b>")]
    else:
        warn = [rtl_line("⚠️ <b>العروض أقدم من 15 دقيقة</b>")] if stale else []
    head = "\n".join([ui.title("🔎", "رصد عقود"), rtl_line(ui.times(now)),
                      ui.line(f"📊 مؤهل: {cover.get('eligible', 0):,}", f"أحدث عرض: {age}")] + warn)
    chosen = pick(result["ranked"], only)
    blocks = [(compact_line if compact else line)(r, now) for r in chosen[:limit]]
    if len(chosen) > limit:
        blocks.append(ui.block(rtl_line(f"➕ و{len(chosen) - limit} عقود أخرى مؤهلة — اطلبها بالأمر /options")))
    if not blocks:
        blocks.append(ui.block(rtl_line("لا عقود مؤهلة بنشاط جوهري الآن.")))
    if result.get("budget"):
        blocks.extend(budget_blocks(result["budget"], now, compact=compact))
    if result.get("gamma_contexts"):
        from options_radar.spx_runtime import compact_context

        blocks.extend(ui.block(compact_context(c)) for c in result["gamma_contexts"])
    return ui.pack(blocks, head, ui.note("رصد لا توصية؛ أسعار Alpaca إرشادية غير تنفيذية وليست OPRA؛ "
                                         "OI من الجلسة السابقة؛ اتجاه الصفقة غير معروف."))


# Scheduled digests (audit, RELEASE GATE): no dedupe state is stored anywhere, so options alerts are a
# digest at fixed New York times, always sent (also when nothing qualifies, so neither the message nor
# the run reveals whether anything did). Each window sends once (run history, options_radar/run_window).
# /options answers on demand at any time.
DIGESTS = ((10, 15), (11, 30), (13, 0), (14, 30), (15, 30))
DIGEST_WINDOW_MIN = 25


def digest_window(now: datetime) -> datetime | None:
    ny = now.astimezone(NY)
    for h, m in DIGESTS:
        start = ny.replace(hour=h, minute=m, second=0, microsecond=0)
        if start <= ny < start + timedelta(minutes=DIGEST_WINDOW_MIN):
            return start
    return None


def scheduled_watch(result, at):
    """A single short, gated digest. Full research remains available on demand."""
    from options_radar import watch_quality as wq
    from options_radar.tg_message import Card, Message, to_html

    cards = []
    for row in wq.shortlist(result, at):
        first, (cost, expiry, status) = card_fields(row, at)
        move = row.get("underlying_change_pct")
        underlying = f"الأصل IEX {LRM}{move:+.2f}%{LRM}" if move is not None else "حركة الأصل غير متحققة"
        cards.append(Card(subject=f"{LRM}{first}{LRM}", rows=(
            (cost, expiry),
            (f"عمر العرض {age_ar(row['quote_age_s'])}", f"الفرق {row['spread_pct']:.1%}"),
            (underlying, status),
        )))
    if not cards:
        return []
    message = Message(icon="🔎", kind="رادار العقود", at=at, data_kind="أسعار إرشادية غير تنفيذية",
                      status=STATUS_AR["CANDIDATES"],
                      status_facts=(f"الميزانية {BUDGET_USD[0]:.0f}–{BUDGET_USD[1]:.0f}$",
                                    "صفقات العقود متأخرة 15 دقيقة"),
                      cards=tuple(cards), actions=("/options", "/gamma"),
                      disclaimer="رصد لا توصية. عروض Alpaca إرشادية وليست OPRA. راجع التسعير لدى الوسيط.")
    return to_html(message)


def main() -> int:
    from options_radar.output_policy import deliver_private
    from scripts.telegram_transport import get_chat, send_html_message

    env = dict(os.environ)
    if not all(decide(source, use, env).allowed for source in ("alpaca_iex", "alpaca_indicative_options")
               for use in ("fetch", "compute")) or not env.get("ALPACA_API_KEY"):
        print("options hunter: NOT_AUTHORIZED_OR_NO_KEYS")
        return 0
    now = datetime.now(timezone.utc)
    dry = env.get("OPTIONS_HUNTER_DRY_RUN") == "true"
    start = digest_window(now)
    if start is None and not dry:
        print("options hunter: outside the digest windows")
        return 0
    if session_state(now)["is_session_day"] is False and not dry:
        # weekday dispatch on an exchange holiday: no session, so no digest (public calendar fact only)
        print("options hunter: not an XNYS session day: no digest")
        return 0
    if not dry:
        window, prev = rw.previous_success(env, "options-hunter.yml", now, day_start=start - timedelta(hours=8))
        if window == "UNKNOWN":
            print("options hunter: RUN_HISTORY_UNKNOWN: digest skipped (fail safe)")
            return 1  # not a sent digest: the next run in this window must still send it
        if window == "OK" and prev >= start:
            print("options hunter: digest already sent for this window")
            return 0
    result = hunt(env, now)
    # Public log: aggregate counts and statuses only (coverage, freshness, the budget funnel's stage counts, the
    # activity-rule tallies, the gamma status and reason per index root). No contract, price, level, ranking
    # or decision: those go to the owner's Telegram only.
    print("options hunter:", json.dumps({"coverage": result["coverage"], "freshness": result["freshness"],
                                         "in_session": result["in_session"], "calendar": result["calendar"],
                                         **public_diagnostics(result)}))
    # quote ages and the message time are measured when the digest is rendered for sending, not at run start
    sent_at = datetime.now(timezone.utc)
    messages = scheduled_watch(result, sent_at)
    if dry:
        render(result, sent_at, only=ALERT_CLASSES, compact=True)  # also check the research view
        print("options hunter: private render validated (dry run)")
        print("options hunter: run complete (dry run)")
        return 0
    statuses = rw.send_in_order(messages, lambda text: deliver_private(
        text, sources=["alpaca_iex", "alpaca_indicative_options"], env=env, get_chat=get_chat,
        send=lambda t, chat: send_html_message(t, chat_id=chat)))
    print("options hunter: digest cycle complete")
    return rw.exit_code(statuses)


if __name__ == "__main__":
    raise SystemExit(main())
