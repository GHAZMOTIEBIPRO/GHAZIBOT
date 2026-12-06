"""Compositional story generator for the blocky Shorts (no language model, no paid service).

Instead of a fixed template, a quest is assembled from interchangeable parts:
    opening (how the hero meets the goal) x obstacle + solution x ending (how it resolves)
around a goal object, a cast (hero, buddy, sometimes a third friend), a world and a time of day.
Every part keeps the story shape: beginning, goal, problem, a solution the characters find, a warm ending.
The combinations (6 openings x 7 obstacles x 6 endings x 10 goals x casts x 9 worlds x 3 times) give
hundreds of thousands of distinct stories; a signature of the parts keeps any one from repeating.
"""
from __future__ import annotations

import random

from engines.blocky.stories import BOTS, BRIGHT, CAST, JELLIES, KIDS, PETS, V2, Story, V, close, est, medium, sweep

GOALS = {"star": "النجمة", "gem": "الجوهرة", "cake": "الكعكة", "gift": "الهدية", "balloon": "البالون", "apple": "التفاحة",
         "egg": "البيضة الذهبية", "flag": "الراية", "fish": "السمكة", "ball": "الكرة"}
WORLDS = ["meadow", "forest", "desert", "snow", "candy", "beach", "autumn", "moon", "mushroom"]
WORLD_AR = {"meadow": "المرج", "forest": "الغابة", "desert": "الصحراء", "snow": "الثلج", "candy": "أرض الحلوى", "beach": "الشاطئ",
            "autumn": "غابة الخريف", "moon": "القمر", "mushroom": "غابة الفطر"}
GZ = -8.0  # goal depth
GOAL_Y = {"balloon": 1.2, "flag": 0.0}


def N(c):
    return CAST[c]["name"]


class Q:
    """Shared state while composing: who, where the hero stands, and what to say about it."""

    def __init__(self, s: Story, R: random.Random, hero, buddy, goal):
        self.s, self.R, self.hero, self.buddy, self.goal = s, R, hero, buddy, goal
        self.hx, self.hz, self.bx, self.bz = -1.0, 3.0, 1.3, 3.6
        self.goal_prop = None
        self.words: list[str] = []  # description fragments
        self.parts: list[str] = []  # signature parts

    def walk(self, t0, t1, x, z, face=180, buddy=True, bdx=1.6, bdz=0.8):
        self.s.move(self.hero, t0, t1, x, z, face=face)
        self.hx, self.hz = x, z
        if buddy:
            self.s.move(self.buddy, t0 + 0.25, t1 + 0.25, x + bdx, z + bdz, face=face)
            self.bx, self.bz = x + bdx, z + bdz


# ------------------------------------------------------------------ openings (t=0 -> t when the goal is seen)
def op_walk_in(q: Q, t):
    s = q.s
    s.actor(q.hero, -6.5, 3.0, face=90)
    s.actor(q.buddy, -8.0, 3.6, face=90)
    q.walk(0.2, 2.4, -1.0, 3.0, face=90, bdx=-1.6, bdz=0.6)
    s.turn(q.hero, 2.6, 180)
    s.act(q.hero, 2.8, "surprised", 0.9)
    s.act(q.buddy, 3.0, "hop", 0.5)
    est(s, 0, 2.6, look=(-2, 0.8, 1), wide=0.7)
    q.words.append(f"{V(q.hero, 'يمشي')} {N(q.hero)} مع {N(q.buddy)}، ف{V(q.hero, 'يرى')} {GOALS[q.goal]} من بعيد")
    return 3.0


def op_wake_up(q: Q, t):
    s = q.s
    s.actor(q.hero, -1.0, 3.0, face=0)
    s.actor(q.buddy, 1.3, 3.6, face=-60)
    s.act(q.hero, 0.0, "sleep", 2.2)
    s.act(q.buddy, 1.0, "hop", 0.5)
    s.act(q.buddy, 1.6, "hop", 0.5)
    s.act(q.hero, 2.3, "surprised", 0.8)
    s.turn(q.hero, 2.9, 180)
    s.sfx(1.0, "boing")
    close(s, 0, 2.9, q.hero)
    q.words.append(f"{V(q.buddy, 'يوقظ')} {N(q.buddy)} {N(q.hero)}، فيلمع شيء في الأفق: {GOALS[q.goal]}")
    return 3.2


