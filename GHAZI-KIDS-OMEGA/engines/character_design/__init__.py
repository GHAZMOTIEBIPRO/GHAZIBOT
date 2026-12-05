"""Original GHAZI KIDS characters, drawn procedurally (no third-party art).

Every sprite is built from the same parametric parts, so a character looks identical in every
video (character consistency comes from code, not from a generative model). Sprites are drawn
2x supersampled and downsampled for smooth edges, then cached.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from engines.common import ASSETS, save_json

SS = 2                  # supersampling factor
CW, CH = 440, 560       # final sprite size (px at 1080x1920)
INK = "#2B2D42"
POSES = ("idle", "wave", "cheer")
EYES = ("open", "closed", "happy")
MOUTHS = ("smile", "open", "wide")

BIBLE = {
    "nuri": {
        "name_ar": "نوري", "name_en": "Nuri", "species": "small curious robot",
        "personality": ["curious", "kind", "asks good questions", "never gives up"],
        "palette": {"body": "#2EC4B6", "outline": "#1A8F84", "screen": "#FFF8E7",
                    "accent": "#FF9F1C", "bulb": "#FFD23F", "ink": INK},
        "proportions": "2.2 heads tall; rounded-square body = head; antenna 0.25 body height",
        "face": "big oval eyes with one white highlight on a cream screen; simple arc mouth",
        "clothing": "none; orange heart button on belly",
        "voice": {"engine": "espeak-ng", "voice": "ar", "pitch": 72, "speed": 150},
        "movement": "bouncy, quick hops, antenna bulb follows through after stops",
        "environment": "garden, workshop, space",
        "age_rules": "models curiosity and asking adults for help; never does risky stunts",
    },
    "zizo": {
        "name_ar": "زيزو", "name_en": "Zizo", "species": "inventor rabbit",
        "personality": ["inventive", "energetic", "shares ideas", "learns from mistakes"],
        "palette": {"head": "#F3EEFF", "body": "#B8A1E3", "outline": "#7E6BB8",
                    "inner_ear": "#FFB3C6", "goggles": "#FFB703", "ink": INK},
        "proportions": "2.5 heads tall with ears; ears 0.8 head height",
        "face": "big oval eyes, pink nose, pink cheeks; amber goggles on forehead",
        "clothing": "lavender overalls, goggles",
        "voice": {"engine": "espeak-ng", "voice": "ar", "pitch": 60, "speed": 165},
        "movement": "fast, springy; ears lag behind head turns (follow-through)",
        "environment": "workshop, meadow",
        "age_rules": "builds safe things with blocks/paper; tools only with an adult",
    },
    "tota": {
        "name_ar": "توتا", "name_en": "Tota", "species": "wise gentle turtle",
        "personality": ["calm", "patient", "explains simply", "encouraging"],
        "palette": {"skin": "#A8E6A1", "shell": "#3D8B37", "shell_light": "#6BBF59",
                    "outline": "#2E6B2A", "glasses": "#8B5E3C", "ink": INK},
        "proportions": "wide and low; head 0.45 of shell width",
        "face": "round eyes behind round brown glasses; soft smile",
        "clothing": "round glasses",
        "voice": {"engine": "espeak-ng", "voice": "ar", "pitch": 35, "speed": 125},
        "movement": "slow, smooth, small nods; anticipation before every move",
        "environment": "ocean, meadow, space",
        "age_rules": "calm role model; resolves conflicts with words",
    },
}

CONSISTENCY_RULES = [
    "Use only the palette hex values in the bible; no recolouring per video.",
    "Sprites come only from draw_character(); never redraw a character by hand.",
    "Eyes stay level and the same size; expressions change eyes/mouth only.",
    "Squash/stretch keeps volume: sx * sy stays within 0.95..1.05.",
    "Characters never appear smaller than 300 px tall on a 1080x1920 frame (mobile legibility).",
]


def _eyes(d: ImageDraw.ImageDraw, centers, kind: str, rx=34, ry=44):
    for cx, cy in centers:
        if kind == "open":
            d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=INK)
            d.ellipse((cx - rx * 0.1, cy - ry * 0.65, cx + rx * 0.45, cy - ry * 0.1), fill="white")
        elif kind == "closed":
            d.arc((cx - rx, cy - ry * 0.4, cx + rx, cy + ry * 0.6), 200, 340, fill=INK, width=12)
        else:  # happy ^^
            d.arc((cx - rx, cy - ry * 0.3, cx + rx, cy + ry * 1.1), 200, 340, fill=INK, width=14)


def _mouth(d: ImageDraw.ImageDraw, cx, cy, kind: str, s=1.0):
    if kind == "smile":
        d.arc((cx - 46 * s, cy - 34 * s, cx + 46 * s, cy + 26 * s), 20, 160, fill=INK, width=int(12 * s))
    elif kind == "open":
        d.ellipse((cx - 28 * s, cy - 14 * s, cx + 28 * s, cy + 30 * s), fill="#7A1F2B")
        d.ellipse((cx - 16 * s, cy + 10 * s, cx + 16 * s, cy + 28 * s), fill="#FF8FA3")
    else:
        d.ellipse((cx - 42 * s, cy - 22 * s, cx + 42 * s, cy + 44 * s), fill="#7A1F2B")
        d.ellipse((cx - 24 * s, cy + 18 * s, cx + 24 * s, cy + 42 * s), fill="#FF8FA3")


def _limb(d, a, b, color, width=46):
    d.line((a, b), fill=color, width=width)
    r = width / 2
    for x, y in (a, b):
        d.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _arms(d, pose, left, right, color, hand=None):
    (lx, ly), (rx, ry) = left, right
    ends = {
        "idle": ((lx - 80, ly + 140), (rx + 80, ry + 140)),
        "wave": ((lx - 80, ly + 140), (rx + 110, ry - 170)),
        "cheer": ((lx - 110, ly - 170), (rx + 110, ry - 170)),
    }[pose]
    _limb(d, left, ends[0], color)
    _limb(d, right, ends[1], color)
    if hand:
        for x, y in ends:
            d.ellipse((x - 34, y - 34, x + 34, y + 34), fill=hand)


def _nuri(d, pose, eyes, mouth):
    p = BIBLE["nuri"]["palette"]
    _limb(d, (350, 900), (350, 1010), p["outline"], 70)
    _limb(d, (530, 900), (530, 1010), p["outline"], 70)
    _arms(d, pose, (190, 640), (690, 640), p["outline"], hand=p["accent"])
    d.line((440, 210, 440, 110), fill=p["outline"], width=16)
    d.ellipse((400, 40, 480, 120), fill=p["bulb"], outline=p["accent"], width=8)
    d.rounded_rectangle((160, 200, 720, 920), radius=150, fill=p["body"], outline=p["outline"], width=12)
    d.rounded_rectangle((230, 290, 650, 630), radius=100, fill=p["screen"], outline=p["outline"], width=8)
    _eyes(d, ((360, 430), (520, 430)), eyes)
    _mouth(d, 440, 545, mouth)
    d.ellipse((395, 720, 485, 810), fill=p["accent"], outline=p["outline"], width=6)


def _zizo(d, pose, eyes, mouth):
    p = BIBLE["zizo"]["palette"]
    d.ellipse((265, 10, 395, 400), fill=p["head"], outline=p["outline"], width=10)
    d.ellipse((485, 10, 615, 400), fill=p["head"], outline=p["outline"], width=10)
    d.ellipse((300, 60, 360, 340), fill=p["inner_ear"])
    d.ellipse((520, 60, 580, 340), fill=p["inner_ear"])
    _limb(d, (360, 930), (340, 1030), p["outline"], 66)
    _limb(d, (520, 930), (540, 1030), p["outline"], 66)
    _arms(d, pose, (300, 700), (580, 700), p["body"], hand=p["head"])
    d.ellipse((260, 600, 620, 990), fill=p["body"], outline=p["outline"], width=12)
    d.ellipse((350, 720, 530, 900), fill=p["head"])
    d.ellipse((210, 250, 670, 660), fill=p["head"], outline=p["outline"], width=12)
    d.line((220, 330, 660, 330), fill="#5C4D99", width=18)
    for cx in (350, 530):
        d.ellipse((cx - 52, 280, cx + 52, 384), fill=p["goggles"], outline="#5C4D99", width=10)
        d.ellipse((cx - 20, 300, cx + 4, 324), fill="white")
    _eyes(d, ((370, 465), (510, 465)), eyes, 30, 38)
    d.ellipse((310, 520, 350, 548), fill=p["inner_ear"])
    d.ellipse((530, 520, 570, 548), fill=p["inner_ear"])
    d.polygon(((420, 515), (460, 515), (440, 538)), fill="#FF6F91")
    _mouth(d, 440, 575, mouth, 0.85)


def _tota(d, pose, eyes, mouth):
    p = BIBLE["tota"]["palette"]
    for x, y in ((260, 930), (620, 930)):
        d.ellipse((x - 70, y - 60, x + 70, y + 70), fill=p["skin"], outline=p["outline"], width=10)
    _arms(d, pose, (220, 720), (660, 720), p["skin"], hand=p["skin"])
    d.ellipse((140, 480, 740, 1000), fill=p["shell"], outline=p["outline"], width=14)
    for cx, cy in ((440, 640), (300, 740), (580, 740), (440, 860), (300, 880), (580, 880)):
        r = 64
        pts = [(cx + r * c, cy + r * s) for c, s in ((1, 0), (.5, .87), (-.5, .87), (-1, 0), (-.5, -.87), (.5, -.87))]
        d.polygon(pts, fill=p["shell_light"], outline=p["outline"])
    d.ellipse((260, 140, 620, 500), fill=p["skin"], outline=p["outline"], width=12)
    _eyes(d, ((380, 310), (500, 310)), eyes, 28, 36)
    for cx in (380, 500):
        d.ellipse((cx - 56, 254, cx + 56, 366), outline=p["glasses"], width=12)
    d.line((436, 300, 444, 300), fill=p["glasses"], width=12)
    _mouth(d, 440, 410, mouth, 0.8)


DRAWERS = {"nuri": _nuri, "zizo": _zizo, "tota": _tota}


@lru_cache(maxsize=256)
def draw_character(name: str, pose: str = "idle", eyes: str = "open", mouth: str = "smile") -> Image.Image:
    if name not in DRAWERS or pose not in POSES or eyes not in EYES or mouth not in MOUTHS:
        raise ValueError(f"unknown sprite {name}/{pose}/{eyes}/{mouth}")
    img = Image.new("RGBA", (CW * SS, CH * SS), (0, 0, 0, 0))
    DRAWERS[name](ImageDraw.Draw(img), pose, eyes, mouth)
    return img.resize((CW, CH), Image.LANCZOS)


def export_reference_sheets(out_dir: Path | None = None) -> list[Path]:
    """Model sheets: every pose x expression, plus mirrored view, and the bible JSON."""
    out_dir = Path(out_dir or ASSETS / "characters")
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in DRAWERS:
        combos = [(p, e, m) for p in POSES for e, m in (("open", "smile"), ("happy", "wide"), ("closed", "open"))]
        sheet = Image.new("RGB", (CW * 3, CH * 4), "#FDF6EC")
        for i, (p, e, m) in enumerate(combos):
            spr = draw_character(name, p, e, m)
            sheet.paste(spr, ((i % 3) * CW, (i // 3) * CH), spr)
        mirror = draw_character(name).transpose(Image.FLIP_LEFT_RIGHT)
        sheet.paste(mirror, (CW, 3 * CH), mirror)
        path = out_dir / f"{name}_model_sheet.png"
        sheet.save(path, optimize=True)
        save_json(out_dir / f"{name}_bible.json", {**BIBLE[name], "consistency_rules": CONSISTENCY_RULES,
                                                   "sprite_api": "draw_character(name, pose, eyes, mouth)",
                                                   "poses": POSES, "eyes": EYES, "mouths": MOUTHS})
        paths.append(path)
    return paths
