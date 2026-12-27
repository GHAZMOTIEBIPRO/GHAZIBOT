"""Owner-only Telegram commands, answered by a short GitHub job (no always-on server, no LLM).

Two modes:
- `peek`  (inside the market orchestrator, every ~5 minutes): getUpdates WITHOUT an offset, which
  reads but does not consume. Prints only "PENDING <n>" for messages from the owner's private chat.
  Standard library only.
- `serve` (telegram-commands.yml): getUpdates from the stored offset, answers at most MAX_COMMANDS
  owner commands, then stores the next offset on bot-state (an integer, nothing else).

Commands (private chat with TELEGRAM_OWNER_CHAT_ID only; everything else is ignored):
  /map SYM     the pre-open price map image + caption for one symbol
  /stock SYM   the detailed card (levels, CALL/PUT, targets, invalidation) for one symbol
  /levels SYM  alias of /stock
  /market      the summary rows of SPY, QQQ and the owner's leaders
  /status      today's report delivery status (statuses only)
  /help        the list
Answers reuse options_radar.premarket_map / premarket_report / price_map_chart, the same engines
as the scheduled report. Delivery goes through output_policy.deliver_private. Latency is the
orchestrator pass (~5 minutes) plus the job start: on request, not instant.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

MAX_COMMANDS = 5
# A reply of several messages is sent whole and in order, never cut inside its HTML. Above this many
# messages the first MAX_PARTS - 1 are sent with a note stating how many were left out.
MAX_PARTS = 4
COMMANDS =("map", "stock", "levels", "market", "status", "confirm", "options", "smallcaps", "news", "gamma", "help")
SYMBOL = re.compile(r"^[A-Z][A-Z0-9]{0,5}(?:[.-][A-Z])?$")
HELP_AR = ("الأوامر المتاحة (للمالك فقط):\n/map رمز — الخريطة السعرية\n/stock رمز — البطاقة التفصيلية\n"
           "/levels رمز — المستويات\n/market — ملخص المؤشرات والقياديين\n/status — حالة تقارير اليوم\n"
           "/options — أفضل العقود المؤهلة مع سبب الترشيح والرفض\n/smallcaps — رصد الأسهم الصغيرة اليوم\n"
           "/news — آخر إفصاحات SEC الرسمية للرموز المتابعة\n/news 13G أو /news 13D — إفصاحات الملكية وتعديلاتها\n/gamma SPX أو NDX — غاما بحثية خاصة\n"
           "/confirm EARLY أو FINAL — تأكيد وصول رسائل سُجلت «غير مؤكدة» (لا إعادة إرسال تلقائية)\n"
           "الرد خلال دقائق (تشغيل مجدول كل ~5 دقائق)، والأسعار من شموع مكتملة متأخرة 16 دقيقة على الأقل.")


def parse(text: Any) -> tuple[str, str | None] | None:
    """'/map nvda' -> ('map', 'NVDA'); None when it is not a known command."""
    if not isinstance(text, str) or not text.startswith("/"):
        return None
    parts = text.strip().split()
    name = parts[0][1:].split("@", 1)[0].lower()
    if name not in COMMANDS:
        return ("help", None)
    arg = parts[1].upper() if len(parts) > 1 else None
    if name in ("map", "stock", "levels") and (not arg or not SYMBOL.fullmatch(arg)):
        return ("help", None)
    if name == "gamma" and arg not in ("SPX", "NDX"):
        return ("help", None)
    if name == "confirm" and arg not in ("EARLY", "FINAL"):
        return ("help", None)
    return (name, arg)


def owner_commands(updates: list[dict[str, Any]], owner_chat: str) -> list[tuple[int, str, str | None]]:
    """(update_id, command, arg) for text messages from the owner's private chat only."""
    out = []
    for update in updates or []:
        message = update.get("message") if isinstance(update, dict) else None
        if not isinstance(message, dict):
            continue
        chat = message.get("chat") or {}
        if str(chat.get("id")) != str(owner_chat) or chat.get("type") != "private":
            continue
        parsed = parse(message.get("text"))
        if parsed:
            out.append((int(update.get("update_id") or 0), *parsed))
    return out


