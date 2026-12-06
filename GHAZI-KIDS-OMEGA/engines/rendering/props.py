"""Original vector props for HyperFrames scenes, in the same flat, ink-outlined style as the characters.

prop_svg(kind, pid) -> inline <svg> (viewBox 0 0 200 200 unless noted). Parts that animate have ids:
  {pid}-wheel* (rotate), {pid}-smoke* (puff), {pid}-wingL/R (flap), {pid}-tail (wag), {pid}-flame (flicker),
  {pid}-glow (pulse), {pid}-string (sway). All drawn here from primitives: project-owned, no third-party art.
"""
from __future__ import annotations

from engines.character_design import INK

O = f'stroke="{INK}" stroke-width="5" stroke-linejoin="round"'


def _wheel(pid, i, cx, cy, r, rim="#3D405B", hub="#F4F1DE"):
    return (f'<g id="{pid}-wheel{i}" style="transform-origin:{cx}px {cy}px">'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{rim}" {O}/><circle cx="{cx}" cy="{cy}" r="{r * .45}" fill="{hub}"/>'
            f'<line x1="{cx - r * .8}" y1="{cy}" x2="{cx + r * .8}" y2="{cy}" stroke="{INK}" stroke-width="4"/>'
            f'<line x1="{cx}" y1="{cy - r * .8}" x2="{cx}" y2="{cy + r * .8}" stroke="{INK}" stroke-width="4"/></g>')


def _train(pid):
    smoke = "".join(f'<circle id="{pid}-smoke{i}" cx="{70 + i * 6}" cy="{30 - i * 14}" r="{12 + i * 4}" fill="#FFFFFF" opacity=".9"/>'
                    for i in range(3))
    return ("0 0 300 200", smoke +
            f'<rect x="55" y="40" width="30" height="40" rx="6" fill="#E63946" {O}/>'
            f'<rect x="30" y="75" width="170" height="70" rx="18" fill="#E63946" {O}/>'
            f'<rect x="185" y="45" width="85" height="100" rx="14" fill="#457B9D" {O}/>'
            f'<rect x="200" y="60" width="55" height="40" rx="10" fill="#BDE0FE" {O}/>'
            f'<circle cx="45" cy="105" r="14" fill="#FFD23F" {O}/>'
            f'<rect x="20" y="140" width="260" height="14" rx="7" fill="#3D405B"/>'
            + _wheel(pid, 0, 75, 160, 26) + _wheel(pid, 1, 150, 160, 26) + _wheel(pid, 2, 230, 160, 30))


def _wagon(pid):
    return ("0 0 240 200",
            f'<rect x="15" y="70" width="210" height="75" rx="16" fill="#2A9D8F" {O}/>'
            f'<rect x="35" y="85" width="50" height="35" rx="8" fill="#BDE0FE" {O}/><rect x="95" y="85" width="50" height="35" rx="8" fill="#BDE0FE" {O}/>'
            f'<rect x="155" y="85" width="50" height="35" rx="8" fill="#BDE0FE" {O}/>'
            f'<rect x="0" y="120" width="20" height="10" fill="{INK}"/>' + _wheel(pid, 0, 60, 158, 24) + _wheel(pid, 1, 180, 158, 24))


def _car(pid):
    return ("0 0 260 200",
            f'<path d="M30 140 Q30 95 70 92 L95 55 Q105 45 120 45 L175 45 Q190 45 198 58 L222 92 Q245 96 245 140 Z" fill="#FFB703" {O}/>'
            f'<path d="M105 60 L170 60 Q178 60 182 68 L198 92 L92 92 Z" fill="#BDE0FE" {O}/>'
            f'<line x1="140" y1="60" x2="140" y2="92" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="235" cy="115" r="9" fill="#FFF3B0" {O}/>' + _wheel(pid, 0, 75, 145, 26) + _wheel(pid, 1, 200, 145, 26))


def _balloon(pid, color="#E63946"):
    return ("0 0 200 300",
            f'<path id="{pid}-string" d="M100 175 Q85 220 105 260 Q118 285 100 300" fill="none" stroke="{INK}" stroke-width="4" '
            f'style="transform-origin:100px 175px"/>'
            f'<ellipse cx="100" cy="95" rx="72" ry="85" fill="{color}" {O}/><polygon points="90,178 110,178 100,165" fill="{color}" {O}/>'
            f'<ellipse cx="72" cy="62" rx="16" ry="26" fill="#FFFFFF" opacity=".55"/>')


