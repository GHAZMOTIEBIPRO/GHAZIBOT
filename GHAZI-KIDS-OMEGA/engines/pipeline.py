"""Resumable production pipeline.

SCRIPT -> STORYBOARD(VOICEOVER timing) -> SOUND_DESIGN -> RENDER -> CAPTIONS -> QUALITY_CONTROL
-> SAFETY_CHECK -> COPYRIGHT_CHECK -> DUPLICATE_CHECK -> APPROVAL (human)

Each stage writes its output to outputs/<video_id>/ and a row in stage_runs. A stage that already
succeeded (and whose output file exists) is skipped, so a crash resumes from the last good stage.
Transient failures are retried with exponential backoff. Controls are checked before each stage.
"""

from __future__ import annotations

import time
import traceback
from pathlib import Path

import numpy as np

from engines import audio, voice
from engines.animation import render, thumbnail
from engines.character_design import BIBLE
from engines.common import (
    DATA,
    OUTPUTS,
    ROOT,
    SAMPLE_RATE,
    db,
    get_logger,
    load_json,
    log_event,
    save_json,
    sha256_file,
    sha256_text,
)
from engines.control import ensure_running, spend
from engines.copyright import check_manifest
from engines.safety import BLOCK, check_script
from engines.safety.duplicates import check_duplicates, frame_hashes
from engines.safety.video_qc import check_video
from engines.voice import qa as voice_qa
from engines.voice.engine import speak

TTS_ASSETS = {"espeak": "tts:espeak-ng-1.51", "silma": "tts:silma-tts-v1"}

log = get_logger("pipeline")
STAGES = [
    "SCRIPT",
    "STORYBOARD",
    "SOUND_DESIGN",
    "RENDER",
    "CAPTIONS",
    "QUALITY_CONTROL",
    "SAFETY_CHECK",
    "COPYRIGHT_CHECK",
    "DUPLICATE_CHECK",
    "ARABIC_VOICE_QA",
    "APPROVAL",
]
MAX_ATTEMPTS = 3


class StageBlocked(RuntimeError):
    """A gate said BLOCK: never retried, video is rejected."""


def _stage_done(con, vid, stage) -> bool:
    r = con.execute("SELECT status, output FROM stage_runs WHERE video_id=? AND stage=?", (vid, stage)).fetchone()
    return bool(r and r["status"] == "done" and (not r["output"] or Path(r["output"]).exists()))


def _record(vid, stage, status, attempts, output=None, error=None, started=None):
    with db() as con:
        con.execute(
            "INSERT OR REPLACE INTO stage_runs VALUES (?,?,?,?,?,?,?,?)",
            (vid, stage, status, attempts, str(output) if output else None, error, started, time.time()),
        )


def _set_video(vid, **kw):
    with db() as con:
        if not con.execute("SELECT 1 FROM videos WHERE id=?", (vid,)).fetchone():
            con.execute("INSERT INTO videos (id, created_at, status) VALUES (?,?,?)", (vid, time.time(), "new"))
        for k, v in kw.items():
            con.execute(f"UPDATE videos SET {k}=?, updated_at=? WHERE id=?", (v, time.time(), vid))


# ------------------------------------------------------------------ stages
def s_script(ctx):
    sc = ctx["script"]
    for key in ("id", "title_ar", "age_band", "scenes", "learning_goal"):
        if key not in sc:
            raise StageBlocked(f"script missing {key}")
    for scene in sc["scenes"]:
        for ln in scene["lines"]:
            if ln["who"] == "narrator" and sc.get("format") == "story_v2":
                continue  # one off-screen narrator voice; characters act instead of lip-flapping
            if ln["who"] not in scene["cast"] or ln["who"] not in BIBLE:
                raise StageBlocked(f"speaker {ln['who']} not in cast")
    if sc.get("format") == "story_v2":  # Creative Director: staging rules before any compute
        from engines.direction.director import plan

        p = plan(sc)
        save_json(ctx["dir"] / "direction_check.json", p)
        errors = [i for i in p["issues"] if i["severity"] == "error"]
        if errors:
            raise StageBlocked(f"creative director: {errors}")
    verdict = check_script(sc)  # safety gate BEFORE spending compute
    save_json(ctx["dir"] / "script_safety.json", verdict)
    if verdict["verdict"] == BLOCK:
        raise StageBlocked(f"child-safety firewall: {verdict['findings']}")
    _set_video(
        sc["id"],
        title_ar=sc["title_ar"],
        title_en=sc.get("title_en"),
        topic=sc.get("topic"),
        age_band=sc["age_band"],
        script_hash=sha256_text(str(sc)),
        status="in_production",
    )
    return ctx["dir"] / "script_safety.json"