def _get_updates(token: str, offset: int | None = None) -> list[dict[str, Any]]:
    params = {"timeout": "0", "limit": "50", "allowed_updates": json.dumps(["message"])}
    if offset is not None:
        params["offset"] = str(offset)
    url = f"https://api.telegram.org/bot{token}/getUpdates?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload.get("result") or [] if payload.get("ok") else []


def peek(env: dict[str, str]) -> int:
    token, owner = (env.get("TELEGRAM_BOT_TOKEN") or "").strip(), (env.get("TELEGRAM_OWNER_CHAT_ID") or "").strip()
    if not token or not owner:
        print("PENDING 0 (not configured)")
        return 0
    try:
        pending = owner_commands(_get_updates(token), owner)
    except (OSError, ValueError):
        print("PENDING 0 (telegram unreachable)")
        return 0
    print(f"PENDING {len(pending)}")
    return 0


def _symbol_map(symbol: str, now, env) -> tuple[dict[str, Any], dict[str, Any]]:
    from scripts import build_daily_plan as bdp

    facts = bdp.calendar_facts(now)
    private = bdp.private_plans(facts, now, env=env, symbols=(symbol,))
    if not private.get("enabled"):
        return {"symbol": symbol, "state": "NO_DATA", "reason": private.get("reason")}, {}
    private["cards"] = bdp.cards_for(private, None, now, "NOT_REQUESTED")
    plan = private["plans"].get(symbol) or {"symbol": symbol, "available": False, "reason": "no bars"}
    return bdp.pm.build_map(private["cards"].get(symbol) or {}, plan, premarket=plan.get("premarket")), plan


def messages(parts: list[str]) -> dict[str, Any]:
    """A reply of one or more whole messages ({'text'} or {'texts'}), never truncated mid-HTML."""
    from options_radar.telegram_ar import rtl_line

    parts = [p for p in parts if isinstance(p, str) and p.strip()]
    if not parts:
        return {"text": rtl_line("لا نتائج لعرضها الآن.")}
    if len(parts) == 1:
        return {"text": parts[0]}
    if len(parts) <= MAX_PARTS:
        return {"texts": parts}
    shown = parts[:MAX_PARTS - 1]
    note = rtl_line(f"ℹ️ أُرسلت {len(shown)} من {len(parts)} رسائل؛ لم تُرسل البقية تجنبًا للإغراق.")
    return {"texts": [*shown, note], "left_out": len(parts) - len(shown)}


def ownership_news(schedule: str, watch: set[str], now, env) -> dict[str, Any]:
    """Owner pull only. One SEC feed including amendments. No alert, scoring or attribution."""
    from datetime import datetime

    from options_radar import sec_current_feed as scf
    from options_radar import sec_forms
    from options_radar import tg_layout as ui
    from options_radar.telegram_ar import RIYADH, rtl_line

    if schedule not in ("13G", "13D") or "@" not in (env.get("SEC_USER_AGENT") or ""):
        return {"text": rtl_line("تعذّر طلب إفصاحات الملكية.")}
    base = "SC " + schedule
    rows = []
    for event in scf.fetch(env, forms=sec_forms.current_feed_types((base,))):
        form = sec_forms.canonical_form(event.get("form"))
        sym = event.get("symbol")
        if form not in (base, base + "/A") or sym not in watch or not SYMBOL.fullmatch(sym):
            continue
        url = event.get("url") or ""
        if not re.fullmatch(r"https://www[.]sec[.]gov/Archives/edgar/data/[0-9]+/(?:[0-9]+/)?[0-9-]+-index[.]html?", url):
            continue
        try:
            at = datetime.fromisoformat(str(event.get("published")))
            if at.tzinfo is None or at > now:
                continue
            rows.append((at.astimezone(RIYADH), sym, form, url))
        except (ValueError, OverflowError):
            continue
    seen = set()
    blocks = []
    for at, sym, form, url in sorted(rows, reverse=True):
        accession = url.rsplit("/", 1)[-1].split("-index")[0].replace("-", "")
        if not accession or (sym, accession) in seen:
            continue
        seen.add((sym, accession))
        kind = "تعديل إفصاح ملكية" if form.endswith("/A") else "إفصاح ملكية"
        blocks.append(ui.block(ui.subject(f"{sym} • {form} • {kind}"),
                               ui.line(f"النشر {at:%Y-%m-%d %H:%M} الرياض",
                                       f'<a href="{url}">المصدر الرسمي</a>')))
        if len(blocks) == 10:
            break
    if not blocks:
        return {"text": rtl_line(f"لم نتحقق من إفصاح {schedule} للرموز المتابعة في آخر 100 قيد. "
                                 "قد تكون التغطية ناقصة أو تعذّر الجلب.")}
    return messages(ui.pack(blocks, ui.title("🏛", f"ملكية {schedule} • آخر 100 قيد"),
                            ui.note("وقت النشر لا يحدد وقت الصفقة. الإفصاح وحده لا يثبت شراءً أو بيعًا مؤسسيًا.")))


