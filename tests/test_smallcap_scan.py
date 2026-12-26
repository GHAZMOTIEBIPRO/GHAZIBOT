"""Small-cap stages: like-for-like IEX RVOL, EXTENDED never early, forward moves (storage rules: test_state_storage_policy)."""


from options_radar import smallcap_scan as sc
from scripts import run_smallcap_scan as run


def _hist(n=60, base=5.0, rng=0.2, vol=100_000):
    return [{"o": base, "h": base + rng, "l": base - rng, "c": base, "v": vol} for _ in range(n)]


def _snap(price, vol, vw=None):
    return {"latestTrade": {"p": price, "t": "2026-11-30T15:00:00Z"}, "dailyBar": {"v": vol, "vw": vw or price}}


def test_stages_from_price_volume_and_range():
    h = _hist()
    # half the session gone: expected 50k; 150k traded -> RVOL 3, price above the 20d high, +10 %
    assert sc.evaluate("AAA", _snap(5.5, 150_000), h, 0.5)["stage"] == "CONFIRMED_MOVE"
    assert sc.evaluate("BBB", _snap(5.15, 100_000), h, 0.5)["stage"] == "BREAKOUT_WATCH"  # 2 % under the high, RVOL 2
    assert sc.evaluate("CCC", _snap(5.05, 120_000), h, 0.5)["stage"] in ("EARLY_ACTIVITY", "BREAKOUT_WATCH")
    late = sc.evaluate("DDD", _snap(6.6, 400_000), h, 0.5)
    assert late["stage"] == "EXTENDED" and "EXTENDED" not in sc.ALERT_STAGES  # +32 %: never an early detection


def test_eligibility_and_honest_labels():
    h = _hist()
    assert sc.evaluate("X", _snap(25.0, 1e6), h, 0.5)["eligible"] is False
    assert sc.evaluate("Y", _snap(5.0, 10_000), h, 0.5)["reason"].startswith("IEX dollar volume")
    assert sc.evaluate("Z", _snap(5.0, 1e6), h[:10], 0.5)["eligible"] is False
    ok = sc.evaluate("AAA", _snap(5.5, 150_000), h, 0.5)
    assert ok["feed"].startswith("IEX") and ok["probability"] is None
    assert ok["levels"]["trigger"] == 5.2 and len(ok["levels"]["targets"]) == 3 and "method" in ok["levels"]


def test_forward_moves_from_first_detection():
    moves = sc.forward_moves(10.0, 30, {35: 10.5, 45: 11.0, 60: 9.0}, 12.0)
    assert moves == {"5m": 5.0, "15m": 10.0, "30m": -10.0, "60m": None, "close": 20.0}


def test_universe_uses_listed_equities_and_sec_nyse(tmp_path):
    import json

    (tmp_path / "nasdaq_listed.json").write_text(json.dumps({"fields": ["symbol", "issuer", "etf", "equity"],
                                                             "rows": [["COGT", "x", 0, 1], ["QQQ", "y", 1, 0]]}))
    (tmp_path / "sec_company_tickers.json").write_text(json.dumps({"rows": [["BMY", "1", "b", "NYSE"],
                                                                             ["OTCX", "2", "o", "OTC"]]}))
    assert run.universe(tmp_path) == ["BMY", "COGT"]


def test_missing_risk_data_blocks_a_confirmed_opportunity():
    assert "مؤكدة" not in sc.STAGE_AR["CONFIRMED_MOVE"] and "بحثية" in sc.STAGE_AR["CONFIRMED_MOVE"]
    assert set(sc.UNCHECKED_RISKS) == {"halt_resume", "dilution_sec", "float_shares"}


def test_source_errors_are_bounded_and_sanitized(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import pytest
    monkeypatch.setattr(run.time, "sleep", lambda _: None)
    for code, label, attempts in [(401, "AUTH_REJECTED", 1), (403, "ACCESS_DENIED", 1),
                                  (302, "REQUEST_REJECTED", 1), (429, "RATE_LIMITED", 3),
                                  (503, "PROVIDER_UNAVAILABLE", 3)]:
        get = Mock(return_value=SimpleNamespace(status_code=code, headers={}))
        monkeypatch.setattr(run.requests, "get", get)
        with pytest.raises(run.SourceFailure) as error:
            run.snapshots(["AAA"], {"secret":"hidden"})
        assert str(error.value) == label and get.call_count == attempts
        assert get.call_args.kwargs["allow_redirects"] is False


def test_recover_timeout_without_foreign_rows(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import pytest
    monkeypatch.setattr(run.time, "sleep", lambda _: None)
    response = SimpleNamespace(status_code=200, json=lambda: {"AAA": {"latestTrade": {"p": 1}}})
    get = Mock(side_effect=[run.requests.Timeout("hidden"), response, response])
    monkeypatch.setattr(run.requests, "get", get)
    assert list(run.snapshots(["AAA"], {})) == ["AAA"]
    with pytest.raises(run.SourceFailure, match="UNEXPECTED_SYMBOLS"):
        run.snapshots(["BBB"], {})


def test_stale_trades_and_previous_day_volume_rejected():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 12, 23, 17, tzinfo=timezone.utc)
    opening, closing = now-timedelta(hours=2), now+timedelta(hours=4)
    assert run._fresh_trade(now.isoformat(), now, opening, closing)
    for stamp in [None, "invalid", now.replace(tzinfo=None).isoformat(),
                  (now-timedelta(minutes=6)).isoformat(), (now+timedelta(seconds=1)).isoformat()]:
        assert not run._fresh_trade(stamp, now, opening, closing)
    assert not run._fresh_trade(closing.isoformat(), closing, opening, closing)
    assert run._same_day_volume({"t": "2026-12-23T05:00:00Z"}, now)
    assert not run._same_day_volume({"t": "2026-12-22T05:00:00Z"}, now)


def test_missing_prior_bars_are_not_a_new_alert():
    from datetime import datetime, timedelta, timezone
    t = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)
    candidate = {"symbol":"AAA","stage":"BREAKOUT_WATCH"}
    assert run.new_since([candidate], {}, {}, t, t-timedelta(minutes=30),
                         t+timedelta(hours=5), {}, fetch=lambda *a: {}) == []


