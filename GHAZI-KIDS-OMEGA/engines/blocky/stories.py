"""Procedural story director for the blocky Shorts (Phase V). No language model, no paid service.

Every story has a beginning (who and where), a goal, a small problem, a solution the characters make themselves,
and a satisfying ending. Silent: the action carries the story; music and soft effects support it.
Variety comes from the template, the cast, the world, the time of day, prop colours, camera choices and music.
generate(day, n, history) -> list of spec dicts (deterministic for a given day and history).
"""
from __future__ import annotations

import hashlib
import random

# ------------------------------------------------------------------ cast (original characters, fixed look)
CAST = {
    "boko": {"name": "بوكو", "kind": "kid", "palette": {"shirt": "#ff7043", "pants": "#3949ab", "hair": "#4e342e", "hat": "cap", "hatColor": "#1e88e5",
                                                          "pack": "#8d6e63"}},
    "lulu": {"name": "لولو", "kind": "kid", "palette": {"shirt": "#ab47bc", "pants": "#26a69a", "hair": "#212121", "hat": "bow", "hatColor": "#ff4f9a"}},
    "nana": {"name": "نانا", "kind": "kid", "palette": {"shirt": "#66bb6a", "pants": "#5d4037", "hair": "#6d4c41", "hat": "band", "hatColor": "#ffd54f",
                                                          "skin": "#c98e62"}},
    "tik": {"name": "تيك", "kind": "robot", "palette": {"shirt": "#90caf9", "pants": "#607d8b", "light": "#ffd54f"}},
    "miso": {"name": "ميسو", "kind": "cat", "palette": {"body": "#ffb74d"}},
    "koko": {"name": "كوكو", "kind": "chick", "palette": {}},
    "bunduq": {"name": "بندق", "kind": "puppy", "palette": {"body": "#d7a26b", "ears": "#8d5a3b"}},
    "jelly": {"name": "جيلي", "kind": "jelly", "palette": {"body": "#7ee081", "core": "#43a047"}},
    "pinky": {"name": "بينكي", "kind": "jelly", "palette": {"body": "#ff9ccc", "core": "#ec407a"}},
    "dubdub": {"name": "دبدوب", "kind": "bear", "palette": {"body": "#a1714f"}},
}
KIDS, BOTS, PETS, JELLIES = ["boko", "lulu", "nana"], ["tik"], ["miso", "koko", "bunduq", "dubdub"], ["jelly", "pinky"]
BIOMES = ["meadow", "forest", "desert", "snow", "candy", "beach", "autumn", "mushroom"]
TIMES = ["day", "day", "day", "sunset", "night"]
BRIGHT = ["#ef5350", "#ffca28", "#66bb6a", "#42a5f5", "#ab47bc", "#ff7043", "#26c6da"]
FEM = {"lulu", "nana", "pinky"}  # girls: verbs and pronouns agree in Arabic


def V(c, verb):
    """Present-tense verb agreeing with character c (يساعد -> تساعد for a girl)."""
    return "ت" + verb[1:] if c in FEM and verb.startswith("ي") else verb


def V2(a, b, verb):
    """Dual verb: feminine only when both are girls."""
    return "ت" + verb[1:] if a in FEM and b in FEM and verb.startswith("ي") else verb


def P(c, verb):
    """Past-tense verb (أضاع -> أضاعت)."""
    return verb + "ت" if c in FEM else verb


def H(c):
    """Attached pronoun: ه / ها."""
    return "ها" if c in FEM else "ه"


BIOME_AR = {"meadow": "المرج", "forest": "الغابة", "desert": "الصحراء", "snow": "الثلج", "candy": "أرض الحلوى", "beach": "الشاطئ",
            "autumn": "غابة الخريف", "mushroom": "غابة الفطر", "moon": "القمر"}


class Story:
    def __init__(self, sid: str, seed: int, template: str, category: str, R: random.Random):
        self.R = R
        self.spec = {"id": sid, "seed": seed, "template": template, "category": category, "fps": 30, "duration": 20, "title": "",
                     "world": {}, "actors": {}, "tracks": {}, "acts": [], "props": [], "builds": [], "fx": [], "shots": [], "sfx": [],
                     "render": {"aa": True, "soft": False, "shadow": 1024}}

    def world(self, biome, time, **kw):
        self.spec["world"] = {"biome": biome, "time": time, "seed": self.R.randint(1, 10**6), **kw}

    def actor(self, cid, x, z, face=0, scale=None, expr=None):
        d = {"kind": CAST[cid]["kind"], "palette": CAST[cid]["palette"], "start": [x, z], "face": face}
        if scale:
            d["scale"] = scale
        if expr:
            d["expr"] = expr
        self.spec["actors"][cid] = d
        self.spec["tracks"][cid] = [{"t": 0, "pos": [x, z], "face": face}]

    def move(self, cid, t0, t1, x, z, face=None):
        k = self.spec["tracks"][cid]
        if k[-1]["t"] < t0:
            k.append({"t": t0, "pos": list(k[-1]["pos"]), **({"face": k[-1]["face"]} if "face" in k[-1] else {})})
        k.append({"t": t1, "pos": [x, z], **({"face": face} if face is not None else {})})

    def turn(self, cid, t, face):
        k = self.spec["tracks"][cid]
        k.append({"t": t, "pos": list(k[-1]["pos"]), "face": face})

    def act(self, cid, t, do, dur=0.8, **kw):
        self.spec["acts"].append({"who": cid, "t": round(t, 2), "do": do, "dur": dur, **kw})

    def prop(self, kind, x, z, y=0.0, **kw):
        p = {"kind": kind, "pos": [x, y, z], **kw}
        self.spec["props"].append(p)
        return p

    def build(self, t0, dt, blocks, collapse=None):
        b = {"t0": t0, "dt": dt, "blocks": blocks}
        if collapse is not None:
            b["collapse"] = collapse
        self.spec["builds"].append(b)
        for i in range(len(blocks)):
            if i % 2 == 0:
                self.sfx(t0 + i * dt + 0.3, "pop")

    def fx(self, t, kind, x, y, z, **kw):
        self.spec["fx"].append({"t": t, "kind": kind, "pos": [x, y, z], **kw})

    def shot(self, t0, t1, **kw):
        self.spec["shots"].append({"t0": t0, "t1": t1, **kw})

    def sfx(self, t, kind):
        self.spec["sfx"].append({"t": round(t, 2), "kind": kind})

    def done(self, dur, title, desc, tags, cast_ids, key_props):
        self.spec.update(duration=dur, title=title, description=desc, tags=tags, cast=cast_ids)
        self.spec["signature"] = "|".join([self.spec["template"], ",".join(sorted(cast_ids)), self.spec["world"]["biome"],
                                           self.spec["world"]["time"], ",".join(key_props)])
        return self.spec


def N(c):
    return CAST[c]["name"]


# ------------------------------------------------------------------ shot helpers (camera looks toward -z)
def est(s, t0, t1, look=(0, 0.5, -2), wide=1.0, side=0.0):
    s.shot(t0, t1, **{"from": [side, 8 * wide, 15 * wide]}, to=[side * 0.6, 6 * wide, 11.5 * wide], look=list(look))


def close(s, t0, t1, cid, side=1.0, h=1.0):
    k = CAST[cid]["kind"]
    hh = 1.6 if k in ("kid", "robot") else 0.8
    s.shot(t0, t1, follow=cid, offset=[1.1 * side, hh + 0.6 * h, 3.2], lookOff=[0, hh, 0], fov=45)


def medium(s, t0, t1, cid, side=1.0):
    s.shot(t0, t1, follow=cid, offset=[2.2 * side, 2.8, 6.0], lookOff=[0, 1.1, 0])


