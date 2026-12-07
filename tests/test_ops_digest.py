"""Telegram ops digest: outage/recovery alerts, one daily digest, delivery log."""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


digest = _load("send_ops_digest")
cards = _load("build_platform_scorecards")
NOON = datetime(2026, 10, 21, 12, 30, tzinfo=timezone.utc)


def _hub(**states):
    return {"datasets": [{"file": f, "data_state": s, "title_ar": f"<{f}>"} for f, s in states.items()]}


class Recorder:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def __call__(self, text):
        if self.fail:
            raise RuntimeError("telegram down")
        self.sent.append(text)
        return SimpleNamespace(message_id=100 + len(self.sent))


def test_first_run_records_states_without_alerting_and_waits_for_noon():
    send = Recorder()
    state, summary = digest.run(hub=_hub(a="DELAYED"), fda=None, smoke=None, state=None,
                                now=NOON.replace(hour=9), mode="scheduled", send=send)
    assert send.sent == [] and summary["sent"] == []
    assert state["states"] == {"a": "DELAYED"} and state["delivery_log"] == []


def test_outage_and_recovery_alert_once_and_licence_changes_do_not():
    send = Recorder()
    prev = {"states": {"a": "DELAYED", "b": "SOURCE_UNAVAILABLE", "c": "DELAYED"}, "last_daily": "2026-10-21"}
    hub = _hub(a="STALE", b="HISTORICAL", c="LICENSE_BLOCKED")
    state, summary = digest.run(hub=hub, fda=None, smoke=None, state=prev, now=NOON, mode="scheduled", send=send)
    assert summary["changes"] == {"down": ["a"], "back": ["b"], "operations": None}
    assert len(send.sent) == 1 and "توقف" in send.sent[0] and "عاد للعمل" in send.sent[0]
    assert "&lt;a&gt;" in send.sent[0] and "<a>" not in send.sent[0].replace('<a href', '')
    assert "<c>" not in send.sent[0] and "&lt;c&gt;" not in send.sent[0]
    _, summary = digest.run(hub=hub, fda=None, smoke=None, state=state, now=NOON, mode="scheduled", send=send)
    assert len(send.sent) == 1 and summary["sent"] == []


def test_daily_digest_once_per_day_with_message_id_logged():
    send = Recorder()
    fda = {"counts": {"new_molecule_approvals": 2, "class_i_recalls": 1, "matched_to_ticker": 3}}
    smoke = {"generated_at": "2026-10-21T07:00:00Z", "pages": {"x": {"http_status": 200, "errors": []},
                                                              "y": {"http_status": 500, "errors": ["e"]}}}
    state, summary = digest.run(hub=_hub(a="DELAYED", b="LICENSE_BLOCKED"), fda=fda, smoke=smoke,
                                state={"states": {"a": "DELAYED", "b": "LICENSE_BLOCKED"}},
                                now=NOON, mode="scheduled", send=send)
    assert summary["sent"] == ["daily"] and state["last_daily"] == "2026-10-21"
    text = send.sent[0]
    assert "محجوبة: 1" in text and "1/2 صفحات" in text and "اعتمادات جزيئات جديدة: 2" in text
    # an operations report carries no trading disclaimer (owner, 2026-12-06): it is not about a trade
    assert "توصية تداول" not in text
    assert "UTC" not in text and "GHAZI RADAR" not in text and "BLACK BOX Ω | حالة النظام" in text
    assert state["delivery_log"][-1] == {"kind": "daily", "sent_at": NOON.isoformat(), "message_id": 101,
                                         "status": "DELIVERED"}
    digest.run(hub=_hub(a="DELAYED", b="LICENSE_BLOCKED"), fda=fda, smoke=smoke, state=state,
               now=NOON + timedelta(hours=3), mode="scheduled", send=send)
    assert len(send.sent) == 1


def test_failed_send_keeps_previous_states_so_the_change_is_retried():
    prev = {"states": {"a": "DELAYED"}, "last_daily": "2026-10-21"}
    state, summary = digest.run(hub=_hub(a="STALE"), fda=None, smoke=None, state=prev, now=NOON,
                                mode="scheduled", send=Recorder(fail=True))
    assert summary["failed"].startswith("RuntimeError") and state["states"] == {"a": "DELAYED"}
    assert state["delivery_log"] == []