def op_sky_drop(q: Q, t):
    s = q.s
    s.actor(q.hero, -1.0, 3.0, face=0)
    s.actor(q.buddy, 1.3, 3.6, face=-30)
    s.act(q.hero, 0.4, "wave", 1.2)
    s.act(q.buddy, 0.6, "happy", 1.0)
    q.drop = True
    s.turn(q.hero, 1.9, 180)
    s.turn(q.buddy, 2.0, 180)
    s.act(q.hero, 2.6, "surprised", 0.9)
    medium(s, 0, 1.9, q.hero)
    q.words.append(f"فجأة يلمع شيء ويسقط من السماء بعيدًا: {GOALS[q.goal]}")
    return 3.0


def op_think(q: Q, t):
    s = q.s
    s.actor(q.hero, -1.0, 3.0, face=180)
    s.actor(q.buddy, 1.3, 3.6, face=180)
    s.act(q.hero, 0.3, "think", 1.6)
    s.act(q.buddy, 1.0, "look", 0.8, face=180)
    s.act(q.hero, 2.0, "nod", 0.8)
    s.shot(0, 2.8, **{"from": [-2.5, 2.4, 6.5]}, to=[-1.8, 2.2, 5.6], look=[0, 1, -4])
    q.words.append(f"{V(q.hero, 'يريد')} {N(q.hero)} الوصول إلى {GOALS[q.goal]}")
    return 2.8


OPENINGS = {"walk_in": op_walk_in, "wake_up": op_wake_up, "sky_drop": op_sky_drop, "think": op_think}


# ------------------------------------------------------------------ obstacles (each ends with the hero past it, near the goal)
def ob_river(q: Q, t):
    s, R = q.s, q.R
    s.spec["world"]["river"] = {"z": -3, "w": 3}
    q.walk(t, t + 1.6, -1.0, 0.4)
    s.act(q.hero, t + 1.8, "shake", 1.0)
    s.act(q.buddy, t + 2.0, "think", 1.2)
    bc = R.choice(["#a1887f", "#8d6e63", "#ffca28", "#90a4ae", "#ef9a9a"])
    s.build(t + 3.0, 0.3, [[x, -1, z, bc] for z in (-2, -3, -4) for x in (-1, 0, 1)])
    s.act(q.hero, t + 6.0, "jump", 0.7)
    s.sfx(t + 6.0, "boing")
    medium(s, t, t + 3.0, q.hero, side=-1)
    s.shot(t + 3.0, t + 6.0, **{"from": [5.5, 3.4, 3.0]}, to=[4.5, 3.8, 2.0], look=[0, -0.2, -3])
    q.walk(t + 6.3, t + 8.4, -0.4, -6.2)
    s.shot(t + 6.3, t + 8.4, follow=q.hero, offset=[2.6, 3.4, 6.2], lookOff=[0, 0.8, -1.5], world=True)
    q.words.append(f"لكن نهرًا يقطع الطريق، ف{V2(q.hero, q.buddy, 'يبنيان')} جسرًا من المكعبات")
    return t + 8.4, "river"


