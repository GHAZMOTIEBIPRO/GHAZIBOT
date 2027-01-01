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
    assert abs(a["r"] - ((3.7 - 2.45) * 100 - 4.58) / (2.45 * 100 + 4.58)) < 1e-9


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
    s = session(strategies=("S1_production",), picks=3)
    cands = s.scout(1, [row("A"), row("B"), row("C")], T0)
    now = T0 + timedelta(seconds=10)
    s.review_and_fill(cands, {k: quote(2.4, 2.5, now) for k in "ABC"}, now)
    # A fresh; C quiet (standing quote 250 s old, within the screen's 900 s); B no quote at all
    s.close_all({"A": quote(2.0, 2.1, STOP), "C": quote(2.3, 2.4, STOP, age_s=250)}, STOP)
    closed = {t["reason"]: t for t in s.books["S1_production"].closed}
    assert set(closed) == {"TIME_STOP", "TIME_STOP_QUOTE_AGED", "NO_EXIT_QUOTE_TOTAL_LOSS"}
    assert abs(closed["NO_EXIT_QUOTE_TOTAL_LOSS"]["r"] + 1.0) < 1e-9  # premium and both fees lost: exactly -1R
    assert closed["TIME_STOP_QUOTE_AGED"]["r"] > -0.1  # not booked as a total loss


def test_stale_marks_are_counted_not_used_and_a_fresh_zero_bid_is_a_stop():
    s = session(strategies=("S1_production",), picks=2)
    cands = s.scout(1, [row("A"), row("B")], T0)
    s.review_and_fill(cands, {"A": quote(2.4, 2.5, T0), "B": quote(2.4, 2.5, T0)}, T0)
    later = T0 + timedelta(minutes=30)
    s.mark({"A": quote(0.1, 0.2, later, age_s=600), "B": {"bid": 0, "ask": 0.05, "t": later.isoformat()}}, later)
    book = s.books["S1_production"]
    assert s.polls == {"polls": 1, "stale_marks": 1}  # A's stale collapse is not an observed stop
    assert [p.instrument_id for p in book.open] == ["A"] and book.closed[0]["reason"] == "STOP"
    assert abs(book.closed[0]["r"] + 1.0) < 1e-9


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


def test_a_contract_is_traded_once_but_a_passing_rejection_lets_it_be_proposed_again():
    s = session(strategies=("S1_production",), picks=1)
    cands = s.scout(1, [row("A")], T0)
    s.review_and_fill(cands, {"A": quote(2.4, 2.5, T0, age_s=600)}, T0)  # stale: a property of that moment
    assert s.books["S1_production"].rejected == {"DATA_GUARD:QUOTE_STALE": 1}
    later = T0 + timedelta(hours=1)
    again = s.scout(2, [row("A")], later)
    assert len(again) == 1
    s.review_and_fill(again, {"A": quote(2.4, 2.5, later)}, later)
    assert s.books["S1_production"].filled == 1
    assert s.scout(3, [row("A")], later + timedelta(hours=1)) == []  # filled: never bought twice in a day
    nosize = session(strategies=("S1_production",), picks=1)
    nosize.review_and_fill(nosize.scout(1, [row("N", size=None)], T0), {}, T0)
    assert nosize.scout(2, [row("N", size=None)], later) == []  # a lasting defect is not proposed again


def test_quote_time_tolerates_small_clock_skew_only():
    ahead = lambda s: {"bid": 2.4, "ask": 2.5, "t": (T0 + timedelta(seconds=s)).isoformat()}
    assert ps.fresh_quote(ahead(1), T0, 60)[0]["age_s"] == 0.0
    assert ps.fresh_quote(ahead(5), T0, 60) == (None, "QUOTE_STALE")
    assert ps.exit_bid(ahead(5), T0, 60) is None


def test_exit_bid_needs_only_the_bid_and_refuses_crossed_or_empty_books():
    t = (T0 - timedelta(seconds=3)).isoformat()
    assert ps.exit_bid({"bid": 1.2, "ask": None, "t": t}, T0, 60) == 1.2
    assert ps.exit_bid({"bid": 0, "ask": 0.05, "t": t}, T0, 60) == 0.0
    assert ps.exit_bid({"bid": 0, "ask": None, "t": t}, T0, 60) is None
    assert ps.exit_bid({"bid": 1.3, "ask": 1.2, "t": t}, T0, 60) is None
    assert ps.exit_bid({"bid": 1.2, "ask": 1.3}, T0, 60) is None  # no quote time: not bookable


