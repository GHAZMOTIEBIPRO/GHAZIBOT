"""Offline one-shot evaluation of frozen, chronological event studies. Never enables trading."""

import argparse
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

from options_radar.core_options_strategy import stamp


def score(votes):
    if len(votes) != 4 or any(type(x) is not int or not 0 <= x <= 3 for x in votes):
        raise ValueError("four integer scores, each 0..3")
    return sum(votes)


def values(rows, key):
    result = []
    for r in rows:
        x, fee, slip = r[key], r["fee"], r["slippage"]
        if (
            not all(type(n) in (float, int) and math.isfinite(n) for n in (x, fee, slip))
            or min(fee, slip) < 0
        ):
            raise ValueError("invalid costs or returns")
        result.append(x - fee - 3 * slip)
    return result


def check(rows, previous=None):
    for r in rows:
        seen, start, end = (stamp(r[k]) for k in ("known", "start", "end"))
        if not (seen and start and end and seen <= start < end <= datetime.now(timezone.utc)):
            return "TIMING"
        if previous and previous >= start:
            return "OVERLAP"
        previous = end
    net = values(rows, "gross")
    loss = -sum(x for x in net if x < 0)
    if sum(net) <= 0 or sum(x for x in net if x > 0) < 1.2 * loss:
        return "PROFIT_FACTOR"
    equity = peak = 1.0
    for x in net:
        equity *= 1 + x
        peak = max(peak, equity)
        if not math.isfinite(equity) or equity < 0.92 * peak:
            return "DRAWDOWN"
    if sum(sorted(net)[:-3]) <= 0 or sum(values(rows, "late")) <= 0:
        return "FRAGILE"
    return ""


def research(rows):
    if len(rows) < 90:
        return "SAMPLE"
    reason = check(rows)
    if reason:
        return reason
    net = values(rows, "gross")
    recent = net[-20:]
    if sum(x > 0 for x in recent) < 12 or median(recent) <= max(
        0, median(values(rows[-20:], "control"))
    ):
        return "SCREEN"
    for k in ("early_twin", "late_twin", "benchmark"):
        if mean(net) <= mean(values(rows, k)):
            return "CONTROL_" + k
    if sum(sum(net[i * len(net) // 3 : (i + 1) * len(net) // 3]) > 0 for i in range(3)) < 2:
        return "PERIODS"
    return ""


def evaluate(idea, train, read_holdout, db):
    # Identity excludes display name, researcher and tunable values.
    parts = [idea[k] for k in ("behavior", "trigger", "window")]
    if not all(isinstance(x, str) and x.strip() for x in parts):
        raise ValueError("missing identity")
    key = json.dumps([" ".join(x.casefold().split()) for x in parts])
    db.execute(
        "CREATE TABLE IF NOT EXISTS trials (identity TEXT PRIMARY KEY, result TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    with db:
        try:
            db.execute("INSERT INTO trials(identity,result) VALUES(?,?)", (key, "LOCKED"))
        except sqlite3.IntegrityError:
            return "DUPLICATE"
    result = "INVALID"
    try:
        if (
            not idea["lead"].strip()
            or not idea["critic"].strip()
            or idea["lead"].strip().casefold() == idea["critic"].strip().casefold()
        ):
            result = "REVIEW"
        elif min(score(idea["lead_scores"]), score(idea["critic_scores"])) < 9:
            result = "SCORE"
        elif len(idea["settings"]) > 3:
            result = "SETTINGS"
        else:
            result = research(train)
            if not result:
                hidden = read_holdout()
                if len(hidden) < 30 or len(train) != 3 * len(hidden):
                    result = "SPLIT"
                else:
                    result = check(hidden, stamp(train[-1]["end"])) or "PAPER_REVIEW_ONLY"
        return result
    finally:
        with db:
            db.execute("UPDATE trials SET result=? WHERE identity=?", (result, key))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("idea", "train", "holdout", "ledger"):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    with sqlite3.connect(a.ledger) as db:
        print(
            evaluate(
                json.loads(a.idea.read_text()),
                json.loads(a.train.read_text()),
                lambda: json.loads(a.holdout.read_text()),
                db,
            )
        )
