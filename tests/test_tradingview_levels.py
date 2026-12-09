"""Radar levels line for the TradingView indicator (synthetic fixture bars and made-up prices, not market data)."""
import json
import re
from pathlib import Path

import pytest

from options_radar import daily_plan as dp
from options_radar import tradingview_levels as tv
from tests.test_daily_plan import PROVIDER, bars

PINE = Path("tradingview/ghazi_radar_levels.pine")
CASES = json.loads(Path("tradingview/fixtures/gr1_cases.json").read_text(encoding="utf-8"))


def _plan(n=60):
    daily = bars(n)
    last = daily[-1]["date"]
    return daily, dp.plan_for_symbol("TEST", daily, last_closed_session=last, last_closed_week_end=last,
                                     provider=PROVIDER)


@pytest.mark.parametrize("case", CASES["cases"], ids=[c["id"] for c in CASES["cases"]])
def test_python_parser_matches_every_golden_case(case):
    assert tv.check_line(case["line"]) == case["code"]
    if case["code"] == "":
        parsed = tv.parse_line(case["line"])
        assert parsed["symbol"] == case["symbol"] and parsed["session"] == case["session"]
        assert parsed["levels"] == {k: float(v) for k, v in case["levels"].items()}


def test_golden_cases_cover_every_error_code_and_both_sides():
    codes = {c["code"] for c in CASES["cases"]}
    assert codes == set(CASES["codes"]) == {""} | set(tv.ERROR_CODES)
    assert sum(1 for c in CASES["cases"] if c["code"] == "") >= 20


def test_pine_parser_block_carries_the_same_rules():
    src = PINE.read_text(encoding="utf-8")
    block = src.split("// <GR-PARSER>")[1].split("// </GR-PARSER>")[0]
    for code in tv.ERROR_CODES:
        assert f'"{code}"' in block, code
    for root in tv.BLOCKED_SYMBOLS:
        assert f'"{root}"' in block, root
    for key in tv.KEYS:
        assert f'"{key}"' in block, key
    for pattern in (tv._SYMBOL_RE, tv._DATE_RE, tv._VALUE_RE):  # Pine writes "\\" for one backslash
        assert '"^' + pattern.pattern.replace("\\", "\\\\") + '$"' in block, pattern.pattern
    assert f"> {tv.MAX_LINE}" in block and f"> {tv.MAX_VALUE}" in block
    for ch in ('" "', '"\\t"', '"\\n"'):
        assert ch in block, ch
    assert '"\\r"' not in block.split("string txt")[1].split("\n")[0]  # Pine reads "\r" as the letter r
    assert tv.STRIPPED == (" ", "\t", "\n")


def test_carriage_return_and_unicode_spaces_are_refused_not_removed():
    # Python-only: Pine cannot write these characters, so they are not in the shared cases
    assert tv.check_line("GR1|QQQ|2026-12-08|PDH=500;PDL=490\r\n") == "E_VALUE"
    assert tv.check_line("GR1|SPY|2026-12-08|PDH=2;PDL=1 ") == "E_VALUE"
    assert tv.check_line("GR1|ORCL|2026-12-08|PDH=210;PDL=200") == ""  # the letter r is kept


def test_parity_harness_embeds_the_indicator_parser_and_every_case():
    from scripts import tv_parity_harness as harness

    src = PINE.read_text(encoding="utf-8")
    text = harness.build(src, CASES)
    assert text.startswith("//@version=6") and harness.parser_block(src) in text
    assert text.count("    check(") == len(CASES["cases"])
    assert "strategy" not in text and "request.security" not in text  # reads no market data
    assert harness.pine_string('a"b\\c\td\ne') == '"a\\"b\\\\c\\td\\ne"'
    with pytest.raises(ValueError):
        harness.pine_string("a\rb")  # Pine has no carriage-return escape
    assert harness.pine_expr("ab" + ";" * 10 + "c") == '"ab" + str.repeat(";", 10) + "c"'
    assert harness.pine_expr(" " * 9) == 'str.repeat(" ", 9)' and harness.pine_expr("") == '""'
    assert harness.pine_expr("aaaaaaa") == '"aaaaaaa"'  # a short run stays a literal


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


def test_writer_never_emits_a_line_the_indicator_refuses():
    _, plan = _plan()
    assert tv.pine_levels_line({**plan, "levels": [lv for lv in plan["levels"]
                                                   if lv["name"] != "prior_day_high"]}) is None
    assert tv.pine_levels_line({**plan, "symbol": "NVDA|PDH=1"}) is None
    for root in ("SPX", "NDX", "SPXW", "NDXP", "ES", "NQ", "VIX"):  # an ETF's levels are not an index's
        assert tv.pine_levels_line({**plan, "symbol": root}) is None
    assert tv.pine_levels_line({**plan, "last_closed_session": "2026-02-30"}) is None
    assert tv.pine_levels_line({**plan, "atr14": 0.00001}) is not None  # rounds to 0 -> left out


