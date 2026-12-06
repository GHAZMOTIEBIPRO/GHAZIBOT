"""Operational status on the XNYS calendar: closed market is not a fault, failures are never hidden."""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ops = _load("ops_status_t", "options_radar/ops_status.py")
hub = _load("data_hub_t", "scripts/build_data_hub.py")


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def oracle(day: str, generated: datetime, **slots) -> dict:
    reports = {k: v for k, v in slots.items() if k in ("EARLY", "FINAL")}
    session = {k: v for k, v in slots.items() if k not in ("EARLY", "FINAL")}
    return {"generated_at": generated.isoformat(), "day": {"date": day, "reports": reports, "session": session}}


OK_REPORT = {"status": "DELIVERED", "late": False, "messages": 7, "accepted": 7}


def delivered_day(day: str, opening: str, lasthour: str, postclose: str) -> dict:
    return {"EARLY": OK_REPORT, "FINAL": OK_REPORT,
            "OPENING": {"status": "DELIVERED", "sent_at": opening, "messages": 1},
            "LASTHOUR": {"status": "DELIVERED", "sent_at": lasthour, "messages": 1},
            "POSTCLOSE": {"status": "DELIVERED", "sent_at": postclose, "messages": 1}}


FRI = delivered_day("2026-12-04", "2026-12-04T15:01:56+00:00", "2026-12-04T20:03:12+00:00", "2026-12-04T21:23:06+00:00")


def test_sunday_after_a_delivered_friday_is_market_closed_not_a_fault():
    out = ops.evaluate(oracle("2026-12-04", utc(2026, 12, 4, 23, 17), **FRI), utc(2026, 12, 6, 15, 0))
    assert out["market"]["state"] == "CLOSED_WEEKEND" and out["reference_session"] == "2026-12-04"
    assert out["overall"] == "MARKET_CLOSED" and out["counts"] == {"DELIVERED": 5}
    assert out["last_delivery_at"].startswith("2026-12-04T21:23")
    assert out["evaluated_at"].startswith("2026-12-06T15:00")  # evaluation time, not a refreshed data time


def test_a_failure_in_the_last_session_stays_visible_over_the_weekend():
    bad = {**FRI, "POSTCLOSE": {"status": "SEND_FAILED", "messages": 1}}
    out = ops.evaluate(oracle("2026-12-04", utc(2026, 12, 4, 23, 17), **bad), utc(2026, 12, 6, 15, 0))
    assert out["overall"] == "FAILED" and out["slots"]["POSTCLOSE"]["marker"] == "SEND_FAILED"
    unconfirmed = {**FRI, "LASTHOUR": {"status": "UNCONFIRMED", "messages": 1}}
    out = ops.evaluate(oracle("2026-12-04", utc(2026, 12, 4, 23, 17), **unconfirmed), utc(2026, 12, 6, 15, 0))
    assert out["overall"] == "UNCONFIRMED"


def test_holiday_uses_the_previous_session_and_its_stale_record_is_stale_not_failed():
    # Thanksgiving 2026-11-26 is an exchange holiday; the reference is Wednesday 11-25
    wed = delivered_day("2026-11-25", "2026-11-25T15:01:00+00:00", "2026-11-25T20:03:00+00:00",
                        "2026-11-25T21:25:00+00:00")
    now = utc(2026, 11, 26, 16, 0)
    out = ops.evaluate(oracle("2026-11-25", utc(2026, 11, 25, 23, 30), **wed), now)
    assert out["market"]["state"] == "CLOSED_HOLIDAY" and out["reference_session"] == "2026-11-25"
    assert out["overall"] == "MARKET_CLOSED"
    # the tracker last looked before Wednesday's post-close window ended: nothing to judge -> STALE
    early_look = {k: v for k, v in wed.items() if k != "POSTCLOSE"}
    out = ops.evaluate(oracle("2026-11-25", utc(2026, 11, 25, 21, 0), **early_look), now)
    assert out["slots"]["POSTCLOSE"]["state"] == "STALE" and out["overall"] == "STALE"


def test_early_close_moves_the_last_hour_and_post_close_windows():
    cal = ops.calendar_for(utc(2026, 11, 27, 12, 0))
    w = ops.windows(cal, datetime(2026, 11, 27).date())
    assert w["LASTHOUR"][1] == utc(2026, 11, 27, 18, 0)  # 13:00 New York close (EST)
    assert w["POSTCLOSE"] == (utc(2026, 11, 27, 18, 20), utc(2026, 11, 27, 20, 0))
    out = ops.evaluate({}, utc(2026, 11, 27, 17, 0), cal)
    assert out["market"]["early_close"] is True and "إغلاق مبكر" in out["market"]["state_ar"]