def answer(command: str, arg: str | None, now, env, state_dir: Path) -> dict[str, Any]:
    """Build the reply: {'text': ...}, {'texts': [...]} (whole messages, in order) or {'photo': (png, caption)}."""
    from options_radar import premarket_report as report
    from options_radar.telegram_ar import rtl_line

    if command == "help":
        return {"text": "\n".join(rtl_line(x) for x in HELP_AR.split("\n"))}
    if command == "status":
        from scripts.build_daily_plan import NY
        day = now.astimezone(NY).date().isoformat()
        plans_dir = state_dir.parent / "daily_plan" / day  # markers written by daily-plan.yml
        lines = [f"حالة تقارير {day}:"]
        for slot in ("EARLY", "FINAL"):
            path = plans_dir / f"report_{slot}.json"
            marker = json.loads(path.read_text()) if path.exists() else {}
            pending = [k for k, v in (marker.get("items") or {}).items() if v.get("status") == "UNCONFIRMED"]
            if pending:
                lines.append(f"{slot}: {len(pending)} رسالة غير مؤكدة — راجع المحادثة ثم أرسل /confirm {slot}")
            lines.append(f"{slot}: {marker.get('status', 'لا سجل')}" + (" (متأخر)" if marker.get("late") else ""))
        return {"text": "\n".join(rtl_line(x) for x in lines)}
    if command == "confirm":
        from scripts.build_daily_plan import NY

        day = now.astimezone(NY).date().isoformat()
        path = state_dir.parent / "daily_plan" / day / f"report_{arg}.json"
        marker = json.loads(path.read_text()) if path.exists() else {}
        changed = 0
        for item in (marker.get("items") or {}).values():
            if item.get("status") == "UNCONFIRMED":
                item.update(status="DELIVERED", confirmed_by_owner_at=now.isoformat())
                changed += 1
        if changed:
            marker["status"] = "DELIVERED" if all(v.get("status") == "DELIVERED" for v in marker["items"].values()) \
                else marker.get("status")
            path.write_text(json.dumps(marker, indent=1), encoding="utf-8")
        return {"text": rtl_line(f"{arg}: أُكّد وصول {changed} رسالة بتأكيدك.") if changed
                else rtl_line(f"{arg}: لا رسائل غير مؤكدة اليوم.")}
    if command == "gamma":
        from options_radar.spx_runtime import report as gamma_report

        return {"text": gamma_report(str(arg), now, env)}
    if command == "options":
        from options_radar.output_policy import decide
        from scripts import run_options_hunter as hunter

        if not all(decide("alpaca_indicative_options", use, env).allowed for use in ("fetch", "compute", "telegram_private")):
            return {"text": rtl_line("لا صلاحية لبيانات العقود الخاصة.")}

        from datetime import datetime, timezone

        result = hunter.hunt(env, now)
        # ages are measured at send time: collecting the chains takes many seconds
        return messages(hunter.render(result, max(now, datetime.now(timezone.utc)), limit=8))
    if command == "smallcaps":
        from scripts import run_smallcap_scan as small

        if not all(env.get(k, "").strip() for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY")):
            return {"text": rtl_line("الأسهم الصغيرة: مفاتيح Alpaca غير متاحة لهذا الأمر.")}
        headers = {"APCA-API-KEY-ID": env["ALPACA_API_KEY"].strip(), "APCA-API-SECRET-KEY": env["ALPACA_SECRET_KEY"].strip()}
        data = state_dir.parents[1] / "runtime/public/data"  # ../state/state/telegram -> ../state
        try:
            result = small.scan(env, now, data, headers)
        except small.SourceFailure:
            return {"text": rtl_line("تعذر التحقق من مصدر الأسهم الصغيرة. أوقفت التنبيهات لهذا الفحص.")}
        if result is None:
            return {"text": rtl_line("سوق الأسهم الصغيرة خارج وقت الجلسة.")}
        if not result["coverage"]["snapshots"]:
            return {"text": rtl_line("لم تصل أسعار حديثة موثقة للأسهم الصغيرة. تعذر تقييم الفرص.")}
        top = small.alert_slots(result["candidates"])  # 1-20 keep 8 slots; 0.50-1 names get 2 of their own
        small.attach_sec_risk(top, env, data, result["open_at"].date())
        # a live reading now; no record of past alerts is kept
        return messages(small.message(top, now, result["coverage"]))
    if command == "news":
        from options_radar import sec_current_feed as scf
        from scripts.build_daily_plan import DETAIL_INDEX_FUNDS, DETAIL_LEADERS

        if "@" not in (env.get("SEC_USER_AGENT") or ""):
            return {"text": rtl_line("مصدر SEC الرسمي غير مفعّل: أضف السر SEC_USER_AGENT (اسم وبريد حقيقي).")}
        watch = {*DETAIL_INDEX_FUNDS, *DETAIL_LEADERS}
        if arg in ("13G", "13D"):
            return ownership_news(arg, watch, now, env)
        events = [e for e in scf.fetch(env) if e["symbol"] in watch][:10]
        if not events:
            return {"text": rtl_line("لا إفصاحات SEC جديدة للرموز المتابعة في آخر 100 قيد لكل نوع.")}
        import html

        from options_radar import tg_layout as ui

        blocks = [ui.block(ui.subject(f"{e['symbol']} • {e['form']}"),
                           ui.field("🏷 النوع", "، ".join(e["items_ar"]) or e["form_ar"]),
                           ui.line(f"🕒 نُشر: {e['published'] or 'غير معروف'}",
                                   f'<a href="{html.escape(e["url"], quote=True)}">المصدر</a>' if str(e.get("url") or "").startswith("https://")
                                   else ""))
                  for e in events]
        return messages(ui.pack(blocks, ui.title("📰", "إفصاحات SEC"), ui.note("إفصاح رسمي للمتابعة؛ ليس توصية.")))
    if command == "market":
        from scripts import build_daily_plan as bdp
        facts = bdp.calendar_facts(now)
        symbols = (*bdp.DETAIL_INDEX_FUNDS, *bdp.DETAIL_LEADERS)
        private = bdp.private_plans(facts, now, env=env, symbols=symbols)
        private["cards"] = bdp.cards_for(private, None, now, "NOT_REQUESTED")
        maps = {s: m for s, m in bdp.maps_for(private).items() if s in symbols}
        from options_radar import tg_layout as ui

        head = rtl_line("<b>ملخص عند الطلب</b> — شموع مكتملة متأخرة 16 دقيقة على الأقل")
        return messages(ui.pack(["\n" + report.row(m) for m in maps.values()], head))
    m, plan = _symbol_map(str(arg), now, env)
    if m.get("state") == "NO_DATA":
        import html

        raw = str(m.get("reason") or "")
        detail = f" <code>{html.escape(raw)}</code>" if raw else ""
        reason = report.unavailable_reason_ar(raw, on_demand=True)
        return {"text": rtl_line(f"{html.escape(str(arg))}: لا بيانات — {html.escape(reason)}{detail}")}
    if command == "map":
        from options_radar import price_map_chart as chart
        from options_radar.telegram_ar import clock_ar, day_month_ar
        from scripts.build_daily_plan import NY
        png = chart.render_png(m, plan.get("recent_daily"), title_ar=f"{arg} — الخريطة السعرية عند الطلب",
                               footer_ar=f"Alpaca SIP متأخر 16 دقيقة على الأقل — شموع حتى "
                                         f"{day_month_ar(str(m.get('data_as_of')))} — {clock_ar(now, NY)} نيويورك")
        return {"photo": (png, report.chart_caption(m))}
    return {"text": report.card(m, methods=True)}


def deliver_parts(reply: dict[str, Any], deliver: Any) -> dict[str, Any]:
    """Send every part in order; stop at the first part not DELIVERED (nothing is resent).

    DELIVERED only when every part was; the first part's own status when it failed; PARTIAL when some
    parts arrived before a failure or an unconfirmed send (the counts say which)."""
    parts = reply.get("texts") or [reply.get("text", "")]
    statuses: list[str] = []
    for i, part in enumerate(parts):
        statuses.append(str(deliver(part, i)))
        if statuses[-1] != "DELIVERED":
            break
    delivered = sum(1 for s in statuses if s == "DELIVERED")
    if delivered == len(parts):
        status = "DELIVERED"
    elif delivered == 0:
        status = statuses[0]
    else:
        status = "PARTIAL"
    out = {"status": status, "parts": len(parts), "delivered": delivered}
    if status != "DELIVERED":
        out["stopped_on"] = statuses[-1]
    if reply.get("left_out"):
        out["left_out"] = reply["left_out"]
    return out


def serve(env: dict[str, str], state_dir: Path) -> int:
    from datetime import datetime, timezone

    from options_radar.output_policy import deliver_private
    from scripts.telegram_transport import get_chat, send_html_message, send_media_group

    token, owner = (env.get("TELEGRAM_BOT_TOKEN") or "").strip(), (env.get("TELEGRAM_OWNER_CHAT_ID") or "").strip()
    offset_file = state_dir / "telegram_commands_offset.json"
    stored = json.loads(offset_file.read_text()) if offset_file.exists() else {}
    offset = stored.get("next_offset")
    updates = _get_updates(token, offset)
    if not updates:
        print("commands: none")
        return 0
    next_offset = max(int(u.get("update_id") or 0) for u in updates) + 1
    pending = sorted(owner_commands(updates, owner))
    if len(pending) > MAX_COMMANDS:
        # Owner commands beyond this run's cap stay unconsumed: the next run starts at the first one left.
        next_offset = pending[MAX_COMMANDS][0]
    now = datetime.now(timezone.utc)
    results = []
    for update_id, command, arg in pending[:MAX_COMMANDS]:
        try:
            reply = answer(command, arg, now, env, state_dir)
        except Exception as exc:  # noqa: BLE001 - one failing command never blocks the others
            reply = {"text": f"تعذر تنفيذ /{command}: {type(exc).__name__}"}
        sources = ["alpaca_iex", "alpaca_indicative_options"] if command in ("options", "gamma") else ["alpaca_iex"]
        if "photo" in reply:
            def send(_t, chat, r=reply):
                return send_media_group([r["photo"]], chat_id=chat)
            status = deliver_private(f"cmd:{update_id}", sources=sources, env=env, get_chat=get_chat, send=send)
            results.append({"update_id": update_id, "command": command, "status": status})
            continue
        row = {"update_id": update_id, "command": command,
               **deliver_parts(reply, lambda part, i, uid=update_id, src=sources: deliver_private(
                   f"cmd:{uid}:{i}", sources=src, env=env, get_chat=get_chat,
                   send=lambda _t, chat, text=part: send_html_message(text, chat_id=chat)))}
        results.append(row)
    # consumed even when not owner commands: strangers' messages are never answered or re-read
    offset_file.parent.mkdir(parents=True, exist_ok=True)
    offset_file.write_text(json.dumps({"next_offset": next_offset, "updated_at": now.isoformat(),
                                       "last_results": results}, indent=1), encoding="utf-8")
    print("commands:", json.dumps(results))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("peek", "serve"))
    parser.add_argument("--state-dir", type=Path, default=Path("state/telegram"))
    args = parser.parse_args()
    env = dict(os.environ)
    return peek(env) if args.mode == "peek" else serve(env, args.state_dir)


if __name__ == "__main__":
    sys.exit(main())