def test_time_stop_books_a_bid_without_an_ask_and_a_fresh_zero_bid_at_zero():
    s = session(strategies=("S1_production",), picks=2)
    s.review_and_fill(s.scout(1, [row("A"), row("B")], T0), {k: quote(2.4, 2.5, T0) for k in "AB"}, T0)
    t = (STOP - timedelta(seconds=2)).isoformat()
    s.close_all({"A": {"bid": 2.2, "ask": None, "t": t}, "B": {"bid": 0, "ask": 0.05, "t": t}}, STOP)
    closed = sorted((t["reason"], round(t["r"], 6)) for t in s.books["S1_production"].closed)
    assert [c[0] for c in closed] == ["TIME_STOP", "TIME_STOP"]
    assert closed[0][1] == -1.0 and closed[1][1] < 0  # B at 0 is the whole premium and both fees


def test_public_summary_is_operational_counts_and_performance_stays_private():
    s = session(picks=1)
    rows = [row("SPY261209C00700000", ask=2.5, shadow="EARLY_WATCH")]
    cands = s.scout(1, rows, T0)
    s.review_and_fill(cands, {"SPY261209C00700000": quote(2.41, 2.47, T0)}, T0)
    s.close_all({"SPY261209C00700000": quote(2.13, 2.2, STOP)}, STOP)
    out = s.public_summary()
    text = json.dumps(out)
    for private in ("SPY261209C00700000", "2.47", "2.13", "2.41", "expectancy", "r_sorted", "profit_factor",
                    "wins", "exits", "mfe"):
        assert private not in text
    assert out["log"]["verified"] and out["log"]["entries"] > 0
    assert set(out["strategies"]) == set(ps.STRATEGIES)
    assert out["assumptions"]["feed"] == "alpaca_indicative_not_opra"
    # one entry check per proposal, as counts: S3 (flagged row) and S5 (underlying already moved) propose nothing
    assert sum(out["entry_quote_age"].values()) == sum(v["proposed"] for v in out["strategies"].values()) == 4
    perf = s.performance()
    assert perf["S1_production"]["closed"] == 1 and perf["S1_production"]["expectancy_r"] < 0
    message = ps.owner_message(s.day, perf, out)
    assert "جلسة ورقية" in message and "S1 المصنّف الحالي" in message and "SPY261209C00700000" not in message
    assert "2.47" not in message and "30 صفقة" in message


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
    assert "branches-ignore:\n      - main" in text and "contents: read" in text and "ref: bot-state" not in text
    assert "ghazi-paper-session-${{ github.event_name }}" in text  # a dry run never cancels the live run
    with open(".github/workflows/market-orchestrator.yml", encoding="utf-8") as fh:
        assert 'dispatch_if_stale paper-session.yml 25 "Options paper session"' in fh.read()


def test_scan_refusal_from_market_data_stops_but_a_trading_host_401_falls_through(monkeypatch):
    import pytest

    from scripts import run_paper_session as runner

    def plain(url, params, headers):
        return (403, None) if url.startswith(runner.hunter.DATA) else (401, None)

    monkeypatch.setattr(runner.hunter, "_get", plain)
    runner.guard_market_data_refusals()
    assert runner.hunter._get("https://api.alpaca.markets/v2/options/contracts", {}, {}) == (401, None)
    with pytest.raises(runner.Refused):
        runner.hunter._get(f"{runner.hunter.DATA}/v1beta1/options/snapshots/SPY", {}, {})


def test_exit_quotes_retry_only_what_is_missing(monkeypatch):
    from scripts import run_paper_session as runner

    calls = []

    def fake_quotes(symbols, headers):
        calls.append(list(symbols))
        t = runner.utcnow().isoformat()
        first = {"A": {"bid": 1, "ask": 1.1, "t": t}, "B": {"bid": 1, "ask": 1.1, "t": "x"}}  # B has no usable time
        return {s: (first[s] if len(calls) == 1 else {"bid": 1, "ask": 1.1, "t": t}) for s in symbols}

    monkeypatch.setattr(runner, "quotes", fake_quotes)
    monkeypatch.setattr(runner.time, "sleep", lambda s: None)
    got = runner.exit_quotes(["A", "B"], {})
    assert calls == [["A", "B"], ["B"]]  # the unbookable B is asked again, A is not
    assert all(ps.exit_bid(got[s], runner.utcnow(), ps.MARK_QUOTE_S) == 1.0 for s in "AB")


