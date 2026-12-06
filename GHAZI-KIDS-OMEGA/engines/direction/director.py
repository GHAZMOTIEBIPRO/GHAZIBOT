"""Creative Director + Storyboard/Shot Planner for story_v2 scripts.

A story_v2 scene says what happens (beat, goal, set, actors, hero, actions, narration); this module decides how
it is filmed (shot size, camera keys, staging) and refuses staging that broke Phase III videos:
the hero floating above heads, wagons appearing without their engine, one background for the whole story,
one camera size throughout, characters covering what is being counted, rushed narration with no pauses.

plan(script)            -> {"scenes": [...], "issues": [...]}  before any compute (checked in the script stage)
finalize(tl, script)    -> shot_plan.json content with real timings, camera keys, screen sizes and the pace report
"""
from __future__ import annotations

from engines.rendering.world import FRONT_Y, GY, SETS, TIMES, to_screen

W = 1080
SHOT_ZOOM = {"wide": 0.85, "medium": 1.15, "close": 1.6}
LOCO, WAGON, COUPLE = 600, 480, 16   # world lengths; wagons overlap the coupler by COUPLE
CHAR_H = {"front": 430, "rail": 400}
AGE = {"4-6": {"gap": 0.75, "max_wps": 2.6, "max_caption_words": 9, "min_pause": 0.5},
       "7-9": {"gap": 0.5, "max_wps": 3.0, "max_caption_words": 12, "min_pause": 0.35}}
GROUND_HEROES = {"train", "car"}
ARC = ("setup", "event", "problem", "resolution", "ending")


# ------------------------------------------------------------------ geometry
def train_spans(front: float, direction: int, wagons: int) -> list[tuple[float, float]]:
    """World x spans [(left, right)] of the locomotive then each wagon, coupled in one row behind the front."""
    spans, back = [], front
    for i in range(wagons + 1):
        length = LOCO if i == 0 else WAGON
        if direction > 0:
            spans.append((back - length, back))
            back = back - length + COUPLE
        else:
            spans.append((back, back + length))
            back = back + length - COUPLE
    return spans


def time_ref(ref, sc: dict) -> float:
    """Absolute seconds for a scene-relative reference: number (s after t0), 'lN' (line N start), 'lNe' (line N end)."""
    if ref is None:
        return sc["t0"]
    if isinstance(ref, (int, float)):
        return sc["t0"] + float(ref)
    s = str(ref)
    if s.startswith("l"):
        end = s.endswith("e")
        i = int(s[1:-1] if end else s[1:])
        ln = sc["lines"][min(i, len(sc["lines"]) - 1)]
        return ln["_end"] if end else ln["_start"]
    raise ValueError(f"bad time ref {ref!r}")


def hero_front_at(hero: dict, t: float, sc: dict) -> float:
    x = float(hero.get("x", 540))
    for mv in hero.get("moves", []):
        a = time_ref(mv.get("at"), sc) + mv.get("dt", 0)
        b = a + mv.get("dur", 2.0)
        if t >= b:
            x = mv["to"]
        elif t > a:
            f = (t - a) / (b - a)
            f = 1 - (1 - f) ** 2 if "out" in mv.get("ease", "power2.out") else f
            x = x + (mv["to"] - x) * f
            break
        else:
            break
    return x


def _target_x(target, hero, sc, t, actors) -> float:
    if isinstance(target, (int, float)):
        return float(target)
    if target in actors:
        return float(actors[target].get("x", 540))
    if hero and str(target).startswith(("hero", "wagon")):
        front = hero_front_at(hero, t, sc)
        spans = train_spans(front, hero.get("dir", 1), hero.get("wagons", 0)) if hero["kind"] == "train" else [(front - 260, front + 260)]
        if target == "hero":
            return front - hero.get("dir", 1) * (LOCO / 2)
        if target == "hero_all":
            return (min(a for a, _ in spans) + max(b for _, b in spans)) / 2
        k = int(str(target)[5:])
        a, b = spans[min(k, len(spans) - 1)]
        return (a + b) / 2
    return 540.0


