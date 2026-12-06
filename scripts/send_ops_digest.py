"""Telegram operations digest: system status, data-set outages and recoveries (BLACK BOX layout).

Runs hourly. It sends
- a change alert when a dataset moves between working and not working (STALE / SOURCE_UNAVAILABLE /
  VALIDATION_FAILED / DATA_UNAVAILABLE), or when the delivery paths move into or out of a problem state;
  LICENSE_BLOCKED is a policy state, not an outage, so it never alerts;
- one daily status report (first run at or after 12:00 UTC): market state, data sets, the current
  delivery paths judged on the session calendar (data hub ``operations``), FDA events and the last
  browser check of the site;
- a delivery test when started with --mode test.

Receipts: a send counts as DELIVERED only when Telegram returns a positive integer message_id. A
timeout or a connection drop after the request may still have delivered the message, so it is recorded
UNCONFIRMED and never resent automatically; an explicit rejection is FAILED and the change is retried
on the next run. The workflow is the single writer of state/telegram/.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from options_radar import telegram_ar as ar
from options_radar import tg_layout as tg

SCHEMA = "ghazi.ops_digest_state.v1"
SITE_URL = "https://ghazibot.vercel.app"
WORKING = {"LIVE", "DELAYED", "HISTORICAL", "RESEARCH_ONLY", "MODEL_ESTIMATED"}
BROKEN = {"STALE", "SOURCE_UNAVAILABLE", "VALIDATION_FAILED", "DATA_UNAVAILABLE"}
STATE_AR = {"LIVE": "حي", "DELAYED": "رسمي مؤجل", "HISTORICAL": "تاريخي", "RESEARCH_ONLY": "بحثي",
            "MODEL_ESTIMATED": "تقديري", "STALE": "قديم", "SOURCE_UNAVAILABLE": "المصدر لا يستجيب",
            "VALIDATION_FAILED": "فشل التحقق", "DATA_UNAVAILABLE": "غير منشور",
            "LICENSE_BLOCKED": "محجوب حتى الترخيص"}
# delivery-path states (data hub operations) that need the owner's attention
OPS_PROBLEM = {"FAILED", "UNCONFIRMED", "PARTIAL", "BLOCKED", "STALE", "UNMEASURED"}
OPS_FINE = {"DELIVERED", "NO_SIGNAL", "NOT_DUE", "MARKET_CLOSED", "LATE", "SKIPPED"}
UNCONFIRMED_ERRORS = {"Timeout", "ReadTimeout", "ConnectTimeout", "ConnectionError"}
DAILY_HOUR_UTC = 12
LOG_KEEP = 30


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def dataset_states(hub: Any) -> dict[str, dict[str, Any]]:
    rows = hub.get("datasets") if isinstance(hub, dict) else None
    out = {}
    for row in rows or []:
        if isinstance(row, dict) and row.get("file") and row.get("data_state"):
            out[str(row["file"])] = {"state": str(row["data_state"]), "title": str(row.get("title_ar") or row["file"]),
                                     "age_minutes": row.get("age_minutes")}
    return out


def operations(hub: Any) -> dict[str, Any]:
    ops = hub.get("operations") if isinstance(hub, dict) else None
    return ops if isinstance(ops, dict) else {}


def transitions(previous: dict[str, str], current: dict[str, dict[str, Any]]) -> tuple[list[str], list[str]]:
    """(went down, came back) between working and broken; licence changes are not outages."""
    down, back = [], []
    for file, info in current.items():
        before, now = previous.get(file), info["state"]
        if before is None or before == now:
            continue
        if before in WORKING and now in BROKEN:
            down.append(file)
        elif before in BROKEN and now in WORKING:
            back.append(file)
    return sorted(down), sorted(back)


def _age_ar(minutes: Any) -> str:
    try:
        m = float(minutes)
    except (TypeError, ValueError):
        return ""
    if m < 90:
        return f"منذ {int(m)} دقيقة"
    if m < 48 * 60:
        return f"منذ {int(m // 60)} ساعة"
    return f"منذ {ar.days_ar(int(m // 1440))}"


def _dataset_line(info: dict[str, Any], with_age: bool = False) -> str:
    age = _age_ar(info.get("age_minutes")) if with_age and info["state"] == "STALE" else ""
    state = STATE_AR.get(info["state"], html.escape(info["state"]))
    return tg.rtl_line(f"• {html.escape(info['title'])}: {state}" + (f" ({age})" if age else ""))


def _stamp(now: datetime) -> str:
    """'الأحد 6 ديسمبر • 6:23 م الرياض'"""
    return f"{ar.date_ar(now.astimezone(ar.RIYADH), year=False)}{tg.DOT}{ar.clock_ar(now, ar.RIYADH)} الرياض"


def _ops_lines(ops: dict[str, Any]) -> list[str]:
    overall = str(ops.get("overall") or "UNMEASURED")
    slots = ops.get("slots") if isinstance(ops.get("slots"), dict) else {}
    ref = ops.get("reference_session")
    if not slots:
        return [tg.field("المسارات", html.escape(str(ops.get("overall_ar") or "غير مقاسة")))]
    head = f"المسارات (جلسة {ar.date_ar(ref, year=False)})" if ref else "المسارات"
    delivered = sum(1 for s in slots.values() if s.get("state") in ("DELIVERED", "NO_SIGNAL"))
    problems = [s for s in slots.values() if s.get("state") not in ("DELIVERED", "NO_SIGNAL", "NOT_DUE")]
    lines = [tg.rtl_line(f"<b>{head}</b>")]
    due = sum(1 for s in slots.values() if s.get("state") != "NOT_DUE")
    if overall in OPS_FINE and not problems:
        lines.append(tg.field("سُلِّم في الموعد", f"{delivered} من {due}"))
    else:
        lines += [tg.rtl_line(f"• {html.escape(str(s.get('label_ar')))}: {html.escape(str(s.get('state_ar')))}")
                  for s in problems]
    return lines


def change_message(down: list[str], back: list[str], current: dict[str, dict[str, Any]],
                   ops_change: str | None, ops: dict[str, Any], now: datetime) -> str:
    blocks = []
    if down:
        blocks.append(tg.block(tg.rtl_line("⛔ <b>توقف</b>"), *[_dataset_line(current[f]) for f in down]))
    if back:
        blocks.append(tg.block(tg.rtl_line("✅ <b>عاد للعمل</b>"), *[_dataset_line(current[f]) for f in back]))
    if ops_change == "problem":
        lines = _ops_lines(ops)
        detail = lines[1:] if len(lines) > 1 else lines  # drop the session heading, keep the problems
        blocks.append(tg.block(tg.rtl_line("⛔ <b>مسارات التسليم</b>"), *detail))
    elif ops_change == "recovered":
        blocks.append(tg.block(tg.rtl_line("✅ <b>مسارات التسليم عادت</b>"),
                               tg.field("الحالة", html.escape(str(ops.get("overall_ar") or "")))))
    text = (tg.title("🛰️", "تغيّر حالة النظام") + "\n" + tg.subject(_stamp(now)) + "".join(blocks)
            + "\n\n" + tg.rtl_line(f'<a href="{SITE_URL}/">فتح الموقع</a>'))
    ar.check_html(text)
    return text


def daily_message(current: dict[str, dict[str, Any]], ops: dict[str, Any], fda: Any, smoke: Any,
                  now: datetime) -> str:
    counts: dict[str, int] = {}
    for info in current.values():
        counts[info["state"]] = counts.get(info["state"], 0) + 1
    working = sum(v for k, v in counts.items() if k in WORKING)
    broken = [info for info in current.values() if info["state"] in BROKEN]
    market = ops.get("market") if isinstance(ops.get("market"), dict) else {}
    head = tg.title("🛰️", "حالة النظام") + "\n" + tg.subject(_stamp(now))
    if market.get("state_ar"):
        head += "\n" + tg.field("السوق", html.escape(str(market["state_ar"])))
    blocks = [tg.block(tg.field("مجموعات البيانات", str(len(current))),
                       tg.rtl_line(f"متاحة: {working} | محجوبة: {counts.get('LICENSE_BLOCKED', 0)}"),
                       tg.field("تحتاج معالجة", str(len(broken))))]
    tech = [_dataset_line(info, with_age=True) for info in broken[:6]]
    if len(broken) > 6:
        tech.append(tg.rtl_line(f"• و{len(broken) - 6} أخرى على الموقع"))
    if tech:
        blocks.append(tg.block(tg.rtl_line("<b>التنبيه الفني</b>"), *tech))
    blocks.append(tg.block(*_ops_lines(ops)))
    if isinstance(fda, dict):
        c = fda.get("counts") or {}
        blocks.append(tg.block(tg.rtl_line("<b>FDA | آخر 30 يومًا</b>"),
                               tg.rtl_line(f"اعتمادات جزيئات جديدة: {c.get('new_molecule_approvals', '—')}"
                                           f" | سحوبات الدرجة الأولى: {c.get('class_i_recalls', '—')}"),
                               tg.field("أحداث مرتبطة بأسهم", str(c.get("matched_to_ticker", "—")))))
    pages = smoke.get("pages") if isinstance(smoke, dict) else None
    if isinstance(pages, dict) and pages:
        ok = sum(1 for p in pages.values() if isinstance(p, dict) and p.get("http_status") == 200 and not p.get("errors"))
        site = [tg.field("الموقع", f"{ok}/{len(pages)} صفحات تعمل")]
        checked = ar.parse_time(smoke.get("generated_at"))
        if checked:
            site.append(tg.field("آخر فحص", f"{ar.date_ar(checked.astimezone(ar.RIYADH), year=False)}"
                                            f" {ar.clock_ar(checked, ar.RIYADH)} الرياض"))
        if smoke.get("production_matches_checkout") is False:
            site.append(tg.rtl_line("⚠️ الموقع المنشور لا يطابق آخر إصدار"))
        blocks.append(tg.block(*site))
    text = head + "".join(blocks) + "\n\n" + tg.rtl_line(f'<a href="{SITE_URL}/">فتح الموقع</a>')
    ar.check_html(text)
    return text


def _ops_change(previous: str | None, current: str | None) -> str | None:
    if previous is None or current is None or previous == current:
        return None
    if current in OPS_PROBLEM and previous not in OPS_PROBLEM:
        return "problem"
    if previous in OPS_PROBLEM and current in OPS_FINE:
        return "recovered"
    return None


def receipt(send: Callable[[str], Any], text: str) -> tuple[str, int | None, str | None]:
    """(DELIVERED | UNCONFIRMED | FAILED, message_id, error). Only a positive int id is a delivery."""
    try:
        result = send(text)
    except Exception as exc:  # noqa: BLE001 - classified below, never swallowed silently
        error = f"{type(exc).__name__}: {str(exc)[:160]}"
        names = {cls.__name__ for cls in type(exc).__mro__}
        return ("UNCONFIRMED" if names & UNCONFIRMED_ERRORS else "FAILED"), None, error
    message_id = getattr(result, "message_id", None)
    if isinstance(message_id, int) and not isinstance(message_id, bool) and message_id > 0:
        return "DELIVERED", message_id, None
    return "UNCONFIRMED", None, "accepted without a positive message_id"


def run(*, hub: Any, fda: Any, smoke: Any, state: dict[str, Any] | None, now: datetime, mode: str,
        send: Callable[[str], Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    state = dict(state or {"schema": SCHEMA})
    current = dataset_states(hub)
    ops = operations(hub)
    summary: dict[str, Any] = {"mode": mode, "datasets": len(current), "sent": [], "unconfirmed": []}
    if not current:
        summary["skipped"] = "no data hub states"
        return state, summary
    previous = state.get("states") or {}
    messages: list[tuple[str, str]] = []
    down, back = transitions(previous, current)
    ops_now = ops.get("overall")
    ops_change = _ops_change(state.get("operations"), ops_now)
    if down or back or ops_change:
        messages.append(("change", change_message(down, back, current, ops_change, ops, now)))
    today = now.date().isoformat()
    if mode == "test":
        messages.append(("test", tg.rtl_line("🧪 <b>اختبار تسليم Telegram</b>") + "\n"
                         + daily_message(current, ops, fda, smoke, now)))
    elif state.get("last_daily") != today and now.hour >= DAILY_HOUR_UTC:
        messages.append(("daily", daily_message(current, ops, fda, smoke, now)))
    log = list(state.get("delivery_log") or [])
    failed = None
    for kind, text in messages:
        status, message_id, error = receipt(send, text)
        if status == "FAILED":
            failed = error  # keep the previous states: the change is retried on the next run
            break
        log.append({"kind": kind, "sent_at": now.isoformat(), "message_id": message_id, "status": status})
        if status == "UNCONFIRMED":
            summary["unconfirmed"].append(kind)  # may have arrived: never resent automatically
        else:
            summary["sent"].append(kind)
        if kind == "daily":
            state["last_daily"] = today
    if failed is None:
        state["states"] = {f: info["state"] for f, info in current.items()}
        if ops_now:
            state["operations"] = ops_now
    state.update(schema=SCHEMA, updated_at=now.isoformat(), delivery_log=log[-LOG_KEEP:])
    summary["failed"] = failed
    summary["changes"] = {"down": down, "back": back, "operations": ops_change}
    summary["chars"] = [len(text) for _, text in messages]
    return state, summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--mode", choices=("scheduled", "test"), default="scheduled")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "scripts"))
    from telegram_transport import send_html_message

    state, summary = run(hub=_load(args.data_dir / "data_hub.json"), fda=_load(args.data_dir / "fda_events.json"),
                         smoke=_load(args.data_dir / "site_smoke.json"), state=_load(args.state),
                         now=datetime.now(timezone.utc), mode=args.mode, send=send_html_message)
    args.state.parent.mkdir(parents=True, exist_ok=True)
    args.state.write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print("Ops digest:", json.dumps(summary, ensure_ascii=False))
    if summary.get("unconfirmed"):
        print("::warning title=Ops digest unconfirmed::" + ",".join(summary["unconfirmed"])
              + " may have arrived; not resent (check the chat)")
    return 1 if summary.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
