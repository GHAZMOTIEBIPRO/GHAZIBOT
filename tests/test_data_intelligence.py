from datetime import datetime, timedelta, timezone

from options_radar import data_intelligence as di


def test_last_window_and_independent_checks():
    o = datetime(2026, 12, 29, 14, 30, tzinfo=timezone.utc)
    c = o + timedelta(minutes=210)
    assert di.window([(o, c)], o + timedelta(minutes=75)) is None
    assert di.window([(o, c)], c + timedelta(minutes=16)) == (c - timedelta(hours=1), c)
    start = c - timedelta(hours=1)

    def row(i, volume):
        return dict(t=start + timedelta(minutes=i), open=1., high=3., low=1., close=2., volume=volume)

    one = [row(i, 10) for i in range(60)]
    five = [row(i, 50) for i in range(0, 60, 5)]
    assert di.reconcile(one, five, start) == "MATCH"
    assert di.reconcile(one[1:], five, start) == "INCOMPLETE"
    assert di.reconcile(one + one[:1], five, start) == "INCOMPLETE"
    assert di.reconcile(one, five[1:], start) == "INCOMPLETE"
    one[4]["high"] = 4.
    assert di.reconcile(one, five, start) == "CONFLICT"


def test_no_authority_no_call():
    assert di.audit({}, [], None, {}) is None
    assert di.audit({"enabled": True, "reason": "OWNER_AUTHORIZED_INTERNAL_USE"}, [], None, {}) is None


def test_merge_preserves_feed_and_no_prices_in_report(monkeypatch):
    from options_radar.bar_providers import AlpacaBars

    end = datetime(2026, 12, 29, 21, tzinfo=timezone.utc)
    start = end - 60 * di.STEP
    bars = [dict(t=start+i*di.STEP, o=10., h=11., l=9., c=10., v=100.) for i in range(60)]
    refs = [dict(t=b["t"], open=10., high=11., low=9., close=10., volume=500.) for b in bars[::5]]

    def fetch(self, symbols, frame, first, last):
        assert frame == "1m" and first == start and last == end - di.STEP
        return {"status": "OK", "bars": {"SPY": bars, "QQQ": bars}, "feed": {"SPY": "sip", "QQQ": "iex"}}

    monkeypatch.setattr(AlpacaBars, "multi_bars", fetch)
    plans = {s: dict(_minute_reference=refs, available=True, provider="alpaca_sip", verified_windows=["5m"])
             for s in ("SPY", "QQQ")}
    data = dict(enabled=True, reason="OWNER_AUTHORIZED_INTERNAL_USE", plans=plans)
    report = di.audit(data, [(start, end)], end + 16*di.STEP, {"ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true"})
    assert report["counts"] == {"MATCH": 1, "INCOMPLETE": 5, "CONFLICT": 0}
    assert "bars" not in str(report) and "minute_window" not in plans["QQQ"]
    assert len(plans["SPY"]["minute_window"]["bars"]) == 60
