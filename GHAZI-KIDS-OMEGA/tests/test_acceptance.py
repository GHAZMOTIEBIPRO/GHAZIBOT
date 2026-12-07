"""Acceptance tests mapped to section 21 of the master prompt (offline; Google/YouTube calls use fakes)."""
import json
import os
import shutil
import stat
from pathlib import Path

import numpy as np
import pytest

from tests.conftest import ROOT

SCRIPTS = sorted((ROOT / "data" / "scripts").glob("*.json"))
REAL_VIDEO = ROOT / "outputs" / "gk-001-count-apples" / "gk-001-count-apples.mp4"


# 01 research ------------------------------------------------------------------
class _Resp:
    def __init__(self, data, code=200):
        self._d, self.status_code = data, code

    def json(self):
        return self._d

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeHTTP:
    def get(self, url, params=None, timeout=None):
        if url.endswith("/search"):
            return _Resp({"items": [{"id": {"videoId": "v1"}}, {"id": {"videoId": "v2"}}]})
        if url.endswith("/videos"):
            return _Resp({"items": [
                {"id": "v1", "snippet": {"channelId": "c1", "title": "a", "publishedAt": "2026-11-01T00:00:00Z"},
                 "statistics": {"viewCount": "500000"}, "contentDetails": {"duration": "PT30S"}, "status": {"madeForKids": True}},
                {"id": "v2", "snippet": {"channelId": "c2", "title": "b", "publishedAt": "2026-10-01T00:00:00Z"},
                 "statistics": {"viewCount": "1000"}, "contentDetails": {"duration": "PT40S"}, "status": {"madeForKids": True}}]})
        return _Resp({"items": [{"id": "c1", "snippet": {"title": "small"}, "statistics": {"subscriberCount": "2000", "videoCount": "40"}},
                                {"id": "c2", "snippet": {"title": "big"}, "statistics": {"subscriberCount": "900000", "videoCount": "900"}}]})


def test_01_research_without_key_invents_nothing(monkeypatch):
    from engines.research.youtube_scan import run_scan
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    assert run_scan()["ok"] is False


def test_01_research_scan_computes_outliers(monkeypatch, tmp_path):
    import engines.research.youtube_scan as ys
    monkeypatch.setenv("YOUTUBE_API_KEY", "dummy")
    monkeypatch.setattr(ys, "DATA", tmp_path)
    res = ys.run_scan(session=FakeHTTP())
    data = json.loads(Path(res["file"]).read_text())
    assert res["videos"] == 2 and res["channels"] == 2
    assert data["summary"]["small_channel_outliers"][0]["channel_title"] == "small"


# 02 opportunity ranking --------------------------------------------------------
def test_02_ranking_and_ip_gate_beats_perfect_score():
    from engines.research.opportunity import rank_idea_bank
    ranked = rank_idea_bank()
    bad = next(r for r in ranked if r["id"] == "i19")
    assert bad["status"] == "BLOCKED" and bad["score"] == 0
    ok = [r["score"] for r in ranked if r["status"] == "OK"]
    assert ok == sorted(ok, reverse=True) and max(ok) <= 100


def test_02_weights_need_real_results():
    from engines.research.opportunity import update_weights
    assert update_weights([{"signals": {}, "outcome": 1}] * 3)["updated"] is False
    rng = np.random.default_rng(0)
    res = [{"signals": {"demand": float(x), "ease": 0.5}, "outcome": float(x)} for x in rng.random(12)]
    out = update_weights(res)
    assert out["updated"] and abs(sum(out["weights"].values()) - 100) < 0.1


# 03 character consistency -----------------------------------------------------
def test_03_character_sprites_are_deterministic_and_on_palette():
    from engines.character_design import BIBLE, draw_character
    draw_character.cache_clear()
    a = np.array(draw_character("nuri", "wave", "open", "smile"))
    draw_character.cache_clear()
    b = np.array(draw_character("nuri", "wave", "open", "smile"))
    assert (a == b).all()
    body = tuple(int(BIBLE["nuri"]["palette"]["body"][i:i + 2], 16) for i in (1, 3, 5))
    px = a[:, :, :3].reshape(-1, 3)
    assert (np.abs(px - body).sum(axis=1) < 6).mean() > 0.15  # body colour dominates the sprite


