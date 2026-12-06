"""WER/CER per video and overall, measured twice with the same ASR and normalisation (Phase III P0.4):
  lines  = each synthesized line alone, after the character voice step, before mixing (what voice_qa.json gates on)
  final  = the audio track decoded from the final MP4 (voice + music + effects), as the viewer hears it
Counts: reference words N, substitutions S, deletions D, insertions I; WER = (S+D+I)/N.
python scripts/voice_final_metrics.py <work_dir>   -> reports/voice/final_metrics.json + .md
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import DATA, OUTPUTS, ROOT, load_json  # noqa: E402
from engines.voice.engine import models_dir  # noqa: E402


def _asr(rows: list[dict], work: Path, name: str) -> dict:
    (work / f"{name}_man.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    subprocess.run([str(models_dir() / "venv" / "bin" / "python"), str(ROOT / "scripts" / "asr_eval.py"), str(work / f"{name}_man.json"),
                    str(work / f"{name}.json")], check=True, capture_output=True)
    return json.loads((work / f"{name}.json").read_text(encoding="utf-8"))


def main(work_dir: str, pattern: str = "gk-*", tag: str = "") -> None:
    """pattern selects scripts (e.g. 'gk-*-v2'); tag suffixes the report names (e.g. '_phase4')."""
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    line_rows, final_rows = [], []
    for p in sorted((DATA / "scripts").glob(f"{pattern}.json")):
        d = OUTPUTS / p.stem
        lines = load_json(d / "voice_lines.json", []) or []
        mp4 = d / f"{p.stem}.mp4"
        if not lines or not mp4.exists() or load_json(p).get("language") != "ar":
            continue
        for i, ln in enumerate(lines, 1):
            line_rows.append({"id": f"{p.stem}|l{i:02d}", "wav": ln["wav"], "ref": ln["display_text"], "critical": ln.get("critical", [])})
        final_rows.append({"id": p.stem, "wav": str(mp4), "ref": " ".join(ln["display_text"] for ln in lines),
                           "critical": [c for ln in lines for c in ln.get("critical", [])]})
    lines_res, final_res = _asr(line_rows, work, "lines"), _asr(final_rows, work, "final")
    per = {}
    for r in lines_res["rows"]:
        v = per.setdefault(r["id"].split("|")[0], {"N": 0, "S": 0, "D": 0, "I": 0, "lines": 0, "lines_wer0": 0, "critical_missing": []})
        for k, kk in (("N", "ref_words"), ("S", "S"), ("D", "D"), ("I", "I")):
            v[k] += r[kk]
        v["lines"] += 1
        v["lines_wer0"] += r["wer"] == 0
        v["critical_missing"] += r["critical_missing"]
    for v in per.values():
        v["wer"] = round((v["S"] + v["D"] + v["I"]) / v["N"], 4)
    final = {r["id"]: {"N": r["ref_words"], "S": r["S"], "D": r["D"], "I": r["I"], "wer": r["wer"], "cer": r["cer"],
                       "critical_missing": r["critical_missing"], "heard": r["hyp"]} for r in final_res["rows"]}
    out = {"asr": lines_res["summary"]["asr"], "normalisation": lines_res["summary"]["normalisation"],
           "lines_total": {k: lines_res["summary"][k] for k in ("n", "ref_words", "S", "D", "I", "corpus_wer", "corpus_cer", "critical_missing")},
           "final_total": {k: final_res["summary"][k] for k in ("n", "ref_words", "S", "D", "I", "corpus_wer", "corpus_cer", "critical_missing")},
           "per_video_lines": per, "per_video_final": final}
    rep = ROOT / "reports" / "voice"
    (rep / f"final_metrics{tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["| video | lines N | S | D | I | lines WER | lines WER=0 | final-MP4 N | S | D | I | final WER | final CER | critical missing (final) |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for vid, v in per.items():
        f = final.get(vid, {})
        md.append(f"| {vid} | {v['N']} | {v['S']} | {v['D']} | {v['I']} | {v['wer']:.3f} | {v['lines_wer0']}/{v['lines']} | {f.get('N')} | "
                  f"{f.get('S')} | {f.get('D')} | {f.get('I')} | {f.get('wer')} | {f.get('cer')} | {', '.join(f.get('critical_missing', [])) or '-'} |")
    lt, ft = out["lines_total"], out["final_total"]
    md.append(f"| **all** | {lt['ref_words']} | {lt['S']} | {lt['D']} | {lt['I']} | {lt['corpus_wer']:.3f} | | {ft['ref_words']} | {ft['S']} | "
              f"{ft['D']} | {ft['I']} | {ft['corpus_wer']} | {ft['corpus_cer']} | {ft['critical_missing']} |")
    (rep / f"final_metrics{tag}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main(*sys.argv[1:])