def test_an_incomplete_session_says_so_and_policy_denial_sends_nothing():
    from scripts import run_paper_session as runner

    s = session(strategies=("S1_production",), picks=2)
    s.review_and_fill(s.scout(1, [row("A"), row("B")], T0), {k: quote(2.4, 2.5, T0) for k in "AB"}, T0)
    later = T0 + timedelta(minutes=5)
    s.mark({"A": quote(3.9, 4.0, later)}, later)  # A reaches its target; B is still open when the session stops
    public = s.public_summary()
    assert public["strategies"]["S1_production"]["closed"] == 1 and public["strategies"]["S1_production"]["open"] == 1
    text = ps.owner_message(s.day, s.performance(), public, "PROVIDER_REFUSED 403")
    assert "الجلسة لم تكتمل (PROVIDER_REFUSED 403): 1 مركز مفتوح" in text and "جزئية" in text
    assert "لم تكتمل" in ps.owner_message(s.day, s.performance(), public)  # an open position alone also says so
    complete = session(strategies=("S1_production",), picks=1)
    assert "لم تكتمل" not in ps.owner_message(complete.day, complete.performance(), complete.public_summary())
    assert runner.deliver_owner(s, public, {}, dry=False, stopped="x") == "NOT_SENT_POLICY"
    # an early stop with no trade at all still reaches the delivery decision (the owner learns it stopped) ...
    assert runner.deliver_owner(complete, complete.public_summary(), {}, dry=False, stopped="x") == "NOT_SENT_POLICY"
    # ... while a complete session without a trade sends nothing
    assert runner.deliver_owner(complete, complete.public_summary(), {}, dry=False) == "NOT_SENT_NO_CLOSED_TRADES"


def test_a_quote_stamped_just_ahead_of_our_clock_reaches_a_fill():
    s = session(strategies=("S1_production",), picks=1)
    ahead = {"bid": 2.4, "ask": 2.5, "t": (T0 + timedelta(seconds=1)).isoformat()}
    s.review_and_fill(s.scout(1, [row("A")], T0), {"A": ahead}, T0)
    assert s.books["S1_production"].filled == 1 and s.books["S1_production"].rejected == {}


def test_polls_book_stops_and_targets_on_the_bid_alone_and_ignore_non_finite_prices():
    s = session(strategies=("S1_production",), picks=3)
    s.review_and_fill(s.scout(1, [row("A"), row("B"), row("C")], T0), {k: quote(2.4, 2.5, T0) for k in "ABC"}, T0)
    later = T0 + timedelta(minutes=4)
    t = (later - timedelta(seconds=3)).isoformat()
    s.mark({"A": {"bid": 1.0, "ask": None, "t": t}, "B": {"bid": 3.9, "ask": None, "t": t},
            "C": {"bid": float("nan"), "ask": 2.6, "t": t}}, later)
    book = s.books["S1_production"]
    assert sorted(x["reason"] for x in book.closed) == ["STOP", "TARGET"]
    assert [p.instrument_id for p in book.open] == ["C"] and s.polls["stale_marks"] == 1
    assert ps.fresh_quote({"bid": float("inf"), "ask": 2.6, "t": t}, later, 60) == (None, "NOT_TWO_SIDED")


def test_a_contract_rejected_twice_for_a_passing_reason_is_retired_for_that_strategy():
    s = session(strategies=("S1_production",), picks=1)
    for n in (1, 2):
        cands = s.scout(n, [row("W"), row("X")], T0)
        assert [c.decision.instrument_id for c in cands] == ["W"]
        s.review_and_fill(cands, {"W": quote(1.5, 2.5, T0)}, T0)  # spread too wide, twice
    assert s.books["S1_production"].rejected == {"DATA_GUARD:SPREAD_WIDE": 2}
    assert [c.decision.instrument_id for c in s.scout(3, [row("W"), row("X")], T0)] == ["X"]  # the slot is freed
    full = session(strategies=("S1_production",), picks=1, limits={**ps.LIMITS, "max_open_risk": 1.0})
    for n in (1, 2, 3):  # the book's cap says nothing about the contract: it is never retired for it
        full.review_and_fill(full.scout(n, [row("Z")], T0), {"Z": quote(2.4, 2.5, T0)}, T0)
    (reason, count), = full.books["S1_production"].rejected.items()
    assert reason.startswith("RISK:") and reason != "RISK:RISK_LIMITS_MISSING" and count == 3
    assert ps._num(10 ** 400) and not ps._num(float("nan")) and not ps._num(True)


def test_a_round_marks_open_positions_after_its_scan(monkeypatch):
    from scripts import run_paper_session as runner

    s = session(strategies=("S1_production",), picks=1)
    s.review_and_fill(s.scout(1, [row("A")], T0), {"A": quote(2.4, 2.5, T0)}, T0)
    monkeypatch.setattr(runner.hunter, "hunt", lambda env, now, keep_in_budget: {
        "in_session": True, "budget": {"in_budget_rows": [], "funnel": {}}})
    monkeypatch.setattr(runner, "quotes", lambda symbols, headers: {
        sym: {"bid": 3.9, "ask": 4.0, "t": runner.utcnow().isoformat()} for sym in symbols})
    out = runner.run_round(s, 2, {}, {}, dry=False)
    assert out["status"] == "RAN" and [x["reason"] for x in s.books["S1_production"].closed] == ["TARGET"]


