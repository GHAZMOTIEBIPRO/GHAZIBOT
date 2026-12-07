"""Phase VI creative directions: wordless story shapes that differ in structure, not only in colour.

Each direction is a different kind of story a child understands without words:
    chain     - a domino chain reaction that stops, gets fixed by a friend, and ends in a surprise
    chase     - a runaway thing escapes three times (rule of three) and comes back in a funny way
    grow      - a tiny seed is planted, nothing happens, then it grows into a giant magic tree
    guess     - three boxes: two silly surprises, a pause, then the real treasure (the viewer guesses)
    course    - an obstacle-course race where the leader trips and the other one helps (finish together)
    copycat   - a robot copies a dance on the beat, overdoes one move and gets dizzy
    hideseek  - a pet hides, peeks out whenever the seeker looks away, and is found with a hug
Comic emotes (! ? z) and acting carry the meaning; there is no speech and no on-screen text.
Every direction returns a spec with Arabic and English titles, descriptions and tags.
"""
from __future__ import annotations

import math
import random

from engines.blocky.stories import BOTS, BRIGHT, CAST, FEM, JELLIES, KIDS, PETS, V2, Story, V, close, est, medium, sweep

NAME_EN = {"boko": "Boko", "lulu": "Lulu", "nana": "Nana", "tik": "Tik", "miso": "Miso", "koko": "Koko", "bunduq": "Bunduq",
           "jelly": "Jelly", "pinky": "Pinky", "dubdub": "Dubdub"}
WORLDS = ["meadow", "forest", "desert", "snow", "candy", "beach", "autumn", "mushroom", "reef", "sky", "toytown", "jungle", "moon"]
WORLD_AR = {"meadow": "المرج", "forest": "الغابة", "desert": "الصحراء", "snow": "الثلج", "candy": "أرض الحلوى", "beach": "الشاطئ",
            "autumn": "غابة الخريف", "mushroom": "غابة الفطر", "reef": "قاع البحر", "sky": "الجزر الطائرة", "toytown": "مدينة الألعاب",
            "jungle": "الأدغال", "moon": "القمر"}
WORLD_EN = {"meadow": "the meadow", "forest": "the forest", "desert": "the desert", "snow": "the snow", "candy": "Candy Land",
            "beach": "the beach", "autumn": "the autumn woods", "mushroom": "the mushroom woods", "reef": "the coral reef",
            "sky": "the sky islands", "toytown": "Toy Town", "jungle": "the jungle", "moon": "the moon"}
TIMES = ["day", "day", "day", "golden", "sunset", "night"]
TAGS_EN = ["kids cartoon", "no words", "funny shorts", "3D animation", "kids stories", "family friendly"]


def N(c):
    return CAST[c]["name"]


def E(c):
    return NAME_EN[c]


def he(c):
    return "she" if c in FEM else "he" if CAST[c]["kind"] in ("kid", "robot") else "it"


def his(c):
    return "her" if c in FEM else "his" if CAST[c]["kind"] in ("kid", "robot") else "its"


def tall(c):
    return CAST[c]["kind"] in ("kid", "robot")


def pick_world(R, world=None, time=None):
    w = world or R.choice(WORLDS)
    t = "night" if w == "moon" else time or R.choice(TIMES)
    if w == "reef" and t == "night":
        t = "day"
    return w, t


def finish(s: Story, dur, title, desc, tags, cast, keys, title_en, desc_en, tags_en, direction, parts):
    sp = s.done(round(dur, 1), title, desc, tags, cast, keys)
    sp["signature"] = "|".join([direction, ",".join(sorted(cast)), sp["world"]["biome"], sp["world"]["time"], ",".join(keys)])
    sp.update(direction=direction, title_en=title_en, description_en=desc_en, tags_en=list(dict.fromkeys(tags_en + TAGS_EN)), parts=parts,
              score=True)
    sp["render"].update(soft=True, shadow=1536)
    sp["shots"].sort(key=lambda x: x["t0"])
    return sp


def arc(p0, p1, t0, t1, h, n=4, y0=0.05):
    """Keys for a hop through the air from p0 to p1 (x, z) peaking at height h (starts with a rest key at t0)."""
    out = [{"t": round(t0, 2), "to": [p0[0], y0, p0[1]]}]
    for i in range(1, n + 1):
        k = i / n
        out.append({"t": round(t0 + (t1 - t0) * k, 2), "to": [p0[0] + (p1[0] - p0[0]) * k, h * math.sin(math.pi * k) + 0.05,
                                                              p0[1] + (p1[1] - p0[1]) * k], "ease": "linear"})
    return out


