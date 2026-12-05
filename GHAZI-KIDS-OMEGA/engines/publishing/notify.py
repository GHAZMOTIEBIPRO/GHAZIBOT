"""Optional Telegram notifications for approvals/alerts. Needs TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID
(set as environment variables / secrets, never in git). Silently skipped when not configured."""
from __future__ import annotations

import os

import requests


def notify(text: str, session=requests) -> dict:
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        return {"sent": False, "reason": "telegram not configured"}
    r = session.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                     json={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}, timeout=15)
    return {"sent": r.status_code == 200, "status": r.status_code}
