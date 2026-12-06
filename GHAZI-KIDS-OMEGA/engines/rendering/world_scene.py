"""HyperFrames markup for one story_v2 scene: parallax world layers, a moving camera, grounded hero, acting actors.

Called by hyperframes.build_project when a storyboard scene carries "world" (written by the storyboard stage from
a story_v2 script). Camera keys come from engines.direction.director.camera_keys.
"""
from __future__ import annotations

import math

from engines.character_design.svg import character_svg
from engines.direction.director import LOCO, WAGON, camera_keys, time_ref, train_spans
from engines.rendering import world
from engines.rendering.props import prop_svg
from engines.rendering.world import FRONT_Y, GY, PARALLAX

W = 1080
AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
CHAR_W, CHAR_H = 440, 560


def _f(x):
    return f"{x:.3f}"


def _reps(span, period):
    return max(1, int(span / period) // 2 * 2 - 1)


def scene_markup(S: str, sc: dict, dur: float, js: list, props_fn=None) -> str:
    wd = sc["world"]
    set_, time_ = wd["set"], wd.get("time", "morning")
    t0, t1 = sc["t0"], sc["t0"] + dur
    ground_parts = [world.ground(set_, time_)]
    hero = wd.get("hero")
    if hero and hero["kind"] == "train":
        ground_parts.append(_train(S, sc, hero, js, t1))
    elif hero:
        wd.setdefault("props", []).insert(0, {**hero, "x": hero.get("x", 540), "y": hero.get("y", GY - hero.get("w", 300) * .4)})
    front = []
    if wd.get("props") and props_fn:
        back = []
        props_fn(S, wd["props"], sc, t0, dur, back, front, js)
        ground_parts += back
    for name, act in wd.get("actors", {}).items():
        ground_parts.append(_actor(S, name, act, sc, js, t1))
    ground_parts += [f.replace("z-index:", "z-index:6", 1) for f in front]  # "front": true props draw over the actors
    layers = [f'<div class="skyl">{world.sky(time_)}</div>']
    for lname, html in (("far", world.far(set_, time_)), ("mid", world.mid(set_, time_)),
                        ("ground", "".join(ground_parts)), ("fg", world.fg(set_, time_))):
        lid = f"{S}-L{lname}"
        layers.append(f'<div id="{lid}" class="layer">{html}</div>')
        _camera(lid, PARALLAX[lname], camera_keys(sc), js)
    light = world.TIMES[time_][6]
    if light:
        layers.append(f'<div class="light" style="background:{light}"></div>')
    if time_ == "rain":  # gentle rain streaks (slow, low contrast: no flashing)
        layers.append('<div class="rainl">' + "".join(f'<i id="{S}-r{i}" style="left:{(i * 97) % 1080}px;top:{(i * 211) % 1500 - 200}px"></i>'
                                                       for i in range(28)) + "</div>")
        for i in range(28):
            js.append(f'tl.fromTo("#{S}-r{i}",{{y:0}},{{y:420,duration:.9,repeat:{int(dur / .9)},ease:"none"}},{_f(t0 + (i % 7) * .12)});')
    return "".join(layers)


def _camera(lid, p, keys, js):
    for i, k in enumerate(keys):
        x, y, s = world.layer_transform(p, k["cx"], k["z"], W)
        vals = f'x:{x:.1f},y:{y:.1f},scale:{s:.4f}'
        if i == 0 or k["dur"] <= 0:
            if i == 0:
                js.append(f'gsap.set("#{lid}",{{transformOrigin:"0px 0px",{vals}}});')
            js.append(f'tl.set("#{lid}",{{{vals}}},{_f(k["t"])});')
        else:
            js.append(f'tl.to("#{lid}",{{{vals},duration:{_f(k["dur"])},ease:"{k.get("ease", "power2.inOut")}"}},{_f(k["t"])});')


def _train(S, sc, hero, js, t1):
    G, d, n = f"{S}-hero", hero.get("dir", 1), hero.get("wagons", 0)
    x0 = float(hero.get("x", 540))
    spans = train_spans(0.0, d, n)  # local to the front
    cars = []
    for i, (a, b) in enumerate(spans):
        kind = "train" if i == 0 else "wagon"
        pid = f"{G}c{i}"
        svg, aspect = prop_svg(kind, pid)
        w = LOCO if i == 0 else WAGON
        h = w * aspect
        wheel_bottom = (186 if i == 0 else 182) / 200 * h  # svg y of the wheel bottoms -> on the rail
        flip = "transform:scaleX(-1);" if d > 0 else ""
        cars.append(f'<div id="{pid}w" class="car" style="left:{a:.0f}px;top:{GY - wheel_bottom - 4:.0f}px;width:{w}px;height:{h:.0f}px">'
                    f'<div style="width:100%;height:100%;{flip}">{svg}</div></div>')
    badges = []
    for ln in sc["lines"]:
        if ln.get("count") and int(ln["count"]) < len(spans):
            k = int(ln["count"])
            a, b = spans[k]
            bid = f"{G}b{k}"
            badges.append(f'<div id="{bid}" class="badge" style="left:{(a + b) / 2 - 85:.0f}px;top:{GY - 560:.0f}px">'
                          f'{str(k).translate(AR)}</div>')
            js.append(f'gsap.set("#{bid}",{{autoAlpha:0}});tl.fromTo("#{bid}",{{autoAlpha:0,scale:.3}},{{autoAlpha:1,scale:1,duration:.4,'
                      f'ease:"back.out(2.4)"}},{_f(ln["_start"])});'
                      f'tl.fromTo("#{G}c{k}w",{{y:0}},{{y:-26,duration:.16,yoyo:true,repeat:1,ease:"power1.out"}},{_f(ln["_start"])});')
    js.append(f'gsap.set("#{G}",{{x:0}});')
    smoke_start = sc["t0"]
    for i in range(3):
        js.append(f'tl.fromTo("#{G}c0-smoke{i}",{{scale:.4,opacity:.9,y:0}},{{scale:1.6,opacity:0,y:-90,duration:1.1,'
                  f'repeat:{int((t1 - smoke_start) / 1.1)},ease:"power1.out"}},{_f(smoke_start + i * .36)});')
    cur = x0
    for mv in hero.get("moves", []):
        a = time_ref(mv.get("at"), sc) + mv.get("dt", 0)
        dist = mv["to"] - cur
        du = mv.get("dur", 2.0)
        js.append(f'tl.to("#{G}",{{x:{mv["to"] - x0:.0f},duration:{_f(du)},ease:"{mv.get("ease", "power2.out")}"}},{_f(a)});')
        deg = abs(dist) / (2 * math.pi * 50) * 360
        js.append(f'tl.to("#{G} [id*=\'-wheel\']",{{rotation:"-={deg:.0f}",transformOrigin:"50% 50%",duration:{_f(du)},'
                  f'ease:"{mv.get("ease", "power2.out")}"}},{_f(a)});')
        if abs(dist) > 50:  # body rocks gently while rolling
            js.append(f'tl.fromTo("#{G}",{{y:0}},{{y:-5,duration:.14,yoyo:true,repeat:{_reps(du, .14)},ease:"sine.inOut"}},{_f(a)});')
        cur = mv["to"]
    for st in hero.get("struggle", []):
        a = time_ref(st.get("at"), sc) + st.get("dt", 0)
        du = st.get("dur", 2.0)
        js.append(f'tl.to("#{G} [id*=\'-wheel\']",{{rotation:"-=900",transformOrigin:"50% 50%",duration:{_f(du)},ease:"none"}},{_f(a)});'
                  f'tl.fromTo("#{G}",{{x:{cur - x0 - 5:.0f}}},{{x:{cur - x0 + 5:.0f},duration:.09,yoyo:true,repeat:{_reps(du, .09)},'
                  f'ease:"none"}},{_f(a)});')
    return (f'<div id="{G}" class="hero" style="left:{x0:.0f}px;top:0">{"".join(cars)}{"".join(badges)}</div>')


def _actor(S, name, act, sc, js, t1):
    P = f"{S}{name}"
    depth = act.get("depth", "front")
    fy = FRONT_Y if depth == "front" else GY
    s = (430 if depth == "front" else 400) / CHAR_H * act.get("scale", 1.0)
    w, h = CHAR_W * s, CHAR_H * s
    x = float(act.get("x", 540))
    face = act.get("face", 1)
    zi = 5 if depth == "front" else 3
    js.append(f'gsap.set("#{P}",{{transformOrigin:"50% 100%"}});gsap.set("#{P}-armL",{{rotation:30,transformOrigin:"50% 0%"}});'
              f'gsap.set("#{P}-armR",{{rotation:-30,transformOrigin:"50% 0%"}});gsap.set("#{P}-rig",{{transformOrigin:"50% 100%"}});'
              f'gsap.set("#{P}-flip",{{scaleX:{face}}});')
    t0 = sc["t0"]
    js.append(f'tl.fromTo("#{P}-rig",{{scaleY:1,scaleX:1}},{{scaleY:1.02,scaleX:.985,duration:.75,yoyo:true,'
              f'repeat:{_reps(t1 - t0, .75)},ease:"sine.inOut"}},{_f(t0)});')
    t = t0 + 0.5 + (sum(map(ord, name)) % 7) * .3
    while t < t1 - .3:  # blinks
        js.append(f'eye("{P}","closed",{_f(t)});eye("{P}","open",{_f(t + .12)});')
        t += 3.1
    pos = x
    if "from" in act:  # walks in from `from` to x
        js.append(f'gsap.set("#{P}",{{x:{act["from"] - x:.0f}}});tl.set("#{P}",{{x:{act["from"] - x:.0f}}},{_f(t0)});')
        pos = act["from"]
    for a in sorted(sc["world"].get("actions", []), key=lambda a: time_ref(a.get("at"), sc)):
        if a["who"] != name:
            continue
        at = time_ref(a.get("at"), sc) + a.get("dt", 0)
        du = a.get("dur", 1.0)
        do = a["do"]
        if do == "walk":
            to = a["to"]
            if to != pos:
                js.append(f'tl.to("#{P}-flip",{{scaleX:{1 if to > pos else -1},duration:.15}},{_f(at)});')
            js.append(f'tl.to("#{P}",{{x:{to - x:.0f},duration:{_f(du)},ease:"sine.inOut"}},{_f(at)});'
                      f'tl.fromTo("#{P}-rig",{{y:0,rotation:0}},{{y:-16,rotation:{3 if to > pos else -3},duration:.2,yoyo:true,'
                      f'repeat:{_reps(du, .2)},ease:"sine.inOut"}},{_f(at)});')
            pos = to
        elif do == "jump":
            js.append(f'jump("{P}",{_f(at)});')
        elif do in ("wave", "cheer"):
            js.append(f'pose("{P}","{do}",{_f(at)},{_f(at + du)});')
        elif do == "look":
            js.append(f'tl.to("#{P}-flip",{{scaleX:{a.get("face", -face)},duration:.18,ease:"power1.inOut"}},{_f(at)});')
        elif do == "push":
            lean = 13 * a.get("dir", -1)
            js.append(f'tl.to("#{P}",{{rotation:{lean},duration:.3,ease:"power2.out"}},{_f(at)});'
                      f'tl.to("#{P}-armL",{{rotation:{95 if lean < 0 else 150},duration:.25}},{_f(at)});'
                      f'tl.to("#{P}-armR",{{rotation:{-150 if lean < 0 else -95},duration:.25}},{_f(at)});'
                      f'tl.fromTo("#{P}-rig",{{scaleY:1}},{{scaleY:.94,duration:.22,yoyo:true,repeat:{_reps(du, .22)},ease:"sine.inOut"}},{_f(at)});'
                      f'tl.to("#{P}",{{rotation:0,duration:.35}},{_f(at + du)});tl.to("#{P}-armL",{{rotation:30,duration:.3}},{_f(at + du)});'
                      f'tl.to("#{P}-armR",{{rotation:-30,duration:.3}},{_f(at + du)});')
            if a.get("move"):
                js.append(f'tl.to("#{P}",{{x:{pos + a["move"] - x:.0f},duration:{_f(du)},ease:"power1.in"}},{_f(at)});')
                pos += a["move"]
        elif do in ("sad", "happy", "surprised", "smile"):
            mouth = {"sad": "sad", "happy": "wide", "surprised": "open", "smile": "smile"}[do]
            js.append(f'mouth("{P}","{mouth}",{_f(at)});')
            if do == "happy":
                js.append(f'eye("{P}","happy",{_f(at + .02)});eye("{P}","open",{_f(at + du)});mouth("{P}","smile",{_f(at + du)});')
            if do == "surprised":
                js.append(f'tl.fromTo("#{P}-rig",{{scale:1}},{{scale:1.08,duration:.15,yoyo:true,repeat:1}},{_f(at)});'
                          f'mouth("{P}","smile",{_f(at + du)});')
            if do == "sad":
                js.append(f'tl.to("#{P}-sec",{{rotation:-6,duration:.4}},{_f(at)});tl.to("#{P}-sec",{{rotation:0,duration:.4}},{_f(at + du)});'
                          f'mouth("{P}","smile",{_f(at + du)});')
    return (f'<div id="{P}" class="char" style="left:{x - w / 2:.0f}px;top:{fy - h * .93:.0f}px;width:{w:.0f}px;height:{h:.0f}px;z-index:{zi}">'
            f'<div class="shadow"></div><div id="{P}-flip" class="flip">{character_svg(name, P)}</div></div>')
