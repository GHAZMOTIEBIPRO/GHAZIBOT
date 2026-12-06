"""Public-data market scan with the YouTube Data API v3 (API key, public data only).

Collects only public channel/video statistics. No viewer data, no data about children.
Retention/CTR of other channels is NOT available and is never estimated here.
Quota: each search.list = 100 units; videos/channels.list = 1 unit per 50 ids.
"""
from __future__ import annotations

import datetime as dt
import os
import statistics

import requests

from engines.common import DATA, save_json

API = "https://www.googleapis.com/youtube/v3"
MARKETS = [  # (region, relevanceLanguage, query)
    ("SA", "ar", "قصص اطفال"), ("AE", "ar", "كرتون اطفال تعليمي"), ("EG", "ar", "اناشيد اطفال"),
    ("US", "en", "kids cartoon story"), ("GB", "en", "learning video for kids"), ("CA", "en", "kids animation"),
    ("DE", "de", "kinder zeichentrick"), ("FR", "fr", "dessin animé enfant"), ("IN", "hi", "bacchon ki kahani"),
    ("JP", "ja", "子供 アニメ"), ("KR", "ko", "어린이 애니메이션"), ("BR", "pt", "desenho infantil"),
    ("ID", "id", "kartun anak"),
]


def _key_available() -> bool:
    # GK_YT_KEY_VIA_PROXY=1: the session's network proxy injects X-Goog-Api-Key; the key never enters the process
    return bool(os.environ.get("YOUTUBE_API_KEY")) or os.environ.get("GK_YT_KEY_VIA_PROXY") == "1"


def _get(session, path, **params):
    if os.environ.get("YOUTUBE_API_KEY"):
        params["key"] = os.environ["YOUTUBE_API_KEY"]
    r = session.get(f"{API}/{path}", params=params, timeout=30)
    if r.status_code in (401, 403):
        raise PermissionError(f"YouTube API refused {path}: {r.status_code}")  # never retried around
    r.raise_for_status()
    return r.json()


def run_scan(max_channels: int = 200, session=requests, days: int = 90, per_query: int = 50) -> dict:
    if not _key_available():
        return {"ok": False, "reason": "YOUTUBE_API_KEY not set; no market data collected (nothing invented)"}
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    vids = {}
    for region, lang, q in MARKETS:
        res = _get(session, "search", part="id", q=q, type="video", videoDuration="short", order="viewCount",
                   regionCode=region, relevanceLanguage=lang, publishedAfter=since, maxResults=per_query,
                   safeSearch="strict")
        for it in res.get("items", []):
            vids.setdefault(it["id"]["videoId"], region)
    ids = list(vids)
    videos = []
    for i in range(0, len(ids), 50):
        res = _get(session, "videos", part="snippet,statistics,contentDetails,status", id=",".join(ids[i:i + 50]))
        videos += res.get("items", [])
    ch_ids = list({v["snippet"]["channelId"] for v in videos})[:max_channels]
    chans = {}
    for i in range(0, len(ch_ids), 50):
        res = _get(session, "channels", part="statistics,snippet", id=",".join(ch_ids[i:i + 50]))
        for c in res.get("items", []):
            chans[c["id"]] = c
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    for v in videos:
        c = chans.get(v["snippet"]["channelId"])
        if not c:
            continue
        pub = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        age = max(1.0, (now - pub).total_seconds() / 86400)
        views = int(v["statistics"].get("viewCount", 0))
        subs = int(c["statistics"].get("subscriberCount", 0)) if not c["statistics"].get("hiddenSubscriberCount") else None
        rows.append({"video_id": v["id"], "region": vids[v["id"]], "channel_id": c["id"],
                     "channel_title": c["snippet"]["title"], "title": v["snippet"]["title"],
                     "lang": v["snippet"].get("defaultAudioLanguage"), "duration": v["contentDetails"]["duration"],
                     "views": views, "age_days": round(age, 1), "views_per_day": round(views / age),
                     "subs": subs, "views_to_subs": round(views / subs, 2) if subs else None,
                     "made_for_kids": v.get("status", {}).get("madeForKids"),
                     "channel_videos": int(c["statistics"].get("videoCount", 0))})
    ratios = [r["views_to_subs"] for r in rows if r["views_to_subs"]]
    summary = {"collected_at": now.isoformat(), "videos": len(rows), "channels": len({r["channel_id"] for r in rows}),
               "median_views_to_subs": statistics.median(ratios) if ratios else None,
               "small_channel_outliers": sorted([r for r in rows if r["subs"] and r["subs"] < 50000 and (r["views_to_subs"] or 0) > 5],
                                                key=lambda r: -r["views_to_subs"])[:40],
               "by_region": {m[0]: sum(1 for r in rows if r["region"] == m[0]) for m in MARKETS},
               "data_kind": "public statistics only; no retention/CTR for other channels"}
    out = DATA / "research" / f"scan_{now:%Y%m%d}.json"
    save_json(out, {"summary": summary, "rows": rows})
    return {"ok": True, "file": str(out), **{k: summary[k] for k in ("videos", "channels", "median_views_to_subs")}}


