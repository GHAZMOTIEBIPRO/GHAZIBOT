"""عالم لولو وسلطان — the 25 episodes, written in the staging language of lsdsl.py.

Every episode: an honest hook in the first 2 s, a clear goal, a try that does not work, a fix found together,
and a calm natural ending. No speech (audio mode B: original procedural music + soft effects).
"""
from __future__ import annotations

import math

from lsdsl import Ep

TAGS = ["لولو وسلطان", "كرتون أطفال", "رسوم متحركة", "قصص أطفال", "تعليم الأطفال"]
TAGS_EN = ["lulu and sultan", "kids cartoon", "3d animation for kids", "no talking", "shorts"]


def fa(frm, to) -> float:
    """Facing angle (degrees) from point frm to point to, in the renderer's convention (0 = towards +z)."""
    return round(math.degrees(math.atan2(to[0] - frm[0], to[1] - frm[1])), 1)


def meta(e: Ep, *, title, title_en, desc, desc_en, tags, tags_en, lead, culture, premise, hook, goal, obstacle,
         attempt, resolution, thumb_t, hashtags):
    e.meta(title=title, title_en=title_en, description=desc, description_en=desc_en, tags=TAGS + tags,
           tags_en=TAGS_EN + tags_en, lead=lead, cultural_reference=culture, premise=premise, hook=hook, goal=goal,
           obstacle=obstacle, attempt=attempt, resolution=resolution, thumb_t=thumb_t, hashtags=hashtags,
           audio_mode="B", voice=False)


