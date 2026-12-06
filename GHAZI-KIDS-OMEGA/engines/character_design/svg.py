"""Vector (SVG) rigs of the original characters, from the same BIBLE palette as the raster sprites.

Each part is its own <g> so an HTML/GSAP renderer can animate limbs, blinks and mouths smoothly:
  {p}-rig (whole body, pivot at feet), {p}-armL / {p}-armR (pivot at shoulder),
  {p}-eyes-open|closed|happy, {p}-mouth-smile|open|wide, {p}-sec (antenna or ears: follow-through).
viewBox 0 0 440 560 = same frame as the raster sprite, so both engines place characters identically.
"""
from __future__ import annotations

from engines.character_design import BIBLE, INK

RIG = {  # shoulder positions, arm length/width/colour keys, face anchors
    "nuri": {"shoulders": ((95, 320), (345, 320)), "arm": ("outline", "accent"), "eyes": ((180, 215), (260, 215), 17, 22),
             "mouth": (220, 272, 1.0)},
    "zizo": {"shoulders": ((150, 350), (290, 350)), "arm": ("body", "head"), "eyes": ((185, 232), (255, 232), 15, 19),
             "mouth": (220, 287, 0.85)},
    "tota": {"shoulders": ((110, 360), (330, 360)), "arm": ("skin", "skin"), "eyes": ((190, 155), (250, 155), 14, 18),
             "mouth": (220, 205, 0.8)},
}


def _eyes(p, e):
    (x1, y1), (x2, y2), rx, ry = e
    open_ = "".join(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{INK}"/>'
                    f'<ellipse cx="{x + rx * .18}" cy="{y - ry * .38}" rx="{rx * .28}" ry="{ry * .26}" fill="#fff"/>'
                    for x, y in ((x1, y1), (x2, y2)))
    closed = "".join(f'<path d="M{x - rx},{y + 2} Q{x},{y + ry * .55} {x + rx},{y + 2}" stroke="{INK}" stroke-width="6" '
                     f'fill="none" stroke-linecap="round"/>' for x, y in ((x1, y1), (x2, y2)))
    happy = "".join(f'<path d="M{x - rx},{y + 6} Q{x},{y - ry * .9} {x + rx},{y + 6}" stroke="{INK}" stroke-width="7" '
                    f'fill="none" stroke-linecap="round"/>' for x, y in ((x1, y1), (x2, y2)))
    return (f'<g id="{p}-eyes-open">{open_}</g><g id="{p}-eyes-closed" opacity="0">{closed}</g>'
            f'<g id="{p}-eyes-happy" opacity="0">{happy}</g>')


def _mouths(p, m):
    x, y, s = m
    smile = f'<path d="M{x - 23 * s},{y - 4 * s} Q{x},{y + 20 * s} {x + 23 * s},{y - 4 * s}" stroke="{INK}" stroke-width="{6 * s}" fill="none" stroke-linecap="round"/>'
    open_ = (f'<ellipse cx="{x}" cy="{y + 8 * s}" rx="{14 * s}" ry="{11 * s}" fill="#7A1F2B"/>'
             f'<ellipse cx="{x}" cy="{y + 14 * s}" rx="{8 * s}" ry="{4.5 * s}" fill="#FF8FA3"/>')
    wide = (f'<ellipse cx="{x}" cy="{y + 11 * s}" rx="{21 * s}" ry="{16 * s}" fill="#7A1F2B"/>'
            f'<ellipse cx="{x}" cy="{y + 20 * s}" rx="{12 * s}" ry="{6 * s}" fill="#FF8FA3"/>')
    return (f'<g id="{p}-mouth-smile">{smile}</g><g id="{p}-mouth-open" opacity="0">{open_}</g>'
            f'<g id="{p}-mouth-wide" opacity="0">{wide}</g>'
            f'<g id="{p}-mouth-sad" opacity="0"><path d="M{x - 18 * s},{y + 12 * s} Q{x},{y - 4 * s} {x + 18 * s},{y + 12 * s}" '
            f'stroke="{INK}" stroke-width="{6 * s}" fill="none" stroke-linecap="round"/></g>')


def _arm(p, side, shoulder, color, hand, length=78, width=23):
    x, y = shoulder
    rot = 30 if side == "R" else -30  # idle: hanging slightly outwards
    # outer group places the shoulder; the inner group rotates about its top-centre (= the shoulder)
    return (f'<g transform="translate({x},{y})"><g id="{p}-arm{side}" data-rest="{-rot}" transform="rotate({-rot})">'
            f'<line x1="0" y1="0" x2="0" y2="{length}" stroke="{color}" stroke-width="{width}" stroke-linecap="round"/>'
            f'<circle cx="0" cy="{length}" r="17" fill="{hand}"/></g></g>')