# Phase III sample: 3 segments x (Arabic, global), target 30 channels / 150 public Shorts.
SEGMENTS = {
    "silent_comedy": [("SA", "ar", "كرتون صامت اطفال مضحك"), ("US", "en", "silent cartoon for kids funny")],
    "animal_stories": [("SA", "ar", "قصة حيوانات للاطفال"), ("US", "en", "animal story for kids animation")],
    "early_learning": [("SA", "ar", "تعليم الاطفال الارقام الالوان"), ("US", "en", "learn numbers colors toddlers")],
    "vehicles": [("SA", "ar", "قطار كرتون للاطفال"), ("US", "en", "train cartoon for kids")],
    "adventures": [("SA", "ar", "مغامرات كرتون اطفال قصيرة"), ("US", "en", "kids adventure cartoon short")],
}
ORDERS = {"viewCount": "popular", "date": "recent", "relevance": "relevant (small channels kept)"}
SMALL_CHANNEL_SUBS = 100_000
RETENTION_DAYS = 30  # conservative: raw API rows are deleted after 30 days (the policy page is unreadable from this runner)
SHORT_LABEL = "unconfirmed candidate: <= 180 s, vertical not checked; videoDuration=short only means < 4 min"
CSV_FIELDS = ["segment", "market", "query", "order", "query_hits", "short_status", "small_channel", "expires_at", "video_id", "url",
              "title", "channel_id", "channel_title", "published_at", "observed_at",
              "duration_s", "views", "likes", "comments", "age_days", "views_per_day_hist_avg", "channel_subs",
              "channel_median_recent_views", "vs_channel_median", "made_for_kids", "lang"]


def _iso_seconds(d: str) -> int:
    import re
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    dd, h, mi, s = (int(x or 0) for x in m.groups())
    return dd * 86400 + h * 3600 + mi * 60 + s


