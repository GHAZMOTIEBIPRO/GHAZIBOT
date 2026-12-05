"""Our own channel's results (YouTube Data API statistics + YouTube Analytics API).

Only data YouTube returns for OUR videos is stored. Nothing here is estimated."""
from __future__ import annotations

import datetime as dt
import time

from engines.common import db


def analytics_service():
    from googleapiclient.discovery import build

    from engines.publishing.oauth import load_credentials
    return build("youtubeAnalytics", "v2", credentials=load_credentials(), cache_discovery=False)


def refresh_all(yt=None, yta=None) -> dict:
    with db() as con:
        ups = [dict(r) for r in con.execute("SELECT youtube_id, published_at FROM uploads WHERE verified=1")]
    if not ups:
        return {"ok": True, "videos": 0, "note": "no verified uploads yet"}
    if yt is None:
        from engines.publishing.youtube import youtube_service
        yt = youtube_service()
    ids = [u["youtube_id"] for u in ups]
    stats = {}
    for i in range(0, len(ids), 50):
        r = yt.videos().list(part="statistics", id=",".join(ids[i:i + 50])).execute()
        for it in r.get("items", []):
            stats[it["id"]] = it["statistics"]
    avd = {}
    try:
        yta = yta or analytics_service()
        start = min((u["published_at"] or "2026-01-01")[:10] for u in ups)
        rep = yta.reports().query(ids="channel==MINE", startDate=start, endDate=dt.date.today().isoformat(),
                                  metrics="views,averageViewDuration", dimensions="video",
                                  filters="video==" + ",".join(ids)).execute()
        for row in rep.get("rows", []):
            avd[row[0]] = row[2]
    except Exception as e:  # analytics can lag 24-48 h; statistics still recorded
        avd = {"_error": str(e)[:200]}
    with db() as con:
        for vid, s in stats.items():
            con.execute("INSERT INTO metrics VALUES (?,?,?,?,?,?,?)",
                        (time.time(), vid, int(s.get("viewCount", 0)), int(s.get("likeCount", 0)),
                         int(s.get("commentCount", 0)), avd.get(vid) if isinstance(avd.get(vid), (int, float)) else None,
                         "youtube_api"))
    return {"ok": True, "videos": len(stats), "analytics": "ok" if "_error" not in avd else avd["_error"]}