# ------------------------------------------------------------------ 1. chain reaction
def d_chain(s: Story, R, parts):
    hero = parts.get("hero") or R.choice(KIDS + BOTS)
    buddy = parts.get("buddy") or R.choice([c for c in KIDS + BOTS + PETS if c != hero])
    surprise = parts.get("surprise") or R.choice(["jelly", "pinky", "balloon", "star", "cake"])
    world, time = pick_world(R, parts.get("world"), parts.get("time"))
    s.world(world, time, lamps=[[-6, -3], [6, -3]] if time == "night" else None)
    n, gap = 13, 7
    pts = []
    for i in range(n):
        u = i / (n - 1)
        pts.append((-4.2 + 8.4 * u, 1.6 - 3.2 * u + 1.1 * math.sin(2 * math.pi * u)))
    cols = R.sample(BRIGHT, 3)
    t_push = 3.3
    times = []
    for i, (x, z) in enumerate(pts):
        nx, nz = pts[min(i + 1, n - 1)] if i < n - 1 else (x + (x - pts[i - 1][0]), z + (z - pts[i - 1][1]))
        rot = math.degrees(math.atan2(nx - x, nz - z))
        tt = t_push + 0.25 + i * 0.22 if i < gap else 8.4 + (i - gap) * 0.22
        times.append(tt)
        d = s.prop("domino", round(x, 2), round(z, 2), rot=round(rot, 1), topple=round(tt, 2), color=cols[i % 3])
        if i == gap:
            d["appear"] = 7.75
        s.sfx(tt + 0.25, "clack")
    x0, z0 = pts[0]
    d0 = math.atan2(pts[1][0] - x0, pts[1][1] - z0)
    s.actor(hero, -7.5, 3.2, face=90)
    s.actor(buddy, 6.5, 4.2, face=-90)
    hx, hz = x0 - math.sin(d0) * 1.0, z0 - math.cos(d0) * 1.0
    s.move(hero, 0.3, 2.6, round(hx, 2), round(hz, 2), face=round(math.degrees(d0)))
    s.act(hero, 2.6, "proud", 0.6)
    s.act(hero, t_push - 0.2, "push", 0.7)
    s.sfx(t_push, "pop")
    # the chain stops at the gap
    t_stop = times[gap - 1] + 0.4
    s.act(hero, t_stop + 0.2, "surprised", 0.9)
    s.act(hero, t_stop + 1.1, "worried", 1.4)
    gx, gz = pts[gap]
    s.move(buddy, t_stop + 0.6, t_stop + 2.4, round(gx + 0.9, 2), round(gz + 0.6, 2), face=-120)
    carried = s.prop("domino", 6.5, 4.2, rot=0, color=cols[gap % 3], scale=0.6)
    carried["carry"] = {"who": buddy, "t0": 0, "t1": 7.75, "off": [0, 2.5 if tall(buddy) else 1.5, 0.3]}
    carried["hide"] = 7.75
    s.act(buddy, 7.7, "push", 0.5)
    s.fx(7.8, "sparkle", gx, 1.0, gz)
    s.sfx(7.8, "sparkle")
    s.act(hero, 7.9, "happy", 0.6)
    s.act(buddy, 8.15, "push", 0.4)
    # the end of the chain: a ball rolls to a bell, the bell rings, the box opens
    lx, lz = pts[-1]
    t_last = times[-1]
    ball = s.prop("ball", round(lx + 0.8, 2), round(lz - 0.4, 2), color=R.choice(BRIGHT))
    bell = (lx - 1.0, -5.6)
    ball["moves"] = [{"t": t_last + 0.3, "to": [lx + 0.8, 0, lz - 0.4]}, {"t": t_last + 1.5, "to": [bell[0] + 0.6, 0, bell[1] + 0.5]}]
    s.sfx(t_last + 0.4, "roll")
    t_ring = t_last + 1.5
    s.prop("bell", round(bell[0], 2), bell[1], ring=round(t_ring, 2), color="#ffca28")
    s.sfx(t_ring, "bell")
    s.prop("gift", -1.6, -5.4, open=round(t_ring + 0.7, 2), color=R.choice(BRIGHT))
    t_rev = t_ring + 0.8
    if surprise in ("jelly", "pinky") and surprise not in (hero, buddy):
        s.actor(surprise, -1.6, -5.4, face=0)
        s.spec["actors"][surprise]["scaleKeys"] = [[0, 0.001], [t_rev, 0.001], [t_rev + 0.5, 1.0]]
        s.act(surprise, t_rev + 0.6, "jump", 0.7)
        s.act(surprise, t_rev + 1.5, "wave", 1.4)
        extra = [surprise]
        sur_ar, sur_en = f"صديقًا جديدًا اسمه {N(surprise)}", f"a new friend, {E(surprise)}"
    else:
        surprise = surprise if surprise in ("balloon", "star", "cake") else "star"
        s.prop(surprise, -1.6, -5.4, y=0.7, appear=round(t_rev, 2), color=R.choice(BRIGHT) if surprise == "balloon" else None)
        extra = []
        sur_ar = {"balloon": "بالونًا ملونًا", "star": "نجمة لامعة", "cake": "كعكة"}[surprise]
        sur_en = {"balloon": "a bright balloon", "star": "a shining star", "cake": "a cake"}[surprise]
    s.fx(t_rev, "confetti", -1.6, 2.2, -5.4)
    s.sfx(t_rev, "tada")
    s.move(hero, t_rev + 0.4, t_rev + 2.0, -0.4, -2.6, face=180)
    s.move(buddy, t_rev + 0.5, t_rev + 2.1, -3.0, -2.8, face=180)
    s.turn(hero, t_rev + 2.3, 0)
    s.turn(buddy, t_rev + 2.4, 0)
    s.act(hero, t_rev + 2.6, "dance", 2.4, beats=4)
    s.act(buddy, t_rev + 2.7, "dance", 2.4, beats=4)
    dur = max(15.8, t_rev + 5.2)
    # camera
    est(s, 0, 2.6, look=(0, 0.6, 0), wide=0.85)
    close(s, 2.6, t_push + 0.4, hero)
    s.shot(t_push + 0.4, t_stop, **{"from": [-3.5, 2.2, 5.0]}, to=[0.5, 2.0, 4.0], look=[-2.5, 0.6, 0.5], lookTo=[gx - 0.5, 0.6, gz])
    s.shot(t_stop, t_stop + 1.9, follow=hero, offset=[0.8, 2.1, 3.0], lookOff=[0, 1.6, 0], fov=44, push=0.15)
    medium(s, t_stop + 1.9, 8.2, buddy, side=-1)
    s.shot(8.2, t_last + 0.2, **{"from": [gx - 1.0, 2.4, gz + 4.6]}, to=[lx - 0.5, 2.4, lz + 4.4], look=[gx, 0.5, gz], lookTo=[lx, 0.5, lz])
    s.shot(t_last + 0.2, t_rev - 0.1, **{"from": [bell[0] + 3.2, 2.0, bell[1] + 4.0]}, to=[bell[0] + 2.4, 2.2, bell[1] + 3.2],
           look=[bell[0], 1.2, bell[1]])
    s.shot(t_rev - 0.1, t_rev + 2.2, **{"from": [-0.6, 2.2, -1.4]}, to=[-0.9, 2.4, -2.0], look=[-1.6, 1.2, -5.4], push=0.1)
    sweep(s, t_rev + 2.2, dur, look=(-1.2, 1.2, -3.4), r=7.0, y=3.0, a0=0.4, a1=-0.3)
    cast = [hero, buddy] + extra
    title = R.choice([f"سلسلة {N(hero)} العجيبة", "سقطت قطع الدومينو… ثم؟", f"{N(hero)} و{N(buddy)} والدومينو الطويل"])
    title_en = R.choice([f"{E(hero)}'s Amazing Domino Chain", "The Dominoes Stopped... Then What?", f"{E(hero)}, {E(buddy)} and the Long Domino Run"])
    desc = (f"{V(hero, 'يدفع')} {N(hero)} أول قطعة دومينو فتتساقط القطع واحدة بعد الأخرى، ثم تتوقف عند فجوة. "
            f"{V(buddy, 'يحضر')} {N(buddy)} القطعة الناقصة فتكمل السلسلة طريقها حتى يرن الجرس ويفتح الصندوق عن {sur_ar}.")
    desc_en = (f"{E(hero)} pushes the first domino and the whole line falls... until it stops at a gap. {E(buddy)} brings the missing "
               f"piece, the chain rolls on, rings the bell and opens the box: {sur_en}!")
    return finish(s, dur, title, desc, ["دومينو", "تفاعل متسلسل", "تعاون", "مفاجأة", WORLD_AR[world]], cast, ["domino", str(surprise)],
                  title_en, desc_en, ["domino", "chain reaction", "satisfying", "teamwork", "surprise"], "chain",
                  {"hero": hero, "buddy": buddy, "surprise": surprise, "world": world, "time": time})


