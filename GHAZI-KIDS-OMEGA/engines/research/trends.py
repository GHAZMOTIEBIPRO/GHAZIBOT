"""Phase VII: market, trend and competitor study with the YouTube Data API v3 (public metadata only).

What it collects:
- search.list (100 units each) for story shapes we make, Arabic + global;
- videos.list chart=mostPopular (1 unit) per region and category, keeping Shorts-length videos only;
- channels.list (1 unit / 50) for subscriber counts.

What it does NOT do: download, watch or copy any video or thumbnail; estimate retention, CTR or income;
collect anything about viewers or children. Titles of other channels are analysed as words, never reused.
Raw rows expire after 30 days (youtube_scan.purge_expired); the direction prior expires with them.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import statistics
from collections import Counter

import requests

from engines.common import DATA, load_json, save_json
from engines.research.youtube_scan import RETENTION_DAYS, _get, _iso_seconds, _key_available

# segment -> our direction (None: context only), queries (region, relevanceLanguage, q)
SEGMENTS = {
    "chain_reaction": ("chain", [("US", "en", "domino chain reaction cartoon"), ("SA", "ar", "تفاعل متسلسل دومينو")]),
    "obstacle_race": ("course", [("US", "en", "obstacle course race cartoon"), ("SA", "ar", "سباق حواجز كرتون")]),
    "hide_and_seek": ("hideseek", [("US", "en", "hide and seek cartoon kids"), ("SA", "ar", "الغميضة كرتون اطفال")]),
    "surprise_box": ("guess", [("US", "en", "surprise box cartoon kids"), ("SA", "ar", "صندوق المفاجآت كرتون")]),
    "copy_dance": ("copycat", [("US", "en", "dance cartoon kids animation"), ("SA", "ar", "رقص كرتون اطفال")]),
    "magic_plant": ("grow", [("US", "en", "magic seed plant cartoon"), ("SA", "ar", "بذرة سحرية كرتون")]),
    "runaway_chase": ("chase", [("US", "en", "funny chase cartoon kids"), ("SA", "ar", "مطاردة مضحكة كرتون اطفال")]),
    "blocky_3d": (None, [("US", "en", "blocky 3d animation funny"), ("SA", "ar", "انيميشن مكعبات مضحك")]),
    "silent_comedy": (None, [("US", "en", "silent comedy cartoon shorts"), ("SA", "ar", "كرتون صامت مضحك")]),
}
ORDERS = ("viewCount", "relevance")
CHART_REGIONS = ("US", "GB", "IN", "BR", "ID", "MX", "SA", "EG", "AE", "JP", "KR", "DE", "FR", "TR", "PH")
CHART_CATEGORIES = {"1": "film_animation", "20": "gaming", "24": "entertainment"}
DUR_BUCKETS = ((0, 15), (16, 30), (31, 45), (46, 60), (61, 180))
STOP = set("the a an and of to in for on with is it at by my your our you me i this that from kids kid cartoon cartoons "
           "video videos shorts short funny new vs".split()) | {
    "و", "في", "من", "على", "مع", "الى", "إلى", "عن", "اطفال", "للاطفال", "كرتون"}
PRIOR = DATA / "market_prior.json"  # aggregates only (no rows): tracked in git for the daily runner


def _features(title: str) -> dict:
    return {"title_len": len(title), "words": len(title.split()),
            "emoji": bool(re.search(r"[\U0001F300-\U0001FAFF☀-➿]", title)),
            "hashtag_shorts": "#shorts" in title.lower(), "question": "?" in title or "؟" in title,
            "exclaim": "!" in title, "caps_word": bool(re.search(r"\b[A-Z]{3,}\b", title)),
            "arabic": bool(re.search(r"[؀-ۿ]", title))}


def _med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs)) if xs else None


def collect(session=requests, days: int = 365, per_query: int = 50) -> dict:
    if not _key_available():
        return {"ok": False, "reason": "no YouTube Data API key available; nothing collected (nothing invented)"}
    now = dt.datetime.now(dt.timezone.utc)
    since = (now - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found, units = {}, 0
    for seg, (_, qs) in SEGMENTS.items():
        for region, lang, q in qs:
            for order in ORDERS:
                res = _get(session, "search", part="id", q=q, type="video", videoDuration="short", order=order,
                           regionCode=region, relevanceLanguage=lang, publishedAfter=since, maxResults=per_query,
                           safeSearch="strict")
                units += 100
                for it in res.get("items", []):
                    found.setdefault(it["id"]["videoId"], (seg, "arabic" if lang == "ar" else "global"))
    videos = {}
    ids = list(found)
    for i in range(0, len(ids), 50):
        for v in _get(session, "videos", part="snippet,statistics,contentDetails,status",
                      id=",".join(ids[i:i + 50])).get("items", []):
            videos[v["id"]] = v
        units += 1
    for region in CHART_REGIONS:  # what is most watched right now, per country (Shorts length only)
        for cat, name in CHART_CATEGORIES.items():
            try:
                res = _get(session, "videos", part="snippet,statistics,contentDetails,status", chart="mostPopular",
                           regionCode=region, videoCategoryId=cat, maxResults=50)
            except requests.HTTPError:  # a category can be unavailable in a region (404/400): skip, never guess
                continue
            units += 1
            for v in res.get("items", []):
                if 0 < _iso_seconds(v["contentDetails"]["duration"]) <= 180:
                    videos.setdefault(v["id"], v)
                    found.setdefault(v["id"], (f"chart_{name}", region))
    vids = [v for v in videos.values() if 0 < _iso_seconds(v["contentDetails"]["duration"]) <= 180]
    ch_ids = list(dict.fromkeys(v["snippet"]["channelId"] for v in vids))
    chans = {}
    for i in range(0, len(ch_ids), 50):
        for c in _get(session, "channels", part="statistics,snippet", id=",".join(ch_ids[i:i + 50])).get("items", []):
            chans[c["id"]] = c
        units += 1
    rows = []
    for v in vids:
        c = chans.get(v["snippet"]["channelId"], {})
        pub = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        age = max(1.0, (now - pub).total_seconds() / 86400)
        views = int(v["statistics"].get("viewCount", 0))
        cs = c.get("statistics", {})
        seg, market = found[v["id"]]
        rows.append({"segment": seg, "market": market, "video_id": v["id"], "title": v["snippet"]["title"],
                     "channel_id": v["snippet"]["channelId"], "channel_title": v["snippet"].get("channelTitle"),
                     "published_at": v["snippet"]["publishedAt"], "observed_at": now.isoformat(timespec="seconds"),
                     "expires_at": (now + dt.timedelta(days=RETENTION_DAYS)).isoformat(timespec="seconds"),
                     "duration_s": _iso_seconds(v["contentDetails"]["duration"]), "views": views,
                     "likes": int(v["statistics"]["likeCount"]) if "likeCount" in v["statistics"] else None,
                     "age_days": round(age, 1), "views_per_day_hist_avg": round(views / age),
                     "channel_subs": None if cs.get("hiddenSubscriberCount") else int(cs.get("subscriberCount", 0) or 0),
                     "made_for_kids": v.get("status", {}).get("madeForKids"),
                     "tags": (v["snippet"].get("tags") or [])[:15], "category": v["snippet"].get("categoryId"),
                     "lang": v["snippet"].get("defaultAudioLanguage") or v["snippet"].get("defaultLanguage")})
    out = DATA / "research" / f"phase7_sample_{now:%Y%m%d}.json"
    save_json(out, {"summary": {"observed_at": now.isoformat(timespec="seconds"), "videos": len(rows),
                                "channels": len(chans), "quota_units": units, "days": days},
                    "rows": rows})
    return {"ok": True, "file": str(out), "videos": len(rows), "channels": len(chans), "quota_units": units}


def analyse(rows: list[dict]) -> dict:
    """Computed facts only. views_per_day_hist_avg is views/age (historical average), not live velocity."""
    by_seg = {}
    for seg in sorted({r["segment"] for r in rows}):
        rs = [r for r in rows if r["segment"] == seg]
        by_seg[seg] = {"n": len(rs), "median_views": _med([r["views"] for r in rs]),
                       "median_views_per_day": _med([r["views_per_day_hist_avg"] for r in rs]),
                       "median_duration_s": _med([r["duration_s"] for r in rs]),
                       "made_for_kids_share": round(sum(1 for r in rs if r["made_for_kids"]) / len(rs), 2)}
    dur = {}
    for lo, hi in DUR_BUCKETS:
        rs = [r for r in rows if lo <= r["duration_s"] <= hi]
        dur[f"{lo}-{hi}s"] = {"n": len(rs), "median_views_per_day": _med([r["views_per_day_hist_avg"] for r in rs])}
    top = sorted(rows, key=lambda r: -r["views_per_day_hist_avg"])[: max(20, len(rows) // 5)]
    rest = [r for r in rows if r not in top]
    feats = {}
    for k in _features("").keys():
        if k in ("title_len", "words"):
            feats[k] = {"top": _med([_features(r["title"])[k] for r in top]),
                        "rest": _med([_features(r["title"])[k] for r in rest])}
        else:
            feats[k] = {"top": round(sum(_features(r["title"])[k] for r in top) / max(1, len(top)), 2),
                        "rest": round(sum(_features(r["title"])[k] for r in rest) / max(1, len(rest)), 2)}
    words = Counter()
    for r in top:
        for w in set(re.findall(r"[\w؀-ۿ]{3,}", r["title"].lower())):
            if w not in STOP and not w.isdigit():
                words[w] += 1
    tags = Counter(t.lower() for r in top for t in set(r["tags"]))
    kids = [r for r in rows if r["made_for_kids"]]
    return {"videos": len(rows), "channels": len({r["channel_id"] for r in rows}), "by_segment": by_seg,
            "duration_buckets": dur, "title_features_top_vs_rest": feats,
            "top_title_words": words.most_common(25), "top_tags": tags.most_common(20),
            "made_for_kids_videos": len(kids),
            "small_channel_hits": sum(1 for r in top if r["channel_subs"] is not None and r["channel_subs"] < 100_000),
            "top_examples": [{k: r[k] for k in ("segment", "title", "channel_title", "duration_s", "views",
                                                "views_per_day_hist_avg", "made_for_kids")} for r in top[:15]],
            "caveat": "public counts only; no retention/CTR/earnings; search ranking is not demand; titles are "
                      "studied, never copied"}


def direction_prior(analysis: dict, observed_at: str, floor: float = 0.75, cap: float = 1.5) -> dict:
    """Market prior per direction from its segment's median views/day vs the median over our segments.
    Bounded (0.75..1.5) so the market can tilt, never decide, the mix; owner view data (learn.py) still applies."""
    seg = {s: v for s, v in analysis["by_segment"].items() if s in SEGMENTS and SEGMENTS[s][0] and v["n"] >= 8}
    base = _med([v["median_views_per_day"] for v in seg.values()]) or 0
    w = {}
    for s, v in seg.items():
        r = (v["median_views_per_day"] or 0) / base if base else 1.0
        w[SEGMENTS[s][0]] = round(min(cap, max(floor, 1 + 0.5 * math.log2(max(r, 1e-6)))), 3)
    exp = (dt.datetime.fromisoformat(observed_at) + dt.timedelta(days=RETENTION_DAYS)).isoformat(timespec="seconds")
    return {"observed_at": observed_at, "expires_at": exp, "weights": w,
            "method": "1 + 0.5*log2(segment median views/day / median of segments), clipped 0.75..1.5, n>=8"}


def run(session=requests) -> dict:
    r = collect(session=session)
    if not r.get("ok"):
        return r
    data = load_json(r["file"], {})
    a = analyse(data["rows"])
    prior = direction_prior(a, data["summary"]["observed_at"])
    save_json(PRIOR, prior)
    data.update(analysis=a, direction_prior=prior)  # kept in the sample file: purged with the raw rows after 30 days
    save_json(r["file"], data)
    return {**r, "direction_prior": prior["weights"]}


def snapshot(session=requests, max_ids: int = 1000) -> dict:
    """Measured velocity: re-read view counts of the latest sample (1 quota unit per 50 videos) and compare with the
    previous snapshot: delta views / delta hours. This is real growth, unlike views/age. Kept with the raw rows (30 days)."""
    if not _key_available():
        return {"ok": False, "reason": "no YouTube Data API key available; nothing collected"}
    samples = sorted((DATA / "research").glob("phase7_sample_*.json"))
    if not samples:
        return {"ok": False, "reason": "no sample yet: run `studio.py trends` first"}
    data = load_json(samples[-1], {})
    rows = sorted(data["rows"], key=lambda r: (not r["made_for_kids"], -r["views_per_day_hist_avg"]))[:max_ids]
    now = dt.datetime.now(dt.timezone.utc)
    views, units = {}, 0
    ids = [r["video_id"] for r in rows]
    for i in range(0, len(ids), 50):
        for v in _get(session, "videos", part="statistics", id=",".join(ids[i:i + 50])).get("items", []):
            views[v["id"]] = int(v["statistics"].get("viewCount", 0))
        units += 1
    snaps = data.setdefault("snapshots", [])
    if not snaps or snaps[0]["at"] != data["summary"]["observed_at"]:  # the study itself is the first snapshot
        snaps.insert(0, {"at": data["summary"]["observed_at"], "views": {r["video_id"]: r["views"] for r in rows}})
    if len(snaps) > 1 and (now - dt.datetime.fromisoformat(snaps[-1]["at"])).total_seconds() < 3600:
        snaps.pop()  # keep at most one snapshot per hour
    snaps.append({"at": now.isoformat(timespec="seconds"), "views": views})
    out = {"ok": True, "videos": len(views), "quota_units": units, "snapshots": len(snaps)}
    if len(snaps) >= 2:
        a, b = snaps[0], snaps[-1]  # growth since the study
        hours = (dt.datetime.fromisoformat(b["at"]) - dt.datetime.fromisoformat(a["at"])).total_seconds() / 3600
        seg = {r["video_id"]: r["segment"] for r in rows}
        per = {}
        for vid, v in b["views"].items():
            if vid in a["views"] and hours > 0:
                per.setdefault(seg.get(vid, "?"), []).append((v - a["views"][vid]) / hours)
        data["velocity"] = {"from": a["at"], "to": b["at"], "hours": round(hours, 1),
                            "median_views_per_hour": {s: _med(x) for s, x in per.items()},
                            "n": {s: len(x) for s, x in per.items()}}
        out["velocity"] = data["velocity"]
    save_json(samples[-1], data)
    return out


def prior_weights(names: list[str], now: dt.datetime | None = None) -> dict:
    """Direction weights from the last market study; neutral 1.0 when missing or expired (data older than 30 days)."""
    p = load_json(PRIOR, {}) or {}
    now = now or dt.datetime.now(dt.timezone.utc)
    if not p.get("expires_at") or dt.datetime.fromisoformat(p["expires_at"]) < now:
        return {n: 1.0 for n in names}
    return {n: float(p.get("weights", {}).get(n, 1.0)) for n in names}
