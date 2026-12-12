"""Owner-private, 0DTE research context. No execution, persisted results or public values."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from options_radar import (
    black76,
    gamma_coverage_shadow,
    gamma_sweep,
    occ,
    parity_reference,
    spx_intelligence_shadow,
    tg_layout,
)

NY = ZoneInfo("America/New_York")
ROOTS = {"SPX": "SPXW", "NDX": "NDXP"}
MAX_AGE = 120
SWEEP_STEP = {"SPXW": 0.5, "NDXP": 1.0}  # index points per grid step (Edge-GEX-Lab SPEC steps)


def _session(now):
    from scripts.build_daily_plan import calendar_facts

    facts = calendar_facts(now)
    day = facts.get("today") or {}
    # Early-close settlement needs its own venue calendar verification.
    if not day or day.get("early_close"):
        return None
    local = now.astimezone(NY)
    if not day["open_new_york"] <= local.strftime("%H:%M") < day["close_new_york"]:
        return None
    prior = facts.get("last_closed_session")
    if not prior or prior >= day["date"]:
        return None
    return local.date(), local.replace(hour=16, minute=0, second=0, microsecond=0), prior


def context(root, snapshots, metadata, audit, now):
    """All calculations are local to this call and the current root's expiry."""
    base = {"root": root, "status": "INSUFFICIENT_EVIDENCE", "research_only": True,
            "call_wall": None, "put_wall": None, "gamma_flip": None}
    session = _session(now)
    if session is None:
        return {**base, "reason": "OUTSIDE_REGULAR_SESSION"}
    expiry, close, expected = session
    if root in ROOTS.values() and audit.get("snapshots_complete") and audit.get("contracts_empty"):
        # every page was read and the provider lists no contract (and so no OI) for this root
        return {**base, "reason": "NO_CONTRACT_INVENTORY"}
    if root not in ROOTS.values() or not all(audit.get(k) for k in ("snapshots_complete", "contracts_complete")):
        return {**base, "reason": "INCOMPLETE_PAGINATION"}
    years = (close - now).total_seconds() / (365 * 86400)
    if years <= 0:
        return {**base, "reason": "OUTSIDE_REGULAR_SESSION"}
    identities = {}
    for symbol in set(snapshots) | set(metadata):
        p = occ.parse(symbol)
        if p and p["root"] == root and p["expiry"] == expiry and not p["adjusted"]:
            identities[symbol] = p
    if not identities:
        return {**base, "reason": "NO_0DTE"}
    fresh = parity_reference.fresh_only({s: snapshots.get(s) for s in identities}, now, MAX_AGE)
    forward = parity_reference.implied_forward(fresh, root=root, expiry=expiry, years_to_expiry=years)
    if forward.get("status") != "OK" or not forward.get("forward"):
        return {**base, "reason": "FORWARD_QUALITY"}
    ref = forward["forward"]
    rows, shadow_rows = [], []
    for symbol, p in identities.items():
        if abs(p["strike"] / ref - 1) > 0.05 + 1e-12:
            continue
        api = metadata.get(symbol)
        if not isinstance(api, dict):
            return {**base, "reason": "INVENTORY_MISMATCH"}
        ident = occ.resolve(symbol, api)
        if not ident or ident.get("symbol_mismatch") or ident["adjusted"]:
            return {**base, "reason": "INVENTORY_MISMATCH"}
        gamma = iv = None
        q = parity_reference._quote(fresh.get(symbol, {}))
        if q and q[1] <= 0.25:
            g = black76.greeks(premium=q[0], forward=ref, strike=ident["strike"], years=years,
                               rate=0.0, call=ident["type"] == "CALL")
            gamma, iv = g.get("gamma"), g.get("iv")
        rows.append({"contract": symbol, "root": root, "expiry": expiry.isoformat(),
                     "type": ident["type"], "strike": ident["strike"], "contract_size": ident["contract_size"],
                     "open_interest": api.get("open_interest"), "open_interest_date": api.get("open_interest_date"),
                     "gamma": gamma, "iv": iv, "years": years, "greeks_source": black76.SOURCE})
        shadow_rows.append({"type": ident["type"], "strike": ident["strike"], "open_interest": api.get("open_interest"),
                            "open_interest_date": api.get("open_interest_date"), "quote": (q[0], q[1]) if q else None})
    out = spx_intelligence_shadow.assess(rows, root=root, expiry=expiry.isoformat(), reference=ref,
                                         reference_kind="implied_forward", expected_oi_date=expected,
                                         complete_chain=True)
    # Research shadow (counts only, log only): never feeds the gate above or any displayed value.
    try:
        out["coverage_shadow"] = gamma_coverage_shadow.coverage(shadow_rows, forward=ref, years=years,
                                                                expected_oi_date=expected)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError) as exc:
        out["coverage_shadow"] = {"research_only": True, "error": type(exc).__name__}
    out.update(_expiry_metrics(root, expiry.isoformat(), identities, snapshots, metadata, ref, expected, now))
    if out["status"] == "RESEARCH_ONLY":
        out.update(reference=ref, quote_as_of=forward["quotes_as_of"])
        # Flip only after the quality gate passed; same rows, frozen IV/OI/time, full revaluation on a grid.
        priced = [r for r in rows if r["gamma"] and r.get("open_interest_date") == expected]
        flip = gamma_sweep.sweep([{**r, "open_interest": _num(r["open_interest"])} for r in priced], ref,
                                 step=SWEEP_STEP[root], band=0.05)
        out.update(gamma_flip=flip["nearest"], flip=flip, regime=flip["regime"])
    return out


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _expiry_metrics(root, expiry, identities, snapshots, metadata, ref, expected_oi_date, now):
    """Max Pain over the whole 0DTE expiry and the ATM straddle; each behind its own gate (expiry_metrics)."""
    from options_radar import expiry_metrics

    oi_rows, quote_rows = [], []
    for symbol, p in identities.items():
        api = metadata.get(symbol) if isinstance(metadata.get(symbol), dict) else {}
        ident = occ.resolve(symbol, api) if api else None
        oi_rows.append({"root": root, "expiry": expiry, "type": p["type"], "strike": p["strike"],
                        "contract_size": (ident or {}).get("contract_size"),
                        "open_interest": api.get("open_interest"), "open_interest_date": api.get("open_interest_date")})
        q = (snapshots.get(symbol) or {}).get("latestQuote") or {}
        quote_rows.append({"root": root, "expiry": expiry, "type": p["type"], "strike": p["strike"],
                           "bid": q.get("bp"), "ask": q.get("ap"), "quote_time": q.get("t")})
    return {"max_pain": expiry_metrics.max_pain(oi_rows, root=root, expiry=expiry, expected_oi_date=expected_oi_date),
            "expected_move": expiry_metrics.expected_move(quote_rows, root=root, expiry=expiry, reference=ref, now=now,
                                                          reference_kind="implied_forward", max_age_s=MAX_AGE)}


