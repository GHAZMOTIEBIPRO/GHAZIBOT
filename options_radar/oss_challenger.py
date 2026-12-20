"""Local-only outcome challenger. No fetching, publishing, predictions, or orders.

Uses existing omega_target_learning v2 records, never estimates option returns.
A simple portable rank-bucket model competes with the past-only base rate;
scikit-learn 1.8.0 can independently compete when already installed.
"""
from __future__ import annotations

import argparse
import json
import math
import unittest
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

MIN_TRAIN = 40
MIN_TEST = 20
MAX_RECORDS = 20000


@dataclass(frozen=True)
class Observation:
    issued: datetime
    known: datetime
    rank: float
    hit: int


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("missing time")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timezone missing")
    return result.astimezone(timezone.utc)


def extract(state, *, as_of, bucket, direction, source, interval, target="T1"):
    """One homogeneous underlying cohort; refuse unknown/legacy evidence."""
    signals = state.get("signals") if isinstance(state, dict) else None
    if not isinstance(signals, dict) or len(signals) > MAX_RECORDS:
        raise ValueError("invalid or oversized state")
    if not all(isinstance(x, str) and x.strip() and x.upper() not in {"UNKNOWN", "NONE"}
               for x in (bucket, direction, source, interval)):
        raise ValueError("explicit cohort and source required")
    if any(word in source.upper() for word in ("DEMO", "SYNTHETIC", "FICTIONAL")):
        raise ValueError("demo source")
    by_symbol_day, rejected = {}, Counter()
    for signal in signals.values():
        try:
            if not isinstance(signal, dict):
                raise ValueError("shape")
            audit = signal.get("data_audit") or {}
            t = (signal.get("targets") or {}).get(target) or {}
            if (t.get("horizon_bucket"), signal.get("direction"),
                    audit.get("source"), audit.get("selected_interval")) != (
                    bucket, direction, source, interval):
                continue
            if (signal.get("measurement_basis") != "underlying_ohlc_path"
                    or signal.get("research_only") is not True
                    or t.get("evaluation_version") != 2
                    or t.get("matured") is not True
                    or t.get("status") not in {"HIT", "FAILED", "MATURED_MISS"}):
                rejected["unresolved_ambiguous_or_legacy"] += 1
                continue
            issued = timestamp(signal.get("signal_time"))
            horizon = timestamp(t.get("horizon_close"))
            recorded = timestamp(signal.get("last_updated"))
            # Use the later of horizon completion + embargo and actual record update.
            # Never rely on a hit timestamp alone as evidence of when a label was known.
            known = max(recorded, horizon + timedelta(days=1))
            if not issued < horizon or not issued < recorded or known > as_of:
                rejected["future_or_bad_time"] += 1
                continue
            if t["status"] in {"HIT", "FAILED"}:
                event = timestamp(t.get("hit_at" if t["status"] == "HIT" else "stop_at"))
                if not issued <= event < horizon or event > recorded:
                    raise ValueError("event outside recorded horizon")
            elif t.get("coverage") != "LAST_SESSION_OBSERVED" or recorded < horizon:
                raise ValueError("incomplete miss")
            rank = signal.get("explosion_rank")
            if (isinstance(rank, bool) or not isinstance(rank, (int, float))
                    or not math.isfinite(rank) or not 0 <= rank <= 100):
                raise ValueError("rank")
            # Repeated same-symbol signals on the same UTC day are not independent.
            symbol = signal.get("symbol")
            if not isinstance(symbol, str) or not symbol.strip():
                raise ValueError("symbol")
            key = (symbol.upper(), issued.date())
            row = Observation(issued, known, float(rank), int(t["status"] == "HIT"))
            if key in by_symbol_day:
                rejected["duplicate_symbol_day"] += 1
                if issued >= by_symbol_day[key].issued:
                    continue
            by_symbol_day[key] = row
        except (ValueError, TypeError, AttributeError, OverflowError):
            rejected["invalid_record"] += 1
    return sorted(by_symbol_day.values(), key=lambda r: r.issued), dict(rejected)


def mean_loss(labels, probs):
    return sum((y - p) ** 2 for y, p in zip(labels, probs)) / len(labels)