def ob_wall(q: Q, t):
    s, R = q.s, q.R
    c = R.sample(BRIGHT, 2)
    blocks = [[x, y, -3, c[(x + y) % 2]] for x in range(-3, 4) for y in (0, 1)]
    s.build(-1.0, 0.0, blocks, collapse=t + 4.4)
    q.walk(t, t + 1.6, -0.6, -1.6)
    s.act(q.hero, t + 1.7, "push", 1.2)
    s.act(q.hero, t + 2.9, "sad", 0.8)
    s.act(q.buddy, t + 3.0, "think", 0.8)
    s.move(q.buddy, t + 3.2, t + 3.8, 0.6, -1.6, face=180)
    s.act(q.hero, t + 3.9, "push", 0.8)
    s.act(q.buddy, t + 3.9, "push", 0.8)
    s.fx(t + 4.4, "puff", 0, 1.0, -3)
    s.sfx(t + 4.4, "whoosh")
    s.act(q.hero, t + 4.8, "celebrate", 1.0)
    close(s, t, t + 2.9, q.hero)
    s.shot(t + 2.9, t + 6.0, **{"from": [3.5, 2.6, 3.0]}, to=[3.0, 2.8, 2.2], look=[0, 0.8, -3])
    q.walk(t + 6.0, t + 8.0, -0.4, -6.2, bdx=1.4)
    s.shot(t + 6.0, t + 8.0, follow=q.hero, offset=[2.6, 3.4, 6.2], lookOff=[0, 0.8, -1.5], world=True)
    q.words.append(f"لكن جدارًا من المكعبات يسد الطريق، ف{V2(q.hero, q.buddy, 'يدفعان')}ه معًا حتى يتفكك")
    return t + 8.0, "wall"


def ob_tower(q: Q, t):
    s, R = q.s, q.R
    q.goal_y = 3.0
    s.build(-1.0, 0.0, [[0, y, GZ, "#90a4ae"] for y in range(3)])
    q.walk(t, t + 2.4, -1.0, -6.2)
    s.act(q.hero, t + 2.6, "look", 0.8, face=180)
    s.act(q.hero, t + 3.4, "think", 1.0)
    sc = R.choice(["#ffca28", "#a5d6a7", "#f48fb1", "#80deea"])
    steps = [[-1, 0, -7, sc], [-1, 0, -8, sc], [-1, 1, -8, sc], [-2, 0, -8, sc], [-2, 1, -8, sc], [-2, 2, -8, sc]]
    s.build(t + 4.2, 0.35, steps)
    s.act(q.buddy, t + 4.4, "push", 2.0)
    k = s.spec["tracks"][q.hero]
    k.append({"t": t + 6.8, "pos": [-1.0, -6.8], "face": 180})
    k.append({"t": t + 7.4, "pos": [-1.0, 1.0, -7.0], "face": 180})
    k.append({"t": t + 8.0, "pos": [-1.0, 2.0, -8.0], "face": 90})
    s.act(q.hero, t + 6.8, "hop", 0.6)
    s.act(q.hero, t + 7.4, "hop", 0.6)
    s.sfx(t + 6.9, "pop")
    s.sfx(t + 7.5, "pop")
    q.hero_y = 2.0
    s.shot(t, t + 2.6, follow=q.hero, offset=[2.4, 3.0, 5.6], lookOff=[0, 1.0, -1.5], world=True)
    s.shot(t + 2.6, t + 8.4, **{"from": [4.0, 3.2, -2.0]}, to=[3.2, 3.8, -2.6], look=[-0.6, 1.6, -7.6])
    q.hx, q.hz = -1.0, -8.0
    q.words.append(f"لكن الهدف فوق برج عالٍ، ف{V2(q.hero, q.buddy, 'يبنيان')} درجًا ويصعد البطل")
    return t + 8.4, "tower"


