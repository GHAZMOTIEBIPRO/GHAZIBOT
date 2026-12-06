"""Held-out v1 report: the 32 sentences of tests/fixtures/ar_voice_heldout_v1.jsonl were written after all tuning
and never used to change the text pipeline or the engine. Same texts for every engine; same ASR.
Rescores the saved transcripts with the current evaluator and keeps the score recorded at run time (evaluator v1).
<venv>/bin/python scripts/heldout_report.py <heldout_work_dir>  -> reports/voice/heldout_v1.json + .md
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import jiwer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from asr_eval import counts, heard, norm, spell_digits  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TASHKEEL = re.compile(r"[ً-ْٰـ]")


def raw(s: str) -> str:
    """Minimal normalisation for the raw WER: diacritics (the ASR writes none) and punctuation only; no letter folding."""
    return " ".join(re.sub(r"[^\w\s]", " ", TASHKEEL.sub("", s)).split())


def main(work: str, tag: str = "v1") -> None:
    FIX = ROOT / "tests" / "fixtures" / f"ar_voice_heldout_{tag}.jsonl"
    out = {"fixture": str(FIX.relative_to(ROOT)), "fixture_sha256": hashlib.sha256(FIX.read_bytes()).hexdigest(), "variants": {}}
    for v in ("espeak_base", "espeak_fixed", "silma_prod"):
        p = Path(work) / v / "asr.json"
        if not p.exists() or (tag != "v1" and v != "silma_prod"):
            continue
        res = json.loads(p.read_text(encoding="utf-8"))
        refs = [norm(r["ref"]) for r in res["rows"]]
        hyps = [spell_digits(norm(r["hyp"]), ref) or "-" for r, ref in zip(res["rows"], refs)]
        errs = [{"id": r["id"], "ref": r["ref"], "heard": r["hyp"], "wer": round(jiwer.wer(ref, h), 3),
                 "critical_missing": [w for w in r.get("critical", []) if not heard(w, h)]}
                for r, ref, h in zip(res["rows"], refs, hyps) if jiwer.wer(ref, h) > 0]
        out["variants"][v] = {"evaluator_v1_at_run": {k: res["summary"].get(k) for k in ("ref_words", "S", "D", "I", "corpus_wer", "corpus_cer",
                                                                                          "critical_missing")},
                              "evaluator_v2": {**counts(jiwer, refs, hyps), "corpus_wer": round(jiwer.wer(refs, hyps), 4),
                                               "corpus_cer": round(jiwer.cer(refs, hyps), 4),
                                               "raw_wer": round(jiwer.wer([raw(r["ref"]) for r in res["rows"]],
                                                                          [raw(r["hyp"]) or "-" for r in res["rows"]]), 4),
                                               "critical_missing": sum(len(e["critical_missing"]) for e in errs)},
                              "lines_wer0": len(refs) - len(errs), "lines": len(refs), "asr": res["summary"].get("asr"),
                              "errors": errs if v == "silma_prod" else len(errs)}
    out["evaluator_change"] = "v2 maps a digit with an attached conjunction ('و2') back to the reference word; nothing else changed"
    (ROOT / "reports" / "voice" / f"heldout_{tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["| engine | N words | S | D | I | WER v1 | WER v2 | CER v2 | lines WER=0 | critical missed |", "|---|---|---|---|---|---|---|---|---|---|"]
    for v, r in out["variants"].items():
        e2, e1 = r["evaluator_v2"], r["evaluator_v1_at_run"]
        md.append(f"| {v} | {e2['ref_words']} | {e2['S']} | {e2['D']} | {e2['I']} | {e1['corpus_wer']} | {e2['corpus_wer']} | {e2['corpus_cer']} | "
                  f"{r['lines_wer0']}/{r['lines']} | {e2['critical_missing']} |")
    md += ["", "SILMA errors (heard by ASR):"] + [f"- {e['id']}: «{e['ref']}» → «{e['heard']}» (WER {e['wer']})" for e in
                                                out["variants"].get("silma_prod", {}).get("errors", [])]
    (ROOT / "reports" / "voice" / f"heldout_{tag}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main(*sys.argv[1:])