# ------------------------------------------------------------------ LS01
def ls01():
    e = Ep("LS01", age="5-8", dur=26, env="courtyard", time="day", seed=3)
    e.kid("lulu", "kaftan", (-1.0, -0.45), face=120)
    e.kid("sultan", "thobe", (2.8, 1.4), face=-90)
    sadu = e.prop("sadu", (0, -1.4), n=6, pre=3, fill=[])
    e.prop("table", (1.45, 0.15), w=1.1, d=0.6, h=0.55, color="#c58b5a")
    red = e.prop("shape", (1.05, 0.62, 0.12), shape="dia", size=0.12, color="#b3261e")
    gold = e.prop("shape", (1.25, 0.62, 0.12), shape="tri", size=0.12, color="#e8a33d")
    blue = e.prop("shape", (1.45, 0.62, 0.12), shape="dia", size=0.12, color="#2a6f97")
    circ = e.prop("shape", (1.2, 0.62, 0.32), shape="circ", size=0.11, color="#4caf7a")
    e.sparkle(0.25, (0.6, 0.75, -1.3), dur=1.6, n=10)
    e.act("lulu", 0.3, "surprised", 1.2, look=[0.6, 1.15, -1.4])
    e.caption(0.3, 2.6, "لولو وألوان السدو")
    e.sfx(0.3, "sparkle")
    e.go("sultan", 1.4, (0.6, 0.45), face=-60)
    e.go("lulu", 2.0, (-0.45, 0.25), face=60)
    e.act("lulu", 3.4, "point", 1.4, look=[0.6, 1.15, -1.4], expr="happy")
    e.act("sultan", 3.6, "look", 1.2, look=[0.6, 1.15, -1.4])
    e.act("sultan", 4.8, "nod", 0.8)
    # Sultan offers the wrong piece: a circle has no place in this pattern
    t = e.fetch("sultan", 5.6, circ, (0.72, 0.3, 90), (0.25, 0.3, -60), (-0.1, 0.62, 0.35), pose="give")
    e.act("lulu", t - 0.2, "think", 1.4, look=[-0.1, 0.62, 0.3])
    e.act("lulu", t + 1.3, "shake", 1.1, expr="happy")
    e.act("lulu", t + 2.5, "point", 1.2, look=[0.2, 1.15, -1.4], side=0.3, expr="happy")
    e.act("sultan", t + 2.6, "laugh", 1.2)
    e.sfx(t + 2.6, "giggle_tune")
    circ["moves"].append({"t0": round(t + 3.0, 3), "t": round(t + 3.5, 3), "to": [-0.2, 0.02, 0.75]})
    # the right pieces, one by one: the shape and colour must match the empty outline (kids stand beside the slot)
    t1 = e.fetch("lulu", 11.4, red, (0.7, 0.12, 90), (-0.3, -0.95, 90), (0.2, 1.15, -1.37), pose="pointUp")
    t2 = e.fetch("sultan", 12.6, gold, (0.72, 0.6, 120), (1.15, -0.95, -90), (0.6, 1.15, -1.37), pose="pointUp")
    e.go("sultan", t2 + 0.2, (1.5, -0.5), face=-60)
    e.go("lulu", t1 + 0.1, (-0.2, -0.3), face=60)
    t3 = e.fetch("lulu", max(t1 + 1.6, t2 + 0.3), blue, (0.72, 0.15, 90), (0.45, -0.95, 90), (1.0, 1.15, -1.37), pose="pointUp")
    for p, tt in ((red, t1), (gold, t2), (blue, t3)):
        sadu["fill"].append(round(tt - 0.05, 3))
        p["hide"] = round(tt, 3)
        e.sfx(tt - 0.05, "pop")
    sadu["fill"].sort()
    fin = t3
    e.act("sultan", fin - 1.6, "clap", 1.4)
    e.sparkle(fin, (0.3, 0.9, -1.25), dur=1.8, n=18)
    e.sfx(fin, "tada")
    e.go("sultan", fin + 0.1, (0.95, -0.45), face=-60)
    e.turn("lulu", fin + 0.2, 60)
    e.act("lulu", fin + 0.8, "highfive", 0.9)
    e.act("sultan", fin + 0.8, "highfive", 0.9)
    e.act("lulu", fin + 1.9, "celebrate", 1.8)
    e.act("sultan", fin + 2.0, "cheer", 1.6)
    e.act("lulu", fin + 3.9, "proud", 1.6, look=[0.3, 1.15, -1.4])
    e.act("sultan", fin + 3.9, "proud", 1.6, look=[0.3, 1.15, -1.4])
    e.s["duration"] = round(fin + 5.8, 1)
    e.music(bpm=96, root=62, seed=11, lead="pluck", scale="penta")
    e.shot(0, 2.0, "at", look=[-0.7, 0.9, -0.9], dist=3.8, h=1.15, side=0.1)
    e.shot(2.0, 5.5, "two", ["lulu", "sultan"])
    e.shot(5.5, 7.4, "at", look=[0.9, 0.72, 0.25], dist=3.1, h=1.05, side=0.55)
    e.shot(7.4, 11.4, "two", ["lulu", "sultan"])
    e.shot(11.4, t1 - 1.0, "at", look=[0.3, 0.75, -0.5], dist=3.4, h=1.1, side=0.3)
    e.shot(t1 - 1.0, t1 + 0.9, "at", look=[0.1, 0.95, -1.3], dist=3.3, h=1.6, side=0.7)
    e.shot(t1 + 0.9, t3 - 1.1, "at", look=[0.45, 0.85, -0.9], dist=3.3, h=1.1, side=0.75)
    e.shot(t3 - 1.1, fin + 0.6, "at", look=[0.75, 0.95, -1.3], dist=3.3, h=1.6, side=-0.6)
    e.shot(fin + 0.6, fin + 3.6, "two", ["lulu", "sultan"])
    e.shot(fin + 3.6, fin + 5.8, "at", look=[0.2, 0.95, -1.0], dist=3.7, h=1.15, side=0.4)
    meta(e, title="لولو وألوان السدو | ألغاز الأشكال والألوان", title_en="Lulu's Sadu Colors | Shapes & Colors Puzzle",
         desc="لوحة مستوحاة من نقش السدو ينقصها ثلاث قطع. لولو تلاحظ أن لكل فراغ شكلًا ولونًا، وسلطان يجرّب قطعة دائرية لا تناسب! "
              "معًا يطابقان الشكل واللون حتى تكتمل اللوحة. قصة بلا كلام لتعلّم مطابقة الأشكال والألوان.",
         desc_en="A Sadu-inspired weaving is missing three pieces. Lulu notices each gap has its own shape and colour; Sultan "
                 "tries a circle that doesn't fit! Together they match shape and colour until the pattern is complete.",
         tags=["السدو", "أشكال وألوان", "مطابقة"], tags_en=["shapes and colors", "sadu pattern", "matching game"],
         lead="lulu", culture="Sadu-inspired weaving pattern (original geometric design, Najdi courtyard)",
         premise="a woven panel is missing pieces", hook="sparkles reveal three empty outlines",
         goal="complete the pattern", obstacle="a circle doesn't match any outline", attempt="compare shape and colour",
         resolution="the right pieces complete the Sadu panel", thumb_t=22.8,
         hashtags=["#لولو_وسلطان", "#كرتون_اطفال", "#السدو", "#KidsCartoon"])
    return e.done()