def _ball(pid):
    return ("0 0 200 200",
            f'<g id="{pid}-spin" style="transform-origin:100px 100px"><circle cx="100" cy="100" r="80" fill="#F4F1DE" {O}/>'
            f'<path d="M100 20 A80 80 0 0 1 180 100 L100 100 Z" fill="#E63946"/><path d="M100 180 A80 80 0 0 1 20 100 L100 100 Z" fill="#457B9D"/>'
            f'<circle cx="100" cy="100" r="80" fill="none" {O}/></g>')


def _butterfly(pid):
    wing = '<ellipse cx="0" cy="0" rx="48" ry="62" fill="#C77DFF" {o}/><ellipse cx="0" cy="40" rx="30" ry="34" fill="#FFB5E8" {o}/>'
    return ("0 0 220 200",
            f'<g transform="translate(105,95)"><g id="{pid}-wingL" style="transform-origin:0px 0px"><g transform="translate(-45,0) rotate(-15)">'
            + wing.format(o=O) + f'</g></g><g id="{pid}-wingR" style="transform-origin:0px 0px"><g transform="translate(45,0) rotate(15)">'
            + wing.format(o=O) + '</g></g></g>'
            f'<ellipse cx="105" cy="105" rx="13" ry="55" fill="#3D405B" {O}/>'
            f'<path d="M100 52 Q85 20 75 18 M110 52 Q125 20 135 18" fill="none" stroke="{INK}" stroke-width="4"/>')


def _flower(pid, petal="#FF8FA3"):
    petals = "".join(f'<ellipse cx="100" cy="55" rx="22" ry="34" fill="{petal}" {O} transform="rotate({a} 100 90)"/>' for a in range(0, 360, 60))
    return ("0 0 200 260",
            f'<path d="M100 120 Q95 190 100 255" fill="none" stroke="#2A9D8F" stroke-width="10"/>'
            f'<ellipse cx="72" cy="190" rx="26" ry="12" fill="#52B788" {O} transform="rotate(-30 72 190)"/>'
            f'<g id="{pid}-head" style="transform-origin:100px 90px">{petals}<circle cx="100" cy="90" r="24" fill="#FFD23F" {O}/></g>')


def _fish(pid):
    return ("0 0 240 160",
            f'<path id="{pid}-tail" d="M60 80 L10 40 L20 80 L10 120 Z" fill="#FB8500" {O} style="transform-origin:60px 80px"/>'
            f'<ellipse cx="130" cy="80" rx="85" ry="55" fill="#FFB703" {O}/>'
            f'<path d="M110 30 Q130 5 160 30" fill="#FB8500" {O}/><circle cx="175" cy="68" r="12" fill="{INK}"/>'
            f'<circle cx="178" cy="64" r="4" fill="#FFF"/><path d="M95 60 Q105 80 95 100" fill="none" stroke="{INK}" stroke-width="4"/>')


def _rocket(pid):
    return ("0 0 200 320",
            f'<path id="{pid}-flame" d="M75 250 Q100 320 125 250 Z" fill="#FB8500" style="transform-origin:100px 250px"/>'
            f'<path d="M100 20 Q150 70 140 230 L60 230 Q50 70 100 20 Z" fill="#F4F1DE" {O}/>'
            f'<circle cx="100" cy="110" r="26" fill="#BDE0FE" {O}/><path d="M60 170 L25 240 L62 230 Z" fill="#E63946" {O}/>'
            f'<path d="M140 170 L175 240 L138 230 Z" fill="#E63946" {O}/><path d="M85 35 Q100 22 115 35 Q100 55 85 35" fill="#E63946"/>')


def _gear(pid, color="#8D99AE"):
    teeth = "".join(f'<rect x="88" y="8" width="24" height="34" rx="4" fill="{color}" {O} transform="rotate({a} 100 100)"/>' for a in range(0, 360, 45))
    return ("0 0 200 200", f'<g id="{pid}-spin" style="transform-origin:100px 100px">{teeth}'
            f'<circle cx="100" cy="100" r="66" fill="{color}" {O}/><circle cx="100" cy="100" r="22" fill="#F4F1DE" {O}/></g>')


