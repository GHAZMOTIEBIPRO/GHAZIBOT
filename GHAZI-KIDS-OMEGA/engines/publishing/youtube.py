"""YouTube Data API v3 publishing: resumable upload, made-for-kids declaration, idempotency,
post-upload verification. A video counts as uploaded only when videos.list returns it."""
from __future__ import annotations

import random
import time
from pathlib import Path

from engines.common import CONFIGS, DATA, OUTPUTS, db, get_logger, load_json, log_event, sha256_file
from engines.control import ensure_running, get_control, spend
from engines.publishing.approvals import latest_decision

log = get_logger("publishing")
RETRY_STATUS = {500, 502, 503, 504}
MAX_RETRIES = 8
CHUNK = 8 * 1024 * 1024


def build_body(video: dict, script: dict, privacy: str) -> dict:
    desc = "\n\n".join(x for x in [script.get("description_ar", ""), script.get("description_en", ""),
                                    "قيمة تعليمية: " + script.get("learning_goal", ""),
                                    "رسوم وشخصيات وموسيقى أصلية من GHAZI KIDS."] if x)
    return {
        "snippet": {"title": (script.get("title_en") if script.get("language") == "en" else video["title_ar"])[:100],
                    "description": desc[:4900], "tags": script.get("tags", [])[:15],
                    "categoryId": "27", "defaultLanguage": "ar" if script.get("language", "ar") == "zxx" else script.get("language", "ar"),
                    "defaultAudioLanguage": script.get("language", "ar")},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": True, "embeddable": True,
                   "license": "youtube", "containsSyntheticMedia": False},
    }


def decide_privacy(video_id: str) -> str:
    d = latest_decision(video_id)
    if not d or d["decision"] not in ("approve_private", "approve_public"):
        raise PermissionError("no human approval recorded for this video")
    if d["decision"] == "approve_public":
        if get_control()["mode"] != "APPROVED_PUBLICATION":
            raise PermissionError("public publishing needs mode APPROVED_PUBLICATION (python studio.py control APPROVED_PUBLICATION)")
        return "public"
    return "private"


def check_bindings(video_id: str, v: dict, listening: dict) -> None:
    """Approval and listening cover one exact file. A re-render (new hash) voids both."""
    p = Path(v["path"] or "")
    if not p.is_file():
        raise PermissionError("video file missing")
    now = sha256_file(p)
    bind = load_json(OUTPUTS / video_id / "approval_binding.json") or {}
    for name, h in (("recorded video", v.get("video_hash")), ("approval", bind.get("mp4_sha256")),
                    ("listening sign-off", listening.get("mp4_sha256"))):
        if h != now:
            raise PermissionError(f"the {name} does not match the current file (sha256 {now[:12]}…); review it again")


def expected_channel() -> str | None:
    return (load_json(CONFIGS / "youtube_channel.json") or {}).get("expected_channel_id")


def verify_channel(service) -> str:
    """Upload only to the channel the owner named by ID (the separate kids channel, never @uinquegm by accident)."""
    want = expected_channel()
    if not want:
        raise PermissionError("configs/youtube_channel.json has no expected_channel_id; the owner must confirm the channel ID")
    items = service.channels().list(part="id,snippet", mine=True).execute().get("items", [])
    got = [c["id"] for c in items]
    if want not in got:
        raise PermissionError(f"authorised account's channel(s) {got} do not include the expected {want}")
    return want


def youtube_service():
    from googleapiclient.discovery import build

    from engines.publishing.oauth import load_credentials
    return build("youtube", "v3", credentials=load_credentials(), cache_discovery=False)


def find_existing(service, title: str) -> str | None:
    """Crash-safety: before re-uploading, look for the same title among our latest uploads."""
    ch = service.channels().list(part="contentDetails", mine=True).execute()
    if not ch.get("items"):
        return None
    pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items = service.playlistItems().list(part="snippet", playlistId=pl, maxResults=50).execute().get("items", [])
    for it in items:
        if it["snippet"]["title"] == title:
            return it["snippet"]["resourceId"]["videoId"]
    return None


def resumable_upload(request, sleep=time.sleep):
    response, retries = None, 0
    while response is None:
        try:
            _status, response = request.next_chunk()
        except Exception as e:  # HttpError or transport error
            code = getattr(getattr(e, "resp", None), "status", None)
            if code is not None and int(code) not in RETRY_STATUS:
                raise
            retries += 1
            if retries > MAX_RETRIES:
                raise
            sleep(min(64, 2 ** retries) + random.random())
    return response


