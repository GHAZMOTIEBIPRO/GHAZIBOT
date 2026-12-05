"""Reproducible Arabic TTS benchmark over tests/fixtures/ar_voice_benchmark.jsonl.

python scripts/voice_benchmark.py gen <variant>     # wavs -> <work>/<variant>/<id>.wav + timing.json
python scripts/voice_benchmark.py asr <variant>     # faster-whisper WER/CER -> <work>/<variant>/asr.json
python scripts/voice_benchmark.py report            # blind labels, samples, reports/voice/benchmark/results.json
Variants: espeak_base (old path), espeak_fixed (new text pipeline), silma_full, silma_plain, habibi_full.
"""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.voice.arabic_text import clean, prepare, strip_diacritics  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(os.environ.get("GK_BENCH_FIXTURE", ROOT / "tests" / "fixtures" / "ar_voice_benchmark.jsonl"))
WORK = Path(os.environ.get("GK_VOICE_WORK", "/tmp/claude-0/s/712228182385/voicebench"))
MODELS = Path(os.environ.get("GK_TTS_MODELS", "/tmp/claude-0/s/712228182385/models"))
VENV_PY = MODELS / "venv" / "bin" / "python"
OUT = ROOT / "reports" / "voice" / "benchmark"
REF = {"wav": str(ROOT / "assets" / "voices" / "silma-ref-voice-commercial.wav"),
       "text": "ويدقق النظر في القرآن الكريم وسائر الكتب السماوية ويتبع مسالك الرسل العظام عليهم الصلاة والسلام."}
VARIANTS = {
    "espeak_base": "eSpeak NG 1.51 ar, script text as-is (cycle-1 path)",
    "espeak_fixed": "eSpeak NG 1.51 ar + arabic_text pipeline (full tashkeel, pausal forms, shadda order)",
    "silma_full": "SILMA TTS v1 (150M, F5-TTS 1.1.7 runtime), fully vocalised text, NFE 32, CPU",
    "silma_plain": "SILMA TTS v1, same text without diacritics, NFE 32, CPU",
    "silma_prod": "SILMA TTS v1 via the production path: full tashkeel + pausal stop + shadda-first order, NFE 32, CPU",
    "habibi_full": "Habibi-TTS Specialized MSA (F5-TTS v1 Base), fully vocalised text, NFE 32, CPU",
}


# Fixed 20-sentence subset (every category) for the slow engines; all variants are compared on it in the report.
SUBSET = "s01 s03 s04 s07 s08 s10 s14 s19 s25 h01 h03 n01 n02 t01 q01 p01 g01 g02 g03 d01".split()


def fixture(subset: bool = False):
    rows = [json.loads(x) for x in FIX.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if r["id"] in SUBSET] if subset or os.environ.get("GK_BENCH_SUBSET") else rows


def gen(variant):
    d = WORK / variant
    d.mkdir(parents=True, exist_ok=True)
    rows = fixture()
    t0 = time.time()
    if variant.startswith("espeak"):
        timing = []
        for r in rows:
            text = clean(r["text"]) if variant == "espeak_base" else prepare(r["text"], "espeak")["tts_text"]
            t = time.time()
            subprocess.run(["espeak-ng", "-v", "ar", "-p", "50", "-s", "140", "-w", str(d / f"{r['id']}.wav"), text], check=True)
            timing.append({"out": str(d / f"{r['id']}.wav"), "seconds": round(time.time() - t, 3)})
        (d / "timing.json").write_text(json.dumps({"rows": timing, "total": round(time.time() - t0, 1)}))
        return
    model, mode = variant.split("_")
    texts = {"plain": lambda t: strip_diacritics(clean(t)), "prod": lambda t: prepare(t, "silma")["tts_text"]}
    jobs = [{"text": texts.get(mode, clean)(r["text"]), "out": str(d / f"{r['id']}.wav")}
            for r in rows if not (d / f"{r['id']}.wav").exists()]
    if mode == "prod":  # same short-line speed rule as engines/voice/engine.py::_speed
        for j in jobs:
            j["speed"] = 0.8 if len(j["text"].split()) <= 2 else 1.0
    cfg = {"model": "silma" if model == "silma" else "habibi_msa", "threads": 4, "models_dir": str(MODELS), "ref_wav": REF["wav"],
           "ref_text": REF["text"], "nfe": 32, "speed": 1.0, "jobs": jobs}
    (d / "jobs.json").write_text(json.dumps(cfg, ensure_ascii=False))
    with open(d / "timing.jsonl", "a") as log:
        subprocess.run([str(VENV_PY), str(ROOT / "engines" / "voice" / "f5_worker.py"), str(d / "jobs.json")], stdout=log, check=True)