def ob_bounce(q: Q, t):
    s = q.s
    q.goal_y = 4.2
    q.walk(t, t + 2.2, -1.2, -6.4)
    s.prop("trampoline", 0, -6.4, appear=t + 3.4)
    s.act(q.hero, t + 2.4, "jump", 0.6)
    s.act(q.hero, t + 3.0, "shake", 0.8)
    s.act(q.buddy, t + 2.8, "think", 0.8)
    s.fx(t + 3.4, "puff", 0, 0.4, -6.4)
    s.sfx(t + 3.4, "pop")
    s.move(q.hero, t + 4.0, t + 4.6, 0, -6.4, face=180)
    for i, (dt, h) in enumerate([(4.8, 1.6), (5.8, 2.8)]):
        s.spec["acts"].append({"who": q.hero, "t": t + dt, "do": "jump", "dur": 0.8 + h * 0.1, "h": h})
        s.sfx(t + dt, "boing")
    q.catch_t = t + 7.3
    s.spec["acts"].append({"who": q.hero, "t": t + 6.9, "do": "jump", "dur": 1.2, "h": 3.6})
    s.sfx(t + 6.9, "boing")
    q.hx, q.hz = 0.0, -6.4
    s.shot(t, t + 3.4, follow=q.hero, offset=[2.4, 3.0, 5.6], lookOff=[0, 1.0, -1.5], world=True)
    s.shot(t + 3.4, t + 8.4, **{"from": [3.2, 1.4, -1.8]}, to=[2.8, 1.6, -2.4], look=[0, 2.6, -7.0], fov=55)
    q.words.append(f"لكنه عالٍ جدًا، ف{V2(q.hero, q.buddy, 'يحضران')} ترامبولين للقفز حتى يمسكه البطل")
    return t + 8.4, "bounce"


def ob_sleepy(q: Q, t):
    s, R = q.s, q.R
    guard = "dubdub" if "dubdub" not in (q.hero, q.buddy) else "bunduq"
    s.actor(guard, 0.0, -3.4, face=0, scale=1.35)
    s.act(guard, 0.0, "sleep", t + 4.6)
    q.walk(t, t + 1.6, -0.8, -1.2)
    s.act(q.hero, t + 1.8, "surprised", 0.8)
    s.act(q.hero, t + 2.6, "shake", 0.8)
    s.act(q.buddy, t + 2.8, "think", 0.8)
    snack = R.choice(["apple", "fish", "cake"])
    s.prop(snack, 0, 0, appear=t + 3.4, carry={"who": q.buddy, "t0": t + 3.4, "t1": t + 4.9, "off": [0, 1.3, 0.3]}, hide=t + 6.6)
    s.move(q.buddy, t + 3.6, t + 4.6, 0.9, -2.4, face=-150)
    s.act(guard, t + 4.7, "surprised", 0.8)
    s.act(guard, t + 5.4, "happy", 1.2)
    s.fx(t + 5.4, "hearts", 0, 2.0, -3.4)
    s.sfx(t + 5.4, "chime")
    s.move(guard, t + 6.4, t + 7.4, 3.6, -3.6, face=0)
    s.act(guard, t + 7.6, "wave", 1.2)
    q.extra.append(guard)
    close(s, t, t + 2.8, q.hero, side=-1)
    s.shot(t + 2.8, t + 7.6, **{"from": [3.6, 2.4, 1.6]}, to=[3.0, 2.6, 1.0], look=[0, 1.0, -3.2])
    q.walk(t + 7.4, t + 9.2, -0.6, -6.2)
    s.shot(t + 7.6, t + 9.2, follow=q.hero, offset=[2.6, 3.4, 6.2], lookOff=[0, 0.8, -1.5], world=True)
    q.words.append(f"لكن {N(guard)} نائم في الطريق، ف{V2(q.hero, q.buddy, 'يقدمان')} له وجبة لطيفة فيفسح لهما")
    return t + 9.2, "sleepy"


