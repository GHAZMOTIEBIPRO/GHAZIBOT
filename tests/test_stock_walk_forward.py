from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timedelta

from options_radar.stock_walk_forward import (
    coverage_gap_diagnostics,
    run_stock_walk_forward,
)


def _audit(*, sessions: int = 12, rows_per_session: int = 12) -> dict:
    records = {}
    start = date(2026, 7, 1)
    for session_index in range(sessions):
        session = (start + timedelta(days=session_index)).isoformat()
        for row_index in range(rows_per_session):
            score = 68.0 + row_index * 2.2
            success = row_index >= 4
            signal_id = f"s{session_index:02d}-{row_index:02d}"
            records[signal_id] = {
                "signal_id": signal_id,
                "signal_time": f"{session}T15:00:00+00:00",
                "signal_session_valid": True,
                "signal_session_date": session,
                "symbol": f"T{row_index:02d}",
                "entry_score": score,
                "entry_score_band": "90-100" if score >= 90 else "80-89" if score >= 80 else "72-79" if score >= 72 else "65-71",
                "entry_stage": "EXPLOSION" if row_index >= 6 else "IGNITION",
                "market_regime": "risk_on",
                "cause_tier": "A_OFFICIAL" if row_index >= 8 else "unknown",
                "audit_status": "success" if success else "failed",
                "audit_terminal_at": f"{session}T15:30:00+00:00",
                "audited_at": f"{session}T20:00:00+00:00",
                "measurement_policy": {
                    "measurement_version": 2,
                    "bar_completion_enforced_as_of": True,
                },
                "coverage": {"60m": True},
                "checkpoints": {
                    "60m": {
                        "coverage_qualified": True,
                        "observed_at": f"{session}T16:00:00+00:00",
                        "directional_return_pct": 8.0 if success else -6.0,
                    }
                },
            }
    return {
        "mode": "HISTORICAL_5M_OUTCOME_AUDIT",
        "decision_authority": False,
        "records": records,
        "coverage": {
            "coverage_60m_pct": 100.0,
            "independent_60m_sessions": sessions,
        },
        "promotion_gate": {"coverage_ready": sessions >= 10},
    }


def test_walk_forward_fails_closed_before_coverage_gate() -> None:
    audit = _audit(sessions=3)
    audit["coverage"]["coverage_60m_pct"] = 38.41
    audit["promotion_gate"]["coverage_ready"] = False

    report = run_stock_walk_forward(audit)

    assert report["status"] == "NOT_READY"
    assert report["gate"]["ready"] is False
    assert report["research_passed"] is False
    assert report["live_promotion_allowed"] is False
    assert report["folds"] == []


def test_walk_forward_uses_prior_sessions_only_and_never_enables_live() -> None:
    report = run_stock_walk_forward(_audit())

    assert report["gate"]["ready"] is True
    assert report["status"] in {"PASSED_RESEARCH_GATE", "FAILED_RESEARCH_GATE"}
    assert report["metrics"]["oos_sessions"] >= 4
    assert report["metrics"]["oos_records"] >= 40
    assert report["data_policy"]["random_split_allowed"] is False
    assert report["data_policy"]["future_session_training_allowed"] is False
    assert report["live_promotion_allowed"] is False

    for fold in report["folds"]:
        assert fold["test_session"] not in fold["train_sessions"]
        assert all(session < fold["test_session"] for session in fold["train_sessions"])
        assert datetime.fromisoformat(fold["latest_train_label_available_at"]) < datetime.fromisoformat(
            fold["train_label_cutoff_at"]
        )


def test_future_outcome_changes_cannot_rewrite_earlier_fold() -> None:
    original = _audit()
    changed_future = deepcopy(original)
    last_session = max(row["signal_session_date"] for row in changed_future["records"].values())
    for row in changed_future["records"].values():
        if row["signal_session_date"] == last_session:
            row["audit_status"] = "failed" if row["audit_status"] == "success" else "success"

    first_report = run_stock_walk_forward(original)
    second_report = run_stock_walk_forward(changed_future)

    earlier_first = [fold for fold in first_report["folds"] if fold["test_session"] < last_session]
    earlier_second = [fold for fold in second_report["folds"] if fold["test_session"] < last_session]
    assert earlier_first == earlier_second