# ------------------------------------------------------------------ LS05
def ls05():
    e = Ep("LS05", age="9-10", dur=34, env="courtyard", time="golden", seed=8)
    Z = 0.5  # bridge line (in front); kids work behind it facing the camera
    e.kid("sultan", "explore", (-0.55, -0.45), face=10)
    e.kid("lulu", "explore", (0.6, -0.45), face=-10)
    br = e.prop("bridge", (0, Z), supports=[])
    car = e.prop("car", (-1.4, 0.62, Z), color="#e85d75", rot=90)
    blocks = [e.prop("block", (x, -1.15), w=0.16, h=0.62, d=0.5, color="#2f9e8f", rot=0) for x in (1.15, 1.45)]
    b1, b2 = blocks
    e.sfx(0.3, "roll")
    e.sfx(1.3, "slide_down")
    e.act("sultan", 1.3, "surprised", 1.2, look=[0, 0.5, Z])
    e.act("lulu", 1.5, "worried", 1.4, look=[0, 0.5, Z])
    e.caption(0.3, 2.8, "جسر الدرعية")
    e.act("sultan", 3.2, "think", 1.6, look=[0, 0.4, Z])
    e.act("lulu", 4.2, "point", 1.4, look=[0, 0.2, Z], expr="curious")
    e.act("sultan", 5.8, "nod", 0.8)
    # try 1: one support in the middle: better, but the deck still bends
    t1 = e.fetch("sultan", 6.6, b1, (1.15, -0.8, 170), (0.0, -0.15, 0), (0, 0.0, Z), pose="place")
    e.act("sultan", t1 + 0.1, "look", 1.0, look=[0, 0.5, Z])
    e.sfx(t1 + 0.7, "boing")
    e.act("sultan", t1 + 1.2, "shrug", 1.3)
    e.act("lulu", t1 + 1.5, "think", 1.8, look=[0, 0.4, Z])
    e.sfx(t1 + 1.5, "tick")
    # try 2: two supports spread under the thirds of the deck share the weight
    t2 = t1 + 3.4
    e.act("lulu", t2, "point", 1.2, look=[-0.65, 0.2, Z], expr="determined")
    ta = e.fetch("lulu", t2 + 1.0, b1, (0.25, -0.15, 0), (-0.65, -0.15, 0), (-0.65, 0.0, Z), pose="place")
    tb = e.fetch("sultan", t2 + 0.6, b2, (1.45, -0.8, 170), (0.65, -0.15, 0), (0.65, 0.0, Z), pose="place")
    t3 = max(ta, tb)
    e.sfx(t3, "slide_up")
    e.act("lulu", t3 + 0.3, "surprised", 1.0, look=[0, 0.6, Z])
    # the test drive: Lulu pushes from the left bank
    tp = e.go("lulu", t3 + 0.8, (-1.4, -0.2), face=20)
    e.act("lulu", tp + 0.1, "push", 0.8)
    e.go("sultan", t3 + 0.9, (0.9, -0.4), face=-20)
    td = tp + 0.4
    e.sfx(td, "roll")
    e.act("sultan", td + 0.2, "look", 2.0, look=[1.4, 0.6, Z])
    tf = td + 1.8
    e.sfx(tf, "tada")
    e.sparkle(tf, (1.4, 0.75, Z), n=14)
    e.act("sultan", tf + 0.2, "cheer", 1.8)
    e.act("lulu", tf + 0.4, "celebrate", 1.8)
    e.go("lulu", tf + 2.1, (-0.1, -0.5), face=-60)
    e.go("sultan", tf + 2.2, (0.5, -0.5), face=60)
    th = tf + 3.4
    e.act("sultan", th, "highfive", 0.9)
    e.act("lulu", th, "highfive", 0.9)
    e.act("sultan", th + 1.2, "proud", 2.2, look=[0, 0.6, Z])
    e.act("lulu", th + 1.2, "proud", 2.2, look=[0, 0.6, Z])
    end = th + 4.0
    br["sag"] = [[0, 0], [0.7, 0], [1.4, 1], [t1 - 0.1, 1], [t1 + 0.5, 0.5], [t3 - 0.1, 0.5], [t3 + 0.5, 0]]
    car["moves"] = [{"t0": 0.2, "t": 1.4, "to": [0, 0.4, Z]}, {"t0": t1 - 0.1, "t": t1 + 0.5, "to": [0, 0.53, Z]},
                    {"t0": t3 - 0.1, "t": t3 + 0.5, "to": [0, 0.66, Z]}, {"t0": td, "t": tf, "to": [1.4, 0.62, Z]}]
    car["wobble"] = [1.4, t1 + 0.6]
    e.music(bpm=100, root=57, seed=23, lead="mallet", scale="mixo")
    e.shot(0, 2.6, "at", look=[0, 0.55, Z], dist=2.6, h=1.0, side=0.25)
    e.shot(2.6, 6.6, "at", look=[0, 0.7, 0], dist=3.8, h=1.15, side=-0.2)
    e.shot(6.6, t1 - 0.6, "at", look=[0.6, 0.8, -0.5], dist=4.0, h=1.25, side=0.0)
    e.shot(t1 - 0.6, t1 + 1.3, "at", look=[0, 0.72, Z], dist=2.7, h=1.05, side=-0.3)
    e.shot(t1 + 1.3, t2 + 0.8, "close", "lulu")
    e.shot(t2 + 0.8, t3 - 0.6, "at", look=[0, 0.6, 0], dist=3.9, h=1.2, side=0.3)
    e.shot(t3 - 0.6, td, "at", look=[0, 0.55, Z], dist=2.2, h=0.95, side=0.2)
    e.shot(td, tf + 2.0, "at", look=[0.3, 0.55, Z], dist=3.3, h=1.0, side=-0.2)
    e.shot(tf + 2.0, end, "at", look=[0.2, 0.78, -0.3], dist=3.6, h=1.2, side=0.1)
    e.s["duration"] = round(end, 2)
    meta(e, title="جسر الدرعية | لغز هندسي للأطفال", title_en="The Diriyah Bridge Puzzle | Kids Engineering",
         desc="سيارة لعبة تعبر نموذج جسر فينحني! سلطان يضع دعامة واحدة في المنتصف فيتحسن قليلًا فقط، ولولو تقترح توزيع "
              "دعامتين تحت أثلاث الجسر ليتقاسما الحمل. اختبار جديد… وتعبر السيارة بثبات. فكرة هندسية بسيطة بلا كلام.",
         desc_en="A toy car makes a model bridge sag! One support in the middle helps a little; Lulu suggests spreading two "
                 "supports so they share the load. Test drive… and the car crosses steadily. A simple engineering idea, no words.",
         tags=["الدرعية", "هندسة للأطفال", "تجارب علمية"], tags_en=["kids engineering", "bridge building", "stem for kids"],
         lead="sultan", culture="Diriyah-inspired mud-brick courtyard (generic Najdi architecture, no specific landmark)",
         premise="a model bridge sags under a toy car", hook="the car rolls on and the deck bends", goal="make the bridge hold",
         obstacle="one middle support is not enough", attempt="two supports spread under the deck",
         resolution="load shared, the car crosses safely", thumb_t=round(tf + 0.5, 2),
         hashtags=["#لولو_وسلطان", "#هندسة_للأطفال", "#STEM", "#KidsCartoon"])
    return e.done()