# ------------------------------------------------------------------ 2. runaway chase (rule of three)
def d_chase(s: Story, R, parts):
    hero = parts.get("hero") or R.choice(KIDS + BOTS)
    pet = parts.get("buddy") or R.choice(PETS)
    thing = parts.get("thing") or R.choice(["hat", "ball", "balloon"])
    world, time = pick_world(R, parts.get("world"), parts.get("time"))
    s.world(world, time, lamps=[[-6, -3], [6, -3]] if time == "night" else None)
    s.actor(hero, -3.0, 2.6, face=30)
    s.actor(pet, 4.5, -3.5, face=-60)
    s.act(pet, 0.4, "sleep", 8.6)
    A, B, C = (2.6, -0.6), (-2.8, -3.6), (4.2, -3.2)
    hy = 2.45 if CAST[hero]["kind"] == "kid" else 2.35
    col = R.choice(BRIGHT)
    th = s.prop(thing, -3.0, 2.6, y=0 if thing != "balloon" else -1.2, color=col)
    hold = [0, hy, 0] if thing == "hat" else [0.5, 1.2, 0.3] if thing == "ball" else [0.4, 1.4, 0]
    th["carry"] = {"who": hero, "t0": 0, "t1": 2.2, "off": hold}
    s.act(hero, 0.5, "proud", 1.4)
    # escape 1: a gust (or a slip) sends it away
    gust = "whoosh"
    th["moves"] = arc((-3.0, 2.6), A, 2.2, 3.2, 2.8, y0=hold[1]) + arc(A, B, 4.7, 5.6, 2.2) + arc(B, C, 8.3, 9.4, 3.4)
    th["pos"] = [-3.0, 0, 2.6]
    s.sfx(2.2, gust)
    s.fx(2.2, "puff", -3.0, 2.0, 2.6)
    s.act(hero, 2.3, "surprised", 0.8)
    s.move(hero, 3.0, 4.4, A[0] - 1.0, A[1] + 0.7, face=120)
    s.act(hero, 4.45, "push", 0.4)
    s.sfx(4.7, "boing")
    s.act(hero, 5.0, "fall", 1.0)
    s.sfx(5.1, "slide_down")
    s.act(hero, 6.1, "worried", 0.9)
    # escape 2: sneaking up slowly, then a pounce
    s.move(hero, 6.4, 8.0, B[0] + 1.3, B[1] + 0.9, face=-120)
    s.act(hero, 8.05, "jump", 0.8, h=1.0)
    s.sfx(8.1, "slide_up")
    s.sfx(9.4, "boing")
    # escape 3: it lands on the sleeping pet, who wakes up wearing / holding it
    t_land = 9.45
    land = {"who": pet, "t0": t_land, "off": [0, 1.55 if thing == "hat" else 1.0, 0.2] if thing != "balloon" else [0.3, 1.3, 0]}
    s.act(pet, t_land + 0.1, "surprised", 0.7)
    s.act(pet, t_land + 0.9, "proud", 1.4)
    s.act(hero, t_land + 0.4, "dizzy", 1.0)
    s.act(hero, t_land + 1.5, "laugh", 1.4)
    s.sfx(t_land + 1.6, "giggle_tune")
    # the pet brings it back
    s.move(pet, t_land + 3.0, t_land + 4.6, B[0] + 2.2, B[1] + 1.6, face=-130)
    s.act(pet, t_land + 4.7, "hop", 0.5)
    t_back = t_land + 5.3
    s.sfx(t_back, "pop")
    s.fx(t_back, "hearts", B[0] + 1.4, 2.2, B[1] + 1.2)
    s.act(hero, t_back + 0.2, "love", 1.2)
    s.act(hero, t_back + 1.4, "dance", 2.2, beats=4)
    s.act(pet, t_back + 1.5, "dance", 2.2, beats=4)
    th["carries"] = [{"who": pet, "t0": t_land, "t1": t_back, "off": land["off"]},
                     {"who": hero, "t0": t_back, "off": hold}]
    dur = max(15.8, t_back + 3.9)
    est(s, 0, 2.2, look=(-1.5, 0.9, 1.0), wide=0.7)
    s.shot(2.2, 4.4, **{"from": [-1.0, 2.6, 6.8]}, to=[0.5, 2.8, 6.2], look=[-1.2, 1.4, 1.0], lookTo=[A[0], 0.8, A[1]])
    close(s, 4.4, 6.4, hero, side=-1)
    s.shot(6.4, 8.3, follow=hero, offset=[1.6, 1.6, 4.4], lookOff=[0, 0.9, -1.0], fov=46)
    s.shot(8.3, t_land + 0.3, **{"from": [0.5, 3.2, 3.5]}, to=[1.5, 3.0, 2.0], look=[B[0], 1.5, B[1]], lookTo=[C[0], 0.8, C[1]])
    close(s, t_land + 0.3, t_land + 2.4, pet, side=1)
    medium(s, t_land + 2.4, t_back + 0.2, pet, side=-1)
    sweep(s, t_back + 0.2, dur, look=(B[0] + 1.6, 1.0, B[1] + 1.4), r=6.5, y=2.6, a0=0.35, a1=-0.3)
    ar = {"hat": "القبعة", "ball": "الكرة", "balloon": "البالون"}[thing]
    en = {"hat": "hat", "ball": "ball", "balloon": "balloon"}[thing]
    title = R.choice([f"{ar} الهاربة", f"{N(hero)} {V(hero, 'يلاحق')} {ar}", f"أين ذهبت {ar}؟" if thing != "balloon" else "أين ذهب البالون؟"])
    title_en = R.choice([f"The Runaway {en.title()}", f"{E(hero)} Chases the {en.title()}", f"Come Back, Little {en.title()}!"])
    desc = (f"{ar} تهرب من {N(hero)} ثلاث مرات: مع الريح، ثم بقفزة، ثم تطير بعيدًا… وتهبط على {N(pet)} النائم! "
            f"{V(pet, 'يعيد')} {N(pet)} {ar} إلى صاحبها، ويضحك الجميع.")
    desc_en = (f"{E(hero)}'s {en} runs away three times: with the wind, with a bounce, then high in the air... and lands right on "
               f"sleepy {E(pet)}! {E(pet)} brings it back and everyone laughs.")
    return finish(s, dur, title, desc, ["كوميديا", "مطاردة", "حيوانات", "ضحك", WORLD_AR[world]], [hero, pet], [thing, "chase"],
                  title_en, desc_en, ["funny", "chase", "pets", "comedy", "slapstick"], "chase",
                  {"hero": hero, "buddy": pet, "thing": thing, "world": world, "time": time})