def character_svg(name: str, prefix: str | None = None) -> str:
    p = prefix or name
    c = BIBLE[name]["palette"]
    r = RIG[name]
    armc, handc = c[r["arm"][0]], c[r["arm"][1]]
    arms = _arm(p, "L", r["shoulders"][0], armc, handc) + _arm(p, "R", r["shoulders"][1], armc, handc)
    face = _eyes(p, r["eyes"]) + _mouths(p, r["mouth"])
    if name == "nuri":
        body = (f'<line x1="175" y1="450" x2="175" y2="505" stroke="{c["outline"]}" stroke-width="35" stroke-linecap="round"/>'
                f'<line x1="265" y1="450" x2="265" y2="505" stroke="{c["outline"]}" stroke-width="35" stroke-linecap="round"/>'
                + arms +
                f'<g id="{p}-sec" style="transform-origin:220px 105px"><line x1="220" y1="105" x2="220" y2="55" stroke="{c["outline"]}" stroke-width="8"/>'
                f'<circle cx="220" cy="40" r="20" fill="{c["bulb"]}" stroke="{c["accent"]}" stroke-width="4"/></g>'
                f'<rect x="80" y="100" width="280" height="360" rx="75" fill="{c["body"]}" stroke="{c["outline"]}" stroke-width="6"/>'
                f'<rect x="115" y="145" width="210" height="170" rx="50" fill="{c["screen"]}" stroke="{c["outline"]}" stroke-width="4"/>'
                + face +
                f'<circle cx="220" cy="382" r="22" fill="{c["accent"]}" stroke="{c["outline"]}" stroke-width="3"/>')
    elif name == "zizo":
        body = (f'<g id="{p}-sec" style="transform-origin:220px 200px">'
                f'<ellipse cx="165" cy="102" rx="32" ry="97" fill="{c["head"]}" stroke="{c["outline"]}" stroke-width="5"/>'
                f'<ellipse cx="275" cy="102" rx="32" ry="97" fill="{c["head"]}" stroke="{c["outline"]}" stroke-width="5"/>'
                f'<ellipse cx="165" cy="100" rx="15" ry="70" fill="{c["inner_ear"]}"/><ellipse cx="275" cy="100" rx="15" ry="70" fill="{c["inner_ear"]}"/></g>'
                f'<line x1="180" y1="465" x2="170" y2="515" stroke="{c["outline"]}" stroke-width="33" stroke-linecap="round"/>'
                f'<line x1="260" y1="465" x2="270" y2="515" stroke="{c["outline"]}" stroke-width="33" stroke-linecap="round"/>'
                + arms +
                f'<ellipse cx="220" cy="397" rx="90" ry="97" fill="{c["body"]}" stroke="{c["outline"]}" stroke-width="6"/>'
                f'<circle cx="220" cy="405" r="45" fill="{c["head"]}"/>'
                f'<ellipse cx="220" cy="227" rx="115" ry="102" fill="{c["head"]}" stroke="{c["outline"]}" stroke-width="6"/>'
                f'<line x1="110" y1="165" x2="330" y2="165" stroke="#5C4D99" stroke-width="9"/>'
                f'<circle cx="175" cy="166" r="26" fill="{c["goggles"]}" stroke="#5C4D99" stroke-width="5"/>'
                f'<circle cx="265" cy="166" r="26" fill="{c["goggles"]}" stroke="#5C4D99" stroke-width="5"/>'
                + face +
                f'<ellipse cx="165" cy="267" rx="10" ry="7" fill="{c["inner_ear"]}"/><ellipse cx="275" cy="267" rx="10" ry="7" fill="{c["inner_ear"]}"/>'
                f'<polygon points="210,257 230,257 220,269" fill="#FF6F91"/>')
    else:
        hexes = "".join(
            f'<polygon points="{" ".join(f"{cx + 32 * a:.1f},{cy + 32 * b:.1f}" for a, b in ((1, 0), (.5, .87), (-.5, .87), (-1, 0), (-.5, -.87), (.5, -.87)))}" '
            f'fill="{c["shell_light"]}" stroke="{c["outline"]}" stroke-width="2"/>'
            for cx, cy in ((220, 320), (150, 370), (290, 370), (220, 430), (150, 440), (290, 440)))
        body = (f'<ellipse cx="130" cy="465" rx="35" ry="32" fill="{c["skin"]}" stroke="{c["outline"]}" stroke-width="5"/>'
                f'<ellipse cx="310" cy="465" rx="35" ry="32" fill="{c["skin"]}" stroke="{c["outline"]}" stroke-width="5"/>'
                + arms +
                f'<ellipse cx="220" cy="370" rx="150" ry="130" fill="{c["shell"]}" stroke="{c["outline"]}" stroke-width="7"/>' + hexes +
                f'<g id="{p}-sec" style="transform-origin:220px 240px"><circle cx="220" cy="160" r="90" fill="{c["skin"]}" stroke="{c["outline"]}" stroke-width="6"/>'
                + face +
                f'<circle cx="190" cy="155" r="28" fill="none" stroke="{c["glasses"]}" stroke-width="6"/>'
                f'<circle cx="250" cy="155" r="28" fill="none" stroke="{c["glasses"]}" stroke-width="6"/>'
                f'<line x1="218" y1="150" x2="222" y2="150" stroke="{c["glasses"]}" stroke-width="6"/></g>')
    return (f'<svg id="{p}-svg" viewBox="0 0 440 560" width="440" height="560" xmlns="http://www.w3.org/2000/svg" overflow="visible">'
            f'<g id="{p}-rig" style="transform-origin:220px 520px">{body}</g></svg>')
