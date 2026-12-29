"""Synthetic scheduled watch tests, no sends."""
from datetime import datetime, timedelta, timezone

from options_radar import watch_quality as wq
from options_radar.telegram_ar import check_html
from scripts.run_options_hunter import scheduled_watch

AT = datetime(2026, 12, 28, 16, tzinfo=timezone.utc)
WINDOW = (AT - timedelta(minutes=90), AT + timedelta(hours=5), "2026-12-24")
ROW = {"contract": "MU261228P00745000", "root": "MU", "underlying": "MU", "type": "PUT",
       "strike": 745, "expiry": "2026-12-28", "dte": 0, "contract_size": 100, "volume": 100,
       "bid": 2.4, "ask": 2.6, "spread_pct": .001, "quote_time": AT.isoformat(),
       "feed": "indicative", "execution_grade": False, "class": "UNUSUAL_ACTIVITY",
       "confirmation_at": AT, "underlying_change_pct": -1.3}


def report(*rows):
    return {"session_bounds": WINDOW, "in_session": True,
            "budget": {"decision": "CANDIDATES", "today_0dte": rows, "later": []}}


def test_contract_rechecked_at_send_without_relying_on_chain_age():
    assert len(wq.shortlist(report(ROW), AT + timedelta(seconds=60))) == 1
    for age in (60.01, -1, 901):
        assert not scheduled_watch(report(ROW), AT + timedelta(seconds=age))
    assert not scheduled_watch(report(ROW), WINDOW[1])
    assert not scheduled_watch({**report(ROW), "session_bounds": None}, AT)


def test_bad_identity_and_market_evidence_suppress_alert():
    for key, bad in [("bid", 2.39), ("ask", 2.39), ("volume", float("nan")), ("feed", "opra"),
                     ("class", "EARLY_WATCH"), ("quote_time", None), ("ask", float("inf")),
                     ("contract_size", 10), ("root", "SPY"), ("strike", 746), ("dte", 1),
                     ("expiry", "2026-12-29"), ("type", "CALL"), ("contract", "MU1261228P00745000")]:
        assert not scheduled_watch(report({**ROW, key: bad}), AT), key
    assert not scheduled_watch(report({**ROW, "ask": 3.1, "bid": 3.0}), AT)


def test_duplicate_stale_and_fresh_rows_are_isolated():
    old = {**ROW, "quote_time": (AT - timedelta(seconds=90)).isoformat()}
    text, = scheduled_watch(report(old, ROW, ROW), AT)
    check_html(text)
    assert text.count("PUT 745") == 1 and "8.0%" in text and "260$" in text
    assert "عمر العرض 0 ث" in text and "متأخرة 15 دقيقة" in text
    assert ROW["spread_pct"] == .001


def test_stale_stock_move_never_supports_confirmation():
    old = {**ROW, "confirmation_at": AT - timedelta(seconds=61)}
    assert "غير متحققة" in scheduled_watch(report(old), AT)[0]
    assert not scheduled_watch(report({**old, "class": "CONFIRMED_BY_AVAILABLE_DATA"}), AT)