def segment_scan(session=requests, days: int = 180, per_query: int = 50, target_videos: int = 150, target_channels: int = 30) -> dict:
    """Public metadata only. views_per_day_hist_avg = views / age: a historical average, NOT live velocity.
    No retention, search volume or earnings are collected or estimated; no data about viewers or children."""
    import csv
    if not _key_available():
        return {"ok": False, "videos": 0, "channels": 0,
                "reason": "no YouTube Data API key available to this environment; sample not collected (nothing invented)"}
    now = dt.datetime.now(dt.timezone.utc)
    since = (now - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found, hits, queries = {}, {}, []
    for seg, qs in SEGMENTS.items():
        for region, lang, q in qs:
            for order in ORDERS:
                res = _get(session, "search", part="id", q=q, type="video", videoDuration="short", order=order, regionCode=region,
                           relevanceLanguage=lang, publishedAfter=since, maxResults=per_query, safeSearch="strict")
                items = res.get("items", [])
                queries.append({"segment": seg, "region": region, "lang": lang, "q": q, "order": order,
                                "at": now.isoformat(timespec="seconds"), "results": len(items)})
                for it in items:
                    vid = it["id"]["videoId"]
                    found.setdefault(vid, (seg, "arabic" if lang == "ar" else "global", q, order))  # dedup: first query wins
                    hits[vid] = hits.get(vid, 0) + 1
    ids, videos = list(found), []
    for i in range(0, len(ids), 50):
        videos += _get(session, "videos", part="snippet,statistics,contentDetails,status", id=",".join(ids[i:i + 50])).get("items", [])
    videos = [v for v in videos if 0 < _iso_seconds(v["contentDetails"]["duration"]) <= 180]  # Shorts length
    chans, base = {}, {}
    ch_ids = list(dict.fromkeys(v["snippet"]["channelId"] for v in videos))
    for i in range(0, len(ch_ids), 50):
        for c in _get(session, "channels", part="statistics,snippet,contentDetails", id=",".join(ch_ids[i:i + 50])).get("items", []):
            chans[c["id"]] = c
    for cid, c in list(chans.items())[:max(target_channels, 30) * 2]:  # channel baseline: median views of its 20 latest uploads
        up = c["contentDetails"]["relatedPlaylists"]["uploads"]
        vids = [x["contentDetails"]["videoId"] for x in _get(session, "playlistItems", part="contentDetails", playlistId=up,
                                                             maxResults=20).get("items", [])]
        st = _get(session, "videos", part="statistics", id=",".join(vids)).get("items", []) if vids else []
        vv = [int(x["statistics"].get("viewCount", 0)) for x in st]
        base[cid] = statistics.median(vv) if len(vv) >= 5 else None  # too few uploads -> no baseline
    rows = []
    for v in videos:
        c = chans.get(v["snippet"]["channelId"])
        if not c:
            continue
        pub = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        age = max(1.0, (now - pub).total_seconds() / 86400)
        views = int(v["statistics"].get("viewCount", 0))
        b = base.get(c["id"])
        seg, market, q, order = found[v["id"]]
        subs = None if c["statistics"].get("hiddenSubscriberCount") else int(c["statistics"].get("subscriberCount", 0))
        rows.append({"segment": seg, "market": market, "query": q, "order": order, "query_hits": hits.get(v["id"], 1),
                     "short_status": SHORT_LABEL, "small_channel": subs is not None and subs < SMALL_CHANNEL_SUBS,
                     "expires_at": (now + dt.timedelta(days=RETENTION_DAYS)).isoformat(timespec="seconds"), "video_id": v["id"], "url": f"https://www.youtube.com/shorts/{v['id']}",
                     "title": v["snippet"]["title"], "channel_id": c["id"], "channel_title": c["snippet"]["title"],
                     "published_at": v["snippet"]["publishedAt"], "observed_at": now.isoformat(timespec="seconds"),
                     "duration_s": _iso_seconds(v["contentDetails"]["duration"]), "views": views,
                     "likes": v["statistics"].get("likeCount"), "comments": v["statistics"].get("commentCount"),
                     "age_days": round(age, 1), "views_per_day_hist_avg": round(views / age),
                     "channel_subs": None if c["statistics"].get("hiddenSubscriberCount")
                     else int(c["statistics"].get("subscriberCount", 0)),
                     "channel_median_recent_views": b, "vs_channel_median": round(views / b, 2) if b else None,
                     "made_for_kids": v.get("status", {}).get("madeForKids"), "lang": v["snippet"].get("defaultAudioLanguage")})
    rows.sort(key=lambda r: (r["segment"], -r["views"]))
    out = DATA / "research" / f"phase4_sample_{now:%Y%m%d}"
    out.parent.mkdir(parents=True, exist_ok=True)
    summary = {"observed_at": now.isoformat(timespec="seconds"), "videos": len(rows), "channels": len({r["channel_id"] for r in rows}),
               "target": {"videos": target_videos, "channels": target_channels},
               "by_segment": {s: sum(1 for r in rows if r["segment"] == s) for s in SEGMENTS},
               "method": "search.list x orders %s, safeSearch=strict, last %d days, <= 180 s" % (list(ORDERS), days),
               "queries": queries, "small_channels": len({r["channel_id"] for r in rows if r["small_channel"]}),
               "public_views_note": "viewCount = public views, not engaged views; no retention, search volume or income is measured",
               "quota_units_estimate": 100 * len(queries) + len(ids) // 50 + 1 + 2 * len(chans),
               "retention": f"raw rows expire after {RETENTION_DAYS} days (purge_expired())",
               "caveat": "views_per_day_hist_avg is views/age (historical average), not live velocity; no retention/CTR/earnings"}
    save_json(out.with_suffix(".json"), {"summary": summary, "rows": rows})
    with open(out.with_suffix(".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return {"ok": True, "file": str(out.with_suffix(".csv")), **summary}


def purge_expired(now: dt.datetime | None = None) -> list[str]:
    """Delete sample files whose rows are past expires_at (API data is not kept beyond RETENTION_DAYS)."""
    from engines.common import load_json

    now = now or dt.datetime.now(dt.timezone.utc)
    gone = []
    for js in (DATA / "research").glob("phase*_sample_*.json"):
        rows = (load_json(js, {}) or {}).get("rows", [])
        exp = [dt.datetime.fromisoformat(r["expires_at"]) for r in rows if r.get("expires_at")]
        if exp and max(exp) < now:
            for f in (js, js.with_suffix(".csv")):
                f.unlink(missing_ok=True)
                gone.append(f.name)
    return gone
