"""عالم لولو وسلطان — episodes LS14–LS25 (same staging rules: the work object in front, the kids behind it facing the
camera, captions short and right-to-left, finales with the kids at least 0.8 m apart)."""
from __future__ import annotations

from episodes2 import TAGS_X, at, finale, meta, mv
from lsdsl import Ep

COLS = ["#e85d75", "#f2c14e", "#2f9e8f", "#5b7bd5"]


def meet(e: Ep, t, a="sultan", b="lulu", xa=-0.45, xb=0.45, z=-0.4) -> float:
    """Walk both kids to face each other for the finale; returns when both have arrived."""
    ta = e.go(a, t, (xa, z), face=90)
    tb = e.go(b, t, (xb, z), face=-90)
    return max(ta, tb) + 0.2


# ------------------------------------------------------------------ LS14
def ls14():
    e = Ep("LS14", age="9-10", dur=32, env="playroom", time="day", seed=141)
    X = 0.15  # the chain runs towards the camera (+z), so it fits the portrait frame
    e.kid("sultan", "play", (-0.45, -1.75), face=35)
    e.kid("lulu", "daily", (0.85, 0.15), face=-60)
    zs1, zs2 = [-1.5, -1.14, -0.78, -0.42, -0.06], [0.74, 1.1, 1.46]
    flag = e.prop("flag", (X + 0.4, 1.9), color="#f2994a", scale=0.7)
    e.prop("cardbox", (1.05, -0.75), w=0.5, h=0.28, d=0.4)
    extra = e.prop("domino", (1.05, -0.75), color=COLS[1])
    first = [e.prop("domino", (X, z), color=COLS[i % 4]) for i, z in enumerate(zs1)]
    g2 = [e.prop("domino", (X, z), color=COLS[(i + 2) % 4]) for i, z in enumerate(zs2)]
    gap = [X, 0.3, 0.34]
    e.caption(0.3, 2.4, "سلسلة الدومينو")
    e.act("sultan", 0.5, "determined", 1.2, look=[X, 0.3, -1.0])
    e.act("lulu", 0.6, "curious", 1.2, look=[X, 0.3, -0.6])
    tp1 = 2.2
    e.act("sultan", tp1, "push", 0.7)
    for i, d in enumerate(first):
        tt = tp1 + 0.4 + 0.28 * i
        d["topple"] = round(tt, 3)
        e.sfx(tt, "clack")
    ts = tp1 + 0.4 + 0.28 * 4 + 0.5
    e.act("sultan", ts, "surprised", 1.1, look=gap)
    e.act("lulu", ts + 0.1, "surprised", 1.1, look=gap)
    e.caption(ts + 0.8, ts + 3.2, "الفجوة كبيرة!", y=0.2, size=0.08)
    e.act("lulu", ts + 1.2, "point", 1.1, look=gap)
    e.act("sultan", ts + 1.4, "think", 1.4)
    tr = ts + 3.0  # reset the fallen ones and close the gap
    ta = e.go("sultan", tr, (-0.45, -0.85), face=75)
    second = []
    for i, (d, z) in enumerate(zip(first, zs1)):
        d["hide"] = round(ta + 0.1, 3)
        second.append(e.prop("domino", (X, z), color=COLS[i % 4], appear=round(ta + 0.5 + 0.3 * i, 3)))
    e.act("sultan", ta + 0.3, "place", 0.9)
    e.act("sultan", ta + 1.2, "place", 0.9)
    e.sfx(ta + 0.5, "pop")
    e.sfx(ta + 1.4, "pop")
    tl = e.fetch("lulu", tr + 0.2, extra, (0.95, -0.3, 180), (0.7, 0.34, -90), (X, 0.34))
    e.sfx(tl, "pop")
    e.caption(tl + 0.2, tl + 2.4, "مسافة أقصر ✔️", y=0.2, size=0.08)
    e.go("lulu", tl + 0.1, (0.85, 0.15), face=-60)
    tb = e.go("sultan", ta + 2.2, (-0.45, -1.75), face=35)
    tp = max(tb, tl + 1.2) + 0.5
    e.act("sultan", tp, "push", 0.7)
    for k, d in enumerate(second + [extra] + g2):
        tt = tp + 0.4 + 0.28 * k
        d["topple"] = round(tt, 3)
        e.sfx(tt, "clack")
    tfl = tp + 0.4 + 0.28 * 8 + 0.3
    flag["wobble"] = [round(tfl, 3)]
    e.sfx(tfl, "tada")
    e.sparkle(tfl, (X + 0.5, 0.7, 1.9), n=12)
    e.act("lulu", tfl + 0.2, "joy", 1.2)
    e.act("sultan", tfl + 0.3, "cheer", 1.4)
    e.caption(tfl + 0.4, tfl + 3.0, "وصلت إلى الراية! 🎉", y=0.2, size=0.08)
    tw = meet(e, tfl + 1.8, xa=-0.95, xb=-0.1, z=0.35)
    end = finale(e, tw, look=[X + 0.4, 0.6, 1.9])
    e.s["duration"] = round(end, 2)
    e.music(bpm=104, root=60, seed=141, lead="mallet", scale="major6")
    at(e, 0, tp1 + 0.3, 0.0, 0.5, -0.7, dist=3.6, h=1.3, side=-0.35)
    at(e, tp1 + 0.3, ts, X, 0.3, -0.6, dist=3.0, h=1.0, side=-0.4)
    at(e, ts, tr, 0.3, 0.6, -0.2, dist=3.4, h=1.2, side=-0.3)
    at(e, tr, tb, 0.2, 0.5, -0.4, dist=3.9, h=1.4, side=-0.3)
    at(e, tb, tp + 0.4, -0.2, 0.6, -1.3, dist=2.8, h=1.15, side=-0.35)
    at(e, tp + 0.4, tfl + 0.2, X, 0.35, 0.0, dist=4.0, h=1.2, side=-0.45)
    at(e, tfl + 0.2, tw, X + 0.4, 0.6, 1.6, dist=2.5, h=1.1, side=-0.25)
    at(e, tw, end, -0.4, 0.8, 0.6, dist=3.0, h=1.1, side=0.15)
    meta(e, title="سلسلة الدومينو | كيف نسد الفجوة؟", title_en="The Domino Chain | How Do We Close the Gap?",
         desc="سلطان يدفع أول قطعة… لكن السلسلة تتوقف عند فجوة كبيرة! تلاحظ لولو أن المسافة أطول من القطعة، "
              "فتضيف قطعة في المكان المناسب. المحاولة الثانية تصل حتى الراية الصغيرة. قصة بلا كلام عن الملاحظة والتجربة.",
         desc_en="Sultan pushes the first domino… but the chain stops at a big gap! Lulu notices the gap is longer than a "
                 "domino and adds one in the right place. The second try reaches the little flag. A wordless story about "
                 "observing and trying again.",
         tags=["دومينو", "تجربة علمية", "تفكير هندسي"], tags_en=["domino chain", "cause and effect", "STEM for kids"],
         lead="sultan", culture="A modern Saudi family playroom; a small made-up flag (not a real one)",
         premise="a domino chain stops halfway", hook="dominoes fall one after another", goal="reach the little flag",
         obstacle="a gap wider than a domino", attempt="reset the chain and add a domino in the gap",
         resolution="the whole chain falls and the flag waves", thumb_t=round(tfl + 0.3, 2), hashtags=TAGS_X + ["#دومينو"])
    return e.done()


