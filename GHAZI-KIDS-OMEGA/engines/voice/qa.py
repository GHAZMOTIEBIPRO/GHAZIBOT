"""ARABIC_VOICE_QA gate. FAIL by default: a PASS needs positive evidence for every spoken line.

Checks per line: vocalised reading available (no guessed words), approved engine, independent ASR
transcript (faster-whisper) with line WER under the limit and every critical word (numbers, names,
lesson facts) recognised. ASR does not hear vowel or emphatic errors, so PASS always carries
human_listening = "pending" until an Arabic-speaking reviewer signs the video off (record_listening).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

from engines.common import ROOT, load_json, save_json, sha256_file
from engines.voice.arabic_text import strip_diacritics
from engines.voice.engine import config, models_dir

NUMBER_WORDS = ("واحد", "اثنان", "ثلاث", "أربع", "خمس", "ست", "سبع", "ثمان", "تسع", "عشر")


def critical_words(line: dict) -> list[str]:
    """Explicit `critical` list, plus number words and character names found in the line."""
    from engines.character_design import BIBLE
    plain = strip_diacritics(line["display_text"])
    words = re.findall(r"[ء-ي]+", plain)
    names = {strip_diacritics(b["name_ar"]) for b in BIBLE.values() if b.get("name_ar")}
    auto = [w for w in words if w in names or any(w.lstrip("و").startswith(n) for n in NUMBER_WORDS)]
    return list(dict.fromkeys(line.get("critical", []) + auto))


def check(recs: list[dict], out_dir: Path, lang: str = "ar") -> dict:
    cfg = config()
    findings, rows = [], []
    engines = {r["engine"] for r in recs}
    for e in engines:
        if not cfg["engines"][e].get("approved_for_publishing"):
            findings.append(f"engine {e} is not approved for publishing (technical baseline only)")
    for i, r in enumerate(recs):
        if r["coverage"]["bare"]:
            findings.append(f"line {i + 1}: words without a vocalised reading {r['coverage']['bare']}")
    py = models_dir() / "venv" / "bin" / "python"
    asr = None
    if py.exists():
        man = [{"id": f"l{i + 1:02d}", "wav": r["wav"], "ref": r["display_text"], "critical": critical_words(r), "lang": lang}
               for i, r in enumerate(recs)]
        save_json(out_dir / "voice_asr_manifest.json", man)
        p = subprocess.run([str(py), str(ROOT / "scripts" / "asr_eval.py"), str(out_dir / "voice_asr_manifest.json"),
                            str(out_dir / "voice_asr.json")], capture_output=True, text=True, timeout=3600)
        if p.returncode == 0:
            asr = load_json(out_dir / "voice_asr.json")
    if asr is None:
        findings.append("no ASR evidence (faster-whisper unavailable): cannot pass")
    else:
        q = cfg["qa"]
        accepted = _accepted(out_dir)
        for i, row in enumerate(asr["rows"]):
            bad = row["wer"] > q["max_line_wer"] or (q["critical_words_must_match"] and row["critical_missing"])
            acc = accepted.get(row["id"])
            human_ok = bool(bad and acc and acc.get("wav_sha256") == _sha(recs[i]["wav"]))
            rows.append({k: row[k] for k in ("id", "ref", "hyp", "wer", "cer", "critical_missing")}
                        | {"ok": not bad or human_ok} | ({"accepted_by_human": acc["by"]} if human_ok else {}))
            if bad and not human_ok:
                findings.append(f"{row['id']}: wer {row['wer']} missing {row['critical_missing']} heard '{row['hyp']}'")
        open_rows = [r for r in rows if not r.get("accepted_by_human")]
        if asr["summary"]["corpus_wer"] > q["max_corpus_wer"] and _corpus_wer(open_rows) > q["max_corpus_wer"]:
            findings.append(f"corpus WER {asr['summary']['corpus_wer']} > {q['max_corpus_wer']}")
    verdict = {"gate": "ARABIC_VOICE_QA", "verdict": "FAIL" if findings else "PASS", "engines": sorted(engines),
               "asr": asr["summary"] if asr else None, "findings": findings, "lines": rows,
               "human_listening": _listening(out_dir), "checked_at": time.time()}
    save_json(out_dir / "voice_qa.json", verdict)
    return verdict


def _sha(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if path and Path(path).exists() else ""


def _corpus_wer(rows: list[dict]) -> float:
    """Word-weighted WER of the rows a human has not accepted (normalised reference length)."""
    n = [len(strip_diacritics(r["ref"]).split()) for r in rows]
    return sum(r["wer"] * k for r, k in zip(rows, n)) / max(sum(n), 1)


def _accepted(out_dir: Path) -> dict:
    p = out_dir / "voice_line_accept.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def accept_line(out_dir: Path, line_no: int, reviewer: str, note: str = "") -> dict:
    """A human heard line N and confirms it is pronounced correctly although ASR flagged it.
    Bound to the exact audio (sha256): any re-synthesis voids it. Agents may not record this."""
    if re.search(r"claude|agent|auto|system|bot", reviewer, re.I):
        raise PermissionError("a line can only be accepted by a human listener")
    lines = json.loads((out_dir / "voice_lines.json").read_text(encoding="utf-8"))
    if not 1 <= line_no <= len(lines):
        raise ValueError(f"line must be 1..{len(lines)}")
    acc = _accepted(out_dir)
    acc[f"l{line_no:02d}"] = {"by": reviewer, "note": note, "at": time.time(), "wav_sha256": _sha(lines[line_no - 1]["wav"]),
                              "display_text": lines[line_no - 1]["display_text"]}
    save_json(out_dir / "voice_line_accept.json", acc)
    return acc[f"l{line_no:02d}"]


def _listening(out_dir: Path) -> dict:
    p = out_dir / "voice_listening.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"status": "pending"}


def record_listening(out_dir: Path, reviewer: str, verdict: str, notes: str = "") -> dict:
    """A human's listening verdict (pass/fail). Agents may not sign this off."""
    if re.search(r"claude|agent|auto|system|bot", reviewer, re.I):
        raise PermissionError("listening review must be recorded by a human reviewer")
    if verdict not in ("pass", "fail"):
        raise ValueError("verdict must be pass or fail")
    mp4 = out_dir / f"{out_dir.name}.mp4"  # the verdict covers this exact file; any re-render voids it
    rec = {"status": verdict, "reviewer": reviewer, "notes": notes, "at": time.time(),
           "mp4_sha256": sha256_file(mp4) if mp4.exists() else None}
    save_json(out_dir / "voice_listening.json", rec)
    return rec
