"""In-memory options paper session: agents, fill model, exits, and the public summary's content."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from options_radar import budget_screen
from options_radar import paper_session as ps

T0 = datetime(2026, 12, 8, 16, 0, tzinfo=timezone.utc)  # 11:00 New York
STOP = datetime(2026, 12, 8, 20, 45, tzinfo=timezone.utc)


def row(contract: str, *, ask: float = 2.5, bid: float = 2.4, cls: str = "UNUSUAL_ACTIVITY", shadow=None,
        typ: str = "CALL", change: float | None = 0.8, size=100, spread: float = 0.04, prev_close=None) -> dict:
    return {"contract": contract, "root": "SPY", "underlying": "SPY", "type": typ, "dte": 1, "ask": ask, "bid": bid,
            "contract_size": size, "spread_pct": spread, "quote_age_s": 5.0, "volume": 100.0, "class": cls,
            "shadow_class": shadow, "underlying_change_pct": change, "prev_close": prev_close}


def quote(bid: float, ask: float, at: datetime, age_s: float = 2.0) -> dict:
    return {"bid": bid, "ask": ask, "t": (at - timedelta(seconds=age_s)).isoformat()}


def session(**kw) -> ps.PaperSession:
    return ps.PaperSession(day="2026-12-08", time_stop=STOP, **kw)


def test_fill_at_fresh_ask_then_target_and_stop_at_bid():
    s = session(strategies=("S1_production",), picks=2)
    cands = s.scout(1, [row("A", ask=2.5), row("B", ask=2.6, spread=0.05)], T0)
    assert [c.decision.instrument_id for c in cands] == ["A", "B"]
    now = T0 + timedelta(seconds=30)
    s.review_and_fill(cands, {"A": quote(2.35, 2.45, now), "B": quote(2.5, 2.6, now)}, now)
    book = s.books["S1_production"]
    assert book.filled == 2 and {p.entry for p in book.open} == {2.45, 2.6}  # the fresh ask, not the scan ask
    later = now + timedelta(minutes=10)
    s.mark({"A": quote(3.7, 3.8, later), "B": quote(1.3, 1.4, later)}, later)  # A >= 1.5x, B <= 0.5x
    reasons = sorted(t["reason"] for t in book.closed)
    assert reasons == ["STOP", "TARGET"] and not book.open
    a = next(t for t in book.closed if t["reason"] == "TARGET")
    assert abs(a["r"] - ((3.7 - 2.45) * 100 - 1.3) / (2.45 * 100 + 1.3)) < 1e-9


def test_data_guard_and_skeptic_reject_without_filling():
    s = session(strategies=("S1_production",), picks=6)
    rows = [row("STALE"), row("CROSS"), row("WIDE"), row("CHASE", ask=2.5), row("MOVED", prev_close=1.0),
            row("NOQ")]
    cands = s.scout(1, rows, T0)
    now = T0 + timedelta(seconds=30)
    s.review_and_fill(cands, {"STALE": quote(2.4, 2.5, now, age_s=120), "CROSS": quote(2.6, 2.5, now),
                              "WIDE": quote(1.5, 2.5, now), "CHASE": quote(2.5, 2.6, now),
                              "MOVED": quote(2.3, 2.4, now)}, now)
    book = s.books["S1_production"]
    assert book.filled == 0 and not book.open
    assert book.rejected == {"DATA_GUARD:CROSSED": 1, "DATA_GUARD:NO_QUOTE": 1, "DATA_GUARD:QUOTE_STALE": 1,
                             "DATA_GUARD:SPREAD_WIDE": 1, "SKEPTIC:ASK_ABOVE_LIMIT": 1,
                             "SKEPTIC:MOVE_ALREADY_HAPPENED": 1}
    assert book.proposed == 6


def test_analyst_rejects_unknown_multiplier_and_late_entries():
    s = session(strategies=("S1_production",), picks=3)
    late = STOP - timedelta(minutes=20)
    cands = s.scout(4, [row("NOSIZE", size=None), row("LATE")], late)
    s.review_and_fill(cands, {"LATE": quote(2.4, 2.5, late)}, late)
    assert s.books["S1_production"].rejected == {"ANALYST:MULTIPLIER_UNKNOWN": 1, "ANALYST:TOO_CLOSE_TO_TIME_STOP": 1}


def test_risk_limits_cap_open_positions_per_book():
    s = session(strategies=("S1_production",), picks=6)
    rows = [row(f"C{i}") for i in range(6)]
    cands = s.scout(1, rows, T0)
    now = T0 + timedelta(seconds=10)
    s.review_and_fill(cands, {f"C{i}": quote(2.4, 2.5, now) for i in range(6)}, now)
    book = s.books["S1_production"]
    # the first failing limit is reported: four open positions already use most of the open-risk cap
    assert book.filled == ps.LIMITS["max_positions"] and book.rejected == {"RISK:MAX_OPEN_RISK": 2}
    assert not s.books["S1_production"].closed


def test_time_stop_exits_at_bid_and_missing_quote_is_a_total_loss():
    s = session(strategies=("S1_production",), picks=2)
    cands = s.scout(1, [row("A"), row("B")], T0)
    now = T0 + timedelta(seconds=10)
    s.review_and_fill(cands, {"A": quote(2.4, 2.5, now), "B": quote(2.4, 2.5, now)}, now)
    s.close_all({"A": quote(2.0, 2.1, STOP)}, STOP)
    closed = {t["reason"]: t for t in s.books["S1_production"].closed}
    assert set(closed) == {"TIME_STOP", "NO_EXIT_QUOTE_TOTAL_LOSS"}
    assert abs(closed["NO_EXIT_QUOTE_TOTAL_LOSS"]["r"] + 1.0) < 1e-9  # premium and both fees lost: exactly -1R


def test_stale_marks_are_counted_not_used():
    s = session(strategies=("S1_production",), picks=1)
    cands = s.scout(1, [row("A")], T0)
    s.review_and_fill(cands, {"A": quote(2.4, 2.5, T0)}, T0)
    later = T0 + timedelta(minutes=30)
    s.mark({"A": quote(0.1, 0.2, later, age_s=600)}, later)  # a stale collapse is not an observed stop
    assert s.polls == {"polls": 1, "stale_marks": 1} and len(s.books["S1_production"].open) == 1


def test_strategies_pick_by_their_own_rule_and_random_is_reproducible():
    rows = [row("P1", cls="CONFIRMED_BY_AVAILABLE_DATA", spread=0.08), row("P2", cls="EARLY_WATCH", spread=0.01),
            row("SH", cls="REJECTED", shadow="UNUSUAL_ACTIVITY"), row("UN", cls="REJECTED", spread=0.02),
            row("PUTUP", cls="UNUSUAL_ACTIVITY", typ="PUT", change=0.8)]
    ids = lambda xs: [r["contract"] for r in xs]
    assert ids(ps.pick("S1_production", rows, n=2, seed="x")) == ["P1", "PUTUP"]  # class first, then spread
    assert ids(ps.pick("S2_shadow_peer_band", rows, n=3, seed="x")) == ["SH"]
    assert ids(ps.pick("S3_unflagged", rows, n=3, seed="x")) == ["UN", "SH"]
    assert ids(ps.pick("S4_aligned", rows, n=5, seed="x")) == ["P1", "P2"]  # the put on an up day is not aligned
    assert ps.pick("S0_random_control", rows, n=2, seed="d:1") == ps.pick("S0_random_control", rows[::-1], n=2,
                                                                          seed="d:1")
    early = [row("QUIET", change=0.1, prev_close=2.2), row("MOVED", change=0.9, prev_close=2.2),
             row("PUMPED", change=0.1, prev_close=1.5), row("NOPREV", change=0.1),
             row("FLAT_UNFLAGGED", cls="REJECTED", change=0.0, prev_close=2.4)]
    assert ids(ps.pick("S5_early", early, n=5, seed="x")) == ["QUIET"]


def test_a_contract_is_proposed_once_per_strategy_per_day():
    s = session(strategies=("S1_production",), picks=1)
    assert len(s.scout(1, [row("A")], T0)) == 1
    assert s.scout(2, [row("A")], T0 + timedelta(hours=1)) == []


def test_summary_is_counts_and_r_only():
    s = session(picks=1)
    rows = [row("SPY261209C00700000", ask=2.5, shadow="EARLY_WATCH")]
    cands = s.scout(1, rows, T0)
    s.review_and_fill(cands, {"SPY261209C00700000": quote(2.41, 2.47, T0)}, T0)
    s.close_all({"SPY261209C00700000": quote(2.13, 2.2, STOP)}, STOP)
    out = s.summary()
    text = json.dumps(out)
    for private in ("SPY261209C00700000", "2.47", "2.13", "2.41"):
        assert private not in text
    assert out["log"]["verified"] and out["log"]["entries"] > 0
    assert set(out["strategies"]) == set(ps.STRATEGIES)
    assert out["assumptions"]["feed"] == "alpaca_indicative_not_opra"
    # one entry check per proposal, as counts: S3 (flagged row) and S5 (underlying already moved) propose nothing
    assert sum(out["entry_quote_age"].values()) == sum(v["proposed"] for v in out["strategies"].values()) == 4


def test_budget_screen_keeps_in_budget_rows_only_on_request():
    base = {"contract": "X", "bid": 2.4, "ask": 2.5, "dte": 1, "spread_pct": 0.04, "contract_size": 100,
            "quote_time": (T0 - timedelta(seconds=5)).isoformat(), "volume": 10.0, "type": "CALL"}

    def classify(r, age):
        return "EARLY_WATCH", ["volume 2.0x bucket median"]

    plain = budget_screen.screen([base], contracts_seen=1, at=T0, in_session=True, classify_row=classify)
    assert "in_budget_rows" not in plain
    kept = budget_screen.screen([base], contracts_seen=1, at=T0, in_session=True, classify_row=classify,
                                shadow_classify_row=lambda r, a: ("REJECTED", []), keep_in_budget=True)
    assert [(r["contract"], r["class"], r["shadow_class"]) for r in kept["in_budget_rows"]] == [
        ("X", "EARLY_WATCH", "REJECTED")]


def test_runner_time_stop_refusal_and_workflow_never_counts_a_main_push(monkeypatch):
    import pytest

    from scripts import run_paper_session as runner

    assert runner.time_stop_for(T0.date(), None) == STOP  # 15:45 New York
    early = datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)  # a 13:00 New York close
    assert runner.time_stop_for(early.date(), early) == early - timedelta(minutes=15)

    class Resp:
        status_code = 403

    monkeypatch.setattr(runner.requests, "get", lambda *a, **k: Resp())
    with pytest.raises(runner.Refused):
        runner.quotes(["A"], {})
    Resp.status_code = 429
    assert runner.quotes(["A"], {}) == {}  # no quote this poll; never a retry loop

    with open(".github/workflows/paper-session.yml", encoding="utf-8") as fh:
        text = fh.read()
    assert "branches-ignore:\n      - main" in text and "contents: read" in text
    assert "TELEGRAM" not in text and "ref: bot-state" not in text
    with open(".github/workflows/market-orchestrator.yml", encoding="utf-8") as fh:
        assert 'dispatch_if_stale paper-session.yml 600 "Options paper session"' in fh.read()