# ------------------------------------------------------------------ LS13
def ls13():
    e = Ep("LS13", age="5-8", dur=24, env="playroom", time="day", seed=5)
    e.kid("sultan", "play", (-0.62, 0.15), face=35)
    e.kid("lulu", "daily", (0.62, 0.15), face=-35)
    e.creature("w", "robot", (0, -0.45), face=0, offUntil=0.6)
    e.sfx(0.6, "chime")
    e.act("w", 0.8, "wave", 1.0)
    e.caption(0.3, 2.6, "ضحكة الروبوت")
    e.act("w", 1.9, "wrongmove", 1.6, beats=3)
    e.sfx(2.0, "boing")
    e.act("sultan", 2.3, "laugh", 1.3)
    e.act("lulu", 2.4, "laugh", 1.3)
    e.sfx(2.5, "giggle_tune")
    # move 1: Sultan's arm wave
    e.act("sultan", 4.0, "dance", 2.0, beats=4)
    e.look("w", 4.0, 6.2, "sultan")
    e.act("w", 6.3, "wrongmove", 1.6, beats=3)
    e.sfx(6.4, "boing")
    e.act("lulu", 6.6, "laugh", 1.2)
    e.act("sultan", 8.0, "nod", 0.7)
    e.act("sultan", 8.8, "dance", 2.0, beats=2)
    e.act("w", 11.0, "dance", 2.0, beats=2)
    e.sfx(11.0, "chime")
    e.act("sultan", 11.3, "clap", 1.4)
    # move 2: Lulu's spin
    e.act("lulu", 13.2, "spin", 1.2)
    e.sfx(13.3, "whoosh")
    e.look("w", 13.0, 14.6, "lulu")
    e.act("w", 14.8, "spin", 1.4)
    e.sfx(14.9, "whoosh")
    e.act("lulu", 16.3, "jump", 0.9)
    # together: the robot's own short dance, made from both moves
    e.sfx(17.4, "bell")
    for who, d in (("sultan", 0.0), ("lulu", 0.1), ("w", 0.05)):
        e.act(who, 17.4 + d, "dance", 2.2, beats=4)
        e.act(who, 19.7 + d, "spin", 1.1)
    e.act("sultan", 21.2, "celebrate", 1.6)
    e.act("lulu", 21.2, "cheer", 1.6)
    e.act("w", 21.2, "wave", 1.6)
    e.sparkle(21.0, (0, 0.7, -0.3), n=16)
    e.music(bpm=112, root=60, seed=5, lead="mallet", scale="major6")
    e.shot(0, 2.0, "at", look=[0, 0.55, -0.45], dist=1.7, h=0.85, side=0.1)
    e.shot(2.0, 4.0, "at", look=[0, 0.7, -0.1], dist=4.1, h=1.1, side=0.1)
    e.shot(4.0, 6.2, "med", "sultan")
    e.shot(6.2, 8.0, "at", look=[0, 0.55, -0.45], dist=1.9, h=0.85, side=-0.2)
    e.shot(8.0, 13.0, "at", look=[-0.3, 0.68, -0.15], dist=2.9, h=1.0, side=-0.15)
    e.shot(13.0, 14.7, "med", "lulu")
    e.shot(14.7, 17.2, "at", look=[0, 0.55, -0.45], dist=1.9, h=0.85, side=0.2)
    e.shot(17.2, 21.0, "at", look=[0, 0.72, -0.1], dist=4.2, h=1.15, side=0.15)
    e.shot(21.0, 24, "at", look=[0, 0.75, 0], dist=3.9, h=1.05, side=-0.1)
    meta(e, title="ضحكة الروبوت | رقصة وميض المضحكة", title_en="The Robot's Funny Dance | Wameed Learns to Dance",
         desc="الروبوت وميض يحاول تقليد الرقص… فيخرج بحركة مضحكة! سلطان يعلّمه حركة اليدين، ولولو تعلّمه اللفّة، "
              "وبالصبر والتكرار يصنع الثلاثة رقصة قصيرة معًا. كرتون بلا كلام عن التعلّم خطوة بخطوة.",
         desc_en="Wameed the robot tries to copy a dance… and does a silly move! Sultan teaches the arm wave, Lulu teaches the "
                 "spin, and with patience the three make a short dance together. A no-talking cartoon about learning step by step.",
         tags=["روبوت", "رقص أطفال", "تعلم"], tags_en=["robot dance", "funny robot", "learning together"],
         lead="sultan", culture="modern Saudi family playroom; original helper robot Wameed",
         premise="a toy robot copies dance moves wrongly", hook="the robot wakes up and does a silly wobble",
         goal="teach the robot two real moves", obstacle="it copies the first move wrong",
         attempt="show the move again, slower", resolution="a short dance made from both moves", thumb_t=18.5,
         hashtags=["#لولو_وسلطان", "#روبوت", "#رقص_اطفال", "#KidsCartoon"])
    return e.done()


EPISODES = {"LS01": ls01, "LS05": ls05, "LS13": ls13}
from episodes2 import EP2  # noqa: E402, I001
EPISODES.update(EP2)
from episodes3 import EP3  # noqa: E402, I001
EPISODES.update(EP3)