# ------------------------------------------------------------------ 3. the magic seed
def d_grow(s: Story, R, parts):
    hero = parts.get("hero") or R.choice(KIDS + BOTS)
    buddy = parts.get("buddy") or R.choice([c for c in PETS + JELLIES + KIDS if c != hero])
    fruit = parts.get("fruit") or R.choice(["apple", "star", "balloon", "gift"])
    world, time = pick_world(R, parts.get("world"), parts.get("time"))
    s.world(world, time, lamps=[[-6, -3], [6, -3]] if time == "night" else None)
    px, pz = 0.0, -3.2
    s.prop("pot", px, pz, color=R.choice(["#ff8a65", "#90caf9", "#ce93d8"]))
    s.prop("sprout", px, pz, y=0.12, scale=0.7, hide=8.4)
    s.actor(hero, -4.0, 1.8, face=90)
    s.actor(buddy, 4.0, 1.6, face=-90)
    can = s.prop("can", -4.0, 1.8, color="#4fc3f7")
    can["carry"] = {"who": hero, "t0": 0, "t1": 5.4, "off": [0.5, 1.0 if tall(hero) else 0.6, 0.4]}
    can["hide"] = 5.4
    s.move(hero, 0.3, 2.2, px - 1.4, pz + 0.9, face=120)
    s.act(hero, 2.4, "push", 1.4)
    s.fx(2.6, "splash", px, 1.0, pz)
    s.sfx(2.6, "splash")
    s.move(buddy, 1.2, 3.2, px + 1.6, pz + 1.0, face=-120)
    # nothing happens... they wait and fall asleep
    s.act(hero, 4.0, "think", 1.2)
    s.act(buddy, 4.2, "think", 1.0)
    s.act(hero, 5.4, "sleep", 3.4)
    s.act(buddy, 5.6, "sleep", 3.2)
    s.sfx(5.8, "lullaby")
    # the tree grows (blocks grow from the ground up), then leaves, then fruit
    trunk_c = "#8d6e63" if world != "candy" else "#fafafa"
    t0 = 8.6
    s.spec["builds"].append({"t0": t0, "dt": 0.22, "blocks": [[px, y, pz, trunk_c] for y in range(0, 6)], "grow": True})
    leaf = {"autumn": ["#ff8f00", "#e65100"], "candy": ["#ff80ab", "#b388ff"], "snow": ["#2e7d32", "#ffffff"], "moon": ["#80deea", "#b39ddb"],
            "reef": ["#ff8a80", "#80cbc4"]}.get(world, ["#43a047", "#66bb6a"])
    cells = [(x, y, z) for y in (5, 6, 7) for x in (-2, -1, 0, 1, 2) for z in (-1, 0, 1) if abs(x) + abs(y - 6) < 3 + (z == 0)]
    s.spec["builds"].append({"t0": t0 + 1.4, "dt": 0.04, "blocks": [[px + x, y, pz + z, leaf[(x + y + z) % 2]] for x, y, z in cells],
                             "grow": True})
    s.sfx(t0, "grow")
    s.sfx(t0 + 1.4, "sparkle")
    t_wake = t0 + 0.7
    s.act(hero, t_wake, "surprised", 1.0)
    s.act(buddy, t_wake + 0.2, "surprised", 1.0)
    t_fruit = t0 + 3.0
    spots = [(-1.6, 5.2, 1.8), (1.4, 5.0, 1.8), (0.2, 6.6, 1.7)]
    fcol = R.sample(BRIGHT, 3)
    drop_to = [(px - 1.0, pz + 1.6), (px + 1.0, pz + 1.7), (px, pz + 2.6)]
    for i, ((fx, fy, fz), dst) in enumerate(zip(spots, drop_to)):
        p = s.prop(fruit, px + fx, pz + fz, y=fy, appear=round(t_fruit + i * 0.3, 2), color=fcol[i] if fruit != "apple" else None)
        if fruit != "balloon":
            p["moves"] = [{"t": t_fruit + 1.6 + i * 0.35, "to": [px + fx, fy, pz + fz]},
                          {"t": t_fruit + 2.3 + i * 0.35, "to": [dst[0], 0.0, dst[1]], "ease": "linear"}]
            s.sfx(t_fruit + 2.3 + i * 0.35, "pop")
        s.sfx(t_fruit + i * 0.3, "chime" if i == 2 else "tick")
    s.move(hero, t_fruit + 0.6, t_fruit + 1.6, px - 1.2, pz + 2.4, face=180)
    s.move(buddy, t_fruit + 0.7, t_fruit + 1.7, px + 1.3, pz + 2.5, face=180)
    t_end0 = t_fruit + 3.6
    s.turn(hero, t_end0, 0)
    s.turn(buddy, t_end0 + 0.1, 0)
    s.act(hero, t_end0 + 0.2, "celebrate", 2.0)
    s.act(buddy, t_end0 + 0.3, "jump", 0.7)
    s.fx(t_end0 + 0.2, "sparkle", px, 3.0, pz + 1.0, n=26)
    dur = max(15.8, t_end0 + 2.8)
    est(s, 0, 2.3, look=(px, 0.8, pz + 1.5), wide=0.75)
    s.shot(2.3, 4.0, **{"from": [px - 3.8, 2.3, pz + 3.6]}, to=[px - 3.4, 2.1, pz + 3.1], look=[px - 0.8, 1.0, pz + 0.4])
    s.shot(4.0, 5.4, **{"from": [px + 0.6, 1.4, pz + 3.2]}, to=[px + 0.4, 1.3, pz + 2.6], look=[px, 0.7, pz], fov=42, push=0.1)
    s.shot(5.4, t0, **{"from": [px + 3.6, 1.8, pz + 4.4]}, to=[px + 3.0, 1.7, pz + 3.8], look=[px, 1.0, pz + 1.0], still=True)
    s.shot(t0, t0 + 2.6, **{"from": [px + 1.6, 0.8, pz + 5.2]}, to=[px + 2.0, 1.4, pz + 7.4], look=[px, 1.2, pz], lookTo=[px, 5.6, pz],
           fit=False)
    close(s, t0 + 2.6, t_fruit + 0.6, hero, side=-1)
    s.shot(t_fruit + 0.6, t_end0, **{"from": [px + 3.2, 3.8, pz + 7.0]}, to=[px + 2.2, 3.4, pz + 6.4], look=[px, 3.2, pz])
    sweep(s, t_end0, dur, look=(px, 2.2, pz + 1.4), r=8.0, y=3.4, a0=0.4, a1=-0.3)
    far = {"apple": "تفاحًا", "star": "نجومًا", "balloon": "بالونات", "gift": "هدايا"}[fruit]
    fen = {"apple": "apples", "star": "stars", "balloon": "balloons", "gift": "presents"}[fruit]
    title = R.choice(["البذرة السحرية", f"شجرة {N(hero)} العملاقة", f"{N(hero)} {V(hero, 'يزرع')} بذرة… وماذا حدث؟"])
    title_en = R.choice(["The Magic Seed", f"{E(hero)}'s Giant Tree", f"{E(hero)} Plants a Seed... Watch What Grows!"])
    desc = (f"{V(hero, 'يزرع')} {N(hero)} بذرة صغيرة ويسقيها، ثم {V2(hero, buddy, 'ينتظران')} حتى {V2(hero, buddy, 'ينامان')}… "
            f"وفجأة تنمو شجرة عملاقة تثمر {far}!")
    desc_en = (f"{E(hero)} plants a tiny seed and waters it. Nothing happens... so {E(hero)} and {E(buddy)} fall asleep. Then a giant "
               f"tree grows and gives them {fen}!")
    return finish(s, dur, title, desc, ["بذرة سحرية", "مفاجأة", "طبيعة", "صبر", WORLD_AR[world]], [hero, buddy], ["seed", fruit],
                  title_en, desc_en, ["magic seed", "surprise", "growing", "patience", "nature"], "grow",
                  {"hero": hero, "buddy": buddy, "fruit": fruit, "world": world, "time": time})


# ------------------------------------------------------------------ 4. which box? (guessing game)
SILLY = ["chick", "spring", "bubbles", "fish", "sock"]