def ob_windy(q: Q, t):
    s = q.s
    q.goal_moves = True
    q.walk(t, t + 2.0, -1.0, -5.8)
    s.act(q.hero, t + 2.1, "surprised", 0.8)
    s.sfx(t + 2.1, "whoosh")
    s.fx(t + 2.1, "puff", 0, 1.0, GZ)
    q.goal_path = [(t + 2.1, [4.0, GZ + 1.0]), (t + 4.2, [4.0, GZ + 1.0]), (t + 5.2, [-3.0, GZ + 2.0])]
    s.move(q.hero, t + 2.6, t + 4.2, 3.0, GZ + 2.2, face=90)
    s.act(q.hero, t + 4.3, "jump", 0.7)
    s.move(q.hero, t + 4.9, t + 6.6, -2.2, GZ + 2.6, face=-90)
    s.move(q.buddy, t + 4.6, t + 6.4, -3.6, GZ + 3.2, face=-90)
    s.act(q.buddy, t + 6.5, "jump", 0.8)
    s.act(q.hero, t + 6.0, "dizzy", 0.8)
    q.catch_who, q.catch_t = q.buddy, t + 6.9
    s.shot(t, t + 2.2, follow=q.hero, offset=[2.4, 3.0, 5.6], lookOff=[0, 1.0, -1.5], world=True)
    s.shot(t + 2.2, t + 7.6, **{"from": [0.5, 3.6, -0.5]}, to=[-0.5, 3.4, -1.0], look=[0, 0.8, GZ + 1.5])
    q.hx, q.hz = -2.2, GZ + 2.6
    q.words.append("لكن ريحًا تطير بالهدف، فتبدأ مطاردة مضحكة حتى يمسكه الصديق")
    return t + 7.6, "windy"


def ob_maze(q: Q, t):
    s, R = q.s, q.R
    c = R.choice(["#8d6e63", "#90a4ae", "#a5d6a7", "#f8bbd0"])
    blocks = [[x, 0, -2, c] for x in (-4, -3, -2, -1, 0, 1)] + [[x, 0, -5, c] for x in (-1, 0, 1, 2, 3, 4)]
    s.build(-1.0, 0.0, blocks)
    q.walk(t, t + 1.4, -1.0, -0.8)
    s.act(q.hero, t + 1.5, "think", 1.0)
    s.act(q.buddy, t + 1.8, "hop", 0.5)
    s.move(q.buddy, t + 2.4, t + 3.4, 2.6, -0.8, face=90)
    s.act(q.buddy, t + 3.5, "wave", 1.0)
    q.walk(t + 3.8, t + 5.0, 2.6, -1.2, face=90, buddy=False)
    s.move(q.hero, t + 5.0, t + 6.2, 2.6, -3.6, face=180)
    s.move(q.buddy, t + 5.2, t + 6.4, 3.6, -3.6, face=180)
    s.move(q.hero, t + 6.2, t + 7.4, -2.6, -3.6, face=-90)
    s.move(q.buddy, t + 6.4, t + 7.6, -1.4, -3.6, face=-90)
    s.move(q.hero, t + 7.4, t + 8.8, -1.6, -6.4, face=180)
    s.move(q.buddy, t + 7.6, t + 9.0, -0.2, -6.4, face=180)
    q.hx, q.hz, q.bx, q.bz = -1.6, -6.4, -0.2, -6.4
    s.shot(t, t + 3.8, **{"from": [0, 9, 4]}, to=[0, 9.5, 3.0], look=[0, 0, -3.2])
    s.shot(t + 3.8, t + 9.0, **{"from": [0, 10, 2]}, to=[0, 10, 1.5], look=[0, 0, -3.8])
    q.words.append(f"لكن متاهة صغيرة تعترض الطريق، ف{V(q.buddy, 'يجد')} {N(q.buddy)} الممر الصحيح")
    return t + 9.0, "maze"


OBSTACLES = {"river": ob_river, "wall": ob_wall, "tower": ob_tower, "bounce": ob_bounce, "sleepy": ob_sleepy, "windy": ob_windy,
             "maze": ob_maze}


# ------------------------------------------------------------------ endings
def en_share(q: Q, t):
    s = q.s
    s.turn(q.hero, t, 0)
    s.turn(q.buddy, t + 0.1, 0)
    s.act(q.hero, t + 0.4, "happy", 1.4)
    s.act(q.buddy, t + 0.6, "jump", 0.6)
    s.fx(t + 0.8, "hearts", (q.hx + q.bx) / 2, 2.2, (q.hz + q.bz) / 2)
    s.sfx(t + 0.8, "chime")
    s.act(q.hero, t + 2.2, "wave", 1.6)
    q.words.append(f"ثم {V2(q.hero, q.buddy, 'يتقاسمان')}ها بفرح")
    return t + 4.2, "share"