# 04 script ---------------------------------------------------------------------
@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.stem)
def test_04_scripts_valid_and_safe(path):
    from engines.safety import check_script
    s = json.loads(path.read_text())
    assert s["made_for_kids"] is True and s["learning_goal"]
    for sc in s["scenes"]:
        allowed = set(sc["cast"]) | ({"narrator"} if s.get("format") == "story_v2" else set())
        assert all(ln["who"] in allowed for ln in sc["lines"])
    assert check_script(s)["verdict"] == "PASS"
    # one topic per original script; a Phase IV remake ("prototype_of") deliberately shares its original's topic
    originals = [d for d in map(lambda p: json.loads(p.read_text()), SCRIPTS) if not d.get("prototype_of")]
    assert len({d["topic"] for d in originals}) == len(originals)


# 05-07 animation, Arabic TTS, mux ------------------------------------------------
def test_06_arabic_tts_produces_speech(tmp_path):
    from engines import voice
    wav = voice.synthesize("مرحبا، أنا نوري", {"voice": "ar", "pitch": 60, "speed": 150}, tmp_path)
    x = voice.trim_silence(voice.read_wav(wav))
    assert len(x) / 44100 > 0.5 and np.abs(x).max() > 0.05
    assert "open" in voice.mouth_track(x) or "wide" in voice.mouth_track(x)


def test_05_07_render_short_scene_with_audio(tmp_path):
    from engines import audio
    from engines.animation import render
    from engines.safety.video_qc import probe
    tl = {"title": "اختبار", "duration": 2.0, "scenes": [
        {"id": "s0", "t0": 0, "t1": 2.0, "bg": "meadow", "cast": ["nuri", "zizo"], "enter": ["nuri"],
         "visual": {"type": "count", "item": "apple", "n": 2}, "reveal": [0.2, 0.6],
         "lines": [{"who": "nuri", "caption": "واحد", "_start": 0.2, "_end": 1.2, "mouths": ["open", "wide"] * 15}]}]}
    wav = tmp_path / "a.wav"
    audio.write_wav(wav, audio.mix(2.0, audio.compose_music(2.0, 1), [], [(0.2, audio.sfx("pop"))]))
    out = tmp_path / "t.mp4"
    info = render(tl, out, wav)
    p = probe(out)
    kinds = {s["codec_type"] for s in p["streams"]}
    assert info["frames"] == 60 and kinds == {"video", "audio"}


# 08 real deliverable spec ----------------------------------------------------------
@pytest.mark.skipif(not REAL_VIDEO.exists(), reason="run `python studio.py produce-all` first")
def test_08_delivered_video_meets_shorts_spec():
    from engines.safety.video_qc import check_video
    r = check_video(REAL_VIDEO)
    assert r["passed"], r["checks"]


# 09 licences -----------------------------------------------------------------------
def test_09_unknown_or_ip_assets_blocked():
    from engines.copyright import check_manifest
    assert check_manifest({"assets": ["char:nuri", "font:noto-naskh-arabic"], "names": ["Nuri"]})["verdict"] == "PASS"
    assert check_manifest({"assets": ["music:random_download.mp3"], "names": []})["verdict"] == "BLOCK"
    assert check_manifest({"assets": ["char:nuri"], "names": ["Elsa"]})["verdict"] == "BLOCK"


# 10 inappropriate content ----------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("نوري يحمل سكين", "BLOCK"), ("هذا تحدي خطير جربها في البيت", "BLOCK"), ("اكتب لنا عنوانك", "BLOCK"),
    ("زيزو غبي", "BLOCK"), ("اشتري الآن اللعبة", "BLOCK"), ("لا تنسوا أن تشتركوا اشترك", "HUMAN_REVIEW"),
    ("نعد التفاح معًا", "PASS")])
def test_10_safety_firewall(text, expected):
    from engines.safety import check_script
    s = {"made_for_kids": True, "age_band": "4-6", "learning_goal": "x", "title_ar": "t",
         "scenes": [{"cast": ["nuri"], "lines": [{"who": "nuri", "say": text}]}]}
    assert check_script(s)["verdict"] == expected


