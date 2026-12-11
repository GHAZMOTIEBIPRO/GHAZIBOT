"""24x7 news flash: SEC filing materiality, delivery outcomes, hourly cap, latency fields and the loop wiring."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

import scripts.send_news_flash_24x7 as flash
from options_radar.halt_news_engine import NewsEvent


def _sec(tags: tuple[str, ...], *, symbol: str = "XYZ", minutes_ago: float = 5.0, name: str = "Acme Inc") -> NewsEvent:
    published = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return NewsEvent(symbol=symbol, headline=f"{tags[0][5:] if tags else '8-K'} {name}: label", source="SEC",
                     url=f"https://www.sec.gov/Archives/{symbol}-{'-'.join(tags)}", published=published.isoformat(),
                     relevance=0.9, sentiment=0.0, provider="sec_current_feed", tags=tags)


def _http_error(status: int) -> requests.HTTPError:
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


class _Sender:
    def __init__(self, failures: list[BaseException] | None = None) -> None:
        self.failures = list(failures or [])
        self.texts: list[str] = []

    def __call__(self, text: str, *, max_attempts: int = 3) -> SimpleNamespace:
        assert max_attempts == 1  # the flash never lets the transport repeat a send (5xx included)
        self.texts.append(text)
        if self.failures:
            raise self.failures.pop(0)
        return SimpleNamespace(message_id=1000 + len(self.texts), attempts=1)


def _pass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, events: list[NewsEvent], sender: _Sender,
          **overrides: int) -> dict[str, int]:
    monkeypatch.setattr(flash, "collect_fast_news", lambda known_symbols=None: list(events))
    monkeypatch.setattr(flash, "send_html_message", sender)
    monkeypatch.setattr(flash, "download_price_frames", lambda symbols: {})
    options = {"max_age_minutes": 60, "update_window_minutes": 240, "max_new_alerts": 5, "max_per_hour": 6}
    options.update(overrides)
    return flash.run(state_path=tmp_path / "state.json", **options)


def _state(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))


def test_sec_weight_comes_from_form_and_items_not_from_the_company_name() -> None:
    # The one SEC flash of 2026-11-10..12-09: an "other events" 8-K scored 4 on the word "Acquisition".
    assert flash.classify_materiality(_sec(("form:8-K", "item:8.01"), name="BHAV Acquisition Corp II"))[1] < 2
    assert flash.classify_materiality(_sec(("form:8-K", "item:1.01"))) == ("NEUTRAL", 3, ["اتفاق جوهري"])
    # A prospectus supplement can be a dilutive offering or a debt shelf take-down: material, undirected.
    bias, weight, _ = flash.classify_materiality(_sec(("form:424B5",)))
    assert (bias, weight) == ("NEUTRAL", 3)
    assert flash.classify_materiality(_sec(("form:8-K", "item:4.02")))[:2] == ("NEGATIVE", 5)
    assert flash.classify_materiality(_sec(("form:8-K/A", "item:1.01")))[1] == 2
    assert flash.classify_materiality(_sec(("form:SCHEDULE 13D",)))[1] == 3
    assert flash.classify_materiality(_sec(("form:SCHEDULE 13D/A",)))[1] < 2
    assert flash.classify_materiality(_sec(("form:8-K", "item:2.02", "item:9.01")))[1] < 2
    # No structured tags: never guessed from words.
    assert flash.classify_materiality(_sec((), name="Merger Acquisition Bankruptcy Corp"))[1] == 0
    assert flash.source_class(_sec(("form:8-K",))) == "OFFICIAL"
    assert flash.SOURCE_CLASS_AR["SECONDARY_NEWS"] == "إعلام"


def test_one_send_across_passes_with_latency_fields(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    event = _sec(("form:8-K", "item:1.01"))
    sender = _Sender()
    first = _pass(monkeypatch, tmp_path, [event], sender)
    second = _pass(monkeypatch, tmp_path, [event], sender)
    assert (first["sent"], second["sent"], len(sender.texts)) == (1, 0, 1)
    record = next(iter(_state(tmp_path)["events"].values()))
    assert record["delivery"] == "SENT" and record["message_id"] == 1001
    assert 250 <= record["discovery_s"] <= 400  # published five minutes before the pass
    assert record["delivery_s"] >= 0 and record["first_seen_at"]
    assert first["discovery_s_max"] == record["discovery_s"]
    assert "إفصاح رسمي" in sender.texts[0]


def test_transport_loss_is_unconfirmed_and_never_resent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    events = [_sec(("form:8-K", "item:1.01"), symbol="AAA"), _sec(("form:8-K", "item:2.01"), symbol="BBB")]
    sender = _Sender([requests.Timeout("read timed out")])
    first = _pass(monkeypatch, tmp_path, events, sender)
    assert (first["unconfirmed"], first["sent"], len(sender.texts)) == (1, 0, 1)  # the pass stops sending
    records = _state(tmp_path)["events"]
    assert [r["delivery"] for r in records.values()] == ["UNCONFIRMED"]
    second = _pass(monkeypatch, tmp_path, events, sender)
    assert second["sent"] == 1 and len(sender.texts) == 2
    assert sorted(r["delivery"] for r in _state(tmp_path)["events"].values()) == ["SENT", "UNCONFIRMED"]


def test_explicit_429_leaves_the_item_for_a_later_pass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    event = _sec(("form:8-K", "item:1.01"))
    sender = _Sender([_http_error(429)])
    first = _pass(monkeypatch, tmp_path, [event], sender)
    assert (first["retry_later"], first["sent"]) == (1, 0)
    assert _state(tmp_path)["events"] == {}
    assert _pass(monkeypatch, tmp_path, [event], sender)["sent"] == 1


def test_refusal_is_final_and_401_stops_the_pass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    events = [_sec(("form:8-K", "item:1.01"), symbol="AAA"), _sec(("form:8-K", "item:2.01"), symbol="BBB")]
    sender = _Sender([_http_error(401)])
    stats = _pass(monkeypatch, tmp_path, events, sender)
    assert (stats["refused"], stats["sent"], len(sender.texts)) == (1, 0, 1)
    assert [r["delivery"] for r in _state(tmp_path)["events"].values()] == ["REFUSED_401"]


def test_hourly_cap_keeps_the_most_material(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    events = [_sec(("form:8-K", "item:1.01"), symbol="LOW", minutes_ago=1),
              _sec(("form:8-K", "item:4.02"), symbol="TOP", minutes_ago=9),
              _sec(("form:8-K", "item:2.01"), symbol="MID", minutes_ago=5)]
    sender = _Sender()
    first = _pass(monkeypatch, tmp_path, events, sender, max_per_hour=2)
    assert (first["sent"], first["capped"]) == (2, 1)
    assert sorted(r["symbol"] for r in _state(tmp_path)["events"].values()) == ["MID", "TOP"]
    second = _pass(monkeypatch, tmp_path, events, sender, max_per_hour=2)
    assert (second["sent"], second["capped"]) == (0, 1)


def test_material_item_first_seen_after_the_window_is_counted_once(monkeypatch: pytest.MonkeyPatch,
                                                                    tmp_path: Path) -> None:
    late = _sec(("form:8-K", "item:1.01"), minutes_ago=90)
    sender = _Sender()
    assert _pass(monkeypatch, tmp_path, [late], sender)["late_first_seen"] == 1
    assert _pass(monkeypatch, tmp_path, [late], sender)["late_first_seen"] == 0
    assert sender.texts == []


def test_unreadable_registry_stops_the_pass_instead_of_starting_empty(monkeypatch: pytest.MonkeyPatch,
                                                                       tmp_path: Path) -> None:
    sender = _Sender()
    for broken in ("", "{not json", '{"events": []}'):
        (tmp_path / "state.json").write_text(broken, encoding="utf-8")
        with pytest.raises(flash.StateUnreadable):
            _pass(monkeypatch, tmp_path, [_sec(("form:8-K", "item:1.01"))], sender)
        assert (tmp_path / "state.json").read_text(encoding="utf-8") == broken  # never overwritten
    assert sender.texts == []
    assert flash._load(tmp_path / "absent.json")["events"] == {}  # a confirmed absence starts empty


def test_unreadable_reply_to_a_send_is_unconfirmed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert flash.send_outcome(requests.exceptions.JSONDecodeError("bad", "doc", 0)) == ("UNCONFIRMED", True)
    assert flash.send_outcome(_http_error(502)) == ("UNCONFIRMED", True)
    assert flash.send_outcome(ValueError("empty text")) == ("INVALID_TEXT", False)
    events = [_sec(("form:8-K", "item:1.01"), symbol="AAA"), _sec(("form:8-K", "item:2.01"), symbol="BBB")]
    sender = _Sender([requests.exceptions.JSONDecodeError("bad", "doc", 0)])
    stats = _pass(monkeypatch, tmp_path, events, sender)
    assert (stats["unconfirmed"], len(sender.texts)) == (1, 1)


def test_refusals_count_against_the_per_pass_budget(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    events = [_sec(("form:8-K", "item:1.01"), symbol=s) for s in ("AAA", "BBB", "CCC", "DDD")]
    sender = _Sender([_http_error(400), _http_error(400), _http_error(400), _http_error(400)])
    stats = _pass(monkeypatch, tmp_path, events, sender, max_new_alerts=2)
    assert (len(sender.texts), stats["refused"], stats["capped"]) == (2, 2, 2)


def _run(run_id: int, minutes_ago: float, conclusion: str, status: str = "completed", ended_ago: float | None = None) -> dict:
    noon = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    created = noon - timedelta(minutes=minutes_ago)
    updated = noon - timedelta(minutes=minutes_ago if ended_ago is None else ended_ago)
    return {"id": run_id, "status": status, "conclusion": conclusion, "created_at": created.isoformat(), "updated_at": updated.isoformat()}


def test_guard_holds_while_an_earlier_send_may_be_missing_from_bot_state() -> None:
    from scripts.news_flash_guard import decide

    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    steps = {2: ("success", "failure"), 3: (None, None), 4: ("cancelled", None), 5: ("failure", "success")}

    def check(runs: list[dict]) -> bool:
        return decide(runs, lambda run_id: steps[run_id], now=now, current_run_id="1", hold_minutes=65)[0]

    assert check([_run(1, 0, "", "in_progress"), _run(9, 5, "success")])
    assert not check([_run(2, 30, "failure")])  # scanned, push failed: hold
    assert check([_run(2, 70, "failure")])  # older than the window: its items can no longer be sent
    assert check([_run(3, 10, "cancelled")])  # replaced while queued: never scanned
    assert not check([_run(4, 10, "cancelled")])  # runner lost mid-scan
    assert check([_run(5, 10, "failure")])  # scan failed, state pushed
    # A later successful (held) run does not clear an earlier unconfirmed push.
    assert not check([_run(9, 5, "success"), _run(2, 30, "failure")])
    # The hold runs from the run's end, not its creation: queued 70 minutes, scanned and ended 30 minutes ago.
    assert not check([_run(2, 70, "failure", ended_ago=30)])
    assert check([_run(2, 140, "failure", ended_ago=70)])
    assert not decide([{"id": 7, "status": "completed", "conclusion": "failure"}], lambda run_id: steps[run_id], now=now, current_run_id="1", hold_minutes=65)[0]


def test_guard_reads_a_started_but_unconcluded_step_as_run() -> None:
    from scripts.news_flash_guard import PERSIST_STEP, SCAN_STEP, step_outcomes_from_jobs

    def jobs(scan: dict, persist: dict) -> dict:
        return {"jobs": [{"steps": [{"name": "Checkout"}, {"name": SCAN_STEP, **scan}, {"name": PERSIST_STEP, **persist}]}]}

    started = "2026-12-10T11:50:00Z"
    assert step_outcomes_from_jobs(jobs({"conclusion": None, "started_at": started}, {"conclusion": None, "started_at": None})) == ("interrupted", None)
    assert step_outcomes_from_jobs(jobs({"conclusion": None, "started_at": None}, {"conclusion": None})) == (None, None)
    assert step_outcomes_from_jobs(jobs({"conclusion": "skipped", "started_at": started}, {"conclusion": "success"})) == ("skipped", "success")
    # A job that never started (a queued run replaced under the concurrency group) lists no steps.
    assert step_outcomes_from_jobs({"jobs": []}) == (None, None)


def test_orchestrator_dispatches_single_pass_runs_around_the_clock() -> None:
    workflow = Path(".github/workflows/news-flash-24x7.yml").read_text(encoding="utf-8")
    assert "gh workflow run" not in workflow and "actions: write" not in workflow  # no self-chain
    assert "actions: read" in workflow and "scripts.news_flash_guard" in workflow
    assert "env.NEWS_STATE_OK == 'true'" in workflow  # scan and persist only from a restored registry
    assert "git cat-file -e origin/bot-state:state/news/news_flash_24x7.json" in workflow
    assert "scripts/persist_news_flash_state.sh" in workflow
    from scripts.news_flash_guard import PERSIST_STEP, SCAN_STEP

    assert f"- name: {SCAN_STEP}\n" in workflow and f"- name: {PERSIST_STEP}\n" in workflow
    orchestrator = Path(".github/workflows/market-orchestrator.yml").read_text(encoding="utf-8")
    assert "news_dispatch" in orchestrator and "news_watchdog" not in orchestrator
    assert 'select(.status != "completed")' in orchestrator
    assert "vars.NEWS_FLASH_24X7" in orchestrator
    assert "persist_news_flash_state.sh" not in orchestrator  # one writer for the news registry
