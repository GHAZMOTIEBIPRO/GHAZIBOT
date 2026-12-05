"""Dashboard voice lab endpoints: real data only, path guards, human-only sign-off behind the admin token."""
import json

import pytest


@pytest.fixture
def client(tmp_state, monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api
    out = tmp_state / "outputs"
    monkeypatch.setattr(api, "OUTPUTS", out)
    monkeypatch.setenv("GK_ADMIN_TOKEN", "t0ken")
    d = out / "gk-xyz"
    d.mkdir()
    wav = d / "tts" / "a.wav"
    wav.parent.mkdir()
    wav.write_bytes(b"RIFF0000WAVE")
    (d / "voice_lines.json").write_text(json.dumps([
        {"who": "nuri", "engine": "silma", "original_script": "مرحبا", "display_text": "مرحبا", "tts_text": "مَرْحَبًا", "wav": str(wav)},
        {"who": "zizo", "engine": "silma", "original_script": "x", "display_text": "x", "tts_text": "x", "wav": "/etc/passwd"}]))
    (d / "voice_qa.json").write_text(json.dumps({"verdict": "PASS", "lines": [{"id": "l01", "hyp": "مرحبا", "ok": True,
                                                                               "critical_missing": []}]}))
    return TestClient(api.app), d


def test_voice_endpoint_shows_texts_and_asr_without_paths(client):
    c, _ = client
    r = c.get("/api/videos/gk-xyz/voice").json()
    assert r["verdict"] == "PASS" and r["listening"]["status"] == "pending"
    assert r["lines"][0]["tts_text"] == "مَرْحَبًا" and r["lines"][0]["asr"]["hyp"] == "مرحبا"
    assert "wav" not in r["lines"][0]


def test_voice_audio_is_served_only_from_outputs(client):
    c, _ = client
    assert c.get("/media/gk-xyz/voice/0.wav").status_code == 200
    assert c.get("/media/gk-xyz/voice/1.wav").status_code == 404  # path outside outputs/
    assert c.get("/media/gk-xyz/voice/9.wav").status_code == 404


def test_listening_needs_token_and_a_human(client):
    c, d = client
    body = {"verdict": "pass", "reviewer": "Ghazi", "note": "ok"}
    assert c.post("/api/videos/gk-xyz/listen", json=body).status_code == 401
    bot = c.post("/api/videos/gk-xyz/listen", json=body | {"reviewer": "claude"}, headers={"X-Admin-Token": "t0ken"})
    assert bot.status_code == 400
    ok = c.post("/api/videos/gk-xyz/listen", json=body, headers={"X-Admin-Token": "t0ken"})
    assert ok.status_code == 200 and json.loads((d / "voice_listening.json").read_text())["reviewer"] == "Ghazi"
