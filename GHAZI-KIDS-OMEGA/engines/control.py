"""Run controls (START / PAUSE / RESUME / EMERGENCY_STOP) and operating modes, plus the Cost Guard."""
from __future__ import annotations

import time

from engines.common import CONFIGS, DATA, db, load_json, save_json

CONTROL = DATA / "control.json"
STATES = {"START": "RUNNING", "RESUME": "RUNNING", "PAUSE": "PAUSED", "EMERGENCY_STOP": "STOPPED"}
MODES = ("DRY_RUN", "MANUAL_REVIEW", "AUTO_PRODUCTION", "APPROVED_PUBLICATION")
DEFAULT = {"state": "RUNNING", "mode": "MANUAL_REVIEW", "auto_publish_policy_approved": False}


class Halted(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


def get_control() -> dict:
    return {**DEFAULT, **(load_json(CONTROL, {}) or {})}


def set_control(action: str) -> dict:
    c = get_control()
    a = action.upper()
    if a in STATES:
        if c["state"] == "STOPPED" and a == "RESUME":
            raise Halted("EMERGENCY_STOP is latched: use START after review")
        c["state"] = STATES[a]
    elif a in MODES:
        if a == "AUTO_PRODUCTION" and not c["auto_publish_policy_approved"]:
            pass  # production may be automatic; publishing stays manual
        c["mode"] = a
    else:
        raise ValueError(f"unknown control {action}")
    c["updated_at"] = time.time()
    save_json(CONTROL, c)
    return c


def ensure_running() -> None:
    s = get_control()["state"]
    if s != "RUNNING":
        raise Halted(f"system is {s}")


def budget() -> dict:
    return load_json(CONFIGS / "budget.json")


def spend(video_id: str | None, category: str, provider: str, amount_usd: float, note: str = "") -> None:
    """Cost Guard: refuse any paid call that would exceed the approved budget (initially 0)."""
    b = budget()
    if amount_usd > 0:
        with db() as con:
            used = con.execute("SELECT COALESCE(SUM(amount_usd),0) FROM costs WHERE category='paid_service'").fetchone()[0]
        if used + amount_usd > b["paid_services_budget_usd"]:
            raise BudgetExceeded(f"{provider}: {amount_usd} USD would exceed budget {b['paid_services_budget_usd']} USD")
    with db() as con:
        con.execute("INSERT INTO costs VALUES (?,?,?,?,?,?)", (time.time(), video_id, category, provider, amount_usd, note))