def sweep(s, t0, t1, look, r=7.0, y=3.0, a0=-0.5, a1=0.5):
    import math
    s.shot(t0, t1, **{"from": [look[0] + r * math.sin(a0), y, look[2] + r * math.cos(a0)]},
           to=[look[0] + r * math.sin(a1), y, look[2] + r * math.cos(a1)], look=list(look))


# ------------------------------------------------------------------ templates
def t_bridge(s: Story, R):
    hero, helper = R.sample(KIDS, 1)[0], R.choice([c for c in KIDS + BOTS if c not in ()])
    while helper == hero:
        helper = R.choice(KIDS + BOTS)
    pet = R.choice(PETS + JELLIES)
    prize = R.choice(["gem", "star", "cake", "gift"])
    s.world(R.choice(["meadow", "forest", "snow", "candy", "beach"]), R.choice(TIMES), river={"z": -3, "w": 3})
    s.actor(hero, -4, 4)
    s.actor(helper, 6, 3)
    s.actor(pet, -5.5, 5)
    s.prop("chest", 0, -8, open=14.6, rot=0)
    s.prop(prize, 0, -8, y=0.5, appear=14.8)
    s.move(hero, 0.4, 3.4, -1, 0.3, face=180)
    s.move(pet, 0.9, 3.8, -2.2, 0.8, face=180)
    s.act(hero, 3.6, "surprised", 0.9)
    s.act(hero, 4.6, "shake", 1.0)
    s.move(helper, 4.2, 6.8, 1.6, 0.4, face=-90)
    s.act(helper, 7.0, "think", 1.2)
    bc = R.choice(["#a1887f", "#8d6e63", "#ffca28", "#90a4ae"])
    s.build(8.4, 0.32, [[x, -1, z, bc] for z in (-2, -3, -4) for x in (-1, 0)] + [[1, -1, z, bc] for z in (-2, -3, -4)])
    s.act(hero, 11.4, "jump", 0.7)
    s.sfx(11.5, "boing")
    s.move(hero, 11.6, 14.0, -0.6, -6.4, face=180)
    s.move(helper, 11.9, 14.2, 0.9, -6.4, face=180)
    s.move(pet, 12.2, 14.4, -1.8, -6.2, face=180)
    s.fx(14.8, "sparkle", 0, 1.4, -8)
    s.sfx(14.8, "chime")
    s.turn(hero, 15.6, 0)
    s.turn(helper, 15.7, 0)
    s.turn(pet, 15.8, 0)
    s.act(hero, 16.0, "celebrate", 2.4)
    s.act(helper, 16.1, "celebrate", 2.4)
    s.act(pet, 16.2, "jump", 0.6)
    s.fx(16.2, "confetti", -0.3, 2.4, -6.5)
    s.sfx(16.2, "sparkle")
    est(s, 0, 3.6, look=(0, 0.6, -3))
    close(s, 3.6, 6.0, hero)
    medium(s, 6.0, 8.2, helper, side=-1)
    s.shot(8.2, 11.4, **{"from": [6, 3.2, 3.5]}, to=[5, 3.6, 2.5], look=[0, -0.2, -3])
    s.shot(11.4, 14.2, follow=hero, offset=[2.8, 3.6, 6.5], lookOff=[0, 0.8, -1.5])
    s.shot(14.2, 16.0, **{"from": [3.6, 2.6, -4.6]}, to=[3.0, 2.4, -5.2], look=[0, 0.9, -7.6])
    sweep(s, 16.0, 21.0, look=(0, 1.2, -6.5), r=6.5, y=2.8, a0=0.35, a1=-0.25)
    pz = {"gem": "جوهرة", "star": "نجمة", "cake": "كعكة", "gift": "هدية"}[prize]
    title = R.choice([f"جسر {N(hero)} العجيب", f"الطريق إلى ال{pz}", f"{N(hero)} و{N(helper)} {V2(hero, helper, 'يبنيان')} جسرًا"])
    desc = f"{N(hero)} {V(hero, 'يرى')} صندوق كنز خلف النهر، ف{V(hero, 'يصنع')} مع {N(helper)} جسرًا من المكعبات ليعبرا معًا ويجدا {pz}."
    return s.done(21.0, title, desc, ["مغامرة", "جسر", "تعاون", "مكعبات"], [hero, helper, pet], ["chest", prize])


def t_key(s: Story, R):
    hero, pet = R.choice(KIDS + BOTS), R.choice(PETS)
    hide = R.choice(["rock", "nest", "gift"])
    s.world(R.choice(BIOMES), R.choice(TIMES), lamps=[[-6, -2], [6, -2]])
    s.actor(hero, -2, 3)
    s.actor(pet, 2.5, 3.5)
    house = s.prop("house", 0, -7, w=3, roof=R.choice(["#d84315", "#5e35b1", "#00897b"]), color=R.choice(["#ffe0b2", "#e1f5fe", "#f8bbd0"]),
                   lit=True)
    s.act(hero, 1.0, "sad", 1.6)
    s.act(hero, 2.8, "shake", 1.0)
    s.move(pet, 3.6, 5.4, 4.5, -1.5, face=180)
    s.prop(hide, 4.5, -2.6, rot=20)
    s.act(pet, 5.6, "hop", 0.5)
    s.act(pet, 6.3, "hop", 0.5)
    key = s.prop("key", 4.5, -2.0, y=0.2, appear=6.8)
    s.sfx(6.8, "sparkle")
    s.fx(6.8, "sparkle", 4.5, 1.0, -2.0)
    s.move(pet, 7.4, 9.4, -1.2, 2.6, face=0)
    key["moves"] = [{"t": 7.4, "to": [4.5, 0.6, -2.0]}]
    key["carry"] = {"who": pet, "t0": 7.4, "t1": 10.0, "off": [0, 1.3, 0.3]}
    key["hide"] = 13.2
    s.act(hero, 9.6, "surprised", 0.8)
    s.act(hero, 10.4, "happy", 1.4)
    s.move(hero, 10.8, 12.8, 0, -4.9, face=180)
    s.move(pet, 11.0, 13.0, 1.2, -4.6, face=180)
    s.fx(13.3, "sparkle", 0, 1.2, -5.4)
    s.sfx(13.3, "chime")
    lit = s.prop("star", 0, -5.6, y=2.6, appear=13.6)
    lit["scale"] = 0.8
    s.turn(hero, 14.4, 0)
    s.turn(pet, 14.5, 0)
    s.act(hero, 14.8, "celebrate", 2.4)
    s.act(pet, 15.0, "jump", 0.6)
    s.fx(15.0, "hearts", 0.5, 2.0, -4.6)
    house["wobble"] = 13.4
    est(s, 0, 2.6, look=(0, 1.0, -3))
    close(s, 2.6, 3.8, hero)
    medium(s, 3.8, 6.2, pet, side=-1)
    s.shot(6.2, 7.6, **{"from": [5.5, 1.6, 0.6]}, to=[5.3, 1.5, 0.2], look=[4.5, 0.5, -2], fov=42)
    medium(s, 7.6, 10.6, pet, side=1)
    s.shot(10.6, 13.0, follow=hero, offset=[-2.6, 3.0, 5.5], lookOff=[0, 1.2, -2])
    s.shot(13.0, 14.6, **{"from": [0, 3.4, -0.5]}, to=[0, 3.0, -1.5], look=[0, 1.6, -6])
    sweep(s, 14.6, 19.0, look=(0.4, 1.2, -4.8), r=6, y=2.8, a0=-0.4, a1=0.3)
    title = R.choice([f"{N(pet)} {V(pet, 'يجد')} المفتاح", f"مفتاح بيت {N(hero)}", "أين المفتاح؟"])
    desc = f"{P(hero, 'أضاع')} {N(hero)} مفتاح البيت، فبحث {N(pet)} حتى وجده، وفتحا الباب معًا."
    return s.done(19.0, title, desc, ["مغامرة", "بحث", "صداقة", "حيوانات"], [hero, pet], ["key", hide])