def test_repeated_history_page_cannot_inflate_volume(monkeypatch):
    import pytest
    monkeypatch.setattr(run, "_get", lambda *a: {"bars":{}, "next_page_token":"same"})
    with pytest.raises(run.SourceFailure, match="REPEATED_HISTORY_PAGE"):
        run.daily_history(["A"], "2026-12-01", "2026-12-21", {}, pause=lambda _: None)


def test_command_reports_failed_source_instead_of_no_opportunities(monkeypatch, tmp_path):
    from datetime import datetime, timezone
    from scripts import telegram_commands as tc

    def failed(*args):
        raise run.SourceFailure("ACCESS_DENIED")

    def answer():
        return tc.answer("smallcaps", None, datetime.now(timezone.utc),
                         {"ALPACA_API_KEY": "k", "ALPACA_SECRET_KEY": "s"},
                         tmp_path / "state" / "telegram")["text"]
    monkeypatch.setattr(run, "scan", failed)
    assert "تعذر التحقق" in answer()
    monkeypatch.setattr(run, "scan", lambda *args: {"coverage":{"snapshots": 0}})
    assert "لم تصل أسعار" in answer()


def test_no_successful_scan_baseline_when_snapshots_are_empty(monkeypatch):
    import sys
    from types import SimpleNamespace
    monkeypatch.setenv("ALPACA_API_KEY", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")
    monkeypatch.setattr(sys, "argv", ["run_smallcap_scan", "scan"])
    monkeypatch.setattr(run, "decide", lambda *args: SimpleNamespace(allowed=True))
    monkeypatch.setattr(run, "scan", lambda *args, **kwargs: {"coverage":{"universe":20, "snapshots":0}})
    assert run.main() == 1


def test_duplicate_history_rejected_even_when_token_changes(monkeypatch):
    from datetime import datetime, timezone
    from unittest.mock import Mock
    import pytest

    t = datetime(2026, 12, 21, 15, tzinfo=timezone.utc)
    page = {"bars": {"A": [dict(_hist(1)[0], t=t.isoformat())]}}
    for daily in (True, False):
        monkeypatch.setattr(run, "_get", Mock(side_effect=[dict(page, next_page_token="different"), page]))
        with pytest.raises(run.SourceFailure, match="INVALID_HISTORY_ORDER"):
            if daily:
                run.daily_history(["A"], "2026-12-01", "2026-12-21", {}, pause=lambda _: None)
            else:
                run.minute_bars(["A"], t, t.replace(hour=16), {})


def test_malformed_history_rejected_with_static_label(monkeypatch):
    import pytest

    bar = dict(_hist(1)[0], t="2026-12-21T05:00:00Z")
    for bad in (None, {}, [None], [dict(bar, c=0)], [dict(bar, h=float("nan"))],
                [dict(bar, v=True)], [dict(bar, t="2026-12-22T05:00:00Z")]):
        monkeypatch.setattr(run, "_get", lambda *a: {"bars": {"A": bad}})
        with pytest.raises(run.SourceFailure, match="INVALID_HISTORY_BAR"):
            run.daily_history(["A"], "2026-12-01", "2026-12-21", {}, pause=lambda _: None)


def test_completed_minutes_only_for_previous_scan(monkeypatch):
    from datetime import datetime, timezone
    from unittest.mock import Mock

    start = datetime(2026, 12, 21, 15, tzinfo=timezone.utc)
    stop = start.replace(minute=1, second=20)
    bar = dict(_hist(1)[0], t=start.isoformat())
    get = Mock(return_value={"bars": {"A": [bar]}})
    monkeypatch.setattr(run, "_get", get)
    assert run.minute_bars(["A"], start, stop, {}) == {"A": [bar]}
    assert datetime.fromisoformat(get.call_args.args[1]["end"]) < stop.replace(second=0)
