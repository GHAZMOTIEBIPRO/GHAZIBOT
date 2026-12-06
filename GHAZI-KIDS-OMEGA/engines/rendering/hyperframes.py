"""HyperFrames engine adapter (Apache-2.0 CLI, pinned) — storyboard.json + mix.wav -> HTML/GSAP project -> MP4.

Characters are SVG rigs (engines/character_design/svg.py) with separately animated arms, eyes, mouths and
antenna/ears, so motion is continuous instead of pose swaps. Backgrounds and props reuse the raster engine's
original art. Everything renders locally in headless Chrome; no cloud, no telemetry command is run.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

from engines.animation import SAFE, background, draw_item
from engines.character_design.svg import character_svg
from engines.common import FPS, ROOT, H, W

HF_VERSION = "0.10.15"
VENDOR = ROOT / "assets" / "vendor"
FONT = Path("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf")
SCALE2, SCALE3, BASE = 1.2, 0.98, SAFE["baseline"]
PHASE = {"nuri": 0.0, "zizo": 1.7, "tota": 3.1}
AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
COLORS = ["#2EC4B6", "#FF9F1C", "#B8A1E3", "#E63946", "#FFD23F", "#58AA50"]


def _f(x: float) -> str:
    return f"{x:.3f}"


def _eye_events(name, sc, prefix):
    """Blinks + happy eyes as discrete state changes (absolute seconds)."""
    ev, t = [], sc["t0"] + 0.4 + (PHASE[name] % 3.4)
    happy = [(ln["_start"], ln["_end"]) for ln in sc["lines"] if ln["who"] == name and ln.get("emotion") == "happy"]
    for a, b in happy:
        ev += [(a, "happy"), (b, "open")]
    while t < sc["t1"] - 0.2:
        if not any(a - 0.05 <= t <= b + 0.15 for a, b in happy):
            ev += [(t, "closed"), (t + 0.12, "open")]
        t += 3.4
    return [(round(a, 3), s) for a, s in sorted(ev)]


def _mouth_events(ln):
    ev, last = [], None
    for i, m in enumerate(ln.get("mouths", [])):
        if m != last:
            ev.append((round(ln["_start"] + i / FPS, 3), m))
            last = m
    ev.append((round(ln["_end"], 3), "smile"))
    return ev


def build_project(tl: dict, script: dict, mix_wav: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    a = out_dir / "assets"
    a.mkdir(exist_ok=True)
    shutil.copy(VENDOR / "gsap.min.js", a / "gsap.min.js")
    shutil.copy(FONT, a / "NotoNaskhArabic-Bold.ttf")
    shutil.copy(mix_wav, a / "mix.wav")
    D = tl["duration"]
    html, js = [], []
    for kind in {s["bg"] for s in tl["scenes"] if not s.get("world")}:
        background(kind).save(a / f"bg_{kind}.png", optimize=True)
    for si, sc in enumerate(tl["scenes"]):
        S = f"s{si}"
        t0, t1 = sc["t0"], sc["t1"]
        dur = t1 - t0 + (0.3 if si < len(tl["scenes"]) - 1 else 0)
        if sc.get("world"):  # story_v2: directed shot in a parallax world (engines/direction, world_scene)
            from engines.rendering.world_scene import scene_markup
            body = scene_markup(S, sc, dur, js, props_fn=_props)
            prev = tl["scenes"][si - 1].get("world") or {} if si else {}
            same_place = (prev.get("set"), prev.get("time")) == (sc["world"].get("set"), sc["world"].get("time"))
            if si > 0:  # explicit visibility window, so the shot order never depends on the player
                js.append(f'gsap.set("#{S}",{{autoAlpha:0}});tl.set("#{S}",{{autoAlpha:1}},{_f(t0)});')
            if si < len(tl["scenes"]) - 1:
                js.append(f'tl.set("#{S}",{{autoAlpha:0}},{_f(t0 + dur)});')
            if si > 0 and not same_place:  # new place: soft fade; same place: hard cut (a fade would ghost the set)
                js.append(f'tl.fromTo("#{S}",{{opacity:0}},{{opacity:1,duration:.3,ease:"none"}},{_f(t0)});')
            html.append(f'<div id="{S}" class="scene clip" data-start="{_f(t0)}" data-duration="{_f(dur)}" data-track-index="1" '
                        f'style="z-index:{10 + si}">{body}</div>')
            continue
        cast, vis = sc["cast"], dict(sc.get("visual", {}))
        solo_aside = len(cast) == 1 and vis.get("type") in ("tower", "count", "planets")
        slots = {1: [320 if solo_aside else W / 2], 2: [290, 790], 3: [220, 540, 860]}[len(cast)]
        scale = SCALE2 if len(cast) <= 2 else SCALE3
        parts = [f'<img class="bg" src="assets/bg_{sc["bg"]}.png" alt="">']
        # ---- props
        y0, y1 = SAFE["visual"]
        kind = vis.get("type")
        reveal = sc.get("reveal", [])
        rv = lambda i: reveal[i] if i < len(reveal) else 0.0  # noqa: E731
        if kind == "count":
            n, size = int(vis["n"]), 150 if int(vis["n"]) <= 5 else 120
            cols = min(n, 5)
            fn = f"item_{vis.get('item', 'apple')}_{size}.png"
            draw_item(vis.get("item", "apple"), size).save(a / fn)
            for i in range(n):
                row, col = divmod(i, cols)
                x = W / 2 + (col - (cols - 1) / 2) * (size + 24) - size / 2
                y = y0 + 60 + row * (size + 30)
                parts.append(f'<img id="{S}-it{i}" class="prop" src="assets/{fn}" style="left:{x:.0f}px;top:{y:.0f}px;width:{size}px">')
                if rv(i) > 0:
                    js.append(f'gsap.set("#{S}-it{i}",{{scale:0}});tl.fromTo("#{S}-it{i}",{{scale:0,rotation:-20}},'
                              f'{{scale:1,rotation:0,duration:.45,ease:"back.out(2.2)"}},{_f(t0 + rv(i))});')
            ny = y0 + 60 + ((n - 1) // cols + 1) * (size + 30) + 70
            times = [rv(i) for i in range(n)]
            for k in range(1, n + 1):
                start = times[k - 1]
                end = times[k] if k < n else dur
                if end <= start:
                    continue
                parts.append(f'<div id="{S}-num{k}" class="num" style="top:{ny - 70:.0f}px">{str(k).translate(AR_DIGITS)}  {k}</div>')
                js.append(f'gsap.set("#{S}-num{k}",{{autoAlpha:0}});tl.fromTo("#{S}-num{k}",{{autoAlpha:0,scale:.6}},'
                          f'{{autoAlpha:1,scale:1,duration:.3,ease:"back.out(2)"}},{_f(t0 + start)});')
                if k < n:
                    js.append(f'tl.set("#{S}-num{k}",{{autoAlpha:0}},{_f(t0 + end)});')
        elif kind == "planets":
            items = vis["items"]
            for i, it in enumerate(items):
                fn = f"planet_{i}_{it.get('size', 200)}_{si}.png"
                draw_item("planet", it.get("size", 200), it["color"]).save(a / fn)
                cx = W / 2 + (i - (len(items) - 1) / 2) * 290
                cy = (y0 + y1) / 2 - 40
                sz = it.get("size", 200)
                parts.append(f'<img id="{S}-pl{i}" class="prop" src="assets/{fn}" style="left:{cx - sz / 2:.0f}px;top:{cy - sz / 2:.0f}px;width:{sz}px">')
                parts.append(f'<div id="{S}-pll{i}" class="label" style="left:{cx - 130:.0f}px;top:{cy + 125:.0f}px">{it["label"]}</div>')
                if rv(i) > 0:
                    js.append(f'gsap.set(["#{S}-pl{i}","#{S}-pll{i}"],{{autoAlpha:0}});')
                js.append(f'tl.fromTo("#{S}-pl{i}",{{autoAlpha:0,scale:0}},{{autoAlpha:1,scale:1,duration:.6,ease:"back.out(1.8)"}},{_f(t0 + rv(i))});'
                          f'tl.fromTo("#{S}-pll{i}",{{autoAlpha:0,y:12}},{{autoAlpha:1,y:0,duration:.3}},{_f(t0 + rv(i) + .3)});'
                          f'tl.fromTo("#{S}-pl{i}",{{y:0}},{{y:-12,duration:1.3,yoyo:true,repeat:{max(1, int(dur / 1.3) // 2 * 2 - 1)},'
                          f'ease:"sine.inOut"}},{_f(t0 + rv(i) + .6)});')
        elif kind == "tower":
            n = int(vis["n"])
            tx = 730 if solo_aside else W / 2
            top = y1 + 10  # table just above the heads; blocks shrink for tall towers to clear the caption
            bs = 96 if n <= 4 else 80
            parts.append(f'<div class="table" style="left:{tx - 175:.0f}px;top:{top:.0f}px"></div>'
                         f'<div class="leg" style="left:{tx - 140:.0f}px;top:{top + 20:.0f}px"></div>'
                         f'<div class="leg" style="left:{tx + 116:.0f}px;top:{top + 20:.0f}px"></div>')
            for i in range(n):
                fn = f"block_{i % 6}_{bs}.png"
                c = COLORS[i % 6]
                draw_item("block", bs, tuple(int(c[j:j + 2], 16) for j in (1, 3, 5))).save(a / fn)
                y = top - bs - i * (bs - 4)
                parts.append(f'<img id="{S}-bl{i}" class="prop" src="assets/{fn}" style="left:{tx - bs / 2 + (-1) ** i * 6:.0f}px;top:{y:.0f}px;width:{bs}px">')
                if rv(i) > 0:
                    js.append(f'gsap.set("#{S}-bl{i}",{{autoAlpha:0}});tl.fromTo("#{S}-bl{i}",{{autoAlpha:1,y:-220}},'
                              f'{{y:0,duration:.55,ease:"bounce.out",immediateRender:false}},{_f(t0 + rv(i))});')
        elif kind == "title":
            draw_item("star", 180).save(a / "star.png")
            for j, (x, y, s) in enumerate(((W / 2 - 320, (y0 + y1) / 2 - 90, 180), (W / 2 + 160, (y0 + y1) / 2 - 150, 140))):
                parts.append(f'<img id="{S}-st{j}" class="prop" src="assets/star.png" style="left:{x:.0f}px;top:{y:.0f}px;width:{s}px">')
                js.append(f'tl.fromTo("#{S}-st{j}",{{scale:0,rotation:-90}},{{scale:1,rotation:0,duration:.7,ease:"back.out(2)"}},{_f(t0 + .1 * j)});'
                          f'tl.fromTo("#{S}-st{j}",{{rotation:0}},{{rotation:12,duration:1.1,yoyo:true,repeat:{max(1, int(dur / 1.1) // 2 * 2 - 1)},'
                          f'ease:"sine.inOut"}},{_f(t0 + .8)});')
        front = []
        if vis.get("props"):
            _props(S, vis["props"], sc, t0, dur, parts, front, js)
        # ---- characters
        speaker_lines = sc["lines"]
        for i, name in enumerate(cast):
            P = f"{S}{name}"
            w, h = 440 * scale, 560 * scale
            flip = slots[i] > W / 2 and len(cast) > 1
            parts.append(f'<div id="{P}" class="char" style="left:{slots[i] - w / 2:.0f}px;top:{BASE - h:.0f}px;width:{w:.0f}px;height:{h:.0f}px">'
                         f'<div class="shadow"></div><div class="flip" style="transform:scaleX({-1 if flip else 1})">{character_svg(name, P)}</div></div>')
            js.append(f'gsap.set("#{P}",{{transformOrigin:"50% 100%"}});gsap.set("#{P}-armL",{{rotation:30,transformOrigin:"50% 0%"}});'
                      f'gsap.set("#{P}-armR",{{rotation:-30,transformOrigin:"50% 0%"}});gsap.set("#{P}-rig",{{transformOrigin:"50% 100%"}});')
            js.append(f'tl.fromTo("#{P}-rig",{{scaleY:1,scaleX:1}},{{scaleY:1.02,scaleX:.985,duration:.75,yoyo:true,'
                      f'repeat:{max(1, int(dur / .75) // 2 * 2 - 1)},ease:"sine.inOut"}},{_f(t0 + PHASE[name] % .75)});')
            if name in sc.get("enter", []):
                d = -1 if slots[i] < W / 2 else 1
                js.append(f'tl.fromTo("#{P}",{{x:{d * 700}}},{{x:0,duration:.75,ease:"back.out(1.5)"}},{_f(t0)});'
                          f'tl.fromTo("#{P}-sec",{{rotation:{-d * 14}}},{{rotation:0,duration:1.1,ease:"elastic.out(1,0.35)"}},{_f(t0 + .6)});')
            for t, st in _eye_events(name, sc, P):
                js.append(f'eye("{P}","{st}",{_f(t)});')
            for ln in speaker_lines:
                s, e = ln["_start"], ln["_end"]
                if ln["who"] != name:
                    js.append(f'tl.fromTo("#{P}-sec",{{rotation:0}},{{rotation:{-4 if flip else 4},duration:.45,yoyo:true,repeat:1,'
                              f'ease:"sine.inOut"}},{_f(s + .15)});')
                    continue
                for t, m in _mouth_events(ln):
                    js.append(f'mouth("{P}","{m}",{_f(t)});')
                if ln.get("action") == "jump":
                    js.append(f'jump("{P}",{_f(s)});')
                else:
                    m = max(1, int((e - s) / .6))
                    js.append(f'tl.fromTo("#{P}",{{y:0}},{{y:-12,duration:.3,yoyo:true,repeat:{2 * m - 1},ease:"sine.inOut"}},{_f(s)});')
                pose = ln.get("pose", "idle")
                if pose in ("wave", "cheer"):
                    js.append(f'pose("{P}","{pose}",{_f(s)},{_f(e)});')
        parts.extend(front)
        if si > 0:
            js.append(f'tl.fromTo("#{S}",{{opacity:0}},{{opacity:1,duration:.3,ease:"none"}},{_f(t0)});')
        js.append(f'tl.fromTo("#{S}-cam",{{scale:1}},{{scale:1.035,duration:{_f(dur)},ease:"sine.inOut"}},{_f(t0)});')
        html.append(f'<div id="{S}" class="scene clip" data-start="{_f(t0)}" data-duration="{_f(dur)}" data-track-index="1" '
                    f'style="z-index:{10 + si}"><div id="{S}-cam" class="cam">{"".join(parts)}</div></div>')
    # ---- captions + title (not affected by camera)
    for si, sc in enumerate(tl["scenes"]):
        for li, ln in enumerate(sc["lines"]):
            if not (ln.get("caption") or ln.get("say")):
                continue  # silent beat: no caption
            cid = f"c{si}_{li}"
            html.append(f'<div id="{cid}" class="cap clip" data-start="{_f(ln["_start"])}" data-duration="{_f(ln["_end"] - ln["_start"])}" '
                        f'data-track-index="2"><span>{ln.get("caption") or ln["say"]}</span></div>')
            js.append(f'tl.fromTo("#{cid}",{{opacity:0,y:10}},{{opacity:1,y:0,duration:.2}},{_f(ln["_start"])});')
            js.append(f'tl.set("#{cid}",{{opacity:0}},{_f(ln["_end"])});')  # explicit hide: no two captions on screen at once
    if tl["scenes"] and tl["scenes"][0].get("world"):  # directed stories: title on the opening shot only
        t_end = tl["scenes"][0]["t1"]
        html.append(f'<div id="title" class="titlebar clip" data-start="0" data-duration="{_f(t_end)}" data-track-index="4">'
                    f'<span>{tl["title"]}</span></div>')
        js.append(f'tl.to("#title",{{autoAlpha:0,duration:.4}},{_f(t_end - .4)});')
    else:
        html.append(f'<div id="title" class="titlebar"><span>{tl["title"]}</span></div>')
    html.append(f'<audio id="mix" src="assets/mix.wav" data-start="0" data-duration="{_f(D)}" data-track-index="3"></audio>')
    page = PAGE.replace("{{W}}", str(W)).replace("{{H}}", str(H)).replace("{{D}}", _f(D)) \
        .replace("{{BODY}}", "\n".join(html)).replace("{{JS}}", "\n".join(js)).replace("{{TITLE}}", script.get("title_en", "GHAZI KIDS")).replace("{{DIR}}", "ltr" if script.get("language") == "en" else "rtl")
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    (out_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False), encoding="utf-8")
    return out_dir


def _reps(span, period):
    """Odd repeat count for a yoyo loop that fills `span` seconds (GSAP repeat semantics)."""
    return max(1, int(span / period) // 2 * 2 - 1)


def _props(S, props, sc, t0, dur, back, front, js):
    """Vector props with motion. Each prop: kind, x, y (centre, px), w (px), at (line index anchor) / t (s offset),
    motion: list of pop|drive_in|drive_out|drive_across|bob|float_up|flap|sway|spin|glow|fall|wag|flicker|fly_across|hide_at."""
    from engines.rendering.props import prop_svg
    for k, p in enumerate(props):
        pid = f"{S}p{k}"
        svg, aspect = prop_svg(p["kind"], f"{pid}s", p.get("color"))
        w = p.get("w", 220)
        h = w * aspect
        el = (f'<div id="{pid}" class="prop" style="left:{p["x"] - w / 2:.0f}px;top:{p["y"] - h / 2:.0f}px;width:{w:.0f}px;'
              f'height:{h:.0f}px;z-index:{p.get("zi", 1)}">{svg}</div>')
        (front if p.get("front") else back).append(el)
        anchor = t0 + p.get("t", 0.0)
        if "at" in p and p["at"] < len(sc["lines"]):
            anchor = sc["lines"][p["at"]]["_start"] + p.get("t", 0.0)
        end = t0 + dur
        span = max(0.5, end - anchor)
        mo = p.get("motion", ["pop"])
        hidden_until_anchor = anchor > t0 + 0.05
        if hidden_until_anchor:
            js.append(f'gsap.set("#{pid}",{{autoAlpha:0}});tl.set("#{pid}",{{autoAlpha:1}},{_f(anchor)});')
        for m in mo:
            if m == "pop":
                js.append(f'tl.fromTo("#{pid}",{{scale:0}},{{scale:1,duration:.5,ease:"back.out(2)",immediateRender:false}},{_f(anchor)});')
            elif m in ("drive_in", "drive_across", "drive_out", "fly_across"):
                d = p.get("dir", 1)  # 1 = moves left->right
                travel = p.get("dur", 2.2 if m == "drive_in" else 4.0)
                x0, x1 = {"drive_in": (-d * 1300, 0), "drive_across": (-d * 1300, d * 1300), "fly_across": (-d * 1300, d * 1300),
                          "drive_out": (0, d * 1400)}[m]
                ease = "power2.out" if m == "drive_in" else ("power2.in" if m == "drive_out" else "none")
                js.append(f'tl.fromTo("#{pid}",{{x:{x0}}},{{x:{x1},duration:{_f(travel)},ease:"{ease}",immediateRender:{str(m != "drive_out").lower()}}},'
                          f'{_f(anchor)});')
                spins = travel * 1.6 * d
                js.append(f'tl.to("#{pid} [id^={pid}s-wheel]",{{rotation:"+={360 * spins:.0f}",transformOrigin:"50% 50%",duration:{_f(travel)},ease:"{ease}"}},{_f(anchor)});')
                if m == "fly_across":
                    js.append(f'tl.fromTo("#{pid}",{{y:0}},{{y:-40,duration:.5,yoyo:true,repeat:{_reps(travel, .5)},ease:"sine.inOut"}},{_f(anchor)});')
            elif m == "bob":
                js.append(f'tl.fromTo("#{pid}",{{y:0}},{{y:-18,duration:1.1,yoyo:true,repeat:{_reps(span, 1.1)},ease:"sine.inOut"}},{_f(anchor)});')
            elif m == "float_up":
                js.append(f'tl.to("#{pid}",{{y:-1500,duration:{_f(p.get("dur", 5))},ease:"power1.in"}},{_f(anchor + p.get("delay", 0))});')
            elif m == "flap":
                js.append(f'tl.fromTo("#{pid}s-wingL",{{rotation:0}},{{rotation:-35,duration:.18,yoyo:true,repeat:{_reps(span, .18)},ease:"sine.inOut"}},{_f(anchor)});'
                          f'tl.fromTo("#{pid}s-wingR",{{rotation:0}},{{rotation:35,duration:.18,yoyo:true,repeat:{_reps(span, .18)},ease:"sine.inOut"}},{_f(anchor)});')
            elif m == "sway":
                for part in ("head", "string"):
                    js.append(f'tl.fromTo("#{pid}s-{part}",{{rotation:-6}},{{rotation:6,duration:1.3,yoyo:true,repeat:{_reps(span, 1.3)},'
                              f'ease:"sine.inOut"}},{_f(anchor)});')
            elif m == "spin":
                js.append(f'tl.to("#{pid}s-spin",{{rotation:{360 * span / 3:.0f},duration:{_f(span)},ease:"none"}},{_f(anchor)});')
            elif m == "glow":
                js.append(f'tl.fromTo("#{pid}s-glow",{{opacity:0}},{{opacity:.9,duration:.35,yoyo:true,repeat:{_reps(span, .7)},ease:"sine.inOut"}},'
                          f'{_f(anchor)});')
            elif m == "wag":
                js.append(f'tl.fromTo("#{pid}s-tail",{{rotation:-15}},{{rotation:15,duration:.3,yoyo:true,repeat:{_reps(span, .3)},ease:"sine.inOut"}},'
                          f'{_f(anchor)});')
            elif m == "flicker":
                js.append(f'tl.fromTo("#{pid}s-flame",{{scaleY:.7}},{{scaleY:1.25,duration:.12,yoyo:true,repeat:{_reps(span, .12)},ease:"none"}},'
                          f'{_f(anchor)});')
            elif m == "fall":
                fall = p.get("fall", 380)  # drop starts at its own y (under the cloud) and falls `fall` px, fading out
                js.append(f'tl.fromTo("#{pid}",{{y:0,opacity:1}},{{y:{fall},opacity:0,duration:.8,repeat:{int(span / .8)},ease:"power1.in"}},'
                          f'{_f(anchor + (k % 5) * .17)});')
            elif m == "move":  # path moves: p["moves"] = [{"t": s after anchor, "dx", "dy", "dur", "ease"}], cumulative
                for mv in p.get("moves", []):
                    base = anchor
                    if "at" in mv and int(mv["at"]) < len(sc["lines"]):  # move anchored to a line start
                        base = sc["lines"][int(mv["at"])]["_start"]
                    js.append(f'tl.to("#{pid}",{{x:{mv.get("dx", 0)},y:{mv.get("dy", 0)},duration:{_f(mv.get("dur", 1.5))},'
                              f'ease:"{mv.get("ease", "sine.inOut")}"}},{_f(base + mv.get("t", 0))});')
            elif m == "grow":  # grows out of the ground from its bottom edge
                js.append(f'tl.fromTo("#{pid}",{{scaleY:0,scaleX:.4,transformOrigin:"50% 100%"}},{{scaleY:1,scaleX:1,duration:{_f(p.get("grow_dur", 1.2))},'
                          f'ease:"back.out(1.6)",immediateRender:false}},{_f(anchor)});')
            elif m == "smoke":
                for i in range(3):
                    js.append(f'tl.fromTo("#{pid}s-smoke{i}",{{scale:.4,opacity:.9,y:0}},{{scale:1.4,opacity:0,y:-60,duration:1,repeat:{int(span)},'
                              f'ease:"power1.out"}},{_f(anchor + i * .33)});')
        if "hide_at" in p:
            h = p["hide_at"]  # seconds after scene start, or [line index, offset]
            ht = sc["lines"][int(h[0])]["_start"] + h[1] if isinstance(h, list) else t0 + h
            js.append(f'tl.to("#{pid}",{{autoAlpha:0,duration:.3}},{_f(ht)});')


def _hf(args, cwd, timeout=1800):
    return subprocess.run(["npx", "-y", f"hyperframes@{HF_VERSION}", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)


def render(tl: dict, script: dict, mix_wav: Path, out_mp4: Path, quality: str = "delivery") -> dict:
    proj = build_project(tl, script, mix_wav, out_mp4.parent / "hf")
    lint = _hf(["lint", "--json"], proj, 600)
    t = time.time()
    r = _hf(["render", "--quality", quality, "--fps", str(FPS), "-o", str(out_mp4.with_suffix(".hfraw.mp4"))], proj)
    if r.returncode != 0:
        raise RuntimeError(f"hyperframes render failed: {(r.stdout + r.stderr)[-1500:]}")
    raw = out_mp4.with_suffix(".hfraw.mp4")
    # normalise container/codec/loudness exactly like the raster engine so QC compares like with like
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-pix_fmt", "yuv420p", "-profile:v", "high", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
                    "-af", "acompressor=threshold=-20dB:ratio=4:attack=5:release=150,alimiter=limit=0.8,loudnorm=I=-16:TP=-1.5:LRA=11",
                    "-movflags", "+faststart", str(out_mp4)], check=True)
    raw.unlink(missing_ok=True)
    return {"engine": f"hyperframes@{HF_VERSION}", "render_seconds": round(time.time() - t, 1), "project": str(proj),
            "lint": (lint.stdout or lint.stderr)[-1500:]}


PAGE = """<!doctype html>
<html lang="ar">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width={{W}}, height={{H}}">
<title>{{TITLE}}</title>
<script src="assets/gsap.min.js"></script>
<style>
@font-face{font-family:"Noto Naskh Arabic";src:url("assets/NotoNaskhArabic-Bold.ttf") format("truetype");font-weight:700;}
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:{{W}}px;height:{{H}}px;overflow:hidden;background:#FDF6EC}
#root{position:relative;width:{{W}}px;height:{{H}}px;overflow:hidden;font-family:"Noto Naskh Arabic";font-weight:700}
.scene{position:absolute;inset:0;overflow:hidden}
.cam{position:absolute;inset:0;transform-origin:50% 62%}
.bg{position:absolute;left:-43px;top:-77px;width:1166px;height:2074px}
.prop{position:absolute;height:auto}
.char{position:absolute}.flip{width:100%;height:100%}.char svg{width:100%;height:100%;overflow:visible}
.shadow{position:absolute;left:10%;bottom:-14px;width:80%;height:34px;border-radius:50%;background:rgba(0,0,0,.2)}
.num{position:absolute;left:0;right:0;margin:auto;width:280px;text-align:center;font-size:96px;line-height:140px;color:#2B2D42;
 background:#FFD23F;border-radius:36px;direction:rtl}
.label{position:absolute;width:260px;text-align:center;font-size:44px;line-height:70px;color:#2B2D42;background:rgba(255,255,255,.88);
 border-radius:26px;direction:rtl}
.table{position:absolute;width:350px;height:34px;border-radius:12px;background:#B07850;border:4px solid #785032}
.leg{position:absolute;width:24px;height:400px;background:#96623E}
.titlebar{position:absolute;top:175px;left:0;right:0;text-align:center;z-index:50}
.titlebar span{display:inline-block;padding:14px 40px;border-radius:36px;background:rgba(255,255,255,.9);color:#2B2D42;font-size:58px;direction:rtl}
.cap{position:absolute;top:340px;left:90px;right:90px;text-align:center;z-index:51}
.cap span{display:inline-block;padding:16px 40px;border-radius:36px;background:rgba(43,45,66,.9);color:#fff;font-size:62px;line-height:1.5;direction:rtl}
.ltr .cap span,.ltr .titlebar span{direction:ltr}
.skyl,.sky,.light,.rainl{position:absolute;inset:0}.light,.rainl{pointer-events:none;z-index:40}
.sun{position:absolute;right:110px;top:600px;width:170px;height:170px;border-radius:50%;box-shadow:0 0 60px rgba(255,220,120,.8)}
.layer{position:absolute;left:0;top:0;width:10px;height:10px;overflow:visible;transform-origin:0 0}
.hero{position:absolute;width:10px;height:10px;z-index:4}.car{position:absolute}.car svg{width:100%;height:100%;overflow:visible}
.badge{position:absolute;width:170px;height:170px;border-radius:50%;background:#FFD23F;border:7px solid #2B2D42;color:#2B2D42;
 font-size:110px;line-height:150px;text-align:center}
.rainl i{position:absolute;width:5px;height:60px;border-radius:3px;background:rgba(255,255,255,.55)}
</style>
</head>
<body class="{{DIR}}">
<div id="root" data-composition-id="main" data-start="0" data-duration="{{D}}" data-width="{{W}}" data-height="{{H}}">
{{BODY}}
</div>
<script>
const tl = gsap.timeline({paused:true});
const VAR = {eyes:["open","closed","happy"], mouth:["smile","open","wide","sad"]};
function setState(P, part, st, t){ for (const v of VAR[part]) tl.set(`#${P}-${part}-${v}`, {opacity: v===st?1:0}, t); }
function eye(P, st, t){ setState(P, "eyes", st, t); }
function mouth(P, st, t){ setState(P, "mouth", st, t); }
function jump(P, s){
  const el = `#${P}`;
  tl.to(el,{scaleY:.86,scaleX:1.12,duration:.09,ease:"power1.out"},s);                 // anticipation
  tl.to(el,{y:-150,scaleY:1.1,scaleX:.92,duration:.26,ease:"power2.out"},s+.09);       // stretch up
  tl.to(el,{y:0,scaleY:1.04,scaleX:.97,duration:.24,ease:"power2.in"},s+.35);
  tl.to(el,{scaleY:.9,scaleX:1.1,duration:.07},s+.59);                                  // land squash
  tl.to(el,{scaleY:1,scaleX:1,duration:.45,ease:"elastic.out(1,0.4)"},s+.66);           // settle
  tl.fromTo(`#${P}-sec`,{rotation:10},{rotation:0,duration:.9,ease:"elastic.out(1,0.3)"},s+.59); // follow-through
}
function pose(P, kind, s, e){
  const R = `#${P}-armR`, L = `#${P}-armL`;
  tl.to(R,{rotation:-150,duration:.28,ease:"back.out(2)"},s);
  const n = Math.max(1, Math.floor((e-s-.3)/.44));
  tl.fromTo(R,{rotation:-150},{rotation:-122,duration:.22,yoyo:true,repeat:2*n-1,ease:"sine.inOut",immediateRender:false},s+.28);
  if (kind==="cheer"){ tl.to(L,{rotation:150,duration:.28,ease:"back.out(2)"},s);
    tl.fromTo(L,{rotation:150},{rotation:122,duration:.22,yoyo:true,repeat:2*n-1,ease:"sine.inOut",immediateRender:false},s+.28);
    tl.to(L,{rotation:30,duration:.3,ease:"power2.inOut"},e); }
  tl.to(R,{rotation:-30,duration:.3,ease:"power2.inOut"},e);
}
{{JS}}
window.__timelines = window.__timelines || {};
window.__timelines["main"] = tl;
tl.seek(0);
</script>
</body>
</html>
"""
