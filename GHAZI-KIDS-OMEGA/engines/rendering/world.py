"""Layered side-view worlds for the Creative Director's shots (Phase IV). All art drawn here from primitives.

A world is a wide strip (x in XMIN..XMAX, ground line at GY) split into depth layers. The camera moves every
layer with its own parallax factor, so a pan reads as depth instead of sliding a flat picture.
  sky (fixed) -> far (0.25) -> mid (0.6) -> ground (1.0: track, actors, hero) -> fg (1.35: grass in front).
"""
from __future__ import annotations

import random

from engines.character_design import INK

GY = 1000            # world ground line (rails sit on it)
FRONT_Y = 1150       # feet of actors standing in front of the track
XMIN, XMAX = -2800, 4600
SY = 1350            # screen y of the world ground line (action sits in the middle band, under the captions)
PARALLAX = {"far": 0.25, "mid": 0.6, "ground": 1.0, "fg": 1.35}
O = f'stroke="{INK}" stroke-width="5" stroke-linejoin="round"'

TIMES = {  # sky top, sky bottom, sun, far hills, near hills, ground, light overlay
    "morning": ("#8FD3FF", "#E8F7FF", "#FFE066", "#A8D99C", "#8CCB7A", "#79B95F", None),
    "noon": ("#6EC6FF", "#D6F0FF", "#FFD23F", "#9BD18C", "#7DC06A", "#6DAE55", None),
    "sunset": ("#FF9E7A", "#FFE1A8", "#FF6B4A", "#C99A8B", "#A8907A", "#8E9F5C", "rgba(255,140,60,.10)"),
    "rain": ("#8E9AAF", "#CBD2DC", None, "#8FA59A", "#7D9A86", "#6E8F64", "rgba(60,70,90,.10)"),
}
SETS = {  # named sets used by scripts; the director checks that a story uses more than one
    "station": {"far": "hills", "mid": ["station", "trees"], "rails": True, "fg": "grass"},
    "hills": {"far": "mountains", "mid": ["trees"], "rails": True, "fg": "flowers"},
    "bridge": {"far": "hills", "mid": ["trees"], "rails": True, "river": (1500, 2300), "fg": "grass"},
    "garden": {"far": "hills", "mid": ["house", "fence"], "rails": False, "fg": "flowers", "beds": True},
    "forest": {"far": "mountains", "mid": ["forest"], "rails": False, "fg": "grass", "path": True},
    "park": {"far": "hills", "mid": ["trees", "bench"], "rails": False, "fg": "grass", "puddles": True},
}


def _rng(name):
    return random.Random(sum(map(ord, name)) * 7919)


def sky(time: str) -> str:
    top, bot, sun, *_ = TIMES[time]
    s = f'<div class="sky" style="background:linear-gradient({top},{bot})"></div>'
    if sun:
        s += f'<div class="sun" style="background:{sun}"></div>'
    return s


def far(set_: str, time: str) -> str:
    c = TIMES[time]
    r = _rng(set_ + "far")
    out = []
    if SETS[set_]["far"] == "mountains":
        for i in range(-3, 12):
            x, h = i * 420 + r.randint(-60, 60), r.randint(380, 560)
            out.append(f'<polygon points="{x - 380},{GY + 40} {x},{GY - h} {x + 380},{GY + 40}" fill="{c[3]}"/>'
                       f'<polygon points="{x - 95},{GY - h * .75} {x},{GY - h} {x + 95},{GY - h * .75}" fill="#FFFFFF" opacity=".7"/>')
    else:
        for i in range(-3, 12):
            x = i * 480 + r.randint(-80, 80)
            out.append(f'<ellipse cx="{x}" cy="{GY + 60}" rx="{r.randint(420, 560)}" ry="{r.randint(230, 330)}" fill="{c[3]}"/>')
    for i in range(-2, 10):  # nearer hill band
        x = i * 560 + r.randint(-90, 90)
        out.append(f'<ellipse cx="{x}" cy="{GY + 110}" rx="{r.randint(380, 480)}" ry="{r.randint(150, 210)}" fill="{c[4]}"/>')
    return _svg(out)


