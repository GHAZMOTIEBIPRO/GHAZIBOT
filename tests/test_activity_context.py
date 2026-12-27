"""Synthetic, no network. Session boundaries, missing evidence and aggregate log isolation."""
from datetime import datetime, timedelta, timezone

from options_radar import activity_context as ac

NOW = datetime(2026, 11, 30, 15, 15, tzinfo=timezone.utc)


def example(n=5):
    base = {"underlying": "META", "root": "META", "expiry": "2026-12-04", "type": "CALL",
            "ask": 2.1, "bid": 2, "open_interest": 500, "open_interest_date": "2026-11-27",
            "contract_size": 100, "underlying_change_pct": 1, "quote_time": NOW.isoformat()}
    rows = [dict(base, contract=str(i), strike=700+i, volume=100 if i else 1000) for i in range(n+1)]
    snaps = {r["contract"]: {"dailyBar": {"t": "2026-11-30T05:00:00Z", "v": r["volume"], "vw": 2}}
             for r in rows}
    stocks = {"META": {"price": 707, "vwap": 701, "previous": "2026-11-27",
                       "start": NOW - timedelta(minutes=45), "close": NOW + timedelta(hours=5),
                       "trade_time": NOW}}
    row = dict(rows[0])
    ac.attach([row], rows, {"META": snaps}, stocks, NOW)
    return row


def test_private_card():
    r = example()
    out = " ".join(ac.describe(r, NOW))
    assert "5 من 5" in out and "ليست نسبة نجاح" in out and "200,000$" in out
    assert "10.00×" in out and "غير مثبتة" in out
    r["type"] = "PUT"
    assert "3 من 5" in " ".join(ac.describe(r, NOW))


def test_no_invented_evidence():
    r = example(4)
    r.update(open_interest_date="2026-11-20", contract_size=None)
    r["owner_context"]["vwap"] = None
    out = " ".join(ac.describe(r, NOW))
    assert "2 من 5" in out and "تقديرية" not in out and "غير موثق" in out


def test_clock_gate():
    r = example()
    assert not ac.describe(r, NOW + timedelta(seconds=301))
    assert not ac.describe(r, NOW - timedelta(seconds=1))
    r["quote_time"] = (NOW - timedelta(seconds=121)).isoformat()
    assert not ac.describe(r, NOW)
    assert not ac.same_day("2026-11-29T15:00:00Z", NOW)
    assert not ac.same_day("2026-11-30T12:00:00", NOW)


def test_telegram_and_log_isolation():
    from scripts import render_message_samples as samples
    from scripts import run_options_hunter as hunter

    result = samples.options_result()
    result["in_session"] = True
    row = result["budget"]["later"][0]
    row.update(owner_context=example()["owner_context"], underlying_change_pct=1)
    result["ranked"] = {"example": [row]}
    for compact in (True, False):
        parts = hunter.render(result, NOW, compact=compact)
        assert "هوية المؤسسات" in " ".join(parts)
        assert all(len(p) <= 4096 for p in parts)
    assert "owner_context" not in str(hunter.public_diagnostics(result))


def test_range_location_not_flow():
    bar = {"t": "2026-11-30T05:00:00Z", "h": 110, "l": 100, "c": 109, "v": 500}
    assert round(ac.range_pressure(bar, NOW), 2) == 0.8
    assert ac.range_pressure(dict(bar, h=100), NOW) is None
    assert ac.range_pressure(dict(bar, c=115), NOW) is None
    assert ac.range_pressure(dict(bar, v=0), NOW) is None
    assert ac.range_pressure(bar, NOW + timedelta(days=1)) is None
