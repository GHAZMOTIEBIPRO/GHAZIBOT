"""Integration test of the REAL SILMA model (Phase III P0.7). Opt-in: GK_REAL_TTS=1 and models present.

CI runs only eSpeak (no weights), so this test is skipped there; the fail-closed gate tests stay in test_arabic_voice.py.
A pass here means: the pinned weights load, synthesise «اثنان» in context with the production text path, and an
independent ASR hears the critical words. It says nothing about the finished video or about naturalness (human ear).
Evidence (versions, hashes, seconds) -> reports/voice/integration_silma.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import time
from pathlib import Path

import pytest

from engines.voice.arabic_text import prepare
from engines.voice.engine import ROOT, config, models_dir

MD = models_dir()
REAL = os.environ.get("GK_REAL_TTS") == "1" and (MD / "silma" / "model.pt").exists() and (MD / "venv" / "bin" / "python").exists()
pytestmark = pytest.mark.skipif(not REAL, reason="real-model test: set GK_REAL_TTS=1 with GK_TTS_MODELS holding silma + venv")
LINES = {"t1": ("وَاحِدٌ، اثْنَانِ، ثَلَاثَةٌ.", ["واحد", "اثنان", "ثلاثة"]), "t2": ("اثْنَانِ.", ["اثنان"])}


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def test_real_silma_says_ithnan(tmp_path):
    e = config()["engines"]["silma"]
    weights = _sha(MD / "silma" / "model.pt")
    assert weights == e["weights"]["sha256"], "weights differ from the pinned, licence-checked file"
    py = str(MD / "venv" / "bin" / "python")
    jobs = []
    for k, (t, _) in LINES.items():
        tts = prepare(t, "silma")["tts_text"]
        jobs.append({"text": tts, "out": str(tmp_path / f"{k}.wav"), "speed": 0.8 if len(tts.split()) <= 2 else 1.0})
    cfg = {"model": "silma", "models_dir": str(MD), "ref_wav": str(ROOT / e["reference_voice"]["file"]), "threads": 4,
           "ref_text": e["reference_voice"]["text"], "nfe": e.get("nfe", 32), "jobs": jobs}
    (tmp_path / "jobs.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    t0 = time.time()
    subprocess.run([py, str(ROOT / "engines" / "voice" / "f5_worker.py"), str(tmp_path / "jobs.json")], check=True, capture_output=True)
    t_tts = time.time() - t0
    man = [{"id": k, "wav": str(tmp_path / f"{k}.wav"), "ref": t, "critical": c} for k, (t, c) in LINES.items()]
    (tmp_path / "man.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    subprocess.run([py, str(ROOT / "scripts" / "asr_eval.py"), str(tmp_path / "man.json"), str(tmp_path / "asr.json")],
                   check=True, capture_output=True)
    res = json.loads((tmp_path / "asr.json").read_text(encoding="utf-8"))
    vers = subprocess.run([py, "-c", "import importlib.metadata as m;print(m.version('f5-tts'),m.version('faster-whisper'),m.version('torch'))"],
                          capture_output=True, text=True).stdout.split()
    evidence = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "weights_sha256": weights,
                "reference_sha256": _sha(ROOT / e["reference_voice"]["file"]), "f5_tts": vers[0:1], "faster_whisper": vers[1:2],
                "torch": vers[2:3], "cpu": platform.processor() or platform.machine(), "threads": 4, "device": "cpu",
                "tts_seconds_incl_model_load": round(t_tts, 1), "asr": res["summary"],
                "rows": [{k: r[k] for k in ("id", "ref", "hyp", "wer", "critical_missing")} for r in res["rows"]],
                "cost": "0 SAR: local CPU, no paid API"}
    (ROOT / "reports" / "voice" / "integration_silma.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=1), encoding="utf-8")
    assert not any(r["critical_missing"] for r in res["rows"]), evidence["rows"]