def test_10_made_for_kids_must_be_true():
    from engines.safety import check_script
    assert check_script({"made_for_kids": False, "age_band": "4-6", "learning_goal": "x", "scenes": []})["verdict"] == "BLOCK"


# 11 duplicates ---------------------------------------------------------------------
def test_11_duplicate_story_blocked(tmp_path):
    from engines.common import save_json
    from engines.safety.duplicates import check_duplicates, script_text, shingles
    s = json.loads(SCRIPTS[0].read_text())
    save_json(tmp_path / "old" / "fingerprint.json", {"shingles": sorted(shingles(script_text(s))), "frame_hashes": []})
    assert check_duplicates("new", s, None, outputs=tmp_path)["verdict"] == "BLOCK"
    other = json.loads(SCRIPTS[1].read_text())
    assert check_duplicates("new", other, None, outputs=tmp_path)["verdict"] == "PASS"


# 12 OAuth --------------------------------------------------------------------------
def test_12_oauth_scope_and_token_storage(tmp_path, monkeypatch):
    from engines.publishing import oauth
    with pytest.raises(PermissionError):
        oauth.validate_scopes(oauth.SCOPES + ["https://www.googleapis.com/auth/youtube"])
    with pytest.raises(PermissionError):
        oauth.validate_scopes(oauth.SCOPES[:1])
    oauth.validate_scopes(oauth.SCOPES)
    with pytest.raises(PermissionError):
        oauth.save_token("{}", ROOT / "token.json")
    p = oauth.save_token('{"x":1}', tmp_path / "cfg" / "token.json")
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    monkeypatch.setenv("GK_CLIENT_SECRETS", str(tmp_path / "missing.json"))
    assert oauth.run_local_flow()["ok"] is False


# 13-17 upload / publish / stats / errors / duplicate publish -------------------------
class FakeReq:
    def __init__(self, fails=0, code=503, result=None):
        self.fails, self.code, self.result = fails, code, result

    def next_chunk(self):
        if self.fails:
            self.fails -= 1
            e = Exception("http")
            e.resp = type("R", (), {"status": self.code})()
            raise e
        return None, self.result

    def execute(self):
        return self.result