# ------------------------------------------------------------------ LS15
def ls15():
    e = Ep("LS15", age="5-8", dur=29, env="garden", time="day", seed=151)
    e.kid("lulu", "daily", (-0.5, -0.3), face=10)
    e.kid("sultan", "explore", (-1.3, -0.35), face=25)
    e.adult("uncle", "uncle", (3.4, -0.9), face=-90)
    e.creature("b", "bird", (1.35, 0.55), face=-70, perch=True)
    house = e.prop("birdhouse", (0.35, 0.1), scale=0.85)
    e.prop("tree", (2.6, -1.7), s=0.9)
    e.prop("cardbox", (1.45, -0.75), w=0.55, h=0.3, d=0.4)
    e.caption(0.3, 2.4, "بيت للعصفور")
    e.sfx(0.5, "chirp")
    e.go("b", 0.8, (1.15, 0.65), face=-80, dur=0.5)
    e.go("b", 1.8, (1.3, 0.5), face=60, dur=0.5)
    e.act("lulu", 1.2, "curious", 1.4, look=[1.2, 0.2, 0.6])
    e.act("sultan", 1.5, "curious", 1.3, look=[1.2, 0.2, 0.6])
    e.go("b", 3.0, (2.45, -1.45), face=30, y=1.75, dur=1.4)
    e.sfx(3.0, "whoosh")
    e.act("lulu", 3.4, "sad", 1.2, look=[2.4, 1.8, -1.4])
    e.act("lulu", 4.8, "pointUp", 1.1, expr="happy")
    e.sfx(4.9, "chime")
    e.act("sultan", 5.2, "nod", 1.0)
    tu = e.go("uncle", 4.6, (1.3, -0.45), face=-60)
    e.act("uncle", tu + 0.1, "wave", 1.0, expr="happy")
    tb = tu + 1.3
    tl = e.go("lulu", tb - 1.0, (-0.2, -0.1), face=25)
    e.go("sultan", tb - 0.9, (-0.85, -0.2), face=30)
    e.caption(tb + 0.2, tb + 2.6, "الأدوات مع الكبار 🔨", y=0.2, size=0.075)
    e.act("uncle", tb, "tap", 2.0)
    e.act("uncle", tb + 2.2, "tap", 2.0)
    build = [tb + 0.3, tb + 1.3, tb + 2.5, tb + 3.1, tb + 4.4]
    house["build"] = [round(x, 3) for x in build]
    for x in build[:4]:
        e.sfx(x, "tick")
    e.sfx(build[4], "pop")
    e.act("sultan", tb + 0.9, "place", 0.9)
    e.act("sultan", tb + 2.1, "place", 0.9)
    e.act("lulu", max(tl, tb + 3.6), "place", 1.0)
    td = tb + 5.0
    e.sparkle(td, (0.35, 1.25, 0.2), n=12)
    e.sfx(td, "sparkle")
    e.act("lulu", td + 0.2, "joy", 1.2)
    e.act("sultan", td + 0.3, "clap", 1.2)
    e.go("lulu", td + 1.4, (-0.55, -0.35), face=15)
    e.go("sultan", td + 1.4, (-1.35, -0.3), face=25)
    e.go("uncle", td + 1.4, (1.45, -0.55), face=-35)
    tbr = td + 2.6
    e.go("b", tbr, (0.35, 0.38), face=0, y=0.86, dur=2.0)
    e.sfx(tbr + 0.3, "whoosh")
    e.sfx(tbr + 2.2, "chirp")
    e.act("lulu", tbr + 2.1, "surprised", 1.0, look=[0.35, 0.95, 0.4])
    e.act("sultan", tbr + 2.2, "happy", 1.4, look=[0.35, 0.95, 0.4])
    e.act("uncle", tbr + 2.3, "nod", 1.2)
    e.caption(tbr + 2.5, tbr + 5.4, "صار للعصفور بيت 🏠", y=0.2, size=0.08)
    e.act("lulu", tbr + 3.3, "proud", 1.8, look=[0.35, 0.95, 0.4])
    e.act("sultan", tbr + 3.4, "proud", 1.8, look=[0.35, 0.95, 0.4])
    e.act("lulu", tbr + 5.2, "wave", 1.2, expr="happy")
    e.act("sultan", tbr + 5.3, "wave", 1.2, expr="happy")
    end = tbr + 6.6
    e.s["duration"] = round(end, 2)
    e.music(bpm=88, root=62, seed=151, lead="flute", scale="penta")
    at(e, 0, 3.0, 0.9, 0.35, 0.4, dist=2.6, h=0.8, side=0.15)
    at(e, 3.0, tu, 0.6, 1.0, -0.6, dist=4.5, h=1.3, side=-0.1)
    at(e, tu, tb + 2.4, 0.35, 0.9, -0.1, dist=4.0, h=1.4, side=0.15)
    at(e, tb + 2.4, td + 1.0, 0.3, 1.05, 0.0, dist=3.0, h=1.3, side=-0.15)
    at(e, td + 1.0, tbr + 2.0, 0.5, 1.0, -0.3, dist=4.5, h=1.4, side=0.1)
    at(e, tbr + 2.0, tbr + 4.0, 0.35, 0.95, 0.3, dist=1.9, h=1.15, side=0.1)
    at(e, tbr + 4.0, end, 0.0, 0.9, -0.1, dist=4.2, h=1.3, side=-0.05)
    meta(e, title="بيت للعصفور الصغير | نبنيه مع العم", title_en="A Home for the Little Bird | Building with Uncle",
         desc="عصفور صغير يبحث عن مكان يرتاح فيه. لولو تخطر لها فكرة: نبني له بيتًا! العم يستخدم الأدوات، "
              "ولولو وسلطان يركّبان القطع الخفيفة… ثم يعود العصفور ويقف على بيته الجديد. قصة بلا كلام عن الرفق والتعاون.",
         desc_en="A little bird is looking for a place to rest. Lulu has an idea: let's build it a home! Uncle handles the "
                 "tools while Lulu and Sultan fit the light parts… and the bird comes back to its new house. A wordless "
                 "story about kindness and teamwork.",
         tags=["عصفور", "بيت الطيور", "تعاون"], tags_en=["birdhouse", "kindness to animals", "teamwork"],
         lead="lulu", culture="A family garden; a fictional uncle helps with the tools",
         premise="a bird has nowhere to rest", hook="a little bird hops on the grass", goal="build it a small house",
         obstacle="building needs tools", attempt="the uncle uses the tools, the kids fit the light parts",
         resolution="the bird perches on its new house", thumb_t=round(tbr + 2.6, 2), hashtags=TAGS_X + ["#عصفور"])
    return e.done()


# ------------------------------------------------------------------ LS16
def ls16():
    e = Ep("LS16", age="9-10", dur=35, env="playroom", time="day", seed=161)
    e.kid("lulu", "kaftan", (0.55, -0.4), face=-10)
    e.kid("sultan", "play", (-0.55, -0.4), face=10)
    Z = 0.45
    slot = [-0.75, -0.25, 0.25, 0.75]  # screen left to right
    chars = ["س", "ل", "ا", "م"]
    pile = [(0.35, 1.0), (-0.55, 0.92), (0.95, 1.08), (-0.1, 0.82)]
    L = [e.prop("letter", p, ch=c, appear=round(0.35 + 0.3 * i, 3)) for i, (c, p) in enumerate(zip(chars, pile))]
    for i in range(4):
        e.sfx(0.35 + 0.3 * i, "pop")
    e.caption(0.3, 2.4, "لغز الحروف")
    e.act("lulu", 1.8, "curious", 1.2, look=[0.2, 0.2, 0.95])
    e.act("lulu", 3.0, "point", 1.0, look=[0.2, 0.2, 0.95])
    e.caption(3.0, 5.2, "نكوّن كلمة!", y=0.2, size=0.08)
    e.act("sultan", 3.3, "determined", 1.2)
    e.go("lulu", 4.6, (1.3, -0.5), face=-35)
    t = 5.2  # Sultan lines them up left-to-right: the wrong way for Arabic
    for i in range(4):
        t = e.go("sultan", t, (slot[i], -0.05), face=0, dur=0.5)
        e.act("sultan", t, "place", 0.9)
        mv(L[i], t + 0.2, t + 0.9, (slot[i], Z), arc=0.35)
        e.sfx(t + 0.9, "clack")
        t += 1.0
    e.go("sultan", t, (-0.55, -0.4), face=10)
    tl = e.go("lulu", t, (0.55, -0.4), face=-10)
    tr1 = tl + 0.5
    for i in range(4):  # Lulu reads from the right
        L[3 - i]["wobble"] = [round(tr1 + 0.45 * i, 3)]
    e.act("lulu", tr1, "point", 1.6, look=[0.0, 0.3, Z])
    e.caption(tr1 + 1.9, tr1 + 4.2, "مالس؟ 🤔", y=0.2, size=0.09)
    e.act("lulu", tr1 + 2.0, "shrug", 1.2)
    e.act("sultan", tr1 + 2.2, "think", 1.4)
    e.sfx(tr1 + 2.0, "boing")
    ti = tr1 + 4.2
    e.act("lulu", ti, "pointUp", 1.0, expr="happy")
    e.sfx(ti + 0.1, "chime")
    e.caption(ti + 0.3, ti + 3.0, "العربية تُقرأ من اليمين ⬅️", y=0.2, size=0.075)
    ts1 = e.go("lulu", ti + 1.1, (0.05, -0.02), face=0) + 0.1
    e.act("lulu", ts1, "place", 1.2)
    mv(L[0], ts1 + 0.2, ts1 + 1.2, (slot[3], Z), arc=0.55)
    mv(L[3], ts1 + 0.2, ts1 + 1.2, (slot[0], Z), arc=0.25)
    e.sfx(ts1 + 0.2, "whoosh")
    ts2 = e.go("sultan", ti + 1.6, (-0.6, -0.08), face=10) + 1.2
    ts2 = max(ts2, ts1 + 1.5)
    e.act("sultan", ts2, "place", 1.2)
    mv(L[1], ts2 + 0.2, ts2 + 1.2, (slot[2], Z), arc=0.5)
    mv(L[2], ts2 + 0.2, ts2 + 1.2, (slot[1], Z), arc=0.25)
    e.sfx(ts2 + 0.2, "whoosh")
    e.go("lulu", ts2 + 1.3, (0.55, -0.4), face=-10)
    e.go("sultan", ts2 + 1.3, (-0.55, -0.4), face=10)
    tr = ts2 + 2.6  # now س ل ا م reads right to left
    order = [L[0], L[1], L[2], L[3]]
    for i, p in enumerate(order):
        p["wobble"] = p.get("wobble", []) + [round(tr + 0.45 * i, 3)]
        e.sfx(tr + 0.45 * i, "chime")
    e.act("lulu", tr, "point", 1.8, look=[0.0, 0.3, Z])
    e.caption(tr + 1.9, tr + 4.4, "سلام", y=0.2, size=0.12)
    e.sparkle(tr + 1.9, (0.0, 0.7, Z), n=12)
    e.sfx(tr + 1.9, "tada")
    e.act("lulu", tr + 2.0, "joy", 1.2)
    e.act("sultan", tr + 2.1, "cheer", 1.4)
    e.caption(tr + 4.5, tr + 7.3, "سلام = تحية وأمان 🤝", y=0.2, size=0.08)
    e.act("lulu", tr + 4.6, "wave", 1.4, expr="happy")
    e.act("sultan", tr + 4.7, "wave", 1.4, expr="happy")
    tf = meet(e, tr + 6.3, z=-0.45)
    end = finale(e, tf, look=[0.0, 0.3, Z])
    e.s["duration"] = round(end, 2)
    e.music(bpm=96, root=59, seed=161, lead="pluck", scale="mixo")
    at(e, 0, 3.0, 0.15, 0.35, 0.8, dist=2.8, h=1.3, side=0.1)
    at(e, 3.0, 5.2, 0.0, 0.6, 0.1, dist=3.6, h=1.2, side=-0.1)
    at(e, 5.2, tr1, 0.0, 0.45, 0.25, dist=3.6, h=1.3, side=0.15)
    at(e, tr1, ti, 0.0, 0.4, Z, dist=3.2, h=1.25, side=-0.1)
    e.shot(ti, ti + 1.1, "close", "lulu")
    at(e, ti + 1.1, tr, 0.0, 0.5, 0.2, dist=3.4, h=1.3, side=0.1)
    at(e, tr, tr + 4.5, 0.0, 0.4, Z, dist=3.2, h=1.25, side=0.0)
    at(e, tr + 4.5, end, 0.0, 0.7, 0.0, dist=3.4, h=1.15, side=-0.1)
    meta(e, title="لغز الحروف العربية | كلمة سلام", title_en="The Arabic Letter Mystery | The Word Salam",
         desc="أربعة حروف متفرقة: س ل ا م. يرتبها سلطان من اليسار فتُقرأ «مالس»! تتذكر لولو أن العربية تُقرأ من اليمين، "
              "فيبدّلان الحروف لتظهر كلمة «سلام» — تحية وأمان. قصة بلا كلام عن القراءة العربية.",
         desc_en="Four loose letters: س ل ا م. Sultan lines them up from the left and they read «مالس»! Lulu remembers that "
                 "Arabic is read from the right, so they swap them to make «سلام» (salam): a greeting of peace. "
                 "A wordless story about reading Arabic.",
         tags=["حروف عربية", "تعلم القراءة", "سلام"], tags_en=["Arabic letters", "learn Arabic", "reading right to left"],
         lead="lulu", culture="Arabic letters and the greeting salam", premise="letters must make a word",
         hook="letter blocks pop up", goal="make a real word", obstacle="lined up left-to-right it reads wrong",
         attempt="read again from the right and swap the letters", resolution="the word سلام and its meaning",
         thumb_t=round(tr + 2.4, 2), hashtags=TAGS_X + ["#حروف_عربية"])
    return e.done()