def _bulb(pid):
    return ("0 0 200 260",
            f'<circle id="{pid}-glow" cx="100" cy="95" r="95" fill="#FFF3B0" opacity=".0"/>'
            f'<path d="M100 20 Q160 20 160 90 Q160 125 130 150 L130 175 L70 175 L70 150 Q40 125 40 90 Q40 20 100 20 Z" fill="#FFD23F" {O}/>'
            f'<rect x="70" y="175" width="60" height="40" rx="8" fill="#8D99AE" {O}/><path d="M85 140 L100 95 L115 140" fill="none" stroke="#FB8500" stroke-width="6"/>')


def _kite(pid):
    return ("0 0 220 320",
            f'<polygon points="110,10 200,110 110,230 20,110" fill="#2A9D8F" {O}/>'
            f'<polygon points="110,10 200,110 110,110" fill="#E9C46A"/><polygon points="110,110 20,110 110,230" fill="#E76F51"/>'
            f'<polygon points="110,10 200,110 110,230 20,110" fill="none" {O}/>'
            f'<path id="{pid}-string" d="M110 230 Q90 260 115 285 Q135 300 110 320" fill="none" stroke="{INK}" stroke-width="4" style="transform-origin:110px 230px"/>')


def _carrot(pid):
    return ("0 0 200 260",
            f'<path d="M70 70 L130 70 L100 250 Z" fill="#FB8500" {O}/><path d="M82 110 L100 112 M90 160 L106 158" stroke="{INK}" stroke-width="4"/>'
            f'<path d="M100 72 Q80 20 70 10 M100 72 Q100 15 105 5 M100 72 Q125 25 140 18" fill="none" stroke="#2A9D8F" stroke-width="10" stroke-linecap="round"/>')


def _tree(pid):
    return ("0 0 260 360",
            f'<rect x="110" y="200" width="40" height="150" rx="10" fill="#9C6644" {O}/>'
            f'<g id="{pid}-head" style="transform-origin:130px 300px"><circle cx="130" cy="120" r="90" fill="#52B788" {O}/>'
            f'<circle cx="70" cy="170" r="55" fill="#40916C" {O}/><circle cx="190" cy="170" r="55" fill="#40916C" {O}/>'
            f'<circle cx="100" cy="100" r="12" fill="#E63946"/><circle cx="160" cy="140" r="12" fill="#E63946"/></g>')


def _bird(pid):
    return ("0 0 220 180",
            f'<g id="{pid}-wingL" style="transform-origin:110px 90px"><path d="M110 90 Q60 20 20 50 Q60 70 110 95 Z" fill="#8ECAE6" {O}/></g>'
            f'<ellipse cx="120" cy="105" rx="55" ry="42" fill="#219EBC" {O}/><circle cx="160" cy="85" r="30" fill="#219EBC" {O}/>'
            f'<polygon points="186,82 212,90 186,98" fill="#FFB703" {O}/><circle cx="168" cy="78" r="6" fill="{INK}"/>'
            f'<g id="{pid}-wingR" style="transform-origin:110px 90px"><path d="M110 90 Q90 30 60 35 Q80 75 112 98 Z" fill="#8ECAE6" {O}/></g>')


def _umbrella(pid):
    return ("0 0 240 280",
            f'<path d="M20 120 Q120 0 220 120 Q195 105 170 120 Q145 105 120 120 Q95 105 70 120 Q45 105 20 120 Z" fill="#C77DFF" {O}/>'
            f'<path d="M120 120 L120 245 Q120 268 100 265" fill="none" stroke="{INK}" stroke-width="8" stroke-linecap="round"/>')


def _cloud(pid, dark=False):
    c = "#9AA5B1" if dark else "#FFFFFF"
    return ("0 0 300 180", f'<path d="M60 150 Q10 150 15 110 Q20 75 65 80 Q75 30 130 35 Q170 10 205 50 Q260 45 270 95 Q295 115 275 145 Q265 155 240 150 Z" '
                           f'fill="{c}" {O}/>')


def _drop(pid):
    return ("0 0 60 90", f'<path d="M30 5 Q55 50 50 65 Q45 85 30 85 Q15 85 10 65 Q5 50 30 5 Z" fill="#8ECAE6" {O}/>')


