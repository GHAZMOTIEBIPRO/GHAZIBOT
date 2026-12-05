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
from engines.common import get_logger  # noqa: E402
from engines.control import Halted, get_control  # noqa: E402
from engines.pipeline import produce_all  # noqa: E402
from engines.publishing.notify import notify  # noqa: E402

log = get_logger("scheduler")


def tick() -> None:
    c = get_control()
    if c["state"] != "RUNNING":
        log.info("state=%s, skipping", c["state"])
        return
    try:
        res = produce_all()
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


if __name__ == "__main__":
    interval = int(os.environ.get("GK_INTERVAL_MIN", "60")) * 60
    once = "--once" in sys.argv
    while True:
        tick()
        if once:
            break
        time.sleep(interval)
