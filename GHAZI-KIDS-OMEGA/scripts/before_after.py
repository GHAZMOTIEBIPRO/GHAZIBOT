"""Before/after voice samples for gk-001..003: the cycle-1 eSpeak clip next to the line as it is in the new video.

python scripts/before_after.py   -> reports/voice/before_after/<id>_<nn>_{before,after}.ogg + index.json
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import OUTPUTS, ROOT, load_json  # noqa: E402

PICK = {"gk-001-count-apples": [2, 4, 8, 9], "gk-002-planets": [3, 4, 5, 6], "gk-003-tower-together": [1, 5, 7, 9]}
OUT = ROOT / "reports" / "voice" / "before_after"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    base = ROOT / "reports" / "voice" / "baseline" / "clips"
    index = []
    for vid, nums in PICK.items():
        lines = load_json(OUTPUTS / vid / "voice_lines.json", []) or []
        qa = {r["id"]: r for r in (load_json(OUTPUTS / vid / "voice_qa.json", {}) or {}).get("lines", [])}
        short = vid[:6]
        for n in nums:
            if n > len(lines):
                continue
            ln = lines[n - 1]
            before = next(base.glob(f"{short}_{n:02d}_*.ogg"), None)
            stem = f"{short}_{n:02d}"
            if before:
                shutil.copy(before, OUT / f"{stem}_before.ogg")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ln["wav"], "-c:a", "libopus", "-b:a", "48k",
                            str(OUT / f"{stem}_after.ogg")], check=True)
            row = qa.get(f"l{n:02d}", {})
            index.append({"video": vid, "line": n, "who": ln["who"], "text": ln["display_text"], "before": "eSpeak NG (cycle 1)",
                          "after": ln["engine"], "after_asr_heard": row.get("hyp"), "after_wer": row.get("wer")})
    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(index), "pairs ->", OUT)


if __name__ == "__main__":
    main()
