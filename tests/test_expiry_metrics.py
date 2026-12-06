"""Max Pain and the ATM-straddle expected move: each number only behind its own quality gate."""
import importlib.util
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from options_radar import expiry_metrics as em

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 4, 17, 0, tzinfo=timezone.utc)


def _compare_fixture():
    spec = importlib.util.spec_from_file_location("compare_gex", ROOT / "research/omega/compare_gex.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.fixture()


def _oi(typ, strike, oi, size=100.0, date="2026-12-03", root="SPXW", expiry="2026-12-04"):
    return {"root": root, "expiry": expiry, "type": typ, "strike": strike, "open_interest": oi,
            "contract_size": size, "open_interest_date": date}


def _mp(rows):
    return em.max_pain(rows, root="SPXW", expiry="2026-12-04", expected_oi_date="2026-12-03")


def test_max_pain_matches_the_traders_edge_fixture():
    """docs/omega/compare_gex_result.json: traders-edge-mcp@22576f237187 gave 6805 on the same 114 contracts."""
    rows = _compare_fixture()
    assert len(rows) == 114
    out = _mp(rows)
    assert out["status"] == "OK" and out["max_pain"] == 6805.0 and out["tie"] is False
    assert out["strikes_evaluated"] == 57


def test_max_pain_by_hand_and_ties_are_a_range():
    rows = [_oi("CALL", k, 10) for k in (100, 105, 110, 115, 120)] + [_oi("PUT", k, 10) for k in (100, 105, 110, 115, 120)]
    out = _mp(rows)  # symmetric open interest: the middle strike pays least
    assert out["max_pain"] == 110 and out["payout_at_min_usd"] == 2 * 100 * 10 * (5 + 10)
    flat = [_oi("CALL", 100, 10), _oi("PUT", 120, 10), *(_oi("CALL", k, 0) for k in (105, 110, 115)),
            *(_oi("PUT", k, 1e-9 * 0) for k in (105, 110, 115)), _oi("CALL", 120, 0), _oi("PUT", 100, 0)]
    flat += [_oi("CALL", 125, 1), _oi("PUT", 95, 1), _oi("CALL", 130, 1)]
    tie = _mp(flat)
    assert tie["status"] == "OK" and tie["tie"] is True and tie["max_pain"] is None
    assert tie["range"][0] < tie["range"][1]


def test_max_pain_gate_reasons():
    good = [_oi(t, k, 10) for t in ("CALL", "PUT") for k in (100, 105, 110, 115, 120)]
    assert _mp([*good, _oi("CALL", 125, 5, date="2026-12-02")])["reason"] == "OPEN_INTEREST_DATE_MISMATCH"
    assert _mp([*good, _oi("CALL", 125, 5, size=10.0)])["reason"] == "MIXED_CONTRACT_SIZE"
    assert _mp([*good, _oi("CALL", 125, 5, size=None)])["reason"] == "UNKNOWN_CONTRACT_SIZE"
    assert _mp([*good, _oi("CALL", 125, math.nan)])["reason"] == "MISSING_OR_INVALID_OPEN_INTEREST"
    assert _mp([*good, _oi("CALL", 125, 5, expiry="2026-12-05")])["reason"] == "MIXED_ROOT_OR_EXPIRY"
    assert _mp([_oi("CALL", k, 10) for k in (100, 105, 110, 115, 120)])["reason"] == "ONE_SIDED_OPEN_INTEREST"
    assert _mp([_oi(t, k, 10) for t in ("CALL", "PUT") for k in (100, 105)])["reason"] == "TOO_FEW_STRIKES"
    assert all(_mp(bad)["max_pain"] is None for bad in ([], [_oi("CALL", 100, 1)]))


def _q(typ, strike, bid, ask, age_s=10, root="SPXW"):
    return {"root": root, "expiry": "2026-12-04", "type": typ, "strike": strike, "bid": bid, "ask": ask,
            "quote_time": (NOW - timedelta(seconds=age_s)).isoformat()}


def _em(rows, ref=6803.0):
    return em.expected_move(rows, root="SPXW", expiry="2026-12-04", reference=ref, now=NOW,
                            reference_kind="implied_forward")


def test_expected_move_is_the_atm_straddle_mid():
    rows = [_q("CALL", 6800, 14.0, 15.0), _q("PUT", 6800, 11.0, 12.0), _q("CALL", 6810, 9.0, 10.0),
            _q("PUT", 6810, 16.0, 17.0)]
    out = _em(rows)
    assert out["status"] == "OK" and out["atm_strike"] == 6800 and out["move"] == 26.0
    assert out["lower"] == 6777.0 and out["upper"] == 6829.0 and math.isclose(out["move_pct"], 26 / 6803, abs_tol=1e-5)
    assert out["reference_kind"] == "implied_forward" and out["method"] == "ATM_STRADDLE_MID"
    assert _em(rows, ref=6805.0)["atm_strike"] == 6800  # equidistant: the lower strike, stated in the code


def test_expected_move_gate_reasons():
    pair = [_q("CALL", 6800, 14.0, 15.0), _q("PUT", 6800, 11.0, 12.0)]
    assert _em([pair[0], _q("PUT", 6800, 11.0, 12.0, age_s=600)])["reason"] == "ATM_QUOTE_NOT_TWO_SIDED_OR_STALE"
    assert _em([pair[0], _q("PUT", 6800, 11.0, 12.0, age_s=-60)])["reason"] == "ATM_QUOTE_NOT_TWO_SIDED_OR_STALE"
    assert _em([pair[0], _q("PUT", 6800, 0.0, 12.0)])["reason"] == "ATM_QUOTE_NOT_TWO_SIDED_OR_STALE"
    assert _em([pair[0], _q("PUT", 6800, 6.0, 12.0)])["reason"] == "ATM_SPREAD_TOO_WIDE"
    assert _em([pair[0]])["reason"] == "NO_ATM_PAIR"
    assert _em([*pair, _q("CALL", 6800, 1, 2, root="NDXP")])["reason"] == "MIXED_ROOT_OR_EXPIRY"
    assert _em(pair, ref=float("nan"))["reason"] == "NO_REFERENCE"
    assert all(_em(bad)["move"] is None for bad in ([], [pair[0]]))