def t_race(s: Story, R):
    a, b = R.sample(KIDS + BOTS, 2)
    c = R.choice([x for x in KIDS + BOTS + JELLIES if x not in (a, b)])
    s.world(R.choice(BIOMES), R.choice(["day", "day", "sunset"]), path={"z": 0, "w": 7, "color": R.choice(["#c8a27a", "#9e9e9e", "#bcaaa4"])}, trees=30)
    colors = R.sample(BRIGHT, 3)
    lanes = [-2.0, 0.0, 2.0]
    racers = [a, b, c]
    for i, (r, z) in enumerate(zip(racers, lanes)):
        s.actor(r, -14, z, face=90)
        s.spec["actors"][r]["seat"] = {"y": 0.55, "from": 0}
        s.prop("cart", -14, z, color=colors[i], ride={"who": r})
    s.prop("arch", 14, 0, rot=90)
    for x in (-10, -4, 2, 8):
        s.prop("flag", x, -4.6, color=R.choice(BRIGHT))
        s.prop("flag", x, 4.4, color=R.choice(BRIGHT))
    s.act(a, 0.8, "wave", 1.0)
    s.act(b, 1.0, "nod", 0.9)
    s.sfx(2.2, "whoosh")
    # race: c (slowest) stops halfway, b stops to help, a waits at the arch and cheers
    s.move(a, 2.4, 9.4, 13.5, lanes[0], face=90)
    s.move(b, 2.4, 7.0, 0, lanes[1])
    s.move(c, 2.4, 6.6, -2.2, lanes[2])
    s.act(c, 6.8, "dizzy", 1.6)
    s.fx(6.8, "puff", -2.2, 0.6, lanes[2])
    s.sfx(6.8, "boing")
    s.move(b, 7.4, 9.0, -1.0, lanes[2] - 1.4, face=90)
    s.act(b, 9.2, "push", 1.6)
    s.act(c, 9.2, "happy", 1.6)
    s.move(c, 10.0, 14.6, 13.0, lanes[2], face=90)
    s.move(b, 10.0, 14.8, 12.0, lanes[2] - 1.3, face=90)
    s.turn(a, 10.0, -90)
    s.act(a, 10.4, "wave", 2.0)
    s.fx(15.0, "confetti", 13, 3.2, 0)
    s.sfx(15.0, "sparkle")
    for r in racers:
        s.turn(r, 15.4, 0)
        s.act(r, 15.6, "celebrate", 2.6)
    s.shot(0, 2.4, **{"from": [-9, 3.2, 8]}, to=[-10, 2.6, 6], look=[-14, 1, 0])
    s.shot(2.4, 6.6, follow=a, offset=[-1.5, 3.4, 7.5], lookOff=[2, 0.8, -0.5])
    close(s, 6.6, 8.0, c, side=-1)
    s.shot(8.0, 10.2, **{"from": [1.5, 2.6, 7.5]}, to=[0.5, 2.4, 6.8], look=[-1.5, 0.8, 1.5])
    s.shot(10.2, 14.8, follow=c, offset=[1.0, 3.2, 8.0], lookOff=[2.5, 0.8, -0.5])
    sweep(s, 14.8, 19.5, look=(12.6, 1.2, 0.4), r=9, y=3.4, a0=0.25, a1=-0.25)
    title = R.choice(["سباق العربات الملونة", f"{N(b)} {V(b, 'يساعد')} {N(c)} في السباق", "نصل معًا إلى خط النهاية"])
    desc = f"سباق مرح بين {N(a)} و{N(b)} و{N(c)}. تتوقف عربة {N(c)}، ف{V(b, 'يعود')} {N(b)} ليدفعها، ويصل الجميع معًا."
    return s.done(19.5, title, desc, ["سباق", "عربات", "تعاون", "مرح"], racers, ["cart", "arch"])


def t_train(s: Story, R):
    driver = R.choice(KIDS + BOTS)
    friend = R.choice([k for k in KIDS + BOTS if k != driver])
    pet = R.choice(PETS)
    s.world(R.choice(["meadow", "snow", "desert", "candy", "forest"]), R.choice(TIMES), path={"z": 0, "w": 3, "color": "#8d6e63"}, trees=28)
    s.actor(driver, -15, 0, face=90)
    s.spec["actors"][driver]["seat"] = {"y": 1.45, "from": 0}
    loco_c, wag = R.choice(["#e53935", "#1e88e5", "#43a047", "#8e24aa"]), R.sample(BRIGHT, 2)
    s.prop("loco", -15, 0, color=loco_c, ride={"who": driver})
    s.actor(pet, -17.4, 0, face=90)
    s.spec["actors"][pet]["seat"] = {"y": 1.2, "from": 0}
    s.prop("wagon", -17.4, 0, color=wag[0], ride={"who": pet})
    s.prop("wagon", -19.8, 0, color=wag[1], ride={"who": driver, "back": 4.8})
    s.actor(friend, -3.8, 3.4, face=0)
    s.prop("sign", -1.8, 3.0, arrow="#ffeb3b")
    gift = s.prop(R.choice(["gift", "cake", "balloon"]), -4.8, 2.8, color=R.choice(BRIGHT))
    s.sfx(0.5, "whistle")
    s.move(driver, 0.8, 7.0, 1.0, 0, face=90)
    s.move(pet, 0.8, 7.0, -1.4, 0, face=90)
    for t in (1.0, 2.4, 3.8, 5.2):
        s.sfx(t, "chug")
    s.fx(2.0, "smoke", -9, 3.0, 0)
    s.fx(4.6, "smoke", -3, 3.0, 0)
    s.act(friend, 5.8, "wave", 1.4)
    s.act(driver, 7.4, "wave", 1.0)
    s.move(friend, 7.6, 8.6, -4.6, 3.0, face=0)
    gift["carry"] = {"who": friend, "t0": 8.6, "off": [0, 2.4, 0.2]}
    s.act(friend, 8.6, "carry", 10.5)
    s.move(friend, 8.8, 10.2, -3.8, 0.0, face=90)
    s.spec["actors"][friend]["seat"] = {"y": 1.2, "from": 10.3}
    s.act(friend, 10.0, "hop", 0.4)
    s.sfx(11.0, "whistle")
    s.move(driver, 11.4, 18.0, 16, 0, face=90)
    s.move(pet, 11.4, 18.0, 13.6, 0, face=90)
    s.move(friend, 11.4, 18.0, 11.2, 0, face=90)
    for t in (11.6, 13.0, 14.4, 15.8):
        s.sfx(t, "chug")
    s.fx(13.2, "smoke", 5, 3.0, 0)
    s.fx(15.6, "hearts", 9, 2.6, 0)
    s.shot(0, 3.0, **{"from": [-6, 3.6, 9]}, to=[-6.5, 3.2, 7], look=[-12, 1, 0])
    s.shot(3.0, 7.2, follow=driver, offset=[1.5, 3.0, 7.0], lookOff=[-1, 1.0, 0])
    close(s, 7.2, 9.6, friend, side=-1)
    s.shot(9.6, 11.4, **{"from": [0.5, 3.6, 6.5]}, to=[0, 3.2, 5.5], look=[-0.5, 1.0, 0])
    s.shot(11.4, 15.0, follow=driver, offset=[-4.5, 3.4, 7.5], lookOff=[-2, 1.0, 0])
    s.shot(15.0, 19.0, **{"from": [17, 4.5, 9]}, to=[18, 5.5, 11], look=[12, 1.2, 0])
    title = R.choice([f"قطار {N(driver)} السريع", f"{N(friend)} {V(friend, 'يركب')} القطار", "رحلة القطار الصغير"])
    desc = f"{V(driver, 'يقود')} {N(driver)} قطارًا صغيرًا، و{V(driver, 'يتوقف')} ليأخذ {N(friend)} وهديت{H(friend)}، فيكملون الرحلة معًا."
    return s.done(19.0, title, desc, ["قطار", "مركبات", "رحلة", "أصدقاء"], [driver, friend, pet], ["loco", "wagon"])


