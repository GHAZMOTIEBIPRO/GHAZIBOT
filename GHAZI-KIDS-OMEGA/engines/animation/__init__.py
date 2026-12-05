"""Procedural 2D animation renderer -> raw frames piped into FFmpeg (H.264/AAC, 1080x1920, 30 fps).

Animation principles applied in code: squash & stretch (volume-preserving), anticipation and
overshoot on entrances (easeOutBack), follow-through (settle after hops), secondary action
(breathing, blinking), staging (speaker in front, safe-zone layout), slow camera push-in,
soft crossfades only (no flashes, no strobing).
"""

from __future__ import annotations

import math
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from engines.character_design import CH, CW, draw_character
from engines.common import FPS, H, W

FONT_AR = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"
FONT_FALLBACKS = [FONT_AR, "/usr/share/fonts/opentype/fonts-hosny-amiri/Amiri-Bold.ttf"]
INK = (43, 45, 66)

# Shorts safe zones (px). The YouTube overlay covers roughly the top ~160 px, the bottom ~25 %
# and a right-hand strip of buttons; titles, captions and faces stay inside SAFE.
SAFE = {"x0": 70, "x1": 940, "y_title": 175, "y_caption": 320, "visual": (520, 960), "baseline": 1560}


# ---------------------------------------------------------------- easing
def ease_out_back(t: float, s: float = 1.4) -> float:
    t = min(max(t, 0.0), 1.0) - 1
    return t * t * ((s + 1) * t + s) + 1


def ease_in_out(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 0.5 - 0.5 * math.cos(math.pi * t)


# ---------------------------------------------------------------- typography
@lru_cache(maxsize=16)
def font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_FALLBACKS:
        if Path(path).exists():
            return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)
    raise FileNotFoundError("Arabic font missing: install fonts-noto-core")


def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if f.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