def s_storyboard(ctx):
    """Synthesise every line, then lay out the timeline (scene timings, lip-sync, reveals)."""
    sc = ctx["script"]
    # every line through the Arabic text pipeline + voice engine in one batch (model loaded once, per-line cache)
    spoken = [ln for scene in sc["scenes"] for ln in scene["lines"] if ln.get("say")]
    recs = iter(speak(spoken, ctx["dir"] / "tts") if spoken else [])
    voice_lines = []
    t = 0.0
    scenes, prev_cast = [], []
    v2 = sc.get("format") == "story_v2"
    default_gap = 0.35
    if v2:  # rhythm director: comprehension pauses by age band
        from engines.direction.director import AGE

        default_gap = AGE.get(sc.get("age_band", "4-6"), AGE["4-6"])["gap"]
    for i, scene in enumerate(sc["scenes"]):
        t0 = t
        t += scene.get("lead", 0.5)
        lines, sfx_events = [], []
        reveal = [0.0] * int(scene.get("visual", {}).get("carry", 0))
        for ln in scene["lines"]:
            if not ln.get("say"):  # silent beat: action only, timing from the script
                start, end = t, t + float(ln.get("dur", 2.0))
                if "reveal" in ln:
                    k_from = len(reveal)
                    for k in range(k_from, int(ln["reveal"])):
                        reveal.append(round(start - t0 + 0.35 * (k - k_from), 3))
                if ln.get("sfx"):
                    sfx_events.append((round(start + float(ln.get("sfx_at", 0)), 3), ln["sfx"]))
                lines.append({**ln, "say": "", "caption": ln.get("caption", ""), "_start": round(start, 3), "_end": round(end, 3),
                              "wav": None, "mouths": []})
                t = end + scene.get("gap", 0.2)
                continue
            rec = next(recs)
            voice_lines.append(rec)
            wav = Path(rec["wav"])
            ln = {**ln, "caption": ln.get("caption") or rec["display_text"]}
            clip = voice.trim_silence(voice.read_wav(wav))
            start, end = t, t + len(clip) / SAMPLE_RATE
            if "reveal" in ln:
                k_from = len(reveal)
                for k in range(k_from, int(ln["reveal"])):
                    reveal.append(round(start - t0 + 0.35 * (k - k_from), 3))
                    sfx_events.append((round(start + 0.35 * (k - k_from), 3), "pop"))
            if ln.get("sfx"):
                sfx_events.append((round(start, 3), ln["sfx"]))
            lines.append({**ln, "_start": round(start, 3), "_end": round(end, 3), "wav": str(wav), "mouths": voice.mouth_track(clip)})
            t = end + float(ln.get("pause_after", scene.get("gap", default_gap)))
        t += scene.get("hold", 0.6)
        world = None
        if v2:
            keys = ("beat", "goal", "main", "set", "time", "shot", "hero", "actors", "actions", "props")
            world = {k: scene[k] for k in keys if k in scene}
        scenes.append(
            {
                "id": f"s{i}",
                "t0": round(t0, 3),
                "t1": round(t, 3),
                "bg": scene.get("bg", f"world:{scene.get('set')}"),
                "world": world,
                "cast": scene["cast"],
                "enter": [c for c in scene["cast"] if c not in prev_cast],
                "visual": scene.get("visual", {}),
                "reveal": reveal,
                "lines": lines,
                "sfx": sfx_events,
            }
        )
        prev_cast = scene["cast"]
    tl = {"title": sc.get("title_en") if sc.get("language") == "en" else sc["title_ar"], "duration": round(t, 3), "scenes": scenes}
    save_json(ctx["dir"] / "voice_lines.json", voice_lines)
    out = ctx["dir"] / "storyboard.json"
    save_json(out, tl)
    if v2:
        from engines.direction.director import finalize

        save_json(ctx["dir"] / "shot_plan.json", finalize(tl, sc))
    return out