# ------------------------------------------------------------------ LS17
def ls17():
    e = Ep("LS17", age="5-8", dur=25, env="playroom", time="day", seed=171)
    e.kid("lulu", "daily", (-0.45, -0.45), face=10)
    e.kid("sultan", "play", (0.45, -0.45), face=-10)
    e.prop("mat", (0, 0.45), w=2.2, d=1.3, color="#fff3d6")
    boat = {"strokes": [
        {"pts": [[60, 130], [196, 130], [170, 170], [86, 170], [60, 130]], "color": "#8a5a3a", "w": 8, "fill": "#c58b5a"},
        {"pts": [[128, 125], [128, 30]], "color": "#5d4037", "w": 7},
        {"pts": [[134, 35], [134, 118], [190, 118], [134, 35]], "color": "#2f9e8f", "w": 6, "fill": "#7fd3c7"},
        {"pts": [[40, 40], [52, 30], [64, 40], [52, 52], [40, 40]], "color": "#f2c14e", "w": 7, "fill": "#f2c14e"}],
        "keys": [[0, 1]]}
    e.prop("easel", (1.45, -0.75), rot=-25, draw=boat)
    hull = e.prop("shape", (-0.85, 0.95), shape="rect", size=0.22, flat=True, color="#c58b5a")
    mast = e.prop("shape", (0.95, 0.95), shape="rect", size=0.12, flat=True, color="#5d4037", rot=90)
    sail = e.prop("shape", (0.6, 1.0), shape="tri", size=0.22, flat=True, color="#2f9e8f")
    sun = e.prop("shape", (-0.4, 1.05), shape="circ", size=0.13, flat=True, color="#f2c14e")
    e.caption(0.3, 2.4, "سجادة الأشكال")
    e.act("lulu", 0.6, "curious", 1.2, look=[0, 0, 0.9])
    e.act("sultan", 0.8, "curious", 1.2, look=[0, 0, 0.9])
    e.act("lulu", 2.4, "point", 1.1, look=[1.45, 1.1, -0.75])
    e.caption(2.6, 4.8, "نصنع قاربًا ⛵", y=0.2, size=0.08)
    e.act("sultan", 2.8, "nod", 1.0)
    t = e.go("lulu", 3.6, (-0.3, 0.05), face=0) + 0.1
    e.act("lulu", t, "place", 1.0)
    mv(hull, t + 0.2, t + 1.0, (0.0, 0.7), arc=0.3)
    e.sfx(t + 1.0, "pop")
    t2 = e.go("sultan", t + 0.4, (0.35, 0.1), face=0) + 0.1
    t2 = max(t2, t + 1.3)
    e.act("sultan", t2, "place", 1.0)
    mv(sail, t2 + 0.2, t2 + 1.0, (0.0, 0.98), arc=0.3)  # under the hull: the boat looks upside down
    e.sfx(t2 + 1.0, "boing")
    e.act("lulu", t2 + 1.3, "shake", 1.0)
    e.act("lulu", t2 + 2.4, "point", 1.1, look=[1.45, 1.1, -0.75])
    e.act("sultan", t2 + 2.5, "look", 1.2, look=[1.45, 1.1, -0.75])
    e.caption(t2 + 1.5, t2 + 3.8, "الشراع فوق ⬆️", y=0.2, size=0.08)
    t3 = t2 + 3.8
    e.act("sultan", t3, "place", 1.0, expr="happy")
    mv(sail, t3 + 0.2, t3 + 1.0, (0.06, 0.38), arc=0.3)
    e.sfx(t3 + 1.0, "pop")
    e.act("lulu", t3 + 0.6, "place", 1.0)
    mv(mast, t3 + 0.8, t3 + 1.6, (-0.06, 0.45), arc=0.3)
    e.sfx(t3 + 1.6, "pop")
    e.act("lulu", t3 + 1.8, "place", 1.0)
    mv(sun, t3 + 2.0, t3 + 2.8, (0.75, 0.2), arc=0.3)
    e.sfx(t3 + 2.8, "chime")
    tb = t3 + 3.2
    for p in (hull, mast, sail):
        p["wobble"] = [round(tb, 3), round(tb + 1.0, 3)]
    e.sparkle(tb, (0.0, 0.3, 0.6), n=12)
    e.sfx(tb, "tada")
    e.caption(tb + 0.2, tb + 2.6, "قارب! ⛵", y=0.2, size=0.1)
    e.act("lulu", tb + 0.2, "joy", 1.2)
    e.act("sultan", tb + 0.3, "cheer", 1.3)
    tf = meet(e, tb + 2.9, a="lulu", b="sultan", xa=-0.45, xb=0.45, z=-0.25)
    end = finale(e, tf, a="lulu", b="sultan", look=[0.0, 0.1, 0.6])
    e.s["duration"] = round(end, 2)
    e.music(bpm=100, root=65, seed=171, lead="mallet", scale="penta")
    at(e, 0, 2.4, 0.0, 0.2, 0.75, dist=2.7, h=1.9, side=0.05)
    at(e, 2.4, t, 0.5, 0.7, -0.2, dist=3.8, h=1.3, side=0.15)
    at(e, t, t2 + 1.3, 0.0, 0.25, 0.6, dist=2.9, h=1.9, side=-0.1)
    at(e, t2 + 1.3, t3, 0.2, 0.6, 0.0, dist=3.5, h=1.4, side=0.15)
    at(e, t3, tb, 0.05, 0.2, 0.6, dist=2.7, h=2.0, side=0.05)
    at(e, tb, end, 0.0, 0.5, 0.25, dist=3.3, h=1.6, side=-0.1)
    meta(e, title="سجادة الأشكال | نرتّبها قاربًا", title_en="The Shape Mat | Making a Boat",
         desc="على السجادة أشكال ملوّنة، وعلى اللوح رسمة قارب. يضع سلطان الشراع تحت القارب فيبدو مقلوبًا! "
              "تشير لولو إلى الرسمة، فيعيدان ترتيب الأشكال: الشراع فوق والشمس في الزاوية. قصة بلا كلام عن الأشكال والملاحظة.",
         desc_en="Colourful shapes on a mat and a boat drawing on the easel. Sultan puts the sail under the hull and the "
                 "boat looks upside down! Lulu points at the drawing and they rearrange: sail on top, sun in the corner. "
                 "A wordless story about shapes and looking closely.",
         tags=["أشكال", "تعلم الأشكال", "ألغاز أطفال"], tags_en=["shapes for kids", "shape puzzle", "preschool learning"],
         lead="lulu", culture="A family playroom", premise="shapes must match a boat drawing",
         hook="colourful shapes on a mat", goal="copy the boat from the easel", obstacle="the sail goes under the hull",
         attempt="compare with the drawing and move the sail up", resolution="a finished shape boat",
         thumb_t=round(tb + 0.4, 2), hashtags=TAGS_X + ["#أشكال"])
    return e.done()


