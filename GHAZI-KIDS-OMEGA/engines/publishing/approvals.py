"""Human approval records. Publishing reads these; nothing in the pipeline writes an approval."""
from __future__ import annotations

import time
from pathlib import Path

from engines.common import OUTPUTS, db, log_event, save_json, sha256_file

DECISIONS = ("approve_private", "approve_public", "reject")


def record_decision(video_id: str, decision: str, approver: str, note: str = "") -> dict:
    if decision not in DECISIONS:
        raise ValueError(decision)
    if not approver or approver.lower() in ("claude", "agent", "auto", "system"):
        raise PermissionError("an approval must name a human approver")
    with db() as con:
        row = con.execute("SELECT status, path FROM videos WHERE id=?", (video_id,)).fetchone()
        if not row:
            raise KeyError(f"unknown video {video_id}")
        if row["status"] in ("rejected", "error") and decision != "reject":
            raise PermissionError(f"video is {row['status']}; it cannot be approved")
        p = Path(row["path"] or "")
        # the decision covers this exact file: upload refuses when the MP4 no longer has this hash
        save_json(OUTPUTS / video_id / "approval_binding.json",
                  {"decision": decision, "approver": approver, "at": time.time(),
                   "mp4_sha256": sha256_file(p) if p.is_file() else None})
        con.execute("INSERT INTO approvals VALUES (?,?,?,?,?)", (video_id, decision, approver, note, time.time()))
        new = {"approve_private": "approved_private", "approve_public": "approved_public", "reject": "rejected"}[decision]
        con.execute("UPDATE videos SET status=?, updated_at=? WHERE id=?", (new, time.time(), video_id))
    log_event(video_id, "INFO", "approval", f"{decision} by {approver}")
    return {"video_id": video_id, "decision": decision, "approver": approver}


def latest_decision(video_id: str) -> dict | None:
    with db() as con:
        r = con.execute("SELECT * FROM approvals WHERE video_id=? ORDER BY ts DESC LIMIT 1", (video_id,)).fetchone()
    return dict(r) if r else None