def s_sound(ctx):
    tl = load_json(ctx["dir"] / "storyboard.json")
    voices = [(ln["_start"], voice.trim_silence(voice.read_wav(Path(ln["wav"]))))
              for s in tl["scenes"] for ln in s["lines"] if ln.get("wav")]
    fx = [(ts, audio.sfx(kind)) for s in tl["scenes"] for ts, kind in s["sfx"]]
    sc = ctx["script"]
    out = ctx["dir"] / "mix.wav"
    if sc.get("format") == "story_v2":  # sound director: slower music for 4-6, measured ducking
        bpm = int(sc.get("music_bpm", 84 if sc.get("age_band", "4-6") == "4-6" else 96))
        music = audio.compose_music(tl["duration"], seed=int(sc.get("music_seed", 1)), bpm=bpm)
        mixed, rep = audio.mix_directed(tl["duration"], music, voices, fx)
        audio.write_wav(out, mixed)
        save_json(ctx["dir"] / "sound_report.json", {**rep, "music_bpm": bpm})
        return out
    music = audio.compose_music(tl["duration"], seed=int(sc.get("music_seed", 1)))
    audio.write_wav(out, audio.mix(tl["duration"], music, voices, fx))
    return out


def _engine_choice() -> tuple[str, str]:
    """Primary engine from GK_ENGINE or configs/engine.json (decided by the engine benchmark)."""
    import os

    cfg = load_json(ROOT / "configs" / "engine.json", {}) or {}
    return os.environ.get("GK_ENGINE") or cfg.get("primary", "raster"), cfg.get("quality", "standard")


def _render_with_engine(ctx, tl, tmp):
    engine, quality = _engine_choice()
    if engine == "hyperframes":
        try:
            from engines.rendering.hyperframes import render as hf_render

            info = hf_render(tl, ctx["script"], ctx["dir"] / "mix.wav", tmp, quality=quality)
            info.pop("lint", None)
            return info
        except Exception as e:  # Chrome/npx missing or render failure -> local raster engine
            log_event(ctx["script"]["id"], "WARN", "render", f"hyperframes failed, raster fallback: {str(e)[:300]}")
    info = render(tl, tmp, ctx["dir"] / "mix.wav", preview_dir=ctx["dir"] / "previews")
    info["engine"] = "raster-pillow"
    return info


def s_render(ctx):
    tl = load_json(ctx["dir"] / "storyboard.json")
    out = ctx["dir"] / f"{ctx['script']['id']}.mp4"
    tmp = out.with_suffix(".part.mp4")
    t = time.time()
    info = _render_with_engine(ctx, tl, tmp)
    tmp.replace(out)
    if any(s.get("world") for s in tl["scenes"]):  # directed story: thumbnail = a real frame from the event beat
        import subprocess

        sc = next((s for s in tl["scenes"] if (s.get("world") or {}).get("beat") in ("event", "resolution")), tl["scenes"][0])
        at = sc["t0"] + (sc["t1"] - sc["t0"]) * 0.6
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(out), "-frames:v", "1", "-q:v", "3",
                        str(ctx["dir"] / "thumbnail.jpg")], check=True)
    else:
        thumbnail(tl, ctx["dir"] / "thumbnail.jpg")
    info["render_seconds"] = round(time.time() - t, 1)
    save_json(ctx["dir"] / "render_info.json", info)
    spend(ctx["script"]["id"], "compute_local", "cpu-render", 0.0, f"{info['render_seconds']}s CPU wall time")
    _set_video(ctx["script"]["id"], path=str(out), video_hash=sha256_file(out), duration=tl["duration"])
    return out