def test_a_provider_refusal_stops_the_session_and_the_summary_says_so(monkeypatch, capsys):
    import signal

    import pytest

    from scripts import run_paper_session as runner

    monkeypatch.setattr(runner.signal, "signal", lambda *a: None)  # keep pytest's own SIGTERM handling

    monkeypatch.setenv("ALPACA_API_KEY", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")
    monkeypatch.setenv("ALPACA_INTERNAL_DATA_USE_AUTHORIZED", "true")
    monkeypatch.setenv("PAPER_SESSION_DRY_RUN", "true")
    monkeypatch.setattr(runner.hunter, "session_state", lambda now: {"is_session_day": True, "close": None})
    monkeypatch.setattr(runner.hunter, "_get", runner.hunter._get)

    def refused(*a, **k):
        raise runner.Refused("403")

    monkeypatch.setattr(runner, "run_round", refused)
    monkeypatch.setattr(runner, "quotes", lambda symbols, headers: {})
    assert runner.main() == 1
    out = capsys.readouterr().out
    assert '"stopped": "PROVIDER_REFUSED 403"' in out and "owner report NOT_SENT_DRY_RUN" in out

    def cancelled(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(runner, "run_round", cancelled)
    with pytest.raises(KeyboardInterrupt):
        runner.main()
    out = capsys.readouterr().out
    assert '"stopped": "INTERRUPTED KeyboardInterrupt"' in out and "owner report" not in out  # nothing sent
    with pytest.raises(SystemExit) as term:
        runner._terminated(signal.SIGTERM, None)
    assert term.value.code == 128 + signal.SIGTERM


def test_one_failed_round_is_recorded_and_the_session_still_reports(monkeypatch, capsys):
    from scripts import run_paper_session as runner

    monkeypatch.setenv("ALPACA_API_KEY", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")
    monkeypatch.setenv("ALPACA_INTERNAL_DATA_USE_AUTHORIZED", "true")
    monkeypatch.setenv("PAPER_SESSION_DRY_RUN", "true")
    monkeypatch.setattr(runner.hunter, "session_state", lambda now: {"is_session_day": True, "close": None})
    monkeypatch.setattr(runner.hunter, "_get", runner.hunter._get)  # main() installs the guard: restore after
    monkeypatch.setattr(runner.signal, "signal", lambda *a: None)  # and a SIGTERM handler: keep pytest's own

    def boom(*a, **k):
        raise KeyError("x")

    monkeypatch.setattr(runner, "run_round", boom)
    monkeypatch.setattr(runner, "quotes", lambda symbols, headers: {})
    assert runner.main() == 0
    out = capsys.readouterr().out
    assert '"status": "FAILED:KeyError"' in out and "paper session: summary" in out
    assert '"stopped": null' in out  # one failed round is not a stopped session
    assert "owner report NOT_SENT_DRY_RUN" in out


def test_skipped_positions_are_private_and_separate():
    s = session(strategies=("S1_production",))
    now = T0 + timedelta(seconds=5)
    picks = s.scout(1, [row("A"), row("B")], T0)
    s.review_and_fill(picks, {x: quote(2.7, 2.8, now) for x in ("A", "B")}, now)
    assert s.open_instruments() == ["A", "B"]
    later = now + timedelta(minutes=3)
    s.mark({"A": quote(4.4, 4.5, later)}, later)
    s.close_all({}, STOP)
    assert s.skips["S1_production", "A"]["status"] == "positive"
    assert s.skips["S1_production", "B"]["status"] == "missing"
    assert not s.open_instruments()
    assert not s.books["S1_production"].closed and s.books["S1_production"].realized == 0
    assert any("غير محسوم 1" in line for line in s.skip_review())
    assert "positive" not in json.dumps(s.public_summary())


def test_family_cap_and_stop_do_not_block_exits():
    s = session(strategies=("S1_production",))
    s.capital = 60000
    now = T0 + timedelta(seconds=5)
    picks = s.scout(1, [row("A"), row("B")], T0)
    s.review_and_fill(picks, {x: quote(2.4, 2.5, now) for x in ("A", "B")}, now)
    book = s.books["S1_production"]
    assert book.filled == 1 and book.rejected == {"RISK:FAMILY_LIMIT": 1}
    s.halted = True
    s.review_and_fill(s.scout(2, [row("C")], T0), {"C": quote(2.4, 2.5, now)}, now)
    assert book.rejected["RISK:STOP_FLAG"] == 1
    s.close_all({}, STOP)
    assert not book.open and len(book.closed) == 1