# ------------------------------------------------------------------ static plan (before TTS)
def plan(script: dict) -> dict:
    issues = []
    scenes = script["scenes"]
    age = AGE.get(script.get("age_band", "4-6"), AGE["4-6"])

    def err(i, rule, msg, sev="error"):
        issues.append({"severity": sev, "scene": i, "rule": rule, "msg": msg})

    beats = [s.get("beat") for s in scenes]
    if "setup" not in beats or "resolution" not in beats or not ({"event", "problem"} & set(beats)):
        err(None, "story_arc", f"needs setup, an event or problem, and a resolution; got {beats}")
    elif beats.index("setup") > min(beats.index(b) for b in ("event", "problem") if b in beats) or \
            beats.index("resolution") < max(beats.index(b) for b in ("event", "problem") if b in beats):
        err(None, "story_arc", f"beats out of order: {beats}")
    looks = {(s.get("set"), s.get("time", "morning")) for s in scenes}
    if len(scenes) >= 4 and len(looks) < 2:
        err(None, "background_variety", "every scene has the same set and light")
    shots = [s.get("shot", {}).get("type", "medium") for s in scenes]
    if len(set(shots)) < 2:
        err(None, "shot_variety", f"one shot size for the whole story: {shots[0]}")
    for i in range(len(shots) - 2):
        if shots[i] == shots[i + 1] == shots[i + 2]:
            err(i, "shot_variety", f"three {shots[i]} shots in a row", "warn")
    for i, s in enumerate(scenes):
        if s.get("set") not in SETS or s.get("time", "morning") not in TIMES:
            err(i, "set", f"unknown set/time {s.get('set')}/{s.get('time')}")
            continue
        hero = s.get("hero")
        if hero and hero["kind"] in GROUND_HEROES:
            if "y" in hero and hero["y"] != GY:
                err(i, "hero_grounded", f"{hero['kind']} must sit on the ground line (y={GY}), not y={hero['y']}")
            if hero["kind"] == "train" and not SETS[s["set"]].get("rails"):
                err(i, "hero_grounded", f"train in set '{s['set']}' which has no rails")
        for a in s.get("actions", []):
            if a.get("do") in ("flash", "strobe"):
                err(i, "photosensitivity", "flashing action")
        for ln in s["lines"]:
            words = len((ln.get("caption") or ln.get("say") or "").split())
            if words > age["max_caption_words"]:
                err(i, "caption_length", f"{words} words on one caption (max {age['max_caption_words']})", "warn")
            if ln.get("count") and hero and hero["kind"] == "train":
                spans = train_spans(hero.get("moves", [{}])[-1].get("to", hero.get("x", 540)), hero.get("dir", 1), hero.get("wagons", 0))
                k = int(ln["count"])
                if k < len(spans):
                    a, b = spans[k]
                    for name, act in s.get("actors", {}).items():
                        if act.get("depth", "front") == "front" and a - 60 < act.get("x", 540) < b + 60:
                            err(i, "count_visibility", f"{name} stands in front of wagon {k} while it is counted")
    return {"scenes": [{"beat": s.get("beat"), "goal": s.get("goal"), "set": s.get("set"), "time": s.get("time", "morning"),
                        "shot": s.get("shot", {}).get("type", "medium")} for s in scenes], "issues": issues}


# ------------------------------------------------------------------ camera + final plan (after TTS)
def camera_keys(sc: dict) -> list[dict]:
    """Absolute camera keys [{t, cx, z, dur}] for one storyboard scene with a world spec."""
    wd = sc["world"]
    shot = wd.get("shot", {})
    z0 = SHOT_ZOOM[shot.get("type", "medium")]
    hero, actors = wd.get("hero"), wd.get("actors", {})
    cams = shot.get("cam") or [{"at": 0, "cx": shot.get("focus", "hero" if hero else next(iter(actors), 540))}]
    keys = []
    for c in cams:
        t = time_ref(c.get("at", 0), sc) + c.get("dt", 0)
        keys.append({"t": round(t, 3), "cx": round(_target_x(c.get("cx", 540), hero, sc, t + c.get("dur", .8), actors), 1),
                     "z": c.get("z", z0), "dur": c.get("dur", 0.0 if not keys else 0.8)})
    if hero and hero.get("count_cam", True):
        for ln in sc["lines"]:
            if ln.get("count"):
                t = ln["_start"] - 0.25
                keys.append({"t": round(t, 3), "cx": round(_target_x(f"wagon{int(ln['count'])}", hero, sc, t, actors), 1),
                             "z": max(z0, 1.0), "dur": 0.55})
    keys.sort(key=lambda k: k["t"])
    keys[0]["dur"] = 0.0
    if shot.get("push", True):  # slow push across the scene so no shot is a still picture
        last = keys[-1]
        keys.append({"t": round(last["t"] + last["dur"], 3), "cx": last["cx"], "z": round(last["z"] * 1.05, 3),
                     "dur": round(max(.5, sc["t1"] - last["t"] - last["dur"]), 3), "ease": "sine.inOut"})
    return keys


