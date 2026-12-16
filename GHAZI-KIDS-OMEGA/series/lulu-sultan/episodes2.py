"""عالم لولو وسلطان — episodes LS02–LS12 (same staging rules as episodes.py: the work object sits in front of the
kids, the kids face the camera, the camera stays in front of everyone)."""
from __future__ import annotations

from lsdsl import Ep

TAGS_X = ["#لولو_وسلطان", "#كرتون_اطفال", "#KidsCartoon"]


def at(e: Ep, t0, t1, x, y, z, dist=3.6, h=1.12, side=0.1):
    e.shot(t0, t1, "at", look=[x, y, z], dist=dist, h=h, side=side)


def finale(e: Ep, t, a="sultan", b="lulu", look=None, five=True):
    """High five (kids must already face each other), cheer, then a calm proud look. Returns the end time."""
    if five:
        e.act(a, t, "highfive", 0.9)
        e.act(b, t, "highfive", 0.9)
        t += 1.1
    e.act(a, t, "cheer", 1.6)
    e.act(b, t + 0.1, "celebrate", 1.6)
    e.act(a, t + 1.9, "proud", 1.8, look=look)
    e.act(b, t + 1.9, "proud", 1.8, look=look)
    return t + 3.9


def mv(p, t0, t, to, **kw):
    p.setdefault("moves", []).append({"t0": round(t0, 3), "t": round(t, 3), "to": list(to), **kw})


def fa(frm, to) -> float:
    import math
    return round(math.degrees(math.atan2(to[0] - frm[0], to[1] - frm[1])), 1)


def meta(e, **kw):
    from episodes import meta as m
    m(e, **kw)


# ------------------------------------------------------------------ LS02
def ls02():
    e = Ep("LS02", age="5-8", dur=25, env="desert", time="golden", seed=21)
    e.kid("sultan", "thobe_plain", (-0.9, 0.1), face=50)
    e.kid("lulu", "daily", (-3.2, 0.3), face=90)
    e.creature("c", "camel", (2.6, -0.5), face=-60, scale=0.62)
    ball = e.prop("ball", (-0.6, 0.35), r=0.18)
    far, near_s, near_l = (1.3, 0.05), (0.55, 0.2), (-0.15, 0.35)
    e.caption(0.3, 2.6, "سلطان والجمل الصغير")
    e.act("sultan", 0.45, "push", 0.7)
    mv(ball, 0.85, 2.6, far)
    e.sfx(0.85, "roll")
    e.act("sultan", 2.1, "surprised", 1.2, look=[1.3, 0.3, 0.05])
    e.go("c", 2.3, (1.95, -0.15), face=fa((1.95, -0.15), far))
    t = e.go("sultan", 3.4, (0.2, 0.05), face=65)
    e.act("sultan", t + 0.1, "think", 1.2, look=[1.9, 0.9, -0.1])
    e.act("sultan", t + 1.4, "wave", 1.0, expr="happy")
    tn = t + 2.6  # the calf nudges the ball back to him
    e.go("c", tn - 0.6, (1.75, -0.05), face=-80, dur=0.6)
    mv(ball, tn, tn + 1.3, near_s)
    e.sfx(tn, "boing")
    e.act("sultan", tn + 1.2, "laugh", 1.3)
    e.sfx(tn + 1.3, "giggle_tune")
    t2 = tn + 2.8  # Sultan rolls it back: a game
    e.act("sultan", t2, "push", 0.7)
    mv(ball, t2 + 0.3, t2 + 1.5, far)
    e.sfx(t2 + 0.3, "roll")
    mv(ball, t2 + 2.0, t2 + 3.2, near_s)
    e.sfx(t2 + 2.0, "boing")
    e.act("sultan", t2 + 3.2, "clap", 1.2)
    tl = e.go("lulu", t2 + 0.6, (-0.45, 0.2), face=65)
    e.act("lulu", tl + 0.1, "surprised", 1.0, look=[1.75, 0.9, -0.05])
    t3 = max(tl + 1.3, t2 + 4.5)  # three friends pass the ball
    e.act("sultan", t3, "push", 0.7)
    mv(ball, t3 + 0.3, t3 + 1.2, near_l)
    e.sfx(t3 + 0.3, "roll")
    e.act("lulu", t3 + 1.4, "push", 0.7)
    mv(ball, t3 + 1.7, t3 + 2.9, far)
    e.sfx(t3 + 1.7, "roll")
    mv(ball, t3 + 3.4, t3 + 4.6, (0.35, 0.4))
    e.sfx(t3 + 3.4, "boing")
    e.act("lulu", t3 + 4.3, "laugh", 1.2)
    tf = t3 + 5.0
    e.turn("sultan", tf, -77)
    e.turn("lulu", tf, 103)
    end = finale(e, tf + 0.5, look=[1.75, 0.9, -0.05])
    e.sfx(tf + 0.6, "tada")
    e.sparkle(tf + 0.6, (-0.1, 0.8, 0.15), n=12)
    e.s["duration"] = round(end, 2)
    e.music(bpm=92, root=57, seed=21, lead="pluck", scale="minor_penta")
    at(e, 0, 2.6, 0.3, 0.55, 0.15, dist=4.0, h=1.1, side=-0.2)
    at(e, 2.6, t, 1.0, 0.8, 0.0, dist=3.9, h=1.2, side=0.1)
    e.shot(t, tn, "close", "sultan")
    at(e, tn, t2, 1.2, 0.6, 0.0, dist=2.8, h=1.0, side=0.1)
    at(e, t2, t3, 0.6, 0.8, 0.0, dist=4.3, h=1.2, side=-0.2)
    at(e, t3, tf, 0.5, 0.75, 0.1, dist=4.0, h=1.15, side=0.1)
    at(e, tf, end, 0.1, 0.85, 0.1, dist=3.3, h=1.1, side=0.1)
    meta(e, title="سلطان والجمل الصغير | لعبة الكرة في الصحراء", title_en="Sultan and the Little Camel | A Desert Ball Game",
         desc="كرة سلطان تتدحرج بعيدًا نحو جمل صغير! بدل أن يخاف، يلوّح له بهدوء… فيعيد الجمل الكرة بأنفه، ويبدأ اللعب. "
              "وتنضم لولو ليتشارك الثلاثة اللعب بلطف. قصة بلا كلام عن الصداقة واللطف مع الحيوانات.",
         desc_en="Sultan's ball rolls away towards a little camel! He waves gently… the calf nudges it back and a game "
                 "begins. Lulu joins and the three share the play. A wordless story about kindness to animals.",
         tags=["جمل", "الصحراء", "صداقة"], tags_en=["camel", "desert", "kindness to animals"],
         lead="sultan", culture="Arabian desert dunes at golden hour; a young camel",
         premise="a ball rolls away to a little camel", hook="the ball rolls off across the sand", goal="get the ball back",
         obstacle="the camel is next to the ball", attempt="a calm wave instead of grabbing",
         resolution="the calf nudges it back and they share the game", thumb_t=round(tn + 1.6, 2),
         hashtags=TAGS_X + ["#جمل"])
    return e.done()


