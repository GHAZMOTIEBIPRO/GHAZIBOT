"""Private Future Engine console and explicit bot connectivity test.

No market data is sent to Telegram. The test message is a constant. No
production workflow, state writer, webhook, polling client or order endpoint.
The optional web view is loopback-only and does not persist reports.
"""
from __future__ import annotations

import argparse
import getpass
import html
import json
import os
import re
import secrets
import subprocess
import time
import unittest
import warnings
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.error import HTTPError
from unittest.mock import patch
from urllib.request import (
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)

try:
    from scripts import future_engine_bridge as bridge
except ModuleNotFoundError:
    import future_engine_bridge as bridge

TEST_MESSAGE = "GHAZI FUTURE Ω\nنجح اختبار إرسال الرسالة الخاصة من Termux.\nاختبار اتصال فقط؛ لا توجد بيانات سوق أو إشارة تداول."
TOKEN_PATTERN = re.compile(r"[0-9]{1,20}:[A-Za-z0-9_-]{10,128}")
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]{3,64}")
MAX_REPLY = 1024 * 1024

LABELS = {
    "LOCAL_CONTEXT_READY": "التقارير المحلية جاهزة للبحث",
    "REPORTS_NOT_CURRENT": "يلزم تحديث التقارير",
    "REPORT_PAIR_NOT_VERIFIED": "لم يتم التحقق من تطابق التقارير",
    "AUTH_NOT_VERIFIED": "الاتصال غير متحقق",
    "INVALID_ASSETS": "تقرير غير صالح",
    "INVALID_OR_DUPLICATE_ASSET": "بيانات أصل متكررة أو غير صالحة",
    "UNKNOWN": "غير معروف",
    "NOT_VERIFIED": "غير متحقق",
    "CONNECTED": "متصل",
    "FETCH_SAVED": "تم الجلب والحفظ محليًا",
    "EXISTING_CONTEXT": "إفصاحات محفوظة",
    "CLOSED_CAPTURE_REVIEW_ONLY": "السوق مغلق وقت الالتقاط",
    "CLOSED_AT_CAPTURE": "السوق مغلق وقت الالتقاط",
    "HISTORICAL_CONTEXT_ONLY": "سياق تاريخي فقط",
    "CONTEXT_ONLY": "سياق بحثي فقط",
    "NO_FRESH_PRICE": "لا توجد أسعار حديثة مؤهلة",
    "STALE_OR_INVALID_PRICE": "بيانات سعر قديمة أو غير صالحة",
    "INVALID_PRICE_TIME": "توقيت سعر غير صالح",
    "CONFLICT_REVIEW": "تعارض يحتاج مراجعة",
    "TIMEFRAME_REVIEW": "تباين الأطر الزمنية",
    "PHASE_REVIEW_ONLY": "مرحلة بحثية تحتاج مراجعة",
    "NO_PHASE_MATCH": "لا يوجد تطابق مع قواعد المرحلة",
    "UNVERIFIED_REPORT": "تقرير غير متحقق",
    "SESSION_UNKNOWN": "حالة الجلسة غير معروفة",
    "STALE_CAPTURE": "التقاط قديم",
    "CAPTURE_MISMATCH": "التقاط غير متطابق",
    "INVALID_CAPTURE_TIME": "توقيت التقاط غير صالح",
    "INDICATIVE_CONTEXT_ONLY": "أوبشن استرشادي فقط",
    "CATALOG_CONTEXT_ONLY": "سياق قائمة العقود فقط",
    "PRE": "قبل الحركة",
    "DURING": "أثناء الحركة",
    "CONFIRMED": "تطابق قاعدة التأكيد البحثية",
}
SOURCES = {"paper": "Alpaca Paper", "iex": "IEX", "news": "الأخبار", "sec": "SEC"}
FIELDS = (
    ("underlying_phase_path", "سلوك الأصل"),
    ("historical_range_path", "النطاق التاريخي"),
    ("option_path", "الأوبشن"),
    ("news_path", "الأخبار"),
    ("filing_path", "الإفصاحات"),
)


def label(value: Any) -> str:
    return LABELS.get(value, "غير معروف") if isinstance(value, str) else "غير معروف"


def valid_report(report: dict) -> bool:
    return (
        report.get("schema") == "ghazi.future-bridge.v1"
        and report.get("authority") == "OWNER_LOCAL_RESEARCH_ONLY"
        and report.get("status") == "LOCAL_CONTEXT_READY"
        and report.get("public_export") is False
        and report.get("notification_authority") is False
        and report.get("execution_authority") is False
        and isinstance(report.get("assets"), list)
        and isinstance(report.get("sources"), dict)
    )