def d_guess(s: Story, R, parts):
    hero = parts.get("hero") or R.choice(KIDS + BOTS)
    buddy = parts.get("buddy") or R.choice([c for c in KIDS + BOTS + PETS + JELLIES if c != hero])
    silly = parts.get("silly") or R.sample(["spring", "bubbles", "fish", "chick"], 2)
    prize = parts.get("prize") or R.choice(["cake", "star", "balloon", "gem"])
    kind = parts.get("boxes") or R.choice(["gift", "door"])
    world, time = pick_world(R, parts.get("world"), parts.get("time"))
    s.world(world, time, lamps=[[-6, -3], [6, -3]] if time == "night" else None)
    xs, z = [-2.6, 0.0, 2.6], -4.0
    cols = R.sample(BRIGHT, 3)
    opens = [4.0, 7.6, 12.0]
    for x, c, to in zip(xs, cols, opens):
        s.prop(kind, x, z, color=c, open=to, rot=0)
    s.actor(hero, -5.5, 2.4, face=90)
    s.actor(buddy, 5.5, 2.6, face=-90)
    s.move(hero, 0.2, 2.2, -2.6, -2.2, face=180)
    s.move(buddy, 0.4, 2.4, 1.4, 0.6, face=200)
    s.act(hero, 2.4, "think", 1.2)
    s.act(buddy, 2.6, "clap", 1.0)
    extra, said_ar, said_en = [], [], []
    for i, (thing, to) in enumerate(zip(silly, opens[:2])):
        x = xs[i]
        s.act(hero, to - 0.5, "push", 0.5)
        s.sfx(to, "pop")
        s.fx(to + 0.05, "puff", x, 1.2, z)
        if thing == "chick" and "koko" not in (hero, buddy):
            s.actor("koko", x, z, face=0)
            s.spec["actors"]["koko"]["scaleKeys"] = [[0, 0.001], [to + 0.1, 0.001], [to + 0.5, 1.0]]
            s.act("koko", to + 0.6, "hop", 0.5)
            s.move("koko", to + 1.2, to + 3.0, x - 2.6, z + 4.5, face=0)
            s.sfx(to + 0.6, "chirp")
            extra.append("koko")
            said_ar.append(f"{N('koko')} الصغير")
            said_en.append("a little chick")
        elif thing == "spring":
            p = s.prop("block", x, z, y=0.3, appear=to, color="#90a4ae", scale=0.4)
            p["moves"] = [{"t": to + 0.05, "to": [x, 0.3, z]}, {"t": to + 0.35, "to": [x, 2.8, z]}, {"t": to + 0.9, "to": [x, 0.3, z]}]
            s.sfx(to + 0.1, "boing")
            said_ar.append("نابضًا يقفز")
            said_en.append("a bouncy spring")
        elif thing == "bubbles":
            s.fx(to + 0.1, "bubbles", x, 1.2, z)
            s.sfx(to + 0.2, "bubble")
            said_ar.append("فقاعات")
            said_en.append("bubbles")
        else:
            p = s.prop("fish", x, z, y=0.9, appear=to, color=R.choice(BRIGHT))
            p["moves"] = arc((x, z), (x + 0.6, z + 1.4), to + 0.1, to + 0.9, 1.6)
            s.sfx(to + 0.2, "slide_up")
            said_ar.append("سمكة صغيرة")
            said_en.append("a little fish")
        s.act(hero, to + 0.3, "surprised" if i == 0 else "laugh", 1.2)
        s.act(buddy, to + 0.5, "laugh", 1.2)
        if i == 0:
            s.move(hero, 5.8, 6.8, 0.0, -2.2, face=180)
    # the pause before the last box: the viewer guesses too
    s.move(hero, 9.4, 10.4, 2.6, -2.2, face=180)
    s.act(hero, 10.5, "think", 1.2)
    s.act(buddy, 10.4, "worried", 1.2)
    s.sfx(10.5, "drumroll")
    s.act(hero, 11.6, "push", 0.5)
    to = opens[2]
    s.sfx(to, "tada")
    s.fx(to + 0.05, "confetti", 2.6, 2.4, z)
    s.prop(prize, 2.6, z, y=0.9 if prize != "balloon" else 0, appear=to + 0.1, color=R.choice(BRIGHT) if prize == "balloon" else None)
    s.act(hero, to + 0.4, "celebrate", 2.2)
    s.act(buddy, to + 0.6, "jump", 0.7)
    s.move(buddy, to + 1.4, to + 2.4, 1.2, -2.0, face=180)
    s.turn(hero, to + 2.6, 0)
    s.turn(buddy, to + 2.6, 0)
    s.act(hero, to + 2.8, "love", 1.4)
    s.act(buddy, to + 2.9, "dance", 1.8, beats=3)
    dur = max(15.8, to + 4.4)
    est(s, 0, 2.4, look=(0, 0.9, z + 1.5), wide=0.75)
    s.shot(2.4, 3.6, follow=hero, offset=[1.2, 2.0, 3.2], lookOff=[0, 1.5, 0], fov=45)
    s.shot(3.6, 5.8, **{"from": [-1.6, 2.0, 0.6]}, to=[-1.9, 2.0, 0.0], look=[xs[0], 1.0, z])
    medium(s, 5.8, 7.2, buddy, side=1)
    s.shot(7.2, 9.4, **{"from": [0.6, 2.0, 0.6]}, to=[0.3, 2.0, 0.0], look=[xs[1], 1.0, z])
    s.shot(9.4, 10.5, **{"from": [0, 3.4, 4.0]}, to=[0, 3.2, 3.4], look=[0, 0.9, z])
    s.shot(10.5, to, **{"from": [2.6, 1.6, 0.6]}, to=[2.6, 1.5, -0.6], look=[2.6, 1.0, z], push=0.2, still=True)
    s.shot(to, to + 2.4, **{"from": [3.8, 2.4, 1.4]}, to=[3.4, 2.4, 0.8], look=[2.4, 1.3, z])
    sweep(s, to + 2.4, dur, look=(1.6, 1.2, -2.6), r=6.5, y=2.8, a0=0.35, a1=-0.3)
    par = {"cake": "كعكة كبيرة", "star": "نجمة ذهبية", "balloon": "بالون ملون", "gem": "جوهرة لامعة"}[prize]
    pen = {"cake": "a big cake", "star": "a golden star", "balloon": "a colourful balloon", "gem": "a shiny gem"}[prize]
    what_ar = "الصناديق" if kind == "gift" else "الأبواب"
    title = R.choice([f"أي {what_ar} فيه الكنز؟" if kind == "gift" else "أي باب فيه الكنز؟", f"{N(hero)} و{what_ar} الثلاثة",
                      "خمّن ماذا يوجد بالداخل؟"])
    title_en = R.choice(["Which Box Has the Treasure?" if kind == "gift" else "Which Door Has the Treasure?", "Guess What's Inside!",
                         f"{E(hero)} and the Three Surprises"])
    desc = (f"ثلاثة {what_ar} أمام {N(hero)}: في الأول {said_ar[0]}، وفي الثاني {said_ar[1]}… فماذا في الثالث؟ "
            f"خمّن قبل النهاية! إنها {par}.")
    desc_en = (f"Three {'boxes' if kind == 'gift' else 'doors'} for {E(hero)}: the first has {said_en[0]}, the second has {said_en[1]}... "
               f"what is in the last one? Guess before the end! It's {pen}.")
    return finish(s, dur, title, desc, ["خمّن", "مفاجآت", "صناديق", "لعبة تخمين", WORLD_AR[world]], [hero, buddy] + extra,
                  [kind] + list(silly) + [prize], title_en, desc_en, ["guess what", "surprise", "mystery box", "guessing game"], "guess",
                  {"hero": hero, "buddy": buddy, "silly": list(silly), "prize": prize, "boxes": kind, "world": world, "time": time})