# ------------------------------------------------------------------ LS03
def ls03():
    e = Ep("LS03", age="5-8", dur=27, env="garden", time="golden", seed=31)
    e.kid("lulu", "kaftan", (-0.5, -0.35), face=8)
    e.kid("sultan", "play", (0.5, -0.35), face=-8)
    e.prop("mat", (0, 0.35), w=1.9, d=0.9, color="#e9d8b4")
    A, B = (-0.45, 0.4), (0.45, 0.4)
    fa_, fb = [[0, 8]], [[0, 2]]
    e.prop("basket", A, max=10, fill=fa_)
    e.prop("basket", B, max=10, fill=fb, color="#d8b07a")
    na, nb = [8], [2]

    def hop(src, dst, t, who, add_to):
        d = e.prop("date", [src[0], 0.3, src[1]], appear=round(t + 0.25, 3), hide=round(t + 1.0, 3))
        mv(d, t + 0.35, t + 0.95, (dst[0], 0.34, dst[1]), arc=0.3)
        e.act(who, t, "pick", 0.6)
        e.act(who, t + 0.55, "give", 0.6)
        e.sfx(t + 0.95, "pop")
        if add_to == "B":
            na[0] -= 1
            nb[0] += 1
        else:
            na[0] += 1
            nb[0] -= 1
        fa_.extend([[round(t + 0.24, 3), fa_[-1][1]], [round(t + 0.26, 3), na[0]]])
        fb.extend([[round(t + 0.94, 3), fb[-1][1]], [round(t + 0.96, 3), nb[0]]])

    e.caption(0.3, 2.6, "لغز سلة التمر")
    e.act("sultan", 0.6, "sad", 1.6, look=[0.45, 0.2, 0.4])
    e.act("lulu", 2.2, "think", 1.4, look=[0, 0.2, 0.4])
    for i in range(4):
        e.act("lulu", 3.7 + i * 0.45, "tap", 0.4, look=[-0.45, 0.2, 0.4])
        e.sfx(3.75 + i * 0.45, "tick")
    e.caption(3.8, 6.8, "٢   |   ٨", y=0.46, size=0.09)
    e.act("lulu", 5.6, "nod", 0.8, expr="happy")
    for i, t in enumerate((6.6, 7.6, 8.6, 9.6)):  # Lulu shares… one too many
        hop(A, B, t, "lulu", "B")
    e.act("sultan", 7.8, "clap", 1.4)
    e.act("sultan", 10.9, "think", 1.4, look=[0, 0.2, 0.4])
    e.caption(10.9, 13.7, "٦   |   ٤", y=0.46, size=0.09)
    e.act("lulu", 11.3, "surprised", 1.0)
    e.act("sultan", 12.4, "laugh", 1.2)
    e.sfx(12.5, "giggle_tune")
    hop(B, A, 13.8, "sultan", "A")
    e.caption(14.9, 19.0, "٥   =   ٥", y=0.46, size=0.09)
    e.sfx(14.9, "tada")
    e.sparkle(14.9, (0, 0.5, 0.45), n=14)
    e.act("lulu", 15.0, "clap", 1.4)
    e.act("sultan", 15.1, "cheer", 1.4)
    e.go("lulu", 16.6, (-0.33, -0.3), face=80)
    e.go("sultan", 16.6, (0.33, -0.3), face=-80)
    end = finale(e, 17.4, a="sultan", b="lulu", look=[0, 0.3, 0.4])
    e.s["duration"] = round(end, 2)
    e.music(bpm=104, root=62, seed=31, lead="mallet", scale="major6")
    at(e, 0, 2.2, 0, 0.2, 0.4, dist=1.9, h=1.75, side=0.1)
    at(e, 2.2, 6.4, 0, 0.75, -0.05, dist=3.5, h=1.1, side=-0.1)
    at(e, 6.4, 10.7, 0, 0.35, 0.3, dist=2.5, h=1.75, side=0.15)
    at(e, 10.7, 12.3, 0, 0.5, 0.2, dist=2.7, h=1.6, side=0.25)
    at(e, 12.3, 16.4, 0, 0.35, 0.3, dist=2.6, h=1.75, side=-0.15)
    at(e, 16.4, end, 0, 0.8, -0.1, dist=3.4, h=1.1, side=0.1)
    meta(e, title="لغز سلة التمر | نتقاسم بالتساوي", title_en="The Date Basket Puzzle | Sharing Equally",
         desc="في سلة لولو ثماني تمرات وفي سلة سلطان تمرتان فقط. تعدّ لولو وتعطي… لكنها تعطي واحدة زيادة! "
              "٤ و٦ ليستا متساويتين، فيعيد سلطان تمرة واحدة لتصبح ٥ و٥. قصة بلا كلام عن العدّ والمشاركة بالعدل.",
         desc_en="Lulu's basket has eight dates, Sultan's only two. Lulu counts and shares… one too many! 4 and 6 are not "
                 "equal, so Sultan gives one back: 5 and 5. A wordless story about counting and fair sharing.",
         tags=["تمر", "العد", "المشاركة"], tags_en=["counting for kids", "sharing", "dates"],
         lead="lulu", culture="Dates in woven palm-leaf baskets, a family garden picnic",
         premise="two baskets with unequal dates", hook="Sultan's nearly empty basket", goal="share equally",
         obstacle="one date too many makes 4 and 6", attempt="count, then give one back",
         resolution="5 and 5: fair for both", thumb_t=15.4, hashtags=TAGS_X + ["#تمر"])
    return e.done()


