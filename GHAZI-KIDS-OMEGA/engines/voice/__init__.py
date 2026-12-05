"""Text-to-speech. Default: eSpeak NG (GPL-3 program; it runs locally, nothing is sent out).

Piper voices would sound more natural but the HuggingFace host is blocked from this runner
(see reports/TOOLING.md); the interface accepts another engine later without other changes.
"""
from __future__ import annotations

import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

from engines.common import FPS, SAMPLE_RATE


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        data = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    if sr != SAMPLE_RATE:
        t_old = np.arange(len(data)) / sr
        t_new = np.arange(int(len(data) * SAMPLE_RATE / sr)) / SAMPLE_RATE
        data = np.interp(t_new, t_old, data).astype(np.float32)
    return data


def synthesize(text: str, voice: dict, cache_dir: Path) -> Path:
    """Render `text` with eSpeak NG. Cached by content hash (incremental rendering)."""
    from engines.common import sha256_text
    key = sha256_text(f"{text}|{sorted(voice.items())}")[:20]
    cache_dir.mkdir(parents=True, exist_ok=True)
    out = cache_dir / f"tts_{key}.wav"
    if out.exists():
        return out
    with tempfile.NamedTemporaryFile(suffix=".wav", dir=cache_dir, delete=False) as tmp:
        tmp_path = Path(tmp.name)
    cmd = ["espeak-ng", "-v", voice.get("voice", "ar"), "-p", str(voice.get("pitch", 50)),
           "-s", str(voice.get("speed", 150)), "-a", "160", "-w", str(tmp_path), text]
    subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    tmp_path.replace(out)
    return out


def trim_silence(x: np.ndarray, thresh=0.01) -> np.ndarray:
    idx = np.where(np.abs(x) > thresh)[0]
    if len(idx) == 0:
        return x
    pad = int(0.04 * SAMPLE_RATE)
    return x[max(0, idx[0] - pad): idx[-1] + pad]


def mouth_track(x: np.ndarray) -> list[str]:
    """Per-video-frame mouth shape from the speech envelope (amplitude-driven lip sync)."""
    hop = SAMPLE_RATE // FPS
    frames = max(1, len(x) // hop)
    rms = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(frames)])
    peak = max(rms.max(), 1e-6)
    level = rms / peak
    out = []
    for v in level:
        out.append("wide" if v > 0.6 else "open" if v > 0.22 else "smile")
    return out