def test_walk_forward_keeps_unqualified_or_invalid_rows_out_of_binary_metrics() -> None:
    audit = _audit()
    audit["records"]["invalid"] = {
        "signal_id": "invalid",
        "signal_time": "2026-07-01T15:00:00+00:00",
        "signal_session_valid": False,
        "signal_session_date": "2026-07-01",
        "entry_score": 100.0,
        "audit_status": "success",
        "coverage": {"60m": True},
        "checkpoints": {"60m": {"coverage_qualified": True, "directional_return_pct": 99.0}},
    }
    audit["records"]["unqualified"] = {
        "signal_id": "unqualified",
        "signal_time": "2026-07-01T15:00:00+00:00",
        "signal_session_valid": True,
        "signal_session_date": "2026-07-01",
        "entry_score": 100.0,
        "audit_status": "success",
        "coverage": {"60m": False},
        "checkpoints": {"60m": {"coverage_qualified": False, "directional_return_pct": 99.0}},
    }

    report = run_stock_walk_forward(audit)

    expected = 12 * 12
    assert report["metrics"]["eligible_decisive_records"] == expected

def test_missing_60m_reasons_are_observations_not_imputed_hits() -> None:
    report = {
        "coverage": {"eligible_records": 4, "covered_60m": 1},
        "records": {
            "a": {"signal_session_valid": True, "coverage": {"60m": True},
                  "audit_status": "success"},
            "b": {"signal_session_valid": True, "coverage": {"60m": False},
                  "audit_reason": "no_post_signal_5m_bars", "audit_status": "pending"},
            "c": {"signal_session_valid": True, "coverage": {"60m": False},
                  "audit_status": "pending"},
            "d": {"signal_session_valid": True, "coverage": {"60m": False},
                  "audit_status": "unavailable"},
        },
    }
    diagnostic = coverage_gap_diagnostics(report)
    assert diagnostic["missing_60m_records"] == 3
    assert diagnostic["additional_records_needed_at_fixed_denominator"] == 3
    assert diagnostic["missing_reason_counts_observed"] == {
        "NO_POST_SIGNAL_BARS": 1,
        "PENDING_OR_UNFINISHED": 1,
        "OTHER_MISSING_60M": 1,
    }
    assert diagnostic["missing_reason_count_is_exhaustive"] is True
    assert diagnostic["policy"] == "NO_SYNTHETIC_BACKFILL_OR_PROFIT_CLAIM"
    assert report["coverage"]["covered_60m"] == 1


def test_pre_open_and_after_close_are_both_outside_the_diagnostic_denominator() -> None:
    report = {
        "coverage": {"eligible_records": 4, "covered_60m": 1,
                     "coverage_60m_not_applicable_after_close": 1,
                     "coverage_60m_not_applicable_before_open": 1},
        "records": {
            "a": {"signal_session_valid": True, "coverage": {"60m": True}},
            "b": {"signal_session_valid": True, "coverage": {"60m": False},
                  "coverage_60m_applicability": "NOT_APPLICABLE_HORIZON_AFTER_REGULAR_CLOSE"},
            "c": {"signal_session_valid": True, "coverage": {"60m": False},
                  "coverage_60m_applicability": "NOT_APPLICABLE_HORIZON_BEFORE_REGULAR_OPEN"},
            "d": {"signal_session_valid": True, "coverage": {"60m": False},
                  "audit_status": "pending"},
        },
    }
    diagnostic = coverage_gap_diagnostics(report)
    assert diagnostic["eligible_records"] == 2
    assert diagnostic["not_applicable_after_close_records"] == 1
    assert diagnostic["not_applicable_before_open_records"] == 1
    assert diagnostic["missing_60m_records"] == 1
    assert diagnostic["missing_reason_count_is_exhaustive"] is True