def _srt_time(s):
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def s_captions(ctx):
    tl = load_json(ctx["dir"] / "storyboard.json")
    rows = []
    for s in tl["scenes"]:
        for ln in s["lines"]:
            text = ln.get("caption") or ln.get("say")
            if text:
                rows.append(f"{len(rows) + 1}\n{_srt_time(ln['_start'])} --> {_srt_time(ln['_end'])}\n{text}\n")
    out = ctx["dir"] / f"captions.{ctx['script'].get('language', 'ar')}.srt"
    out.write_text("\n".join(rows), encoding="utf-8")
    return out


def s_qc(ctx):
    rep = check_video(ctx["dir"] / f"{ctx['script']['id']}.mp4")
    out = ctx["dir"] / "qc.json"
    save_json(out, rep)
    if not rep["passed"]:
        raise StageBlocked(f"QC failed: {[k for k, v in rep['checks'].items() if not v]}")
    return out


def s_safety(ctx):
    v = check_script(ctx["script"])
    qc = load_json(ctx["dir"] / "qc.json")
    v["video_checks"] = {k: qc["checks"][k] for k in ("no_photosensitive_flashing", "no_sudden_loud_sounds", "loudness_in_range")}
    v["made_for_kids_flag"] = True
    out = ctx["dir"] / "safety.json"
    save_json(out, v)
    if v["verdict"] == BLOCK or not all(v["video_checks"].values()):
        raise StageBlocked("child-safety firewall blocked the video")
    return out


def _voice_assets(ctx) -> list[str]:
    used = {r["engine"] for r in load_json(ctx["dir"] / "voice_lines.json", []) or []}
    return sorted({TTS_ASSETS[e] for e in used} | ({"voice:silma-ref-commercial"} if "silma" in used else set()))


def s_copyright(ctx):
    sc = ctx["script"]
    bgs = {f"world:{s['set']}" if s.get("set") else f"bg:{s['bg']}" for s in sc["scenes"]}
    cast = {c for s in sc["scenes"] for c in s["cast"]}
    manifest = {
        "video_id": sc["id"],
        "assets": sorted(
            [f"char:{c}" for c in cast]
            + sorted(bgs)
            + ["music:procedural", "sfx:procedural", "font:noto-naskh-arabic"]
            + _voice_assets(ctx)
        ),
        "names": [BIBLE[c]["name_en"] for c in cast] + [BIBLE[c]["name_ar"] for c in cast] + [sc["title_ar"], sc.get("title_en", "")],
        "facts_sources": sc.get("sources", []),
        "paid_services_used": [],
        "cost_usd": 0.0,
    }
    res = check_manifest(manifest)
    manifest["licence_check"] = res
    out = ctx["dir"] / "manifest.json"
    save_json(out, manifest)
    if res["verdict"] != "PASS":
        raise StageBlocked(f"copyright gate: {res['problems']}")
    return out


def s_duplicates(ctx):
    vid = ctx["script"]["id"]
    res = check_duplicates(vid, ctx["script"], frame_hashes(ctx["dir"] / f"{vid}.mp4"))
    save_json(ctx["dir"] / "fingerprint.json", res.pop("fingerprint"))
    out = ctx["dir"] / "duplicates.json"
    save_json(out, res)
    if res["verdict"] == BLOCK:
        raise StageBlocked(f"duplicate of {res['closest']}")
    return out


def s_voice_qa(ctx):
    """ARABIC_VOICE_QA: blocks the video unless every spoken line has positive evidence (engines/voice/qa.py)."""
    recs = load_json(ctx["dir"] / "voice_lines.json", []) or []
    if not recs:  # a silent video has nothing to check
        save_json(ctx["dir"] / "voice_qa.json", {"gate": "ARABIC_VOICE_QA", "verdict": "PASS", "silent": True,
                                                  "human_listening": {"status": "not_applicable"}})
        return ctx["dir"] / "voice_qa.json"
    v = voice_qa.check(recs, ctx["dir"], ctx["script"].get("language", "ar"))
    if v["verdict"] != "PASS":
        raise StageBlocked(f"Arabic voice QA failed: {v['findings'][:4]}")
    return ctx["dir"] / "voice_qa.json"


