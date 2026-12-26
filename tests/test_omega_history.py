"""Synthetic responses only. Never authorize a real account in CI."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from options_radar import optional_massive_research as market

NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
ENV = {"MASSIVE_API_KEY": "fixture", "MASSIVE_NONDISPLAY_LICENSE_CONFIRMED": "true",
       "MASSIVE_INTRADAY_AUTHORIZED_TICKERS": "I:NDX,I:SPX,SPY"}


def fixture(ticker="I:NDX"):
    rows = []
    for start, end in market.completed_sessions(NOW):
        while start < end:
            rows.append(dict(t=int(start.timestamp()*1000), o=100, h=102, l=98, c=101))
            start += timedelta(minutes=5)
        rows.append(dict(t=int(end.timestamp()*1000), o=400, h=500, l=300, c=400))
    return dict(ticker=ticker, status="OK", results=rows)


def reply(body, code=200):
    return SimpleNamespace(json=lambda: body, content=b"{}", status_code=code)


def test_short_session_holiday_and_isolated_close():
    sessions = market.completed_sessions(NOW)
    assert sessions[-1][1].hour == 18 and sessions[-1][1].day == 24
    five, fifteen = market.intraday_frames(fixture(), "I:NDX", sessions)
    assert len(five) == 276 and len(fifteen) == 92
    assert fifteen.High.max() == 102 and "Volume" not in fifteen.columns
    assert five.index[-1]+timedelta(minutes=5) == sessions[-1][1]


@pytest.mark.parametrize("failure", ["duplicate", "gap", "wrong", "inverted", "partial"])
def test_no_fake_complete_history(failure):
    data = fixture()
    if failure == "duplicate":
        data["results"].append(data["results"][0])
    if failure == "gap":
        del data["results"][20]
    if failure == "wrong":
        data["ticker"] = "QQQ"
    if failure == "inverted":
        data["results"][10]["l"] = 200
    if failure == "partial":
        data["next_url"] = "never-follow"
    with pytest.raises(ValueError):
        market.intraday_frames(data, "I:NDX", market.completed_sessions(NOW))


def test_deny_before_fetch_even_with_key():
    http = Mock()
    for field in ENV:
        result = market.private_history({k:v for k,v in ENV.items() if k != field}, session=http)
        assert result["blocked"] and not result["trade_ready"]
    http.get.assert_not_called()


def test_entitlement_isolation_and_timeframes():
    http = Mock()
    http.get.side_effect = [reply(fixture()), reply({"status":"NOT_ENTITLED"}), reply(fixture("SPY"))]
    r = market.private_history(ENV, now=NOW, session=http)
    assert r["routes"]["I:SPX"] == "ACCESS_DENIED" and r["routes"]["QQQ"] == "OUT_OF_SCOPE"
    assert r["analysis"]["I:NDX"]["kind"] == "cash_index"
    assert r["analysis"]["SPY"]["kind"] == "etf_proxy"
    assert not r["trade_ready"] and not r["live"]
    assert r["analysis"]["I:NDX"]["15m"]["slow_period"] == 50
    assert r["analysis"]["I:NDX"]["5m"]["slow_period"] == 21
    assert all(not c.kwargs["allow_redirects"] and "fixture" not in c.args[0]
               for c in http.get.call_args_list)


@pytest.mark.parametrize("code", [401, 429])
def test_stop_on_auth_or_quota(code):
    http = Mock()
    http.get.return_value = reply({},code)
    r = market.private_history(ENV, now=NOW, session=http)
    assert not r["analysis"] and http.get.call_count == 1


def test_no_market_values_in_launcher_output(capsys):
    from ghazi_omega_core.radar_v8 import master
    with patch("sys.argv", ["master", "--alternative-history"]), \
         patch.object(market, "private_history", return_value={"analysis":{"secret": 123.456}, "live":False}):
        assert master.main() == 0
    assert capsys.readouterr().out.strip() == '{"live": false}'
