"""OMEGA P0 regressions: owner commands beyond the cap are kept, token loops are incomplete, parity legs fresh."""
import json
from datetime import date, datetime, timedelta, timezone

from options_radar import parity_reference as pr
from scripts import run_options_hunter as h
from scripts import telegram_commands as tc

NOW = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)


def _update(uid, text, chat=42):
    return {"update_id": uid, "message": {"chat": {"id": chat, "type": "private"}, "text": text}}


def test_owner_commands_beyond_the_cap_are_not_consumed(monkeypatch, tmp_path):
    updates = [_update(100 + i, "/help") for i in range(tc.MAX_COMMANDS + 2)] + [_update(200, "/help", 7)]
    monkeypatch.setattr(tc, "_get_updates", lambda token, offset=None: updates)
    import scripts.telegram_transport as transport

    class Receipt:
        message_id = 1

    monkeypatch.setattr(transport, "get_chat", lambda chat: {"type": "private"})
    monkeypatch.setattr(transport, "send_html_message", lambda text, chat_id: Receipt())
    env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_OWNER_CHAT_ID": "42", "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
           "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true"}
    assert tc.serve(env, tmp_path) == 0
    saved = json.loads((tmp_path / "telegram_commands_offset.json").read_text())
    assert len(saved["last_results"]) == tc.MAX_COMMANDS
    assert saved["next_offset"] == 100 + tc.MAX_COMMANDS  # the sixth owner command is answered next run


def test_repeated_page_token_is_an_incomplete_chain(monkeypatch):
    calls = []

    def fake_get(url, params, headers):
        calls.append(params.get("page_token"))
        if "snapshots" in url:
            return 200, {"snapshots": {f"S{len(calls)}": {}}, "next_page_token": "same"}
        return 200, {"option_contracts": [{"symbol": f"C{len(calls)}"}], "next_page_token": "same"}

    monkeypatch.setattr(h, "_get", fake_get)
    audit = {}
    h.chain("SPXW", "2026-12-05", {}, audit=audit)
    assert audit["snapshots_complete"] is False and len(calls) == 2  # stopped at the loop, not at the page cap
    calls.clear()
    h.open_interest("SPXW", "2026-12-05", {}, audit=audit)
    assert audit["contracts_complete"] is False and len(calls) == 2


def _snap(t, bid=1.0, ask=1.1):
    return {"latestQuote": {"bp": bid, "ap": ask, "t": t.isoformat().replace("+00:00", "Z")}}


def test_fresh_only_uses_absolute_age_and_rejects_future_quotes():
    snaps = {"A": _snap(NOW - timedelta(seconds=30)), "B": _snap(NOW - timedelta(seconds=300)),
             "C": _snap(NOW + timedelta(seconds=5)), "D": {}, "E": None}
    assert set(pr.fresh_only(snaps, NOW, 120)) == {"A"}


def test_model_greeks_see_only_fresh_legs(monkeypatch):
    seen = {}

    def fake_forward(snaps, **kw):
        seen["legs"] = set(snaps)
        return {"status": "INSUFFICIENT_PAIRS"}

    monkeypatch.setattr(pr, "implied_forward", fake_forward)
    row = {"root": "SPXW", "expiry": date(2026, 12, 4).isoformat(), "delta": None}
    snaps = {"SPXW": {"fresh": _snap(NOW - timedelta(seconds=10)), "old": _snap(NOW - timedelta(seconds=200))}}
    h.model_greeks([row], snaps, NOW)
    assert seen["legs"] == {"fresh"}  # a 200 s old leg never enters the parity forward
