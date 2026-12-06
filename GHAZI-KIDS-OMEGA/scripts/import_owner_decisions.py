"""Apply the owner's decisions saved on the mobile page (artifact db) to the studio.

python scripts/import_owner_decisions.py <export.jsonl|json> [--apply]
The export is the `decisions` collection as Claude reads it with db_query (one JSON object per line, or a list).
Each decision is applied only if its sha256 equals the current MP4's sha256: a decision on an older render is void.
  approve_private -> approvals.record_decision(..., approver="owner") + listening pass if the page saw the video end
  reject          -> record_decision reject
  needs_changes   -> outputs/<id>/owner_feedback.json (reasons + note) for the next creative pass
Without --apply it only prints what it would do. The approver is always the owner: these rows exist only because the
owner pressed a button on their page; Claude never creates them.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import OUTPUTS, save_json, sha256_file  # noqa: E402


def _rows(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8").strip()
    if text.startswith("["):
        rows = json.loads(text)
    else:
        rows = [json.loads(ln) for ln in text.splitlines() if ln.strip().startswith("{")]
    return [r.get("data", r) for r in rows]


def plan(rows: list[dict]) -> list[dict]:
    out = []
    for d in rows:
        vid = d.get("video_id", "")
        mp4 = OUTPUTS / vid / f"{vid}.mp4"
        cur = sha256_file(mp4) if mp4.is_file() else None
        act = {"video_id": vid, "decision": d.get("decision"), "calibration": d.get("cal")}
        if not d.get("decision"):
            act["action"] = "calibration only"
        elif cur is None:
            act["action"] = "skip: MP4 not on this machine"
        elif cur != d.get("sha256"):
            act["action"] = "skip: decision was for a different file (sha256 mismatch)"
        else:
            act["action"] = {"approve_private": "approve private + listening pass" if d.get("listened_to_end") else "approve private",
                             "reject": "reject", "needs_changes": "write owner_feedback.json"}.get(d["decision"], "skip: unknown decision")
        act["row"] = d
        out.append(act)
    return out


def apply(actions: list[dict]) -> None:
    from engines.publishing.approvals import record_decision
    from engines.voice.qa import record_listening

    for a in actions:
        d, vid = a["row"], a["video_id"]
        note = "; ".join(filter(None, [", ".join(d.get("reasons") or []), d.get("note")])) + " (owner page)"
        if d.get("cal"):
            save_json(OUTPUTS / vid / "owner_calibration.json", d["cal"])
        if a["action"].startswith("approve"):
            if d.get("listened_to_end") and (OUTPUTS / vid / "voice_qa.json").exists():
                record_listening(OUTPUTS / vid, "owner", "pass", note)
            record_decision(vid, "approve_private", "owner", note)
        elif a["action"] == "reject":
            record_decision(vid, "reject", "owner", note)
        elif a["action"] == "write owner_feedback.json":
            save_json(OUTPUTS / vid / "owner_feedback.json", {"sha256": d["sha256"], "reasons": d.get("reasons"), "note": d.get("note"),
                                                              "at": d.get("at")})


if __name__ == "__main__":
    acts = plan(_rows(Path(sys.argv[1])))
    print(json.dumps([{k: v for k, v in a.items() if k != "row"} for a in acts], ensure_ascii=False, indent=1))
    if "--apply" in sys.argv:
        apply(acts)
        print("applied")