def test_test_mode_sends_a_delivery_test_and_no_hub_sends_nothing():
    send = Recorder()
    _, summary = digest.run(hub=_hub(a="DELAYED"), fda=None, smoke=None, state=None,
                                now=NOON.replace(hour=3), mode="test", send=send)
    assert summary["sent"] == ["test"] and "اختبار تسليم" in send.sent[0]
    _, summary = digest.run(hub=None, fda=None, smoke=None, state=None, now=NOON, mode="test", send=send)
    assert summary["skipped"] and len(send.sent) == 1


def test_scorecard_reports_delivered_only_from_a_recent_message_id():
    audit = {"checked_at": NOON.isoformat(), "bot_api_responded": True, "destination_api_verified": True}
    log = {"delivery_log": [{"kind": "daily", "sent_at": NOON.isoformat(), "message_id": 7}]}
    assert cards.telegram(audit, NOON + timedelta(hours=2), log)["status"] == "DELIVERED"
    assert cards.telegram(audit, NOON + timedelta(hours=2), {"delivery_log": [
        {"kind": "daily", "sent_at": NOON.isoformat(), "message_id": None}]})["status"] == "API_VERIFIED"
    assert cards.telegram(audit, NOON + timedelta(hours=40), log)["status"] == "STALE"
    assert cards.telegram(None, NOON, None)["status"] == "UNMEASURED"


def test_scorecards_build_reads_the_digest_log(tmp_path):
    state_dir = tmp_path / "state"
    (state_dir / "telegram").mkdir(parents=True)
    (state_dir / "telegram/ops_digest_state.json").write_text(json.dumps(
        {"delivery_log": [{"kind": "test", "sent_at": NOON.isoformat(), "message_id": 9}]}))
    report = cards.build(tmp_path / "data", state_dir, tmp_path / "runtime", NOON, {}, None)
    assert report["scorecards"]["TELEGRAM_DELIVERY"]["status"] == "DELIVERED"


def test_workflow_is_the_single_writer_and_only_sends_when_ready():
    wf = yaml.safe_load((ROOT / ".github/workflows/ops-digest.yml").read_text(encoding="utf-8"))
    steps = wf["jobs"]["ops-digest"]["steps"]
    send = next(s for s in steps if s.get("id") == "digest")
    assert send["if"] == "env.TELEGRAM_READY == 'true'"
    assert "state/state/telegram/ops_digest_state.json" in send["run"]
    writers = [p for p in (ROOT / ".github/workflows").glob("*.yml")
               if "telegram/ops_digest_state.json" in p.read_text(encoding="utf-8")]
    assert [p.name for p in writers] == ["ops-digest.yml"]
    assert "schedule" in wf[True] and "workflow_run" in wf[True]


# --- receipts, delivery paths and the weekend status report (2026-12-06) ---------------------------------

SUNDAY = datetime(2026, 12, 6, 12, 30, tzinfo=timezone.utc)
SLOTS_OK = {k: {"label_ar": k, "state": "DELIVERED", "state_ar": "سُلِّم في موعده",
                "sent_at": "2026-12-04T21:23:06+00:00"}
            for k in ("EARLY", "FINAL", "OPENING", "LASTHOUR", "POSTCLOSE")}


def _ops(overall="MARKET_CLOSED", slots=None):
    return {"overall": overall, "overall_ar": "السوق مغلق", "reference_session": "2026-12-04",
            "market": {"state": "CLOSED_WEEKEND", "state_ar": "عطلة أسبوعية"}, "slots": slots or SLOTS_OK}


class Odd:
    """Telegram answers in odd ways: no id, a bool id, or a timeout after the request left."""

    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, 0

    def __call__(self, text):
        self.calls += 1
        if self.exc:
            raise self.exc
        return self.result


class ReadTimeout(Exception):
    pass


def test_receipt_gate_only_a_positive_int_message_id_is_delivered():
    assert digest.receipt(lambda t: SimpleNamespace(message_id=5), "x") == ("DELIVERED", 5, None)
    for result in (SimpleNamespace(message_id=None), SimpleNamespace(message_id=True),
                   SimpleNamespace(message_id=0), SimpleNamespace()):
        assert digest.receipt(Odd(result), "x")[0] == "UNCONFIRMED"
    assert digest.receipt(Odd(exc=ReadTimeout("late")), "x")[0] == "UNCONFIRMED"
    assert digest.receipt(Odd(exc=RuntimeError("Telegram rejected message")), "x")[0] == "FAILED"