def preview(report: dict) -> str:
    """Fixed-label, local-only preview; never reuse it as a Telegram payload."""
    lines = ["GHAZI FUTURE Ω | OWNER LOCAL", label(report.get("status"))]
    if not valid_report(report):
        return "\n".join(lines + ["REFRESH_REQUIRED | NO ALERT"])
    lines.extend(f"{name}: {label(report['sources'].get(k))}" for k, name in SOURCES.items())
    for row in report["assets"]:
        if not isinstance(row, dict) or row.get("symbol") not in bridge.WATCH:
            continue
        lines.append("\n" + row["symbol"])
        lines.extend(f"  {name}: {label(row.get(k))}" for k, name in FIELDS)
        phases = row.get("phases")
        if row.get("underlying_phase_path") == "PHASE_REVIEW_ONLY" and isinstance(phases, list):
            lines.append("  " + " / ".join(label(p) for p in phases if p in bridge.PHASES))
    return "\n".join(lines + ["\nسياق بحثي فقط؛ لا أمر شراء أو بيع."])


def dashboard_html(report: dict) -> str:
    """No external resources, network calls, scripts, forms or arbitrary labels."""
    esc = html.escape
    ready = valid_report(report)
    cards = ""
    if ready:
        for row in report["assets"]:
            if not isinstance(row, dict) or row.get("symbol") not in bridge.WATCH:
                continue
            metrics = "".join(
                f"<div><span>{esc(name)}</span><b>{esc(label(row.get(k)))}</b></div>" for k, name in FIELDS
            )
            phases = row.get("phases")
            if row.get("underlying_phase_path") == "PHASE_REVIEW_ONLY" and isinstance(phases, list):
                metrics += "<div><span>المرحلة</span><b>" + esc(" / ".join(
                    label(p) for p in phases if p in bridge.PHASES
                )) + "</b></div>"
            cards += f"<article><h2>{esc(row['symbol'])}</h2><div class='metrics'>{metrics}</div></article>"
    sources = "".join(
        f"<div><b>{esc(name)}</b><span>{esc(label(report['sources'].get(k)))}</span></div>"
        for k, name in SOURCES.items()
    ) if ready else ""
    return """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>GHAZI FUTURE Ω</title>
<style>
:root{color-scheme:dark;font-family:system-ui,sans-serif;background:#0b1424;color:#eef3f9}
*{box-sizing:border-box}body{margin:0;padding:18px;max-width:1120px;margin-inline:auto}
header{margin:8px 0 20px}h1{font-size:27px;letter-spacing:.3px;margin:0 0 9px}
h2{margin:0 0 15px;direction:ltr;text-align:left;font-size:22px}
p{line-height:1.7;color:#bccadd;margin:0 0 12px}
.status{padding:14px 16px;border-radius:10px;background:#23334b;border:1px solid #425770;margin:14px 0;font-weight:700}
.sources{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:9px;margin:14px 0}
.sources div{background:#152238;border:1px solid #253952;border-radius:9px;padding:12px;display:grid;gap:4px}
.sources span{color:#93b5d5;font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px}
article{border:1px solid #2c415b;border-radius:13px;padding:16px;background:#132136}
.metrics div{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-top:1px solid #2b3b50}
.metrics span{color:#b5c3d4;font-size:14px}.metrics b{font-size:14px;text-align:left;font-weight:600}
footer{margin:20px 0;color:#b5c3d4;font-size:14px;line-height:1.65}
</style></head><body><header><h1>GHAZI FUTURE Ω</h1><p>لوحة المالك المحلية — مسارات البحث المستقلة</p></header>
""" + f"<div class='status'>{esc(label(report.get('status')))}</div>" + (
        f"<div class='sources'>{sources}</div><main class='grid'>{cards}</main>" if ready
        else "<p>حدّث التقارير المحلية ثم أعد فتح اللوحة.</p>"
    ) + """<footer>لا نشر عام ولا تنفيذ أوامر. حالة التقارير لا تثبت جودة أسعار التنفيذ أو صدور فرصة تداول.</footer></body></html>"""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class BotApiError(Exception):
    """Fixed diagnostic codes only; never expose URLs, token or server bodies."""