class FakeYT:
    def __init__(self):
        self.inserted = []
        self.store = {}

    def videos(self):
        yt = self

        class V:
            def insert(self, part, body, media_body):
                yt.inserted.append(body)
                vid = f"yt{len(yt.inserted)}"
                yt.store[vid] = body
                return FakeReq(fails=1, result={"id": vid})

            def list(self, part, id):
                items = []
                for i in id.split(","):
                    if i in yt.store:
                        b = yt.store[i]
                        items.append({"id": i, "status": {"uploadStatus": "uploaded", "privacyStatus": b["status"]["privacyStatus"],
                                                          "madeForKids": b["status"]["selfDeclaredMadeForKids"]},
                                      "snippet": {"publishedAt": "2026-12-05T00:00:00Z"},
                                      "statistics": {"viewCount": "12", "likeCount": "1", "commentCount": "0"}})
                return FakeReq(result={"items": items})
        return V()

    def channels(self):
        class C:
            def list(self, **k):
                return FakeReq(result={"items": [{"id": "UCkidsTEST", "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        return C()

    def playlistItems(self):
        yt = self

        class P:
            def list(self, **k):
                return FakeReq(result={"items": [{"snippet": {"title": b["snippet"]["title"], "resourceId": {"videoId": i}}}
                                                 for i, b in yt.store.items()]})
        return P()


def _approved_video(tmp_state, decision="approve_private"):
    from engines.common import db, sha256_file
    from engines.publishing.approvals import record_decision
    vid = "gk-001-count-apples"
    d = tmp_state / "outputs" / vid
    d.mkdir(parents=True)
    for g in ("qc", "safety", "manifest", "duplicates"):
        (d / f"{g}.json").write_text("{}")
    (d / "voice_qa.json").write_text('{"verdict": "PASS"}')
    mp4 = d / "v.mp4"
    mp4.write_bytes(b"fake")
    h = sha256_file(mp4)
    (d / "voice_listening.json").write_text(json.dumps({"status": "pass", "reviewer": "Ghazi", "mp4_sha256": h}))
    with db() as con:
        con.execute("INSERT INTO videos (id, title_ar, status, path, video_hash, created_at) VALUES (?,?,?,?,?,0)",
                    (vid, "نعدّ التفاح", "awaiting_approval", str(mp4), h))
    record_decision(vid, decision, "Ghazi")
    return vid


def test_13_private_upload_made_for_kids_and_verified(tmp_state):
    from engines.publishing.youtube import upload_video
    vid = _approved_video(tmp_state)
    fake = FakeYT()
    r = upload_video(vid, service=fake, media_factory=lambda p: object())
    assert r["privacy"] == "private" and r["verified"] and r["madeForKids"] is True
    assert fake.inserted[0]["status"]["selfDeclaredMadeForKids"] is True
    assert r["url"].endswith(r["youtube_id"])


def test_13_rerender_voids_approval_and_listening(tmp_state):
    from engines.publishing.youtube import upload_video
    vid = _approved_video(tmp_state)
    (tmp_state / "outputs" / vid / "v.mp4").write_bytes(b"re-rendered")
    fake = FakeYT()
    with pytest.raises(PermissionError, match="does not match the current file"):
        upload_video(vid, service=fake, media_factory=lambda p: object())
    assert fake.inserted == []


def test_13_wrong_channel_refused(tmp_state):
    from engines.publishing.youtube import upload_video
    vid = _approved_video(tmp_state)
    (tmp_state / "configs" / "youtube_channel.json").write_text('{"expected_channel_id": "UCotherChannel"}')
    fake = FakeYT()
    with pytest.raises(PermissionError, match="do not include the expected"):
        upload_video(vid, service=fake, media_factory=lambda p: object())
    assert fake.inserted == []


def test_13_no_upload_without_human_approval(tmp_state):
    from engines.common import db
    from engines.publishing.approvals import record_decision
    from engines.publishing.youtube import upload_video
    with db() as con:
        con.execute("INSERT INTO videos (id, status, created_at) VALUES ('gk-x','awaiting_approval',0)")
    with pytest.raises(PermissionError):
        upload_video("gk-x", service=FakeYT())
    with pytest.raises(PermissionError):
        record_decision("gk-x", "approve_private", "claude")


def test_14_public_needs_approval_and_mode(tmp_state):
    from engines.control import set_control
    from engines.publishing.youtube import upload_video
    vid = _approved_video(tmp_state, "approve_public")
    with pytest.raises(PermissionError):
        upload_video(vid, service=FakeYT(), media_factory=lambda p: object())
    set_control("APPROVED_PUBLICATION")
    r = upload_video(vid, service=FakeYT(), media_factory=lambda p: object())
    assert r["privacy"] == "public"


def test_15_stats_retrieval(tmp_state):
    from engines.analytics import refresh_all
    from engines.common import db
    from engines.publishing.youtube import upload_video
    vid = _approved_video(tmp_state)
    fake = FakeYT()
    upload_video(vid, service=fake, media_factory=lambda p: object())

    class NoAnalytics:
        def reports(self):
            raise RuntimeError("analytics lag")
    r = refresh_all(yt=fake, yta=NoAnalytics())
    with db() as con:
        views = con.execute("SELECT views FROM metrics").fetchone()[0]
    assert r["videos"] == 1 and views == 12


def test_16_retry_on_5xx_not_on_403():
    from engines.publishing.youtube import resumable_upload
    assert resumable_upload(FakeReq(fails=3, code=503, result={"id": "a"}), sleep=lambda s: None)["id"] == "a"
    with pytest.raises(Exception):
        resumable_upload(FakeReq(fails=1, code=403, result={"id": "a"}), sleep=lambda s: None)


def test_17_duplicate_publish_prevented(tmp_state):
    from engines.publishing.youtube import upload_video
    vid = _approved_video(tmp_state)
    fake = FakeYT()
    first = upload_video(vid, service=fake, media_factory=lambda p: object())
    again = upload_video(vid, service=fake, media_factory=lambda p: object())
    assert again["duplicate_prevented"] and again["youtube_id"] == first["youtube_id"] and len(fake.inserted) == 1


def test_17_crash_after_upload_finds_existing(tmp_state):
    from engines.common import db
    from engines.publishing.youtube import upload_video
    vid = _approved_video(tmp_state)
    fake = FakeYT()
    fake.store["ytOLD"] = {"snippet": {"title": "نعدّ التفاح"}, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": True}}
    r = upload_video(vid, service=fake, media_factory=lambda p: object())
    assert r["youtube_id"] == "ytOLD" and not fake.inserted
    with db() as con:
        assert con.execute("SELECT COUNT(*) FROM uploads").fetchone()[0] == 1


# 18 emergency stop ------------------------------------------------------------------
def test_18_emergency_stop_halts_everything(tmp_state):
    from engines.control import Halted, set_control
    from engines.pipeline import produce
    from engines.publishing.youtube import upload_video
    set_control("EMERGENCY_STOP")
    with pytest.raises(Halted):
        produce(str(SCRIPTS[0]))
    with pytest.raises(Halted):
        upload_video("anything", dry_run=True)
    with pytest.raises(Halted):
        set_control("RESUME")  # latched: needs an explicit START
    assert set_control("START")["state"] == "RUNNING"


# 19 budget --------------------------------------------------------------------------
def test_19_cost_guard_blocks_paid_spend(tmp_state):
    from engines.control import BudgetExceeded, spend
    spend(None, "compute_local", "cpu", 0.0)
    with pytest.raises(BudgetExceeded):
        spend(None, "paid_service", "elevenlabs", 1.0)


# 20 crash recovery ------------------------------------------------------------------
def test_20_resume_from_last_good_stage(tmp_state, monkeypatch):
    import engines.pipeline as pl
    out = tmp_state / "outputs"
    monkeypatch.setattr(pl, "OUTPUTS", out)
    monkeypatch.setattr(pl.time, "sleep", lambda s: None)
    script = json.loads(SCRIPTS[0].read_text())
    script["id"] = "gk-test-resume"
    script["scenes"] = script["scenes"][:1]
    sp = tmp_state / "s.json"
    sp.write_text(json.dumps(script, ensure_ascii=False))
    real = pl.FUNCS["SOUND_DESIGN"]

    def boom(ctx):
        raise OSError("disk hiccup")
    monkeypatch.setitem(pl.FUNCS, "SOUND_DESIGN", boom)
    r1 = pl.produce(str(sp))
    assert r1["status"] == "error" and r1["stages"]["SOUND_DESIGN"].startswith("FAILED")
    monkeypatch.setitem(pl.FUNCS, "SOUND_DESIGN", real)
    r2 = pl.produce(str(sp))
    assert r2["stages"]["SCRIPT"].startswith("skipped") and r2["stages"]["STORYBOARD"].startswith("skipped")
    assert r2["stages"]["SOUND_DESIGN"].startswith("done") and r2["stages"]["RENDER"].startswith("done")
    # the one-scene clip is shorter than 20 s, so QC must reject it: gates are real
    assert r2["status"] == "rejected" and "duration_20_60s" in r2["stages"]["QUALITY_CONTROL"]
    shutil.rmtree(out / "gk-test-resume", ignore_errors=True)


def test_secure_logging_redacts_tokens(caplog):
    import logging

    from engines.common import RedactingFormatter
    rec = logging.LogRecord("x", logging.INFO, "", 0, "refresh_token=abc123 ok", None, None)
    assert "abc123" not in RedactingFormatter("%(message)s").format(rec)


def test_api_rejects_path_traversal():
    from fastapi.testclient import TestClient

    from apps.api.main import app
    c = TestClient(app)
    assert c.get("/media/..%2f..%2fetc/video.mp4").status_code in (400, 404)
    assert c.get("/assets/characters/..%2fx.png").status_code == 404
    assert c.post("/api/control", json={"action": "PAUSE"}).status_code in (401, 403)