def evaluate(rows, *, sklearn_enabled=True):
    # Split by date, not arbitrary shuffled rows. Holdout is never fitted.
    days = sorted({r.issued.date() for r in rows})
    out = {"authority": "SHADOW_RESEARCH_ONLY", "auto_promote": False,
           "decision_authority": False, "probabilities_exported": False,
           "observations": len(rows), "distinct_utc_days": len(days)}
    if len(days) < 10:
        return {**out, "status": "INSUFFICIENT_DAYS"}
    boundary = days[int(len(days) * 0.7)]
    cutoff = datetime.combine(boundary, datetime.min.time(), tzinfo=timezone.utc)
    train = [r for r in rows if r.issued < cutoff and r.known < cutoff]
    test = [r for r in rows if r.issued >= cutoff]
    out.update(train=len(train), holdout=len(test),
               embargoed=len(rows) - len(train) - len(test), cutoff=cutoff.isoformat())
    if (len(train) < MIN_TRAIN or len(test) < MIN_TEST
            or len({r.issued.date() for r in train}) < 20
            or len({r.issued.date() for r in test}) < 10
            or len({r.hit for r in train}) != 2 or len({r.hit for r in test}) != 2):
        return {**out, "status": "INSUFFICIENT_MATURED_HOLDOUT"}
    base = sum(r.hit for r in train) / len(train)
    labels = [r.hit for r in test]
    groups = {i: [r.hit for r in train if min(3, int(r.rank // 25)) == i]
              for i in range(4)}
    portable = []
    for r in test:
        group = groups[min(3, int(r.rank // 25))]
        portable.append((sum(group) + 10 * base) / (len(group) + 10))
    baseline = mean_loss(labels, [base] * len(test))
    losses = {"portable_rank_bucket": round(mean_loss(labels, portable), 8)}
    sklearn_status = "NOT_REQUESTED"
    if sklearn_enabled:
        try:
            import sklearn
            from sklearn.linear_model import LogisticRegression
            from sklearn.metrics import brier_score_loss
        except ImportError:
            sklearn_status = "NOT_INSTALLED_PORTABLE_AVAILABLE"
        else:
            if sklearn.__version__ != "1.8.0":
                sklearn_status = "UNREVIEWED_VERSION_PORTABLE_AVAILABLE"
            else:
                model = LogisticRegression(C=1.0, solver="lbfgs", max_iter=500)
                model.fit([[r.rank / 100] for r in train], [r.hit for r in train])
                probabilities = model.predict_proba([[r.rank / 100] for r in test])[:, 1]
                losses["sklearn_logistic"] = round(
                    float(brier_score_loss(labels, probabilities)), 8
                )
                sklearn_status = "TESTED_ON_LOCAL_COHORT"
    return {
        **out, "status": "HISTORICAL_HOLDOUT_ONLY",
        "baseline_brier": round(baseline, 8), "candidate_brier": losses,
        "sklearn": sklearn_status,
        "note": ("Lower loss is better. No independent future confirmation or probability claim. "
                 "Source is the signal-level last audit, not immutable target-level provenance."),
    }


def fixture():
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return [Observation(start + timedelta(days=i),
                        start + timedelta(days=i + 2),
                        float(90 if i % 2 else 10), i % 2)
            for i in range(120)]


class Tests(unittest.TestCase):
    def test_temporal_embargo(self):
        result = evaluate(fixture(), sklearn_enabled=False)
        self.assertEqual(result["status"], "HISTORICAL_HOLDOUT_ONLY")
        self.assertEqual(result["embargoed"], 2)
        self.assertLess(result["candidate_brier"]["portable_rank_bucket"],
                        result["baseline_brier"])
        self.assertFalse(result["decision_authority"])

    def test_insufficient(self):
        self.assertEqual(evaluate(fixture()[:8])["status"], "INSUFFICIENT_DAYS")

    def test_real_sklearn_if_present(self):
        result = evaluate(fixture())
        if result["sklearn"] != "TESTED_ON_LOCAL_COHORT":
            self.skipTest(result["sklearn"])
        self.assertLess(result["candidate_brier"]["sklearn_logistic"],
                        result["baseline_brier"])

    def test_extraction_rejects_future_ambiguous_and_legacy(self):
        def signal(i, status="HIT", version=2):
            return {
                "symbol": f"FIXTURE{i}", "signal_time": "2024-01-01T12:00:00Z",
                "last_updated": "2024-01-04T12:00:00Z",
                "direction": "UPSIDE", "explosion_rank": 80,
                "measurement_basis": "underlying_ohlc_path", "research_only": True,
                "data_audit": {"source": "TEST_FIXTURE", "selected_interval": "5m"},
                "targets": {"T1": {"horizon_bucket": "D1", "evaluation_version": version,
                                   "matured": True, "status": status,
                                   "horizon_close": "2024-01-03T21:00:00Z",
                                   "hit_at": "2024-01-02T12:00:00Z"}}
            }
        state = {"signals": {"1": signal(1), "2": signal(2, "AMBIGUOUS"),
                             "3": signal(3, version=1), "4": signal(1)}}
        state["signals"]["5"] = signal(5)
        state["signals"]["5"]["last_updated"] = "2025-01-01T00:00:00Z"
        rows, rejected = extract(
            state, as_of=timestamp("2024-02-01T00:00:00Z"), bucket="D1",
            direction="UPSIDE", source="TEST_FIXTURE", interval="5m")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rejected["unresolved_ambiguous_or_legacy"], 2)
        self.assertEqual(rejected["duplicate_symbol_day"], 1)
        self.assertEqual(rejected["future_or_bad_time"], 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--state", type=Path)
    parser.add_argument("--authorized-local-research", action="store_true")
    parser.add_argument("--bucket")
    parser.add_argument("--direction", choices=["UPSIDE", "DOWNSIDE"])
    parser.add_argument("--source")
    parser.add_argument("--interval")
    parser.add_argument("--target", choices=["T1", "T2", "T3"], default="T1")
    args = parser.parse_args()
    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
    if not args.state or not args.authorized_local_research:
        parser.error("owner-authorized local state and explicit cohort are required")
    if args.state.stat().st_size > 40_000_000:
        parser.error("state exceeds size limit")
    if args.source == "TEST_FIXTURE":
        parser.error("fixture source is for self-test only")
    rows, rejected = extract(json.loads(args.state.read_text(encoding="utf-8")),
                             as_of=datetime.now(timezone.utc), bucket=args.bucket,
                             direction=args.direction, source=args.source,
                             interval=args.interval, target=args.target)
    print(json.dumps({**evaluate(rows), "rejected": rejected}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