# ------------------------------------------------------------------ LS18
def ls18():
    e = Ep("LS18", age="9-10", dur=35, env="beach", time="day", seed=181)
    e.kid("lulu", "explore", (-0.4, -0.35), face=10)
    e.kid("sultan", "explore", (0.4, -0.35), face=-10)
    e.adult("aunt", "aunt", (2.6, -1.0), face=-90)
    blue = e.prop("bin", (-1.45, -0.6), color="#5b7bd5")
    yellow = e.prop("bin", (1.45, -0.6), color="#f2c14e")
    bottle = e.prop("litter", (-0.55, 0.65), v=0, rot=30)
    paper = e.prop("litter", (0.7, 0.55), v=2)
    can = e.prop("litter", (0.1, 0.85), v=1, rot=-20)
    OFF = [0, -0.72, 0.12]
    gl = e.prop("grabber", (2.6, -1.0), carries=[{"who": "aunt", "t0": 0, "t1": None, "hand": "L", "off": [0.05, 0.3, 0.05]}])
    gs = e.prop("grabber", (2.6, -1.0), carries=[{"who": "aunt", "t0": 0, "t1": None, "hand": "R", "off": [-0.05, 0.3, 0.05]}])
    e.caption(0.3, 2.4, "شاطئ نظيف")
    e.sfx(0.4, "splash")
    e.act("lulu", 0.6, "sad", 1.4, look=[0.0, 0.0, 0.7])
    e.act("sultan", 0.9, "worried", 1.3, look=[0.0, 0.0, 0.7])
    ta = e.go("aunt", 1.6, (1.0, -0.55), face=-60)
    e.act("aunt", ta, "wave", 1.0, expr="happy")
    e.turn("lulu", ta, 60)
    e.turn("sultan", ta, 70)
    tg = ta + 1.3
    e.act("aunt", tg, "give", 1.0)
    gl["carries"][0]["t1"] = gs["carries"][0]["t1"] = round(tg + 0.5, 3)
    gl["carries"].append({"who": "lulu", "t0": round(tg + 0.5, 3), "t1": None, "hand": "R", "off": [0, 0.3, 0.06]})
    gs["carries"].append({"who": "sultan", "t0": round(tg + 0.6, 3), "t1": None, "hand": "R", "off": [0, 0.3, 0.06]})
    e.caption(tg + 0.3, tg + 2.8, "نلتقط بالملقط 🧤", y=0.2, size=0.08)
    e.go("aunt", tg + 1.2, (1.8, -0.9), face=-40)

    def grab(who, t, item, ipos, bin_, bpos):
        t = e.go(who, t, (ipos[0] + 0.05, ipos[1] - 0.45), face=0) + 0.1
        e.act(who, t, "pick", 0.9)
        item.setdefault("carries", []).append({"who": who, "t0": round(t + 0.5, 3), "t1": None, "hand": "R", "off": OFF})
        t = e.go(who, t + 1.0, (bpos[0] + (0.55 if bpos[0] < 0 else -0.55), bpos[1] + 0.1),
                 face=(-80 if bpos[0] < 0 else 80))
        e.act(who, t, "place", 0.9)
        item["carries"][-1]["t1"] = round(t + 0.45, 3)
        mv(item, t + 0.45, t + 0.8, (bpos[0], 0.9, bpos[1]), arc=0.15)
        item["hide"] = round(t + 0.8, 3)
        bin_["wobble"] = bin_.get("wobble", []) + [round(t + 0.8, 3)]
        e.sfx(t + 0.8, "pop")
        return t + 1.0

    t1 = grab("lulu", tg + 1.4, bottle, (-0.55, 0.65), blue, (-1.45, -0.6))
    e.caption(t1 - 0.2, t1 + 2.0, "قوارير وعلب ♻️", y=0.2, size=0.075)
    # Sultan heads to the wrong bin with paper; Lulu points him to the paper bin
    t = e.go("sultan", tg + 2.0, (0.75, 0.1), face=0) + 0.1
    e.act("sultan", t, "pick", 0.9)
    paper["carries"] = [{"who": "sultan", "t0": round(t + 0.5, 3), "t1": None, "hand": "R", "off": OFF}]
    tw = e.go("sultan", max(t + 1.0, t1 + 0.2), (-0.75, -0.45), face=-80)
    e.act("lulu", tw - 0.4, "shake", 0.9)
    e.act("lulu", tw + 0.5, "point", 1.2, look=[1.45, 0.6, -0.6])
    e.caption(tw + 0.3, tw + 2.6, "الورق هنا 📄", y=0.2, size=0.08)
    e.act("sultan", tw + 0.6, "surprised", 0.9)
    t = e.go("sultan", tw + 1.6, (0.9, -0.5), face=80)
    e.act("sultan", t, "place", 0.9)
    paper["carries"][0]["t1"] = round(t + 0.45, 3)
    mv(paper, t + 0.45, t + 0.8, (1.45, 0.9, -0.6), arc=0.15)
    paper["hide"] = round(t + 0.8, 3)
    yellow["wobble"] = [round(t + 0.8, 3)]
    e.sfx(t + 0.8, "pop")
    t3 = grab("lulu", tw + 2.4, can, (0.1, 0.85), blue, (-1.45, -0.6))
    tc = max(t3, t + 1.0) + 0.3
    e.sparkle(tc, (0.0, 0.3, 0.7), n=14)
    e.sfx(tc, "tada")
    e.caption(tc + 0.2, tc + 2.8, "الشاطئ نظيف! 🌊", y=0.2, size=0.08)
    e.act("aunt", tc + 0.2, "clap", 1.4)
    tf = meet(e, tc + 0.6, a="lulu", b="sultan", z=-0.1)
    end = finale(e, tf, a="lulu", b="sultan", look=[0.0, 0.3, 0.8])
    e.s["duration"] = round(end, 2)
    e.music(bpm=98, root=62, seed=181, lead="pluck", scale="major6")
    at(e, 0, ta, 0.0, 0.4, 0.2, dist=3.8, h=1.3, side=0.1)
    at(e, ta, tg + 1.4, 0.6, 0.9, -0.4, dist=3.6, h=1.3, side=0.15)
    at(e, tg + 1.4, t1, -0.8, 0.5, 0.0, dist=3.6, h=1.3, side=-0.1)
    at(e, t1, tw + 1.6, 0.0, 0.6, -0.1, dist=4.0, h=1.3, side=0.1)
    at(e, tw + 1.6, tc, 0.0, 0.6, -0.2, dist=4.3, h=1.35, side=-0.1)
    at(e, tc, end, 0.3, 0.8, -0.1, dist=3.8, h=1.2, side=0.1)
    meta(e, title="تنظيف الشاطئ | نفرز النفايات معًا", title_en="Beach Clean-Up | Sorting Rubbish Together",
         desc="على الشاطئ قارورة وعلبة وورقة. العمة تعطي لولو وسلطان ملقطين، فيجمعان النفايات دون لمسها باليد "
              "ويفرزانها: القوارير والعلب في الحاوية الزرقاء، والورق في الصفراء. قصة بلا كلام عن العناية بالشاطئ.",
         desc_en="A bottle, a can and some paper on the beach. Auntie hands Lulu and Sultan grabbers, so they pick up the "
                 "rubbish without touching it and sort it: bottles and cans in the blue bin, paper in the yellow one. "
                 "A wordless story about caring for the beach.",
         tags=["تنظيف الشاطئ", "فرز النفايات", "البيئة"], tags_en=["beach clean up", "recycling for kids", "sorting"],
         lead="lulu", culture="A sunny beach; a fictional aunt supervises with proper grabbers",
         premise="rubbish on the beach", hook="litter on clean sand", goal="clean and sort it",
         obstacle="paper nearly goes in the wrong bin", attempt="use grabbers and check the bin colour",
         resolution="a clean beach and sorted bins", thumb_t=round(tc + 0.4, 2), hashtags=TAGS_X + ["#بيئة"])
    return e.done()


# ------------------------------------------------------------------ LS19
def ls19():
    e = Ep("LS19", age="5-8", dur=27, env="courtyard", time="day", seed=191)
    e.kid("lulu", "daily", (-0.4, -0.45), face=10)
    e.kid("sultan", "thobe_plain", (0.45, -0.45), face=-10)
    e.prop("table", (0, 0.15), w=1.3, d=0.7, h=0.55)
    gift = e.prop("gift", (0.0, 0.61, 0.2), color="#e85d75", torn=0)
    e.adult("nb", "neighbor", (3.4, -0.4), face=-90)
    e.caption(0.3, 2.4, "هدية للجارة")
    e.act("lulu", 0.5, "sad", 1.5, look=[0.0, 0.7, 0.2])
    e.act("sultan", 0.7, "worried", 1.3, look=[0.0, 0.7, 0.2])
    e.act("lulu", 2.3, "point", 1.1, look=[2.5, 1.0, -0.4])
    e.act("sultan", 2.6, "think", 1.3)
    e.act("sultan", 4.0, "pointUp", 1.0, expr="happy")
    e.sfx(4.1, "chime")
    t = e.go("sultan", 4.9, (0.2, -0.2), face=-15) + 0.1
    e.act("sultan", t, "tap", 1.6)
    e.sfx(t + 0.4, "tick")
    e.sfx(t + 0.9, "tick")
    gift["fixAt"] = round(t + 1.3, 3)
    e.sparkle(t + 1.3, (0.0, 0.9, 0.2), n=10)
    e.sfx(t + 1.3, "sparkle")
    e.caption(t + 1.4, t + 3.4, "أصلحناها ✔️", y=0.2, size=0.08)
    e.act("lulu", t + 1.5, "joy", 1.2)
    e.go("sultan", t + 1.8, (0.55, -0.45), face=-10)
    tp = e.go("lulu", t + 2.4, (-0.05, -0.2), face=0) + 0.1
    tp = e.pickup(gift, "lulu", tp, hand="both")
    tn = e.go("nb", tp - 1.0, (1.75, -0.25), face=-90)
    tl = e.go("lulu", tp + 0.1, (1.05, -0.25), face=90)
    e.hold("lulu", tp - 0.2, tl + 0.1, "both")
    e.go("sultan", tp + 0.4, (0.6, -0.75), face=60)
    tg = max(tl, tn) + 0.2
    e.act("lulu", tg, "give", 1.0)
    gift["carries"][-1]["t1"] = round(tg + 0.5, 3)
    gift["carries"].append({"who": "nb", "t0": round(tg + 0.5, 3), "t1": None, "hand": "both"})
    e.act("nb", tg + 0.5, "hold", 2.4, ramp=0.25, expr="joy")
    e.sfx(tg + 0.6, "chime")
    e.sparkle(tg + 0.7, (1.4, 1.1, -0.25), n=12)
    e.caption(tg + 1.0, tg + 3.6, "العطاء يُسعد 💝", y=0.2, size=0.08)
    e.act("lulu", tg + 1.2, "happy", 1.6)
    e.act("sultan", tg + 1.3, "clap", 1.4)
    e.act("nb", tg + 3.0, "wave", 1.4, expr="happy")
    e.act("lulu", tg + 3.1, "wave", 1.4, expr="happy")
    e.act("sultan", tg + 3.2, "wave", 1.4, expr="happy")
    tf = meet(e, tg + 4.6, a="sultan", b="lulu", xa=0.15, xb=1.0, z=-0.55)
    end = finale(e, tf, look=[1.75, 1.2, -0.25])
    e.s["duration"] = round(end, 2)
    e.music(bpm=90, root=60, seed=191, lead="flute", scale="major6")
    at(e, 0, 2.3, 0.0, 0.7, 0.2, dist=2.6, h=1.2, side=0.1)
    at(e, 2.3, t, 0.3, 0.8, -0.2, dist=3.8, h=1.2, side=0.15)
    at(e, t, tp, 0.05, 0.75, 0.05, dist=2.8, h=1.2, side=-0.1)
    at(e, tp, tg, 0.9, 0.8, -0.3, dist=4.2, h=1.25, side=0.05)
    at(e, tg, tg + 3.0, 1.35, 1.0, -0.3, dist=3.0, h=1.3, side=0.15)
    at(e, tg + 3.0, end, 0.9, 0.9, -0.4, dist=3.9, h=1.25, side=-0.05)
    meta(e, title="هدية للجارة | نصلح العلبة الممزقة", title_en="A Gift for the Neighbour | Fixing a Torn Box",
         desc="علبة الهدية تمزّق غطاؤها! يصلحها سلطان بالشريط اللاصق، وتحملها لولو بحرص إلى الجارة اللطيفة. "
              "فرحة صغيرة تكبر حين نشاركها. قصة بلا كلام عن الكرم والجيرة.",
         desc_en="The gift box lid is torn! Sultan fixes it with tape and Lulu carefully carries it to their kind "
                 "neighbour. A small joy grows when we share it. A wordless story about kindness and good neighbours.",
         tags=["هدية", "الجيران", "الكرم"], tags_en=["gift for neighbour", "kindness", "sharing"],
         lead="sultan", culture="A Saudi home courtyard; a fictional neighbour", premise="a torn gift box",
         hook="the gift lid is open and torn", goal="give a nice gift", obstacle="the box is torn",
         attempt="tape it neatly", resolution="the neighbour receives it happily", thumb_t=round(tg + 1.1, 2),
         hashtags=TAGS_X + ["#هدية"])
    return e.done()