def t_house(s: Story, R):
    a, b = R.sample(KIDS + BOTS, 2)
    pet = R.choice(PETS + JELLIES)
    s.world(R.choice(BIOMES), R.choice(["day", "day", "sunset"]))
    s.actor(a, -3.5, 2.2)
    s.actor(b, 3.5, 2.6)
    s.actor(pet, -5, 4)
    wall = R.choice(["#ffcc80", "#90caf9", "#ef9a9a", "#c5e1a5", "#fff59d"])
    first = [[x, y, -4, wall] for y in range(3) for x in (-1, 0, 1)][:7] + [[0, 3, -4, wall], [0, 4, -4, wall]]
    s.act(a, 0.8, "think", 1.2)
    s.build(2.0, 0.28, first, collapse=5.4)
    s.act(a, 5.5, "surprised", 1.0)
    s.fx(5.5, "puff", 0, 1.0, -4)
    s.sfx(5.5, "boing")
    s.act(pet, 5.7, "jump", 0.6)
    s.act(a, 6.6, "sad", 1.4)
    s.move(b, 6.6, 8.4, 1.4, 0.6, face=-90)
    s.act(b, 8.5, "nod", 0.8)
    s.act(b, 9.2, "think", 1.0)
    base = [[x, 0, z, wall] for x in (-2, -1, 0, 1, 2) for z in (-5, -4, -3)]
    lvl2 = [[x, 1, z, wall] for x in (-2, -1, 1, 2) for z in (-5, -4, -3)]
    roof = [[x, 2, z, R.choice(["#d84315", "#5e35b1", "#00897b"])] for x in (-1, 0, 1) for z in (-5, -4, -3)] + [[0, 3, -4, "#ffd54f"]]
    s.build(10.2, 0.13, base + lvl2 + roof)
    s.act(a, 10.6, "happy", 1.2)
    s.act(b, 10.6, "push", 1.0)
    end = 10.2 + 0.13 * (len(base) + len(lvl2) + len(roof)) + 0.4
    s.fx(end, "confetti", 0, 4, -4)
    s.sfx(end, "chime")
    s.turn(a, end, 0)
    s.turn(b, end, 0)
    s.act(a, end + 0.2, "celebrate", 2.4)
    s.act(b, end + 0.3, "celebrate", 2.4)
    s.act(pet, end + 0.4, "jump", 0.6)
    est(s, 0, 2.0, look=(0, 1, -3))
    s.shot(2.0, 5.4, **{"from": [4, 3.5, 5]}, to=[3, 4.5, 3.5], look=[0, 1.6, -4])
    close(s, 5.4, 7.2, a)
    medium(s, 7.2, 10.0, b, side=-1)
    sweep(s, 10.0, end, look=(0, 1.5, -4), r=8.5, y=4.2, a0=-0.6, a1=0.4)
    sweep(s, end, end + 3.6, look=(0, 1.6, -2), r=7.5, y=3.0, a0=0.3, a1=-0.2)
    title = R.choice([f"بيت {N(a)} من المكعبات", "نبني بيتًا معًا", f"{N(b)} {V(b, 'يساعد')} في البناء"])
    desc = f"{V(a, 'يحاول')} {N(a)} بناء بيت فيسقط البرج، ثم {V(b, 'يأتي')} {N(b)} و{V2(a, b, 'ينجحان')} معًا ببناء قاعدة قوية أولًا."
    return s.done(round(end + 3.6, 1), title, desc, ["بناء", "مكعبات", "تعاون", "ألغاز"], [a, b, pet], ["house-build"])


def t_sort(s: Story, R):
    a = R.choice(KIDS + BOTS)
    helper = R.choice(PETS + JELLIES)
    s.world(R.choice(BIOMES), R.choice(TIMES))
    cols = R.sample(BRIGHT, 4)
    s.actor(a, 0, 2.6)
    s.actor(helper, -3.2, 3.2)
    pads = [(-1.6, -2.6), (1.6, -2.6), (-1.6, -5.6), (1.6, -5.6)]  # 2x2 grid fits the vertical frame
    for (x, z), c in zip(pads, cols):
        s.prop("plank", x, z, y=0.02, w=1.6, d=1.6, color=c)
    scramble = [cols[2], cols[0], cols[3], cols[1]]
    blocks = []
    for i, c in enumerate(scramble):
        p = s.prop("block", -2.4 + i * 1.6, 0.0, color=c)
        blocks.append(p)
    s.act(a, 1.0, "think", 1.4)
    s.act(helper, 2.6, "hop", 0.5)
    # each block slides onto the pad of its colour
    target = {c: pads[cols.index(c)] for c in cols}
    t = 3.4
    for k, p in enumerate(blocks):
        tx, tz = target[p["color"]]
        p["moves"] = [{"t": t, "to": [p["pos"][0], 0, -1.0]}, {"t": t + 0.8, "to": [tx, 0, -1.0]},
                      {"t": t + 1.5, "to": [tx, 0, tz]}]
        s.sfx(t + 1.4, "pop")
        s.fx(t + 1.5, "sparkle", tx, 1.2, tz)
        if k == 1:
            s.act(helper, t + 1.6, "happy", 0.8)
        t += 2.2
    s.act(a, 3.3, "push", t - 3.3)
    s.act(helper, t, "jump", 0.6)
    s.prop("star", 0, -4.1, y=2.2, appear=t + 0.2, scale=1.4)
    s.fx(t + 0.2, "confetti", 0, 3, -4)
    s.sfx(t + 0.2, "chime")
    s.act(a, t + 0.6, "celebrate", 2.4)
    est(s, 0, 2.6, look=(0, 0.5, -1.5), wide=0.85)
    close(s, 2.6, 3.6, a)
    s.shot(3.6, t, **{"from": [0, 10, 5]}, to=[0, 9, 4], look=[0, 0, -3])
    sweep(s, t, t + 3.8, look=(0, 1.4, -3.5), r=8, y=3.6, a0=-0.3, a1=0.3)
    title = R.choice(["لغز الألوان", f"{N(a)} {V(a, 'يرتب')} المكعبات", "كل مكعب في بيته"])
    desc = f"{V(a, 'يرتّب')} {N(a)} المكعبات الملوّنة، ف{V(a, 'يضع')} كل مكعب على المربع الذي يشبه لونه، فتظهر نجمة."
    return s.done(round(t + 3.8, 1), title, desc, ["ألغاز", "ألوان", "ترتيب", "مكعبات"], [a, helper], ["sort"])


