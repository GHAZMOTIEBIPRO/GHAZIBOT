"""Owner-only Rich Messages pilot: ONE test batch, synthetic content tagged TEST.

The same typed message (options_radar.tg_message) is sent twice to the owner's verified private chat:
  1. as a rich message (sendRichMessage, Bot API 10.1+, is_rtl)
  2. as today's Telegram HTML (sendMessage), the production baseline, for a side-by-side look on the phone.
An explicit refusal of the rich message is recorded and the HTML message is still sent (one fallback).
A timeout or dropped connection after the POST is UNCONFIRMED: the batch stops, nothing is resent.
The log carries status words and booleans only: no chat id, token, text or market values.

Usage: python scripts/telegram_rich_pilot.py            (render and validate only, sends nothing)
       TELEGRAM_RICH_PILOT_SEND=true python scripts/telegram_rich_pilot.py   (the one test batch)
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from options_radar import tg_message as tm

TEST_KIND = "رادار العقود • TEST"


def sample(at: datetime) -> tm.Message:
    """Sample A of the tasking document (synthetic): a two-row table, a title and a folded detail."""
    return tm.Message(
        icon="🧪", kind=TEST_KIND, at=at, data_kind="بيانات اصطناعية للاختبار — ليست سوقاً",
        status="مراقبة فقط — مثال تصميم، ليس إشارة", status_facts=("الميزانية 200–300$", "رسالة اختبار"),
        cards=(tm.Card("SPY · CALL 680", (("ينتهي اليوم (0DTE)", "مثال"), ("العرض 2.30", "الطلب 2.40"),
                                           ("التكلفة 240$", "الفرق 4.3%"), ("عمر العرض 18 ث", "النشاط: مثال"))),),
        sections=(("تفاصيل قابلة للطي", ("هذا السطر داخل قسم يُطوى في الرسائل الغنية.",
                                          "الرسالة التالية نفس المحتوى بصيغة HTML الحالية للمقارنة.")),),
        actions=("/options",), disclaimer="رسالة اختبار بمحتوى اصطناعي؛ لا أسعار ولا عقود حقيقية.")


def outcome(send: Any, text: str, chat: str) -> str:
    from options_radar.output_policy import _ambiguous
    from scripts.telegram_transport import RichRejected

    try:
        receipt = send(text, chat)
    except RichRejected:
        return "REJECTED_EXPLICIT"
    except Exception as exc:  # noqa: BLE001 - status only, never the exception text (it may hold a URL)
        return "UNCONFIRMED" if _ambiguous(exc) else "SEND_FAILED"
    message_id = getattr(receipt, "message_id", None)
    return "DELIVERED" if type(message_id) is int and message_id > 0 else "UNCONFIRMED"


def main() -> int:
    from options_radar.output_policy import destination_status
    from options_radar.telegram_ar import check_html
    from scripts.telegram_transport import get_chat, send_html_message, send_rich_message

    msg = sample(datetime.now(timezone.utc))
    rich, baseline = tm.to_rich(msg), tm.to_html(msg)
    for part in baseline:
        check_html(part)
    print("rich pilot: rendered", {"rich_chars": len(rich), "html_parts": len(baseline)})
    if os.environ.get("TELEGRAM_RICH_PILOT_SEND") != "true":
        print("rich pilot: render only (no send)")
        return 0
    env = dict(os.environ)
    status, chat = destination_status(env, get_chat)
    if status != "OK":
        print("rich pilot: destination", status)
        return 1
    rich_status = outcome(lambda t, c: send_rich_message(t, chat_id=c, disable_notification=True), rich, chat)
    print("rich pilot: rich", rich_status)
    if rich_status == "UNCONFIRMED":
        print("rich pilot: stopped (ambiguous outcome, nothing resent)")
        return 1
    html_status = outcome(lambda t, c: send_html_message(t, chat_id=c, max_attempts=1, disable_notification=True),
                          baseline[0], chat)
    print("rich pilot: html", html_status)
    return 0 if html_status == "DELIVERED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
