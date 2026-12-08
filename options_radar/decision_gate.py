"""Paper-only decision governance: the deterministic GATEKEEPER, RISK and EXECUTOR rules (GHAZI Ω-04, Ω-10).

Nothing here talks to a broker, and LIVE is refused unconditionally (AGENTS.md: never add automated broker
order submission). The roles are separate identities checked in code, not by prompt wording:
- the author of a decision can never approve it, and each required role needs a different actor;
- each approval binds the exact decision hash. Any change to the instrument, side, size, premium, trigger,
  invalidation, targets, exit plan or expiry changes the hash, so earlier approvals no longer apply;
- RISK may only reduce the size, and a reduction is a new version that needs fresh approvals;
- the EXECUTOR fills, in local simulation only, an order identical to the approved version, and only once;
- a pre-execution record in the hash-chained audit log is required, and a broken chain blocks everything;
- missing risk limits, an active kill switch, incomplete, stale or conflicting evidence, or an expired
  decision block execution (fail closed).

Independence level, stated rather than assumed: these are deterministic checks over separate identities. They
are not separate models, and an approval is only as independent as whoever supplies it.
Scope: long premium only (buying a CALL or a PUT). Selling and uncovered structures are refused. The maximum
loss counts the full premium x the contract's own multiplier x quantity + fees, because a stop is not a price
guarantee and 0DTE premium can go to zero.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Any

STATES = ("DISCOVERED", "WATCH", "WAIT_TRIGGER", "REJECTED", "APPROVED_PAPER", "EXPIRED", "CANCELLED",
          "PAPER_FILLED", "CLOSED")
TRANSITIONS: dict[str, frozenset[str]] = {
    "DISCOVERED": frozenset({"WATCH", "REJECTED", "CANCELLED", "EXPIRED"}),
    "WATCH": frozenset({"WAIT_TRIGGER", "REJECTED", "CANCELLED", "EXPIRED"}),
    "WAIT_TRIGGER": frozenset({"APPROVED_PAPER", "REJECTED", "CANCELLED", "EXPIRED"}),
    "APPROVED_PAPER": frozenset({"PAPER_FILLED", "CANCELLED", "EXPIRED"}),
    "PAPER_FILLED": frozenset({"CLOSED"}),
    "REJECTED": frozenset(), "EXPIRED": frozenset(), "CANCELLED": frozenset(), "CLOSED": frozenset(),
}
REQUIRED_ROLES = ("DATA_GUARD", "ANALYST", "SKEPTIC", "RISK")
SIDES = ("BUY_CALL", "BUY_PUT")
LIMIT_KEYS = ("max_position", "max_trade_loss", "max_daily_loss", "max_open_risk", "max_positions",
              "max_quote_age_s")


@dataclass(frozen=True)
class Decision:
    decision_id: str
    version: int
    author: str
    engine: str
    instrument_id: str
    side: str
    quantity: int
    unit_premium: float  # the entry assumption per unit (the ask at the decision), not a fill
    multiplier: int  # the contract's own deliverable multiplier; never assumed to be 100
    fees: float
    trigger: str
    invalidation: str
    targets: tuple[str, ...]
    exit_plan: str
    expires_at: datetime
    mode: str = "PAPER"

    def max_loss(self) -> float:
        return self.unit_premium * self.multiplier * self.quantity + self.fees


@dataclass(frozen=True)
class Approval:
    role: str
    actor: str
    decision_hash: str
    verdict: str  # APPROVE or REJECT
    reason: str = ""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def decision_hash(d: Decision) -> str:
    return hashlib.sha256(_canonical(asdict(d)).encode()).hexdigest()


def transition(state: str, new: str) -> str:
    if new not in TRANSITIONS.get(state, frozenset()):
        raise ValueError(f"TRANSITION_NOT_ALLOWED:{state}->{new}")
    return new


def risk_reduce(d: Decision, quantity: int) -> Decision:
    """RISK may lower the size, never raise it; the result is a new version that needs fresh approvals."""
    if not 0 < quantity <= d.quantity:
        raise PermissionError("RISK_MAY_ONLY_REDUCE")
    return d if quantity == d.quantity else replace(d, quantity=quantity, version=d.version + 1)


def log_append(log: list[dict], event: str, d_hash: str, at: datetime, detail: dict | None = None) -> list[dict]:
    """Append-only, hash-chained audit log; returns a new list and never edits an earlier entry."""
    entry = {"seq": len(log), "event": event, "decision_hash": d_hash, "at": at.isoformat(),
             "detail": detail or {}, "prev": log[-1]["hash"] if log else None}
    return [*log, {**entry, "hash": hashlib.sha256(_canonical(entry).encode()).hexdigest()}]


def log_verify(log: list[dict]) -> bool:
    prev = None
    for i, e in enumerate(log):
        body = {k: v for k, v in e.items() if k != "hash"}
        if e.get("seq") != i or e.get("prev") != prev:
            return False
        if hashlib.sha256(_canonical(body).encode()).hexdigest() != e.get("hash"):
            return False
        prev = e["hash"]
    return True


def _approval_reasons(d: Decision, h: str, approvals: list[Approval]) -> list[str]:
    binding = [a for a in approvals if a.decision_hash == h]
    reasons = ["REJECTED_BY_REVIEW:" + a.role for a in binding if a.verdict != "APPROVE"]
    approved: dict[str, str] = {}
    for a in binding:
        if a.verdict == "APPROVE" and a.role in REQUIRED_ROLES:
            approved.setdefault(a.role, a.actor)
    reasons += ["MISSING_APPROVAL:" + r for r in REQUIRED_ROLES if r not in approved]
    actors = list(approved.values())
    if len(set(actors)) != len(actors):
        reasons.append("APPROVERS_NOT_DISTINCT")
    if d.author in actors:
        reasons.append("SELF_APPROVAL")
    return reasons


def _risk_reasons(d: Decision, limits: dict[str, Any], account: dict[str, Any]) -> list[str]:
    if account.get("kill_switch", True):
        return ["KILL_SWITCH"]  # unknown kill-switch state counts as active
    if any(not isinstance(limits.get(k), (int, float)) or limits[k] <= 0 for k in LIMIT_KEYS):
        return ["RISK_LIMITS_MISSING"]
    loss = d.max_loss()
    checks = (("MAX_POSITION", d.quantity > limits["max_position"]),
              ("MAX_TRADE_LOSS", loss > limits["max_trade_loss"]),
              ("MAX_OPEN_RISK", account.get("open_risk", 0.0) + loss > limits["max_open_risk"]),
              ("MAX_DAILY_LOSS", account.get("realized_loss_today", 0.0) + loss > limits["max_daily_loss"]),
              ("MAX_POSITIONS", account.get("positions", 0) >= limits["max_positions"]))
    return [name for name, failed in checks if failed]


def may_execute_paper(d: Decision, *, evidence: dict[str, Any], approvals: list[Approval], limits: dict[str, Any],
                      account: dict[str, Any], log: list[dict], now: datetime, filled: set[str]) -> list[str]:
    """Every failing rule as a reason code; an empty list is the only 'may execute (paper)'."""
    h = decision_hash(d)
    reasons: list[str] = []
    if d.mode != "PAPER":
        reasons.append("LIVE_DISABLED")
    if d.side not in SIDES:
        reasons.append("SIDE_OUT_OF_SCOPE")
    if not (d.quantity > 0 and d.multiplier > 0 and d.unit_premium > 0 and d.fees >= 0):
        reasons.append("INVALID_SIZE_OR_PRICE")
    if now >= d.expires_at:
        reasons.append("EXPIRED")
    if not evidence.get("complete"):
        reasons.append("EVIDENCE_INCOMPLETE")
    if evidence.get("conflict"):
        reasons.append("EVIDENCE_CONFLICT")
    as_of = evidence.get("as_of")
    age = (now - as_of).total_seconds() if isinstance(as_of, datetime) else None
    max_age = limits.get("max_quote_age_s")
    if age is None or age < 0 or not isinstance(max_age, (int, float)) or age > max_age:
        reasons.append("EVIDENCE_STALE")
    reasons += _approval_reasons(d, h, approvals)
    reasons += _risk_reasons(d, limits, account)
    if not log_verify(log):
        reasons.append("AUDIT_LOG_BROKEN")
    elif not any(e["event"] == "PRE_EXECUTION" and e["decision_hash"] == h for e in log):
        reasons.append("NO_PRE_EXECUTION_RECORD")
    if h in filled:
        reasons.append("DUPLICATE_ORDER")
    return reasons


def paper_fill(d: Decision, order: dict[str, Any], **gate: Any) -> dict[str, Any]:
    """EXECUTOR: a local simulated fill of exactly the approved version, never a broker order."""
    h = decision_hash(d)
    expected = {"decision_hash": h, "instrument_id": d.instrument_id, "side": d.side, "quantity": d.quantity}
    if {k: order.get(k) for k in expected} != expected:
        return {"status": "REJECTED", "reasons": ["ORDER_DIFFERS_FROM_APPROVAL"], "decision_hash": h}
    reasons = may_execute_paper(d, **gate)
    if reasons:
        return {"status": "REJECTED", "reasons": reasons, "decision_hash": h}
    return {"status": "PAPER_FILLED", "decision_hash": h, "venue": "LOCAL_SIMULATION",
            "fill_model": "ask_at_decision_assumed", "max_loss": d.max_loss()}