class LocalTelegram:
    def __init__(self, token: str):
        if TOKEN_PATTERN.fullmatch(token) is None:
            raise BotApiError("TOKEN_FORMAT_INVALID")
        self.token = token
        # TLS defaults, no environment-configured proxies, no credential-bearing redirects.
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def call(self, method: str, payload: dict) -> dict:
        if method not in ("getMe", "getChat", "sendMessage"):
            raise BotApiError("METHOD_DENIED")
        request = Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            {"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                data = response.read(MAX_REPLY + 1)
            if len(data) > MAX_REPLY:
                raise BotApiError("RESPONSE_TOO_LARGE")
            body = json.loads(data)
        except HTTPError as exc:
            # HTTP refusal is explicit; no retries.
            raise BotApiError(f"HTTP_{exc.code}") from None
        except BotApiError:
            raise
        except Exception:  # noqa: BLE001 - never expose token-bearing network exceptions
            raise BotApiError("TRANSPORT_UNCONFIRMED") from None
        if not isinstance(body, dict) or body.get("ok") is not True or not isinstance(body.get("result"), dict):
            raise BotApiError("BOT_API_REJECTED_OR_UNVERIFIED")
        return body["result"]


def bot_test(api, chat_id: int, expected_bot: str, expected_owner: str, confirm) -> str:
    """Verify actual bot and one-to-one destination, then send only the fixed probe."""
    if type(chat_id) is not int or not 0 < chat_id < 2**52:
        return "OWNER_CHAT_ID_INVALID"
    if (USERNAME_PATTERN.fullmatch(expected_bot) is None
            or (expected_owner and USERNAME_PATTERN.fullmatch(expected_owner) is None)):
        return "IDENTITY_FORMAT_INVALID"
    try:
        me = api.call("getMe", {})
        if me.get("is_bot") is not True or str(me.get("username", "")).casefold() != expected_bot.casefold():
            return "BOT_IDENTITY_MISMATCH"
        chat = api.call("getChat", {"chat_id": chat_id})
        if chat.get("type") != "private" or type(chat.get("id")) is not int or chat.get("id") != chat_id:
            return "DESTINATION_NOT_PRIVATE_OR_MISMATCH"
        if expected_owner and str(chat.get("username", "")).casefold() != expected_owner.casefold():
            return "OWNER_IDENTITY_MISMATCH"
    except BotApiError as exc:
        return "VERIFY_FAILED_" + str(exc)
    if not confirm():
        return "CANCELLED_NO_SEND"
    # Exactly one POST. No private report is read or accepted by this function.
    try:
        receipt = api.call("sendMessage", {"chat_id": chat_id, "text": TEST_MESSAGE, "disable_notification": True})
    except BotApiError as exc:
        return "SEND_" + str(exc)
    msg = receipt.get("message_id")
    result_chat = receipt.get("chat")
    if (type(msg) is not int or msg <= 0 or not isinstance(result_chat, dict)
            or type(result_chat.get("id")) is not int or result_chat.get("id") != chat_id
            or result_chat.get("type") != "private"):
        return "SEND_UNCONFIRMED"
    return "TEST_MESSAGE_DELIVERED"


def local_only() -> None:
    if os.environ.get("GITHUB_ACTIONS") or os.environ.get("CI"):
        raise ValueError("LOCAL_OWNER_ONLY")


def test_telegram_interactive() -> str:
    local_only()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass("Telegram bot token (hidden): ").strip()
    raw_id = os.environ.get("TELEGRAM_OWNER_CHAT_ID", "").strip() or input("Your private numeric Telegram chat ID: ").strip()
    if not re.fullmatch(r"[0-9]{1,16}", raw_id):
        return "OWNER_CHAT_ID_INVALID"
    bot_name = (os.environ.get("TELEGRAM_EXPECTED_BOT_USERNAME", "").strip()
                or input("Your bot username (without @): ").strip()).lstrip("@")
    owner_name = (os.environ.get("TELEGRAM_OWNER_USERNAME", "").strip()
                  or input("Your own Telegram username (blank if none): ").strip()).lstrip("@")
    return bot_test(
        LocalTelegram(token), int(raw_id), bot_name, owner_name,
        lambda: input("Verified bot and personal chat. Send one TEST message? Type SEND: ").strip() == "SEND",
    )


def serve_dashboard() -> None:
    """Ephemeral capability URL on 127.0.0.1; view from this device only."""
    local_only()
    token = secrets.token_urlsafe(24)
    route = "/" + token
    expires = time.monotonic() + 300

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def do_GET(self):
            # Only a private local capability can produce content, including after refresh.
            if self.path != route or time.monotonic() >= expires:
                self.send_error(404)
                return
            try:
                payload = dashboard_html(bridge.local_context()).encode("utf-8")
            except (OSError, ValueError, OverflowError):
                payload = dashboard_html({"status": "REPORTS_NOT_CURRENT"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(payload)

    with HTTPServer(("127.0.0.1", 0), Handler) as httpd:
        httpd.timeout = 0.5
        url = f"http://127.0.0.1:{httpd.server_port}{route}"
        print("Private dashboard, expires in 5 minutes:", url, flush=True)
        try:
            subprocess.run(["termux-open-url", url], check=False, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        while time.monotonic() < expires:
            httpd.handle_request()


class MockApi:
    def __init__(self):
        self.calls = []
        self.me = {"is_bot": True, "username": "expected_bot"}
        self.chat = {"type": "private", "id": 12345, "username": "owner"}
        self.receipt = {"message_id": 7, "chat": self.chat}
        self.fail_at = ""

    def call(self, method, body):
        self.calls.append((method, body))
        if self.fail_at == method:
            raise BotApiError("TRANSPORT_UNCONFIRMED")
        return {"getMe": self.me, "getChat": self.chat, "sendMessage": self.receipt}[method]


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.api = MockApi()

    def run_probe(self, consent=True):
        return bot_test(self.api, 12345, "expected_bot", "owner", lambda: consent)

    def test_confirmed_private(self):
        self.assertEqual(self.run_probe(), "TEST_MESSAGE_DELIVERED")
        self.assertEqual(self.api.calls[-1][1]["text"], TEST_MESSAGE)
        self.assertEqual(len(self.api.calls), 3)

    def test_wrong_bot(self):
        self.api.me["username"] = "wrong_bot"
        self.assertEqual(self.run_probe(), "BOT_IDENTITY_MISMATCH")
        self.assertEqual(len(self.api.calls), 1)

    def test_group_denied(self):
        self.api.chat["type"] = "group"
        self.assertEqual(self.run_probe(), "DESTINATION_NOT_PRIVATE_OR_MISMATCH")
        self.assertEqual(len(self.api.calls), 2)

    def test_chat_id_mismatch(self):
        self.api.chat["id"] = 67890
        self.assertEqual(self.run_probe(), "DESTINATION_NOT_PRIVATE_OR_MISMATCH")

    def test_owner_mismatch(self):
        self.api.chat["username"] = "other"
        self.assertEqual(self.run_probe(), "OWNER_IDENTITY_MISMATCH")

    def test_cancel(self):
        self.assertEqual(self.run_probe(False), "CANCELLED_NO_SEND")
        self.assertEqual(len(self.api.calls), 2)

    def test_no_retry(self):
        self.api.fail_at = "sendMessage"
        self.assertEqual(self.run_probe(), "SEND_TRANSPORT_UNCONFIRMED")
        self.assertEqual(len(self.api.calls), 3)

    def test_unverified_receipt(self):
        self.api.receipt["chat"] = {"type": "private", "id": 98765}
        self.assertEqual(self.run_probe(), "SEND_UNCONFIRMED")

    def test_invalid_id(self):
        self.assertEqual(bot_test(self.api, -100123, "expected_bot", "owner", lambda: True), "OWNER_CHAT_ID_INVALID")
        self.assertFalse(self.api.calls)

    def test_redaction_and_html(self):
        report = {"schema": "ghazi.future-bridge.v1", "authority": "OWNER_LOCAL_RESEARCH_ONLY",
                  "status": "LOCAL_CONTEXT_READY", "public_export": False, "notification_authority": False,
                  "execution_authority": False, "sources": {"paper": "SECRET"},
                  "assets": [{"symbol": "SPY", "underlying_phase_path": "<script>SECRET</script>"},
                             {"symbol": "SECRET"}]}
        self.assertNotIn("SECRET", preview(report))
        self.assertNotIn("SECRET", dashboard_html(report))
        self.assertIn("SPY", dashboard_html(report))
        self.assertNotIn("<script", dashboard_html(report))

    def test_stale_no_assets(self):
        report = {"status": "REPORTS_NOT_CURRENT", "assets": [{"symbol": "SPY"}]}
        self.assertIn("REFRESH_REQUIRED", preview(report))
        self.assertNotIn("SPY", dashboard_html(report))

    def test_token_format(self):
        with self.assertRaisesRegex(BotApiError, "^TOKEN_FORMAT_INVALID$"):
            LocalTelegram("fake/redirect")

    def test_ci_refused(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            with self.assertRaisesRegex(ValueError, "^LOCAL_OWNER_ONLY$"):
                local_only()

    def test_no_redirect(self):
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.invalid"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--self-test", action="store_true")
    modes.add_argument("--test-bot", action="store_true")
    modes.add_argument("--dashboard", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ConsoleTests)
        raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)
    try:
        local_only()
        if args.test_bot:
            status = test_telegram_interactive()
            print(status)
            raise SystemExit(0 if status == "TEST_MESSAGE_DELIVERED" else 2)
        if args.dashboard:
            serve_dashboard()
            return
        report = bridge.local_context()
        print(preview(report))
        if not valid_report(report):
            raise SystemExit(2)
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print("CANCELLED_NO_AUTOMATIC_RETRY")
        raise SystemExit(2) from None
    except BotApiError as exc:
        print(str(exc))
        raise SystemExit(2) from None
    except (ValueError, OSError, OverflowError):
        print("LOCAL_REPORT_OR_CONFIGURATION_UNAVAILABLE")
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
