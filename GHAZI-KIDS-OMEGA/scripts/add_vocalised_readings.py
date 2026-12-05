"""Attach the fully vocalised reading (`tts`) and critical words to each line of gk-001..003.

The readings are the s01..s27 sentences of tests/fixtures/ar_voice_benchmark.jsonl, in script order. `say`
(original script) and `caption` (display text) are left untouched. Idempotent.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fx = [json.loads(x) for x in (ROOT / "tests/fixtures/ar_voice_benchmark.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
readings = [r for r in fx if r["id"].startswith("s")]
i = 0
for name in ("gk-001-count-apples", "gk-002-planets", "gk-003-tower-together"):
    p = ROOT / "data/scripts" / f"{name}.json"
    s = json.loads(p.read_text(encoding="utf-8"))
    for sc in s["scenes"]:
        for ln in sc["lines"]:
            ln["tts"], ln["critical"] = readings[i]["text"], readings[i]["critical"]
            i += 1
    p.write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
assert i == len(readings), (i, len(readings))
print("lines", i)