# ------------------------------------------------------------------ LS04
def ls04():
    e = Ep("LS04", age="5-8", dur=27, env="playroom", time="day", seed=41)
    Z = 0.45
    e.kid("sultan", "play", (-0.9, -0.35), face=10)
    e.kid("lulu", "daily", (0.75, -0.4), face=-10)
    trk = e.prop("track", (0, 0), pieces=[[-1.7, Z, -0.85, Z, -1], [-0.85, Z, 0, Z, 99], [0, Z, 0.85, Z, -1],
                                         [0.85, Z, 1.7, Z, 99]])
    e.prop("cardbox", (2.1, Z), w=0.5, h=0.55, d=0.6)
    e.prop("flag", (2.1, 0.55, Z + 0.1), color="#2f9e8f", scale=0.45)
    p1 = e.prop("block", (-1.55, -1.15), w=0.85, h=0.06, d=0.5, color="#d9a066")
    p2 = e.prop("block", (1.6, -1.1), w=0.85, h=0.06, d=0.5, color="#d9a066")
    L, s0 = 3.67, 0.62 / 3.67
    e.caption(0.3, 2.6, "قطار الرياض")
    e.sfx(0.4, "whistle_go")
    e.sfx(0.8, "chug")
    e.sfx(1.7, "chug")
    e.sfx(2.6, "slide_down")
    e.act("sultan", 2.8, "surprised", 1.1, look=[-0.45, 0.1, Z])
    e.act("lulu", 3.2, "point", 1.2, look=[-0.45, 0.1, Z])
    e.act("sultan", 4.4, "think", 1.2, look=[-0.45, 0.1, Z])
    e.act("sultan", 5.7, "point", 0.9, look=[-1.55, 0.2, -1.15], expr="happy")
    g1 = e.fetch("sultan", 6.5, p1, (-1.55, -0.85, 180), (-0.42, -0.05, 0), (-0.42, 0.0, Z))
    p1["hide"] = round(g1 - 0.35, 3)
    trk["pieces"][1][4] = round(g1 - 0.45, 3)
    e.sfx(g1 - 0.4, "clack")
    e.act("sultan", g1 + 0.05, "clap", 1.0)
    e.sfx(g1 + 0.4, "chug")
    e.sfx(g1 + 2.4, "slide_down")
    e.act("lulu", g1 + 2.6, "think", 1.1, look=[1.27, 0.1, Z])
    g2 = e.fetch("lulu", g1 + 3.6, p2, (1.6, -0.8, 180), (1.27, -0.05, 0), (1.27, 0.0, Z))
    p2["hide"] = round(g2 - 0.35, 3)
    trk["pieces"][3][4] = round(g2 - 0.45, 3)
    e.sfx(g2 - 0.4, "clack")
    e.sfx(g2 + 0.4, "chug")
    e.sfx(g2 + 2.0, "whistle")
    e.sfx(g2 + 2.1, "tada")
    e.sparkle(g2 + 2.1, (2.0, 0.9, Z), n=14)
    e.prop("train", None, n=2, path=[[-2.12, Z], [1.55, Z]],
           progress=[[0.6, s0], [2.6, 1.12 / L], [g1 + 0.4, 1.12 / L], [g1 + 2.4, 2.82 / L], [g2 + 0.4, 2.82 / L],
                     [g2 + 2.0, 1.0]])
    e.act("sultan", g2 + 2.2, "cheer", 1.4)
    e.act("lulu", g2 + 2.3, "celebrate", 1.4)
    e.go("sultan", g2 + 3.0, (0.25, -0.3), face=80)
    e.go("lulu", g2 + 3.0, (1.07, -0.3), face=-80)
    end = finale(e, g2 + 4.4, look=[1.6, 0.4, Z])
    e.s["duration"] = round(end, 2)
    e.music(bpm=116, root=60, seed=41, lead="mallet", scale="major6")
    at(e, 0, 2.8, -0.6, 0.45, Z, dist=3.0, h=0.95, side=0.3)
    at(e, 2.8, 5.6, 0, 0.75, -0.1, dist=4.3, h=1.2, side=0.0)
    at(e, 5.6, g1 - 0.8, -0.9, 0.75, -0.5, dist=3.7, h=1.15, side=0.1)
    at(e, g1 - 0.8, g1 + 0.4, -0.42, 0.35, Z, dist=2.3, h=0.95, side=0.2)
    at(e, g1 + 0.4, g1 + 2.6, 0.2, 0.45, Z, dist=3.2, h=0.95, side=-0.3)
    at(e, g1 + 2.6, g2 - 0.8, 0.9, 0.75, -0.4, dist=3.8, h=1.15, side=0.0)
    at(e, g2 - 0.8, g2 + 0.4, 1.27, 0.35, Z, dist=2.3, h=0.95, side=-0.2)
    at(e, g2 + 0.4, g2 + 3.6, 1.3, 0.5, Z, dist=3.1, h=1.0, side=0.0)
    at(e, g2 + 3.6, end, 0.65, 0.9, -0.3, dist=3.6, h=1.45, side=0.1)
    meta(e, title="قطار الرياض | نكمل السكة معًا", title_en="The Riyadh Toy Train | Fixing the Track Together",
         desc="قطار لعبة ينطلق… ويتوقف! قطعة من السكة مفقودة. سلطان يجد القطعة الأولى، ولولو تجد الثانية، "
              "حتى يصل القطار إلى محطته الصغيرة. قصة بلا كلام عن الملاحظة والتعاون.",
         desc_en="A toy train sets off… and stops! A track piece is missing. Sultan finds the first piece, Lulu the "
                 "second, until the train reaches its little station. A wordless story about noticing and teamwork.",
         tags=["قطار", "ألعاب", "تعاون"], tags_en=["toy train", "teamwork", "problem solving"],
         lead="sultan", culture="A toy train inspired by city metro trains (generic design, no real logo)",
         premise="a toy train track has gaps", hook="the train stops at a gap", goal="reach the station",
         obstacle="two missing track pieces", attempt="look around the playroom for each piece",
         resolution="the train reaches the model station", thumb_t=round(g2 + 2.3, 2), hashtags=TAGS_X + ["#قطار"])
    return e.done()


# ------------------------------------------------------------------ LS06
def ls06():
    e = Ep("LS06", age="5-8", dur=28, env="sea", time="day", seed=61)
    e.creature("f", "fish", (-1.6, 0.4), face=90, color="#ffd54f", stripe="#2f9e8f", scale=1.4)
    e.s["tracks"]["f"][0]["y"] = e.ys["f"] = 0.75
    school = []
    for i, (x, z, y) in enumerate(((1.6, -1.7, 1.0), (1.9, -1.5, 0.8), (1.4, -1.4, 0.7), (2.1, -1.8, 1.15), (1.7, -1.95, 0.85))):
        fid = f"s{i}"
        e.creature(fid, "fish", (x + 1.6, z), face=-90, color="#ffd54f", stripe="#2f9e8f", scale=1.25)
        e.s["tracks"][fid][0]["y"] = e.ys[fid] = y
        school.append((fid, x, z, y))
    marks = [("star", (-0.6, -0.15), "#ff8a65"), ("circ", (0.35, -0.6), "#7ce3ff"), ("tri", (1.1, -1.05), "#b39ddb")]
    for i, (sh, (x, z), c) in enumerate(marks):
        e.prop("star", (x, z), shape=sh, size=0.16, color=c, glowAt=round(3.2 + i * 4.6, 2), rot=0)
    e.prop("bush", (-0.1, -0.5), color="#ff7a8a", scale=0.55)
    e.caption(0.3, 2.6, "سمكة البحر الأحمر")
    e.sfx(0.4, "bubble")
    e.go("f", 0.2, (-1.0, 0.25), face=60, y=0.8)
    e.go("f", 1.6, (-1.25, 0.15), face=-100, y=0.75)
    e.sfx(2.2, "bubble")
    t = 3.2
    path = [(-0.6, -0.1, 0.55), (0.35, -0.55, 0.55), (1.1, -1.0, 0.6)]
    prev = (-1.25, 0.15)
    for i, (x, z, y) in enumerate(path):
        e.sfx(t, "chime")
        if i == 1:  # around the coral, never touching it
            e.go("f", t + 0.6, (0.0, -0.05), face=fa(prev, (0.0, -0.05)), y=1.05)
            prev = (0.0, -0.05)
        tt = e.go("f", t + 0.6 + (1.0 if i == 1 else 0), (x, z), face=fa(prev, (x, z)), y=y)
        prev = (x, z)
        e.go("f", tt + 0.3, (x + 0.05, z + 0.05), face=0, y=y + 0.05, dur=0.8)
        prev = (x + 0.05, z + 0.05)
        e.sfx(tt + 0.2, "bubble")
        t = 3.2 + (i + 1) * 4.6
    ts = t - 1.4  # the school swims in
    for fid, x, z, y in school:
        e.go(fid, ts, (x, z), face=-90, y=y, dur=2.0)
    e.sfx(ts + 0.6, "whoosh")
    tj = e.go("f", ts + 1.6, (1.55, -1.55), face=fa(prev, (1.55, -1.55)), y=0.9)
    e.sfx(tj, "tada")
    e.sparkle(tj, (1.6, 1.0, -1.6), n=14)
    for k, (fid, x, z, y) in enumerate(school):  # together: a slow loop as one school
        e.go(fid, tj + 0.6, (x - 2.2, z + 0.9), face=-70, y=y, dur=4.0)
    e.go("f", tj + 0.6, (-0.75, -0.65), face=-70, y=0.92, dur=4.0)
    end = tj + 5.0
    e.s["duration"] = round(end, 2)
    e.music(bpm=84, root=55, seed=61, lead="flute", scale="penta")
    e.shot(0, 3.2, "med", "f", dist=1.9, h=0.95, lookH=0.78)
    e.shot(3.2, 7.6, "med", "f", dist=2.3, h=1.0, lookH=0.7)
    e.shot(7.6, 12.2, "med", "f", dist=2.4, h=1.15, lookH=0.75)
    e.shot(12.2, ts + 1.4, "med", "f", dist=2.3, h=1.0, lookH=0.7)
    at(e, ts + 1.4, tj + 0.6, 1.5, 0.9, -1.5, dist=2.9, h=1.05, side=0.0)
    at(e, tj + 0.6, end, 0.4, 0.9, -1.2, dist=3.3, h=1.1, side=0.2)
    meta(e, title="سمكة البحر الأحمر | تعود إلى سربها", title_en="The Red Sea Fish | Finding Her School",
         desc="سمكة صغيرة ضاعت عن سربها في البحر الأحمر. تتبع أشكالًا ملوّنة على الرمل: نجمة ثم دائرة ثم مثلث، "
              "وتسبح حول المرجان دون أن تلمسه، حتى تجد سربها. قصة هادئة بلا كلام عن الأشكال واحترام الشعاب.",
         desc_en="A little fish has lost her school in the Red Sea. She follows coloured shapes on the sand: star, "
                 "circle, triangle, swims around the coral without touching it, and finds her school. Calm and wordless.",
         tags=["البحر الأحمر", "أسماك", "أشكال"], tags_en=["red sea", "fish cartoon", "shapes for kids"],
         lead="fish (guest character)", culture="Red Sea coral reef (generic, no specific site)",
         premise="a little fish is separated from its school", hook="the fish looks around alone",
         goal="find the school", obstacle="a coral is in the way and must not be touched",
         attempt="follow the shape clues in order", resolution="the fish swims with its school again",
         thumb_t=round(tj + 0.3, 2), hashtags=TAGS_X + ["#البحر_الأحمر"])
    return e.done()