# ------------------------------------------------------------------ 5. obstacle-course race
def d_course(s: Story, R, parts):
    a = parts.get("hero") or R.choice(KIDS + BOTS)
    b = parts.get("buddy") or R.choice([c for c in KIDS + BOTS + JELLIES if c != a])
    world, time = pick_world(R, parts.get("world"), parts.get("time") or R.choice(["day", "day", "golden", "sunset"]))
    if time == "night":
        time = "golden"
    s.world(world, time, path={"z": 0, "w": 5, "color": R.choice(["#c8a27a", "#bcaaa4", "#e0c9a6"])}, trees=30)
    order = parts.get("obstacles") or R.sample(["hurdle", "pad", "ramp"], 3)
    xs = [-6.0, 0.0, 6.0]
    lanes = {a: -1.2, b: 1.2}
    for x, ob in zip(xs, order):
        for z in lanes.values():
            s.prop(ob, x, z, rot=90 if ob != "ramp" else 90, color=R.choice(BRIGHT))
    s.prop("arch", 12, 0, rot=90)
    for x in (-9, -3, 3, 9):
        s.prop("flag", x, -3.4, color=R.choice(BRIGHT))
        s.prop("flag", x, 3.4, color=R.choice(BRIGHT))
    for r in (a, b):
        s.actor(r, -12, lanes[r], face=90)
    s.act(a, 0.6, "proud", 1.0)
    s.act(b, 0.8, "clap", 1.0)
    s.sfx(1.9, "whistle_go")
    trip = parts.get("trip") or R.choice([a, b])
    helper = b if trip == a else a
    speed = {a: 2.1, b: 2.35}
    t = {a: 2.0, b: 2.0}
    xpos = {a: -12.0, b: -12.0}
    for i, (x, ob) in enumerate(zip(xs, order)):
        if i == 2:
            break  # the last obstacle comes after the rescue, for both racers together
        for r in (a, b):
            z = lanes[r]
            t_arr = t[r] + (x - 1.0 - xpos[r]) / speed[r]
            s.move(r, t[r], t_arr, x - 1.0, z, face=90)
            if r == trip and i == 1:
                s.act(r, t_arr, "fall", 1.1)
                s.sfx(t_arr + 0.1, "slide_down")
                s.fx(t_arr + 0.3, "puff", x - 0.4, 0.5, z)
                s.act(r, t_arr + 1.2, "worried", 1.4)
                t[r] = t_arr + 2.8
                xpos[r] = x - 1.0
                trip_t = t_arr
                continue
            hgt = {"hurdle": 1.3, "pad": 2.6, "ramp": 1.8}[ob]
            s.act(r, t_arr, "jump", 0.75, h=hgt)
            s.sfx(t_arr + 0.1, "boing" if ob == "pad" else "slide_up")
            s.move(r, t_arr + 0.05, t_arr + 0.75, x + 1.0, z, face=90)
            t[r] = t_arr + 0.75
            xpos[r] = x + 1.0
    # the helper sees it, comes back and helps; then both finish together
    seen = trip_t + 0.6
    hz = lanes[helper]
    s.move(helper, max(t[helper], seen) + 0.1, max(t[helper], seen) + 0.2, xpos[helper], hz, face=-90)
    s.act(helper, max(t[helper], seen) + 0.3, "surprised", 0.7)
    back = max(t[helper], seen) + 1.0
    s.move(helper, back, back + 1.4, xs[1] - 1.0, lanes[trip] + (0.9 if hz > 0 else -0.9), face=-90)
    s.act(helper, back + 1.5, "push", 0.8)
    s.act(trip, back + 1.6, "happy", 0.8)
    s.fx(back + 1.6, "hearts", xs[1] - 1.0, 2.2, lanes[trip])
    s.sfx(back + 1.6, "chime")
    go = back + 2.6
    for r in (a, b):
        s.move(r, go, go + 0.6, xs[1] + 1.0, lanes[r], face=90)
    s.act(trip, go - 0.05, "jump", 0.6, h=1.0)
    s.act(helper, go - 0.05, "jump", 0.6, h=1.0)
    x3 = xs[2]
    for r in (a, b):
        s.move(r, go + 0.6, go + 1.8, x3 - 1.0, lanes[r], face=90)
        s.act(r, go + 1.8, "jump", 0.75, h={"hurdle": 1.3, "pad": 2.6, "ramp": 1.8}[order[2]])
        s.move(r, go + 1.85, go + 2.55, x3 + 1.0, lanes[r], face=90)
        s.move(r, go + 2.6, go + 4.2, 13.9, lanes[r] * 0.5, face=90)
    s.sfx(go + 1.9, "boing" if order[2] == "pad" else "slide_up")
    fin = go + 4.2
    s.fx(fin, "confetti", 13.9, 3.0, 0)
    s.sfx(fin, "tada")
    for r in (a, b):
        s.turn(r, fin + 0.2, 0)
        s.act(r, fin + 0.4, "celebrate", 2.2)
        star = s.prop("star", 13.9, lanes[r] * 0.5, y=2.0, appear=round(fin + 0.6, 2), scale=0.5)
        star["carry"] = {"who": r, "t0": fin + 0.6, "off": [0, 2.6 if tall(r) else 1.4, 0.2]}
    dur = max(15.8, fin + 3.0)
    s.shot(0, 2.0, **{"from": [-8.5, 2.8, 6.5]}, to=[-9.5, 2.4, 5.0], look=[-12, 1.0, 0])
    s.shot(2.0, trip_t, follow=a, offset=[0.0, 3.0, 8.0], lookOff=[2.0, 0.8, -1.2], world=True)
    s.shot(trip_t, trip_t + 1.9, follow=trip, offset=[-1.0, 2.2, 4.6], lookOff=[0.3, 0.9, 0], world=True, fov=46)
    s.shot(trip_t + 1.9, back + 2.4, **{"from": [xs[1] + 2.5, 2.4, 6.5]}, to=[xs[1] + 1.5, 2.2, 5.5], look=[xs[1] - 0.5, 0.9, 0])
    s.shot(back + 2.4, fin - 0.6, follow=trip, offset=[-1.0, 2.8, 7.5], lookOff=[2.5, 1.0, -1.2], world=True)
    sweep(s, fin - 0.6, dur, look=(13.6, 1.3, 0), r=7.5, y=2.6, a0=0.75, a1=0.35)
    title = R.choice(["سباق الحواجز", f"{N(helper)} {V(helper, 'يعود')} لمساعدة {N(trip)}", "نصل إلى النهاية معًا"])
    title_en = R.choice(["The Obstacle Course Race", f"{E(helper)} Goes Back to Help {E(trip)}", "We Finish Together!"])
    desc = (f"سباق حواجز بين {N(a)} و{N(b)}. {V(trip, 'يتعثر')} {N(trip)} في منتصف الطريق، ف{V(helper, 'يعود')} {N(helper)} "
            f"لمساعدته، ويعبران آخر حاجز ويصلان معًا إلى خط النهاية.")
    desc_en = (f"An obstacle-course race between {E(a)} and {E(b)}. {E(trip)} trips halfway, {E(helper)} turns back to help, and they "
               f"jump the last obstacle and cross the finish line together.")
    return finish(s, dur, title, desc, ["سباق", "حواجز", "تعاون", "رياضة", WORLD_AR[world]], [a, b], order + [trip],
                  title_en, desc_en, ["race", "obstacle course", "teamwork", "kindness", "sports"], "course",
                  {"hero": a, "buddy": b, "obstacles": order, "trip": trip, "world": world, "time": time})


# ------------------------------------------------------------------ 6. copycat dance (on the beat)
def d_copycat(s: Story, R, parts):
    kid = parts.get("hero") or R.choice(KIDS)
    bot = parts.get("buddy") or R.choice(BOTS + BOTS + PETS)  # the copier: a robot, or a pet (2026-12-07: more variety)
    is_bot = bot in BOTS
    world, time = pick_world(R, parts.get("world"), parts.get("time"))
    s.world(world, time, lamps=[[-5, -3], [5, -3]] if time == "night" else None)
    bpm = parts.get("bpm") or R.choice([100, 104, 108])
    beat = 60 / bpm
    s.spec["music"] = {"seed": R.randint(1, 99999), "bpm": bpm, "root": R.choice([57, 60, 62, 64, 65]), "phase": 0.0, "style": "dance"}
    s.actor(kid, -1.5, 0.5, face=20)
    s.actor(bot, 1.5, 0.5, face=-20)
    moves = parts.get("moves") or R.sample(["wave", "jump", "clap", "nod"], 2)
    over = parts.get("over") or R.choice(["spin", "dance"])
    t = 4 * beat
    s.act(kid, 1.0, "wave", 1.0)
    s.act(bot, 2.0, "nod", 0.8)
    for mv in moves:
        s.act(kid, t, mv, 2 * beat)
        s.sfx(t, "tick")
        s.act(bot, t + 4 * beat, mv, 2 * beat)
        s.sfx(t + 4 * beat, "tick")
        s.act(kid, t + 6 * beat, "happy", 2 * beat)
        t += 8 * beat
    # the third move: the robot overdoes it
    s.act(kid, t, "spin" if over == "spin" else "dance", 2 * beat, beats=2)
    s.sfx(t, "slide_up")
    s.act(bot, t + 4 * beat, "spin", 1.2 * beat)
    s.act(bot, t + 5.2 * beat, "spin", 1.2 * beat)
    s.act(bot, t + 6.4 * beat, "spin", 1.2 * beat)
    s.sfx(t + 4 * beat, "slide_up")
    s.act(bot, t + 7.6 * beat, "dizzy", 4 * beat)
    s.sfx(t + 7.8 * beat, "slide_down")
    s.act(kid, t + 8.0 * beat, "laugh", 3 * beat)
    s.sfx(t + 8.2 * beat, "giggle_tune")
    t += 12 * beat
    s.act(bot, t, "laugh", 2 * beat)
    s.act(kid, t + 2 * beat, "clap", 2 * beat)
    t += 4 * beat
    s.act(kid, t, "dance", 8 * beat, beats=4)
    s.act(bot, t, "dance", 8 * beat, beats=4)
    s.fx(t + 4 * beat, "sparkle", 0, 2.6, 0.5, n=26)
    s.sfx(t + 4 * beat, "sparkle")
    t += 8 * beat
    s.act(kid, t, "proud", 1.0)
    s.act(bot, t, "wave", 1.4)
    dur = max(15.8, t + 1.6)
    s.spec["music"]["phase"] = 0.0
    est(s, 0, 4 * beat, look=(0, 1.2, 0.5), wide=0.55)
    t2 = 4 * beat
    for i, mv in enumerate(moves):
        close(s, t2, t2 + 4 * beat, kid, side=-1)
        close(s, t2 + 4 * beat, t2 + 8 * beat, bot, side=1)
        t2 += 8 * beat
    s.shot(t2, t2 + 4 * beat, **{"from": [0, 2.4, 6.6]}, to=[0, 2.2, 6.0], look=[0, 1.2, 0.5])
    s.shot(t2 + 4 * beat, t2 + 12 * beat, follow=bot, offset=[0.6, 2.2, 3.6], lookOff=[0, 1.4, 0], fov=46, push=0.12)
    s.shot(t2 + 12 * beat, t2 + 16 * beat, **{"from": [-1.0, 2.0, 4.6]}, to=[-0.6, 2.0, 4.2], look=[0, 1.3, 0.5])
    sweep(s, t2 + 16 * beat, dur, look=(0, 1.3, 0.5), r=6.0, y=2.4, a0=0.45, a1=-0.45)
    mv_ar = {"wave": "التلويح", "jump": "القفز", "clap": "التصفيق", "nod": "هز الرأس"}
    title = R.choice([f"{N(bot)} {V(bot, 'يقلد')} {N(kid)}", "الروبوت المقلّد" if is_bot else f"{N(bot)} المقلّد",
                      f"رقصة {N(kid)} و{N(bot)}"])
    title_en = R.choice([f"{E(bot)} Copies {E(kid)}!", "The Copycat Robot" if is_bot else f"Copycat {E(bot)}",
                         f"{E(kid)} and {E(bot)}'s Dance-Off"])
    desc = (f"{V(kid, 'يرقص')} {N(kid)} و{V(bot, 'يقلد')} {N(bot)} كل حركة على الإيقاع: {mv_ar[moves[0]]} ثم {mv_ar[moves[1]]}… "
            f"لكن الدوران يكون أكثر من اللازم! {V(bot, 'يدوخ')} {N(bot)} قليلًا ثم {V2(kid, bot, 'يرقصان')} معًا.")
    desc_en = (f"{E(kid)} dances and {E(bot)} copies every move on the beat... until {E(bot)} spins a bit too much and gets dizzy! "
               f"Then they dance together.")
    return finish(s, dur, title, desc, ["رقص", "روبوت" if is_bot else "حيوانات", "تقليد", "كوميديا", "إيقاع"], [kid, bot], moves + [over],
                  title_en, desc_en, ["dance", "copycat", "robot" if is_bot else "pets", "funny", "rhythm"], "copycat",
                  {"hero": kid, "buddy": bot, "moves": moves, "over": over, "world": world, "time": time, "bpm": bpm})