def verify(service, yt_id: str) -> dict:
    r = service.videos().list(part="status,snippet,processingDetails", id=yt_id).execute()
    if not r.get("items"):
        return {"verified": False, "reason": "videos.list returned no item"}
    it = r["items"][0]
    return {"verified": True, "uploadStatus": it["status"].get("uploadStatus"),
            "privacyStatus": it["status"].get("privacyStatus"), "madeForKids": it["status"].get("madeForKids"),
            "publishedAt": it["snippet"].get("publishedAt"),
            "processingStatus": it.get("processingDetails", {}).get("processingStatus")}


def manual_only() -> bool:
    """PUBLISH_MODE=manual_only (owner brief 2026-12-07): the owner publishes by hand; no code path reaches YouTube."""
    return (load_json(CONFIGS / "publish_policy.json") or {}).get("publish_mode", "manual_only") == "manual_only"


def upload_video(video_id: str, dry_run: bool = False, service=None, media_factory=None) -> dict:
    if manual_only() and not dry_run and service is None:  # a real API client is never built in manual_only
        raise PermissionError("PUBLISH_MODE=manual_only: uploads are done by the owner by hand")
    ensure_running()
    with db() as con:
        v = con.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchone()
    if not v:
        raise KeyError(video_id)
    v = dict(v)
    if v["status"] not in ("approved_private", "approved_public", "uploaded"):
        raise PermissionError(f"video status is {v['status']}; approve it first")
    script = load_json(DATA / "scripts" / f"{video_id}.json") or {}
    for gate in ("qc.json", "safety.json", "manifest.json", "duplicates.json", "voice_qa.json"):
        if not (OUTPUTS / video_id / gate).exists():
            raise PermissionError(f"missing gate result {gate}")
    vq = load_json(OUTPUTS / video_id / "voice_qa.json") or {}
    listening = load_json(OUTPUTS / video_id / "voice_listening.json") or {}
    if vq.get("verdict") != "PASS" or listening.get("status") != "pass":
        raise PermissionError("Arabic voice QA has not passed (needs the automated gate and a human listening sign-off)")
    privacy = decide_privacy(video_id)
    check_bindings(video_id, v, listening)
    body = build_body(v, script, privacy)
    if dry_run or get_control()["mode"] == "DRY_RUN":
        return {"dry_run": True, "would_upload": v["path"], "body": body, "expected_channel": expected_channel()}
    with db() as con:  # idempotency lock on the content hash
        row = con.execute("SELECT * FROM uploads WHERE content_hash=?", (v["video_hash"],)).fetchone()
        if row and row["youtube_id"]:
            return {"duplicate_prevented": True, "youtube_id": row["youtube_id"], "url": row["url"]}
        if row and not row["youtube_id"] and time.time() - row["ts"] < 3600:
            raise RuntimeError("another upload of this file started less than an hour ago")
        con.execute("INSERT OR REPLACE INTO uploads (content_hash, video_id, privacy, status, ts) VALUES (?,?,?,?,?)",
                    (v["video_hash"], video_id, privacy, "uploading", time.time()))
    service = service or youtube_service()
    verify_channel(service)
    existing = find_existing(service, body["snippet"]["title"])
    if existing:
        yt_id = existing
        log_event(video_id, "WARN", "publishing", f"found existing upload {yt_id}; not re-uploading")
    else:
        if media_factory is None:
            from googleapiclient.http import MediaFileUpload
            media = MediaFileUpload(v["path"], mimetype="video/mp4", chunksize=CHUNK, resumable=True)
        else:
            media = media_factory(v["path"])
        req = service.videos().insert(part="snippet,status", body=body, media_body=media)
        resp = resumable_upload(req)
        yt_id = resp["id"]
    spend(video_id, "api_quota", "youtube-data-api", 0.0, "videos.insert (quota units, no money)")
    ver = verify(service, yt_id)
    url = f"https://www.youtube.com/shorts/{yt_id}"
    with db() as con:
        con.execute("UPDATE uploads SET youtube_id=?, status=?, url=?, published_at=?, verified=?, ts=? WHERE content_hash=?",
                    (yt_id, ver.get("uploadStatus") or "unverified", url, ver.get("publishedAt"), int(ver["verified"]),
                     time.time(), v["video_hash"]))
        if ver["verified"]:
            con.execute("UPDATE videos SET status='uploaded', updated_at=? WHERE id=?", (time.time(), video_id))
    log_event(video_id, "INFO", "publishing", f"uploaded {yt_id} privacy={privacy} verified={ver['verified']}")
    return {"youtube_id": yt_id, "url": url, "privacy": privacy, **ver}