def en_dance(q: Q, t):
    s = q.s
    s.turn(q.hero, t, 0)
    s.turn(q.buddy, t + 0.1, 0)
    for i in range(3):
        s.act(q.hero, t + 0.4 + i * 1.0, "spin" if i % 2 == 0 else "jump", 0.8)
        s.act(q.buddy, t + 0.6 + i * 1.0, "jump" if i % 2 == 0 else "spin", 0.8)
    s.fx(t + 0.6, "confetti", q.hx, 3.0, q.hz)
    s.sfx(t + 0.6, "sparkle")
    q.words.append(f"ثم {V2(q.hero, q.buddy, 'يرقصان')} رقصة النصر")
    return t + 4.4, "dance"


def en_celebrate(q: Q, t):
    s = q.s
    s.turn(q.hero, t, 0)
    s.turn(q.buddy, t + 0.1, 0)
    s.act(q.hero, t + 0.3, "celebrate", 2.4)
    s.act(q.buddy, t + 0.4, "celebrate", 2.4)
    s.fx(t + 0.4, "confetti", q.hx, 3.0, q.hz)
    s.sfx(t + 0.4, "chime")
    q.words.append("ويحتفل الجميع")
    return t + 4.0, "celebrate"


def en_bubbles(q: Q, t):
    s = q.s
    s.turn(q.hero, t, 0)
    s.turn(q.buddy, t + 0.1, 0)
    s.fx(t + 0.3, "bubbles", q.hx + 0.8, 1.2, q.hz)
    s.fx(t + 1.3, "bubbles", q.hx - 0.6, 1.2, q.hz + 0.5)
    s.act(q.buddy, t + 0.6, "hop", 0.5)
    s.act(q.buddy, t + 1.4, "hop", 0.5)
    s.act(q.hero, t + 1.0, "happy", 2.0)
    s.sfx(t + 0.3, "sparkle")
    q.words.append("وتنتهي المغامرة بفقاعات ملونة")
    return t + 4.0, "bubbles"


def en_sunset_wave(q: Q, t):
    s = q.s
    s.turn(q.hero, t, 0)
    s.turn(q.buddy, t + 0.1, 0)
    s.act(q.hero, t + 0.5, "wave", 2.2)
    s.act(q.buddy, t + 0.7, "wave", 2.2)
    s.fx(t + 0.5, "sparkle", q.hx, 2.0, q.hz)
    s.sfx(t + 0.5, "chime")
    q.words.append("ويلوّح البطلان لنا مودّعَين")
    return t + 4.0, "wave"


ENDINGS = {"share": en_share, "dance": en_dance, "celebrate": en_celebrate, "bubbles": en_bubbles, "wave": en_sunset_wave}


