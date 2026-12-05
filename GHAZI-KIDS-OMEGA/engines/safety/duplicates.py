"""Semantic / near-duplicate detection: script shingles (Jaccard) + frame average-hashes.

Re-using characters and backgrounds is allowed; re-uploading the same story with new colours is not.
Text similarity decides BLOCK; visual-only similarity goes to HUMAN_REVIEW.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from engines.common import OUTPUTS, load_json
from engines.safety import tokens

TEXT_BLOCK = 0.55
VISUAL_REVIEW_BITS = 5


def script_text(script: dict) -> str:
    """Story text for similarity: spoken lines plus the `beat` notes of silent action, so silent videos compare too."""
    return " ".join(f'{ln.get("say", "")} {ln.get("beat", "")}' for sc in script.get("scenes", []) for ln in sc.get("lines", []))


def shingles(text: str, k: int = 3) -> set:
    t = tokens(text)
    return {" ".join(t[i:i + k]) for i in range(max(1, len(t) - k + 1))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def frame_hashes(video: Path, n: int = 8) -> list[str]:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True, check=True)
    dur = float(r.stdout.strip())
    out = []
    for i in range(n):
        ts = dur * (i + 0.5) / n
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(video), "-frames:v", "1",
                              "-vf", "scale=8:8,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        px = np.frombuffer(raw, dtype=np.uint8)[:64]
        bits = "".join("1" if p > px.mean() else "0" for p in px)
        out.append(f"{int(bits, 2):016x}")
    return out


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def check_duplicates(video_id: str, script: dict, hashes: list[str] | None, outputs: Path = OUTPUTS) -> dict:
    mine = shingles(script_text(script))
    worst_text, worst_vis, match = 0.0, 64.0, None
    for other in sorted(Path(outputs).glob("*/fingerprint.json")):
        if other.parent.name == video_id:
            continue
        fp = load_json(other)
        j = jaccard(mine, set(fp.get("shingles", [])))
        if j > worst_text:
            worst_text, match = j, other.parent.name
        if hashes and fp.get("frame_hashes"):
            d = float(np.mean([hamming(a, b) for a, b in zip(hashes, fp["frame_hashes"])]))
            worst_vis = min(worst_vis, d)
    verdict = "BLOCK" if worst_text >= TEXT_BLOCK else ("HUMAN_REVIEW" if worst_vis <= VISUAL_REVIEW_BITS else "PASS")
    return {"verdict": verdict, "max_text_similarity": round(worst_text, 3), "closest": match,
            "min_visual_distance_bits": None if worst_vis == 64.0 else round(worst_vis, 1),
            "fingerprint": {"shingles": sorted(mine), "frame_hashes": hashes or []}}