# ------------------------------------------------------------------ LS07
def ls07():
    e = Ep("LS07", age="9-10", dur=38, env="alula", time="day", seed=71,
           sunKeys=[[0, [-9, 5, 2]], [9.5, [-9, 5, 2]], [12.5, [1, 14, 2]], [18.0, [1, 14, 2]], [21.0, [9, 5, 2]]])
    e.kid("lulu", "explore", (-0.65, -0.6), face=10)
    e.kid("sultan", "explore", (0.65, -0.6), face=-10)
    e.prop("block", (0, 0.35), w=0.1, h=0.95, d=0.1, color="#8a5a3a")
    e.caption(0.3, 2.6, "لغز الظل في العُلا")
    e.act("lulu", 0.5, "point", 1.3, look=[1.2, 0.0, -0.05], expr="curious")
    e.act("sultan", 1.0, "curious", 1.4, look=[1.2, 0.0, -0.05])
    t = e.go("sultan", 3.0, (1.25, -0.5), face=0)
    e.act("sultan", t, "kneel", 1.4)
    e.prop("shell", (1.3, -0.08), appear=round(t + 0.7, 2), color="#ffb74d")
    e.sfx(t + 0.7, "pop")
    e.act("lulu", t + 1.6, "nod", 0.8)
    e.caption(9.6, 12.6, "⏳ الظهر", y=0.2, size=0.08)
    for k in range(6):
        e.sfx(9.6 + k * 0.5, "tick")
    e.act("lulu", 12.8, "surprised", 1.2, look=[0, 0.0, 0.2])
    t = e.go("lulu", 13.6, (0.3, -0.1), face=-30)
    e.act("lulu", t, "kneel", 1.4)
    e.prop("shell", (-0.04, 0.17), appear=round(t + 0.7, 2), color="#4fc3f7")
    e.sfx(t + 0.7, "pop")
    e.caption(18.0, 21.0, "⏳ العصر", y=0.2, size=0.08)
    for k in range(6):
        e.sfx(18.0 + k * 0.5, "tick")
    e.act("sultan", 21.2, "surprised", 1.2, look=[-1.2, 0.0, -0.05])
    t = e.go("sultan", 22.2, (-1.25, -0.5), face=0)
    e.go("lulu", 22.4, (0.55, -0.55), face=-10)
    e.act("sultan", t, "kneel", 1.4)
    e.prop("shell", (-1.3, -0.08), appear=round(t + 0.7, 2), color="#e85d75")
    e.sfx(t + 0.7, "pop")
    tt = t + 1.8
    e.act("lulu", tt, "think", 1.4, look=[0, 0.1, 0.1])
    e.act("lulu", tt + 1.6, "point", 1.2, look=[6, 5, 2], expr="determined")
    e.act("lulu", tt + 3.0, "point", 1.2, look=[-1.3, 0.0, -0.1], side=-0.3, expr="happy")
    e.caption(tt + 1.6, tt + 6.4, "الظل عكسَ الشمس ☀️", y=0.2, size=0.08)
    e.sfx(tt + 4.3, "chime")
    e.act("sultan", tt + 4.3, "nod", 0.8)
    e.go("sultan", tt + 4.6, (-0.4, 0.85), face=80)
    e.go("lulu", tt + 4.6, (0.5, 0.85), face=-80)
    end = finale(e, tt + 6.0, look=[0, 0.1, 0.1])
    e.sparkle(tt + 6.0, (0, 0.6, 0), n=12)
    e.s["duration"] = round(end, 2)
    e.music(bpm=88, root=58, seed=71, lead="pluck", scale="mixo")
    at(e, 0, 3.0, 0.3, 0.35, 0.05, dist=3.6, h=1.75, side=0.0)
    at(e, 3.0, 9.6, 0.5, 0.65, -0.3, dist=3.8, h=1.25, side=0.2)
    at(e, 9.6, 12.8, 0, 0.3, 0.1, dist=4.0, h=2.1, side=0.0)
    at(e, 12.8, 18.0, 0.1, 0.65, -0.2, dist=3.4, h=1.15, side=-0.2)
    at(e, 18.0, 21.2, 0, 0.3, 0.1, dist=4.0, h=2.1, side=0.0)
    at(e, 21.2, tt, -0.6, 0.65, -0.3, dist=3.6, h=1.2, side=-0.1)
    e.shot(tt, tt + 2.9, "close", "lulu")
    at(e, tt + 2.9, tt + 6.0, 0, 0.3, 0.0, dist=4.2, h=1.9, side=0.0)
    at(e, tt + 6.0, end, 0.05, 0.85, 0.8, dist=3.2, h=1.15, side=0.1)
    meta(e, title="لغز الظل في العُلا | لماذا يتحرك الظل؟", title_en="The AlUla Shadow Mystery | Why Do Shadows Move?",
         desc="عصا صغيرة بين صخور العلا الحمراء، وظلها يتحرك! لولو وسلطان يضعان صدفة عند طرف الظل صباحًا وظهرًا وعصرًا "
              "(تسريع للوقت)، ثم يكتشفان القاعدة: الظل يكون دائمًا في الجهة المعاكسة للشمس. تجربة علمية بلا كلام.",
         desc_en="A small stick among AlUla's red rocks, and its shadow moves! Lulu and Sultan mark the shadow's tip in the "
                 "morning, at noon and in the afternoon (time-lapse), and find the rule: the shadow points away from the sun.",
         tags=["العلا", "الظل", "علوم للأطفال"], tags_en=["shadows for kids", "science experiment", "alula"],
         lead="lulu", culture="AlUla-inspired sandstone landscape (generic rocks, no specific monument)",
         premise="a stick's shadow changes during the day", hook="Lulu points at a long shadow", goal="understand why",
         obstacle="the shadow keeps moving", attempt="mark the tip at three times of day (time-lapse)",
         resolution="the shadow is always opposite the sun", thumb_t=round(tt + 3.4, 2),
         hashtags=TAGS_X + ["#العلا", "#علوم"])
    return e.done()