def _tree(x, y, s, r):
    return (f'<rect x="{x - 16 * s}" y="{y - 150 * s}" width="{32 * s}" height="{150 * s}" rx="8" fill="#8D5B3B" {O}/>'
            f'<circle cx="{x}" cy="{y - 210 * s}" r="{95 * s}" fill="{r.choice(["#52B788", "#40916C", "#74C69D"])}" {O}/>'
            f'<circle cx="{x - 70 * s}" cy="{y - 160 * s}" r="{60 * s}" fill="#52B788" {O}/>'
            f'<circle cx="{x + 72 * s}" cy="{y - 165 * s}" r="{58 * s}" fill="#40916C" {O}/>')


def mid(set_: str, time: str) -> str:
    spec, r, out = SETS[set_], _rng(set_ + "mid"), []
    y = GY - 70
    for kind in spec["mid"]:
        if kind == "trees":
            for x in range(XMIN + 200, XMAX, 520):
                out.append(_tree(x + r.randint(-120, 120), y, r.uniform(.7, 1.0), r))
        elif kind == "forest":
            for x in range(XMIN + 100, XMAX, 230):
                out.append(_tree(x + r.randint(-60, 60), y + r.randint(-30, 10), r.uniform(.8, 1.25), r))
        elif kind == "station":
            x = 1150
            out.append(f'<rect x="{x}" y="{y - 330}" width="520" height="330" rx="10" fill="#F4A261" {O}/>'
                       f'<polygon points="{x - 40},{y - 330} {x + 260},{y - 470} {x + 560},{y - 330}" fill="#E63946" {O}/>'
                       f'<rect x="{x + 210}" y="{y - 190}" width="100" height="190" rx="8" fill="#8D5B3B" {O}/>'
                       f'<rect x="{x + 50}" y="{y - 250}" width="110" height="90" rx="10" fill="#BDE0FE" {O}/>'
                       f'<rect x="{x + 360}" y="{y - 250}" width="110" height="90" rx="10" fill="#BDE0FE" {O}/>'
                       f'<circle cx="{x + 260}" cy="{y - 390}" r="38" fill="#FFFFFF" {O}/>'
                       f'<line x1="{x + 260}" y1="{y - 390}" x2="{x + 260}" y2="{y - 415}" stroke="{INK}" stroke-width="5"/>'
                       f'<line x1="{x + 260}" y1="{y - 390}" x2="{x + 278}" y2="{y - 390}" stroke="{INK}" stroke-width="5"/>')
        elif kind == "house":
            x = 900
            out.append(f'<rect x="{x}" y="{y - 300}" width="420" height="300" rx="10" fill="#FFE8D6" {O}/>'
                       f'<polygon points="{x - 40},{y - 300} {x + 210},{y - 450} {x + 460},{y - 300}" fill="#B5838D" {O}/>'
                       f'<rect x="{x + 165}" y="{y - 170}" width="90" height="170" rx="8" fill="#6D597A" {O}/>'
                       f'<rect x="{x + 40}" y="{y - 230}" width="90" height="80" rx="8" fill="#BDE0FE" {O}/>'
                       f'<rect x="{x + 290}" y="{y - 230}" width="90" height="80" rx="8" fill="#BDE0FE" {O}/>')
            out.append(_tree(x - 260, y, .9, r) + _tree(x + 700, y, .8, r))
        elif kind == "fence":
            for x in range(XMIN, XMAX, 90):
                out.append(f'<rect x="{x}" y="{y - 120}" width="26" height="125" rx="6" fill="#FFF3E0" {O}/>')
            out.append(f'<rect x="{XMIN}" y="{y - 95}" width="{XMAX - XMIN}" height="18" fill="#FFF3E0" {O}/>')
        elif kind == "bench":
            x = 1300
            out.append(f'<rect x="{x}" y="{y - 110}" width="300" height="26" rx="8" fill="#B07850" {O}/>'
                       f'<rect x="{x}" y="{y - 180}" width="300" height="22" rx="8" fill="#B07850" {O}/>'
                       f'<rect x="{x + 30}" y="{y - 90}" width="20" height="90" fill="#785032"/>'
                       f'<rect x="{x + 250}" y="{y - 90}" width="20" height="90" fill="#785032"/>')
    return _svg(out)