# ------------------------------------------------------------------ LS20
def ls20():
    e = Ep("LS20", age="9-10", dur=37, env="playroom", time="day", seed=201)
    e.kid("sultan", "explore", (-0.2, -0.4), face=0)
    e.kid("lulu", "daily", (1.1, -0.45), face=-25)
    MO = [0, -0.62, 0.2]
    mag = e.prop("magnet", (0, 0), scale=0.65, carry={"who": "sultan", "t0": 0, "t1": None, "hand": "R", "off": MO})
    woods = [e.prop("woodblock", p, rot=r) for p, r in (((-0.55, 0.45), 20), ((-0.3, 0.6), -15))]
    bolts = [e.prop("bolt", p, rot=r) for p, r in (((0.35, 0.5), 10), ((0.55, 0.62), -30))]
    box = e.prop("cardbox", (1.6, 0.3), w=0.5, h=0.25, d=0.4)
    e.caption(0.3, 2.4, "لغز المغناطيس")
    e.act("sultan", 0.5, "proud", 1.6)
    e.act("lulu", 0.8, "curious", 1.3, look=[-0.1, 0.4, 0.0])
    e.caption(2.6, 4.9, "أيّها ينجذب؟ 🧲", y=0.2, size=0.08)
    e.act("lulu", 2.7, "think", 1.3)
    e.act("lulu", 4.1, "point", 1.1, look=[-0.45, 0.1, 0.5])
    t = e.go("sultan", 4.6, (-0.45, 0.05), face=0) + 0.2
    e.hold("sultan", 0.0, 60.0)
    for w in woods:
        w["wobble"] = [round(t + 0.6, 3)]
    e.sfx(t + 0.6, "tick")
    e.act("sultan", t + 1.5, "shrug", 1.1)
    e.caption(t + 1.4, t + 3.6, "الخشب: لا ✖️", y=0.2, size=0.08)
    e.act("lulu", t + 1.6, "surprised", 1.0)
    t2 = e.go("sultan", t + 3.0, (0.45, 0.1), face=0) + 0.2
    for j, b in enumerate(bolts):
        b["carries"] = [{"who": "sultan", "t0": round(t2 + 0.4 + 0.15 * j, 3), "t1": None, "hand": "R",
                         "off": [(0.14 if j else -0.14), MO[1] + 0.22, MO[2]]}]
    e.sfx(t2 + 0.45, "clack")
    e.sfx(t2 + 0.6, "clack")
    e.act("sultan", t2 + 0.8, "surprised", 1.0)
    e.act("lulu", t2 + 0.9, "joy", 1.3)
    e.caption(t2 + 1.0, t2 + 3.3, "الحديد: نعم ✔️", y=0.2, size=0.08)
    e.sfx(t2 + 1.0, "chime")
    t3 = e.go("sultan", t2 + 2.4, (1.15, 0.15), face=80) + 0.2
    e.act("lulu", t3 - 0.6, "point", 1.0, look=[1.6, 0.2, 0.3])
    for j, b in enumerate(bolts):  # Lulu slides them off into the box
        b["carries"][0]["t1"] = round(t3 + 0.3 + 0.3 * j, 3)
        mv(b, t3 + 0.3 + 0.3 * j, t3 + 0.75 + 0.3 * j, (1.55 + 0.1 * j, 0.26, 0.3), arc=0.1)
        e.sfx(t3 + 0.75 + 0.3 * j, "tick")
    e.go("lulu", t3 - 0.8, (1.5, -0.25), face=-40)
    e.act("lulu", t3 + 0.1, "pick", 0.9)
    box["wobble"] = [round(t3 + 1.1, 3)]
    tc = t3 + 1.6
    e.caption(tc, tc + 3.0, "المغناطيس يجذب الحديد", y=0.2, size=0.072)
    e.sparkle(tc, (1.4, 0.6, 0.3), n=10)
    e.sfx(tc, "tada")
    e.act("lulu", tc + 0.2, "proud", 1.6)
    e.act("sultan", tc + 0.3, "nod", 1.2)
    tf = meet(e, tc + 2.0, a="sultan", b="lulu", xa=0.35, xb=1.2, z=-0.3)
    end = finale(e, tf, look=[0.0, 0.2, 0.5])
    _ = mag
    e.s["duration"] = round(end, 2)
    e.music(bpm=94, root=57, seed=201, lead="pluck", scale="mixo")
    at(e, 0, 2.6, -0.1, 0.6, 0.0, dist=2.7, h=1.1, side=0.1)
    at(e, 2.6, 4.6, 0.3, 0.6, -0.1, dist=3.6, h=1.15, side=-0.1)
    at(e, 4.6, t2, -0.3, 0.35, 0.35, dist=2.8, h=1.0, side=0.1)
    at(e, t2, t3, 0.4, 0.4, 0.35, dist=2.6, h=1.0, side=-0.1)
    at(e, t3, tc + 2.0, 1.2, 0.6, 0.1, dist=3.2, h=1.15, side=0.15)
    at(e, tc + 2.0, end, 0.75, 0.8, -0.2, dist=3.4, h=1.15, side=0.05)
    meta(e, title="لغز المغناطيس | ماذا ينجذب؟", title_en="The Magnet Mystery | What Sticks?",
         desc="مغناطيس كبير ومكعبات خشب ومسامير حديد. تتوقع لولو أن الخشب سينجذب… فلا يتحرك! ثم تقفز مسامير الحديد إلى "
              "المغناطيس. النتيجة: المغناطيس يجذب الحديد ولا يجذب الخشب. قصة بلا كلام عن التجربة العلمية.",
         desc_en="A big magnet, wooden blocks and iron bolts. Lulu guesses the wood will stick… it doesn't move! Then the "
                 "iron bolts jump to the magnet. Result: magnets pull iron, not wood. A wordless science experiment.",
         tags=["مغناطيس", "تجربة علمية", "علوم للأطفال"], tags_en=["magnet experiment", "science for kids", "iron and wood"],
         lead="sultan", culture="A family playroom; a large toy magnet (no small magnets or batteries)",
         premise="which things does a magnet pull", hook="Sultan holds up a big magnet", goal="find what sticks",
         obstacle="the first guess (wood) is wrong", attempt="test the wood, then the iron",
         resolution="iron sticks, wood does not", thumb_t=round(t2 + 1.0, 2), hashtags=TAGS_X + ["#مغناطيس"])
    return e.done()


