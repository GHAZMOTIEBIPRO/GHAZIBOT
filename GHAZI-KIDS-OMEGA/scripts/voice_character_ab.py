"""A/B: how to build character voices without damaging consonants (Phase III P0, gk-001 «اثنان»).

  post  = SILMA take with the neutral reference, then pitch-shifted (method used until Phase II)
  cond  = SILMA conditioned on a pitch-shifted copy of the reference; the model itself speaks in the
          character's register, nothing is processed after synthesis
  raw   = neutral SILMA take, no character voice (control)
  spd   = neutral reference; characters differ only by the model's own speaking rate (no post-processing)

Same sentences, same seed, same ASR and normalisation. Output: <work>/character_ab.json (+ wavs).
python scripts/voice_character_ab.py <work_dir>
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.voice.arabic_text import prepare  # noqa: E402
from engines.voice.engine import ROOT, _shift, config, models_dir  # noqa: E402

SENTENCES = {  # natural context first; fricatives ث ذ ظ س ش ص spread over the rest
    "c1": "اثْنَانِ.",
    "c2": "وَاحِدٌ، اثْنَانِ، ثَلَاثَةٌ.",
    "c3": "عِنْدِي تُفَّاحَتَانِ اثْنَتَانِ.",
    "c4": "ذَهَبَ الثَّعْلَبُ إِلَى الظِّلِّ.",
    "c5": "سَأَلَ شَادِي صَدِيقَهُ: أَيْنَ الْكُرَةُ؟",
    "c6": "ثَلَاثُ سَمَكَاتٍ صَغِيرَةٍ تَسْبَحُ فِي الْبَحْرِ.",
}
WHO = ("zizo", "nuri", "tota")


def worker(jobs: dict, path: Path) -> None:
    jobs["jobs"] = [j for j in jobs["jobs"] if not Path(j["out"]).exists()]  # resumable: keep finished takes
    if not jobs["jobs"]:
        return
    path.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    subprocess.run([str(models_dir() / "venv" / "bin" / "python"), str(ROOT / "engines" / "voice" / "f5_worker.py"), str(path)],
                   check=True, capture_output=True)


def main(work: str) -> None:
    w = Path(work)
    w.mkdir(parents=True, exist_ok=True)
    cfg = config()
    e = cfg["engines"]["silma"]
    ref = ROOT / e["reference_voice"]["file"]
    texts = {k: prepare(t, "silma")["tts_text"] for k, t in SENTENCES.items()}
    base = {"model": "silma", "models_dir": str(models_dir()), "ref_text": e["reference_voice"]["text"], "nfe": e.get("nfe", 32)}
    # control + post-shift source: neutral reference
    worker(base | {"ref_wav": str(ref), "jobs": [{"text": t, "out": str(w / f"raw_{k}.wav")} for k, t in texts.items()]}, w / "j_raw.json")
    man = [{"id": f"raw_{k}", "wav": str(w / f"raw_{k}.wav"), "ref": SENTENCES[k], "critical": []} for k in texts]
    for who in WHO:
        ch = cfg["characters"][who]
        for k in texts:  # post: shift the finished take
            _shift(w / f"raw_{k}.wav", w / f"post_{who}_{k}.wav", ch)
            man.append({"id": f"post_{who}_{k}", "wav": str(w / f"post_{who}_{k}.wav"), "ref": SENTENCES[k], "critical": []})
        # cond: shift the reference only (pitch, tempo 1.0), let the model speak in that register
        ref_c = w / f"ref_{who}.wav"
        _shift(ref, ref_c, {"pitch_semitones": ch["pitch_semitones"], "tempo": 1.0})
        worker(base | {"ref_wav": str(ref_c), "speed": ch["tempo"],
                       "jobs": [{"text": t, "out": str(w / f"cond_{who}_{k}.wav")} for k, t in texts.items()]}, w / f"j_{who}.json")
        man += [{"id": f"cond_{who}_{k}", "wav": str(w / f"cond_{who}_{k}.wav"), "ref": SENTENCES[k], "critical": []} for k in texts]
        # spd: neutral reference, only the model's own speaking rate differs per character (no signal processing)
        worker(base | {"ref_wav": str(ref), "jobs": [{"text": t, "out": str(w / f"spd_{who}_{k}.wav"),
                                                       "speed": round((0.8 if len(t.split()) <= 2 else 1.0) * ch["tempo"], 3)}
                                                      for k, t in texts.items()]}, w / f"j_spd_{who}.json")
        man += [{"id": f"spd_{who}_{k}", "wav": str(w / f"spd_{who}_{k}.wav"), "ref": SENTENCES[k], "critical": []} for k in texts]
    (w / "man.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    subprocess.run([str(models_dir() / "venv" / "bin" / "python"), str(ROOT / "scripts" / "asr_eval.py"), str(w / "man.json"),
                    str(w / "asr.json")], check=True, capture_output=True)
    rows = json.loads((w / "asr.json").read_text(encoding="utf-8"))["rows"]
    summary = {}
    for r in rows:
        method = r["id"].split("_")[0] if r["id"].startswith("raw") else "_".join(r["id"].split("_")[:2])
        s = summary.setdefault(method, {"lines": 0, "wer_sum": 0.0, "perfect": 0})
        s["lines"] += 1
        s["wer_sum"] += r["wer"]
        s["perfect"] += r["wer"] == 0
    out = {"sentences": SENTENCES, "summary": {m: {"lines": s["lines"], "mean_line_wer": round(s["wer_sum"] / s["lines"], 3),
                                                   "lines_wer0": s["perfect"]} for m, s in sorted(summary.items())},
           "rows": [{k: r[k] for k in ("id", "ref", "hyp", "wer")} for r in rows]}
    (w / "character_ab.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
