"""Rich Messages pilot: payload shape from the documented schema, one explicit-refusal fallback, no resend
after an ambiguous outcome, owner-only destination, synthetic TEST content and a status-only log."""
import json
from datetime import datetime, timezone

import pytest
import requests

import scripts.telegram_transport as transport
from scripts import telegram_rich_pilot as pilot


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def test_payload_follows_the_documented_schema_and_never_pays(monkeypatch):
    seen = {}

    def post(url, data, timeout):
        seen.update(url=url, data=data)
        return _Resp(200, {"ok": True, "result": {"message_id": 77}})

    monkeypatch.setattr(transport.requests, "post", post)
    out = transport.send_rich_message("<p>x</p>", token="T", chat_id="1")
    assert out.message_id == 77 and seen["url"].endswith("/sendRichMessage")
    rich = json.loads(seen["data"]["rich_message"])
    assert rich == {"html": "<p>x</p>", "is_rtl": True, "skip_entity_detection": True}
    assert "allow_paid_broadcast" not in seen["data"] and "parse_mode" not in seen["data"]


def test_explicit_refusal_is_distinct_from_an_ambiguous_outcome(monkeypatch):
    monkeypatch.setattr(transport.requests, "post", lambda url, data, timeout: _Resp(400, {"ok": False}))
    with pytest.raises(transport.RichRejected):
        transport.send_rich_message("<p>x</p>", token="T", chat_id="1")

    def timeout(url, data, timeout):
        raise requests.ReadTimeout("read")

    monkeypatch.setattr(transport.requests, "post", timeout)
    with pytest.raises(requests.ReadTimeout):
        transport.send_rich_message("<p>x</p>", token="T", chat_id="1")


def _run(monkeypatch, capsys, rich_send, chat_status="OK"):
    sent = []
    monkeypatch.setenv("TELEGRAM_RICH_PILOT_SEND", "true")
    import options_radar.output_policy as policy

    monkeypatch.setattr(policy, "destination_status", lambda env, get_chat: (chat_status, "42"))
    monkeypatch.setattr(transport, "send_rich_message", rich_send)

    class Receipt:
        message_id = 9

    def html(text, chat_id, max_attempts, disable_notification):
        sent.append(text)
        return Receipt()

    monkeypatch.setattr(transport, "send_html_message", html)
    code = pilot.main()
    return code, sent, capsys.readouterr().out


def test_refused_rich_message_falls_back_once_to_html(monkeypatch, capsys):
    def refuse(text, chat_id, disable_notification):
        raise transport.RichRejected("no")

    code, sent, log = _run(monkeypatch, capsys, refuse)
    assert code == 0 and len(sent) == 1 and "rich REJECTED_EXPLICIT" in log and "html DELIVERED" in log


def test_ambiguous_rich_outcome_stops_the_batch(monkeypatch, capsys):
    def lost(text, chat_id, disable_notification):
        raise requests.ReadTimeout("read")

    code, sent, log = _run(monkeypatch, capsys, lost)
    assert code == 1 and sent == [] and "rich UNCONFIRMED" in log and "nothing resent" in log


def test_unverified_destination_sends_nothing(monkeypatch, capsys):
    def never(text, chat_id, disable_notification):
        raise AssertionError("must not send")

    code, sent, log = _run(monkeypatch, capsys, never, chat_status="DESTINATION_NOT_PRIVATE")
    assert code == 1 and sent == [] and "DESTINATION_NOT_PRIVATE" in log


def test_render_only_by_default_and_the_log_holds_no_content(monkeypatch, capsys):
    monkeypatch.delenv("TELEGRAM_RICH_PILOT_SEND", raising=False)
    assert pilot.main() == 0
    log = capsys.readouterr().out
    assert "render only" in log and "SPY" not in log and "TEST" not in log


def test_the_test_message_is_tagged_and_synthetic():
    from options_radar import tg_message as tm

    msg = pilot.sample(datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc))
    rich, html_parts = tm.to_rich(msg), tm.to_html(msg)
    for text in (rich, html_parts[0]):
        assert "TEST" in text and "بيانات اصطناعية" in text and "اختبار" in text
    assert len(html_parts) == 1 and "<table>" in rich and "<details>" in rich