def test_late_prior_session_outcome_cannot_influence_next_fold() -> None:
    audit = _audit()
    row = audit["records"]["s05-00"]
    # Signal late on the previous session; its 24h barrier only resolves
    # AFTER the following session's first signal. Prior-day grouping alone
    # incorrectly treated the outcome as already known.
    row.update(
        signal_time="2026-07-06T19:00:00+00:00",
        audit_terminal_at="2026-07-07T16:00:00+00:00",
        audited_at="2026-07-07T17:00:00+00:00",
    )
    row["checkpoints"]["60m"]["observed_at"] = "2026-07-06T20:00:00+00:00"
    report = run_stock_walk_forward(audit)
    first_fold = report["folds"][0]
    assert first_fold["test_session"] == "2026-07-07"
    assert first_fold["purged_overlapping_train_records"] == 1
    assert first_fold["train_records"] == 71

    # Tomorrow's terminal label cannot change today's fit or metrics.
    row["audit_status"] = "success" if row["audit_status"] == "failed" else "failed"
    assert run_stock_walk_forward(audit)["folds"][0] == first_fold


def test_label_timing_must_be_complete_and_in_order() -> None:
    audit = _audit()
    records = audit["records"]
    records["s00-00"].pop("audit_terminal_at")
    records["s00-01"]["checkpoints"]["60m"].pop("observed_at")
    records["s00-02"]["audit_terminal_at"] = "2026-07-01T14:59:00+00:00"
    records["s00-03"]["audited_at"] = "2026-07-01T15:45:00+00:00"
    records["s00-04"]["audit_terminal_at"] = "2026-07-01T15:30:00"
    records["s00-05"]["checkpoints"]["60m"]["observed_at"] = "2026-07-01T16:30:00+00:00"
    report = run_stock_walk_forward(audit)
    metrics = report["metrics"]
    assert metrics["excluded_missing_or_invalid_label_timing_records"] == 6
    assert metrics["eligible_decisive_records"] == 12 * 12 - 6


def test_legacy_bar_start_requires_completion_before_cutoff() -> None:
    audit = _audit()
    row = audit["records"]["s05-00"]
    row.pop("measurement_policy")
    row["audit_terminal_at"] = "2026-07-07T03:57:00+00:00"
    row["audited_at"] = "2026-07-07T04:15:00+00:00"
    # Midnight New York is 04:00 UTC in July. A legacy bar timestamp
    # 03:57 cannot establish an outcome before its conservative +5m close.
    report = run_stock_walk_forward(audit)
    fold = report["folds"][0]
    assert fold["train_label_cutoff_at"] == "2026-07-07T04:00:00+00:00"
    assert fold["purged_overlapping_train_records"] == 1
    assert fold["train_records"] == 71


def test_descriptive_event_population_is_separate_from_training_labels() -> None:
    from options_radar.stock_walk_forward import _eligible_decisive_rows, _timed_decisive_rows

    audit = _audit()
    audit["records"]["s00-00"].pop("audit_terminal_at")
    descriptive = _eligible_decisive_rows(audit)
    timed, rejected = _timed_decisive_rows(audit)
    assert isinstance(descriptive, list) and len(descriptive) == 144
    assert rejected == 1 and len(timed) == 143
    assert all("_label_available_at" not in row for row in descriptive)


def test_cost_selection_ignores_test_labels_and_counts_missing_exits():
    audit = _audit()
    result = run_stock_walk_forward(audit)["cost_replay"]
    assert result["decision_authority"] is False
    assert result["baseline"]["net_pct"] == [7.94, 7.88, 7.78]
    row = audit["records"]["s11-11"]
    row["checkpoints"] = {}
    row["audit_status"] = "pending"
    changed = run_stock_walk_forward(audit)["cost_replay"]
    for key in ("baseline", "adjusted", "all"):
        assert changed[key]["selected"] == result[key]["selected"]
        assert changed[key]["measured"] == result[key]["measured"] - 1