def s_approval(ctx):
    """Never approves by itself: marks the video as waiting for a human decision."""
    vid = ctx["script"]["id"]
    dup = load_json(ctx["dir"] / "duplicates.json")
    saf = load_json(ctx["dir"] / "safety.json")
    flags = [f for f in saf["findings"]] + ([{"category": "near_duplicate_visual"}] if dup["verdict"] != "PASS" else [])
    vq = load_json(ctx["dir"] / "voice_qa.json", {}) or {}
    if vq.get("human_listening", {}).get("status") == "pending":
        flags.append({"category": "arabic_listening_review_pending",
                      "how": f"python studio.py listen {vid} pass|fail --by <name>"})
    _set_video(vid, status="awaiting_approval")
    out = ctx["dir"] / "approval_request.json"
    save_json(
        out,
        {
            "video_id": vid,
            "requested_at": time.time(),
            "review_flags": flags,
            "how": f"python studio.py approve {vid} approve_private --by <name>",
        },
    )
    log_event(vid, "INFO", "approval", "awaiting human review")
    return out


FUNCS = dict(zip(STAGES, [s_script, s_storyboard, s_sound, s_render, s_captions, s_qc, s_safety, s_copyright, s_duplicates,
                          s_voice_qa, s_approval]))


def produce(script_path, force: bool = False) -> dict:
    script = load_json(Path(script_path) if Path(script_path).is_absolute() else ROOT / script_path)
    vid = script["id"]
    ctx = {"script": script, "dir": OUTPUTS / vid}
    ctx["dir"].mkdir(parents=True, exist_ok=True)
    result = {"video_id": vid, "stages": {}}
    # The stage table alone is not proof: if the MP4 is gone (restored backup, moved folder), RENDER and every later
    # stage run again instead of being reported "already done" with no video.
    redo_from = len(STAGES)
    if not (ctx["dir"] / f"{vid}.mp4").exists():
        redo_from = STAGES.index("RENDER")
    if not (ctx["dir"] / "storyboard.json").exists():
        redo_from = STAGES.index("STORYBOARD")
    for stage in STAGES:
        ensure_running()
        with db() as con:
            stale = STAGES.index(stage) >= redo_from
            if not force and not stale and _stage_done(con, vid, stage):
                result["stages"][stage] = "skipped (already done)"
                continue
        started = time.time()
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                out = FUNCS[stage](ctx)
                _record(vid, stage, "done", attempt, out, None, started)
                result["stages"][stage] = f"done in {time.time() - started:.1f}s"
                break
            except StageBlocked as e:
                _record(vid, stage, "blocked", attempt, None, str(e)[:1000], started)
                _set_video(vid, status="rejected")
                log_event(vid, "ERROR", stage, f"BLOCKED: {e}")
                result["stages"][stage] = f"BLOCKED: {e}"
                result["status"] = "rejected"
                return result
            except Exception as e:  # transient -> retry with backoff
                err = "".join(traceback.format_exception_only(type(e), e)).strip()
                _record(vid, stage, "failed", attempt, None, err[:1000], started)
                log_event(vid, "WARN", stage, f"attempt {attempt} failed: {err}")
                if attempt == MAX_ATTEMPTS:
                    _set_video(vid, status="error")
                    result["stages"][stage] = f"FAILED: {err}"
                    result["status"] = "error"
                    return result
                time.sleep(min(30, 2**attempt))
    result["status"] = "awaiting_approval"
    result["video"] = str(ctx["dir"] / f"{vid}.mp4")
    return result


def produce_all() -> list:
    out = []
    for p in sorted((DATA / "scripts").glob("*.json")):
        out.append(produce(p))
    return out


__all__ = ["produce", "produce_all", "STAGES", "np"]
