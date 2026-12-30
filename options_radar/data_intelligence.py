"""Owner-only one-minute ingestion. Public output contains quality counts only."""
from datetime import timedelta
from math import isclose, isfinite

from options_radar.output_policy import decide

PRIORITY = ("SPY", "QQQ", "NVDA", "TSLA", "AMD", "MU")
STEP = timedelta(minutes=1)


def window(sessions, now):
    """Last sixty contiguous regular minutes ending on a completed five-minute boundary."""
    for start, close in reversed(sessions):
        stop = min(close, now - 16 * STEP)
        end = start + ((stop - start) // (5 * STEP)) * (5 * STEP)
        if end - start >= 60 * STEP:
            return end - 60 * STEP, end
    return None


def reconcile(one, five, start):
    for rows, width in ((one, 1), (five, 5)):
        if ([r["t"] for r in rows] != [start + i * STEP for i in range(0, 60, width)]
                or any(r["volume"] is None or not isfinite(r["volume"]) or r["volume"] <= 0 for r in rows)):
            return "INCOMPLETE"
    for i, reference in enumerate(five):
        block = one[5*i:5*i+5]
        reconstructed = dict(open=block[0]["open"], high=max(r["high"] for r in block),
                             low=min(r["low"] for r in block), close=block[-1]["close"],
                             volume=sum(r["volume"] for r in block))
        if any(not isclose(value, reference[k], rel_tol=0, abs_tol=1e-6)
               for k, value in reconstructed.items()):
            return "CONFLICT"
    return "MATCH"


def audit(private, sessions, now, env):
    if (private.get("enabled") is not True or private.get("reason") != "OWNER_AUTHORIZED_INTERNAL_USE"
            or private.get("account_stop") or private.get("skipped_for_time")
            or not all(decide("alpaca_iex", key, env).allowed for key in ("fetch", "compute"))):
        return None
    from options_radar.bar_providers import AlpacaBars
    from options_radar.ohlcv_quality import check_bars

    span = window(sessions, now)
    if not span:
        return None
    start, end = span
    batch = AlpacaBars(env, now=now).multi_bars(list(PRIORITY), "1m", start, end - STEP)
    if batch["status"] != "OK":
        return None
    counts = {"MATCH": 0, "CONFLICT": 0, "INCOMPLETE": 0}
    for symbol in PRIORITY:
        plan = private.get("plans", {}).get(symbol, {})
        reference = plan.pop("_minute_reference", None)
        feed = batch["feed"].get(symbol)
        status = "INCOMPLETE"
        if (reference and feed in {"sip", "iex"} and plan.get("provider") == f"alpaca_{feed}"
                and plan.get("available") and "5m" in plan.get("verified_windows", [])):
            result = check_bars(batch["bars"].get(symbol), interval="1m", as_of=end, feed=feed,
                                adjustment="split", need=60)
            if result["status"] == "OK":
                status = reconcile(result["clean"], reference, start)
            if status == "MATCH":
                plan["minute_window"] = {"feed": feed, "end": end.isoformat(), "execution_eligible": False,
                                         "bars": result["clean"]}
        counts[status] += 1
    return {"schema": "ghazi.minute_audit.v1", "end": end.isoformat(), "requested": len(PRIORITY),
            "counts": counts, "family": "alpaca", "delay_minutes": 16, "execution_eligible": False}
