"""Render an already-storyboarded video with an alternative engine and QC it.

python scripts/engine_bench.py hyperframes gk-001-count-apples [--quality draft|standard|delivery]
Writes outputs/<id>/engines/<engine>.mp4 + <engine>.report.json (render time, QC, hash).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engines.common import DATA, OUTPUTS, load_json, save_json, sha256_file  # noqa: E402
from engines.safety.video_qc import check_video  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engine", choices=["hyperframes", "blender"])
    ap.add_argument("video_id")
    ap.add_argument("--quality", default="standard")
    a = ap.parse_args()
    d = OUTPUTS / a.video_id
    tl = load_json(d / "storyboard.json")
    script = load_json(DATA / "scripts" / f"{a.video_id}.json")
    out = d / "engines" / f"{a.engine}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    t = time.time()
    if a.engine == "hyperframes":
        from engines.rendering.hyperframes import render
        info = render(tl, script, d / "mix.wav", out, quality=a.quality)
    else:
        from engines.rendering.blender import render
        info = render(tl, script, d / "mix.wav", out)
    info["total_seconds"] = round(time.time() - t, 1)
    info["qc"] = check_video(out)
    info["sha256"] = sha256_file(out)
    save_json(out.with_suffix(".report.json"), info)
    print(json.dumps({k: v for k, v in info.items() if k != "lint"}, ensure_ascii=False)[:1500])


if __name__ == "__main__":
    main()
