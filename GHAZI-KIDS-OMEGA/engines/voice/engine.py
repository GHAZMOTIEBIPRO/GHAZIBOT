"""ArabicVoiceEngine: one interface over the TTS providers, with per-line caching and character voices.

speak(lines, cache_dir) -> list of {"wav", "engine", "tts_text", "display_text", ...} in the same order.
* Each line's tts_text comes from engines/voice/arabic_text.prepare (lexicon, numbers, pausal forms).
* Cache key = engine + tts_text + character voice: correcting one word re-synthesises only the lines
  whose tts_text changed (the rest are cache hits), then the storyboard recomputes timing and lip sync.
* Neural engines run in an isolated venv (GK_TTS_MODELS); if that is missing the fallback engine is used
  and recorded. A fallback is never silent: ARABIC_VOICE_QA judges every line whatever the engine.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from engines.common import CONFIGS, ROOT, load_json, sha256_text
from engines.voice.arabic_text import prepare

DEFAULT_MODELS = "/tmp/claude-0/s/712228182385/models"


def config() -> dict:
    return load_json(CONFIGS / "voice_engines.json")


def models_dir() -> Path:
    return Path(os.environ.get("GK_TTS_MODELS", DEFAULT_MODELS))


def available(engine: str) -> bool:
    if engine == "espeak":
        return True
    md = models_dir()
    return (md / "venv" / "bin" / "python").exists() and (md / "silma" / "model.pt").exists()


def choose_engine() -> str:
    cfg = config()
    eng = os.environ.get("GK_VOICE") or cfg["primary"]
    return eng if available(eng) else cfg["fallback"]


def _character(who: str, cfg: dict) -> dict:
    return cfg["characters"].get(who, cfg["characters"]["narrator"])


def _shift(src: Path, dst: Path, ch: dict) -> None:
    """Character voice from the licensed reference voice: pitch shift with formants kept (no cloning of a real child)."""
    ratio = 2 ** (ch["pitch_semitones"] / 12)
    filt = f"rubberband=pitch={ratio:.4f}:tempo={ch['tempo']}:formant=preserved,aresample=44100"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", filt, "-ac", "1", "-c:a", "pcm_s16le", str(dst)], check=True)


def _speed(tts_text: str, engine: str, cfg: dict) -> float:
    """F5-family engines add trailing noise to one- or two-word lines at normal speed ("خَمْسَهْ!" -> "خمسة لات");
    a slower setting removed it in the benchmark A/B. Other lines keep speed 1.0."""
    e = cfg["engines"].get(engine, {})
    short = len(tts_text.split()) <= e.get("short_line_words", 2)
    return float(e.get("short_line_speed", 1.0)) if short else 1.0


def speak(lines: list[dict], cache_dir: Path, engine: str | None = None) -> list[dict]:
    cfg = config()
    engine = engine or choose_engine()
    cache_dir.mkdir(parents=True, exist_ok=True)
    out, todo = [], []
    for ln in lines:
        texts = prepare(ln["say"], engine, counted=ln.get("counted", "m"), vocalised=ln.get("tts"))
        ch = _character(ln["who"], cfg)
        speed = _speed(texts["tts_text"], engine, cfg)
        mode = cfg.get("character_voice", "pitch_shift") if engine != "espeak" else "pitch_shift"
        if mode == "native_rate":  # characters differ by the model's speaking rate only
            speed = round(speed * float(ch.get("tempo", 1.0)), 3)
        # Phase III A/B (reports/voice/character_ab.json): pitch shifting corrupted ث/ظ (اثنان -> إذنان) and a faster
        # rate dropped words; "none" = the licensed voice as generated, the only method with 6/6 lines correct.
        parts = [engine, texts["tts_text"], ch if mode == "pitch_shift" else mode, cfg["engines"][engine].get("nfe")] + \
            ([speed] if speed != 1.0 else []) + (["native_rate"] if mode == "native_rate" else [])
        key = sha256_text(json.dumps(parts, ensure_ascii=False))[:24]
        wav = cache_dir / f"{engine}_{key}.wav"
        rec = {**texts, "who": ln["who"], "engine": engine, "wav": str(wav), "cache": wav.exists(),
               "critical": ln.get("critical", []), "speed": speed}
        out.append(rec)
        if not wav.exists():
            todo.append((rec, ch))
    if not todo:
        return out
    if engine == "espeak":
        from engines.character_design import BIBLE
        for rec, _ in todo:
            v = BIBLE[rec["who"]]["voice"] if rec["who"] in BIBLE else {"voice": "ar", "pitch": 50, "speed": 140}
            subprocess.run(["espeak-ng", "-v", v["voice"], "-p", str(v["pitch"]), "-s", str(v["speed"]), "-a", "160",
                            "-w", rec["wav"], rec["tts_text"]], check=True, capture_output=True, timeout=60)
        return out
    e = cfg["engines"][engine]
    with tempfile.TemporaryDirectory(dir=cache_dir) as tmp:
        jobs = [{"text": rec["tts_text"], "out": str(Path(tmp) / f"{i}.wav"), "speed": rec["speed"]} for i, (rec, _) in enumerate(todo)]
        job_file = Path(tmp) / "jobs.json"
        job_file.write_text(json.dumps({"model": engine, "models_dir": str(models_dir()), "ref_wav": str(ROOT / e["reference_voice"]["file"]),
                                        "ref_text": e["reference_voice"]["text"], "nfe": e.get("nfe", 32), "jobs": jobs},
                                       ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([str(models_dir() / "venv" / "bin" / "python"), str(ROOT / "engines" / "voice" / "f5_worker.py"),
                            str(job_file)], capture_output=True, text=True, timeout=7200)
        if r.returncode != 0:
            raise RuntimeError(f"{engine} worker failed: {r.stderr[-400:]}")
        for (rec, ch), job in zip(todo, jobs):
            if cfg.get("character_voice") in ("native_rate", "none"):  # no post-processing: the model's own take, resampled only
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", job["out"], "-af", "aresample=44100", "-ac", "1",
                                "-c:a", "pcm_s16le", rec["wav"]], check=True)
            else:
                _shift(Path(job["out"]), Path(rec["wav"]), ch)
    return out
