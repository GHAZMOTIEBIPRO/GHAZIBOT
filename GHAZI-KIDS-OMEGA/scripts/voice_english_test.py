"""SILMA English test (Phase III P0.6). SILMA v1 is bilingual; the only reference voice with a written commercial
permission is Arabic, so this is a cross-lingual take (Arabic reference -> English speech). No other voice is cloned.
python scripts/voice_english_test.py <work_dir>   -> <work>/english.json (+ wavs)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.voice.engine import ROOT, config, models_dir  # noqa: E402

LINES = {  # simple kids English, numbers and names included
    "e01": ("Hello! I am Nuri.", ["Nuri"]),
    "e02": ("One, two, three, four, five.", ["two", "three", "five"]),
    "e03": ("The little bird wants to fly.", ["bird", "fly"]),
    "e04": ("Look at the big red train!", ["train"]),
    "e05": ("Carrots grow under the ground.", ["carrots", "ground"]),
    "e06": ("Can you count the apples with me?", ["count", "apples"]),
    "e07": ("The rain cloud is sad, but the flowers are happy.", ["cloud", "flowers"]),
    "e08": ("Thank you! See you tomorrow.", ["tomorrow"]),
}


def main(work: str) -> None:
    w = Path(work)
    w.mkdir(parents=True, exist_ok=True)
    e = config()["engines"]["silma"]
    py = str(models_dir() / "venv" / "bin" / "python")
    jobs = [{"text": t, "out": str(w / f"{k}.wav"), "speed": 0.8 if len(t.split()) <= 2 else 1.0}
            for k, (t, _) in LINES.items() if not (w / f"{k}.wav").exists()]
    t0 = time.time()
    if jobs:
        (w / "jobs.json").write_text(json.dumps({"model": "silma", "models_dir": str(models_dir()), "threads": 4,
                                                 "ref_wav": str(ROOT / e["reference_voice"]["file"]),
                                                 "ref_text": e["reference_voice"]["text"], "nfe": e.get("nfe", 32), "jobs": jobs},
                                                ensure_ascii=False), encoding="utf-8")
        subprocess.run([py, str(ROOT / "engines" / "voice" / "f5_worker.py"), str(w / "jobs.json")], check=True, capture_output=True)
    gen_s = round(time.time() - t0, 1)
    man = [{"id": k, "wav": str(w / f"{k}.wav"), "ref": t, "critical": [c.lower() for c in cr], "lang": "en"}
           for k, (t, cr) in LINES.items()]
    (w / "man.json").write_text(json.dumps(man), encoding="utf-8")
    subprocess.run([py, str(ROOT / "scripts" / "asr_eval.py"), str(w / "man.json"), str(w / "asr.json")], check=True, capture_output=True)
    res = json.loads((w / "asr.json").read_text(encoding="utf-8"))
    out = {"engine": "SILMA TTS v1 (cross-lingual: Arabic commercial reference voice)", "gen_seconds": gen_s,
           "summary": res["summary"], "rows": [{k: r[k] for k in ("id", "ref", "hyp", "wer", "critical_missing")} for r in res["rows"]],
           "caveat": "ASR checks words only; accent and naturalness need a human ear. Not approved for English publishing."}
    (w / "english.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["summary"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
