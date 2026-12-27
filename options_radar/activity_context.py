"""Private descriptive evidence. Never used for ranking, execution, public reports or probability."""
from __future__ import annotations

import math
from datetime import datetime
from statistics import median
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


def positive(x):
    return type(x) in (int, float) and 0 < x < 1e15 and math.isfinite(x)


def stamp(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone(NY) if dt.tzinfo else None
    except (ValueError, OverflowError):
        return None


def same_day(value, at):
    dt = stamp(value)
    return dt is not None and dt <= at and dt.date() == at.astimezone(NY).date()


def range_pressure(bar, at):
    """Daily Chaikin money-flow multiplier on IEX, a range statistic, not signed trade flow."""
    if not isinstance(bar, dict) or not same_day(bar.get("t"), at):
        return None
    high, low, close, volume = (bar.get(k) for k in ("h", "l", "c", "v"))
    if not all(positive(x) for x in (high, low, close, volume)) or not low <= close <= high or high == low:
        return None
    return 2 * (close - low) / (high - low) - 1


def attach(selected, universe, chains, stocks, at):
    """One pass over the chain. Compare with OTHER traded strikes of identical expiry and side."""
    def group(r):
        return r["underlying"], r["root"], r["expiry"], r["type"]

    def daily(r):
        snap = chains.get(r["underlying"], {}).get(r["contract"]) or {}
        bar = snap.get("dailyBar")
        return bar if isinstance(bar, dict) and same_day(bar.get("t"), at) else {}

    targets = {group(r) for r in selected if r.get("underlying") in stocks}
    groups = {k: {} for k in targets}
    for row in universe:
        if not targets:
            return
        k = group(row)
        if k in targets and positive(row.get("volume")) and daily(row).get("v") == row["volume"]:
            groups[k][row["strike"]] = row["volume"]
    for r in selected:
        k = group(r)
        if k not in groups or r["root"] != r["underlying"]:
            continue
        volume = r.get("volume")
        bar = daily(r)
        if not positive(volume) or bar.get("v") != volume:
            continue
        other = [v for strike, v in groups[k].items() if strike != r["strike"]]
        r["owner_context"] = {**stocks[r["underlying"]], "peers": len(other),
                              "multiple": volume / median(other) if len(other) >= 5 else None,
                              "option_vwap": bar.get("vw")}


def describe(r, now):
    """Return no new card for missing, stale, mismatched or out-of-session observations."""
    x = r.get("owner_context")
    if not x or not now or not x["start"] <= now < x["close"]:
        return ()
    q, t = stamp(r.get("quote_time")), x["trade_time"]
    if (not q or not all(x["start"] <= dt <= now and (now - dt).total_seconds() <= 300 for dt in (q, t))
            or abs((t - q).total_seconds()) > 120):
        return ()
    change = r.get("underlying_change_pct")
    if change is None or r.get("type") not in ("CALL", "PUT"):
        return ()
    side = 1 if r["type"] == "CALL" else -1
    price, vw, multiple = x["price"], x["vwap"], x["multiple"]
    oi = r.get("open_interest")
    vol = r["volume"]
    ratio = vol / oi if positive(oi) and r.get("open_interest_date") == x["previous"] else None
    spread = 2 * (r["ask"] - r["bid"]) / (r["ask"] + r["bid"])
    conditions = [
        ("اتجاه الأصل", side * change > 0),
        ("موضع السعر من VWAP", side * (price - vw) > 0 if positive(vw) else None),
        ("حجم ≥ 3× الأقران", multiple >= 3 if multiple is not None else None),
        ("الحجم ≥ OI", ratio >= 1 if ratio is not None else None),
        ("فرق ≤ 10%", 0 <= spread <= 0.10),
    ]
    yes = [label for label, ok in conditions if ok]
    missing = [label for label, ok in conditions if ok is None]
    no = [label for label, ok in conditions if ok is False]
    rows = [f"📊 تحقق {len(yes)} من 5 شروط رصد • ليست نسبة نجاح",
            f"الأصل IEX: {price:,.2f}$ ({change:+.2f}%)" +
            (f" • VWAP اليوم {vw:,.2f}$" if positive(vw) else ""),
            f"حجم إرشادي متأخر {int(vol):,} • فرق العرض والطلب {spread:.1%}"]
    if x.get("flow"):
        from options_radar.owner_flow import lines

        rows.extend(lines(x["flow"], now))
    pressure = x.get("pressure")
    if pressure is not None:
        rows.append(f"موضع إغلاق الشمعة اليومية الجارية من قاع النطاق {50*(1+pressure):.0f}% • IEX")
    if multiple is not None:
        rows.append(f"الحجم {multiple:.2f}× وسيط الأقران من النوع والانتهاء نفسيهما • عدد المقارنات {x['peers']}")
    if ratio is not None:
        rows.append(f"العقود المفتوحة {int(oi):,} • الحجم إلى OI {ratio:.2f}×")
    size = r.get("contract_size")
    if positive(size) and positive(x["option_vwap"]):
        gross = vol * size * x["option_vwap"]
        rows.append(f"قيمة تداول تقديرية {gross:,.0f}$ من متوسط العقد المرجّح بالحجم، لا صافي تدفق")
    if yes:
        rows.append("توافق: " + "، ".join(yes))
    if no:
        rows.append("لم يتحقق: " + "، ".join(no))
    if missing:
        rows.append("غير موثق: " + "، ".join(missing))
    rows.append("هوية المؤسسات واتجاه الشراء وصفقات Dark Pool غير مثبتة")
    return tuple(rows)