def test_blocked_fresh_failed_zero_eligible_partial_and_missing():
    gen = utc(2026, 12, 4, 23, 17)
    now = utc(2026, 12, 6, 15, 0)
    blocked = {**FRI, "OPENING": {"status": "OWNER_CHAT_NOT_CONFIGURED"}}
    assert ops.evaluate(oracle("2026-12-04", gen, **blocked), now)["overall"] == "BLOCKED"
    empty = {**FRI, "OPENING": {"status": "EMPTY", "messages": 0}}
    out = ops.evaluate(oracle("2026-12-04", gen, **empty), now)
    assert out["slots"]["OPENING"]["state"] == "NO_SIGNAL" and out["overall"] == "MARKET_CLOSED"
    partial = {**FRI, "EARLY": {"status": "DELIVERED", "late": False, "messages": 7, "accepted": 5}}
    assert ops.evaluate(oracle("2026-12-04", gen, **partial), now)["overall"] == "PARTIAL"
    missing = {k: v for k, v in FRI.items() if k != "OPENING"}  # tracker looked after the window: failed
    out = ops.evaluate(oracle("2026-12-04", gen, **missing), now)
    assert out["slots"]["OPENING"]["state"] == "FAILED" and out["slots"]["OPENING"]["marker"] == "MISSING"


def test_future_source_timestamp_is_not_trusted():
    missing = {k: v for k, v in FRI.items() if k != "OPENING"}
    out = ops.evaluate(oracle("2026-12-04", utc(2026, 12, 9, 0, 0), **missing), utc(2026, 12, 6, 15, 0))
    assert "source_generated_at_in_future" in out["source"]["problems"]
    assert out["slots"]["OPENING"]["state"] == "STALE"  # no trusted evaluation time: never a guessed failure


def test_during_a_session_later_slots_are_not_due_and_late_is_marked():
    monday = {"EARLY": OK_REPORT, "FINAL": {**OK_REPORT, "late": True},
              "OPENING": {"status": "DELIVERED", "sent_at": "2026-12-07T15:01:00+00:00", "messages": 1}}
    out = ops.evaluate(oracle("2026-12-07", utc(2026, 12, 7, 16, 0), **monday), utc(2026, 12, 7, 16, 5))
    assert out["market"]["state"] == "OPEN" and out["reference_session"] == "2026-12-07"
    assert out["slots"]["LASTHOUR"]["state"] == "NOT_DUE" and out["slots"]["FINAL"]["state"] == "LATE"
    assert out["overall"] == "LATE"


def test_closed_days_are_excused_only_for_weekday_producers():
    now = utc(2026, 12, 7, 13, 0)  # Monday 08:00 New York, before the session
    cal = ops.calendar_for(now, days_back=60)
    stamp = utc(2026, 12, 4, 23, 0)  # Friday after the close
    assert hub.closed_minutes(cal, stamp, now) == pytest.approx(48 * 60)
    payload = {"generated_at": stamp.isoformat()}
    weekday = {"file": "x.json", "title_ar": "x", "kind": "OPERATIONS", "source": "s",
               "license_class": "INTERNAL_METRIC", "cadence_min": 60, "limitations": ""}
    assert hub.assess(weekday, payload, now, cal)["freshness"] == "FRESH"  # 14 market hours < 18 h overnight floor
    always = {**weekday, "cadence_min": 360, "clock": "ALWAYS"}
    assert hub.assess(always, payload, now, cal)["freshness"] == "STALE"  # a 24x7 check missed the weekend
    # Thanksgiving week: Wednesday evening to Friday morning, the holiday is excused
    hol = hub.closed_minutes(cal, utc(2026, 11, 25, 23, 0), utc(2026, 11, 27, 13, 0))
    assert hol == pytest.approx(24 * 60)


def test_hub_reports_operations_and_the_legacy_board_as_blocked(tmp_path):
    (tmp_path / "oracle_status.json").write_text(json.dumps(oracle("2026-12-04", utc(2026, 12, 4, 23, 17), **FRI)),
                                                 encoding="utf-8")
    (tmp_path / "live_dashboard_status.json").write_text(json.dumps(
        {"generated_at": "2026-11-28T12:42:17+00:00", "overall_status": "DEGRADED"}), encoding="utf-8")
    report = hub.build(tmp_path, utc(2026, 12, 6, 15, 0))
    assert report["operations"]["overall"] == "MARKET_CLOSED" and report["summary"]["operations"] == "MARKET_CLOSED"
    rows = {r["file"]: r for r in report["datasets"]}
    assert rows["live_dashboard_status.json"]["data_state"] == "LICENSE_BLOCKED"
    assert rows["oracle_status.json"]["data_state"] == "RESEARCH_ONLY"