def t_hat(s: Story, R):
    kid, thief = R.choice(KIDS), R.choice(["miso", "bunduq", "koko"])
    jelly = R.choice(JELLIES)
    s.world(R.choice(BIOMES), R.choice(["day", "day", "sunset"]))
    s.actor(kid, -1.5, 1.0)
    s.actor(thief, 3, 3)
    s.actor(jelly, 4, -4)
    hat = s.prop("hat", -1.5, 1.0, color=R.choice(BRIGHT))
    hat["carry"] = {"who": kid, "t0": 0, "t1": 3.0, "off": [0, 2.45, 0]}
    s.act(kid, 0.8, "wave", 1.2)
    s.move(thief, 1.6, 3.0, -1.0, 1.6, face=-90)
    s.act(thief, 3.0, "jump", 0.6)
    s.sfx(3.0, "boing")
    hat["moves"] = [{"t": 3.0, "to": [-1.0, 1.0, 1.6]}]
    hat["carry2"] = True
    s.spec["props"].append({"kind": "hat", "pos": [0, 0, 0], "color": hat["color"], "carry": {"who": thief, "t0": 3.4, "t1": 9.4, "off": [0, 1.05, 0.2]}})
    hat["hide"] = 3.3
    s.act(kid, 3.4, "surprised", 1.0)
    s.move(thief, 3.6, 6.2, 4.5, -1.0)
    s.move(thief, 6.2, 8.4, 2.0, -3.6)
    s.move(kid, 4.4, 7.0, 3.0, 0.4)
    s.move(kid, 7.0, 9.0, 1.4, -2.2)
    s.act(jelly, 8.6, "surprised", 0.8)
    s.act(thief, 9.2, "jump", 0.7)
    s.sfx(9.4, "pop")
    s.spec["props"].append({"kind": "hat", "pos": [0, 0, 0], "color": hat["color"], "carry": {"who": jelly, "t0": 9.6, "off": [0, 1.0, 0]}})
    s.act(jelly, 9.8, "happy", 3)
    s.turn(kid, 9.8, 120)
    s.act(kid, 10.4, "happy", 1.0)
    s.turn(thief, 10.0, 90)
    s.act(thief, 10.4, "hop", 0.5)
    s.turn(kid, 11.8, 0)
    s.turn(thief, 11.8, 0)
    s.act(kid, 12.2, "celebrate", 2.2)
    s.act(jelly, 12.2, "hop", 0.5)
    s.act(jelly, 13.0, "hop", 0.5)
    s.fx(12.2, "hearts", 3.5, 2.0, -3.4)
    s.sfx(12.2, "sparkle")
    est(s, 0, 2.2, look=(0, 1, 0))
    medium(s, 2.2, 4.2, kid, side=-1)
    s.shot(4.2, 9.0, **{"from": [7, 3.6, 5]}, to=[6.5, 3.8, 2], look=[2.5, 0.8, -1.2])
    close(s, 9.0, 10.6, jelly, side=-1)
    sweep(s, 10.6, 15.0, look=(2.6, 1.0, -2.6), r=6.5, y=2.8, a0=-0.3, a1=0.35)
    title = R.choice([f"أين قبعة {N(kid)}؟", f"{N(thief)} والقبعة الطائرة", "القبعة المشاغبة"])
    desc = f"{V(thief, 'يقفز')} {N(thief)} و{V(thief, 'يأخذ')} قبعة {N(kid)}، فتبدأ مطاردة مضحكة تنتهي القبعة فيها فوق رأس {N(jelly)}."
    return s.done(15.0, title, desc, ["كوميديا", "مضحك", "حيوانات", "مطاردة"], [kid, thief, jelly], ["hat"])


def t_gift(s: Story, R):
    a, b = R.sample(KIDS + BOTS, 2)
    jelly = R.choice(JELLIES)
    s.world(R.choice(BIOMES), R.choice(TIMES), lamps=[[-5, -3], [5, -3]])
    s.actor(a, -2.4, 1.6, face=30)
    s.actor(b, 2.4, 1.6, face=-30)
    s.actor(jelly, 0, -1.5, scale=0.01)
    g = s.prop("gift", 0, -1.5, color=R.choice(BRIGHT), open=6.0, wobble=2.4)
    g["wobble2"] = 4.2
    s.act(a, 1.0, "think", 1.2)
    s.act(b, 2.6, "surprised", 0.9)
    s.act(a, 4.3, "surprised", 0.9)
    s.sfx(2.4, "boing")
    s.sfx(4.2, "boing")
    g["hide"] = 6.6
    s.spec["acts"].append({"who": jelly, "t": 6.0, "do": "jump", "dur": 0.8, "h": 2.0})
    s.spec["actors"][jelly]["scaleKeys"] = [[5.95, 0.01], [6.1, 1.0]]
    s.fx(6.0, "confetti", 0, 1.5, -1.5)
    s.sfx(6.0, "pop")
    s.sfx(6.1, "sparkle")
    s.act(a, 6.4, "fall", 1.0)
    s.act(b, 6.4, "surprised", 1.2)
    s.act(jelly, 7.2, "happy", 2.0)
    for i, c in enumerate(R.sample(BRIGHT, 3)):
        s.prop("balloon", -1.2 + i * 1.2, -1.5, color=c, appear=6.2 + i * 0.15, fly=8.0 + i * 0.3)
    s.act(a, 8.6, "happy", 1.6)
    s.act(b, 8.6, "wave", 1.4)
    s.act(jelly, 10.0, "hop", 0.5)
    s.act(jelly, 10.8, "hop", 0.5)
    s.act(a, 10.4, "celebrate", 2.2)
    s.act(b, 10.5, "celebrate", 2.2)
    s.fx(10.4, "hearts", 0, 2.0, -1.2)
    s.act(jelly, 12.6, "spin", 1.2)
    s.act(a, 13.2, "wave", 1.6)
    s.act(b, 13.4, "wave", 1.6)
    s.fx(13.0, "confetti", 0, 3.2, -1.5)
    s.sfx(13.0, "chime")
    est(s, 0, 2.0, look=(0, 1, -1))
    s.shot(2.0, 4.0, **{"from": [0, 1.8, 2.6]}, to=[0, 1.6, 2.0], look=[0, 0.5, -1.5], fov=45)
    close(s, 4.0, 5.6, a)
    s.shot(5.6, 8.4, **{"from": [0, 2.4, 5.5]}, to=[0, 3.2, 6.5], look=[0, 1.6, -1.5], shake=True)
    close(s, 8.4, 10.0, b, side=-1)
    sweep(s, 10.0, 16.0, look=(0, 1.3, -0.5), r=6.5, y=2.8, a0=0.4, a1=-0.3)
    title = R.choice(["الهدية المتحركة", f"مفاجأة {N(jelly)}", "ماذا يوجد في الصندوق؟"])
    desc = f"صندوق هدية يتحرك وحده! يفتحه {N(a)} و{N(b)} ف{V(jelly, 'يقفز')} منه {N(jelly)} مع البالونات."
    return s.done(16.0, title, desc, ["مفاجأة", "كوميديا", "هدية", "مرح"], [a, b, jelly], ["gift"])


def t_trampoline(s: Story, R):
    jelly, kid = R.choice(JELLIES), R.choice(KIDS)
    s.world(R.choice(BIOMES), R.choice(["day", "sunset"]))
    s.actor(jelly, 0, -1.0)
    s.actor(kid, -3.5, 2.0, face=40)
    s.prop("trampoline", 0, -1.0)
    s.prop("star", 0, -1.0, y=5.4, scale=1.1)
    for i, (t, h) in enumerate([(1.0, 1.2), (2.4, 2.2), (3.9, 3.2)]):
        s.spec["acts"].append({"who": jelly, "t": t, "do": "jump", "dur": 0.6 + h * 0.15, "h": h})
        s.sfx(t, "boing")
    s.act(kid, 2.0, "happy", 1.0)
    s.spec["acts"].append({"who": jelly, "t": 5.6, "do": "jump", "dur": 1.0, "h": 3.9})
    s.sfx(5.6, "boing")
    s.act(jelly, 6.6, "dizzy", 1.4)
    s.act(kid, 6.6, "surprised", 1.0)
    s.move(kid, 7.6, 9.2, -1.3, -1.0, face=90)
    s.act(kid, 9.3, "think", 1.0)
    s.prop("block", -1.6, -2.6, color="#ffca28", appear=9.6)
    s.act(kid, 10.4, "push", 1.0)
    s.spec["acts"].append({"who": jelly, "t": 10.6, "do": "jump", "dur": 1.3, "h": 4.6})
    s.sfx(10.6, "boing")
    s.fx(11.25, "sparkle", 0, 5.4, -1.0)
    s.sfx(11.25, "chime")
    s.spec["props"][-2]["hide"] = 11.3
    s.spec["props"].append({"kind": "star", "pos": [0, 0, 0], "carry": {"who": jelly, "t0": 11.3, "off": [0, 1.2, 0]}, "scale": 0.7})
    s.act(jelly, 12.0, "celebrate", 2.4)
    s.act(kid, 12.0, "celebrate", 2.4)
    s.fx(12.0, "confetti", 0, 3.5, -1.0)
    est(s, 0, 2.4, look=(0, 2.0, -1))
    s.shot(2.4, 6.4, **{"from": [3.6, 1.2, 5.0]}, to=[3.0, 1.0, 4.4], look=[0, 2.8, -1], fov=55)
    close(s, 6.4, 7.8, jelly, side=-1)
    medium(s, 7.8, 10.4, kid)
    s.shot(10.4, 12.0, **{"from": [0, 2.0, 6]}, to=[0, 3.6, 6.5], look=[0, 4.0, -1])
    sweep(s, 12.0, 15.5, look=(-0.4, 1.4, -1), r=6.5, y=2.8, a0=-0.35, a1=0.3)
    title = R.choice([f"{N(jelly)} {V(jelly, 'يقفز')} إلى النجمة", "القفزة العالية", f"{N(kid)} و{N(jelly)} والنجمة"])
    desc = f"{V(jelly, 'يحاول')} {N(jelly)} الوصول إلى النجمة بالقفز، ف{V(jelly, 'يدوخ')}، ثم {V(kid, 'يساعد')}{H(jelly)} {N(kid)} حتى {V(jelly, 'يمسك')}ها."
    return s.done(15.5, title, desc, ["كوميديا", "قفز", "نجمة", "مرح"], [jelly, kid], ["trampoline", "star"])


