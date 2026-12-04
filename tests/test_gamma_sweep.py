"""Gamma flip by full revaluation on a fixed grid (adapted from Edge-GEX-Lab, MIT)."""
from datetime import timedelta

import numpy as np
import pytest

from options_radar import gamma_sweep as gs
from options_radar import spx_runtime as rt
from tests.test_spx_runtime import EXP, NOW


def _row(typ, strike, oi, iv=0.15, years=2 / 365, size=100):
    return {"type": typ, "strike": strike, "open_interest": oi, "iv": iv, "years": years, "contract_size": size}


@pytest.mark.parametrize("values, expected", [
    ([1, -1], [0.5]),                 # linear interpolation
    ([2, 0, 0, -2], [1.5]),           # plateau between opposite signs: once, at the midpoint
    ([1, 0, 1], []),                  # a touch is not a crossing
    ([0, 0, 1], []), ([1, 0, 0], []),  # zeros at an end: no sign change observable
    ([1, -1, 1], [0.5, 1.5]),         # several roots are all returned
])
def test_zero_crossings(values, expected):
    assert gs.zero_crossings(np.arange(len(values), dtype=float), np.array(values, dtype=float)) == expected


def test_put_floor_call_ceiling_flips_between_them():
    out = gs.sweep([_row("PUT", 6750, 1000), _row("CALL", 6850, 1000)], 6800, step=0.5)
    assert out["method"] == "full_revaluation_fixed_grid" and len(out["crossings"]) == 1
    assert 6799 <= out["nearest"] <= 6801  # symmetric book: the root sits at the midpoint


def test_several_roots_and_no_root():
    wings = [_row("CALL", 6700, 800), _row("PUT", 6800, 2000), _row("CALL", 6900, 800)]
    assert len(gs.sweep(wings, 6800, step=0.5)["crossings"]) == 2
    calls_only = gs.sweep([_row("CALL", 6800, 100)], 6800, step=0.5)
    assert calls_only["crossings"] == [] and calls_only["nearest"] is None and calls_only["regime"] == "POSITIVE"


def test_mixed_regime_and_size_is_per_contract():
    mixed = gs.sweep([_row("CALL", 6800, 1000), _row("PUT", 6800, 1000)], 6800, step=0.5)
    assert mixed["regime"] == "MIXED"
    small = gs.sweep([_row("CALL", 6800, 1000, size=10), _row("PUT", 6800, 1000)], 6800, step=0.5)
    assert small["regime"] == "NEGATIVE"  # a non-100 deliverable is weighted by its own size


def test_invalid_rows_are_skipped_not_guessed():
    bad = [_row("CALL", 6800, 100, iv=None), _row("PUT", 6800, None), {"type": "X"}]
    assert gs.sweep(bad, 6800, step=0.5)["reason"] == "NO_VALID_INPUT"


def test_runtime_reports_the_flip_only_after_the_quality_gate(monkeypatch):
    monkeypatch.setattr(rt, "_session", lambda now: (EXP, NOW + timedelta(hours=6), "2026-12-03"))
    monkeypatch.setattr(rt.parity_reference, "implied_forward",
                        lambda *a, **k: {"status": "OK", "forward": 6800, "quotes_as_of": NOW.isoformat()})
    monkeypatch.setattr(rt.black76, "greeks", lambda **k: {"gamma": 0.01, "iv": 0.15})
    snaps, meta = {}, {}
    for side, strike in (("P", 6780), ("C", 6820)):
        symbol = f"SPXW261204{side}{strike * 1000:08d}"
        snaps[symbol] = {"latestQuote": {"bp": 2, "ap": 2.1, "t": NOW.isoformat()}}
        meta[symbol] = {"strike_price": strike, "size": 100, "open_interest": 500, "open_interest_date": "2026-12-03"}
    out = rt.context("SPXW", snaps, meta, {"snapshots_complete": True, "contracts_complete": True}, NOW)
    assert out["status"] == "RESEARCH_ONLY" and 6799 <= out["gamma_flip"] <= 6801
    text = rt.compact_context(out)
    assert "إعادة تسعير ±5%" in text and "النظام: مختلط" in text  # symmetric book: net ~ 0 at the reference
    meta[next(iter(meta))]["open_interest_date"] = "2026-12-01"  # stale OI: no levels and no flip at all
    stale = rt.context("SPXW", snaps, meta, {"snapshots_complete": True, "contracts_complete": True}, NOW)
    assert stale["status"] != "RESEARCH_ONLY" and stale["gamma_flip"] is None
