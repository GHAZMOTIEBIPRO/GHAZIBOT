"""Worker queue: dead-letter after repeated failures, heartbeat, health endpoint."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _scheduler(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("scheduler", ROOT / "scripts" / "scheduler.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "DLQ", tmp_path / "dlq.json")
    monkeypatch.setattr(mod, "FAILS", tmp_path / "fails.json")
    monkeypatch.setattr(mod, "HEARTBEAT", tmp_path / "hb.json")
    monkeypatch.setattr(mod, "notify", lambda msg: None)
    monkeypatch.setattr(mod, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(mod, "LOCK", tmp_path / "worker.lock")
    monkeypatch.setattr(mod, "OUTPUTS", tmp_path / "outputs")
    monkeypatch.setattr(mod, "MAX_NEW_PER_DAY", 100)
    return mod


def test_daily_cap_and_restart_resumes_same_video(monkeypatch, tmp_path):
    mod = _scheduler(monkeypatch, tmp_path)
    monkeypatch.setattr(mod, "MAX_NEW_PER_DAY", 1)
    calls = []

    def crash(p):  # worker killed mid-render on the first new video
        calls.append(p.stem)
        raise KeyboardInterrupt
    monkeypatch.setattr(mod, "produce", crash)
    try:
        mod.produce_queue()
    except KeyboardInterrupt:
        pass
    first = calls[0]
    calls.clear()
    monkeypatch.setattr(mod, "produce", lambda p: calls.append(p.stem) or {"video_id": p.stem, "status": "awaiting_approval", "stages": {}})
    mod.produce_queue()  # restarted: resumes the same video, starts no second new one today
    assert calls == [first]


def test_second_worker_refused(monkeypatch, tmp_path):
    import pytest
    mod = _scheduler(monkeypatch, tmp_path)
    held = mod.single_instance()
    with pytest.raises(SystemExit):
        mod.single_instance()
    held.close()


def test_dead_letter_after_three_failures_then_skipped(monkeypatch, tmp_path):
    mod = _scheduler(monkeypatch, tmp_path)
    calls = []

    def fake_produce(p):
        calls.append(p.stem)
        return {"video_id": p.stem, "status": "error" if p.stem == "gk-002-planets" else "awaiting_approval",
                "stages": {"RENDER": "FAILED: chrome crashed"}}
    monkeypatch.setattr(mod, "produce", fake_produce)
    for _ in range(3):
        mod.produce_queue()
    assert "gk-002-planets" in mod.load_json(mod.DLQ)
    calls.clear()
    mod.produce_queue()
    assert "gk-002-planets" not in calls and "gk-001-count-apples" in calls


def test_heartbeat_reports_engines(monkeypatch, tmp_path):
    mod = _scheduler(monkeypatch, tmp_path)
    mod.heartbeat("idle")
    hb = mod.load_json(mod.HEARTBEAT)
    assert hb["status"] == "idle" and hb["voice_engine"] == "espeak" and hb["render_engine"] == "raster"


def test_health_endpoint(tmp_state):
    from fastapi.testclient import TestClient

    from apps.api.main import app
    r = TestClient(app).get("/api/health").json()
    assert r["ok"] and "worker" in r and r["voice_engine"] in ("espeak", "silma")