def t_chick(s: Story, R):
    kid, guide = R.choice(KIDS), R.choice(["miso", "bunduq", "dubdub"])
    s.world(R.choice(["meadow", "forest", "snow", "beach"]), R.choice(["day", "sunset"]))
    s.actor("koko", 3.0, 2.6, expr="sad")
    s.actor(kid, -3, 3)
    s.actor(guide, -4.4, 4.2)
    s.prop("nest", -3.0, -6.0)
    s.prop("egg", -3.2, -6.0, y=0.25)
    s.act("koko", 0.6, "sad", 2.4)
    s.sfx(1.0, "chirp")
    s.move(kid, 2.4, 4.4, 1.6, 2.4, face=90)
    s.move(guide, 2.6, 4.6, 1.2, 3.6, face=90)
    s.act(kid, 4.6, "wave", 1.0)
    s.act("koko", 5.0, "hop", 0.4)
    s.sfx(5.0, "chirp")
    s.act(kid, 5.8, "think", 1.0)
    s.move(guide, 6.6, 9.4, -2.0, -3.6)
    s.move(kid, 6.9, 9.6, -1.4, -2.6)
    s.move("koko", 7.1, 9.9, -2.4, -4.6)
    s.act("koko", 10.2, "happy", 1.0)
    big = {"kind": "chick", "palette": {}, "start": [-3.8, -6.6], "face": 30, "scale": 1.6}
    s.spec["actors"]["koko_mom"] = big
    s.spec["tracks"]["koko_mom"] = [{"t": 0, "pos": [-3.8, -6.6], "face": 30}]
    s.act("koko_mom", 10.0, "hop", 0.6)
    s.sfx(10.2, "chirp")
    s.move("koko", 10.6, 11.6, -3.0, -5.4, face=0)
    s.act("koko", 11.8, "jump", 0.6)
    s.act("koko_mom", 11.9, "celebrate", 1.6)
    s.fx(12.0, "hearts", -3.3, 1.6, -5.6)
    s.sfx(12.0, "sparkle")
    s.turn(kid, 12.2, 0)
    s.turn(guide, 12.3, 0)
    s.act(kid, 12.6, "celebrate", 2.0)
    s.act(guide, 12.7, "hop", 0.5)
    est(s, 0, 2.4, look=(1, 0.6, 0))
    close(s, 2.4, 4.6, "koko", side=1)
    medium(s, 4.6, 6.6, kid, side=-1)
    s.shot(6.6, 10.0, follow="koko", offset=[2.5, 2.6, 5.0], lookOff=[-0.5, 0.6, -1.5])
    s.shot(10.0, 12.4, **{"from": [-1.0, 1.8, -2.4]}, to=[-1.4, 1.6, -3.0], look=[-3.3, 0.6, -5.8], fov=46)
    sweep(s, 12.4, 16.0, look=(-2.2, 0.9, -4.6), r=6, y=2.6, a0=0.4, a1=-0.2)
    s.spec["actors"]["koko"]["scale"] = 0.9
    title = R.choice(["كوكو يعود إلى عشه", f"{N(kid)} {V(kid, 'يساعد')} الصوص الصغير", "أين أمي؟"])
    desc = f"صوص صغير تائه، {V2(kid, guide, 'يرشد')}ه {N(kid)} و{N(guide)} إلى العش حيث تنتظره أمه."
    return s.done(16.0, title, desc, ["حيوانات", "صداقة", "مساعدة", "قصة"], ["koko", kid, guide], ["nest"])


def t_ball(s: Story, R):
    pup, friend = R.choice(["bunduq", "miso", "dubdub"]), R.choice(KIDS + ["koko"])
    s.world(R.choice(["meadow", "beach", "snow", "candy"]), R.choice(["day", "sunset"]))
    s.actor(pup, -2, 2.4)
    s.actor(friend, 3, -2.4, face=-40)
    ball = s.prop("ball", -1.0, 2.0, color=R.choice(BRIGHT))
    ball["moves"] = [{"t": 1.2, "to": [-1.0, 1.2, 2.0], "ease": "linear"}, {"t": 1.6, "to": [-1.0, 0, 2.0]}, {"t": 2.6, "to": [-1.0, 0.8, 1.6]},
                     {"t": 3.0, "to": [-1.0, 0, 1.4]}, {"t": 4.4, "to": [5.5, 0, -5.0]}]
    s.act(pup, 1.0, "hop", 0.5)
    s.act(pup, 2.4, "hop", 0.5)
    s.sfx(1.6, "boing")
    s.sfx(3.0, "boing")
    s.act(pup, 3.4, "spin", 0.8)
    s.act(pup, 4.6, "surprised", 0.9)
    s.act(pup, 5.6, "sad", 1.6)
    s.move(friend, 5.2, 6.8, 5.0, -4.4, face=180)
    s.act(friend, 7.0, "carry", 1.6)
    ball["carry"] = {"who": friend, "t0": 7.0, "t1": 9.6, "off": [0, 2.2 if CAST[friend]["kind"] == "kid" else 1.1, 0.2]}
    s.move(friend, 7.4, 9.6, -0.6, 1.0, face=-90)
    ball["moves"].append({"t": 9.6, "to": [-1.0, 0, 1.4]})
    s.act(pup, 9.8, "jump", 0.6)
    s.sfx(9.9, "chime")
    s.act(friend, 10.0, "happy", 1.2)
    s.move(pup, 10.6, 11.6, -1.6, 0.6, face=90)
    s.act(pup, 11.8, "push", 0.8)
    ball["moves"].append({"t": 12.0, "to": [0.6, 0, 1.0], "ease": "linear"})
    s.act(friend, 12.4, "celebrate", 2.2)
    s.act(pup, 12.6, "celebrate", 2.0)
    s.fx(12.6, "hearts", -0.4, 2.0, 1.0)
    s.sfx(12.6, "sparkle")
    est(s, 0, 2.0, look=(0, 0.6, 0.5))
    medium(s, 2.0, 4.4, pup, side=-1)
    close(s, 4.4, 6.0, pup)
    s.shot(6.0, 9.6, follow=friend, offset=[-3, 3.0, 6.0], lookOff=[0, 1.0, 0])
    close(s, 9.6, 11.0, pup, side=-1)
    sweep(s, 11.0, 15.0, look=(-0.4, 0.9, 0.8), r=6, y=2.6, a0=-0.35, a1=0.3)
    title = R.choice([f"كرة {N(pup)} الضائعة", "الكرة الملونة", f"{N(friend)} {V(friend, 'يعيد')} الكرة"])
    desc = f"{V(pup, 'يلعب')} {N(pup)} بالكرة فتتدحرج بعيدًا، ف{V(friend, 'يعيد')}ها {N(friend)} ويلعبان معًا."
    return s.done(15.0, title, desc, ["حيوانات", "كرة", "مشاركة", "لعب"], [pup, friend], ["ball"])


