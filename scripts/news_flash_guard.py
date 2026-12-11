"""Hold a news-flash pass while an earlier run's sends may be missing from the registry on bot-state.

Each news-flash run restores its dedupe registry from bot-state and pushes it back in its last step.
If a run scanned (and so may have sent) but that push did not succeed, bot-state lacks the run's sends
and a new pass would send them again. Items older than the flash window (NEWS_FLASH_MAX_AGE_MINUTES)
are never sent, so every pass waits until each such run ended more than the window plus a margin ago.
The hold is measured from the run's last update (`updated_at`), which is never before its scan; a run
that queued for a while is therefore not released early. A step that started but has no conclusion (the
runner was lost) counts as run. The registry is never guessed or rebuilt, and an API error holds the
pass too (fail closed; the orchestrator dispatches the next pass a few minutes later).

Exit codes: 0 = clear to scan, 3 = hold. Only run ids, step outcomes and times are printed.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

WORKFLOW = "news-flash-24x7.yml"
SCAN_STEP = "Scan keyless news mesh and track reaction/reclaim"
PERSIST_STEP = "Persist changed flash state to bot-state"
NOT_RUN = {None, "skipped"}


def _parse(value: Any) -> datetime | None:
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def decide(
    runs: list[dict[str, Any]],
    step_outcomes: Callable[[Any], tuple[str | None, str | None]],
    *,
    now: datetime,
    current_run_id: str,
    hold_minutes: int,
) -> tuple[bool, str]:
    """(clear, reason). `step_outcomes(run_id)` gives one run's (scan, persist) step conclusions."""
    window = timedelta(minutes=hold_minutes)
    for run in runs:
        if str(run.get("id")) == current_run_id or run.get("status") != "completed":
            continue
        stamps = [s for s in (_parse(run.get("created_at")), _parse(run.get("updated_at"))) if s is not None]
        if not stamps:
            return False, f"run {run.get('id')} has no readable time; fail closed"
        ended = max(stamps)  # the run's last update, never before its scan step
        if now - ended > window:
            continue
        if run.get("conclusion") == "success":
            continue  # every step passed, the persist step included
        scan, persist = step_outcomes(run.get("id"))
        if scan in NOT_RUN or persist == "success":
            continue  # nothing could have been sent, or what was sent is on bot-state
        until = (ended + window).strftime("%H:%MZ")
        return False, f"run {run.get('id')} scanned (scan={scan}) without a confirmed state push (persist={persist}); hold until {until}"
    return True, "no earlier run with an unconfirmed state push inside the window"


def _gh(args: list[str]) -> str:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True, timeout=30).stdout


def _runs(repo: str) -> list[dict[str, Any]]:
    payload = json.loads(_gh([f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page=50"]))
    runs = payload.get("workflow_runs")
    if not isinstance(runs, list):
        raise TypeError("unexpected runs payload")
    return runs


def step_outcomes_from_jobs(payload: dict[str, Any]) -> tuple[str | None, str | None]:
    """(scan, persist) conclusions from a run's jobs payload. A step that started but never concluded
    reads "interrupted" (it may have sent); only a step that never started reads None."""
    found: dict[str, str | None] = {}
    for job in payload.get("jobs") or []:
        for step in job.get("steps") or []:
            name = step.get("name")
            if name in (SCAN_STEP, PERSIST_STEP):
                conclusion = step.get("conclusion")
                if conclusion is None and step.get("started_at"):
                    conclusion = "interrupted"
                found[name] = conclusion
    return found.get(SCAN_STEP), found.get(PERSIST_STEP)


def _step_outcomes(repo: str, run_id: Any) -> tuple[str | None, str | None]:
    return step_outcomes_from_jobs(json.loads(_gh([f"repos/{repo}/actions/runs/{int(run_id)}/jobs?per_page=20"])))


def main() -> int:
    parser = argparse.ArgumentParser(description="Hold a news-flash pass while an earlier run's state push is unconfirmed")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--hold-minutes", type=int, default=65)
    args = parser.parse_args()
    try:
        clear, reason = decide(
            _runs(args.repo),
            lambda run_id: _step_outcomes(args.repo, run_id),
            now=datetime.now(timezone.utc),
            current_run_id=str(args.run_id),
            hold_minutes=max(15, args.hold_minutes),
        )
    except (subprocess.SubprocessError, ValueError, OSError, TypeError, KeyError) as exc:
        clear, reason = False, f"run history unavailable ({type(exc).__name__}); fail closed"
    print(f"News flash guard: {'clear' if clear else 'hold'}: {reason}")
    return 0 if clear else 3


if __name__ == "__main__":
    raise SystemExit(main())
