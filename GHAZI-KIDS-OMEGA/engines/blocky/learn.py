"""Learning from the owner's real view data (Phase VI). Nothing here is estimated or invented.

The owner exports numbers after publishing, either:
  * the `views_template.csv` shipped in every batch ZIP, filled in (id, views, avg_view_pct, likes), or
  * a YouTube Studio "Content" export (CSV) - rows are matched to our videos by exact title (Arabic or English).
`python studio.py views import <file.csv>` stores them in data/blocky_performance.json with the import time.

What is learned: for each story feature (direction/template, world, hero, time of day, category) a shrunk mean of
a performance score, so a feature seen on one lucky video does not take over. Generation then leans toward
features that did better, while every direction keeps a floor share so new ideas are still tested.
"""
from __future__ import annotations

import csv
import json
import math
import time
from pathlib import Path

from engines.common import DATA, ROOT, load_json, save_json

PERF = DATA / "blocky_performance.json"
HISTORY = DATA / "blocky_history.json"
PRIOR_K = 3.0  # shrinkage: a feature needs a few videos before it moves far from the average
FEATURES = ("direction", "world", "hero", "time", "category")


def _num(x) -> float | None:
    if x is None:
        return None
    s = str(x).strip().replace(",", "").replace("%", "").replace("٫", ".")
    try:
        return float(s)
    except ValueError:
        return None


def known_videos(exports: Path | None = None) -> dict:
    """id -> metadata row, from every batch manifest on disk."""
    out = {}
    for man in sorted((exports or ROOT / "exports").glob("*/manifest.json")):
        for r in load_json(man).get("metadata", []):
            out[r["id"]] = r
    return out


def import_csv(path: Path, exports: Path | None = None) -> dict:
    vids = known_videos(exports)
    by_title = {}
    for vid, r in vids.items():
        for k in ("title", "title_en"):
            if r.get(k):
                by_title[r[k].strip()] = vid
    perf = load_json(PERF, {"videos": {}}) or {"videos": {}}
    matched, unmatched = 0, []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            low = {k.strip().lower(): v for k, v in row.items() if k}
            vid = (low.get("id") or "").strip()
            if not vid:
                title = (low.get("video title") or low.get("content") or low.get("title") or "").strip()
                vid = by_title.get(title, "")
            views = _num(low.get("views"))
            if not vid or views is None:
                if any(v for v in row.values()):
                    unmatched.append((low.get("video title") or low.get("title") or low.get("id") or "?")[:60])
                continue
            pct = _num(low.get("avg_view_pct") or low.get("average percentage viewed (%)") or low.get("average percentage viewed"))
            perf["videos"][vid] = {"views": views, "avg_view_pct": pct, "likes": _num(low.get("likes")),
                                   "imported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": Path(path).name}
            matched += 1
    save_json(PERF, perf)
    return {"matched": matched, "unmatched": unmatched[:20], "total_known": len(perf["videos"])}


def features_of(vid: str, hist: dict | None = None) -> dict:
    """Features from the story signature recorded at production (template|cast|biome|time|keys)."""
    hist = hist or load_json(HISTORY, {"videos": {}}) or {"videos": {}}
    sig = (hist.get("videos", {}).get(vid) or {}).get("signature", "")
    p = sig.split("|")
    if len(p) < 4:
        return {}
    cast = p[1].split(",")
    rec = hist["videos"][vid]
    return {"direction": p[0], "world": p[2], "time": p[3], "hero": rec.get("hero") or cast[0], "category": rec.get("category", "")}


def score(rec: dict) -> float:
    """log views, plus retention when given (a Short watched to the end is the strongest signal)."""
    s = math.log1p(rec["views"])
    if rec.get("avg_view_pct") is not None:
        s += rec["avg_view_pct"] / 25.0  # 100% watched = +4, about the weight of x50 views
    return s


def feature_scores() -> dict:
    perf = (load_json(PERF, {"videos": {}}) or {}).get("videos", {})
    hist = load_json(HISTORY, {"videos": {}}) or {"videos": {}}
    rows = [(features_of(v, hist), score(r)) for v, r in perf.items()]
    rows = [(f, s) for f, s in rows if f]
    if not rows:
        return {"n": 0, "mean": None, "features": {}}
    mean = sum(s for _, s in rows) / len(rows)
    out = {}
    for feat in FEATURES:
        groups = {}
        for f, s in rows:
            groups.setdefault(f.get(feat, ""), []).append(s)
        out[feat] = {k: {"n": len(v), "shrunk": round((sum(v) + PRIOR_K * mean) / (len(v) + PRIOR_K) - mean, 3)}
                     for k, v in groups.items() if k}
    return {"n": len(rows), "mean": round(mean, 3), "features": out}


def weights(feature: str, names: list[str], floor: float = 0.5, cap: float = 2.0) -> dict:
    """Multiplicative weights for generation; 1.0 everywhere until there is data."""
    fs = feature_scores()["features"].get(feature, {})
    return {n: max(floor, min(cap, math.exp(fs.get(n, {}).get("shrunk", 0.0)))) for n in names}


def report() -> str:
    fs = feature_scores()
    if not fs["n"]:
        return "No view data imported yet: every idea is still a hypothesis."
    lines = [f"Videos with real data: {fs['n']}"]
    for feat, vals in fs["features"].items():
        best = sorted(vals.items(), key=lambda kv: -kv[1]["shrunk"])[:3]
        lines.append(f"{feat}: " + ", ".join(f"{k} ({v['shrunk']:+.2f}, n={v['n']})" for k, v in best))
    return "\n".join(lines)


def write_template(day: str, rows: list[dict], out: Path) -> Path:
    """The CSV the owner fills in after publishing (shipped inside each batch ZIP)."""
    p = out / "views_template.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "title_en", "published_url", "views", "avg_view_pct", "likes"])
        for r in rows:
            w.writerow([r["id"], r["title"], r.get("title_en", ""), "", "", "", ""])
    return p


if __name__ == "__main__":
    print(json.dumps(feature_scores(), ensure_ascii=False, indent=1))