# ------------------------------------------------------------------ 6b. freeze dance (owner brief 2026-12-07: dance/music led the market study)
def d_freeze(s: Story, R, parts):
    """Everyone dances; the music stops and everyone freezes... except the little one, who cannot stop (rule of three)."""
    a = parts.get("hero") or R.choice(KIDS)
    b = parts.get("buddy") or R.choice([k for k in KIDS + BOTS if k != a])
    c = parts.get("pet") or R.choice(PETS + JELLIES)
    world, time = pick_world(R, parts.get("world"), parts.get("time"))
    s.world(world, time, lamps=[[-5, -3], [5, -3]] if time == "night" else None)
    bpm = parts.get("bpm") or R.choice([96, 100, 104])
    beat = 60 / bpm
    pose = parts.get("pose") or R.choice(["proud", "surprised", "wink"])
    s.actor(a, -1.8, 0.4, face=15)
    s.actor(b, 1.8, 0.4, face=-15)
    s.actor(c, 0.0, -0.9, face=0)  # behind the pair: never blocks their medium shots
    s.act(a, 0.4, "wave", 1.0)
    s.act(b, 0.6, "wave", 1.0)
    s.act(c, 0.8, "hop", 0.6)
    t, rests = 2.0, []
    for rnd in range(3):
        span = 8 * beat
        for who in (a, b, c):
            s.act(who, t, "dance", span, beats=4)
        t += span
        r0, r1 = t, t + 2.2
        rests.append([round(r0, 2), round(r1, 2)])
        s.sfx(r0, "slide_down")
        s.act(a, r0 + 0.05, pose, 2.0)
        s.act(b, r0 + 0.05, pose, 2.0)
        if rnd == 0:
            s.act(c, r0 + 0.05, pose, 2.0)
        elif rnd == 1:  # a tiny wobble, nobody notices
            s.act(c, r0 + 0.6, "dizzy", 1.0)
        else:  # the little one keeps dancing in the silence
            s.act(c, r0 + 0.1, "dance", 2.0, beats=3)
            s.turn(a, r0 + 0.9, 60)
            s.turn(b, r0 + 0.9, -60)
            s.act(a, r0 + 1.0, "surprised", 0.8)
            s.act(b, r0 + 1.0, "surprised", 0.8)
            s.act(c, r1 - 0.3, "wink", 0.8)
            s.sfx(r1 - 0.3, "giggle_tune")
        s.sfx(r1, "slide_up")
        t = r1
    s.act(a, t, "laugh", 1.4)
    s.act(b, t, "laugh", 1.4)
    s.turn(a, t + 1.4, 15)
    s.turn(b, t + 1.4, -15)
    t += 1.6
    for who in (a, b, c):
        s.act(who, t, "dance", 8 * beat, beats=4)
    s.fx(t + 4 * beat, "sparkle", 0, 2.6, 0.8, n=26)
    s.sfx(t + 4 * beat, "sparkle")
    t += 8 * beat
    for who in (a, b):
        s.act(who, t, "clap", 1.2)
    s.act(c, t, "proud", 1.2)
    dur = t + 1.6
    s.spec["music"] = {"seed": R.randint(1, 99999), "bpm": bpm, "root": R.choice([57, 60, 62, 64, 65]), "phase": 0.0,
                       "style": "dance", "rests": rests}
    est(s, 0, 2.0, look=(0, 1.1, 0.8), wide=0.6)
    for rnd, (r0, r1) in enumerate(rests):
        d0 = r0 - 8 * beat
        if rnd == 0:
            medium(s, d0, r0, a, side=-1)
        elif rnd == 1:
            medium(s, d0, r0, b, side=1)
        else:
            s.shot(d0, r0, **{"from": [0, 2.4, 6.2]}, to=[0, 2.2, 5.6], look=[0, 1.1, 0.8])
        if rnd < 2:
            s.shot(r0, r1, **{"from": [0, 2.2, 5.4]}, to=[0, 2.1, 5.2], look=[0, 1.0, 0.9], still=True)
        else:
            close(s, r0, r1, c, side=1)
    medium(s, rests[2][1], rests[2][1] + 1.6, a, side=-1)
    sweep(s, rests[2][1] + 1.6, dur, look=(0, 1.2, 0.8), r=6.2, y=2.5, a0=0.5, a1=-0.5)
    title = R.choice([f"لعبة التماثيل مع {N(c)}", f"{N(c)} لا {V(c, 'يستطيع')} التوقف عن الرقص!", "رقصة التوقف"])
    title_en = R.choice([f"Freeze Dance with {E(c)}", f"{E(c)} Can't Stop Dancing!", "Freeze Dance Party"])
    desc = (f"{N(a)} و{N(b)} و{N(c)} يرقصون، وعندما تتوقف الموسيقى يتجمد الجميع… إلا {N(c)}! "
            f"هل تستطيع أنت أن تتجمد عندما تتوقف الموسيقى؟")
    desc_en = (f"{E(a)}, {E(b)} and {E(c)} dance, and when the music stops everyone freezes... except {E(c)}! "
               f"Can you freeze when the music stops?")
    return finish(s, dur, title, desc, ["رقص", "لعبة التماثيل", "موسيقى", "ضحك", WORLD_AR[world]], [a, b, c], ["freeze", pose],
                  title_en, desc_en, ["freeze dance", "dance", "music", "funny", "movement game"], "freeze",
                  {"hero": a, "buddy": b, "pet": c, "pose": pose, "world": world, "time": time, "bpm": bpm})


