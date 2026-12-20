"""Owner-local phase router: PRE / DURING / CONFIRMED research, not trade signals.

Default is preview; private delivery requires an explicit command, consent,
existing source policy attestations and a verified owner destination. No prices,
contract IDs, news, filings or public output. Never dispatch in CI.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import tempfile
import unittest
import warnings
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

try:
    from scripts import future_engine_bridge as bridge
    from scripts import future_engine_owner_console as console
except ModuleNotFoundError:
    import future_engine_bridge as bridge
    import future_engine_owner_console as console

SOURCE_POLICY = ["alpaca_iex", "alpaca_indicative_options"]
SESSION = ("INDICATIVE_CONTEXT_ONLY", "CATALOG_CONTEXT_ONLY")
PHASE_AR = {"PRE": "قبل الحركة", "DURING": "أثناء الحركة", "CONFIRMED": "تطابق قاعدة التأكيد"}
SIDE_AR = {"UP": "ميل صاعد", "DOWN": "ميل هابط"}


@dataclass(frozen=True)
class Event:
    symbol: str
    phase: str
    side: str
    session: str

    def key(self) -> str:
        return "|".join((self.session, self.symbol, self.phase, self.side))


def route(sync, fusion, clock: datetime) -> tuple[str, list[Event]]:
    """Use the same verified pair, then independently admit only coherent phases."""
    context = bridge.bridge(sync, fusion, clock)
    if not console.valid_report(context):
        return context["status"], []
    by_symbol = {a["symbol"]: a for a in fusion["assets"]}
    events = []
    for row in context["assets"]:
        if row["underlying_phase_path"] != "PHASE_REVIEW_ONLY" or row["option_path"] not in SESSION:
            continue
        symbol = row["symbol"]
        asset = by_symbol.get(symbol, {})
        capture = bridge.obj(bridge.obj(sync["options"]).get(symbol))
        try:
            capture_time = bridge.stamp(capture.get("as_of"))
            bar_time = bridge.stamp(asset["price"]["last_bar"])
            ny = ZoneInfo("America/New_York")
            session = capture_time.astimezone(ny).date()
            if (capture.get("market_open_at_capture") is not True
                    or bridge.elapsed(capture.get("as_of"), clock) > 180
                    or bar_time.astimezone(ny).date() != session
                    or bar_time > capture_time):
                continue
        except (KeyError, ValueError, OverflowError):
            continue
        matches = asset["price"]["matches"]
        # Bridge already validates phases/sides; only eligible exact pairs cross.
        sides = {m["side"] for m in matches if isinstance(m, dict)}
        if len(sides) != 1 or next(iter(sides)) not in SIDE_AR:
            continue
        side = next(iter(sides))
        for phase in row["phases"]:
            if phase in PHASE_AR:
                events.append(Event(symbol, phase, side, session.isoformat()))
    return ("RESEARCH_REVIEW_READY" if events else "NO_ELIGIBLE_RESEARCH_PHASES"), events


def load_events() -> tuple[str, list[Event]]:
    console.local_only()
    home = Path.home()
    return route(
        bridge.read_report(home / ".ghazi-sync/latest.json"),
        bridge.read_report(home / ".ghazi-fusion/latest.json"),
        datetime.now(UTC),
    )


def render(events: list[Event]) -> str:
    lines = ["GHAZI FUTURE Ω | رصد بحثي خاص", "شموع IEX متأخرة؛ الأوبشن استرشادي فقط."]
    for e in events:
        lines.append(f"{e.symbol} | {PHASE_AR[e.phase]} | {SIDE_AR[e.side]}")
    lines.append("هذه مراحل قواعد بحثية، وليست إشارة دخول أو تأكيد ربح أو توصية CALL/PUT.")
    return "\n".join(lines)


class Ledger:
    """One local writer, opaque dedupe keys only. Reserve BEFORE any send.

    Ambiguous or failed sends are not automatically retried. No market prices,
    symbols, stages, account credentials or report bodies are persisted.
    """
    def __init__(self, root: Path):
        self.root = root

    def reserve(self, events: list[Event], clock: datetime) -> list[Event]:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink() or self.root.stat().st_mode & 0o077:
            raise ValueError("LEDGER_DIRECTORY_NOT_PRIVATE")
        path = self.root / "dedupe.sqlite"
        if path.is_symlink():
            raise ValueError("LEDGER_PATH_UNSAFE")
        old_umask = os.umask(0o077)
        try:
            conn = sqlite3.connect(path, timeout=5)
        finally:
            os.umask(old_umask)
        try:
            if path.stat().st_mode & 0o077:
                raise ValueError("LEDGER_FILE_NOT_PRIVATE")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("CREATE TABLE IF NOT EXISTS salt (id INTEGER PRIMARY KEY CHECK(id=1), secret BLOB NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS attempt (digest BLOB PRIMARY KEY, created INTEGER NOT NULL)")
            conn.execute("INSERT OR IGNORE INTO salt VALUES(1, ?)", (secrets.token_bytes(32),))
            salt = conn.execute("SELECT secret FROM salt WHERE id=1").fetchone()[0]
            now = int(clock.timestamp())
            conn.execute("DELETE FROM attempt WHERE created < ?", (now - 14 * 86400,))
            new = []
            for e in events:
                digest = hmac.new(salt, e.key().encode(), hashlib.sha256).digest()
                if conn.execute("INSERT OR IGNORE INTO attempt VALUES(?, ?)", (digest, now)).rowcount:
                    new.append(e)
            conn.commit()
            return new
        finally:
            conn.close()


def get_policy():
    # Repository runtime uses the central policy; the Termux installation may
    # fetch that exact pinned source as a standalone module.
    try:
        from options_radar import output_policy
    except ModuleNotFoundError:
        import future_engine_output_policy as output_policy
    return output_policy


def authorize(policy, env) -> bool:
    # Additional explicit, independent record that the owner checked provider
    # permission for derived self-only Telegram delivery. A key is not a license.
    return (
        env.get("GHAZI_PRIVATE_DERIVED_DELIVERY_VERIFIED", "").strip().lower() == "true"
        and policy.decide_all(SOURCE_POLICY, "telegram_private", env).allowed
    )


def attempt_delivery(policy, env, api, expected_bot: str, loader, ledger, confirm) -> str:
    if not authorize(policy, env):
        return "DENIED_BY_SOURCE_POLICY"
    chat_id = env.get("TELEGRAM_OWNER_CHAT_ID", "").strip()
    if (not re.fullmatch(r"[0-9]{1,16}", chat_id)
            or not 0 < int(chat_id) < 2**52
            or console.USERNAME_PATTERN.fullmatch(expected_bot) is None):
        return "OWNER_OR_BOT_ID_INVALID"
    status, events = loader()
    if status != "RESEARCH_REVIEW_READY" or not events:
        return status
    try:
        me = api.call("getMe", {})
        if me.get("is_bot") is not True or str(me.get("username", "")).casefold() != expected_bot.casefold():
            return "BOT_IDENTITY_MISMATCH"
    except console.BotApiError:
        return "BOT_IDENTITY_UNVERIFIED"

    def get_chat(destination):
        result = api.call("getChat", {"chat_id": int(destination)})
        if type(result.get("id")) is not int or result["id"] != int(destination):
            raise ValueError("CHAT_ID_MISMATCH")
        return result

    verification, _ = policy.destination_status(env, get_chat)
    if verification != "OK":
        return verification
    if not confirm(events):
        return "CANCELLED_NO_SEND"
    # Refresh the entire paired report after interactive consent. Do not send
    # newly arrived or changed events that were not in the consent preview.
    _, fresh = loader()
    approved = {e.key() for e in events}
    current = [e for e in fresh if e.key() in approved]
    if not current:
        return "EVENTS_NO_LONGER_CURRENT"
    # deliver_private independently checks source policy and chat again.
    # Reserve only inside its send callback, after all checks. The callback
    # never retries; an unverified response leaves the reservation in place.
    outcome = "NOT_ATTEMPTED"

    def send(_text, destination):
        nonlocal outcome
        _, current_at_post = loader()
        consented = {e.key() for e in current}
        eligible = [e for e in current_at_post if e.key() in consented]
        if not eligible:
            outcome = "EVENTS_NO_LONGER_CURRENT"
            return SimpleNamespace(message_id=None)
        reserved = ledger.reserve(eligible, datetime.now(UTC))
        if not reserved:
            outcome = "ALREADY_REVIEWED_OR_ATTEMPTED"
            return SimpleNamespace(message_id=None)
        try:
            receipt = api.call("sendMessage", {
                "chat_id": int(destination),
                "text": render(reserved),
                "disable_notification": False,
            })
        except console.BotApiError:
            outcome = "SEND_UNCONFIRMED_NO_RETRY"
            return SimpleNamespace(message_id=None)
        chat = bridge.obj(receipt.get("chat"))
        message_id = receipt.get("message_id")
        if (type(message_id) is int and message_id > 0
                and chat.get("type") == "private" and type(chat.get("id")) is int
                and chat["id"] == int(destination)):
            outcome = "DELIVERED"
            return SimpleNamespace(message_id=message_id)
        outcome = "SEND_UNCONFIRMED_NO_RETRY"
        return SimpleNamespace(message_id=None)

    result = policy.deliver_private(
        "OWNER-APPROVED_LOCAL_RESEARCH", sources=SOURCE_POLICY, env=env, get_chat=get_chat, send=send
    )
    if result == "DELIVERED" and outcome == "DELIVERED":
        return "PRIVATE_RESEARCH_DELIVERED"
    if result == "DELIVERED":
        return "SEND_UNCONFIRMED_NO_RETRY"
    return outcome if outcome != "NOT_ATTEMPTED" else result


def send_interactive() -> str:
    policy = get_policy()
    env = dict(os.environ)
    if not authorize(policy, env):
        return "DENIED_BY_SOURCE_POLICY"
    status, events = load_events()
    if not events:
        return status
    token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass("Telegram bot token (hidden): ").strip()
    env["TELEGRAM_OWNER_CHAT_ID"] = env.get("TELEGRAM_OWNER_CHAT_ID", "").strip() or input(
        "Your private numeric Telegram chat ID: "
    ).strip()
    bot = env.get("TELEGRAM_EXPECTED_BOT_USERNAME", "").strip() or input("Bot username: ").strip()
    env["TELEGRAM_OWNER_USERNAME"] = env.get("TELEGRAM_OWNER_USERNAME", "").strip() or input(
        "Owner username (blank if none): "
    ).strip().lstrip("@")
    api = console.LocalTelegram(token)

    def confirm(approved):
        print(render(approved))
        return input("Send this private RESEARCH review? Type SEND: ").strip() == "SEND"

    return attempt_delivery(
        policy, env, api, bot.lstrip("@"), load_events,
        Ledger(Path.home() / ".ghazi-private-alert-gate"), confirm,
    )


class RouterTests(unittest.TestCase):
    def setUp(self):
        # Reuse the bridge's synthetic baseline; an actual market or API is never called.
        fixture = bridge.BridgeTests()
        fixture.setUp()
        self.clock = fixture.clock
        self.sync = fixture.sync
        self.fusion = fixture.fusion
        self.asset = fixture.asset

    def test_research_phase(self):
        status, events = route(self.sync, self.fusion, self.clock)
        self.assertEqual(status, "RESEARCH_REVIEW_READY")
        self.assertEqual([(e.symbol, e.phase, e.side) for e in events], [("SPY", "PRE", "UP")])
        self.assertNotIn("12345.67", render(events))

    def test_closed(self):
        self.sync["options"]["SPY"]["market_open_at_capture"] = False
        self.assertEqual(route(self.sync, self.fusion, self.clock)[1], [])

    def test_stale(self):
        self.sync["generated_at"] = (self.clock - timedelta(hours=1)).isoformat()
        self.assertEqual(route(self.sync, self.fusion, self.clock)[1], [])

    def test_conflict(self):
        self.asset["price"]["matches"].append({"phase": "DURING", "side": "DOWN"})
        self.assertEqual(route(self.sync, self.fusion, self.clock)[1], [])

    def test_options_stale(self):
        self.sync["options"]["SPY"]["as_of"] = (self.clock - timedelta(minutes=4)).isoformat()
        self.assertEqual(route(self.sync, self.fusion, self.clock)[1], [])

    def test_future_time(self):
        self.asset["price"]["last_bar"] = (self.clock + timedelta(minutes=1)).isoformat()
        self.assertEqual(route(self.sync, self.fusion, self.clock)[1], [])

    def test_three_independent_phases(self):
        self.asset["price"]["matches"].extend([{"phase": "DURING", "side": "UP"}, {"phase": "CONFIRMED", "side": "UP"}])
        self.assertEqual([e.phase for e in route(self.sync, self.fusion, self.clock)[1]], list(bridge.PHASES))

    def test_ledger_dedupes_per_phase_session_side(self):
        _, events = route(self.sync, self.fusion, self.clock)
        with tempfile.TemporaryDirectory() as folder:
            ledger = Ledger(Path(folder) / "private")
            self.assertEqual(ledger.reserve(events, self.clock), events)
            self.assertEqual(ledger.reserve(events, self.clock), [])
            separate = Event("SPY", "DURING", "UP", events[0].session)
            self.assertEqual(ledger.reserve([separate], self.clock), [separate])
            self.assertNotIn(b"SPY", (ledger.root / "dedupe.sqlite").read_bytes())

    def test_permission_default_deny(self):
        policy = SimpleNamespace(decide_all=lambda s, u, e: SimpleNamespace(allowed=True))
        api = console.MockApi()
        self.assertEqual(attempt_delivery(policy, {}, api, "expected_bot", lambda: ("", []), None,
                                          lambda _: True), "DENIED_BY_SOURCE_POLICY")
        self.assertFalse(api.calls)

    def test_group_and_delivery_with_real_policy(self):
        policy = get_policy()
        env = {
            "GHAZI_PRIVATE_DERIVED_DELIVERY_VERIFIED": "true",
            "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
            "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true",
            "TELEGRAM_OWNER_CHAT_ID": "12345",
            "TELEGRAM_OWNER_USERNAME": "owner",
        }
        api = console.MockApi()
        loader = lambda: route(self.sync, self.fusion, self.clock)
        api.chat["type"] = "group"
        with tempfile.TemporaryDirectory() as folder:
            ledger = Ledger(Path(folder) / "private")
            self.assertEqual(attempt_delivery(policy, env, api, "expected_bot", loader, ledger, lambda _: True),
                             "DESTINATION_NOT_PRIVATE")
            self.assertFalse(ledger.root.exists())
            api.chat["type"] = "private"
            self.assertEqual(attempt_delivery(policy, env, api, "expected_bot", loader, ledger, lambda _: True),
                             "PRIVATE_RESEARCH_DELIVERED")
            self.assertEqual(attempt_delivery(policy, env, api, "expected_bot", loader, ledger, lambda _: True),
                             "ALREADY_REVIEWED_OR_ATTEMPTED")
            self.assertEqual(sum(m == "sendMessage" for m, _ in api.calls), 1)

    def test_ambiguous_send_not_retried(self):
        policy = get_policy()
        env = {"GHAZI_PRIVATE_DERIVED_DELIVERY_VERIFIED": "true", "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
               "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true", "TELEGRAM_OWNER_CHAT_ID": "12345"}
        api = console.MockApi()
        api.fail_at = "sendMessage"
        loader = lambda: route(self.sync, self.fusion, self.clock)
        with tempfile.TemporaryDirectory() as folder:
            ledger = Ledger(Path(folder) / "private")
            self.assertEqual(attempt_delivery(policy, env, api, "expected_bot", loader, ledger, lambda _: True),
                             "SEND_UNCONFIRMED_NO_RETRY")
            self.assertEqual(attempt_delivery(policy, env, api, "expected_bot", loader, ledger, lambda _: True),
                             "ALREADY_REVIEWED_OR_ATTEMPTED")
        self.assertEqual(sum(m == "sendMessage" for m, _ in api.calls), 1)

    def test_owner_permission_missing(self):
        env = {"GHAZI_PRIVATE_DERIVED_DELIVERY_VERIFIED": "true", "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true"}
        self.assertFalse(authorize(get_policy(), env))

    def test_expired_after_consent(self):
        policy = get_policy()
        env = {"GHAZI_PRIVATE_DERIVED_DELIVERY_VERIFIED": "true", "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
               "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true", "TELEGRAM_OWNER_CHAT_ID": "12345"}
        api = console.MockApi()
        responses = iter([route(self.sync, self.fusion, self.clock), ("REPORTS_NOT_CURRENT", [])])
        self.assertEqual(attempt_delivery(policy, env, api, "expected_bot", lambda: next(responses), None,
                                          lambda _: True), "EVENTS_NO_LONGER_CURRENT")
        self.assertFalse(any(m == "sendMessage" for m, _ in api.calls))

    def test_consent_refused(self):
        policy = get_policy()
        env = {"GHAZI_PRIVATE_DERIVED_DELIVERY_VERIFIED": "true", "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
               "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true", "TELEGRAM_OWNER_CHAT_ID": "12345"}
        api = console.MockApi()
        self.assertEqual(attempt_delivery(policy, env, api, "expected_bot", lambda: route(self.sync, self.fusion,
                         self.clock), None, lambda _: False), "CANCELLED_NO_SEND")
        self.assertFalse(any(m == "sendMessage" for m, _ in api.calls))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--send", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(RouterTests)
        raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)
    try:
        console.local_only()
        if args.send:
            status = send_interactive()
            print(status)
            raise SystemExit(0 if status == "PRIVATE_RESEARCH_DELIVERED" else 2)
        status, events = load_events()
        print(status)
        if events:
            print(render(events))
        print("OWNER LOCAL PREVIEW | NOTHING SENT")
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print("CANCELLED_NO_AUTOMATIC_RETRY")
        raise SystemExit(2) from None
    except (ValueError, OSError, OverflowError, ImportError, sqlite3.Error, console.BotApiError, KeyError):
        print("LOCAL_GATE_UNAVAILABLE_OR_INVALID")
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