@lru_cache(maxsize=256)
def text_card(text: str, size: int, fill: tuple = (255, 255, 255, 236), color: tuple = INK, max_w: int = 820) -> Image.Image:
    """Rounded card with shaped, right-to-left Arabic text (HarfBuzz via raqm)."""
    f = font(size)
    lines = wrap(text, f, max_w)
    lh = int(size * 1.55)
    widths = [int(f.getlength(ln)) for ln in lines]
    cw, chh = max(widths) + 80, lh * len(lines) + 40
    img = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, cw - 1, chh - 1), radius=36, fill=fill)
    for i, ln in enumerate(lines):
        d.text((cw // 2, 20 + i * lh + lh // 2), ln, font=f, fill=color, anchor="mm", direction="rtl")
    return img


# ---------------------------------------------------------------- backgrounds
def _gradient(top, bottom, w=W, h=H) -> Image.Image:
    a = np.linspace(0, 1, h)[:, None, None]
    arr = np.array(top)[None, None, :] * (1 - a) + np.array(bottom)[None, None, :] * a
    return Image.fromarray(np.repeat(arr, w, axis=1).astype(np.uint8), "RGB")


@lru_cache(maxsize=8)
def background(kind: str) -> Image.Image:
    """Pre-rendered 8 % larger than the frame so the camera can push in without edges."""
    bw, bh = int(W * 1.08), int(H * 1.08)
    rng = np.random.default_rng({"meadow": 11, "space": 42, "workshop": 7, "ocean": 23}.get(kind, 1))
    if kind == "meadow":
        img = _gradient((150, 214, 255), (228, 246, 255), bw, bh)
        d = ImageDraw.Draw(img)
        d.ellipse((bw - 330, 120, bw - 130, 320), fill=(255, 221, 102))
        for cx, cy, s in ((220, 300, 1.0), (760, 520, 0.8), (420, 720, 0.6)):
            for dx, dy, r in ((0, 0, 70), (70, -20, 85), (150, 0, 65)):
                d.ellipse((cx + dx * s - r * s, cy + dy * s - r * s, cx + dx * s + r * s, cy + dy * s + r * s), fill="white")
        d.ellipse((-300, 1150, 900, 1900), fill=(140, 209, 120))
        d.ellipse((350, 1200, 1600, 2000), fill=(118, 192, 98))
        d.rectangle((0, 1480, bw, bh), fill=(106, 178, 88))
        for _ in range(40):
            x, y = int(rng.integers(0, bw)), int(rng.integers(1500, bh))
            c = [(255, 143, 171), (255, 210, 63), (255, 255, 255)][int(rng.integers(0, 3))]
            d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=c)
    elif kind == "space":
        img = _gradient((27, 42, 73), (70, 52, 120), bw, bh)
        d = ImageDraw.Draw(img)
        for _ in range(160):
            x, y, r = int(rng.integers(0, bw)), int(rng.integers(0, bh)), float(rng.uniform(1.5, 4))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 250, 230))
        d.ellipse((-200, 1450, bw + 200, 2300), fill=(120, 110, 170))
        for x, y, r in ((200, 1560, 40), (640, 1620, 55), (900, 1530, 30)):
            d.ellipse((x - r, y - r // 2, x + r, y + r // 2), fill=(98, 88, 150))
    elif kind == "workshop":
        img = _gradient((255, 236, 210), (255, 214, 170), bw, bh)
        d = ImageDraw.Draw(img)
        for y in (300, 620):
            d.rounded_rectangle((60, y, 520, y + 26), 10, fill=(176, 120, 80))
            for i, c in enumerate(((46, 196, 182), (255, 159, 28), (184, 161, 227))):
                d.rounded_rectangle((90 + i * 140, y - 110, 190 + i * 140, y), 14, fill=c)
        for cx, cy, r in ((880, 380, 110), (760, 560, 70)):
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(176, 120, 80), width=22)
            d.ellipse((cx - r * 0.3, cy - r * 0.3, cx + r * 0.3, cy + r * 0.3), fill=(176, 120, 80))
        d.rectangle((0, 1460, bw, bh), fill=(214, 163, 115))
        for x in range(0, bw, 180):
            d.line((x, 1460, x - 120, bh), fill=(196, 146, 100), width=6)
    elif kind == "ocean":
        img = _gradient((160, 220, 255), (40, 150, 210), bw, bh)
        d = ImageDraw.Draw(img)
        d.ellipse((140, 140, 320, 320), fill=(255, 221, 102))
        for i, y in enumerate(range(900, 1450, 90)):
            for x in range(-60, bw, 160):
                d.arc((x + (i % 2) * 80, y, x + 160 + (i % 2) * 80, y + 60), 200, 340, fill=(220, 245, 255), width=8)
        d.ellipse((-300, 1400, bw + 300, 2400), fill=(247, 221, 160))
        for _ in range(12):
            x, y = int(rng.integers(40, bw - 40)), int(rng.integers(1560, bh - 40))
            d.ellipse((x - 14, y - 10, x + 14, y + 10), fill=(255, 190, 160))
    else:
        raise ValueError(f"unknown background {kind}")
    return img


# ---------------------------------------------------------------- props
def draw_item(kind: str, size: int, color=None) -> Image.Image:
    ss = 2
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if kind == "apple":
        d.ellipse((s * 0.08, s * 0.2, s * 0.92, s * 0.98), fill=(230, 57, 70), outline=(150, 30, 45), width=ss * 4)
        d.ellipse((s * 0.25, s * 0.32, s * 0.4, s * 0.5), fill=(255, 150, 150))
        d.line((s * 0.5, s * 0.25, s * 0.55, s * 0.04), fill=(110, 70, 40), width=ss * 7)
        d.ellipse((s * 0.55, s * 0.02, s * 0.85, s * 0.2), fill=(88, 170, 80))
    elif kind == "star":
        pts = []
        for i in range(10):
            r = s * (0.48 if i % 2 == 0 else 0.2)
            a = -math.pi / 2 + i * math.pi / 5
            pts.append((s / 2 + r * math.cos(a), s / 2 + r * math.sin(a)))
        d.polygon(pts, fill=(255, 210, 63), outline=(220, 150, 20))
    elif kind == "block":
        d.rounded_rectangle(
            (s * 0.04, s * 0.04, s * 0.96, s * 0.96), radius=s * 0.14, fill=color or (46, 196, 182), outline=(43, 45, 66), width=ss * 5
        )
        d.rounded_rectangle((s * 0.18, s * 0.14, s * 0.5, s * 0.3), radius=s * 0.06, fill=(255, 255, 255, 120))
    elif kind == "planet":
        c = tuple(color or (255, 159, 28))
        d.ellipse((s * 0.1, s * 0.1, s * 0.9, s * 0.9), fill=c)
        d.ellipse((s * 0.22, s * 0.2, s * 0.42, s * 0.38), fill=tuple(min(255, v + 50) for v in c[:3]))
    else:
        raise ValueError(kind)
    return img.resize((size, size), Image.LANCZOS)


def _paste_center(base: Image.Image, img: Image.Image, cx: float, cy: float, scale: float = 1.0, alpha=1.0):
    if scale <= 0.01 or alpha <= 0:
        return
    if abs(scale - 1) > 1e-3:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.BILINEAR)
    if alpha < 1:
        img = img.copy()
        img.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    base.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))