# ------------------------------------------------------------------ 7. hide and seek
def d_hideseek(s: Story, R, parts):
    seeker = parts.get("hero") or R.choice(KIDS + BOTS)
    hider = parts.get("buddy") or R.choice(PETS + JELLIES)
    world, time = pick_world(R, parts.get("world"), parts.get("time"))
    s.world(world, time, lamps=[[-6, -3], [6, -3]] if time == "night" else None)
    cover = parts.get("cover") or R.choice(["rock", "house", "gift"])
    hx, hz = 3.4, -4.6
    cp = s.prop(cover, hx, hz, w=2.4, rot=0, scale={"rock": 2.2, "gift": 2.0, "house": 1.0}[cover])
    if cover == "gift":
        cp["color"] = R.choice(BRIGHT)
    s.prop("tower", -4.0, -4.2, h=3)
    s.actor(seeker, -1.5, 2.0, face=0)
    s.actor(hider, 0.5, 2.2, face=0)
    s.act(seeker, 0.4, "wave", 1.0)
    s.act(hider, 0.5, "hop", 0.5)
    s.turn(seeker, 1.6, 180)
    s.act(seeker, 1.8, "sleep", 2.2, emote="")
    s.sfx(1.9, "tick")
    s.move(hider, 1.8, 3.8, hx, hz - 1.4, face=0)
    s.sfx(2.0, "sneak")
    s.turn(seeker, 4.2, 0)
    s.act(seeker, 4.3, "think", 1.2)
    s.move(seeker, 5.4, 6.8, -3.0, -2.0, face=180)
    s.turn(seeker, 6.9, 200)
    s.act(seeker, 7.0, "worried", 1.0)
    # peek 1 while the seeker looks the other way
    peek = [(hx - 1.2, hz - 0.6, 7.1, 8.3), (hx + 1.2, hz - 0.4, 10.4, 11.4)]
    s.move(hider, peek[0][2], peek[0][2] + 0.3, peek[0][0], peek[0][1], face=-60)
    s.act(hider, peek[0][2] + 0.3, "wink", 0.8)
    s.move(hider, peek[0][3] - 0.3, peek[0][3], hx, hz - 1.4, face=0)
    s.sfx(peek[0][2] + 0.3, "pop")
    s.move(seeker, 8.4, 9.8, 0.5, -1.8, face=160)
    s.act(seeker, 9.9, "think", 0.9)
    s.move(hider, peek[1][2], peek[1][2] + 0.3, peek[1][0], peek[1][1], face=60)
    s.act(hider, peek[1][2] + 0.3, "laugh", 0.8)
    s.sfx(peek[1][2] + 0.3, "giggle_tune")
    s.turn(seeker, 10.9, 230)
    s.act(seeker, 11.0, "surprised", 0.9)
    s.act(hider, 11.0, "surprised", 0.6)
    s.move(hider, 11.2, 11.5, hx, hz - 1.4, face=0)
    s.move(seeker, 11.8, 13.0, hx - 1.0, hz + 0.6, face=90)
    s.act(seeker, 13.1, "peek", 0.8)
    s.sfx(13.2, "tada")
    s.move(hider, 13.3, 13.9, hx - 0.2, hz + 1.2, face=-90)
    s.act(hider, 13.9, "jump", 0.7)
    s.fx(14.0, "hearts", hx - 0.6, 2.0, hz + 0.9)
    s.act(seeker, 14.0, "love", 1.4)
    s.act(hider, 14.7, "love", 1.2)
    s.turn(seeker, 15.4, 0)
    s.turn(hider, 15.4, 0)
    s.act(seeker, 15.6, "laugh", 1.4)
    s.act(hider, 15.7, "dance", 1.6, beats=3)
    dur = 17.4
    est(s, 0, 1.8, look=(-0.5, 1.0, 1.8), wide=0.6)
    s.shot(1.8, 4.2, **{"from": [1.0, 2.6, 5.8]}, to=[2.0, 2.8, 4.6], look=[-0.5, 0.8, 1.5], lookTo=[hx, 0.8, hz - 1.0])
    close(s, 4.2, 5.4, seeker, side=1)
    s.shot(5.4, 7.1, **{"from": [-0.5, 3.4, 4.0]}, to=[-1.0, 3.2, 3.2], look=[-2.0, 1.0, -2.6])
    s.shot(7.1, 8.4, **{"from": [hx - 2.6, 1.4, hz + 1.8]}, to=[hx - 2.4, 1.3, hz + 1.4], look=[hx - 1.0, 0.8, hz - 0.6], still=True)
    medium(s, 8.4, 10.4, seeker, side=-1)
    s.shot(10.4, 11.8, **{"from": [hx + 2.4, 1.6, hz + 2.4]}, to=[hx + 2.0, 1.5, hz + 1.8], look=[hx + 1.0, 0.8, hz - 0.4], still=True)
    medium(s, 11.8, 14.0, seeker, side=1)
    sweep(s, 14.0, dur, look=(hx - 0.8, 1.2, hz + 1.0), r=6.0, y=2.6, a0=0.4, a1=-0.3)
    cv_ar = {"rock": "الصخرة", "house": "البيت", "gift": "الصندوق"}[cover]
    cv_en = {"rock": "rock", "house": "house", "gift": "big box"}[cover]
    title = R.choice([f"أين {V(hider, 'يختبئ')} {N(hider)}؟", "الغميضة", f"{N(hider)} {V(hider, 'يختبئ')} خلف {cv_ar}"])
    title_en = R.choice([f"Where Is {E(hider)} Hiding?", "Hide and Seek!", f"Peekaboo, {E(hider)}!"])
    desc = (f"{V2(seeker, hider, 'يلعبان')} الغميضة: {V(hider, 'يختبئ')} {N(hider)} خلف {cv_ar} و{V(hider, 'يطل')} كلما التفت {N(seeker)} "
            f"إلى الجهة الأخرى… هل تراه أنت؟")
    desc_en = (f"Hide and seek! {E(hider)} hides behind the {cv_en} and peeks out every time {E(seeker)} looks the other way... "
               f"can you spot {E(hider)}?")
    return finish(s, dur, title, desc, ["غميضة", "اختباء", "حيوانات", "ضحك", WORLD_AR[world]], [seeker, hider], [cover, "hide"],
                  title_en, desc_en, ["hide and seek", "peekaboo", "pets", "funny", "can you find"], "hideseek",
                  {"hero": seeker, "buddy": hider, "cover": cover, "world": world, "time": time})


DIRECTIONS = {"chain": (d_chain, "build"), "chase": (d_chase, "comedy"), "grow": (d_grow, "adventure"), "guess": (d_guess, "comedy"),
              "course": (d_course, "race"), "copycat": (d_copycat, "robots"), "hideseek": (d_hideseek, "animals"),
              "freeze": (d_freeze, "comedy")}

# Daily creative themes: each batch leans toward one, so every day tests a different idea (spec Phase VI).
THEMES = [
    {"id": "chain_reactions", "ar": "تفاعلات متسلسلة ومفاجآت", "boost": {"chain": 3, "grow": 2, "guess": 1}},
    {"id": "comedy_gags", "ar": "كوميديا صامتة", "boost": {"chase": 3, "copycat": 2, "hideseek": 2}},
    {"id": "surprise_reveals", "ar": "مفاجآت وتخمين", "boost": {"guess": 3, "grow": 2, "chain": 1}},
    {"id": "sports_day", "ar": "يوم الرياضة", "boost": {"course": 3, "copycat": 1, "chase": 1}},
    {"id": "new_worlds", "ar": "عوالم جديدة", "boost": {}, "worlds": ["reef", "sky", "toytown", "jungle", "moon"]},
    {"id": "friendship", "ar": "صداقة ومساعدة", "boost": {"hideseek": 2, "course": 2, "chain": 2}},
]


def theme_for(day: str) -> dict:
    from datetime import date
    return THEMES[date.fromisoformat(day).toordinal() % len(THEMES)]


def make(name: str, s: Story, R: random.Random, parts: dict | None = None) -> dict:
    return DIRECTIONS[name][0](s, R, parts or {})
