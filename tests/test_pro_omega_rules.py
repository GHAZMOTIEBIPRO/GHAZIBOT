"""PRO Ω research rules (docs/omega/PRO_OMEGA_PREREG_2026-12-09.md) on synthetic sessions."""
from options_radar import pro_omega_rules as pr
from options_radar.pro_omega_rules import Bar, Session, Signal

OPEN = 9 * 60 + 30


def flat_session(n: int = 78, price: float = 100.0, atr: float = 1.0, trend: int = 0, date_key: int = 20261201,
                 pdh: float | None = None, pdl: float | None = None, **overrides) -> Session:
    """78 five-minute bars of a flat market (OR 99..101); `overrides` maps bar index -> dict of fields."""
    bars = []
    for i in range(n):
        fields = {"minute": OPEN + 5 * i, "open": price, "high": price + 0.2, "low": price - 0.2, "close": price,
                  "atr": atr, "trend60": trend, "conf15": trend}
        if i == 0:
            fields.update(high=101.0, low=99.0)
        fields.update(overrides.get(f"b{i}", {}))
        bars.append(Bar(**fields))
    return Session(date_key=date_key, bars=tuple(bars), pdh=pdh, pdl=pdl)


def test_opening_range_and_s1_first_close_beyond_it():
    s = flat_session(b3={"close": 101.5, "high": 101.6})
    assert pr.opening_range(s.bars) == (101.0, 99.0)
    assert pr.signal_s1(s) == Signal(3, 1)
    short = flat_session(b5={"close": 98.5, "low": 98.4})
    assert pr.signal_s1(short) == Signal(5, -1)


def test_no_signal_outside_the_window():
    late = (14 * 60 + 35 - OPEN) // 5
    s = flat_session(**{f"b{late}": {"close": 101.5, "high": 101.6}})
    assert pr.signal_s1(s) is None


def test_target_stop_same_bar_and_time_exit():
    s = flat_session(b3={"close": 101.5, "high": 101.6}, b4={"open": 101.5, "high": 101.7, "low": 101.3},
                     b5={"open": 101.6, "high": 102.6, "low": 101.4})
    trade = pr.simulate(s, pr.signal_s1(s), "S1")
    assert (trade.entry_index, trade.exit_index, trade.exit_reason, trade.r_gross) == (4, 5, "target", 1.0)
    assert trade.hit_t1 and not trade.hit_t3
    assert abs(trade.r() - 0.95) < 1e-9 and abs(trade.r(pr.COST_R_STRESS) - 0.9) < 1e-9
    both = flat_session(b3={"close": 101.5, "high": 101.6}, b4={"open": 101.5, "high": 102.6, "low": 100.4})
    assert pr.simulate(both, pr.signal_s1(both), "S1").exit_reason == "stop"  # conservative
    drift = flat_session(atr=3.0, b3={"close": 101.5, "high": 101.6}, b4={"open": 101.0})
    t = pr.simulate(drift, pr.signal_s1(drift), "S1")
    exit_i = (15 * 60 + 55 - OPEN) // 5
    assert (t.exit_reason, t.exit_index) == ("time", exit_i) and abs(t.r_gross - (100.0 - 101.0) / 3.0) < 1e-9


def test_delays_move_the_entry_bar():
    s = flat_session(b3={"close": 101.5, "high": 101.6})
    sig = pr.signal_s1(s)
    assert [pr.simulate(s, sig, "S1", d).entry_index for d in (0, 1, 5, 16, 27)] == [4, 5, 5, 8, 10]


def test_s2_needs_both_frames_on_the_break_side():
    s = flat_session(b3={"close": 101.5, "high": 101.6},
                     b6={"close": 101.8, "high": 101.9, "trend60": 1, "conf15": 1})
    assert pr.signal_s1(s) == Signal(3, 1)
    assert pr.signal_s2(s) == Signal(6, 1)  # bar 3 broke out with frames unknown; bar 6 agrees
    half = flat_session(b3={"close": 101.5, "high": 101.6, "trend60": 1, "conf15": -1})
    assert pr.signal_s2(half) is None


def test_s3_retest_held_invalidated_or_missing():
    held = flat_session(b3={"close": 101.5, "high": 101.6}, b4={"low": 101.05, "close": 101.3, "high": 101.4})
    assert pr.signal_s3(held) == Signal(4, 1)
    broken = flat_session(b3={"close": 101.5, "high": 101.6}, b4={"low": 100.6, "close": 100.7, "high": 101.2},
                          b5={"low": 101.0, "close": 101.3, "high": 101.4})
    assert pr.signal_s3(broken) is None  # closed 0.3 ATR back inside before any retest held
    never = flat_session(b3={"close": 101.5, "high": 101.6},
                         **{f"b{i}": {"open": 102, "low": 101.8, "close": 102, "high": 102.2} for i in range(4, 11)})
    assert pr.signal_s3(never) is None  # no touch of the level within 6 bars


