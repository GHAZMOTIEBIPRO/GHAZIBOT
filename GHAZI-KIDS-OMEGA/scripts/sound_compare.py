"""Speech-to-music ratio of the OLD mixes (Phase III audio.mix), recomputed from their storyboards, for before/after.

python scripts/sound_compare.py <video_id>...  -> JSON {id: {per_line_db, min_db}}
The old mix is deterministic (same voices, same seeded music, same ducking formula), so the buses can be rebuilt
exactly as audio.mix built them, before the final compressor/loudnorm (which act on the sum, not the ratio).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines import audio, voice  # noqa: E402
from engines.common import DATA, OUTPUTS, load_json  # noqa: E402
from engines.common import SAMPLE_RATE as SR


def old_smr(vid: str) -> dict:
    tl = load_json(OUTPUTS / vid / "storyboard.json")
    sc = load_json(DATA / "scripts" / f"{vid}.json")
    n = int(tl["duration"] * SR)
    vb = np.zeros(n, np.float32)
    spans = []
    for s in tl["scenes"]:
        for ln in s["lines"]:
            if ln.get("wav") and Path(ln["wav"]).exists():
                clip = voice.trim_silence(voice.read_wav(Path(ln["wav"])))
                i = int(ln["_start"] * SR)
                seg = clip[: max(0, n - i)]
                vb[i:i + len(seg)] += seg
                spans.append((i, i + len(seg)))
    if not spans:
        return {"per_line_db": [], "min_db": None, "note": "no speech"}
    m = np.zeros(n, np.float32)
    music = audio.compose_music(tl["duration"], seed=int(sc.get("music_seed", 1)))
    m[: min(n, len(music))] = music[:n]
    env = np.convolve(np.abs(vb), np.ones(int(.15 * SR)) / int(.15 * SR), "same")
    duck = 1.0 - 0.65 * np.clip(env / (env.max() + 1e-9) * 4, 0, 1)
    fade = np.minimum(1, np.minimum(np.arange(n) / SR / 1.0, (n - np.arange(n)) / SR / 1.5))
    mus = m * 0.55 * duck * fade

    def rms(x):
        return float(np.sqrt(np.mean(np.square(x)) + 1e-12))

    db = [round(20 * np.log10(rms(vb[a:b] * 0.9) / (rms(mus[a:b]) + 1e-9)), 1) for a, b in spans]
    return {"per_line_db": db, "min_db": min(db)}


if __name__ == "__main__":
    print(json.dumps({v: old_smr(v) for v in sys.argv[1:]}, indent=1))