# ------------------------------------------------------------------ LS21
def ls21():
    e = Ep("LS21", age="5-8", dur=24, env="garden", time="golden", seed=211)
    e.kid("lulu", "daily", (0.35, -0.2), face=-10)
    e.kid("sultan", "play", (-0.45, -0.15), face=10)
    e.prop("ribbon", (0, 0), points=[[-2.0, -1.6], [-1.0, -1.7], [0.0, -1.75], [1.0, -1.7], [2.0, -1.6],
                                     [2.2, -0.6], [2.2, 0.5], [-2.2, 0.5], [-2.2, -0.6]])
    e.prop("bush", (-1.15, -0.85), color="#4f9a4a")
    e.prop("bush", (1.2, -0.85), color="#5fa85a")
    e.prop("tree", (0.1, -2.3), s=0.8)
    doll = e.prop("doll", (0, 0), carries=[{"who": "lulu", "t0": 0, "t1": None, "hand": "R"}])
    e.caption(0.3, 2.4, "الغميضة في الحديقة")
    e.act("lulu", 0.5, "happy", 1.2)
    e.hold("lulu", 0.0, 7.5)
    e.act("sultan", 0.8, "point", 1.4, look=[2.0, 0.3, -1.6])
    e.caption(2.5, 4.8, "نلعب داخل الأعلام 🚩", y=0.2, size=0.075)
    e.act("sultan", 4.6, "hide", 3.8)
    e.caption(5.0, 7.6, "١ … ٢ … ٣", y=0.2, size=0.09)
    for k in range(3):
        e.sfx(5.1 + 1.0 * k, "tick")
    t = e.go("lulu", 4.8, (1.2, -1.3), face=180) + 0.1
    t = e.put(doll, "lulu", t, (1.25, -1.2), pose="place")
    e.sfx(t, "sneak")
    tb = e.go("lulu", t + 0.1, (0.45, -0.1), face=-15)
    ts = max(tb, 8.6)
    e.act("sultan", ts, "look", 1.0, look=[-1.5, 0.6, -0.8])
    e.act("sultan", ts + 1.1, "look", 1.0, look=[1.5, 0.6, -0.8])
    tl = e.go("sultan", ts + 2.2, (-0.95, -0.45), face=180)
    e.act("sultan", tl, "peek", 1.2, side=-1)
    e.act("sultan", tl + 1.3, "shrug", 1.0)
    e.turn("sultan", tl + 1.3, 0)
    tc = tl + 2.4  # the clue: a little bell rings by the right bush
    e.sfx(tc, "bell")
    e.sparkle(tc, (1.2, 1.0, -0.9), n=8)
    e.act("lulu", tc - 0.2, "wink", 1.0)
    e.caption(tc + 0.2, tc + 2.4, "اسمع الجرس 🔔", y=0.2, size=0.08)
    e.act("sultan", tc + 0.3, "curious", 1.0, look=[1.2, 0.8, -0.9])
    tr = e.go("sultan", tc + 1.2, (1.0, -1.35), face=150) + 0.1
    tr = e.pickup(doll, "sultan", tr, "R")
    e.sfx(tr, "tada")
    e.go("sultan", tr + 0.1, (0.95, -0.2), face=-20)
    e.hold("sultan", tr - 0.2, tr + 6.0)
    e.act("sultan", tr + 1.5, "joy", 1.2)
    e.act("lulu", tr + 1.6, "laugh", 1.3)
    e.caption(tr + 1.6, tr + 3.8, "وجدتها! 🎉", y=0.2, size=0.09)
    tf = meet(e, tr + 2.6, a="lulu", b="sultan", xa=0.05, xb=0.95, z=-0.2)
    end = finale(e, tf, a="lulu", b="sultan", five=False, look=[0.5, 0.8, 0.4])
    e.s["duration"] = round(end, 2)
    e.music(bpm=108, root=64, seed=211, lead="mallet", scale="major6")
    at(e, 0, 2.5, 0.0, 0.7, -0.1, dist=3.0, h=1.15, side=0.1)
    at(e, 2.5, 4.8, 0.0, 0.6, -0.6, dist=5.2, h=1.8, side=0.0)
    at(e, 4.8, ts, 0.4, 0.6, -0.6, dist=3.9, h=1.3, side=0.15)
    at(e, ts, tc, -0.3, 0.7, -0.4, dist=3.7, h=1.2, side=-0.15)
    at(e, tc, tr + 1.4, 0.6, 0.7, -0.7, dist=3.8, h=1.25, side=0.15)
    at(e, tr + 1.4, end, 0.5, 0.8, -0.2, dist=3.3, h=1.15, side=0.05)
    meta(e, title="الغميضة في الحديقة | أين الدمية؟", title_en="Garden Hide and Seek | Where Is the Doll?",
         desc="لولو تخبّئ دميتها داخل حدود اللعب، وسلطان يعدّ حتى ثلاثة. يبحث خلف الشجيرة الأولى فلا يجدها… "
              "ثم يرنّ جرس صغير كدليل، فيجدها خلف الشجيرة الأخرى! قصة بلا كلام عن اللعب الآمن.",
         desc_en="Lulu hides her doll inside the play area while Sultan counts to three. He looks behind the first bush… "
                 "nothing! A little bell rings as a clue and he finds it behind the other bush. A wordless story about "
                 "safe play.",
         tags=["الغميضة", "ألعاب أطفال", "اللعب الآمن"], tags_en=["hide and seek", "kids games", "safe play"],
         lead="lulu", culture="A family garden with clear flag markers", premise="find the hidden doll",
         hook="Lulu holds her doll and smiles", goal="find where the doll is", obstacle="the first bush is empty",
         attempt="listen for the bell clue", resolution="the doll is found inside the play area",
         thumb_t=round(tr + 1.7, 2), hashtags=TAGS_X + ["#الغميضة"])
    return e.done()


# ------------------------------------------------------------------ LS22
def ls22():
    e = Ep("LS22", age="9-10", dur=40, env="moon", time="night", seed=221)
    e.kid("sultan", "space", (-0.55, -0.45), face=10)
    e.kid("lulu", "space", (0.6, -0.5), face=-10)
    rover = e.prop("rover", (-1.3, 0.45), rot=90, scale=0.7)
    e.prop("rock", (2.0, -1.4), scale=0.5)
    e.prop("rock", (-2.2, -1.6), scale=0.4)
    e.caption(0.3, 2.4, "مركبة سلطان القمرية")
    e.caption(2.5, 4.6, "قصة خيالية 🚀", y=0.2, size=0.08)
    e.act("sultan", 0.5, "proud", 1.6)
    e.act("lulu", 0.8, "curious", 1.3, look=[-1.3, 0.3, 0.45])
    e.act("sultan", 2.4, "point", 1.2, look=[1.5, 0.3, 0.45])
    mv(rover, 2.8, 4.6, (-0.35, 0.45), ease="linear")
    e.sfx(2.8, "roll")
    rover["stuck"] = [[4.6, 0], [4.9, 1], [99, 1]]
    e.sfx(4.8, "boing")
    e.act("sultan", 5.0, "surprised", 1.1, look=[-0.35, 0.3, 0.45])
    e.act("lulu", 5.2, "worried", 1.2, look=[-0.35, 0.3, 0.45])
    e.caption(5.3, 7.6, "علقت في الغبار!", y=0.2, size=0.08)
    e.act("sultan", 7.0, "think", 1.4)
    e.act("lulu", 7.4, "crouch", 1.4, look=[-0.35, 0.0, 0.45])
    e.act("lulu", 9.0, "pointUp", 1.0, expr="happy")
    e.sfx(9.1, "chime")
    e.caption(9.3, 11.6, "عجلات أعرض؟ 🛞", y=0.2, size=0.08)
    t = e.go("sultan", 9.6, (-0.75, 0.0), face=20) + 0.1
    tl = e.go("lulu", 9.6, (0.15, 0.0), face=-20) + 0.1
    tw = max(t, tl)
    e.act("sultan", tw, "place", 1.0)
    e.act("lulu", tw + 0.3, "place", 1.0)
    rover["swap"] = round(tw + 1.0, 3)
    rover["stuck"] = [[4.6, 0], [4.9, 1], [tw + 1.0, 1], [tw + 1.1, 0]]
    e.sparkle(tw + 1.0, (-0.35, 0.4, 0.45), n=12)
    e.sfx(tw + 1.0, "sparkle")
    e.go("sultan", tw + 1.4, (-0.55, -0.5), face=10)
    e.go("lulu", tw + 1.4, (0.6, -0.5), face=-10)
    td = tw + 2.6
    e.act("sultan", td, "point", 1.2, look=[1.5, 0.3, 0.45])
    mv(rover, td + 0.3, td + 3.0, (1.7, 0.45), ease="linear")
    e.sfx(td + 0.3, "slide_up")
    e.act("lulu", td + 1.4, "joy", 1.2)
    e.act("sultan", td + 1.6, "cheer", 1.4)
    e.caption(td + 1.2, td + 3.6, "انطلقت! ✨", y=0.2, size=0.09)
    tfc = td + 3.8
    e.caption(tfc, tfc + 3.6, "حقيقة: العجلات العريضة تغوص أقل", y=0.2, size=0.054)
    e.caption(tfc + 3.7, tfc + 7.0, "حقيقة: تربة القمر غبار ناعم", y=0.2, size=0.058)
    e.act("lulu", tfc + 0.4, "nod", 1.2)
    e.act("sultan", tfc + 0.6, "proud", 1.6)
    tf = meet(e, tfc + 2.6, z=-0.45)
    end = max(finale(e, tf, look=[1.7, 0.4, 0.45]), tfc + 7.2)
    e.s["duration"] = round(end, 2)
    e.music(bpm=84, root=55, seed=221, lead="flute", scale="minor_penta")
    at(e, 0, 2.5, -0.6, 0.6, 0.0, dist=3.5, h=1.2, side=0.15)
    at(e, 2.5, 5.0, -0.6, 0.35, 0.45, dist=3.0, h=0.95, side=-0.2)
    at(e, 5.0, 9.0, -0.2, 0.6, 0.0, dist=3.4, h=1.15, side=0.1)
    at(e, 9.0, tw + 1.4, -0.3, 0.45, 0.25, dist=2.9, h=1.2, side=-0.1)
    at(e, tw + 1.4, td + 0.3, 0.0, 0.6, 0.0, dist=3.8, h=1.2, side=0.1)
    at(e, td + 0.3, tfc, 0.6, 0.35, 0.45, dist=3.6, h=1.0, side=0.25)
    at(e, tfc, end, 0.4, 0.75, -0.1, dist=3.8, h=1.15, side=-0.05)
    meta(e, title="مركبة سلطان القمرية | لماذا علقت العجلات؟", title_en="Sultan's Moon Rover | Why Did the Wheels Stick?",
         desc="في قصة خيالية على القمر، تعلق مركبة سلطان في الغبار الناعم. تقترح لولو عجلات أعرض، فتنطلق المركبة! "
              "وفي النهاية نفرّق بين الخيال والحقيقة: العجلات العريضة تغوص أقل، وتربة القمر غبار ناعم.",
         desc_en="In a made-up moon story, Sultan's rover gets stuck in fine dust. Lulu suggests wider wheels and off it "
                 "goes! At the end we separate fiction from fact: wide wheels sink less, and moon soil is fine dust.",
         tags=["القمر", "الفضاء للأطفال", "علوم"], tags_en=["moon rover", "space for kids", "fact or fiction"],
         lead="sultan", culture="A fictional moon setting, clearly labelled as fiction", premise="a toy rover stuck in moon dust",
         hook="a rover on the moon", goal="drive across the dust", obstacle="small wheels sink",
         attempt="swap to wider wheels", resolution="the rover drives on; real facts are shown",
         thumb_t=round(td + 1.5, 2), hashtags=TAGS_X + ["#الفضاء"])
    return e.done()