# ------------------------------------------------------------------ LS08
def ls08():
    e = Ep("LS08", age="5-8", dur=28, env="mountain", time="day", seed=81, rain=[0, 6.2],
           dim=[[0, 0.01, 0.55, 0.55], [6.0, 8.5, 0.55, 1.0]])
    e.kid("lulu", "explore", (-2.8, -0.3), face=90)
    e.kid("sultan", "explore", (-3.2, -0.6), face=90)
    e.prop("barrel", (-0.6, 0.2), level=[[0, 0.1], [6, 0.75], [14.0, 0.75], [15.2, 0.6]], nocan=True)
    plant = e.prop("plant", (0.55, 0.4), stemGrow=[[0, 0.45]], bloom=[[0, 0.0]], flower="#ff7aa2")
    can = e.prop("wcan", (-0.2, 0.55), color="#2f9e8f", rot=0)
    e.caption(0.3, 2.6, "يوم ممطر في أبها")
    for k in range(10):
        e.sfx(0.2 + k * 0.6, "splash" if k % 3 == 0 else "bubble")
    ta = e.go("lulu", 6.4, (0.25, -0.35), face=10)
    e.go("sultan", 6.6, (-0.55, -0.4), face=10)
    e.act("lulu", ta, "sad", 1.4, look=[0.55, 0.3, 0.4])
    e.act("sultan", ta + 0.3, "point", 1.2, look=[-0.6, 0.7, 0.2], expr="happy")
    e.act("lulu", ta + 1.6, "curious", 1.2, look=[-0.6, 0.7, 0.2])
    e.act("lulu", ta + 2.9, "nod", 0.8, expr="happy")
    t = e.go("sultan", ta + 2.6, (-0.25, 0.1), face=180)
    t = e.pickup(can, "sultan", t + 0.1, "R")
    e.sfx(t - 0.2, "splash")
    t1 = e.go("sultan", t, (0.2, 0.2), face=60)
    e.hold("sultan", t - 0.2, t1 + 2.4, "R")
    can["tilt"] = [[0, 0], [t1 + 0.1, 0], [t1 + 0.5, 55], [t1 + 2.0, 55], [t1 + 2.4, 0]]
    e.sparkle(t1 + 0.5, (0.5, 0.45, 0.4), n=10, colors=["#7fd3f7", "#b3e5fc", "#4fc3f7"], dur=1.4)
    e.sfx(t1 + 0.5, "splash")
    e.sfx(t1 + 1.2, "bubble")
    t2 = e.put(can, "sultan", t1 + 2.5, (0.05, 0.0, 0.55))
    tl = t2 + 0.6  # time-lapse: days pass
    e.caption(tl, tl + 3.2, "بعد أيام…", y=0.2, size=0.08)
    plant["stemGrow"] = [[0, 0.45], [tl + 0.2, 0.45], [tl + 2.6, 1.0]]
    plant["bloom"] = [[0, 0.0], [tl + 1.6, 0.0], [tl + 3.2, 1.0]]
    e.sfx(tl + 0.3, "grow")
    e.sfx(tl + 3.1, "tada")
    e.sparkle(tl + 3.1, (0.55, 0.9, 0.4), n=16)
    e.go("sultan", tl, (-0.35, -0.35), face=10, dur=0.7)
    e.go("lulu", tl + 0.2, (0.5, -0.4), face=-10, dur=0.7)
    e.act("lulu", tl + 3.3, "surprised", 1.0, look=[0.55, 0.6, 0.4])
    e.act("sultan", tl + 3.4, "joy", 1.0, look=[0.55, 0.6, 0.4])
    e.turn("lulu", tl + 4.5, -80)
    e.turn("sultan", tl + 4.5, 80)
    end = finale(e, tl + 5.0, look=[0.55, 0.6, 0.4])
    e.s["duration"] = round(end, 2)
    e.music(bpm=90, root=59, seed=81, lead="flute", scale="penta")
    at(e, 0, 3.2, -0.6, 0.6, 0.2, dist=2.4, h=1.0, side=0.25)
    at(e, 3.2, 6.4, 0, 0.75, 0.0, dist=4.2, h=1.25, side=0.0)
    at(e, 6.4, ta + 1.5, 0, 0.75, -0.2, dist=3.4, h=1.1, side=-0.1)
    e.shot(ta + 1.5, ta + 2.6, "close", "lulu")
    at(e, ta + 2.6, t1, -0.2, 0.7, 0.0, dist=3.4, h=1.1, side=0.0)
    at(e, t1, t2 + 0.6, 0.4, 0.55, 0.35, dist=2.5, h=1.0, side=0.2)
    at(e, tl, tl + 3.4, 0.55, 0.55, 0.4, dist=1.9, h=0.85, side=0.1)
    at(e, tl + 3.4, end, 0.15, 0.8, -0.1, dist=3.4, h=1.1, side=0.1)
    meta(e, title="يوم ممطر في أبها | ماء المطر يسقي الزهرة", title_en="Rainy Day in Abha | Rainwater for a Thirsty Plant",
         desc="المطر يملأ البرميل في جبال أبها، وزهرة لولو ذابلة. سلطان يقترح أن يسقياها بماء المطر المجمّع، "
              "وبعد أيام (تسريع للوقت) تتفتح الزهرة. قصة بلا كلام عن الطبيعة وتوفير الماء.",
         desc_en="Rain fills a barrel in the mountains of Abha, and Lulu's plant is drooping. Sultan waters it with the "
                 "collected rainwater; days later (time-lapse) it blooms. A wordless story about nature and saving water.",
         tags=["أبها", "المطر", "توفير الماء"], tags_en=["rain", "saving water", "plants for kids"],
         lead="sultan", culture="Abha-inspired green mountain terraces in the rain (generic scenery)",
         premise="a thirsty plant after the rain", hook="rain falls into a barrel", goal="help the plant",
         obstacle="the plant is drooping", attempt="water it with collected rainwater",
         resolution="the plant blooms days later (time-lapse)", thumb_t=round(tl + 3.6, 2),
         hashtags=TAGS_X + ["#أبها", "#المطر"])
    return e.done()


