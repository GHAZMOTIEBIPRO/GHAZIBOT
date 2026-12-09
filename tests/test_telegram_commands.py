"""Owner-only Telegram commands: parsing, owner filter, peek never consumes, offset-only state."""
import json
from pathlib import Path

import yaml

from scripts import telegram_commands as tc

ROOT = Path(__file__).resolve().parents[1]


def _update(uid, text, chat_id=42, kind="private"):
    return {"update_id": uid, "message": {"chat": {"id": chat_id, "type": kind}, "text": text}}


def test_parse_known_commands_and_reject_bad_symbols():
    assert tc.parse("/map nvda") == ("map", "NVDA")
    assert tc.parse("/stock@GhaziBot BRK.B") == ("stock", "BRK.B")
    assert tc.parse("/market") == ("market", None)
    assert tc.parse("/map") == ("help", None) and tc.parse("/map ../etc") == ("help", None)
    assert tc.parse("/unknown") == ("help", None) and tc.parse("hello") is None and tc.parse(None) is None


def test_only_the_owners_private_chat_is_answered():
    updates = [_update(1, "/map NVDA"), _update(2, "/map TSLA", chat_id=7), _update(3, "/stock AMD", kind="group"),
               _update(4, "just text"), {"update_id": 5, "channel_post": {"text": "/map X"}}, _update(6, "/status")]
    assert tc.owner_commands(updates, "42") == [(1, "map", "NVDA"), (6, "status", None)]


def test_peek_is_silent_without_configuration(capsys, monkeypatch):
    called = []
    monkeypatch.setattr(tc, "_get_updates", lambda *a, **k: called.append(a) or [])
    assert tc.peek({}) == 0 and called == [] and "PENDING 0" in capsys.readouterr().out
    monkeypatch.setattr(tc, "_get_updates", lambda token, offset=None: called.append(offset) or [_update(9, "/help")])
    tc.peek({"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_OWNER_CHAT_ID": "42"})
    assert called == [None] and capsys.readouterr().out.strip() == "PENDING 1"  # no offset: nothing consumed


def test_serve_stores_only_the_offset_and_statuses(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(tc, "_get_updates", lambda token, offset=None: [_update(10, "/help"), _update(11, "/map X", 7)])
    import scripts.telegram_transport as transport

    class Receipt:
        message_id = 3

    monkeypatch.setattr(transport, "get_chat", lambda chat: {"type": "private"})
    monkeypatch.setattr(transport, "send_html_message", lambda text, chat_id: sent.append(text) or Receipt())
    env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_OWNER_CHAT_ID": "42", "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
           "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true"}
    assert tc.serve(env, tmp_path) == 0
    saved = json.loads((tmp_path / "telegram_commands_offset.json").read_text())
    assert saved["next_offset"] == 12  # the stranger's message is consumed too, never answered
    assert saved["last_results"] == [{"update_id": 10, "command": "help", "status": "DELIVERED", "parts": 1,
                                      "delivered": 1}]
    assert len(sent) == 1 and "/map" in sent[0]


def test_command_workflow_and_orchestrator_peek():
    wf = yaml.safe_load((ROOT / ".github/workflows/telegram-commands.yml").read_text(encoding="utf-8"))
    assert list(wf[True]) == ["workflow_dispatch"]
    text = (ROOT / ".github/workflows/telegram-commands.yml").read_text(encoding="utf-8")
    assert "git add state/telegram/telegram_commands_offset.json" in text and "RUNNER_TEMP" not in text
    steps = wf["jobs"]["serve"]["steps"]
    peek = next(i for i, st in enumerate(steps) if st.get("id") == "peek")
    assert all("pending" in str(st.get("if", "")) for st in steps[peek + 1:])  # nothing installed when idle
    central = (ROOT / ".github/workflows/market-orchestrator.yml").read_text(encoding="utf-8")
    assert "dispatch_if_stale telegram-commands.yml 9" in central and "TELEGRAM_BOT_TOKEN" not in central


def test_new_commands_parse_and_confirm_only_resolves_unconfirmed(tmp_path):
    from datetime import datetime, timezone

    assert tc.parse("/options") == ("options", None) and tc.parse("/smallcaps") == ("smallcaps", None)
    assert tc.parse("/news") == ("news", None) and tc.parse("/confirm early") == ("confirm", "EARLY")
    assert tc.parse("/confirm X") == ("help", None)
    now = datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc)
    day = tmp_path / "daily_plan" / "2026-11-30"
    day.mkdir(parents=True)
    marker = {"status": "UNCONFIRMED", "items": {"a": {"status": "DELIVERED"}, "b": {"status": "UNCONFIRMED"}}}
    (day / "report_EARLY.json").write_text(json.dumps(marker))
    status = tc.answer("status", None, now, {}, tmp_path / "telegram")["text"]
    assert "/confirm EARLY" in status
    out = tc.answer("confirm", "EARLY", now, {}, tmp_path / "telegram")["text"]
    saved = json.loads((day / "report_EARLY.json").read_text())
    assert "1" in out and saved["status"] == "DELIVERED" and saved["items"]["b"]["confirmed_by_owner_at"]
    assert "SEC_USER_AGENT" in tc.answer("news", None, now, {}, tmp_path / "telegram")["text"]
    assert "مفاتيح Alpaca غير متاحة" in tc.answer("smallcaps", None, now, {}, tmp_path / "state" / "telegram")["text"]