def asr(variant):
    d = WORK / variant
    man = [{"id": r["id"], "wav": str(d / f"{r['id']}.wav"), "ref": r["text"], "critical": r["critical"], "cat": r["cat"]}
           for r in fixture()]
    (d / "asr_manifest.json").write_text(json.dumps(man, ensure_ascii=False))
    subprocess.run([str(VENV_PY), str(ROOT / "scripts" / "asr_eval.py"), str(d / "asr_manifest.json"), str(d / "asr.json")], check=True)


def _timing(variant):
    d = WORK / variant
    if (d / "timing.json").exists():
        rows = json.loads((d / "timing.json").read_text())["rows"]
    else:
        rows = [json.loads(x) for x in (d / "timing.jsonl").read_text().splitlines() if x.startswith('{"out"')]
    secs = sum(r["seconds"] for r in rows)
    audio = 0.0
    for r in fixture():
        p = d / f"{r['id']}.wav"
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                             capture_output=True, text=True).stdout.strip()
        audio += float(out or 0)
    rss = max([r.get("max_rss_mb", 0) for r in rows] or [0])
    return {"gen_seconds": round(secs, 1), "audio_seconds": round(audio, 1), "rtf": round(secs / max(audio, 1e-3), 2), "max_rss_mb": rss}


def report():
    present = [v for v in VARIANTS if (WORK / v / "asr.json").exists()]
    rng = random.Random(20261205)
    labels = dict(zip(rng.sample(present, len(present)), "ABCDEFG"))
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"fixture": str(FIX.relative_to(ROOT)), "reference_voice": "SILMA silma-ref-voice-commercial.wav (commercial use permitted by SILMA)",
           "blind_key_file": "reports/voice/benchmark/blind_key.json", "variants": {}}
    for v in present:
        a = json.loads((WORK / v / "asr.json").read_text(encoding="utf-8"))
        lab = labels[v]
        sd = OUT / "samples" / lab
        sd.mkdir(parents=True, exist_ok=True)
        for sid in ("s07", "s08", "s10", "h01", "n02", "t01", "q01", "p01"):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(WORK / v / f"{sid}.wav"), "-c:a", "libopus", "-b:a", "40k",
                            str(sd / f"{sid}.ogg")], check=True)
        worst = sorted(a["rows"], key=lambda r: -r["wer"])[:6]
        res["variants"][lab] = {"asr": a["summary"], **_timing(v),
                                "worst": [{k: r[k] for k in ("id", "ref", "hyp", "wer", "critical_missing")} for r in worst],
                                "by_category_wer": _by_cat(a["rows"]), "subset20": _subset(a["rows"])}
    (OUT / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "blind_key.json").write_text(json.dumps({lab: {"variant": v, "desc": VARIANTS[v]} for v, lab in labels.items()},
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    for lab, r in sorted(res["variants"].items()):
        print(lab, r["asr"]["n"], r["asr"]["corpus_wer"], r["subset20"], r["rtf"])


def _norm(t):
    import re
    t = re.sub("[\u064b-\u0652\u0670]", "", t)
    t = re.sub("[إأآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"\s+", " ", re.sub(r"[^ء-ي0-9a-z\s]", " ", t.lower())).strip()


def _subset(rows):
    """Corpus WER/CER on the fixed 20-sentence subset, word/char-weighted from the per-line normalised scores."""
    rs = [r for r in rows if r["id"] in SUBSET]
    nw = [len(_norm(r["ref"]).split()) for r in rs]
    nc = [len(_norm(r["ref"])) for r in rs]
    return {"n": len(rs), "wer": round(sum(r["wer"] * n for r, n in zip(rs, nw)) / max(sum(nw), 1), 4),
            "cer": round(sum(r["cer"] * n for r, n in zip(rs, nc)) / max(sum(nc), 1), 4),
            "critical_missing": sum(len(r["critical_missing"]) for r in rs)}


def _by_cat(rows):
    cats = {}
    for r in rows:
        cats.setdefault(r["cat"], []).append(r["wer"])
    return {c: round(sum(v) / len(v), 3) for c, v in sorted(cats.items())}


if __name__ == "__main__":
    {"gen": gen, "asr": asr, "report": lambda *_: report()}[sys.argv[1]](*sys.argv[2:])