def t_machine(s: Story, R):
    bot, kid = "tik", R.choice(KIDS)
    out = R.choice(["bubbles", "confetti", "hearts"])
    s.world(R.choice(BIOMES), R.choice(TIMES), lamps=[[-5, -3], [5, -3]])
    s.actor(bot, -2.4, 0.8, face=60)
    s.actor(kid, 3.2, 2.6, face=-40)
    m = s.prop("machine", 0, -1.6, color=R.choice(["#90a4ae", "#80cbc4", "#ce93d8"]), gearFrom=2.0, wobble=3.4)
    s.act(bot, 0.8, "think", 1.2)
    s.act(bot, 2.0, "push", 1.2)
    s.sfx(2.2, "whoosh")
    s.fx(3.4, "puff", 0.6, 2.4, -1.6)
    s.sfx(3.4, "boing")
    s.act(bot, 3.6, "dizzy", 1.6)
    s.act(kid, 3.6, "surprised", 1.0)
    s.move(kid, 5.0, 6.6, 1.6, 0.2, face=-120)
    s.act(kid, 6.8, "think", 1.2)
    p = s.prop("block", 2.4, 0.8, color="#ffca28", appear=7.6)
    p["moves"] = [{"t": 8.2, "to": [1.0, 1.2, -1.0]}]
    p["hide"] = 9.0
    s.sfx(8.9, "pop")
    s.act(kid, 8.2, "push", 0.8)
    s.act(bot, 9.2, "nod", 0.8)
    s.act(bot, 10.0, "push", 0.8)
    s.sfx(10.2, "whoosh")
    m["gearFrom2"] = 10.2
    s.fx(10.8, out, 0, 2.4, -1.4, n=40)
    s.fx(11.8, "sparkle", 0, 2.6, -1.4)
    s.sfx(10.8, "sparkle")
    s.sfx(11.8, "chime")
    s.turn(bot, 11.6, 0)
    s.turn(kid, 11.6, 0)
    s.act(bot, 12.0, "celebrate", 2.4)
    s.act(kid, 12.1, "celebrate", 2.4)
    est(s, 0, 2.0, look=(0, 1.2, -1))
    s.shot(2.0, 3.6, **{"from": [2.6, 2.2, 2.8]}, to=[2.2, 2.4, 2.2], look=[0, 1.4, -1.6], fov=46)
    close(s, 3.6, 5.0, bot, side=-1)
    medium(s, 5.0, 8.0, kid)
    s.shot(8.0, 10.6, **{"from": [-3.0, 3.0, 5.0]}, to=[-2.5, 2.6, 4.0], look=[0, 1.2, -1.4])
    sweep(s, 10.6, 15.0, look=(0, 1.8, -1.4), r=7, y=3.2, a0=0.35, a1=-0.3)
    outar = {"bubbles": "فقاعات", "confetti": "قصاصات ملونة", "hearts": "قلوب"}[out]
    title = R.choice(["آلة تيك العجيبة", "اختراع تيك", f"تيك و{N(kid)} يصلحان الآلة"])
    desc = f"يشغّل تيك آلته فتخرج نفخة دخان! {V(kid, 'يضيف')} {N(kid)} القطعة الناقصة، فتصنع الآلة {outar}."
    return s.done(15.0, title, desc, ["روبوت", "اختراع", "إصلاح", "تعاون"], [bot, kid], ["machine", out])


def t_rocket(s: Story, R):
    bot, kid = "tik", R.choice(KIDS)
    s.world(R.choice(["meadow", "desert", "snow"]), R.choice(["day", "sunset", "night"]))
    s.actor(bot, -2.6, 1.6, face=40)
    s.actor(kid, 2.6, 1.6, face=-40)
    cols = R.sample(BRIGHT, 2)
    body = ([[0, y, -3, "#eceff1"] for y in range(5)] + [[-1, 0, -3, cols[0]], [1, 0, -3, cols[0]], [-1, 1, -3, cols[0]],
            [1, 1, -3, cols[0]], [0, 5, -3, cols[1]]])
    s.act(kid, 0.6, "think", 1.2)
    s.build(1.8, 0.45, body)
    s.act(bot, 2.0, "push", 2.2)
    rocket_t = 1.8 + 0.45 * len(body) + 0.6
    s.act(kid, rocket_t, "happy", 1.0)
    s.sfx(rocket_t + 0.4, "whoosh")
    toy = s.prop("rocket", 4.8, -5.5, appear=rocket_t + 0.2, scale=0.6, fly=rocket_t + 2.0)
    s.fx(rocket_t + 2.0, "smoke", 4.8, 0.4, -5.5)
    s.fx(rocket_t + 2.6, "sparkle", 4.8, 4.0, -5.5)
    s.sfx(rocket_t + 2.0, "whoosh")
    s.act(bot, rocket_t + 2.0, "surprised", 1.0)
    s.act(kid, rocket_t + 2.2, "surprised", 1.0)
    s.turn(bot, rocket_t + 3.2, 0)
    s.turn(kid, rocket_t + 3.2, 0)
    s.act(bot, rocket_t + 3.6, "wave", 1.6)
    s.act(kid, rocket_t + 3.6, "celebrate", 2.2)
    s.fx(rocket_t + 3.8, "confetti", 0, 4.5, -3)
    s.sfx(rocket_t + 3.8, "chime")
    s.act(bot, rocket_t + 6.0, "spin", 1.2)
    s.act(kid, rocket_t + 6.2, "jump", 0.7)
    end = rocket_t + 8.4
    est(s, 0, 1.8, look=(0, 1.4, -2))
    sweep(s, 1.8, rocket_t, look=(0, 2.0, -3), r=8, y=3.0, a0=-0.5, a1=0.4)
    s.shot(rocket_t, rocket_t + 2.0, **{"from": [0.2, 2.0, 3.0]}, to=[0.5, 2.2, 2.4], look=[4.8, 1.2, -5.5], fov=48)
    s.shot(rocket_t + 2.0, rocket_t + 3.4, **{"from": [2.0, 1.6, 3.0]}, to=[2.0, 2.0, 3.0], look=[4.8, 7.0, -5.5])
    sweep(s, rocket_t + 3.4, end, look=(0, 1.6, -1.5), r=7.5, y=3.0, a0=0.3, a1=-0.3)
    title = R.choice(["صاروخ المكعبات", f"تيك و{N(kid)} يبنيان صاروخًا", "إلى السماء!"])
    desc = f"يبني تيك و{N(kid)} صاروخًا من المكعبات، ثم يطلقان صاروخ لعبة صغيرًا يحلّق في السماء."
    tpl = s.done(round(end, 1), title, desc, ["روبوت", "صاروخ", "بناء", "فضاء"], [bot, kid], ["rocket"])
    toy["scale"] = 0.6
    return tpl


TEMPLATES = {  # name -> (fn, category)
    "bridge": (t_bridge, "adventure"), "key": (t_key, "adventure"),
    "race": (t_race, "race"), "train": (t_train, "race"),
    "house": (t_house, "build"), "sort": (t_sort, "build"),
    "hat": (t_hat, "comedy"), "gift": (t_gift, "comedy"), "trampoline": (t_trampoline, "comedy"),
    "chick": (t_chick, "animals"), "ball": (t_ball, "animals"),
    "machine": (t_machine, "robots"), "rocket": (t_rocket, "robots"),
}
# hypothesis mix for 30 (spec §3), scaled for smaller batches
MIX = {"adventure": 8, "race": 5, "build": 5, "comedy": 5, "animals": 4, "robots": 3}
CAT_TEMPLATES = {}
for _k, (_f, _c) in TEMPLATES.items():
    CAT_TEMPLATES.setdefault(_c, []).append(_k)


