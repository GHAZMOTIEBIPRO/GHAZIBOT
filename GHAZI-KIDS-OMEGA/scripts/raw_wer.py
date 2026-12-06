"""Raw WER next to the normalised one, from an asr_eval result file (rows with ref/hyp).

<venv>/bin/python scripts/raw_wer.py <asr.json> [...]  -> JSON {file: {id: raw_wer, "_corpus": raw_wer}}
Raw = only diacritics (the ASR writes none) and punctuation removed; no alef/ya/ta-marbuta folding, no digit mapping.
"""
import json
import sys
from pathlib import Path

import jiwer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from heldout_report import raw  # noqa: E402

out = {}
for f in sys.argv[1:]:
    rows = json.loads(Path(f).read_text(encoding="utf-8"))["rows"]
    refs, hyps = [raw(r["ref"]) for r in rows], [raw(r["hyp"]) or "-" for r in rows]
    out[f] = {r["id"]: round(jiwer.wer(a, b), 4) for r, a, b in zip(rows, refs, hyps)}
    out[f]["_corpus"] = round(jiwer.wer(refs, hyps), 4)
print(json.dumps(out, ensure_ascii=False, indent=1))