# ------------------------------------------------------------------ LS09
def ls09():
    e = Ep("LS09", age="9-10", dur=34, env="garden", time="day", seed=91, sunDir=[0, 9, -7])
    e.kid("sultan", "play", (-0.95, 0.05), face=20)
    e.kid("lulu", "daily", (1.0, 0.15), face=-30)
    e.creature("w", "robot", (-0.75, 0.75), face=15)
    e.prop("panel", (0.2, 0.2), rot=0)
    box = e.prop("cardbox", (0.2, -0.5), w=1.0, h=1.05, d=0.6)
    e.caption(0.3, 2.6, "وميض والطاقة الشمسية")
    e.act("w", 0.5, "dance", 1.8, beats=3)
    e.sfx(0.5, "chime")
    e.sfx(2.4, "slide_down")
    e.act("w", 2.4, "wrongmove", 1.4, beats=1)
    e.act("sultan", 2.8, "surprised", 1.1, look=[-0.75, 0.6, 0.75])
    e.act("lulu", 3.2, "worried", 1.3, look=[-0.75, 0.6, 0.75])
    e.act("sultan", 4.6, "think", 1.4, look=[0.2, 0.4, 0.2])
    # first guess: dust on the panel? Sultan wipes it: nothing changes
    t = e.go("sultan", 6.0, (-0.25, 0.45), face=70)
    e.act("sultan", t, "sweep", 1.8)
    e.sfx(t + 0.3, "whoosh")
    e.sfx(t + 1.1, "whoosh")
    e.act("w", t + 2.0, "wrongmove", 1.0, beats=1)
    e.sfx(t + 2.0, "boing")
    e.act("sultan", t + 2.9, "shrug", 1.2)
    # second look: Lulu sees the shadow
    tl = t + 3.0
    e.act("lulu", tl, "think", 1.3, look=[0.2, 0.1, 0.2])
    e.sfx(tl + 1.0, "tick")
    e.act("lulu", tl + 1.4, "point", 1.3, look=[0.2, 1.0, -0.5], expr="determined")
    e.act("sultan", tl + 1.8, "nod", 0.8)
    ts = e.go("sultan", tl + 2.8, (-0.55, -0.65), face=90)
    tl2 = e.go("lulu", tl + 2.8, (-0.55, -0.25), face=90)
    t0 = max(ts, tl2) + 0.2
    e.act("sultan", t0, "push", 2.0)
    e.act("lulu", t0, "push", 2.0)
    mv(box, t0 + 0.3, t0 + 2.2, (1.45, -0.5))
    e.go("sultan", t0 + 0.4, (0.7, -0.65), face=90, dur=1.8)
    e.go("lulu", t0 + 0.4, (0.7, -0.15), face=90, dur=1.8)
    e.sfx(t0 + 0.3, "slide_up")
    tb = t0 + 2.4
    e.sparkle(tb, (0.2, 0.6, 0.2), n=12)
    e.sfx(tb, "sparkle")
    e.act("w", tb + 0.6, "wave", 1.0)
    e.sfx(tb + 0.6, "chime")
    e.act("w", tb + 1.8, "dance", 2.4, beats=4)
    e.act("w", tb + 4.3, "spin", 1.2)
    e.sfx(tb + 4.3, "whoosh")
    e.act("sultan", tb + 0.8, "cheer", 1.4)
    e.act("lulu", tb + 0.9, "celebrate", 1.4)
    e.go("sultan", tb + 2.4, (-0.2, -0.4), face=10)
    e.go("lulu", tb + 2.5, (0.75, -0.4), face=-10)
    e.act("sultan", tb + 4.4, "dance", 2.0, beats=4)
    e.act("lulu", tb + 4.5, "dance", 2.0, beats=4)
    e.caption(tb + 6.8, tb + 10.2, "اللوح يحتاج ضوء الشمس ☀️", y=0.2, size=0.075)
    end = finale(e, tb + 6.8, five=False, look=[0.2, 0.4, 0.2])
    e.s["duration"] = round(end, 2)
    e.music(bpm=108, root=60, seed=91, lead="mallet", scale="mixo")
    at(e, 0, 2.4, -0.6, 0.6, 0.7, dist=2.3, h=0.95, side=0.2)
    at(e, 2.4, 6.0, 0.1, 0.75, 0.1, dist=4.3, h=1.2, side=0.0)
    at(e, 6.0, tl, -0.05, 0.55, 0.35, dist=2.7, h=1.15, side=0.15)
    e.shot(tl, tl + 2.8, "close", "lulu")
    at(e, tl + 2.8, tb, 0.35, 0.75, -0.3, dist=4.3, h=1.2, side=0.0)
    at(e, tb, tb + 1.8, 0.2, 0.45, 0.2, dist=2.1, h=0.95, side=-0.2)
    at(e, tb + 1.8, tb + 6.8, -0.1, 0.7, 0.25, dist=3.5, h=1.05, side=0.1)
    at(e, tb + 6.8, end, 0.1, 0.8, 0.0, dist=3.7, h=1.1, side=0.0)
    meta(e, title="لغز وميض الشمسي | لماذا توقف الروبوت؟", title_en="Wameed's Solar Puzzle | Why Did the Robot Stop?",
         desc="الروبوت وميض يرقص… ثم يتوقف فجأة! سلطان يظن أن اللوح الشمسي متّسخ فيمسحه، لكن لا شيء يتغير. "
              "لولو تلاحظ أن اللوح في ظل صندوق كبير، فيزيحان الصندوق ويعود الضوء… ويرقص وميض من جديد. "
              "تجربة بلا كلام عن الطاقة الشمسية واختبار الفرضيات.",
         desc_en="Wameed the robot is dancing… then stops! Sultan thinks the solar panel is dusty and wipes it: nothing "
                 "changes. Lulu notices the panel is in a big box's shadow; they move the box, the light returns and "
                 "Wameed dances again. A wordless puzzle about solar energy and testing ideas.",
         tags=["طاقة شمسية", "روبوت", "علوم"], tags_en=["solar energy for kids", "robot cartoon", "stem"],
         lead="lulu", culture="A family garden on a sunny day; Wameed is an original robot character",
         premise="a solar robot stops in the shade", hook="the robot stops mid-dance", goal="get it moving again",
         obstacle="wiping the panel does not help", attempt="look for what blocks the light, move the box",
         resolution="sunlight returns and Wameed dances", thumb_t=round(tb + 2.4, 2), hashtags=TAGS_X + ["#طاقة_شمسية"])
    return e.done()


# ------------------------------------------------------------------ LS10
def ls10():
    e = Ep("LS10", age="5-8", dur=24, env="park", time="day", seed=101)
    e.kid("lulu", "daily", (-0.5, -0.75), face=15)
    e.kid("sultan", "play", (0.6, -0.8), face=-15)
    e.prop("block", (0.0, 0.95), w=2.2, h=0.32, d=0.7, color="#c9a06a")
    for x in (-0.75, 0.0, 0.75):
        e.prop("bush", (x, 0.32, 1.1), color="#5fb55a", scale=0.36)
    for x, c in ((-0.45, "#ff7aa2"), (0.45, "#ffd54f")):
        e.prop("plant", (x, 0.32, 0.85), scale=0.6, flower=c)
    ball = e.prop("ball", (0.05, -1.05), r=0.17)
    plank = e.prop("block", (1.65, -0.25), w=0.5, h=0.05, d=1.3, color="#e2b386")
    e.caption(0.3, 2.4, "الكرة النطّاطة")
    e.act("sultan", 0.3, "push", 0.6)
    mv(ball, 0.55, 1.6, (0.12, 0.32, 0.8), arc=0.9)
    e.sfx(0.6, "boing")
    e.sfx(1.6, "boing")
    e.go("lulu", 1.7, (-0.45, 0.15), face=0)
    e.go("sultan", 1.8, (0.6, 0.15), face=0)
    e.act("lulu", 2.9, "tiptoe", 1.4, look=[0.1, 0.4, 0.8])
    e.act("lulu", 4.4, "shake", 1.0, look=[0.0, 0.5, 0.9])
    e.act("sultan", 4.6, "think", 1.4, look=[0.1, 0.4, 0.8])
    e.act("sultan", 6.1, "point", 1.2, look=[1.65, 0.1, -0.25], expr="happy")
    t = e.fetch("sultan", 7.0, plank, (1.35, -0.25, 90), (0.45, -0.1, -60), (0.1, 0.0, 0.0), pose="place")
    plank["hide"] = round(t - 0.25, 3)
    e.prop("ramp", (0.1, -0.02), len=1.3, angle=13, w=0.5, rot=180, appear=round(t - 0.35, 3))
    e.sfx(t - 0.3, "clack")
    e.go("sultan", t, (0.65, -0.3), face=-20)
    e.act("lulu", t + 0.3, "tap", 0.7, look=[0.1, 0.35, 0.75])
    tr = t + 0.9
    mv(ball, tr, tr + 0.5, (0.1, 0.31, 0.62), ease="linear")
    mv(ball, tr + 0.5, tr + 1.4, (0.1, 0.0, -0.6), ease="linear")
    mv(ball, tr + 1.4, tr + 2.1, (0.1, 0.0, -0.85))
    e.sfx(tr + 0.2, "roll")
    e.act("lulu", tr + 1.0, "surprised", 0.9, look=[0.1, 0.2, -0.6])
    e.act("sultan", tr + 2.0, "cheer", 1.4)
    e.act("lulu", tr + 2.1, "celebrate", 1.4)
    e.sfx(tr + 2.2, "tada")
    e.sparkle(tr + 2.2, (0.1, 0.4, -0.8), n=12)
    e.go("lulu", tr + 3.6, (-0.3, -0.45), face=75)
    e.go("sultan", tr + 3.6, (0.5, -0.45), face=-75)
    end = finale(e, tr + 4.6)
    e.s["duration"] = round(end, 2)
    e.music(bpm=120, root=62, seed=101, lead="mallet", scale="penta")
    at(e, 0, 1.7, 0.05, 0.75, -0.6, dist=4.6, h=1.4, side=0.1)
    at(e, 1.7, 4.4, 0.1, 0.55, 0.7, dist=2.4, h=1.3, side=-0.2)
    at(e, 4.4, 7.0, 0.1, 0.85, 0.1, dist=4.0, h=1.35, side=0.1)
    at(e, 7.0, t + 0.2, 0.7, 0.8, 0.0, dist=4.3, h=1.35, side=0.0)
    at(e, t + 0.2, tr + 2.0, 0.1, 0.35, 0.0, dist=3.2, h=1.3, side=1.6)
    at(e, tr + 2.0, end, 0.1, 0.8, -0.4, dist=4.4, h=1.4, side=0.0)
    meta(e, title="الكرة النطّاطة | نصنع لها طريقًا", title_en="The Bouncy Ball | Making a Path Back",
         desc="الكرة تقفز فوق حوض الزهور! لا تستطيع لولو الوصول إليها، ولا تريد أن تدوس الزهور. "
              "يحضر سلطان لوحًا ويصنعان منحدرًا… وتتدحرج الكرة إليهما بأمان. قصة بلا كلام عن التفكير وحماية النباتات.",
         desc_en="The ball bounces onto the flowerbed! Lulu can't reach it and won't step on the flowers. Sultan brings "
                 "a board, they make a ramp… and the ball rolls back safely. A wordless story about thinking it through.",
         tags=["كرة", "منحدر", "حل المشكلات"], tags_en=["ramp", "problem solving", "park"],
         lead="sultan", culture="A neighbourhood park with flowerbeds", premise="a ball lands on a flowerbed",
         hook="the ball bounces out of reach", goal="get it back", obstacle="too high, and the flowers must not be stepped on",
         attempt="build a ramp from a board", resolution="the ball rolls back down the ramp", thumb_t=round(tr + 1.0, 2),
         hashtags=TAGS_X + ["#حل_المشكلات"])
    return e.done()


