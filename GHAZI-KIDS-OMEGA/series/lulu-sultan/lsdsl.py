"""A small staging language for the Lulu & Sultan Shorts, compiled into the toon renderer's spec contract.

Episodes say *what happens* (walk here, pick that up, cut to a close-up); this module turns it into tracks, acts,
props, shots and sound events with explicit times. The two kids are referenced by role and outfit only: their
palette lives in the owner's private character bible (gitignored) and is merged in at build time.
"""
from __future__ import annotations

import math

WALK, RUN = 1.05, 2.1  # metres per second

ADULTS = {  # generic fictional adults: no real person, no likeness
    "uncle": {"type": "person", "adult": True, "outfit": "thobe", "hair": "short", "ghutra": "#ffffff", "seed": 5,
              "look": {"skin": "#d9a77f", "hair": "#2a2a2a", "iris": "#3b2a1e", "top": "#f2f2f2", "legs": "#f2f2f2", "shoes": "#6b4a32"}},
    "aunt": {"type": "person", "adult": True, "outfit": "abaya", "hair": "hijab", "seed": 9,
             "look": {"skin": "#e3b48e", "scarf": "#6d4c8a", "iris": "#3b2a1e", "top": "#2f2f3a", "legs": "#2f2f3a", "shoes": "#3a3a3a"}},
    "neighbor": {"type": "person", "adult": True, "outfit": "abaya", "hair": "hijab", "seed": 13,
                 "look": {"skin": "#d6a27a", "scarf": "#2f9e8f", "iris": "#3b2a1e", "top": "#3a3550", "legs": "#3a3550", "shoes": "#3a3a3a"}},  # noqa: E501
}