def test_unconfirmed_daily_is_logged_and_never_resent_blindly():
    hub = {**_hub(a="DELAYED"), "operations": _ops()}
    send = Odd(exc=ReadTimeout("read timed out"))
    state, summary = digest.run(hub=hub, fda=None, smoke=None, state={"states": {"a": "DELAYED"}},
                                now=SUNDAY, mode="scheduled", send=send)
    assert summary["unconfirmed"] == ["daily"] and summary["sent"] == [] and summary["failed"] is None
    assert state["last_daily"] == "2026-12-06" and state["delivery_log"][-1]["status"] == "UNCONFIRMED"
    assert state["delivery_log"][-1]["message_id"] is None
    digest.run(hub=hub, fda=None, smoke=None, state=state, now=SUNDAY.replace(hour=15), mode="scheduled", send=send)
    assert send.calls == 1  # the same day's report is not sent again


def test_weekend_status_report_layout_length_and_html():
    hub = {"datasets": [{"file": f"d{i}", "data_state": "DELAYED", "title_ar": f"d{i}"} for i in range(15)]
           + [{"file": f"b{i}", "data_state": "LICENSE_BLOCKED", "title_ar": f"b{i}"} for i in range(9)]
           + [{"file": "s", "data_state": "STALE", "title_ar": "خرائط <x>", "age_minutes": 4000}],
           "operations": _ops()}
    fda = {"counts": {"new_molecule_approvals": 12, "class_i_recalls": 1, "matched_to_ticker": 65}}
    smoke = {"generated_at": "2026-12-06T09:28:00Z", "production_matches_checkout": True,
             "pages": {str(i): {"http_status": 200, "errors": []} for i in range(10)}}
    send = Recorder()
    digest.run(hub=hub, fda=fda, smoke=smoke, state={"states": {}}, now=SUNDAY, mode="scheduled", send=send)
    text = send.sent[-1]
    for part in ("BLACK BOX Ω | حالة النظام", "الأحد 6 ديسمبر", "السوق: عطلة أسبوعية", "مجموعات البيانات: 25",
                 "متاحة: 15 | محجوبة: 9", "تحتاج معالجة: 1", "التنبيه الفني", "خرائط &lt;x&gt;: قديم (منذ يومين)",
                 "المسارات (جلسة الجمعة 4 ديسمبر)", "سُلِّم في الموعد: 5 من 5", "FDA | آخر 30 يومًا",
                 "اعتمادات جزيئات جديدة: 12 | سحوبات الدرجة الأولى: 1", "أحداث مرتبطة بأسهم: 65",
                 "الموقع: 10/10 صفحات تعمل", "آخر فحص: الأحد 6 ديسمبر 12:28 م الرياض", "فتح الموقع"):
        assert part in text, part
    assert len(text) <= 900 and "توصية تداول" not in text
    from options_radar.telegram_ar import check_html, first_strong
    check_html(text)
    for line in filter(None, text.split("\n")):  # every non-empty line reads right to left
        assert first_strong(line) in (None, "R") or line.startswith(chr(0x200F)), line


def test_delivery_path_problem_alerts_once_and_recovery_alerts_once():
    failed = {**SLOTS_OK, "POSTCLOSE": {"label_ar": "حصيلة ما بعد الإغلاق", "state": "FAILED",
                                        "state_ar": "فشل أو لم يُسجَّل"}}
    base = {"states": {"a": "DELAYED"}, "last_daily": "2026-12-06", "operations": "MARKET_CLOSED"}
    send = Recorder()
    hub = {**_hub(a="DELAYED"), "operations": _ops("FAILED", failed)}
    state, summary = digest.run(hub=hub, fda=None, smoke=None, state=base, now=SUNDAY, mode="scheduled", send=send)
    assert summary["changes"]["operations"] == "problem" and "حصيلة ما بعد الإغلاق: فشل" in send.sent[-1]
    digest.run(hub=hub, fda=None, smoke=None, state=state, now=SUNDAY, mode="scheduled", send=send)
    assert len(send.sent) == 1  # still failed: no repeat
    state, summary = digest.run(hub={**_hub(a="DELAYED"), "operations": _ops()}, fda=None, smoke=None,
                                state=state, now=SUNDAY, mode="scheduled", send=send)
    assert summary["changes"]["operations"] == "recovered" and len(send.sent) == 2
