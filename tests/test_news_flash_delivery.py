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

    def __call__(self, text: str) -> SimpleNamespace:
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
    bias, weight, _ = flash.classify_materiality(_sec(("form:424B5",)))
    assert (bias, weight) == ("NEGATIVE", 4)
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
              _sec(("form:424B5",), symbol="MID", minutes_ago=5)]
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


def test_loop_chain_and_orchestrator_watchdog_are_wired() -> None:
    workflow = Path(".github/workflows/news-flash-24x7.yml").read_text(encoding="utf-8")
    assert "NEWS_FLASH_PASS_SECONDS" in workflow and "NEWS_FLASH_RUN_MINUTES" in workflow
    assert "gh workflow run news-flash-24x7.yml" in workflow
    assert "news-loop-complete" in workflow  # no successor after an early or failed loop
    assert "vars.NEWS_FLASH_SELF_CHAIN" in workflow
    assert "scripts/persist_news_flash_state.sh" in workflow
    assert "timeout-minutes: 58" in workflow
    orchestrator = Path(".github/workflows/market-orchestrator.yml").read_text(encoding="utf-8")
    assert "news_watchdog" in orchestrator
    assert 'select(.status != "completed")' in orchestrator
    assert "persist_news_flash_state.sh" not in orchestrator  # one writer for the news registry
