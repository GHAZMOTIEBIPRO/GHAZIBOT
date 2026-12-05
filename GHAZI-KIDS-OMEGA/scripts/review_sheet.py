"""Contact sheet of a rendered MP4 (real frames, not the preview page) + its measured QC line.

python scripts/review_sheet.py outputs/<id>/<id>.mp4 out.png [n_frames=8]
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def main(mp4: str, out: str, n: str = "8") -> None:
    k = int(n)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4],
                               capture_output=True, text=True, check=True).stdout)
    times = [round(dur * (i + 0.5) / k, 2) for i in range(k)]
    ins = sum((["-ss", str(t), "-i", mp4] for t in times), [])
    graph = "".join(f"[{i}:v]scale=216:-1,trim=end_frame=1[v{i}];" for i in range(k)) + "".join(f"[v{i}]" for i in range(k)) + f"hstack={k}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", graph, "-frames:v", "1", out], check=True)
    qc = json.loads((Path(mp4).parent / "qc.json").read_text())
    print(json.dumps({"sheet": out, "times": times, "qc_passed": qc.get("passed"), "measured": qc.get("measured")}, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
