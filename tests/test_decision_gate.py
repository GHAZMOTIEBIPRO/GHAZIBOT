"""Paper-only decision governance: separate roles, hash-bound approvals, RISK reduce-only, exact EXECUTOR,
log before execution, fail closed. Synthetic values only (no market data)."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from options_radar import decision_gate as g

NOW = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
LIMITS = {"max_position": 2, "max_trade_loss": 300.0, "max_daily_loss": 600.0, "max_open_risk": 900.0,
          "max_positions": 3, "max_quote_age_s": 60}
ACCOUNT = {"kill_switch": False, "open_risk": 0.0, "realized_loss_today": 0.0, "positions": 0}
ACTORS = {"DATA_GUARD": "guard", "ANALYST": "analyst-b", "SKEPTIC": "skeptic", "RISK": "risk"}


def decision(**kw):
    base = g.Decision(decision_id="d1", version=1, author="scout", engine="OPTIONS", instrument_id="TEST-CALL-1",
                      side="BUY_CALL", quantity=1, unit_premium=2.5, multiplier=100, fees=1.3,
                      trigger="test trigger", invalidation="test invalidation", targets=("T1", "T2"),
                      exit_plan="time stop 15:30 NY", expires_at=NOW + timedelta(minutes=30))
    return replace(base, **kw)


def approvals(d, actors=None, verdicts=None):
    h = g.decision_hash(d)
    actors, verdicts = actors or ACTORS, verdicts or {}
    return [g.Approval(role, actor, h, verdicts.get(role, "APPROVE")) for role, actor in actors.items()]


def gate(d, **kw):
    log = g.log_append([], "PRE_EXECUTION", g.decision_hash(d), NOW - timedelta(seconds=5))
    args = {"state": "APPROVED_PAPER",
            "evidence": {"complete": True, "conflict": False, "as_of": NOW - timedelta(seconds=10)},
            "approvals": approvals(d), "limits": LIMITS, "account": ACCOUNT, "log": log, "now": NOW, "filled": set()}
    return {**args, **kw}


def order(d, **kw):
    return {"decision_hash": g.decision_hash(d), "instrument_id": d.instrument_id, "side": d.side,
            "quantity": d.quantity, **kw}


def test_a_fully_reviewed_paper_decision_fills_in_local_simulation_only():
    d = decision()
    out = g.paper_fill(d, order(d), **gate(d))
    assert out["status"] == "PAPER_FILLED" and out["venue"] == "LOCAL_SIMULATION"
    assert out["max_loss"] == pytest.approx(2.5 * 100 + 1.3)  # the whole premium can be lost


def test_live_mode_and_selling_are_refused_whatever_the_approvals():
    d = decision(mode="LIVE")
    assert "LIVE_DISABLED" in g.paper_fill(d, order(d), **gate(d))["reasons"]
    d = decision(side="SELL_CALL")
    assert "SIDE_OUT_OF_SCOPE" in g.paper_fill(d, order(d), **gate(d))["reasons"]


def test_no_role_approves_its_own_work_and_roles_need_distinct_actors():
    d = decision()
    own = {**ACTORS, "ANALYST": "scout"}  # the author signs as analyst
    assert "SELF_APPROVAL" in g.may_execute_paper(d, **gate(d, approvals=approvals(d, own)))
    same = {**ACTORS, "SKEPTIC": "guard"}  # one actor in two roles
    assert "APPROVERS_NOT_DISTINCT" in g.may_execute_paper(d, **gate(d, approvals=approvals(d, same)))
    missing = {k: v for k, v in ACTORS.items() if k != "SKEPTIC"}
    assert "MISSING_APPROVAL:SKEPTIC" in g.may_execute_paper(d, **gate(d, approvals=approvals(d, missing)))
    vetoed = approvals(d, verdicts={"SKEPTIC": "REJECT"})
    assert "REJECTED_BY_REVIEW:SKEPTIC" in g.may_execute_paper(d, **gate(d, approvals=vetoed))


def test_risk_only_reduces_and_a_reduction_needs_fresh_approvals():
    d = decision(quantity=2)
    with pytest.raises(PermissionError):
        g.risk_reduce(d, 3)
    with pytest.raises(PermissionError):
        g.risk_reduce(d, 0)
    smaller = g.risk_reduce(d, 1)
    assert smaller.version == 2 and g.decision_hash(smaller) != g.decision_hash(d)
    stale = gate(smaller, approvals=approvals(d))  # approvals of the old version
    reasons = g.may_execute_paper(smaller, **stale)
    assert {f"MISSING_APPROVAL:{r}" for r in g.REQUIRED_ROLES} <= set(reasons)


def test_executor_refuses_any_order_that_differs_from_the_approved_version():
    d = decision()
    for change in ({"quantity": 2}, {"side": "BUY_PUT"}, {"instrument_id": "OTHER"}, {"decision_hash": "x"}):
        assert g.paper_fill(d, order(d, **change), **gate(d))["reasons"] == ["ORDER_DIFFERS_FROM_APPROVAL"]
    edited = decision(invalidation="looser")  # any material edit changes the hash the approvals bind
    assert "MISSING_APPROVAL:RISK" in g.may_execute_paper(edited, **gate(edited, approvals=approvals(d)))


def test_risk_limits_and_account_state_fail_closed():
    d = decision()
    for bad in (None, float("nan"), float("inf"), True, 0):
        assert g.may_execute_paper(d, **gate(d, limits={**LIMITS, "max_trade_loss": bad})) == ["RISK_LIMITS_MISSING"]
    for switch in (True, None, "false", 0):  # only an explicit False lets the gate continue
        assert g.may_execute_paper(d, **gate(d, account={**ACCOUNT, "kill_switch": switch})) == ["KILL_SWITCH"]
    assert g.may_execute_paper(d, **gate(d, account={"open_risk": 0.0})) == ["KILL_SWITCH"]  # unknown state
    for broken in ({"kill_switch": False}, {**ACCOUNT, "open_risk": None}, {**ACCOUNT, "positions": float("nan")},
                   {**ACCOUNT, "realized_loss_today": -50.0}):  # unread, unknown, or a loss with the wrong sign
        assert g.may_execute_paper(d, **gate(d, account=broken)) == ["ACCOUNT_STATE_MISSING"]
    big = decision(quantity=2)
    assert {"MAX_TRADE_LOSS"} <= set(g.may_execute_paper(big, **gate(big)))
    tiny = {**LIMITS, "max_trade_loss": 1000.0}
    full = {**ACCOUNT, "positions": 3, "open_risk": 800.0, "realized_loss_today": 500.0}
    assert {"MAX_POSITIONS", "MAX_OPEN_RISK", "MAX_DAILY_LOSS"} <= set(
        g.may_execute_paper(d, **gate(d, limits=tiny, account=full)))
    mini = decision(multiplier=10)  # the contract's own multiplier, never an assumed 100
    assert mini.max_loss() == pytest.approx(2.5 * 10 + 1.3)


def test_evidence_must_be_complete_fresh_and_consistent_and_the_decision_unexpired():
    d = decision()
    ev = {"complete": True, "conflict": False, "as_of": NOW - timedelta(seconds=10)}
    assert g.may_execute_paper(d, **gate(d, evidence={**ev, "complete": False})) == ["EVIDENCE_INCOMPLETE"]
    assert g.may_execute_paper(d, **gate(d, evidence={**ev, "conflict": True})) == ["EVIDENCE_CONFLICT"]
    for as_of in (NOW - timedelta(seconds=61), NOW + timedelta(seconds=5), None):
        assert g.may_execute_paper(d, **gate(d, evidence={**ev, "as_of": as_of})) == ["EVIDENCE_STALE"]
    late = decision(expires_at=NOW)
    assert "EXPIRED" in g.may_execute_paper(late, **gate(late))
    naive = NOW.replace(tzinfo=None)  # an unzoned clock fails closed instead of raising
    assert g.may_execute_paper(d, **gate(d, evidence={**ev, "as_of": naive - timedelta(seconds=5)})) == \
        ["EVIDENCE_STALE"]
    unzoned = decision(expires_at=naive + timedelta(hours=1))
    assert "EXPIRED" in g.may_execute_paper(unzoned, **gate(unzoned))
    assert {"EXPIRED", "EVIDENCE_STALE"} <= set(g.may_execute_paper(d, **gate(d, now=naive)))


def test_the_audit_log_is_required_before_execution_and_tamper_evident():
    d = decision()
    h = g.decision_hash(d)
    assert g.may_execute_paper(d, **gate(d, log=[])) == ["NO_PRE_EXECUTION_RECORD"]
    other = g.log_append([], "PRE_EXECUTION", "another-hash", NOW)
    assert g.may_execute_paper(d, **gate(d, log=other)) == ["NO_PRE_EXECUTION_RECORD"]
    log = g.log_append(g.log_append([], "DISCOVERED", h, NOW), "PRE_EXECUTION", h, NOW)
    assert g.log_verify(log)
    tampered = [log[0], {**log[1], "event": "APPROVED"}]
    assert g.may_execute_paper(d, **gate(d, log=tampered)) == ["AUDIT_LOG_BROKEN"]
    dropped = [log[1]]  # an entry removed from the chain
    assert not g.log_verify(dropped)


def test_one_fill_per_decision_whatever_version_follows():
    d = decision(quantity=2)
    wide = {**LIMITS, "max_trade_loss": 1000.0}
    assert g.paper_fill(d, order(d), **gate(d, filled={"d1"}, limits=wide))["reasons"] == ["DUPLICATE_ORDER"]
    smaller = g.risk_reduce(d, 1)  # a fresh, fully approved version of an already filled decision
    assert g.paper_fill(smaller, order(smaller), **gate(smaller, filled={"d1"}))["reasons"] == ["DUPLICATE_ORDER"]


def test_only_an_approved_paper_decision_fills():
    d = decision()
    for state in ("CANCELLED", "REJECTED", "EXPIRED", "WAIT_TRIGGER", "PAPER_FILLED"):
        assert g.paper_fill(d, order(d), **gate(d, state=state))["reasons"] == ["STATE_NOT_APPROVED_PAPER"]


def test_state_machine_has_no_way_back_from_a_terminal_state():
    assert g.transition("WAIT_TRIGGER", "APPROVED_PAPER") == "APPROVED_PAPER"
    for bad in (("DISCOVERED", "APPROVED_PAPER"), ("REJECTED", "WATCH"), ("PAPER_FILLED", "APPROVED_PAPER"),
                ("EXPIRED", "PAPER_FILLED")):
        with pytest.raises(ValueError):
            g.transition(*bad)