def test_s4_previous_day_level_break_retest_with_frames():
    kw = {"b2": {"close": 105.5, "high": 105.6, "low": 99.5},
          "b3": {"low": 105.05, "close": 105.4, "high": 105.5, "trend60": 1, "conf15": 1}}
    assert pr.signal_s4(flat_session(pdh=105.0, pdl=95.0, **kw)) == Signal(3, 1)
    kw["b3"] = {**kw["b3"], "conf15": -1}
    assert pr.signal_s4(flat_session(pdh=105.0, pdl=95.0, **kw)) is None
    assert pr.signal_s4(flat_session()) is None  # no previous session: no level


def test_control_direction_is_fixed_and_uses_both_sides():
    assert pr.control_side(20261201, 0) == pr.control_side(20261201, 0)
    sides = {pr.control_side(20260100 + d, k) for d in range(1, 29) for k in range(4)}
    assert sides == {1, -1}
    s = flat_session(b3={"close": 101.5, "high": 101.6})
    assert pr.signal_s0(s, 2).index == pr.signal_s1(s).index


def test_trades_for_runs_every_rule_once():
    s = flat_session(b3={"close": 101.5, "high": 101.6})
    trades = pr.trades_for(s, 0)
    assert set(trades) == set(pr.RULES) and trades["S1"].rule == "S1" and trades["S4"] is None


def test_splits_with_embargo():
    dev, val, test = pr.splits(100)
    assert (dev, val, test) == (range(60), range(61, 80), range(81, 100))
    assert pr.splits(7) == (range(4), range(5, 5), range(6, 7))


def test_block_bootstrap_is_deterministic_and_sane():
    winners = [(1.0, 1)] * 30
    out = pr.block_bootstrap(winners)
    assert out["mean"] == 1.0 and out["p"] == 0.0 and out["lo90"] == 1.0
    mixed = [(1.0, 1) if i % 2 else (-1.0, 1) for i in range(40)]
    first, again = pr.block_bootstrap(mixed), pr.block_bootstrap(mixed)
    assert first == again and 0.0 <= first["p"] <= 1.0 and first["mean"] == 0.0
    empty = pr.block_bootstrap([(0.0, 0)] * 5)
    assert empty["mean"] is None and empty["p"] is None


def test_reference_values_used_by_the_pine_selftest():
    """tradingview/ghazi_pro_omega_research.pine (report "selftest") hardcodes these values."""
    assert [pr.control_side(20261201 + d, k) for d in range(4) for k in range(2)] == [-1, 1, 1, -1, -1, 1, 1, 1]
    out = pr.block_bootstrap([(1.0, 1) if i % 2 else (-0.8, 1) for i in range(30)])
    assert out["p"] == 0.1135
    assert abs(out["lo90"] + 0.020000000000000025) < 1e-12 and abs(out["hi90"] - 0.22000000000000006) < 1e-12
    s = flat_session(b3={"close": 101.5, "high": 101.6})
    sig = pr.signal_s1(s)
    assert [pr.DELAY_BARS[d] for d in (0, 1, 5, 16, 27)] == [1, 2, 2, 5, 7]
    assert pr.signal_s0(s, 0).index == sig.index == 3
    target = flat_session(b3={"close": 101.5, "high": 101.6}, b4={"open": 101.5, "high": 101.7, "low": 101.3},
                          b5={"open": 101.6, "high": 102.6, "low": 101.4})
    t = pr.simulate(target, pr.signal_s1(target), "S1")
    assert int(t.hit_t1) + 2 * int(t.hit_t3) + 4 * (t.exit_reason == "target") == 5  # the Pine trade code


def test_holm_and_verdicts():
    adjusted = pr.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": None})
    assert adjusted == {"a": 0.03, "b": 0.06, "c": 0.06, "d": None}
    assert pr.verdict(99, 0.5, 0.001, 0.2, 0.3) == "INSUFFICIENT"
    assert pr.verdict(150, 0.2, 0.01, 0.1, 0.05) == "PASS"
    assert pr.verdict(150, 0.2, 0.01, -0.1, 0.05) == "FAIL"   # validation disagrees
    assert pr.verdict(150, 0.2, 0.01, 0.1, -0.01) == "FAIL"   # does not survive a 5-minute delay
    assert pr.verdict(150, 0.2, 0.2, 0.1, 0.05) == "FAIL"     # not significant after Holm