def draw_visual(frame: Image.Image, visual: dict, t: float, scene_dur: float, reveal: list[float]):
    """Scene props. `reveal` holds the times (s, scene-relative) at which items pop in."""
    kind = visual.get("type")
    y0, y1 = SAFE["visual"]
    cy = (y0 + y1) / 2
    if kind == "count":
        n = int(visual["n"])
        size = 150 if n <= 5 else 120
        cols = min(n, 5)
        for i in range(n):
            ti = reveal[i] if i < len(reveal) else 0
            k = ease_out_back((t - ti) / 0.4)
            if t < ti:
                continue
            row, col = divmod(i, cols)
            x = W / 2 + (col - (cols - 1) / 2) * (size + 24)
            y = y0 + 60 + row * (size + 30)
            _paste_center(frame, draw_item(visual.get("item", "apple"), size), x, y + size / 2, k)
        shown = sum(1 for ti in reveal[:n] if t >= ti)
        if shown:
            num = text_card(str(shown).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")) + f"  {shown}", 110, (255, 210, 63, 240))
            _paste_center(frame, num, W / 2, y0 + 60 + ((n - 1) // cols + 1) * (size + 30) + 70)
    elif kind == "planets":
        items = visual["items"]
        for i, it in enumerate(items):
            ti = reveal[i] if i < len(reveal) else 0
            if t < ti:
                continue
            k = ease_out_back((t - ti) / 0.5)
            x = W / 2 + (i - (len(items) - 1) / 2) * 290
            bob = 10 * math.sin(2 * math.pi * 0.4 * t + i)
            _paste_center(frame, draw_item("planet", it.get("size", 200), it["color"]), x, cy - 40 + bob, k)
            _paste_center(frame, text_card(it["label"], 46, (255, 255, 255, 220)), x, cy + 150, min(1, k))
    elif kind == "tower":
        n = int(visual["n"])
        colors = [(46, 196, 182), (255, 159, 28), (184, 161, 227), (230, 57, 70), (255, 210, 63), (88, 170, 80)]
        tx = visual.get("_x", W / 2)
        top = y1 + 40  # table top; the table stands behind the characters
        d = ImageDraw.Draw(frame)
        d.rectangle((tx - 140, top + 20, tx - 116, top + 420), fill=(150, 98, 62))
        d.rectangle((tx + 116, top + 20, tx + 140, top + 420), fill=(150, 98, 62))
        d.rounded_rectangle((tx - 175, top, tx + 175, top + 34), 12, fill=(176, 120, 80), outline=(120, 80, 50), width=4)
        for i in range(n):
            ti = reveal[i] if i < len(reveal) else 0
            if t < ti:
                continue
            p = ease_out_back((t - ti) / 0.45)
            y_target = top - 48 - i * 92
            y = y_target - (1 - p) * 160
            _paste_center(frame, draw_item("block", 96, colors[i % 6]), tx + (-1) ** i * 6, y)
    elif kind == "title":
        k = ease_out_back(t / 0.6)
        _paste_center(frame, draw_item("star", 180), W / 2 - 230, cy, k)
        _paste_center(frame, draw_item("star", 140), W / 2 + 240, cy - 60, k)


# ---------------------------------------------------------------- characters
def char_state(
    name: str, slot_x: float, t: float, scene_t0: float, line: dict | None, mouth: str, first_scene: bool, enter_from: int
) -> tuple:
    """Returns (x, y, sx, sy, pose, eyes, mouth) for one frame."""
    phase = {"nuri": 0.0, "zizo": 1.7, "tota": 3.1}.get(name, 0)
    local = t - scene_t0
    x = slot_x
    if first_scene:  # entrance: anticipation + overshoot, settles (follow-through)
        k = ease_out_back(local / 0.7)
        x = slot_x + (1 - k) * enter_from * 700
    breath = 1 + 0.018 * math.sin(2 * math.pi * 0.7 * t + phase)
    sx, sy, y = 1 / breath, breath, SAFE["baseline"]
    pose, eyes = "idle", "open"
    if line:
        pose = line.get("pose", "idle")
        lt = t - line["_start"]
        if line.get("emotion") == "happy":
            eyes = "happy"
        if line.get("action") == "jump" and 0 <= lt < 0.6:
            u = lt / 0.6
            if u < 0.15:  # anticipation squash
                sq = 1 - 0.12 * math.sin(math.pi * u / 0.15)
                sx, sy = 1 / sq, sq
            else:
                v = (u - 0.15) / 0.85
                y -= 150 * math.sin(math.pi * v)
                st = 1 + 0.08 * math.cos(math.pi * v)
                sx, sy = 1 / st, st
        else:
            y -= abs(math.sin(2 * math.pi * 1.6 * lt)) * 10  # talk bounce
    else:
        mouth = "smile"
    blink_t = (t + phase) % 3.4
    if blink_t < 0.12 and eyes == "open":
        eyes = "closed"
    return x, y, sx, sy, pose, eyes, mouth


def paste_character(frame: Image.Image, name: str, x, y, sx, sy, pose, eyes, mouth, scale=0.9, flip=False):
    spr = draw_character(name, pose, eyes, mouth)
    if flip:
        spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
    w, h = int(CW * scale * sx), int(CH * scale * sy)
    spr = spr.resize((w, h), Image.BILINEAR)
    shadow = Image.new("RGBA", (int(w * 0.8), 40), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((0, 0, shadow.width - 1, 39), fill=(0, 0, 0, 55))
    lift = max(0, SAFE["baseline"] - y)
    sc = max(0.5, 1 - lift / 400)
    _paste_center(frame, shadow, x, SAFE["baseline"] - 6, sc)
    frame.alpha_composite(spr, (int(x - w / 2), int(y - h)))


# ---------------------------------------------------------------- full render
def render(timeline: dict, out_video: Path, audio_wav: Path, preview_dir: Path | None = None) -> dict:
    """timeline = {'duration', 'title', 'scenes':[{t0,t1,bg,cast,visual,reveal,lines:[{_start,_end,who,caption,mouths}]}]}"""
    total_frames = int(math.ceil(timeline["duration"] * FPS))
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(audio_wav),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-profile:v",
        "high",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-ar",
        "44100",
        "-af",
        "acompressor=threshold=-20dB:ratio=4:attack=5:release=150,alimiter=limit=0.8,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-movflags",
        "+faststart",
        "-shortest",
        str(out_video),
    ]
    out_video.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    seen: set[str] = set()
    prev_last = None
    previews = []
    try:
        for fi in range(total_frames):
            t = fi / FPS
            sc = next((s for s in timeline["scenes"] if s["t0"] <= t < s["t1"]), timeline["scenes"][-1])
            frame = render_frame(sc, t, timeline, seen)
            if prev_last is not None and t - sc["t0"] < 0.3:  # soft crossfade, never a flash
                frame = Image.blend(prev_last, frame, (t - sc["t0"]) / 0.3)
            if sc["t1"] - t <= 1 / FPS + 1e-6:
                prev_last = frame
            proc.stdin.write(frame.tobytes())
            if preview_dir is not None and abs(t - (sc["t0"] + sc["t1"]) / 2) < 0.5 / FPS:
                preview_dir.mkdir(parents=True, exist_ok=True)
                p = preview_dir / f"frame_{fi:05d}.jpg"
                frame.resize((360, 640)).save(p, quality=85)
                previews.append(str(p))
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with code {rc}")
    return {"frames": total_frames, "previews": previews}


def render_frame(sc: dict, t: float, timeline: dict, seen: set) -> Image.Image:
    local = t - sc["t0"]
    dur = sc["t1"] - sc["t0"]
    bg = background(sc["bg"])
    zoom = 1.0 + 0.035 * ease_in_out(local / max(dur, 0.1))  # slow push-in
    cw, chh = int(W * 1.08 / zoom), int(H * 1.08 / zoom)
    ox = (bg.width - cw) // 2
    oy = (bg.height - chh) // 2
    frame = bg.crop((ox, oy, ox + cw, oy + chh)).resize((W, H), Image.BILINEAR).convert("RGBA")
    cast = sc["cast"]
    visual = dict(sc.get("visual", {}))
    solo_aside = len(cast) == 1 and visual.get("type") in ("tower", "count", "planets")
    if solo_aside:  # staging: one character steps aside so the prop is not hidden
        visual["_x"] = 730
    draw_visual(frame, visual, local, dur, sc.get("reveal", []))
    line = next((ln for ln in sc["lines"] if ln["_start"] <= t < ln["_end"]), None)
    slots = {1: [320 if solo_aside else W / 2], 2: [290, 790], 3: [220, 540, 860]}[len(cast)]
    order = sorted(range(len(cast)), key=lambda i: line is not None and cast[i] == line["who"])
    for i in order:
        name = cast[i]
        first = name in sc.get("enter", [])
        mouth = "smile"
        if line and line["who"] == name:
            fi = int((t - line["_start"]) * FPS)
            m = line.get("mouths", [])
            mouth = m[fi] if fi < len(m) else "smile"
        x, y, sx, sy, pose, eyes, mouth = char_state(
            name, slots[i], t, sc["t0"], line if line and line["who"] == name else None, mouth, first, -1 if slots[i] < W / 2 else 1
        )
        paste_character(
            frame, name, x, y, sx, sy, pose, eyes, mouth, scale=1.2 if len(cast) <= 2 else 0.98, flip=slots[i] > W / 2 and len(cast) > 1
        )
    # overlay text (not affected by camera)
    title = text_card(timeline["title"], 58, (255, 255, 255, 225))
    _paste_center(frame, title, W / 2, SAFE["y_title"] + title.height / 2)
    if line and line.get("caption"):
        k = min(1.0, (t - line["_start"]) / 0.2)
        cap = text_card(line["caption"], 62, (43, 45, 66, 225), (255, 255, 255))
        _paste_center(frame, cap, W / 2, SAFE["y_caption"] + 20 + cap.height / 2, 1.0, k)
    return frame.convert("RGB")


def thumbnail(timeline: dict, path: Path) -> Path:
    sc = timeline["scenes"][min(1, len(timeline["scenes"]) - 1)]
    fr = render_frame(sc, sc["t1"] - 0.05, timeline, set())
    fr.filter(ImageFilter.SMOOTH).save(path, quality=92)
    return path
