"""Ephemeral, owner-only BBO display. Never feed prices back to direction or V11."""

import html
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests

from .core_options_strategy import number, stamp

RIYADH = ZoneInfo("Asia/Riyadh")


def local_time(raw):
    t = stamp(raw)
    return t.astimezone(RIYADH).strftime("%d/%m %H:%M:%S") if t else "غير متاح"


def batch(session, symbols, feed, headers):
    if not symbols:
        return {}, ""
    path = "v1beta1/options" if feed in ("opra", "indicative") else "v2/stocks"
    try:
        r = session.get(
            f"https://data.alpaca.markets/{path}/quotes/latest",
            params={"symbols": ",".join(sorted(symbols)), "feed": feed},
            headers=headers,
            timeout=5,
            allow_redirects=False,
        )
        if r.status_code in (401, 403):
            return {}, "تعذّر الوصول بالصلاحيات الحالية"
        if r.status_code == 429:
            return {}, "بلغ المصدر حد الطلبات"
        if r.status_code == 200 and len(r.content) < 500000:
            data = r.json()
            if isinstance(data, dict) and isinstance(data.get("quotes"), dict):
                return data["quotes"], ""
    except (requests.RequestException, ValueError):
        pass
    return {}, "تعذّر الجلب"


def _check(raw, now):
    if not isinstance(raw, dict):
        return False, "لا يوجد تسعير"
    t = stamp(raw.get("t"))
    if not t or t > now:
        return False, "وقت غير موثوق"
    if (now - t).total_seconds() > 60:
        return False, "قديم • آخر تحديث " + local_time(raw["t"])
    bid, ask = (
        number(raw.get(k)) if not isinstance(raw.get(k), bool) else None for k in ("bp", "ap")
    )
    if not bid or not ask or not 0 < bid <= ask:
        return False, "عرض وطلب غير صالحين"
    if (ask - bid) / ask > 0.12:
        return False, "فارق واسع • " + local_time(raw["t"])
    return True, f"طلب {bid:,.4f} $ • عرض {ask:,.4f} $ • " + local_time(raw["t"])


def describe(raw, now):
    return _check(raw, now)[1]


def owner_quotes(report, env, session=requests, clock=lambda: datetime.now(timezone.utc)):
    from .output_policy import decide

    cards = report.get("_private_cards") or []
    symbols = set(report.get("by_symbol", {})) | {c["symbol"] for c in cards}
    contracts = {c["contract"] for c in cards}
    headers = {
        "APCA-API-KEY-ID": (env.get("ALPACA_API_KEY") or "").strip(),
        "APCA-API-SECRET-KEY": (env.get("ALPACA_SECRET_KEY") or "").strip(),
    }
    pending, sources = [], []
    if not all(env.get(k) for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY")):
        return {}, []
    for feed in ("sip", "iex", "opra", "indicative"):
        names = symbols if feed in ("sip", "iex") else contracts
        if not names or (feed == "opra" and env.get("ALPACA_OPTIONS_FEED") != "opra"):
            continue
        if feed == "sip" and env.get("ALPACA_BARS_FEED") != "sip":
            continue
        source = "alpaca_indicative_options" if feed == "indicative" else "alpaca_" + feed
        if not all(
            decide(source, use, env).allowed for use in ("fetch", "compute", "telegram_private")
        ):
            continue
        sources.append(source)
        quotes, error = batch(session, names, feed, headers)
        pending.append((feed, names, quotes, error))
        if feed == "sip":
            symbols = {k for k in names if not _check(quotes.get(k), clock())[0]}
        if feed == "opra":
            contracts = {k for k in names if not _check(quotes.get(k), clock())[0]}
    now = clock()
    out = {}
    for feed, names, quotes, error in pending:
        for name in names:
            label = {"iex": "IEX جزئي", "indicative": "إرشادي معدّل"}.get(feed, feed.upper())
            if name in out:
                label = out[name] + " • " + label
            out[name] = label + " • " + (error or describe(quotes.get(name), now))
    return out, sources


def render(report, quotes):
    esc = lambda x: html.escape(str(x))
    cards = {c["symbol"]: c for c in report.get("_private_cards", [])}
    rows = report.get("by_symbol", {})
    lines = [
        "<b>رادار غازي | مراقبة خاصة</b>",
        "تحليل IEX متأخر 15 دقيقة • بحثي",
        "Alpaca • أوقات الأسعار بتوقيت الرياض",
        f"متابعة الأصل مستقلة عن وجود عقود: {int(report.get('underlying_research_watches', 0))}",
        f"عقود مرشحة للمراقبة البحثية: {int(report.get('research_watches', 0))}",
    ]
    if not any("OPRA • طلب" in v for v in quotes.values()):
        lines.append("لا توجد توصيات تنفيذ أو أسعار OPRA حديثة مؤكدة.")
    else:
        lines.append("لا توجد توصيات تنفيذ • التسعير منفصل عن التحليل.")
    trends = {"UP": "صاعد", "DOWN": "هابط"}
    included = 0
    for symbol in dict.fromkeys([*cards, *rows]):
        row = rows.get(symbol, {})
        card = cards.get(symbol, {})
        side = (row.get("underlying_watch") or {}).get("direction") or card.get(
            "direction_research"
        )
        signal = row.get("structure_signal")
        structure = {
            "HIGH_SWEEP_THEN_DOWN_STRUCTURAL_BREAK": "سحب علوي ثم كسر هيكل هابط",
            "LOW_SWEEP_THEN_UP_STRUCTURAL_BREAK": "سحب سفلي ثم كسر هيكل صاعد",
        }.get(signal)
        if side not in ("CALL", "PUT") and not structure and not card:
            continue
        title = side if side in ("CALL", "PUT") else "ملاحظة فنية"
        block = [
            "",
            f"<b>{esc(symbol)}: {title}</b>",
            "5م/15م • "
            + " / ".join(trends.get(row.get(k), "غير حاسم") for k in ("trend_5m", "trend_15m")),
        ]
        if structure:
            block.append(structure)
        block.append("الأصل • " + esc(quotes.get(symbol, "غير متاح")))
        if card:
            occ = card["contract"]
            block.extend(
                [
                    "<code>" + esc(occ) + "</code>",
                    "العقد • " + esc(quotes.get(occ, "لم يتوفر تسعير OPRA")),
                ]
            )
            h = card.get("history") or {}
            if h.get("last_delayed_close") is not None:
                block.append(
                    "إغلاق OPRA متأخر • "
                    + esc(h["last_delayed_close"])
                    + " $ • "
                    + local_time(h.get("last_completed_bar_end"))
                )
                block.append(
                    "حجم جزئي • " + esc(h.get("latest_session_observed_volume_partial", "—"))
                )
        if len("\n".join(lines + block)) > 3700:
            lines.append("اختُصر التقرير لطول الرسالة.")
            break
        lines.extend(block)
        included += 1
    if not included:
        lines.append(
            "لا توجد متابعة اتجاهية مؤهلة."
            if report.get("completed")
            else "البيانات غير كافية للتحليل."
        )
        for sym, value in list(quotes.items())[:3]:
            lines.append(esc(sym) + " • " + esc(value))
    return "\n".join(lines)