# ------------------------------------------------------------------ LS23
def ls23():
    e = Ep("LS23", age="5-8", dur=29, env="courtyard", time="evening", seed=231)
    e.kid("lulu", "kaftan", (-0.45, -0.1), face=10)
    e.kid("sultan", "thobe", (0.45, -0.1), face=-10)
    e.adult("uncle", "uncle", (3.2, -0.6), face=-90)
    e.adult("aunt", "aunt", (-3.2, -0.6), face=90)
    lam = [e.prop("lantern", p, color=c) for p, c in (((-1.1, 0.35), "#e85d75"), ((1.1, 0.35), "#2f9e8f"),
                                                       ((-1.6, -0.9), "#f2c14e"), ((1.6, -0.9), "#5b7bd5"))]
    g = e.prop("garland", (0, 0), points=[[-1.4, 1.85, -1.1], [1.4, 1.85, -1.1]], n=11)
    e.caption(0.3, 2.4, "مفاجأة العيد")
    for i, p in enumerate(lam):
        p["lit"] = round(0.6 + 0.45 * i, 3)
        e.sfx(0.6 + 0.45 * i, "chime")
    e.act("lulu", 0.8, "joy", 1.3)
    e.act("sultan", 1.0, "happy", 1.3)
    tdrop = 3.6
    e.sfx(tdrop, "slide_down")
    e.act("lulu", tdrop + 0.3, "surprised", 1.1, look=[1.1, 1.0, -1.1])
    e.act("sultan", tdrop + 0.4, "surprised", 1.1, look=[1.1, 1.0, -1.1])
    t = e.go("sultan", tdrop + 1.6, (1.0, -0.6), face=180) + 0.1
    e.act("sultan", t, "jump", 1.0)
    e.sfx(t + 0.3, "boing")
    e.act("sultan", t + 1.2, "jump", 1.0)
    e.sfx(t + 1.5, "boing")
    e.turn("sultan", t + 2.3, 0)
    e.act("sultan", t + 2.4, "shrug", 1.0)
    e.caption(t + 0.4, t + 2.6, "عالية جدًا!", y=0.2, size=0.08)
    e.act("lulu", t + 2.6, "pointUp", 1.0, expr="happy")
    e.sfx(t + 2.7, "chime")
    tl = e.go("lulu", t + 3.4, (1.6, -0.2), face=90)
    e.act("lulu", tl, "wave", 1.0)
    tu = e.go("uncle", tl - 0.8, (2.0, -0.4), face=-120)
    tu = e.go("uncle", max(tu, tl) + 0.4, (1.25, -0.85), face=180)
    e.go("sultan", tu - 0.8, (0.45, -0.35), face=20)
    e.act("uncle", tu, "stretch", 1.6)
    tup = tu + 1.2
    g["endKeys"] = [[0, [1.4, 1.85]], [tdrop, [1.4, 1.85]], [tdrop + 0.5, [0.95, 0.55]], [tu, [0.95, 0.55]],
                    [tup, [1.4, 1.85]]]
    e.sfx(tup, "slide_up")
    e.caption(tup + 0.2, tup + 2.4, "رجعت الزينة ✔️", y=0.2, size=0.08)
    e.act("sultan", tup + 0.2, "clap", 1.3)
    e.act("lulu", tup + 0.3, "joy", 1.2)
    ta = e.go("aunt", tup - 0.5, (-1.3, -0.45), face=60)
    e.act("aunt", ta, "wave", 1.2, expr="happy")
    e.turn("uncle", tup + 1.4, -60)
    tf = meet(e, tup + 1.2, a="lulu", b="sultan", xa=-0.45, xb=0.45, z=-0.15)
    e.sparkle(tf, (0.0, 1.5, -0.6), n=16)
    e.sfx(tf, "tada")
    e.caption(tf + 0.2, tf + 3.4, "عيدكم مبارك ✨", y=0.2, size=0.09)
    end = finale(e, tf, a="lulu", b="sultan", look=[0.0, 1.6, -1.1])
    e.act("uncle", tf + 1.2, "cheer", 1.4)
    e.act("aunt", tf + 1.3, "clap", 1.4)
    e.s["duration"] = round(end, 2)
    e.music(bpm=100, root=62, seed=231, lead="pluck", scale="major6")
    at(e, 0, 3.4, 0.0, 1.0, -0.3, dist=4.2, h=1.35, side=0.1)
    at(e, 3.4, t, 0.6, 1.2, -0.6, dist=3.8, h=1.4, side=-0.1)
    at(e, t, tl, 0.7, 0.9, -0.6, dist=3.4, h=1.2, side=0.15)
    at(e, tl, tup + 1.2, 1.0, 1.25, -0.6, dist=4.2, h=1.45, side=-0.1)
    at(e, tup + 1.2, end, 0.0, 1.1, -0.5, dist=4.9, h=1.45, side=0.0)
    meta(e, title="مفاجأة العيد | نعلّق الزينة معًا", title_en="The Eid Surprise | Hanging Decorations Together",
         desc="لولو وسلطان يزيّنان فناء البيت للعيد بالفوانيس والأعلام الورقية. فجأة ينفك طرف الزينة! سلطان يقفز فلا يصل، "
              "فتطلب لولو مساعدة العم الذي يعيد تعليقها. وتأتي العائلة لتحتفل معًا. قصة بلا كلام عن فرحة العيد.",
         desc_en="Lulu and Sultan decorate the courtyard for Eid with lanterns and paper bunting. Suddenly one end comes "
                 "loose! Sultan jumps but can't reach, so Lulu asks Uncle, who hangs it back up. The family gathers to "
                 "celebrate. A wordless story about Eid joy.",
         tags=["العيد", "زينة العيد", "العائلة"], tags_en=["Eid for kids", "Eid decorations", "family"],
         lead="lulu", culture="A Saudi home courtyard on Eid evening; fictional cartoon family",
         premise="the Eid bunting falls", hook="lanterns light up one by one", goal="finish the decorations",
         obstacle="the bunting end is too high to reach", attempt="ask a grown-up for help instead of climbing",
         resolution="the bunting is back and the family celebrates", thumb_t=round(tf + 0.4, 2),
         hashtags=TAGS_X + ["#العيد"])
    return e.done()


# ------------------------------------------------------------------ LS24
def ls24():
    e = Ep("LS24", age="9-10", dur=36, env="souq", time="golden", seed=241)
    e.kid("lulu", "kaftan", (0.55, -0.4), face=-10)
    e.kid("sultan", "thobe", (-0.55, -0.4), face=10)
    e.prop("stall", (0, -1.4))
    xs = [1.25, 0.75, 0.25, -0.25, -0.75, -1.25]  # read right to left
    Z = 0.45
    RED, YEL, GRN = "#d63a3a", "#f2c14e", "#4caf50"
    for x in xs:
        e.prop("basket", (x, Z), scale=0.55)
    seq = [RED, YEL, GRN, RED, YEL]
    balls = [e.prop("ball", (x, 0.24, Z), r=0.13, colors=[c] * 4) for x, c in zip(xs, seq)]
    e.prop("cardbox", (-1.85, -0.3), w=0.55, h=0.3, d=0.45)
    red2 = e.prop("ball", (-1.75, 0.38, -0.3), r=0.13, colors=[RED] * 4)
    grn2 = e.prop("ball", (-1.95, 0.38, -0.3), r=0.13, colors=[GRN] * 4)
    e.caption(0.3, 2.4, "لغز نمط السوق")
    tr = 1.0
    for i, b in enumerate(balls):
        b["wobble"] = [round(tr + 0.45 * i, 3)]
        e.sfx(tr + 0.45 * i, "chime")
    e.act("lulu", 1.0, "point", 2.4, look=[0.0, 0.3, Z])
    e.caption(3.6, 6.0, "ما اللون التالي؟ 🤔", y=0.2, size=0.08)
    e.act("sultan", 3.8, "think", 1.3)
    e.act("sultan", 5.2, "nod", 0.9, expr="happy")
    t = e.go("sultan", 6.0, (-1.65, 0.05), face=-150) + 0.1
    t = e.pickup(red2, "sultan", t, "R")
    t = e.go("sultan", t + 0.1, (-1.25, -0.05), face=0) + 0.1
    e.hold("sultan", t - 1.2, t)
    t = e.put(red2, "sultan", t, (-1.25, 0.24, Z))
    e.sfx(t, "boing")
    e.act("lulu", t + 0.2, "shake", 1.0)
    e.caption(t + 0.3, t + 2.4, "ليس أحمر ✖️", y=0.2, size=0.08)
    e.act("sultan", t + 0.4, "shrug", 1.0)
    tc = t + 2.3  # Lulu counts the pattern in threes, from the right
    for k, b in enumerate(balls[:3]):
        b["wobble"].append(round(tc + 0.5 * k, 3))
        e.sfx(tc + 0.5 * k, "tick")
    for k, b in enumerate(balls[3:]):
        b["wobble"].append(round(tc + 1.8 + 0.5 * k, 3))
        e.sfx(tc + 1.8 + 0.5 * k, "tick")
    e.act("lulu", tc, "point", 2.8, look=[0.0, 0.3, Z])
    e.caption(tc + 0.2, tc + 3.4, "أحمر، أصفر، أخضر…", y=0.2, size=0.075)
    e.act("sultan", tc + 3.0, "pointUp", 1.0, expr="happy")
    e.sfx(tc + 3.1, "chime")
    t2 = tc + 3.8
    e.act("sultan", t2, "pick", 0.9)
    mv(red2, t2 + 0.3, t2 + 1.0, (-1.75, 0.38, -0.3), arc=0.25)
    tg = e.go("lulu", t2 - 1.4, (-1.5, -0.55), face=-110) + 0.1
    tg = max(tg, t2 + 0.6)
    tg = e.pickup(grn2, "lulu", tg, "R")
    tg = e.go("lulu", tg + 0.1, (-0.95, -0.05), face=-20) + 0.1
    e.hold("lulu", tg - 1.0, tg)
    tg = e.put(grn2, "lulu", tg, (-1.25, 0.24, Z))
    e.sfx(tg, "pop")
    e.sparkle(tg + 0.2, (-1.25, 0.4, Z), n=12)
    e.sfx(tg + 0.2, "tada")
    e.caption(tg + 0.3, tg + 2.8, "أخضر! ✔️", y=0.2, size=0.1)
    e.act("lulu", tg + 0.4, "joy", 1.2)
    e.act("sultan", tg + 0.5, "cheer", 1.4)
    tf = meet(e, tg + 1.8, a="sultan", b="lulu", xa=-0.45, xb=0.45, z=-0.4)
    end = finale(e, tf, look=[0.0, 0.3, Z])
    e.s["duration"] = round(end, 2)
    e.music(bpm=96, root=57, seed=241, lead="flute", scale="mixo")
    at(e, 0, 3.6, 0.0, 0.3, Z, dist=3.0, h=1.15, side=0.0)
    at(e, 3.6, 6.0, 0.0, 0.7, -0.1, dist=3.8, h=1.2, side=0.1)
    at(e, 6.0, t + 0.2, -1.1, 0.5, 0.1, dist=3.2, h=1.15, side=-0.15)
    at(e, t + 0.2, tc, -0.6, 0.6, 0.0, dist=3.3, h=1.15, side=0.1)
    at(e, tc, t2, 0.0, 0.3, Z, dist=3.1, h=1.2, side=0.0)
    at(e, t2, tg + 0.3, -1.1, 0.5, 0.0, dist=3.2, h=1.2, side=-0.15)
    at(e, tg + 0.3, end, -0.2, 0.6, 0.0, dist=3.6, h=1.15, side=0.05)
    meta(e, title="لغز نمط السوق | ما اللون التالي؟", title_en="The Market Pattern Puzzle | Which Colour Comes Next?",
         desc="في سوق خيالي مستوحى من جدة التاريخية، سلال بألوان تتكرر: أحمر، أصفر، أخضر… وسلة فارغة في الآخر! "
              "يضع سلطان الأحمر فلا يصح، فتعدّ لولو النمط من اليمين، ويضعان الأخضر. قصة بلا كلام عن الأنماط.",
         desc_en="In a made-up market inspired by historic Jeddah, baskets repeat colours: red, yellow, green… and the "
                 "last basket is empty! Sultan tries red, it doesn't fit; Lulu counts the pattern from the right and they "
                 "add green. A wordless story about patterns.",
         tags=["أنماط", "رياضيات للأطفال", "ألغاز"], tags_en=["pattern puzzle", "math for kids", "what comes next"],
         lead="lulu", culture="A fictional souq stall inspired by Al-Balad Jeddah; no shop or brand",
         premise="a colour pattern has a gap", hook="baskets light up one by one", goal="find the missing colour",
         obstacle="red is the wrong guess", attempt="count the pattern in threes from the right",
         resolution="green completes the pattern", thumb_t=round(tg + 0.5, 2), hashtags=TAGS_X + ["#أنماط"])
    return e.done()