# ------------------------------------------------------------------ composer
def compose(s: Story, R: random.Random, parts: dict | None = None) -> dict:
    parts = parts or {}
    hero = parts.get("hero") or R.choice(KIDS + BOTS)
    buddy = parts.get("buddy") or R.choice([c for c in KIDS + BOTS + PETS + JELLIES if c != hero])
    goal = parts.get("goal") or R.choice(list(GOALS))
    world = parts.get("world") or R.choice(WORLDS)
    time = "night" if world == "moon" else parts.get("time") or R.choice(["day", "day", "sunset", "night"])
    opening = parts.get("opening") or R.choice(list(OPENINGS))
    obstacle = parts.get("obstacle") or R.choice(list(OBSTACLES))
    ending = parts.get("ending") or R.choice(list(ENDINGS))
    q = Q(s, R, hero, buddy, goal)
    q.extra, q.goal_y, q.hero_y, q.drop, q.goal_moves = [], GOAL_Y.get(goal, 0.6), 0.0, False, False
    q.catch_who, q.catch_t = hero, None
    s.world(world, time, lamps=[[-5, -2], [5, -2]] if time == "night" else None)
    t = OPENINGS[opening](q, 0.0)
    # the goal waits where the obstacle leads (placed after the obstacle has set its height)
    t_ob_start = t
    t, ob_tag = OBSTACLES[obstacle](q, t)
    gx = 0.0
    gp = {"kind": goal, "pos": [gx, q.goal_y, GZ if obstacle != "bounce" else -6.4], "scale": 1.0,
          "color": R.choice(BRIGHT) if goal in ("gift", "balloon", "ball", "flag") else None}
    if obstacle == "tower":
        gp["pos"] = [0.0, 3.0 + 0.5, GZ]
    gp = {k: v for k, v in gp.items() if v is not None}
    if q.drop:
        gp["moves"] = [{"t": 2.0, "to": [gp["pos"][0], 9.0, gp["pos"][2]]}, {"t": 2.8, "to": list(gp["pos"])}]
        gp["appear"] = 1.9
        s.fx(2.8, "puff", gp["pos"][0], 0.4, gp["pos"][2])
        s.sfx(2.8, "pop")
        s.shot(1.9, t_ob_start, **{"from": [-1.6, 2.4, 6.0]}, to=[-1.2, 2.2, 5.2], look=[0, 2.0, GZ])
    elif opening in ("walk_in", "wake_up"):
        s.shot(2.6 if opening == "walk_in" else 2.9, t_ob_start + 0.6, **{"from": [-1.8, 2.6, 6.2]}, to=[-1.4, 2.4, 5.4],
               look=[0, 1.2, GZ])
    if q.goal_moves:  # the first key is where it rests until the wind takes it
        gp["moves"] = [{"t": q.goal_path[0][0] - 0.1, "to": list(gp["pos"])}] + [{"t": tt + 0.4, "to": [p[0], 1.2, p[1]]} for tt, p in q.goal_path]
    catch = q.catch_t if q.catch_t is not None else t - 0.2
    gp["carry"] = {"who": q.catch_who, "t0": catch, "off": [0, 2.6 if CAST[q.catch_who]["kind"] in ("kid", "robot") else 1.6, 0.4]}
    if goal == "balloon":
        gp["carry"]["off"] = [0.4, 2.8, 0]
    s.spec["props"].append(gp)
    s.fx(catch, "sparkle", q.hx, 2.2 + q.hero_y, q.hz)
    s.sfx(catch, "chime")
    t_end, en_tag = ENDINGS[ending](q, t + 0.2)
    if t_end < 15.6:  # Shorts floor is 15 s: hold the happy ending a little longer rather than cut it
        s.act(hero, t_end - 0.4, "happy", 15.6 - t_end + 0.4)
        s.act(buddy, t_end, "hop", 0.5)
        t_end = 15.6
    sweep(s, t, t_end, look=(q.hx + 0.6, 1.4 + q.hero_y * 0.5, q.hz), r=6.8, y=2.8 + q.hero_y * 0.6, a0=0.45, a1=-0.35)
    s.spec["shots"].sort(key=lambda x: x["t0"])
    dur = round(t_end, 1)
    ga = GOALS[goal]
    title = R.choice([f"{N(hero)} {V(hero, 'يبحث')} عن {ga}", f"{ga} في {WORLD_AR[world]}", f"مغامرة {N(hero)} و{N(buddy)}",
                      f"{N(hero)} و{N(buddy)} {V2(hero, buddy, 'يصلان')} إلى {ga}"])
    desc = "، ".join(q.words) + "."
    tags = ["مغامرة", "تعاون", "قصص أطفال", WORLD_AR[world], ga.replace("ال", "", 1)]
    cast = [hero, buddy] + q.extra
    spec = s.done(dur, title, desc, tags, cast, [goal, opening, obstacle, ending])
    spec["parts"] = {"hero": hero, "buddy": buddy, "goal": goal, "world": world, "time": time, "opening": opening,
                     "obstacle": obstacle, "ending": ending}
    return spec