class Ep:
    def __init__(self, eid: str, *, age: str, dur: float, env: str, time: str = "day", **world):
        self.s = {"id": eid, "renderer": "toon", "series": "lulu-sultan", "age_band": age, "duration": dur,
                  "world": {"env": env, "time": time, **world}, "actors": {}, "tracks": {}, "acts": [], "props": [],
                  "shots": [], "sfx": [], "gaze": [], "captions": [], "score": True}
        self.pos: dict[str, tuple[float, float]] = {}
        self.free: dict[str, float] = {}

    # ---- cast
    def kid(self, who: str, outfit: str, at, face: float = 0, **kw):
        self.s["actors"][who] = {"type": "kid", "who": who, "outfit": outfit, **kw}
        return self._place(who, at, face)

    def adult(self, aid: str, role: str, at, face: float = 0, **kw):
        self.s["actors"][aid] = {**ADULTS[role], **kw}
        return self._place(aid, at, face)

    def creature(self, aid: str, kind: str, at, face: float = 0, **kw):
        self.s["actors"][aid] = {"type": kind, **kw}
        return self._place(aid, at, face)

    def _place(self, aid, at, face):
        self.pos[aid] = (float(at[0]), float(at[1]))
        self.s["tracks"][aid] = [{"t": 0, "pos": list(self.pos[aid]), "face": face}]
        self.free[aid] = 0.0
        self.ys = getattr(self, "ys", {})
        self.ys[aid] = 0.0
        return self

    # ---- movement
    def go(self, who: str, t: float, to, *, face: float | None = None, dur: float | None = None, run: bool = False,
           y: float | None = None) -> float:
        """Walk (or run) from where `who` is to `to`, starting at t. Returns the arrival time."""
        x0, z0 = self.pos[who]
        d = math.hypot(to[0] - x0, to[1] - z0)
        dur = dur if dur is not None else max(0.5, d / (RUN if run else WALK))
        tr = self.s["tracks"][who]
        if t > tr[-1]["t"] + 1e-3:
            tr.append({"t": round(t, 3), "pos": [x0, z0], **({"y": self.ys[who]} if self.ys.get(who) else {})})
        k = {"t": round(t + dur, 3), "pos": [float(to[0]), float(to[1])]}
        if run:
            k["run"] = True
        if face is not None:
            k["face"] = face
        if y is not None:
            self.ys[who] = float(y)
        if self.ys.get(who):
            k["y"] = self.ys[who]
        tr.append(k)
        self.pos[who] = (float(to[0]), float(to[1]))
        return t + dur

    def turn(self, who: str, t: float, face: float, dur: float = 0.45):
        x, z = self.pos[who]
        self.s["tracks"][who].append({"t": round(t, 3), "pos": [x, z], **({"y": self.ys[who]} if self.ys.get(who) else {})})
        self.s["tracks"][who].append({"t": round(t + 0.02, 3), "pos": [x, z], "face": face, **({"y": self.ys[who]} if self.ys.get(who) else {})})  # noqa: E501
        return t + dur

    # ---- acting
    def act(self, who: str, t: float, do: str, dur: float = 1.0, **kw):
        self.s["acts"].append({"who": who, "t": round(t, 3), "dur": dur, "do": do, **kw})
        return t + dur

    def look(self, who: str, t0: float, t1: float, at):
        self.s["gaze"].append({"who": who, "t0": t0, "t1": t1, "at": at})

    def face(self, who: str, t0: float, t1: float, expr: str):
        self.s.setdefault("exprs", []).append({"who": who, "t0": t0, "t1": t1, "expr": expr})

    # ---- hands: pick up, hold while walking, put down / hand up
    def pickup(self, p: dict, who: str, t: float, hand: str = "R", pose: str = "pick", dur: float = 0.8) -> float:
        self.act(who, t, pose, dur)
        p.setdefault("carries", []).append({"who": who, "t0": round(t + dur * 0.5, 3), "t1": None, "hand": hand})
        return t + dur

    def put(self, p: dict, who: str, t: float, to, pose: str = "place", dur: float = 0.8, arc: float = 0.08,
            fly: float = 0.35) -> float:
        c = [c for c in p["carries"] if c["who"] == who and c["t1"] is None][-1]
        c["t1"] = round(t + dur * 0.5, 3)
        self.act(who, t, pose, dur)
        p.setdefault("moves", []).append({"t0": c["t1"], "t": round(c["t1"] + fly, 3), "to": list(to), "fromHand": who,
                                          "hand": c["hand"], "arc": arc})
        return t + dur

    def hold(self, who: str, t0: float, t1: float, hand: str = "R"):
        if t1 - t0 > 0.2:
            self.act(who, t0, "holdR" if hand == "R" else "hold", t1 - t0, ramp=0.25)

    def fetch(self, who: str, t: float, p: dict, src, dst, to, pose: str = "place", hand: str = "R") -> float:
        """Walk to src, pick p up, carry it to dst, put it at `to`. src/dst are (x, z, face). Returns end time."""
        t = self.go(who, t, src[:2], face=src[2]) + 0.1
        t = self.pickup(p, who, t, hand)
        t1 = self.go(who, t, dst[:2], face=dst[2])
        self.hold(who, t - 0.2, t1 + 0.1, hand)
        return self.put(p, who, t1 + 0.1, to, pose)

    # ---- world
    def prop(self, kind: str, at=None, **kw) -> dict:
        d = {"kind": kind, **kw}
        if at is not None:
            d["pos"] = list(at)
        self.s["props"].append(d)
        return d

    def sparkle(self, t: float, at, **kw):
        d = self.prop("sparkle", at, **kw)
        d["at"] = t
        return d

    def sfx(self, t: float, kind: str):
        self.s["sfx"].append({"t": round(t, 3), "kind": kind})

    def music(self, **m):
        self.s["music"] = m

    def caption(self, t0: float, t1: float, text: str, y: float = 0.2, size: float = 0.07):
        self.s["captions"].append({"t0": t0, "t1": t1, "text": text, "y": y, "size": size})

    # ---- camera: named shot types built on follow/fit
    def shot(self, t0: float, t1: float, kind: str, who=None, **kw):
        ids = [who] if isinstance(who, str) else (who or [])
        if kind == "wide":
            sh = {"fit": True}
        elif kind == "two":
            sh = {"rel": ids, "dist": 3.7, "h": 0.95, "lookH": 0.66, "fit": ids, "ang": 12}
        elif kind == "med":
            sh = {"rel": ids, "dist": 2.75, "h": 1.0, "lookH": 0.72, "ang": 18}
        elif kind == "close":
            sh = {"rel": ids, "dist": 1.85, "h": 1.02, "lookH": 0.88, "ang": 15, "still": True}
        elif kind == "at":  # aimed at a point: look=[x,y,z], from computed by distance, height, side
            lx, ly, lz = kw.pop("look")
            dist, h, side = kw.pop("dist", 2.2), kw.pop("h", ly + 0.35), kw.pop("side", 0.3)
            sh = {"look": [lx, ly, lz], "from": [lx + side, h, lz + dist]}
        else:
            raise ValueError(kind)
        sh.update(kw)
        sh.update({"t0": round(t0, 3), "t1": round(t1, 3), "type": kind})
        self.s["shots"].append(sh)

    # ---- metadata
    def meta(self, **m):
        self.s.update(m)

    def done(self) -> dict:
        s = self.s
        s["shots"].sort(key=lambda x: x["t0"])
        for a in s["tracks"].values():
            a.sort(key=lambda k: k["t"])
        return s
