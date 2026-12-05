"""Measured checks on the rendered MP4: Shorts spec, photosensitivity (flash rate), loudness and
sudden-loud-sound detection. Reads only the file, so it is independent of how it was made."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np

SPEC = {"width": 1080, "height": 1920, "fps": (30, 60), "vcodec": "h264", "acodec": "aac",
        "min_s": 20.0, "max_s": 60.0, "max_flashes_per_s": 3, "lufs": (-19.0, -13.0),
        "max_above_typical_db": 12.0}


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def flash_stats(path: Path) -> dict:
    """Mean luminance per frame; a flash = a pair of opposing luminance swings >= 10 % of range."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=54:96,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, check=True)
    fr = np.frombuffer(r.stdout, dtype=np.uint8).reshape(-1, 96 * 54).mean(axis=1)
    d = np.diff(fr)
    big = np.where(np.abs(d) >= 25.5)[0]
    worst = 0
    for i in big:
        window = big[(big >= i) & (big < i + 30)]
        signs = np.sign(d[window])
        flashes = int(np.sum(signs[1:] != signs[:-1])) if len(signs) > 1 else 0
        worst = max(worst, (flashes + 1) // 2)
    return {"frames": int(len(fr)), "max_flashes_in_1s": worst, "max_luma_step": float(np.abs(d).max() if len(d) else 0)}


def loudness(path: Path) -> dict:
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr
    i_m = re.findall(r"I:\s+(-?[\d.]+) LUFS", txt)
    p_m = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", txt)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    hop = 400  # 50 ms
    n = len(x) // hop
    db = 20 * np.log10(np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-6)
    # Startle measure: a 50 ms window far louder than the programme's typical active level.
    # (Speech starting after a pause is normal and is not counted.)
    active = db[db > -45]
    ref = float(np.percentile(active, 75)) if len(active) else -90.0
    over = float(db.max() - ref) if len(active) else 0.0
    return {"integrated_lufs": float(i_m[-1]) if i_m else None,
            "true_peak_dbfs": float(p_m[-1]) if p_m else None,
            "typical_active_db": round(ref, 1), "max_above_typical_db": round(over, 1)}


def check_video(path) -> dict:
    path = Path(path)
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    num, den = map(int, v["r_frame_rate"].split("/"))
    fps = num / den
    dur = float(info["format"]["duration"])
    fl = flash_stats(path)
    ld = loudness(path)
    checks = {
        "resolution_1080x1920": v["width"] == SPEC["width"] and v["height"] == SPEC["height"],
        "fps_30_or_60": round(fps) in SPEC["fps"],
        "codec_h264": v["codec_name"] == SPEC["vcodec"],
        "audio_aac": a is not None and a["codec_name"] == SPEC["acodec"],
        "duration_20_60s": SPEC["min_s"] <= dur <= SPEC["max_s"],
        "container_mp4": "mp4" in info["format"]["format_name"],
        "pix_fmt_yuv420p": v.get("pix_fmt") == "yuv420p",
        "no_photosensitive_flashing": fl["max_flashes_in_1s"] <= SPEC["max_flashes_per_s"],
        "loudness_in_range": ld["integrated_lufs"] is not None and SPEC["lufs"][0] <= ld["integrated_lufs"] <= SPEC["lufs"][1],
        "no_sudden_loud_sounds": ld["max_above_typical_db"] <= SPEC["max_above_typical_db"],
    }
    return {"file": str(path), "passed": all(checks.values()), "checks": checks,
            "measured": {"width": v["width"], "height": v["height"], "fps": round(fps, 3), "duration_s": round(dur, 2),
                         "vcodec": v["codec_name"], "acodec": a["codec_name"] if a else None,
                         "size_mb": round(int(info["format"]["size"]) / 1e6, 2), **fl, **ld}}