def plan_counts(n: int) -> dict:
    tot = sum(MIX.values())
    raw = {c: n * v / tot for c, v in MIX.items()}
    out = {c: int(v) for c, v in raw.items()}
    for c in sorted(raw, key=lambda c: raw[c] - out[c], reverse=True)[: n - sum(out.values())]:
        out[c] += 1
    return out


QUEST_FOR = {"adventure": ["river", "maze", "tower", "wall"], "build": ["wall", "tower"], "comedy": ["windy", "bounce"],
             "animals": ["sleepy", "windy", "river"], "robots": ["tower", "wall", "bounce", "maze"]}


def calm_shots(spec: dict, min_len: float = 1.7) -> None:
    """Calm pacing for young viewers: a shot shorter than min_len is folded into the shot before it (or after it,
    for the first), so the film cuts at most about every 1.7 s. Camera moves stretch; nothing is cut out of the story."""
    sh = sorted(spec["shots"], key=lambda x: x["t0"])
    out = []
    for x in sh:
        if out and x["t1"] - x["t0"] < min_len:
            out[-1]["t1"] = x["t1"]
        elif out and out[-1]["t1"] - out[-1]["t0"] < min_len:
            x = {**x, "t0": out[-1]["t0"]}
            out[-1] = x
        else:
            out.append(dict(x))
    if len(out) > 1 and out[-1]["t1"] - out[-1]["t0"] < min_len:
        out[-2]["t1"] = out.pop()["t1"]
    spec["shots"] = out


def portfolio_order(portfolio: dict[str, int], n: int, R: random.Random) -> list[tuple[str, str]]:
    """Scale the per-30 mix to n (largest remainder) and turn it into story slots.
    Keys: a direction name; "cat:<category>" for templates/quests of that category; "explore" for one-off experiments
    (guess / grow / chase, the least used first)."""
    from engines.blocky.directions import DIRECTIONS
    total = sum(portfolio.values())
    raw = {k: v * n / total for k, v in portfolio.items()}
    cnt = {k: int(x) for k, x in raw.items()}
    for k in sorted(raw, key=lambda k: -(raw[k] - cnt[k]))[: n - sum(cnt.values())]:
        cnt[k] += 1
    order = []
    explore = ["guess", "grow", "chase"]
    R.shuffle(explore)
    for k, c in cnt.items():
        for i in range(c):
            if k.startswith("cat:"):
                ts = CAT_TEMPLATES[k[4:]]
                order.append((ts[(i + R.randrange(len(ts))) % len(ts)], k[4:]))
            elif k == "explore":
                d = explore[i % len(explore)]
                order.append(("dir:" + d, DIRECTIONS[d][1]))
            else:
                order.append(("dir:" + k, DIRECTIONS[k][1]))
    R.shuffle(order)
    return order


MIN_DURATION = 16.0  # market study 2026-12-06: made-for-kids Shorts of 16-30 s had the highest median views/day


def generate(day: str, n: int, history: set[str], start_index: int = 1, only: list[str] | None = None,
             quest_share: float = 0.65, directions_share: float = 0.0, portfolio: dict | None = None) -> list[dict]:
    """n distinct stories for `day`. A story whose signature was made before (history) is never repeated.

    directions_share > 0 (Phase VI): that share of the batch uses the creative directions (engines/blocky/directions.py),
    picked by the day's theme and by what the owner's real view data favours (engines/blocky/learn.py); the rest uses
    composed quests and templates as before.
    """
    seed0 = int(hashlib.sha256(f"{day}:{start_index}".encode()).hexdigest()[:8], 16)
    R = random.Random(seed0)
    order = []
    n_dir = 0 if only else int(round(n * directions_share))
    if portfolio and not only:  # owner brief 2026-12-07: a fixed creative mix per day, scaled to n
        order, n_dir = portfolio_order(portfolio, n, R), 0
    elif only:
        order = [(t, TEMPLATES[t][1]) for t in only]
    else:
        for cat, k in plan_counts(n - n_dir).items():
            ts = CAT_TEMPLATES[cat]
            order += [(ts[i % len(ts)], cat) for i in range(k)]
    theme = None
    if n_dir:
        from engines.blocky.directions import DIRECTIONS, theme_for
        from engines.blocky.learn import weights
        theme = theme_for(day)
        from engines.research.trends import prior_weights
        lw = weights("direction", list(DIRECTIONS))
        mw = prior_weights(list(DIRECTIONS))  # market study (public YouTube data), neutral when missing or expired
        used: dict[str, int] = {}
        for _ in range(n_dir):
            w = {d: (1.0 + theme["boost"].get(d, 0)) * lw[d] * mw[d] * (0.45 ** used.get(d, 0)) for d in DIRECTIONS}
            pick = R.choices(list(w), weights=list(w.values()))[0]
            used[pick] = used.get(pick, 0) + 1
            order.append(("dir:" + pick, DIRECTIONS[pick][1]))
    if not only:
        R.shuffle(order)
    specs, seen = [], set(history)
    for i, (tpl, cat) in enumerate(order):
        for attempt in range(40):
            seed = R.randint(1, 2**31 - 1)
            sid = f"bk-{day.replace('-', '')}-{start_index + i:02d}"
            if tpl.startswith("dir:"):
                from engines.blocky.directions import make
                s = Story(sid, seed, tpl[4:], cat, random.Random(seed))
                parts = {}
                if theme and theme.get("worlds"):
                    parts["world"] = random.Random(seed + 3).choice(theme["worlds"])
                spec = make(tpl[4:], s, random.Random(seed + 1), parts)
            else:
                use_quest = not only and cat in QUEST_FOR and random.Random(seed + 7).random() < quest_share
                s = Story(sid, seed, "quest" if use_quest else tpl, cat, random.Random(seed))
                if use_quest:  # a freshly composed story (engines/blocky/quests.py) instead of a fixed template
                    from engines.blocky.quests import compose
                    QR = random.Random(seed + 1)
                    parts = {"obstacle": QR.choice(QUEST_FOR[cat])}
                    if cat == "robots":
                        parts["hero"] = "tik"
                    if cat == "animals":
                        parts["buddy"] = QR.choice(PETS)
                    if theme and theme.get("worlds"):
                        parts["world"] = QR.choice([w for w in theme["worlds"] if w in ("moon",)] or ["moon"])
                    spec = compose(s, QR, parts)
                else:
                    spec = TEMPLATES[tpl][0](s, random.Random(seed + 1))
            if spec["signature"] not in seen:
                seen.add(spec["signature"])
                spec.setdefault("music", {"seed": seed % 100000, "bpm": random.Random(seed).choice([100, 104, 108, 112]),
                                          "root": random.Random(seed + 2).choice([57, 60, 62, 64, 65])})
                if (directions_share > 0 or portfolio) and spec["duration"] < MIN_DURATION:  # hold the happy ending a moment
                    spec["duration"] = MIN_DURATION
                    last = max(spec["shots"], key=lambda x: x["t1"])
                    last["t1"] = MIN_DURATION
                if directions_share > 0 or portfolio:  # Phase VI finish for every story in the batch
                    from engines.blocky.bilingual import english
                    spec.update(english(spec))
                    spec["score"] = True
                    calm_shots(spec)
                    spec["theme"] = theme["id"] if theme else ("portfolio" if portfolio else "")
                    spec["render"].update(soft=True, shadow=1536)
                specs.append(spec)
                break
    return specs
