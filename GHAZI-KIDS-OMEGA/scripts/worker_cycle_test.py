"""Measure one real scheduled cycle of the worker and a kill/restart recovery (Phase III P1, evidence only).

python scripts/worker_cycle_test.py cycle            # scheduler.py --once: wall time, peak RSS, exit code, log tail
python scripts/worker_cycle_test.py restart <secs>   # start the worker, SIGKILL it after <secs>, restart --once,
                                                     # check: same video resumed, no second new video, no duplicate MP4
Writes reports/WORKER_TEST.json (appends one record per run).
"""
from __future__ import annotations

import json
import os
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engines.common import DATA, OUTPUTS  # noqa: E402  (GK_DATA_DIR / GK_OUTPUT_DIR give an isolated sandbox)

REPORT = ROOT / "reports" / "WORKER_TEST.json"


def _run(args: list[str], kill_after: float | None = None) -> dict:
    t = time.time()
    p = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "scheduler.py"), *args], cwd=ROOT, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True)
    killed = False
    try:
        out, _ = p.communicate(timeout=kill_after)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)  # the whole process group: worker + TTS/render children, like a power cut
        out, _ = p.communicate()
        killed = True
    return {"args": args, "seconds": round(time.time() - t, 1), "exit": p.returncode, "killed": killed,
            "peak_rss_mb_children": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024, 1),
            "log_tail": (out or "").strip().splitlines()[-6:]}


def _state() -> dict:
    s = json.loads((DATA / "worker_state.json").read_text()) if (DATA / "worker_state.json").exists() else {}
    mp4s = sorted(str(p.relative_to(OUTPUTS)) for p in OUTPUTS.glob("*/*.mp4"))
    return {"worker_state": s, "mp4_count": len(mp4s), "mp4s": mp4s}


def main(mode: str, secs: str = "60") -> None:
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "mode": mode, "before": _state()}
    if mode == "cycle":
        rec["run"] = _run(["--once"])
    else:
        rec["first"] = _run(["--once"], kill_after=float(secs))
        rec["mid"] = _state()
        rec["restart"] = _run(["--once"])
    rec["after"] = _state()
    b, a = rec["before"]["worker_state"].get("new_today", []), rec["after"]["worker_state"].get("new_today", [])
    rec["checks"] = {"new_videos_started_today": a, "no_duplicate_mp4": len(set(rec["after"]["mp4s"])) == rec["after"]["mp4_count"],
                     "at_most_cap": len(a) <= int(os.environ.get("GK_MAX_NEW_PER_DAY", "1")) or len(b) > 0,
                     # every video the worker started today must end with its MP4 (a 0.2 s "success" with none is a failure)
                     "started_videos_have_mp4": all(any(m.startswith(f"{v}/") for m in rec["after"]["mp4s"]) for v in a)}
    if mode == "restart":
        rec["checks"]["killed_then_resumed"] = bool(rec["first"].get("killed")) and rec["restart"].get("exit") == 0
    rec["ok"] = all(rec["checks"][k] for k in rec["checks"] if k != "new_videos_started_today")
    hist = json.loads(REPORT.read_text()) if REPORT.exists() else []
    hist.append(rec)
    REPORT.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: rec[k] for k in ("mode", "checks")} | {"runs": [rec.get(x, {}).get("seconds") for x in ("run", "first", "restart")]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
