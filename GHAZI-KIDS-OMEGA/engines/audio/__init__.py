"""Original procedural music, sound effects and the final mix (all generated here: we own them)."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from engines.common import SAMPLE_RATE as SR

PENTA = [0, 2, 4, 7, 9]  # major pentatonic: no harsh intervals


def _note(freq: float, dur: float, vol=0.2, decay=3.0) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    env = np.exp(-decay * t) * np.minimum(1, t / 0.01)  # soft attack, no clicks
    tone = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t) + 0.1 * np.sin(6 * np.pi * freq * t)
    return (vol * env * tone).astype(np.float32)


def compose_music(seconds: float, seed: int, bpm: int = 96, root_midi: int = 60) -> np.ndarray:
    """A gentle looping tune: melody on pentatonic, bass on I-V-vi-IV. Seeded = reproducible."""
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    out = np.zeros(int((seconds + 2) * SR), dtype=np.float32)
    motif = [PENTA[i] + 12 * o for i, o in zip(rng.integers(0, 5, 8), rng.integers(0, 2, 8))]
    prog = [0, 7, 9, 5]
    t, step = 0.0, 0
    while t < seconds:
        bar, pos = divmod(step, 8)
        semis = motif[(pos + bar * 3) % 8]
        if pos % 2 == 0 or rng.random() < 0.5:
            f = 440 * 2 ** ((root_midi + semis - 69) / 12)
            n = _note(f, beat * 1.5, 0.11, 2.5)
            i = int(t * SR)
            out[i:i + len(n)] += n[: len(out) - i]
        if pos == 0:
            fb = 440 * 2 ** ((root_midi - 24 + prog[bar % 4] - 69) / 12)
            n = _note(fb, beat * 4, 0.13, 0.8)
            i = int(t * SR)
            out[i:i + len(n)] += n[: len(out) - i]
        t += beat / 2
        step += 1
    return out[: int(seconds * SR)]


def sfx(kind: str) -> np.ndarray:
    t = np.arange(int(0.35 * SR)) / SR
    if kind == "pop":
        f = 500 + 900 * np.exp(-25 * t)
        y = 0.35 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-14 * t)
    elif kind == "chime":
        y = sum(_note(f, 0.9, 0.12, 3.0) for f in (1046.5, 1318.5, 1568.0))
        return y
    elif kind == "whoosh":
        rng = np.random.default_rng(1)
        n = rng.standard_normal(len(t))
        k = np.ones(40) / 40
        y = 0.15 * np.convolve(n, k, "same") * np.sin(np.pi * t / t[-1])
    elif kind == "sparkle":
        y = np.zeros(int(0.8 * SR), dtype=np.float32)
        for j, f in enumerate((1568, 2093, 2637, 3136)):
            n = _note(f, 0.4, 0.06, 6)
            i = int(j * 0.08 * SR)
            y[i:i + len(n)] += n
        return y
    elif kind == "whistle":  # soft two-tone train whistle, no sharp attack
        t = np.arange(int(0.9 * SR)) / SR
        env = np.minimum(1, t / 0.08) * np.minimum(1, (t[-1] - t) / 0.25)
        y = 0.16 * env * (np.sin(2 * np.pi * 587 * t) + 0.7 * np.sin(2 * np.pi * 740 * t) + 0.2 * np.sin(2 * np.pi * 1174 * t))
    elif kind == "chug":  # four soft steam puffs
        y = np.zeros(int(1.2 * SR), dtype=np.float32)
        rng = np.random.default_rng(3)
        for j in range(4):
            n = int(0.12 * SR)
            tt = np.arange(n) / SR
            puff = rng.standard_normal(n) * np.exp(-30 * tt) * 0.12
            puff = np.convolve(puff, np.ones(12) / 12, "same")
            i = int(j * 0.3 * SR)
            y[i:i + n] += puff
        return y
    elif kind == "chirp":  # three short soft bird chirps (synthesised, no recording)
        y = np.zeros(int(0.7 * SR), dtype=np.float32)
        for j in range(3):
            tt = np.arange(int(0.09 * SR)) / SR
            f = 2600 + 1400 * tt / tt[-1]
            c = 0.08 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tt / tt[-1])
            i = int(j * 0.18 * SR)
            y[i:i + len(c)] += c.astype(np.float32)
        return y
    elif kind == "boing":
        t = np.arange(int(0.4 * SR)) / SR
        f = 220 + 260 * np.sin(np.pi * t / 0.4)
        y = 0.25 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-6 * t)
    else:
        raise ValueError(kind)
    return y.astype(np.float32)


def _smooth_gain(target: np.ndarray, attack_s: float, release_s: float) -> np.ndarray:
    """One-pole gain follower: falls with `attack` when speech starts, rises with `release` after it."""
    a_up, a_dn = np.exp(-1 / (release_s * SR)), np.exp(-1 / (attack_s * SR))
    # vectorised enough for 60 s at 44.1 kHz: process in 10 ms blocks
    blk = int(0.01 * SR)
    g, cur = np.empty_like(target), 1.0
    for i in range(0, len(target), blk):
        tg = float(target[i:i + blk].min())
        coef = a_dn if tg < cur else a_up
        cur = tg + (cur - tg) * coef ** blk
        g[i:i + blk] = cur
    return g


def mix_directed(total_s: float, music: np.ndarray, voices: list[tuple[float, np.ndarray]],
                 effects: list[tuple[float, np.ndarray]], duck_db: float = -14.0, bed_db: float = -9.0) -> tuple[np.ndarray, dict]:
    """Sound director mix for story_v2: music bed `bed_db` under the speech level, ducked a further `duck_db` while
    anyone speaks (40 ms attack, 450 ms release), effects kept under speech. Returns (mix, report) where the report
    has the measured speech-to-music ratio of every line."""
    n = int(total_s * SR)
    vb, fb, active = np.zeros(n, np.float32), np.zeros(n, np.float32), np.zeros(n, bool)
    spans = []
    for start, clip in voices:
        i = int(start * SR)
        seg = clip[: max(0, n - i)]
        vb[i:i + len(seg)] += seg
        active[max(0, i - int(.05 * SR)):i + len(seg) + int(.15 * SR)] = True
        spans.append((i, i + len(seg)))
    for start, clip in effects:
        i = int(start * SR)
        seg = clip[: max(0, n - i)]
        fb[i:i + len(seg)] += seg
    m = np.zeros(n, np.float32)
    m[: min(n, len(music))] = music[:n]

    def rms(x):
        return float(np.sqrt(np.mean(np.square(x)) + 1e-12))

    speech_rms = rms(np.concatenate([vb[a:b] for a, b in spans])) if spans else 0.05
    m = m * (speech_rms * 10 ** (bed_db / 20) / (rms(m) + 1e-9))
    target = np.where(active, 10 ** (duck_db / 20), 1.0).astype(np.float32)
    g = _smooth_gain(target, 0.04, 0.45)
    fade = np.minimum(1, np.minimum(np.arange(n) / SR / 1.0, (n - np.arange(n)) / SR / 1.5))
    mus = m * g * fade
    fx = fb * (speech_rms * 10 ** (-6 / 20) / (rms(fb[fb != 0]) + 1e-9) if np.any(fb) else 1.0)
    out = vb + mus + fx
    peak = float(np.max(np.abs(out))) + 1e-9
    out = out / peak * 0.7
    smr = [round(20 * np.log10(rms(vb[a:b]) / (rms(mus[a:b]) + 1e-9)), 1) for a, b in spans]
    rep = {"method": "music bed and ducking under speech (numpy sidechain, 40 ms attack / 450 ms release)",
           "bed_db_under_speech": bed_db, "duck_db": duck_db, "speech_to_music_db_per_line": smr,
           "min_speech_to_music_db": min(smr) if smr else None, "target_min_db": 15.0}
    return out.astype(np.float32), rep


def mix(total_s: float, music: np.ndarray, voices: list[tuple[float, np.ndarray]],
        effects: list[tuple[float, np.ndarray]]) -> np.ndarray:
    """Voice on top; music ducked under speech (sidechain) so dialogue stays clear."""
    n = int(total_s * SR)
    voice_bus = np.zeros(n, dtype=np.float32)
    for start, clip in voices:
        i = int(start * SR)
        voice_bus[i:i + len(clip)] += clip[: max(0, n - i)]
    fx_bus = np.zeros(n, dtype=np.float32)
    for start, clip in effects:
        i = int(start * SR)
        fx_bus[i:i + len(clip)] += clip[: max(0, n - i)]
    m = np.zeros(n, dtype=np.float32)
    m[: min(n, len(music))] = music[:n]
    # envelope follower for ducking
    env = np.abs(voice_bus)
    win = int(0.15 * SR)
    env = np.convolve(env, np.ones(win) / win, "same")
    duck = 1.0 - 0.65 * np.clip(env / (env.max() + 1e-9) * 4, 0, 1)
    fade = np.minimum(1, np.minimum(np.arange(n) / SR / 1.0, (n - np.arange(n)) / SR / 1.5))
    out = voice_bus * 0.9 + m * 0.55 * duck * fade + fx_bus * 0.6
    peak = np.max(np.abs(out)) + 1e-9
    return (out / peak * 0.7).astype(np.float32)  # headroom; final loudness set by ffmpeg loudnorm


def write_wav(path: Path, x: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