# ------------------------------------------------------------------ LS11
def ls11():
    e = Ep("LS11", age="5-8", dur=25, env="garden", time="golden", seed=111)
    e.kid("lulu", "kaftan", (-0.35, -0.35), face=15)
    e.kid("sultan", "thobe_plain", (-2.6, -0.4), face=90)
    pb = e.prop("butterfly", (0.1, 0.03, 0.45), stick=True, broken=999, c1="#ff8fb1", c2="#7c4dff", rot=0)
    e.prop("plant", (0.75, -0.25), flower="#ffd54f")
    real = e.prop("butterfly", (-2.5, 1.4, -1.6), fly=0, c1="#ffcc80", c2="#ff7043", flutter=True, scale=1.3)
    e.caption(0.3, 2.6, "لولو والفراشة")
    e.act("lulu", 0.4, "sad", 1.6, look=[0.1, 0.0, 0.45])
    t = e.go("lulu", 2.0, (0.1, 0.0), face=0)
    t = e.pickup(pb, "lulu", t + 0.1, "R")
    pb["tilt"] = [[0, 90], [t - 0.45, 90], [t - 0.1, 0]]
    e.hold("lulu", t - 0.2, t + 7.6, "R")
    e.act("lulu", t + 0.1, "worried", 1.2)
    ts = e.go("sultan", 2.6, (-0.45, -0.05), face=60)
    e.act("sultan", ts + 0.1, "curious", 1.2, look=[0.1, 0.7, 0.2])
    e.act("sultan", ts + 1.5, "think", 1.2)
    e.act("sultan", ts + 2.8, "point", 1.0, expr="happy")
    tf = max(t, ts) + 4.2
    e.act("sultan", tf, "tap", 1.4)
    e.sfx(tf + 0.3, "tick")
    e.sfx(tf + 0.8, "tick")
    pb["fixAt"] = round(tf + 1.2, 3)
    e.sfx(tf + 1.2, "sparkle")
    e.sparkle(tf + 1.2, (0.15, 0.9, 0.1), n=10)
    e.act("lulu", tf + 1.4, "joy", 1.2)
    tp = e.go("lulu", tf + 2.6, (0.55, -0.1), face=-150)
    tp = e.put(pb, "lulu", tp + 0.1, (0.75, 0.78, -0.25), pose="place")
    e.go("lulu", tp + 0.1, (0.2, 0.0), face=40)
    e.go("sultan", tp, (-0.55, 0.05), face=30)
    e.sfx(tp, "pop")
    tr = tp + 0.8  # a real butterfly visits; the kids only watch
    mv(real, tr, tr + 2.4, (0.1, 1.25, -0.2))
    mv(real, tr + 2.4, tr + 3.8, (0.6, 1.05, -0.15))
    e.sfx(tr + 0.4, "chirp")
    e.act("lulu", tr + 1.0, "surprised", 1.1, look=[0.3, 1.2, -0.5])
    e.act("sultan", tr + 1.2, "surprised", 1.1, look=[0.3, 1.2, -0.5])
    e.act("lulu", tr + 2.6, "wave", 1.2, expr="happy")
    e.act("sultan", tr + 2.8, "wave", 1.2, expr="happy")
    mv(real, tr + 5.4, tr + 7.4, (2.4, 1.6, -1.8))
    e.caption(tr + 4.0, tr + 7.0, "نشاهدها ولا نمسكها 🦋", y=0.2, size=0.075)
    e.act("lulu", tr + 4.2, "proud", 1.8, look=[0.75, 0.6, -0.25])
    e.act("sultan", tr + 4.3, "proud", 1.8, look=[0.75, 0.6, -0.25])
    e.act("lulu", tr + 6.3, "wave", 1.2, look=[2.0, 1.5, -1.5])
    end = tr + 7.8
    e.s["duration"] = round(end, 2)
    e.music(bpm=86, root=64, seed=111, lead="flute", scale="major6")
    at(e, 0, 2.0, 0.0, 0.45, 0.3, dist=2.6, h=1.05, side=0.2)
    at(e, 2.0, ts + 1.4, -0.2, 0.75, -0.1, dist=3.8, h=1.15, side=-0.1)
    e.shot(ts + 1.4, tf, "close", "lulu")
    at(e, tf, tf + 2.6, -0.1, 0.8, 0.0, dist=2.8, h=1.1, side=0.1)
    at(e, tf + 2.6, tr + 0.8, 0.45, 0.75, -0.15, dist=3.4, h=1.1, side=0.15)
    at(e, tr + 0.8, tr + 4.0, 0.3, 0.95, -0.3, dist=3.8, h=1.2, side=-0.1)
    at(e, tr + 4.0, end, 0.25, 0.8, -0.1, dist=3.4, h=1.1, side=0.1)
    meta(e, title="لولو والفراشة | نصلح جناحها الورقي", title_en="Lulu and the Butterfly | Fixing a Paper Wing",
         desc="فراشة لولو الورقية سقطت وانفصل جناحها! سلطان يساعدها بالشريط اللاصق، فتعرضها لولو بجانب الزهرة. "
              "وتأتي فراشة حقيقية تزورها… فيكتفيان بالمشاهدة والتلويح دون إمساكها. قصة بلا كلام عن الرفق بالطبيعة.",
         desc_en="Lulu's paper butterfly fell and lost a wing! Sultan helps with tape and Lulu displays it by the flower. "
                 "A real butterfly visits… and they just watch and wave, no catching. A wordless story about gentle care.",
         tags=["فراشة", "أعمال يدوية", "الرفق بالحيوان"], tags_en=["butterfly", "paper craft", "be gentle with nature"],
         lead="lulu", culture="A home garden at golden hour", premise="a paper butterfly breaks",
         hook="a paper wing lies on the grass", goal="fix and display it", obstacle="the wing came off",
         attempt="tape it carefully together", resolution="it shines by the flower; a real butterfly is only watched",
         thumb_t=round(tr + 3.0, 2), hashtags=TAGS_X + ["#فراشة"])
    return e.done()