def ground(set_: str, time: str) -> str:
    spec, c, r = SETS[set_], TIMES[time], _rng(set_ + "ground")
    out = [f'<rect x="{XMIN}" y="{GY - 70}" width="{XMAX - XMIN}" height="1600" fill="{c[5]}"/>']
    if spec.get("path"):
        out.append(f'<rect x="{XMIN}" y="{FRONT_Y - 60}" width="{XMAX - XMIN}" height="120" rx="40" fill="#E9C46A" opacity=".8"/>')
    if spec.get("beds"):
        for x in range(XMIN + 200, XMAX, 700):
            out.append(f'<rect x="{x}" y="{GY - 40}" width="520" height="70" rx="30" fill="#8D5B3B" {O}/>')
    if spec.get("puddles"):
        for x in (300, 1500, 2700):
            out.append(f'<ellipse cx="{x}" cy="{FRONT_Y + 40}" rx="150" ry="28" fill="#9ED8F5" opacity=".85"/>')
    river = spec.get("river")
    if river:
        a, b = river
        out.append(f'<rect x="{a}" y="{GY - 70}" width="{b - a}" height="1600" fill="#4CC9F0"/>'
                   + "".join(f'<path d="M{x},{GY + 220 + k * 160} q40,-22 80,0" stroke="#FFFFFF" stroke-width="8" fill="none" opacity=".7"/>'
                             for k in range(4) for x in range(a + 60, b - 80, 220)))
        for x in range(a, b, 200):  # bridge arches under the deck
            out.append(f'<path d="M{x},{GY + 260} Q{x + 100},{GY + 60} {x + 200},{GY + 260}" fill="none" stroke="#9C6644" stroke-width="26"/>')
        out.append(f'<rect x="{a - 40}" y="{GY + 6}" width="{b - a + 80}" height="44" fill="#B07850" {O}/>')
    if spec.get("rails"):
        out.append("".join(f'<rect x="{x}" y="{GY + 2}" width="44" height="18" rx="4" fill="#7F5539"/>' for x in range(XMIN, XMAX, 80)))
        out.append(f'<rect x="{XMIN}" y="{GY - 10}" width="{XMAX - XMIN}" height="14" rx="5" fill="#6C757D" {O}/>')
    if spec["mid"] and "station" in spec["mid"]:
        out.append(f'<rect x="{-80}" y="{GY - 300}" width="22" height="300" fill="#6C757D" {O}/>'
                   f'<rect x="{-190}" y="{GY - 380}" width="240" height="96" rx="14" fill="#FFFFFF" {O}/>'
                   f'<text x="{-70}" y="{GY - 316}" font-size="54" text-anchor="middle" fill="{INK}" font-family="Noto Naskh Arabic">محطة</text>')
    for _ in range(60):  # small grass marks on the ground plane
        x, y = r.randint(XMIN, XMAX), r.randint(GY + 60, GY + 700)
        out.append(f'<path d="M{x},{y} l8,-22 l8,22" stroke="#4F8F3A" stroke-width="5" fill="none"/>')
    return _svg(out)


def fg(set_: str, time: str) -> str:
    r, out = _rng(set_ + "fg"), []
    for x in range(XMIN, XMAX, 150):
        x += r.randint(-40, 40)
        y = GY + 520 + r.randint(0, 90)
        if SETS[set_]["fg"] == "flowers" and r.random() < .5:
            col = r.choice(["#FF8FA3", "#FFD23F", "#FFFFFF", "#B8A1E3"])
            out.append(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y - 70}" stroke="#40916C" stroke-width="8"/>'
                       + "".join(f'<circle cx="{x + dx}" cy="{y - 70 + dy}" r="16" fill="{col}" {O}/>' for dx, dy in ((-16, 0), (16, 0), (0, -16), (0, 16)))
                       + f'<circle cx="{x}" cy="{y - 70}" r="11" fill="#FFB703"/>')
        else:
            out.append(f'<path d="M{x - 40},{y} q20,-90 30,-10 q10,-110 22,0 q14,-80 30,10 z" fill="#52B788" {O}/>')
    return _svg(out)


def _svg(parts) -> str:
    return (f'<svg viewBox="{XMIN} 0 {XMAX - XMIN} {GY + 1600}" width="{XMAX - XMIN}" height="{GY + 1600}" '
            f'style="position:absolute;left:{XMIN}px;top:0;overflow:visible" xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg>')


def layer_transform(p: float, cx: float, z: float, w: int) -> tuple[float, float, float]:
    """(x, y, scale) of a layer with parallax p so that world point (cx, GY) lands on screen (w/2, SY)."""
    zp = 1 + (z - 1) * p
    return w / 2 - cx * p * zp, SY - GY * zp, zp


def to_screen(x: float, y: float, cx: float, z: float, w: int) -> tuple[float, float]:
    """Screen position of a ground-layer world point."""
    tx, ty, zp = layer_transform(1.0, cx, z, w)
    return x * zp + tx, y * zp + ty
