"""PRO-P0a: the options hunter's session comes from the XNYS calendar (holidays, early closes), fails
closed without it, nothing is confirmed outside the session, and ages are measured at send time."""
from datetime import date, datetime, timezone

from options_radar import alpaca_chain as ac
from options_radar import tg_layout as ui
from scripts import render_message_samples as samples
from scripts import run_options_hunter as h

UTC = timezone.utc


def test_regular_session_from_the_calendar():
    s = h.session_state(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))  # Monday 10:00 New York
    assert s["in_session"] is True and s["is_session_day"] is True and s["calendar"] == "XNYS"
    assert s["close"] == datetime(2026, 12, 7, 21, 0, tzinfo=UTC)
    before_open = h.session_state(datetime(2026, 12, 7, 13, 30, tzinfo=UTC))  # 08:30 New York: pre-open slot
    assert before_open["in_session"] is False and before_open["is_session_day"] is True


def test_holiday_is_not_a_session_on_a_weekday():
    s = h.session_state(datetime(2026, 12, 25, 16, 0, tzinfo=UTC))  # Friday, Christmas: 11:00 New York
    assert s["in_session"] is False and s["is_session_day"] is False and s["close"] is None


def test_early_close_ends_the_session_and_settles_todays_contracts():
    # 2026-11-27, the day after Thanksgiving, closes at 13:00 New York (18:00 UTC)
    during = h.session_state(datetime(2026, 11, 27, 17, 30, tzinfo=UTC))
    after = h.session_state(datetime(2026, 11, 27, 18, 30, tzinfo=UTC))  # 13:30 New York
    assert during["in_session"] is True and after["in_session"] is False and after["is_session_day"] is True
    assert after["close"] == datetime(2026, 11, 27, 18, 0, tzinfo=UTC)
    assert h.dte_anchor(datetime(2026, 11, 27, 17, 30, tzinfo=UTC), after["close"]) == date(2026, 11, 27)
    assert h.dte_anchor(datetime(2026, 11, 27, 18, 30, tzinfo=UTC), after["close"]) == date(2026, 11, 28)
    # without a close (no session or no calendar) the 16:00 New York rule is kept
    assert h.dte_anchor(datetime(2026, 12, 25, 22, 0, tzinfo=UTC), None) == date(2026, 12, 26)
    assert h.dte_anchor(datetime(2026, 12, 25, 20, 0, tzinfo=UTC), None) == date(2026, 12, 25)


def test_calendar_failure_fails_closed(monkeypatch):
    import options_radar.market_clock as mc

    def broken(now):
        raise RuntimeError("calendar unavailable")

    monkeypatch.setattr(mc, "market_clock_state", broken)
    s = h.session_state(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    assert s == {"in_session": False, "is_session_day": None, "close": None, "calendar": "UNAVAILABLE"}


def _row(**kw):
    base = {"contract": "X", "type": "CALL", "spread_pct": 0.05, "volume": 1000, "vol_to_oi_ratio": None, "mid": 1.0,
            "prev_close": 0.9}
    return {**base, **kw}


def test_nothing_is_confirmed_outside_the_session():
    kw = {"bucket_median_volume": 100.0, "quote_age_s": 30, "underlying_change_pct": 0.8}
    assert ac.classify(_row(volume=600), in_session=True, **kw)[0] == "CONFIRMED_BY_AVAILABLE_DATA"
    cls, reasons = ac.classify(_row(volume=600), in_session=False, **kw)
    assert cls == "UNUSUAL_ACTIVITY" and reasons[0] == ac.OFF_SESSION
    assert ui.reason_ar(reasons[0]) == "خارج الجلسة: لقطة تاريخية لا تأكيد"
    early, why = ac.classify(_row(volume=250), in_session=False, **{**kw, "underlying_change_pct": None})
    assert early == "EARLY_WATCH" and why[0] == ac.OFF_SESSION
    rejected, why = ac.classify(_row(volume=150), in_session=False, **kw)
    assert rejected == "REJECTED" and ac.OFF_SESSION not in why


def test_header_age_is_measured_at_send_time_and_says_outside_the_session():
    result = samples.options_result()  # newest quote 15:14:52 UTC
    at_send = datetime(2026, 11, 30, 15, 30, tzinfo=UTC)
    text = "\n".join(h.render(result, at_send))
    assert "قبل 15 د" in text and "أقدم من 15 دقيقة" in text and "قبل 8 ث" not in text
    off = {**result, "in_session": False}
    assert "خارج الجلسة — العروض لقطة تاريخية" in "\n".join(h.render(off, samples.NOW))
    fresh = "\n".join(h.render(result, samples.NOW))
    assert "قبل 8 ث" in fresh and "⚠️" not in fresh.split("\n\n")[0]


def test_no_digest_on_an_exchange_holiday(monkeypatch, capsys):
    for k, v in {"ALPACA_API_KEY": "k", "ALPACA_SECRET_KEY": "s", "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
                 "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("OPTIONS_HUNTER_DRY_RUN", raising=False)
    monkeypatch.setattr(h, "digest_window", lambda now: now)
    monkeypatch.setattr(h, "session_state", lambda now: {"in_session": False, "is_session_day": False,
                                                         "close": None, "calendar": "XNYS"})

    def no_hunt(env, now):
        raise AssertionError("no chain request on a holiday")

    monkeypatch.setattr(h, "hunt", no_hunt)
    assert h.main() == 0
    assert "not an XNYS session day" in capsys.readouterr().out
