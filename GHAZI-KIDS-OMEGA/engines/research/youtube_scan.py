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


def _get(session, path, **params):
    params["key"] = os.environ["YOUTUBE_API_KEY"]
    r = session.get(f"{API}/{path}", params=params, timeout=30)
    if r.status_code in (401, 403):
        raise PermissionError(f"YouTube API refused {path}: {r.status_code}")  # never retried around
    r.raise_for_status()
    return r.json()


def run_scan(max_channels: int = 200, session=requests, days: int = 90, per_query: int = 50) -> dict:
    if not os.environ.get("YOUTUBE_API_KEY"):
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
