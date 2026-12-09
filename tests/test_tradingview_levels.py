"""Radar levels line for the TradingView indicator (synthetic fixture bars, not market data)."""
import re
from pathlib import Path

import pytest

from options_radar import daily_plan as dp
from options_radar import tradingview_levels as tv
from tests.test_daily_plan import PROVIDER, bars

PINE = Path("tradingview/ghazi_radar_levels.pine")


def _plan(n=60):
    daily = bars(n)
    last = daily[-1]["date"]
    return daily, dp.plan_for_symbol("TEST", daily, last_closed_session=last, last_closed_week_end=last,
                                     provider=PROVIDER)


def test_plan_carries_a_line_that_round_trips_to_the_measured_levels():
    daily, plan = _plan()
    line = plan["tradingview_levels"]
    assert line.startswith("GR1|TEST|" + daily[-1]["date"] + "|")
    parsed = tv.parse_line(line)
    assert parsed["levels"]["PDH"] == pytest.approx(daily[-1]["high"])
    assert parsed["levels"]["PDL"] == pytest.approx(daily[-1]["low"])
    assert parsed["levels"]["PDC"] == pytest.approx(daily[-1]["close"])
    bull = next(s for s in plan["scenarios"] if s["kind"] == "BULLISH")
    assert parsed["levels"]["BINV"] == pytest.approx(bull["invalidation"], abs=1e-4)
    assert parsed["levels"]["ATR"] == pytest.approx(plan["atr14"], abs=1e-4)


def test_unavailable_plan_writes_no_line():
    daily = bars(30)
    plan = dp.plan_for_symbol("TEST", daily, last_closed_session="2030-01-02",
                              last_closed_week_end="2030-01-02", provider=PROVIDER)
    assert plan["available"] is False
    assert tv.pine_levels_line(plan) is None


def test_missing_levels_are_left_out_never_zero_filled():
    _, plan = _plan()
    plan = {**plan, "atr14": None, "scenarios": [],
            "levels": [lv for lv in plan["levels"] if not lv["name"].startswith("prior_week")]}
    line = tv.pine_levels_line(plan)
    assert "PWH" not in line and "PWL" not in line and "ATR" not in line and "BINV" not in line
    assert "=0;" not in line and not line.endswith("=0")


def test_line_requires_high_and_low_and_a_clean_symbol():
    _, plan = _plan()
    assert tv.pine_levels_line({**plan, "levels": [lv for lv in plan["levels"]
                                                   if lv["name"] != "prior_day_high"]}) is None
    assert tv.pine_levels_line({**plan, "symbol": "NVDA|PDH=1"}) is None


@pytest.mark.parametrize("bad", ["", "GR2|NVDA|2026-12-08|PDH=1;PDL=1", "GR1|NVDA|12/08|PDH=1;PDL=1",
                                 "GR1|NVDA|2026-12-08|PDH=1", "GR1|NVDA|2026-12-08|PDH=x;PDL=-1"])
def test_parser_refuses_malformed_lines(bad):
    with pytest.raises(ValueError):
        tv.parse_line(bad)


def test_parser_ignores_unknown_keys_and_spaces():
    parsed = tv.parse_line(" GR1|nvda|2026-12-08|PDH=145.2; PDL=140.1;FOO=9 ")
    assert parsed["symbol"] == "NVDA" and set(parsed["levels"]) == {"PDH", "PDL"}


def test_telegram_message_has_one_copyable_line_per_available_plan():
    _, plan = _plan()
    text = tv.telegram_lines_message({"TEST": plan, "OFF": {"symbol": "OFF", "available": False}},
                                     session_date="2026-12-09")
    assert text.count("<code>GR1|") == 1 and "<code>GR1|TEST|" in text and "OFF" not in text
    assert "ليست توصية" in text and len(text) <= 4000
    assert tv.telegram_lines_message({}, session_date="2026-12-09") is None


def test_levels_message_goes_out_once_in_final_to_the_owner_only(tmp_path):
    from datetime import UTC, datetime

    from scripts import build_daily_plan as bdp
    from tests.test_premarket_report import ENV, _facts, _private, _Receipt

    sent = []

    def send(text, chat):
        sent.append((chat, text))
        return _Receipt()

    def run(hour, minute):
        return bdp.run_report_slot(_private(), _facts(), datetime(2026, 11, 30, hour, minute, tzinfo=UTC), tmp_path,
                                   env=ENV, get_chat=lambda _: {"type": "private"}, send=send)

    early = run(13, 33)
    assert not any(k.split(":")[2] == "tvlevels" for k in early["items"])
    assert not any("<code>GR1|" in t for _, t in sent)
    final = run(14, 2)
    assert final["status"] == "DELIVERED" and "2026-11-30:FINAL:tvlevels:0" in final["items"]
    tv_msgs = [(c, t) for c, t in sent if "<code>GR1|" in t]
    assert len(tv_msgs) == 1 and tv_msgs[0][0] == "42"
    assert "<code>GR1|NVDA|" in tv_msgs[0][1] and "<code>GR1|SPY|" in tv_msgs[0][1]
    marker_text = (tmp_path / "report_FINAL.json").read_text()
    assert "GR1|" not in marker_text and "PDH=" not in marker_text  # no levels in the stored record


def test_pine_indicator_is_v6_arabic_and_matches_the_line_format():
    src = PINE.read_text(encoding="utf-8")
    assert src.startswith("//@version=6")
    assert re.search(r'^indicator\("', src, re.MULTILINE)
    assert '"GR1"' in src
    for key in tv.KEYS:
        assert '"' + key + '"' in src, key
        assert tv.KEYS[key] in src, key
    # display/alert only: no strategy, no orders, no outside data claims
    assert "strategy(" not in src and "strategy.entry" not in src
    assert "request.security" in src and "lookahead_on" in src and "close[1]" in src