def _metrics_ar(c):
    """Lines for the two descriptive metrics; a gate failure says so instead of a number."""
    lines = []
    mp = c.get("max_pain") or {}
    if mp.get("status") == "OK":
        value = (tg_layout.num(mp["max_pain"], 0) if not mp["tie"]
                 else f"{tg_layout.num(mp['range'][0], 0)}–{tg_layout.num(mp['range'][1], 0)} (تعادل)")
        lines.append(tg_layout.field("Max Pain (أقل دفع افتراضي عند التسوية)", value))
    elif mp:
        lines.append(tg_layout.field("Max Pain", "غير محسوب (جودة OI)"))
    move = c.get("expected_move") or {}
    if move.get("status") == "OK":
        lines.append(tg_layout.field("الحركة الضمنية حتى الإغلاق (straddle ATM)",
                                     f"±{tg_layout.num(move['move'])} ({move['move_pct']:.2%})"))
    elif move:
        lines.append(tg_layout.field("الحركة الضمنية", "غير محسوبة (عرض ATM غير صالح)"))
    if lines:
        lines.append(tg_layout.line("وصف لمراكز OI والتسعير، ليس هدفاً ولا احتمالاً ولا نقطة جذب."))
    return lines


REGIME_AR = {"POSITIVE": "موجب (افتراضي)", "NEGATIVE": "سالب (افتراضي)", "MIXED": "مختلط"}


