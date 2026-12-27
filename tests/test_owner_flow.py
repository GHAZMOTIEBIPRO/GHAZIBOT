"""No network, synthetic fixtures only."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from options_radar import owner_flow as flow

OPEN = datetime(2026, 12, 28, 14, 30, tzinfo=timezone.utc)
END = OPEN + timedelta(hours=6, minutes=30)
AT = OPEN + timedelta(hours=5, minutes=17)


def bars():
    return [{"t": (OPEN + timedelta(minutes=i * 5)).isoformat(),
             "o": 101 + i, "h": 102 + i, "l": 100 + i, "c": 102 + i, "v": 100} for i in range(78)]


def test_flat_and_missing():
    flat = {"high": 1, "low": 1, "close": 1, "volume": 100}
    got = flow.measures([flat] * 200)
    assert got["ema200"] == 1 and got["obv5"] == got["ad5"] == got["cmf"] == 0
    assert flow.measures([dict(flat, volume=0)] * 20) is None
    assert flow.measures([dict(flat, high=float("nan"))] * 20) is None
    assert flow.measures([flat] * 19) is None


def test_rising_falling_and_ema():
    rows = [{"high": i+2, "low": i+1, "close": i+2, "volume": 10} for i in range(200)]
    up = flow.measures(rows)
    assert up["direction"] == 1 and up["obv5"] == up["ad5"] == 50 and up["cmf"] == 1
    assert up["ema200"] < 201 and flow.measures(rows[:-1])["ema200"] is None
    down = flow.measures([dict(r, close=r["low"]) for r in reversed(rows)])
    assert down["direction"] == -1 and down["ad5"] == -50 and down["cmf"] == -1


def test_sessions_no_lookahead_and_no_stale():
    data = bars()
    result = flow.from_iex(data, [(OPEN, END)], AT)
    assert result["5m"]["close"] == result["15m"]["close"] == 164
    assert result == flow.from_iex(data[:63], [(OPEN, END)], AT)
    assert flow.lines(result, AT) and not flow.lines(result, AT + timedelta(minutes=15))
    assert not flow.from_iex(data + [data[0]], [(OPEN, END)], AT)
    del data[61]
    assert not flow.from_iex(data, [(OPEN, END)], AT)


def test_hunter_wires_one_request_and_omits_partial_pages():
    from scripts import run_options_hunter as hunter

    rows = [{"underlying": "META", "owner_context": {"price": 1}} for _ in range(2)]
    body = {"bars": {"META": bars()}}
    response = SimpleNamespace(status_code=200, json=lambda: body)
    with patch("scripts.build_daily_plan._sessions", return_value=[(OPEN, END)]), \
            patch.object(hunter.requests, "get", return_value=response) as get:
        hunter.attach_flow(rows, {}, AT)
        assert get.call_count == 1 and get.call_args.kwargs["params"]["symbols"] == "META"
        assert all(r["owner_context"]["flow"]["5m"]["direction"] == 1 for r in rows)
        body["next_page_token"] = "more"
        missing = [{"underlying": "META", "owner_context": {"price": 1}}]
        hunter.attach_flow(missing, {}, AT)
        assert "flow" not in missing[0]["owner_context"]