def _transition(tl: dict, si: int) -> dict:
    sc = tl["scenes"][si]
    if si == 0:
        return {"type": "cut", "at": sc["t0"], "dur": 0}
    a, b = tl["scenes"][si - 1].get("world") or {}, sc.get("world") or {}
    same = (a.get("set"), a.get("time")) == (b.get("set"), b.get("time"))
    return {"type": "cut" if same else "fade", "at": sc["t0"], "dur": 0 if same else 0.3}


def finalize(tl: dict, script: dict) -> dict:
    age = AGE.get(script.get("age_band", "4-6"), AGE["4-6"])
    out, pace, issues = [], [], []
    spoken = [ln for sc in tl["scenes"] for ln in sc["lines"] if ln.get("wav")]
    for si, sc in enumerate(tl["scenes"]):
        wd = sc.get("world")
        if not wd:
            continue
        keys = camera_keys(sc)
        hero = wd.get("hero")
        k0 = keys[0]
        staging = {}
        for name, act in wd.get("actors", {}).items():
            depth = act.get("depth", "front")
            fy = FRONT_Y if depth == "front" else GY
            x, y = to_screen(act.get("x", 540), fy, k0["cx"], k0["z"], W)
            h = CHAR_H[depth] * k0["z"]
            staging[name] = {"world_x": act.get("x", 540), "depth": depth, "screen_feet": [round(x), round(y)], "screen_height": round(h)}
            if not (-80 < x < W + 80):
                issues.append({"severity": "warn", "scene": si, "rule": "framing", "msg": f"{name} starts off screen (x={x:.0f})"})
        if hero:
            front = hero_front_at(hero, k0["t"], sc)
            staging["hero"] = {"kind": hero["kind"], "wagons": hero.get("wagons", 0), "coupled": True, "on_ground_line": True,
                               "front_world_x_at_start": round(front)}
        out.append({"scene": si, "beat": wd.get("beat"), "goal": wd.get("goal"), "main": wd.get("main"),
                    "set": wd.get("set"), "time": wd.get("time"), "colours": TIMES[wd.get("time", "morning")][:6],
                    "layers": ["sky", "far x0.25", "mid x0.6", "ground x1.0 (track, actors, hero)", "fg x1.35"],
                    "shot": wd.get("shot", {}).get("type", "medium"), "camera": keys, "staging": staging,
                    "motion": [f'{a["who"]}:{a["do"]}@{a.get("at", 0)}' for a in wd.get("actions", [])],
                    "dialogue": [{"who": ln["who"], "text": ln.get("caption") or ln.get("say"), "start": ln["_start"], "end": ln["_end"]}
                                 for ln in sc["lines"]],
                    "sfx": sc.get("sfx", []), "transition": _transition(tl, si)})
    for i, ln in enumerate(spoken):
        dur = ln["_end"] - ln["_start"]
        words = len((ln.get("caption") or ln.get("say")).split())
        nxt = spoken[i + 1]["_start"] if i + 1 < len(spoken) else tl["duration"]
        row = {"text": ln.get("caption") or ln.get("say"), "words": words, "seconds": round(dur, 2),
               "words_per_second": round(words / max(dur, .1), 2), "pause_after": round(nxt - ln["_end"], 2)}
        pace.append(row)
        if row["words_per_second"] > age["max_wps"]:
            issues.append({"severity": "warn", "scene": None, "rule": "pace", "msg": f"{row['words_per_second']} words/s: «{row['text']}»"})
        if i + 1 < len(spoken) and row["pause_after"] < age["min_pause"]:
            issues.append({"severity": "warn", "scene": None, "rule": "pause",
                           "msg": f"{row['pause_after']} s pause after «{row['text']}»"})
    return {"version": 1, "age_band": script.get("age_band"), "scenes": out, "pace": pace, "issues": issues,
            "static_issues": plan(script)["issues"]}