def test_a_crossed_invalidation_is_left_out_but_the_measured_levels_stay():
    _, plan = _plan()
    high = next(lv["value"] for lv in plan["levels"] if lv["name"] == "prior_day_high")
    low = next(lv["value"] for lv in plan["levels"] if lv["name"] == "prior_day_low")
    flat = [{**s, "invalidation": high if s["kind"] == "BULLISH" else low} for s in plan["scenarios"]]
    line = tv.pine_levels_line({**plan, "scenarios": flat})  # ATR14 of 0 puts BINV at PDH, SINV at PDL
    assert line and "BINV=" not in line and "SINV=" not in line and "PDH=" in line and "PDL=" in line
    assert tv.check_line(line) == ""
    # a measured level out of order is a data fault: the whole line is refused
    close = [{**lv, "value": high + 1} if lv["name"] == "prior_day_close" else lv for lv in plan["levels"]]
    assert tv.pine_levels_line({**plan, "levels": close}) is None


def test_parser_errors_carry_their_code():
    with pytest.raises(tv.LineError) as err:
        tv.parse_line("GR1|SPX|2026-12-08|PDH=2;PDL=1")
    assert err.value.code == "E_SYMBOL" and isinstance(err.value, ValueError)


def test_telegram_message_has_one_copyable_line_per_available_plan():
    _, plan = _plan()
    texts = tv.telegram_lines_messages({"TEST": plan, "OFF": {"symbol": "OFF", "available": False}},
                                       session_date="2026-12-09")
    assert len(texts) == 1
    text = texts[0]
    assert text.count("<code>GR1|") == 1 and "<code>GR1|TEST|" in text and "OFF" not in text
    assert "ليست توصية" in text and "للجلسة التالية" in text and len(text) <= tv.MAX_MESSAGE
    assert "(1/" not in text  # a single message carries no page mark
    assert tv.telegram_lines_messages({}, session_date="2026-12-09") == []


def test_telegram_message_skips_lines_from_a_later_session_and_refused_lines():
    _, plan = _plan()
    session = plan["last_closed_session"]
    assert tv.telegram_lines_messages({"TEST": plan}, session_date="2000-01-03") == []
    junk = {**plan, "tradingview_levels": "GR1|SPX|" + session + "|PDH=2;PDL=1"}
    assert tv.telegram_lines_messages({"X": junk}, session_date="2099-01-02") == []


def test_many_plans_are_split_over_pages_and_none_is_dropped():
    session = "2026-12-08"
    line = "GR1|{}|" + session + "|PDH=12345.678901;PDL=12000.5;PDC=12100.25;PWH=12500.125;PWL=11000.5;" \
           "BINV=12300.75;SINV=12050.125;ATR=123.456789"
    plans = {f"S{n:02d}": {"tradingview_levels": line.format(f"S{n:02d}")} for n in range(60)}
    texts = tv.telegram_lines_messages(plans, session_date="2026-12-09")
    assert len(texts) > 1 and all(len(t) <= tv.MAX_MESSAGE for t in texts)
    assert all(f"({n}/{len(texts)})" in t for n, t in enumerate(texts, 1))
    joined = "".join(texts)
    assert all(f"<code>GR1|S{n:02d}|" in joined for n in range(60))  # every plan, exactly once
    assert joined.count("<code>GR1|") == 60


def _run_slots(tmp_path, send):
    from datetime import UTC, datetime

    from scripts import build_daily_plan as bdp
    from tests.test_premarket_report import ENV, _facts, _private

    def run(hour, minute):
        return bdp.run_report_slot(_private(), _facts(), datetime(2026, 11, 30, hour, minute, tzinfo=UTC), tmp_path,
                                   env=ENV, get_chat=lambda _: {"type": "private"}, send=send)
    return run


def test_levels_message_goes_out_once_in_final_to_the_owner_only(tmp_path):
    from tests.test_premarket_report import _Receipt

    sent = []

    def send(text, chat):
        sent.append((chat, text))
        return _Receipt()

    run = _run_slots(tmp_path, send)
    early = run(13, 33)
    assert "optional_items" not in early and not any("<code>GR1|" in t for _, t in sent)
    final = run(14, 2)
    assert final["status"] == "DELIVERED"
    assert final["optional_items"]["2026-11-30:FINAL:tvlevels:0"]["status"] == "DELIVERED"
    assert not any(k.split(":")[2] == "tvlevels" for k in final["items"])  # its receipt is its own
    tv_msgs = [(c, t) for c, t in sent if "<code>GR1|" in t]
    assert len(tv_msgs) == 1 and tv_msgs[0][0] == "42"
    assert "<code>GR1|NVDA|" in tv_msgs[0][1] and "<code>GR1|SPY|" in tv_msgs[0][1]
    marker_text = (tmp_path / "report_FINAL.json").read_text()
    assert "GR1|" not in marker_text and "PDH=" not in marker_text  # no levels in the stored record
    again = run(14, 4)  # a later run in the window sends nothing again
    assert again["status"] == "DELIVERED" and len([1 for _, t in sent if "<code>GR1|" in t]) == 1