def _gift(pid):
    return ("0 0 200 200",
            f'<rect x="25" y="80" width="150" height="110" rx="10" fill="#E63946" {O}/><rect x="15" y="60" width="170" height="35" rx="8" fill="#F28482" {O}/>'
            f'<rect x="88" y="60" width="24" height="130" fill="#FFD23F"/><path d="M100 60 Q60 10 55 45 Q60 60 100 60 Q140 60 145 45 Q140 10 100 60" '
            f'fill="#FFD23F" {O}/>')


def _rainbow(pid):
    arcs = "".join(f'<path d="M{20 + i * 22} 200 A{180 - i * 22} {180 - i * 22} 0 0 1 {380 - i * 22} 200" fill="none" stroke="{c}" stroke-width="22"/>'
                   for i, c in enumerate(("#E63946", "#FB8500", "#FFD23F", "#52B788", "#219EBC", "#7B2CBF")))
    return ("0 0 400 210", arcs)


def _track(pid):
    sleepers = "".join(f'<rect x="{x}" y="22" width="22" height="34" rx="4" fill="#9C6644"/>' for x in range(0, 1200, 60))
    return ("0 0 1200 70", sleepers + '<rect x="0" y="26" width="1200" height="8" fill="#6C757D"/><rect x="0" y="46" width="1200" height="8" fill="#6C757D"/>')


def _bigtree(pid):  # tall tree with a branch at (300, 330) in its 400x800 box for a nest
    return ("0 0 400 800",
            f'<path d="M170 800 L180 420 Q182 380 200 360 L230 360 Q240 390 238 430 L245 800 Z" fill="#9C6644" {O}/>'
            f'<path d="M226 440 Q280 400 330 352" fill="none" stroke="#9C6644" stroke-width="26" stroke-linecap="round"/>'
            f'<g id="{pid}-head" style="transform-origin:200px 400px"><circle cx="200" cy="200" r="150" fill="#52B788" {O}/>'
            f'<circle cx="95" cy="290" r="90" fill="#40916C" {O}/><circle cx="305" cy="270" r="80" fill="#40916C" {O}/></g>')


def _nest(pid):
    return ("0 0 200 100",
            f'<path d="M10 30 Q100 120 190 30 Z" fill="#B07850" {O}/>'
            + "".join(f'<path d="M{20 + i * 30} {38 + (i % 2) * 8} q20 12 40 0" stroke="#785032" stroke-width="5" fill="none"/>' for i in range(5)))


def _seed(pid):
    return ("0 0 60 80", f'<ellipse cx="30" cy="40" rx="18" ry="28" fill="#C9A66B" {O}/><path d="M24 22 Q30 40 26 60" stroke="#8D5B3B" stroke-width="4" fill="none"/>')


def _sprout(pid):  # carrot top coming out of a soil mound; grows from its bottom centre
    return ("0 0 200 240",
            f'<path d="M100 220 Q70 140 40 110 M100 220 Q100 120 104 70 M100 220 Q135 140 165 115" fill="none" stroke="#2A9D8F" stroke-width="14" '
            f'stroke-linecap="round"/><ellipse cx="100" cy="225" rx="70" ry="18" fill="#7F5539" {O}/>')


PROPS = {"bigtree": _bigtree, "nest": _nest, "seed": _seed, "sprout": _sprout, "train": _train, "wagon": _wagon, "car": _car, "balloon": _balloon, "ball": _ball, "butterfly": _butterfly, "flower": _flower,
         "fish": _fish, "rocket": _rocket, "gear": _gear, "bulb": _bulb, "kite": _kite, "carrot": _carrot, "tree": _tree, "bird": _bird,
         "umbrella": _umbrella, "cloud": _cloud, "raincloud": lambda p: _cloud(p, dark=True), "drop": _drop, "gift": _gift,
         "rainbow": _rainbow, "track": _track}


def prop_svg(kind: str, pid: str, color: str | None = None) -> tuple[str, float]:
    """Returns (svg markup, aspect = height/width)."""
    fn = PROPS[kind]
    vb, body = fn(pid, color) if color and kind in ("balloon", "flower", "gear") else fn(pid)
    _, _, w, h = (float(v) for v in vb.split())
    return (f'<svg id="{pid}" viewBox="{vb}" xmlns="http://www.w3.org/2000/svg" overflow="visible" '
            f'style="width:100%;height:100%">{body}</svg>', h / w)
