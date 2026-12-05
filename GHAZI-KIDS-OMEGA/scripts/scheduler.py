"""Always-on worker (no Claude window needed). Every GK_INTERVAL_MIN minutes:
produce any new script, refresh analytics if authorised, write the daily report.
It never approves or publishes: uploads happen only after a human approval via `studio.py upload`."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engines.analytics.report import write_daily_report  # noqa: E402
from engines.common import DATA, OUTPUTS, get_logger, load_json, save_json  # noqa: E402
from engines.control import Halted, get_control  # noqa: E402
from engines.pipeline import produce  # noqa: E402
from engines.publishing.notify import notify  # noqa: E402

log = get_logger("scheduler")


DLQ = DATA / "dead_letter.json"
FAILS = DATA / "worker_failures.json"
HEARTBEAT = DATA / "worker_heartbeat.json"
STATE = DATA / "worker_state.json"
LOCK = DATA / "worker.lock"
MAX_FAILS = 3
MAX_NEW_PER_DAY = int(os.environ.get("GK_MAX_NEW_PER_DAY", "1"))


def single_instance():
    """One worker per machine: a second copy exits instead of rendering the same video twice."""
    import fcntl
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    f = open(LOCK, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("another worker holds data/worker.lock; exiting")
    f.write(str(os.getpid()))
    f.flush()
    return f


def produce_queue() -> list:
    """produce() every script not in the dead-letter queue; 3 consecutive failed/blocked ticks -> dead letter."""
    dlq = load_json(DLQ, {}) or {}
    fails = load_json(FAILS, {}) or {}
    st = load_json(STATE, {}) or {}
    today = time.strftime("%Y-%m-%d")
    if st.get("date") != today:
        st = {"date": today, "new_today": []}
    out = []
    for p in sorted((DATA / "scripts").glob("*.json")):
        vid = p.stem
        if vid in dlq:
            continue
        new = not (OUTPUTS / vid / f"{vid}.mp4").exists()
        if new and vid not in st["new_today"] and len(st["new_today"]) >= MAX_NEW_PER_DAY:
            continue  # growth cap: at most N new videos a day until results justify more
        if new and vid not in st["new_today"]:
            st["new_today"].append(vid)
            save_json(STATE, st)  # saved before work: a restart mid-render resumes this one, it does not start another
        r = produce(p)
        out.append(r)
        if r.get("status") in ("error", "rejected"):
            fails[vid] = fails.get(vid, 0) + 1
            if fails[vid] >= MAX_FAILS:
                dlq[vid] = {"at": time.time(), "last": {k: v for k, v in r["stages"].items() if not v.startswith(("done", "skipped"))}}
                notify(f"GHAZI KIDS: {vid} moved to the dead-letter queue after {MAX_FAILS} failed runs")
        else:
            fails.pop(vid, None)
    save_json(FAILS, fails)
    save_json(DLQ, dlq)
    return out


def heartbeat(status: str, extra: dict | None = None) -> None:
    from engines.pipeline import _engine_choice
    from engines.voice.engine import choose_engine
    save_json(HEARTBEAT, {"at": time.time(), "status": status, "render_engine": _engine_choice()[0],
                          "voice_engine": choose_engine(), "pid": os.getpid(), **(extra or {})})


def tick() -> None:
    heartbeat("tick_start")
    c = get_control()
    if c["state"] != "RUNNING":
        log.info("state=%s, skipping", c["state"])
        return
    try:
        res = produce_queue()
        waiting = [r["video_id"] for r in res if r.get("status") == "awaiting_approval" and
                   any(not v.startswith("skipped") for v in r["stages"].values())]
        if waiting:
            notify("GHAZI KIDS: new videos waiting for review: " + ", ".join(waiting))
    except Halted as e:
        log.warning("halted: %s", e)
    try:
        from engines.analytics import refresh_all
        refresh_all()
    except Exception as e:  # not authorised yet, or API down: logged, not fatal
        log.info("analytics skipped: %s", str(e)[:120])
    log.info("report: %s", write_daily_report())
    heartbeat("idle", {"dead_letter": sorted((load_json(DLQ, {}) or {}).keys())})


if __name__ == "__main__":
    interval = int(os.environ.get("GK_INTERVAL_MIN", "60")) * 60
    once = "--once" in sys.argv
    _lock = single_instance()
    while True:
        tick()
        if once:
            break
        time.sleep(interval)