def test_an_unconfirmed_levels_message_neither_spoils_the_report_nor_is_resent(tmp_path):
    import requests

    from tests.test_premarket_report import _Receipt

    def send(text, chat):
        if "<code>GR1|" in text:
            raise requests.ReadTimeout("no answer")  # the POST left: Telegram may have shown it
        return _Receipt()

    final = _run_slots(tmp_path, send)(14, 2)
    assert final["status"] == "DELIVERED" and final["accepted"] == final["messages"]
    assert final["optional_items"]["2026-11-30:FINAL:tvlevels:0"]["status"] == "UNCONFIRMED"
    calls = []

    def count(text, chat):
        calls.append(text)
        return _Receipt()

    _run_slots(tmp_path, count)(14, 4)
    assert not any("<code>GR1|" in t for t in calls)  # never resent blindly


def test_a_cleanly_failed_levels_message_is_retried_in_its_window_up_to_the_cap(tmp_path):
    import requests

    from scripts.build_daily_plan import MAX_SLOT_ATTEMPTS
    from tests.test_premarket_report import _Receipt

    calls = []

    def refuse(text, chat):
        calls.append(text)
        if "<code>GR1|" in text:
            raise requests.ConnectTimeout("no connection")  # nothing reached Telegram
        return _Receipt()

    run = _run_slots(tmp_path, refuse)
    final = run(14, 2)
    assert final["status"] == "DELIVERED"
    record = final["optional_items"]["2026-11-30:FINAL:tvlevels:0"]
    assert record["status"] == "SEND_FAILED" and record["attempts"] == 1
    for minute in range(3, 3 + MAX_SLOT_ATTEMPTS + 2):  # the report is settled; only the levels retry
        again = run(14, minute)
    assert again["status"] == "DELIVERED"
    assert again["optional_items"]["2026-11-30:FINAL:tvlevels:0"]["attempts"] == MAX_SLOT_ATTEMPTS
    assert sum(1 for t in calls if "<code>GR1|" in t) == MAX_SLOT_ATTEMPTS
    report_texts = [t for t in calls if "<code>GR1|" not in t]
    assert len(report_texts) == final["messages"]  # report messages were never repeated


def test_a_delivered_levels_message_survives_a_run_without_private_data(tmp_path):
    import requests

    from scripts import build_daily_plan as bdp
    from tests.test_premarket_report import ENV, _facts, _private, _Receipt

    def at(minute):
        from datetime import UTC, datetime
        return datetime(2026, 11, 30, 14, minute, tzinfo=UTC)

    failed_once = []

    def flaky(text, chat):  # the first report message fails cleanly; the levels message goes out
        if "<code>GR1|" not in text and not failed_once:
            failed_once.append(1)
            raise requests.ConnectTimeout("no connection")
        return _Receipt()

    kw = {"env": ENV, "get_chat": lambda _: {"type": "private"}}
    first = bdp.run_report_slot(_private(), _facts(), at(2), tmp_path, send=flaky, **kw)
    assert first["status"] != "DELIVERED"
    assert first["optional_items"]["2026-11-30:FINAL:tvlevels:0"]["status"] == "DELIVERED"
    empty = bdp.run_report_slot({"enabled": False, "reason": "NO_DATA", "plans": {}}, _facts(), at(3), tmp_path,
                                send=flaky, **kw)
    assert empty["status"] == "NO_PRIVATE_DATA" and "2026-11-30:FINAL:tvlevels:0" in empty["optional_items"]
    calls = []

    def count(text, chat):
        calls.append(text)
        return _Receipt()

    last = bdp.run_report_slot(_private(), _facts(), at(4), tmp_path, send=count, **kw)
    assert last["status"] == "DELIVERED"
    assert not any("<code>GR1|" in t for t in calls)  # delivered once, never again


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
    # an hour counts only at its last chart bar, once that bar is confirmed; no wall clock in validity
    assert "barstate.isconfirmed" in src and "time_close == hT" in src
    assert "timenow" not in src.split("alertJson(")[0]
    # identity: US exchange listings only, never a CFD copy
    assert 'syminfo.prefix == "AMEX"' in src and "syminfo.currency" in src
    # the alert JSON never embeds syminfo.tickerid (an encoded form with quotes on extended charts)
    assert "syminfo.tickerid +" not in src and 'syminfo.prefix + ":" + syminfo.ticker' in src
    # extended-hours bars start at 4:00: only frames dividing 30 minutes close at the regular :30 hour close
    assert "syminfo.session == session.regular ? 3600 : 1800" in src
    # labels merge in price order, so two close levels never overlap
    assert "array.sort_indices(labelY, order.descending)" in src