# ------------------------------------------------------------------ LS25
def ls25():
    e = Ep("LS25", age="5-8", dur=28, env="park", time="golden", seed=251)
    e.kid("lulu", "daily", (-1.35, -0.25), face=60)
    e.kid("sultan", "play", (1.35, -0.25), face=-60)
    half_l = [[128, 22], [104, 76], [40, 80], [90, 116], [72, 180], [128, 146]]
    half_r = [[128, 22], [152, 76], [216, 80], [166, 116], [184, 180], [128, 146]]
    t0, t1 = 2.6, 6.2
    e.prop("easel", (-0.75, -0.55), rot=20,
           draw={"strokes": [{"pts": half_l + [half_l[0]], "color": "#e85d75", "w": 8, "fill": "#ffb3c6"}],
                 "keys": [[t0, 0], [t1, 1]]})
    e.prop("easel", (0.75, -0.55), rot=-20,
           draw={"strokes": [{"pts": half_r + [half_r[0]], "color": "#2f6fd6", "w": 8, "fill": "#a9cdf7"}],
                 "keys": [[t0 + 0.4, 0], [t1 + 0.4, 1]]})
    e.caption(0.3, 2.4, "نجمة الصداقة")
    e.act("lulu", 0.5, "happy", 1.3)
    e.act("sultan", 0.7, "wave", 1.2, expr="happy")
    e.act("lulu", t0, "draw", t1 - t0)
    e.act("sultan", t0 + 0.4, "draw", t1 - t0)
    e.sfx(t0, "slide_up")
    e.turn("lulu", t1 + 0.5, 100)
    e.turn("sultan", t1 + 0.6, -100)
    e.act("lulu", t1 + 0.8, "surprised", 1.1, look=[0.75, 1.15, -0.55])
    e.act("sultan", t1 + 0.9, "surprised", 1.1, look=[-0.75, 1.15, -0.55])
    e.caption(t1 + 1.0, t1 + 3.2, "نصف نجمة؟ 🤔", y=0.2, size=0.08)
    e.act("sultan", t1 + 2.2, "think", 1.2)
    e.act("lulu", t1 + 2.6, "pointUp", 1.0, expr="happy")
    e.sfx(t1 + 2.7, "chime")
    tc = t1 + 3.6  # cut-outs of both halves
    sl = e.prop("star", (0, 0), shape="starL", size=0.32, color="#ff8fb1", appear=round(tc, 3),
                carry={"who": "lulu", "t0": tc, "t1": None, "hand": "both", "off": [0, 0.05, 0.12]})
    sr = e.prop("star", (0, 0), shape="starR", size=0.32, color="#7fb2f0", appear=round(tc + 0.2, 3),
                carry={"who": "sultan", "t0": tc, "t1": None, "hand": "both", "off": [0, 0.05, 0.12]})
    e.sparkle(tc, (0.0, 0.9, -0.3), n=10)
    e.sfx(tc, "pop")
    ta = e.go("lulu", tc + 0.5, (-0.48, 0.15), face=90)
    tb = e.go("sultan", tc + 0.5, (0.48, 0.15), face=-90)
    e.hold("lulu", tc, ta + 0.6, "both")
    e.hold("sultan", tc, tb + 0.6, "both")
    tj = max(ta, tb) + 0.3
    e.act("lulu", tj, "place", 0.9)
    e.act("sultan", tj, "place", 0.9)
    sl["carry"]["t1"] = sr["carry"]["t1"] = round(tj + 0.45, 3)
    mv(sl, tj + 0.45, tj + 1.1, (0.0, 0.15), arc=0.1)
    mv(sr, tj + 0.45, tj + 1.1, (0.0, 0.15), arc=0.1)
    sl["glowAt"] = sr["glowAt"] = round(tj + 1.2, 3)
    e.sfx(tj + 1.2, "tada")
    e.sparkle(tj + 1.2, (0.0, 0.5, 0.15), n=16)
    for k, (x, y) in enumerate(((-1.2, 1.6), (1.1, 1.75), (-0.6, 2.0), (0.7, 1.95))):
        e.prop("paperstar", (x, y, -0.9), color=COLS[k], bob=True, appear=round(tj + 1.4 + 0.25 * k, 3))
    e.caption(tj + 1.4, tj + 4.0, "نجمة الصداقة ⭐", y=0.2, size=0.09)
    e.act("lulu", tj + 1.4, "joy", 1.2)
    e.act("sultan", tj + 1.5, "laugh", 1.3)
    e.go("lulu", tj + 2.8, (-0.5, -0.25), face=90)
    e.go("sultan", tj + 2.8, (0.5, -0.25), face=-90)
    end = finale(e, tj + 4.4, a="lulu", b="sultan", look=[0.0, 0.5, 0.15])
    e.s["duration"] = round(end, 2)
    e.music(bpm=92, root=64, seed=251, lead="mallet", scale="penta")
    at(e, 0, t0, 0.0, 0.9, -0.3, dist=4.0, h=1.25, side=0.0)
    at(e, t0, t0 + 1.8, -0.8, 1.05, -0.5, dist=2.6, h=1.25, side=0.2)
    at(e, t0 + 1.8, t1 + 0.5, 0.8, 1.05, -0.5, dist=2.6, h=1.25, side=-0.2)
    at(e, t1 + 0.5, tc, 0.0, 1.0, -0.4, dist=3.9, h=1.25, side=0.05)
    at(e, tc, tj + 1.2, 0.0, 0.7, 0.0, dist=3.6, h=1.15, side=0.1)
    at(e, tj + 1.2, tj + 3.6, 0.0, 0.55, 0.15, dist=2.4, h=0.95, side=0.0)
    at(e, tj + 3.6, end, 0.0, 0.8, -0.1, dist=3.6, h=1.2, side=-0.05)
    meta(e, title="نجمة الصداقة | نصفان يصنعان نجمة", title_en="The Friendship Star | Two Halves Make a Star",
         desc="ترسم لولو نصف نجمة وردية، ويرسم سلطان نصف نجمة زرقاء… كل واحد رسم نصفًا مختلفًا! "
              "يقصّان الرسمتين ويجمعانهما، فتصير نجمة واحدة لامعة. قصة بلا كلام عن الصداقة والعمل المشترك.",
         desc_en="Lulu draws half a pink star and Sultan draws half a blue one… each drew a different half! They cut them "
                 "out and join them into one shining star. A wordless story about friendship and making things together.",
         tags=["صداقة", "رسم للأطفال", "عمل جماعي"], tags_en=["friendship", "drawing for kids", "teamwork"],
         lead="sultan", culture="A city park at golden hour", premise="two halves of a drawing",
         hook="two easels side by side", goal="finish a star picture", obstacle="each drew only half",
         attempt="cut out both halves and bring them together", resolution="one shining friendship star",
         thumb_t=round(tj + 1.6, 2), hashtags=TAGS_X + ["#صداقة"])
    return e.done()


EP3 = {"LS14": ls14, "LS15": ls15, "LS16": ls16, "LS17": ls17, "LS18": ls18, "LS19": ls19, "LS20": ls20,
       "LS21": ls21, "LS22": ls22, "LS23": ls23, "LS24": ls24, "LS25": ls25}