# ------------------------------------------------------------------ LS12
def ls12():
    import math
    e = Ep("LS12", age="9-10", dur=39, env="park", time="day", seed=121)
    Z, L = 0.5, 1.3
    e.kid("sultan", "play", (-0.95, -0.3), face=15)
    e.kid("lulu", "explore", (0.55, -0.35), face=-10)
    e.prop("block", (1.95, Z), w=0.12, h=0.25, d=0.8, color="#ff8a65")  # soft stop at the finish
    tests = []
    for sfc, ang in (("smooth", 12), ("rough", 12), ("smooth", 20)):
        a = math.radians(ang)
        x0 = -1.0
        top = (x0 - math.cos(a) * L / 2, math.sin(a) * L + 0.02)
        bot = x0 + math.cos(a) * L / 2
        tests.append((sfc, ang, top, bot))
    T = [3.0, 14.0, 24.0]
    ends = [1.2, 0.55, 1.75]
    ramps = []
    for i, (sfc, ang, top, bot) in enumerate(tests):
        show = [[0 if i == 0 else T[i] - 0.6, T[i + 1] - 0.6 if i < 2 else 99]]
        ramps.append(e.prop("ramp", (-1.0, Z), len=L, angle=ang, w=0.55, surface=sfc, rot=90, show=show))
    e.caption(0.3, 2.6, "سباق السيارة الشمسية")
    marks = ["#4fc3f7", "#e85d75", "#ffd54f"]
    for i, (sfc, ang, top, bot) in enumerate(tests):
        t0 = T[i]
        car = e.prop("car", (top[0], top[1], Z), color="#5b7bd5", solar=True, rot=90,
                     show=[[t0 - 0.8, (T[i + 1] - 0.6) if i < 2 else 99]])
        car["tilt"] = [[0, ang], [t0 + 0.95, ang], [t0 + 1.1, 0]]
        mv(car, t0, t0 + 1.0, (bot, 0.0, Z), ease="linear")
        mv(car, t0 + 1.0, t0 + 2.6, (ends[i], 0.0, Z))
        e.sfx(t0, "whistle_go")
        e.sfx(t0 + 0.2, "roll")
        e.prop("shell", (ends[i] + 0.25, Z - 0.42), color=marks[i], appear=round(t0 + 3.4, 2))
        e.sfx(t0 + 3.4, "pop")
    # test 1
    e.act("sultan", 1.0, "point", 1.2, look=[-1.0, 0.3, Z], expr="determined")
    e.act("sultan", 2.4, "tap", 0.5)
    e.act("lulu", 3.5, "look", 2.0, look=[1.0, 0.1, Z])
    t = e.go("lulu", 5.8, (1.45, -0.1), face=0)
    e.act("lulu", t, "kneel", 1.2)
    e.act("sultan", t + 1.4, "think", 1.4, look=[-1.0, 0.3, Z])
    e.go("lulu", 8.5, (0.55, -0.35), face=-10)
    # test 2: change only the surface
    e.act("lulu", 10.4, "point", 1.2, look=[-1.0, 0.2, Z], expr="curious")
    e.caption(10.6, 13.4, "نغيّر شيئًا واحدًا فقط: السطح", y=0.2, size=0.06)
    e.go("sultan", 11.2, (-1.0, -0.05), face=0)
    e.act("sultan", 12.2, "place", 1.0)
    e.sfx(12.9, "clack")
    e.act("lulu", 14.6, "surprised", 1.1, look=[0.6, 0.1, Z])
    e.act("sultan", 16.4, "nod", 0.8)
    e.act("lulu", 17.6, "think", 1.4)
    # test 3: smooth again, steeper
    e.caption(20.6, 23.4, "والآن: المنحدر أعلى", y=0.2, size=0.06)
    e.act("sultan", 22.2, "place", 1.0)
    e.sfx(22.9, "clack")
    e.go("sultan", 23.2, (-0.6, -0.35), face=10)
    e.act("lulu", 25.4, "surprised", 1.0, look=[1.8, 0.1, Z])
    e.act("sultan", 25.6, "joy", 1.0)
    e.sfx(26.7, "tada")
    e.sparkle(26.7, (1.9, 0.4, Z), n=12)
    tf = 28.4
    e.caption(tf, tf + 3.6, "أملس + أعلى = أبعد ✔️", y=0.2, size=0.07)
    e.go("lulu", tf, (0.4, -0.35), face=-80)
    e.go("sultan", tf, (-0.45, -0.35), face=80)
    end = finale(e, tf + 1.2, look=[1.2, 0.1, Z])
    e.s["duration"] = round(end, 2)
    e.music(bpm=124, root=57, seed=121, lead="mallet", scale="mixo")
    at(e, 0, 2.4, -0.2, 0.75, 0.0, dist=4.2, h=1.2, side=0.0)
    for i in range(3):
        t0 = T[i]
        at(e, t0 - 0.6, t0 + 1.0, -1.0, 0.45, Z, dist=2.8, h=1.05, side=0.25)
        at(e, t0 + 1.0, t0 + 3.2, ends[i] - 0.35, 0.4, Z, dist=3.0, h=1.05, side=0.0)
    at(e, 6.2, 10.4, 0.6, 0.6, 0.0, dist=3.4, h=1.15, side=0.3)
    e.shot(10.4, 13.4, "close", "lulu")
    at(e, 17.2, 20.0, 0.1, 0.8, -0.2, dist=3.4, h=1.1, side=-0.1)
    at(e, 20.0, 23.4, -0.7, 0.6, 0.1, dist=3.0, h=1.1, side=0.2)
    at(e, 27.2, end, 0.0, 0.8, -0.2, dist=3.6, h=1.15, side=0.1)
    meta(e, title="سباق السيارة الشمسية | تجربة عادلة", title_en="The Solar Toy Car Race | A Fair Test",
         desc="سيارة لعبة شمسية تنزل منحدرًا. لولو وسلطان يغيّران شيئًا واحدًا في كل مرة: السطح الخشن يقصّر المسافة، "
              "والمنحدر الأعلى يطيلها. يضعان علامة عند كل نتيجة ويقارنان. تجربة علمية بلا كلام عن الاختبار العادل.",
         desc_en="A solar toy car rolls down a ramp. Lulu and Sultan change one thing each time: a rough surface shortens "
                 "the distance, a steeper ramp lengthens it. They mark each result and compare. A wordless fair-test experiment.",
         tags=["تجربة علمية", "سيارات", "منحدر"], tags_en=["fair test", "science experiment", "toy car"],
         lead="sultan", culture="A neighbourhood park; a home-made toy track",
         premise="which ramp makes the car go farthest?", hook="the car speeds down the ramp", goal="find what changes the distance",
         obstacle="changing two things at once would hide the answer", attempt="test surface, then slope, separately",
         resolution="smooth and steeper goes farthest; the car stops safely at a soft barrier",
         thumb_t=26.9, hashtags=TAGS_X + ["#تجارب_علمية"])
    return e.done()


EP2 = {"LS02": ls02, "LS03": ls03, "LS04": ls04, "LS06": ls06, "LS07": ls07, "LS08": ls08, "LS09": ls09,
       "LS10": ls10, "LS11": ls11, "LS12": ls12}