def _flip_ar(c):
    flip = c.get("flip") or {}
    band = f"±{flip.get('band', 0.05):.0%}"
    if flip.get("reason") or not flip:
        return "غير محسوب (لا مدخلات IV صالحة)"
    if c.get("gamma_flip") is None:
        return f"لا تقاطع ضمن {band}"
    extra = f" (+{len(flip['crossings']) - 1} تقاطع آخر)" if len(flip.get("crossings") or []) > 1 else ""
    return f"{c['gamma_flip']:,.1f}{extra} — إعادة تسعير {band}"


REASONS = {"OUTSIDE_REGULAR_SESSION": "خارج الجلسة العادية",
           "INCOMPLETE_PAGINATION": "لم تكتمل صفحات العقود",
           "NO_CONTRACT_INVENTORY": "المزوّد لا ينشر قائمة عقود ولا OI لهذا المؤشر",
           "NO_0DTE": "لا عقود يومية",
           "FORWARD_QUALITY": "جودة الآجل الضمني غير كافية",
           "INVENTORY_MISMATCH": "هوية أو تغطية العقود غير متطابقة",
           "CHAIN_OR_OI_QUALITY": "نقص غاما أو بيانات العقود المفتوحة",
           "ONE_SIDED_OR_NO_EXPOSURE": "تغطية غير متوازنة"}


def compact_context(c):
    root = c["root"]
    label = "SPX" if root == "SPXW" else "NDX"
    if c["status"] != "RESEARCH_ONLY":
        return "\n".join([tg_layout.field(f"{label} | غاما", REASONS.get(c.get("reason"), "بيانات غير كافية")),
                          *_metrics_ar(c)])
    return "\n".join([tg_layout.subject(f"{label} | غاما بحثية"),
                      tg_layout.field("الآجل الضمني (ليس النقدي)", tg_layout.num(c["reference"])),
                      tg_layout.line(f"Call Wall {c['call_wall']:,.0f}", f"Put Wall {c['put_wall']:,.0f}"),
                      tg_layout.field("Gamma Flip", _flip_ar(c)),
                      tg_layout.field("النظام", REGIME_AR.get(c.get("regime"), "غير محسوب")),
                      tg_layout.field("التغطية المرصودة", f"{c['observed_coverage']:.1%}"),
                      *_metrics_ar(c),
                      tg_layout.line("نموذج افتراضي؛ لا يثبت مراكز صناع السوق أو اتجاه الدخول.")])


def report(symbol, now, env):
    from options_radar.output_policy import decide
    from scripts import run_options_hunter as hunter

    root = ROOTS[symbol]
    if not all(decide("alpaca_indicative_options", u, env).allowed for u in ("fetch", "compute", "telegram_private")):
        return tg_layout.field("غاما", "لا صلاحية للبيانات الخاصة")
    if not all(env.get(k) for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY")):
        return tg_layout.field("غاما", "مفاتيح Alpaca غير متاحة")
    if _session(now) is None:
        return compact_context({"root": root, "status": "INSUFFICIENT_EVIDENCE", "reason": "OUTSIDE_REGULAR_SESSION"})
    headers = {"APCA-API-KEY-ID": env["ALPACA_API_KEY"].strip(), "APCA-API-SECRET-KEY": env["ALPACA_SECRET_KEY"].strip()}
    until = (now.astimezone(NY).date() + timedelta(days=1)).isoformat()
    audit = {}
    snaps, _ = hunter.chain(root, until, headers, audit=audit)
    meta = hunter.open_interest(root, until, headers, audit=audit)
    result = context(root, snaps, meta, audit, datetime.now(now.tzinfo))
    return "\n".join([tg_layout.title("📊", "غاما 0DTE"), compact_context(result),
                      tg_layout.note("بحث فقط؛ بيانات إرشادية غير تنفيذية.")])
