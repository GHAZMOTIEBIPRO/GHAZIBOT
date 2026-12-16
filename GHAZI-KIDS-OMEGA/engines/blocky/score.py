"""Phase VI score: original procedural music that follows the story, plus soft cartoon sound effects.

The story is read from the spec (no model, no samples, nothing licensed from anyone):
  * the bar grid is shifted so a downbeat lands exactly on the climax (the reveal / confetti / finish);
  * intro: light melody and pad; build-up: soft kick and shaker join; tension (think / worried / drumroll):
    the melody thins out over the relative-minor chord; sleep: a slow music-box lullaby;
  * at the climax the key lifts a whole tone and an arpeggio sparkles on top: the musical 'ta-da';
  * small stingers answer surprises and thinking, so sound and picture land together.
Levels stay gentle: no sharp attacks, nothing far above the music (QC checks loudness jumps on the final mix).
"""
from __future__ import annotations

import functools

import numpy as np

from engines.audio import sfx as base_sfx
from engines.common import SAMPLE_RATE as SR

PENTA = [0, 2, 4, 7, 9]
SCALES = {"penta": PENTA, "major6": [0, 2, 4, 5, 9], "mixo": [0, 2, 5, 7, 10], "minor_penta": [0, 3, 5, 7, 10]}
PROG = [0, 5, 9, 7]  # I - IV - vi - V (in semitones from the root, bass)
TENSION_ACTS = {"think", "worried", "peek"}
CLIMAX_SFX = {"tada", "bell"}


def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


@functools.lru_cache(maxsize=512)
def _tone(kind: str, midi: float, dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = _hz(midi)
    if kind == "mallet":  # marimba-like: fundamental + 4th partial, quick decay
        y = np.sin(2 * np.pi * f * t) * np.exp(-5 * t) + 0.35 * np.sin(2 * np.pi * 4 * f * t) * np.exp(-14 * t)
        y *= np.minimum(1, t / 0.004)
    elif kind == "bell":  # music box
        y = (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * 2.76 * f * t) * np.exp(-3 * t)) * np.exp(-2.2 * t)
        y *= np.minimum(1, t / 0.003)
    elif kind == "pluck":  # oud-like plucked string (Karplus-Strong style, synthesised; no samples)
        p = max(2, int(SR / f))
        rng = np.random.default_rng(int(midi * 10))
        buf = rng.uniform(-1, 1, p)
        y = np.zeros(n)
        for i in range(n):
            y[i] = buf[i % p]
            buf[i % p] = 0.5 * (buf[i % p] + buf[(i + 1) % p]) * 0.996
        y *= np.minimum(1, t / 0.002)
    elif kind == "flute":  # soft breathy sine with a gentle vibrato
        env = np.minimum(1, t / 0.06) * np.minimum(1, (dur - t) / 0.12).clip(0)
        y = (np.sin(2 * np.pi * f * t + 0.004 * f * np.sin(2 * np.pi * 5.2 * t) / 5.2) + 0.12 * np.sin(4 * np.pi * f * t)) * env * 0.8
    elif kind == "bass":
        y = (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)) * np.exp(-1.2 * t) * np.minimum(1, t / 0.02)
    elif kind == "pad":
        env = np.minimum(1, t / 0.35) * np.minimum(1, (dur - t) / 0.4).clip(0)
        y = sum(np.sin(2 * np.pi * f * d * t) for d in (1.0, 1.004, 0.996, 2.0)) / 3.5 * env
    else:
        raise ValueError(kind)
    return y.astype(np.float32)


def _kick() -> np.ndarray:
    t = np.arange(int(0.22 * SR)) / SR
    f = 50 + 70 * np.exp(-28 * t)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-14 * t) * np.minimum(1, t / 0.003)).astype(np.float32)


def _shaker(seed: int) -> np.ndarray:
    n = int(0.06 * SR)
    r = np.random.default_rng(seed).standard_normal(n)
    r = r - np.convolve(r, np.ones(6) / 6, "same")  # keep the hiss, drop the rumble
    return (r * np.exp(-60 * np.arange(n) / SR)).astype(np.float32)


def _add(out: np.ndarray, t: float, y: np.ndarray, g: float) -> None:
    i = int(t * SR)
    if i >= len(out) or i < 0:
        return
    m = min(len(y), len(out) - i)
    out[i:i + m] += g * y[:m]