def test_map_without_data_answers_in_arabic_and_shows_the_raw_reason_escaped(tmp_path, monkeypatch):
    """/map is the on-demand detail: the Arabic reason first, then the raw record in <code>, escaped."""
    from datetime import datetime, timezone

    from options_radar.telegram_ar import check_html

    now = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(tc, "_symbol_map", lambda symbol, now, env: (
        {"symbol": symbol, "state": "NO_DATA", "reason": "ACCOUNT_CREDENTIALS_NOT_CONFIGURED"}, {}))
    text = tc.answer("map", "NVDA", now, {}, tmp_path)["text"]
    assert "NVDA: لا بيانات — مفاتيح حساب المزود غير مضبوطة" in text
    assert "<code>ACCOUNT_CREDENTIALS_NOT_CONFIGURED</code>" in text
    monkeypatch.setattr(tc, "_symbol_map", lambda symbol, now, env: (
        {"symbol": symbol, "state": "NO_DATA", "reason": "odd <tag> & more"}, {}))
    text = tc.answer("map", "NVDA", now, {}, tmp_path)["text"]
    # already in /map: no pointer back to /map, the raw reason follows (review #511)
    assert "سبب غير مصنّف (النص الأصلي أدناه)" in text and "التفاصيل في /map" not in text
    assert "<code>odd &lt;tag&gt; &amp; more</code>" in text
    check_html(text)


def test_multi_part_replies_are_whole_messages_with_a_flood_cap():
    """Owner audit 2026-12-06: /options, /smallcaps, /news and /market sent pack(...)[0] and lost the rest."""
    assert tc.messages(["a"]) == {"text": "a"} and tc.messages(["a", "b"]) == {"texts": ["a", "b"]}
    assert "لا نتائج" in tc.messages(["", "  "])["text"]
    many = tc.messages([f"m{i}" for i in range(7)])
    assert many["texts"][:3] == ["m0", "m1", "m2"] and len(many["texts"]) == tc.MAX_PARTS
    assert "أُرسلت 3 من 7" in many["texts"][-1] and many["left_out"] == 4


def test_deliver_parts_sends_in_order_and_stops_at_the_first_failure():
    sent = []

    def ok(part, i):
        sent.append(part)
        return "DELIVERED"

    assert tc.deliver_parts({"texts": ["a", "b", "c"]}, ok) == {"status": "DELIVERED", "parts": 3, "delivered": 3}
    assert sent == ["a", "b", "c"]
    second = tc.deliver_parts({"texts": ["a", "b", "c"]}, lambda p, i: "DELIVERED" if i == 0 else "UNCONFIRMED")
    assert second == {"status": "PARTIAL", "parts": 3, "delivered": 1, "stopped_on": "UNCONFIRMED"}
    first = tc.deliver_parts({"text": "a"}, lambda p, i: "SEND_FAILED")
    assert first["status"] == "SEND_FAILED" and first["delivered"] == 0
    capped = tc.deliver_parts(tc.messages(["1", "2", "3", "4", "5"]), ok)
    assert capped["status"] == "DELIVERED" and capped["left_out"] == 2


def test_serve_sends_every_part_of_a_long_reply(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(tc, "_get_updates", lambda token, offset=None: [_update(20, "/news")])
    monkeypatch.setattr(tc, "answer", lambda *a: {"texts": ["<b>one</b>", "<b>two</b>"]})
    import scripts.telegram_transport as transport

    class Receipt:
        message_id = 5

    monkeypatch.setattr(transport, "get_chat", lambda chat: {"type": "private"})
    monkeypatch.setattr(transport, "send_html_message", lambda text, chat_id: sent.append(text) or Receipt())
    env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_OWNER_CHAT_ID": "42", "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
           "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true"}
    assert tc.serve(env, tmp_path) == 0 and sent == ["<b>one</b>", "<b>two</b>"]
    saved = json.loads((tmp_path / "telegram_commands_offset.json").read_text())
    assert saved["last_results"][0] == {"update_id": 20, "command": "news", "status": "DELIVERED", "parts": 2,
                                        "delivered": 2}