def story_map(spec: dict) -> dict:
    """Climax time, tension windows and sleep windows read from the spec."""
    dur = spec["duration"]
    climax = None
    for e in sorted(spec.get("sfx", []), key=lambda e: e["t"]):
        if e["kind"] in CLIMAX_SFX and e["t"] > dur * 0.35:
            climax = e["t"]
            break
    if climax is None:
        cands = [f["t"] for f in spec.get("fx", []) if f["kind"] == "confetti"] + \
                [a["t"] for a in spec.get("acts", []) if a["do"] in ("celebrate", "dance")]
        cands = [c for c in cands if c > dur * 0.35]
        climax = min(cands) if cands else dur * 0.72
    tension = [(a["t"], a["t"] + a.get("dur", 0.8)) for a in spec.get("acts", []) if a["do"] in TENSION_ACTS and a["t"] < climax]
    tension += [(e["t"], e["t"] + 1.2) for e in spec.get("sfx", []) if e["kind"] == "drumroll"]
    sleep = [(a["t"], a["t"] + a.get("dur", 0.8)) for a in spec.get("acts", []) if a["do"] == "sleep" and a.get("dur", 0) >= 1.5]
    return {"climax": climax, "tension": tension, "sleep": sleep}


def compose_score(spec: dict) -> np.ndarray:
    m = spec.get("music", {})
    bpm, root, seed = m.get("bpm", 104), m.get("root", 60), m.get("seed", 1)
    dur = spec["duration"] + 0.5
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    bar = 4 * beat
    sm = story_map(spec)
    climax = sm["climax"]
    phase = climax % bar  # a downbeat lands on the climax
    inside = lambda t, wins: any(a <= t < b for a, b in wins)  # noqa: E731
    out = np.zeros(int((dur + 2) * SR), dtype=np.float32)
    lead, SC = m.get("lead", "mallet"), SCALES.get(m.get("scale", "penta"), PENTA)
    motif = [SC[i] + 12 * o for i, o in zip(rng.integers(0, 5, 8), rng.integers(0, 2, 8))]
    answer = [SC[i] + 12 for i in rng.integers(0, 5, 8)]
    build_at = min(climax - 2 * bar, max(bar * 2, climax * 0.45))
    step = 0
    t = phase - bar if phase > 0.05 else 0.0
    while t < dur:
        bar_i, pos = divmod(step, 8)  # 8 eighth notes per bar
        lift = 2 if t >= climax - 0.01 else 0
        key = root + lift
        tense, sleepy = inside(t, sm["tension"]), inside(t, sm["sleep"])
        chord = 9 if tense else PROG[bar_i % 4]
        if t >= 0:
            if pos == 0:  # bass and pad on every bar
                _add(out, t, _tone("bass", key - 24 + chord, bar * 0.95), 0.16 if not sleepy else 0.08)
                for iv in ((0, 4, 7) if chord != 9 else (0, 3, 7)):
                    _add(out, t, _tone("pad", key - 12 + chord + iv, round(bar, 3)), 0.035 if not tense else 0.05)
            if sleepy:  # music box, half speed
                if pos % 4 == 0:
                    _add(out, t, _tone("bell", key + 12 + motif[(pos // 4 + bar_i) % 8], 1.6), 0.07)
            elif tense:
                if pos % 4 == 0:
                    _add(out, t, _tone(lead, key + motif[(bar_i + pos) % 8] - 3, 0.9), 0.06)
            else:
                phrase = motif if bar_i % 2 == 0 else answer
                if pos % 2 == 0 or rng.random() < (0.55 if t >= build_at else 0.25):
                    _add(out, t, _tone(lead, key + phrase[(pos + bar_i * 3) % 8], 0.9), 0.10)
                if t >= climax:  # sparkle arpeggio after the climax
                    _add(out, t, _tone("bell", key + 24 + (0, 4, 7, 12)[pos % 4], 0.5), 0.035)
            if t >= build_at and not sleepy:
                if pos in (0, 4):
                    _add(out, t, _kick(), 0.10 if not tense else 0.05)
                if not tense:
                    _add(out, t, _shaker(step), 0.03 if pos % 2 else 0.018)
        t += beat / 2
        step += 1
    # rests (freeze dance): the music stops for these windows with a short ramp, so the silence is the gag, not a click
    if m.get("rests"):
        g = np.ones(len(out), dtype=np.float32)
        tt = np.arange(len(out)) / SR
        for a, b in m["rests"]:
            g = np.minimum(g, np.clip(np.maximum((a - tt) / 0.08, (tt - b) / 0.08), 0, 1).astype(np.float32))
        out *= g
    # stingers that answer the picture
    for a in spec.get("acts", []):
        if a["do"] == "surprised":
            _add(out, a["t"], _tone("mallet", root + 19, 0.4), 0.09)
            _add(out, a["t"] + 0.09, _tone("mallet", root + 24, 0.5), 0.09)
        elif a["do"] == "think":
            for i in range(2):
                _add(out, a["t"] + 0.15 + i * 0.3, sfx2("tick"), 0.8)
    # a soft musical ending: tonic chord ring-out over the last bar
    end = spec["duration"] - 1.4
    for iv in (0, 4, 7, 12):
        _add(out, end, _tone("bell", root + 2 + 12 + iv, 1.6), 0.05)
    fade = np.minimum(1, (spec["duration"] - np.arange(len(out)) / SR) / 0.6).clip(0)
    out *= fade.astype(np.float32)
    return out[: int(spec["duration"] * SR)]


# ------------------------------------------------------------------ sound effects (soft, synthesised)
def _env(n, a=0.005, r=0.05):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.minimum(1, (t[-1] - t) / r).clip(0)


def sfx2(kind: str) -> np.ndarray:
    t = lambda s: np.arange(int(s * SR)) / SR  # noqa: E731
    if kind == "clack":  # a domino tapping the next: soft wood tick
        x = t(0.08)
        y = 0.22 * np.sin(2 * np.pi * 1250 * x) * np.exp(-70 * x) + 0.1 * np.sin(2 * np.pi * 2300 * x) * np.exp(-90 * x)
    elif kind == "tick":
        x = t(0.07)
        y = 0.18 * np.sin(2 * np.pi * 1700 * x) * np.exp(-80 * x)
    elif kind == "roll":
        x = t(1.1)
        r = np.random.default_rng(5).standard_normal(len(x))
        r = np.convolve(r, np.ones(60) / 60, "same")
        y = 0.6 * r * (0.6 + 0.4 * np.sin(2 * np.pi * 9 * x)) * _env(len(x), 0.1, 0.2)
    elif kind == "bell":
        y = sum(_tone("bell", m, 1.6) * g for m, g in ((84, 0.16), (91, 0.08), (96, 0.05)))
    elif kind == "tada":  # rising major arpeggio into a chord
        y = np.zeros(int(1.6 * SR), dtype=np.float32)
        for i, m in enumerate((72, 76, 79)):
            _add(y, i * 0.09, _tone("mallet", m, 0.5), 0.14)
        for m in (72, 76, 79, 84):
            _add(y, 0.3, _tone("bell", m, 1.3), 0.07)
    elif kind in ("slide_up", "slide_down"):
        x = t(0.45)
        f = 400 + 700 * (x / x[-1] if kind == "slide_up" else 1 - x / x[-1])
        y = 0.14 * np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(len(x), 0.03, 0.08)
    elif kind == "giggle_tune":  # a quick descending mallet run (instrumental 'laugh', no voice)
        y = np.zeros(int(0.9 * SR), dtype=np.float32)
        for i, m in enumerate((88, 86, 84, 81, 79)):
            _add(y, i * 0.07, _tone("mallet", m, 0.3), 0.08)
    elif kind == "lullaby":
        y = np.zeros(int(2.4 * SR), dtype=np.float32)
        for i, m in enumerate((84, 79, 81, 76)):
            _add(y, i * 0.5, _tone("bell", m, 1.2), 0.06)
    elif kind == "grow":  # a slow rising shimmer
        x = t(1.6)
        f = 300 + 900 * (x / x[-1]) ** 1.5
        y = 0.09 * np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(len(x), 0.3, 0.3) * (0.7 + 0.3 * np.sin(2 * np.pi * 12 * x))
    elif kind == "splash":
        x = t(0.5)
        r = np.random.default_rng(9).standard_normal(len(x))
        r = r - np.convolve(r, np.ones(8) / 8, "same")
        y = 0.18 * r * np.exp(-9 * x) * np.minimum(1, x / 0.01)
    elif kind == "drumroll":  # soft mallet roll
        x = t(1.2)
        r = np.random.default_rng(2).standard_normal(len(x))
        r = np.convolve(r, np.ones(30) / 30, "same")
        y = 1.2 * r * (0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 14 * x))) * (0.3 + 0.7 * x / x[-1]) * _env(len(x), 0.05, 0.05)
    elif kind == "bubble":
        y = np.zeros(int(0.8 * SR), dtype=np.float32)
        for i in range(5):
            x = t(0.08)
            f = 600 + 900 * x / x[-1] + i * 120
            _add(y, i * 0.13, (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * x / x[-1])).astype(np.float32), 0.09)
    elif kind == "sneak":  # tiptoe: four soft low plucks
        y = np.zeros(int(1.4 * SR), dtype=np.float32)
        for i, m in enumerate((48, 50, 48, 50)):
            _add(y, i * 0.32, _tone("mallet", m, 0.3), 0.14)
    elif kind == "whistle_go":  # start signal: two soft tones
        y = np.zeros(int(0.9 * SR), dtype=np.float32)
        _add(y, 0.0, _tone("bell", 79, 0.4), 0.12)
        _add(y, 0.35, _tone("bell", 86, 0.6), 0.14)
    else:
        return base_sfx(kind)
    return np.asarray(y, dtype=np.float32)


ALL_SFX = ["clack", "tick", "roll", "bell", "tada", "slide_up", "slide_down", "giggle_tune", "lullaby", "grow", "splash", "drumroll",
           "bubble", "sneak", "whistle_go", "pop", "chime", "whoosh", "sparkle", "whistle", "chug", "chirp", "boing"]
