"""Gamma gate research shadow: Black-76 edge reasons, delayed-OI and edge variants, agreement with the gate.

Synthetic chains priced by the model itself; no market data.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from options_radar import black76 as b
from options_radar import gamma_coverage_shadow as shadow
from options_radar import spx_runtime as rt

F = 6000.0
T = 3 / (24 * 365)  # three hours to the close
EXPECTED, LAG = "2026-12-09", "2026-12-08"


def test_black76_names_why_there_is_no_implied_vol() -> None:
    assert b.implied_vol_status(99.0, 6100.0, 6000.0, T, 0.0, True) == (None, "BELOW_INTRINSIC")
    assert b.implied_vol_status(6000.0, 6000.0, 6000.0, T, 0.0, True) == (None, "ABOVE_UPPER_BOUND")
    minutes = 10 / (60 * 24 * 365)
    assert b.implied_vol_status(b.price(F, 6300.0, minutes, 6.0, 0.0, True), F, 6300.0, minutes, 0.0, True) == (
        None, "BEYOND_VOL_BRACKET")
    sigma, reason = b.implied_vol_status(b.price(F, 6050.0, T, 0.2, 0.0, True), F, 6050.0, T, 0.0, True)
    assert reason == "OK" and abs(sigma - 0.2) < 1e-6
    refused = b.greeks(premium=99.0, forward=6100.0, strike=6000.0, years=T, rate=0.0, call=True)
    assert refused == {"status": "NO_IMPLIED_VOL", "reason": "BELOW_INTRINSIC", "source": b.SOURCE}


def test_a_small_positive_gamma_no_longer_rounds_to_zero() -> None:
    day = 1 / 365
    premium = b.price(F, 6250.0, day, 0.15, 0.0, True)  # far below one tick: only a model value can be this small
    g = b.greeks(premium=premium, forward=F, strike=6250.0, years=day, rate=0.0, call=True)
    assert round(b.gamma_raw(F, 6250.0, day, 0.15), 6) == 0 and g["gamma"] > 0
    row = {"type": "CALL", "strike": 6250.0, "open_interest": 10, "open_interest_date": EXPECTED,
           "quote": (premium, 0.0)}
    out = shadow.coverage([row], forward=F, years=day, expected_oi_date=EXPECTED)
    assert out["gamma_reasons"] == {"rounded_zero": 1} and out["valid"]["prod"] == 1  # valid, as the gate now reads it
    # With a real quote of at least one tick (0.05), gamma within ±5% stays far above six decimals at any hour.
    for hours in (6.0, 1.0, 0.25):
        t = hours / (24 * 365)
        sigma, reason = b.implied_vol_status(0.05, F, 6300.0, t, 0.0, True)
        assert reason == "OK" and b.gamma_raw(F, 6300.0, t, sigma) > 5e-5


def _quote(kind: str, strike: float, sigma: float = 0.2, spread: float = 0.05) -> tuple[float, float]:
    return b.price(F, strike, T, sigma, 0.0, kind == "CALL"), spread


def _row(kind: str, strike: float, *, oi: float | None = 100, oi_date: str = LAG, quote=None) -> dict:
    return {"type": kind, "strike": strike, "open_interest": oi, "open_interest_date": oi_date,
            "quote": quote if quote is not None else _quote(kind, strike)}


def test_delayed_oi_and_edge_variants_are_counted_apart_from_production() -> None:
    rows = [
        _row("CALL", 6050.0), _row("PUT", 6050.0),
        _row("CALL", 5950.0, quote=(49.0, 0.02)),  # in the money, mid below intrinsic (50): no vol of its own
        _row("PUT", 5950.0),  # its out-of-the-money sibling prices fine
        _row("CALL", 6250.0, quote=(0.05, 1.0)),  # one bid tick, ask two ticks: spread too wide
        _row("PUT", 6250.0, quote=(250.0, 0.02)),  # deep in the money, mid at intrinsic: no vol of its own
    ]
    out = shadow.coverage(rows, forward=F, years=T, expected_oi_date=EXPECTED)
    assert out["research_only"] is True and out["lag_days"] == 1
    assert out["oi_dates"] == {"prior_session": 0, "lag": 6, "older": 0, "missing": 0}
    assert out["gamma_reasons"] == {"below_intrinsic": 2, "ok": 3, "wide_quote": 1}
    assert out["eligible"] == {"prod": 6, "lag_oi": 6, "lag_oi_edge": 6}
    assert out["valid"] == {"prod": 0, "lag_oi": 3, "lag_oi_edge": 4}  # the far wing has no side with a vol
    assert out["coverage"] == {"prod": 0.0, "lag_oi": 0.5, "lag_oi_edge": 0.666}
    assert out["pair_iv_used"] == 1 and out["would_pass"] == {"prod": False, "lag_oi": False, "lag_oi_edge": False}
    assert not {"call_wall", "put_wall", "gross_proxy", "reference", "forward"} & set(out)  # no level, no price


def test_known_zero_missing_and_older_open_interest() -> None:
    rows = [_row("CALL", 6050.0, oi_date=EXPECTED), _row("PUT", 6050.0, oi_date=EXPECTED),
            _row("CALL", 6100.0, oi=0, oi_date=EXPECTED),  # known zero: never eligible
            _row("PUT", 5900.0, oi=0, oi_date=LAG)]  # zero but dated D-2: stale for the gate, zero for the lag variants
    out = shadow.coverage(rows, forward=F, years=T, expected_oi_date=EXPECTED)
    assert out["eligible"] == {"prod": 3, "lag_oi": 2, "lag_oi_edge": 2}
    assert out["would_pass"] == {"prod": False, "lag_oi": True, "lag_oi_edge": True}
    missing = shadow.coverage([*rows, _row("CALL", 5980.0, oi=None)], forward=F, years=T, expected_oi_date=EXPECTED)
    assert missing["oi_dates"]["missing"] == 1 and not any(missing["would_pass"].values())
    older = shadow.coverage([_row("CALL", 6050.0, oi_date="2026-12-01")], forward=F, years=T, expected_oi_date=EXPECTED)
    assert older["lag_days"] is None and older["oi_dates"]["older"] == 1 and older["valid"]["lag_oi"] == 0


def test_production_variant_matches_the_gate_on_the_same_chain(monkeypatch) -> None:
    now = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
    expiry = now.date()
    monkeypatch.setattr(rt, "_session", lambda _now: (expiry, now + timedelta(hours=6), "2026-12-03"))
    monkeypatch.setattr(rt.parity_reference, "implied_forward",
                        lambda *a, **k: {"status": "OK", "forward": 6800, "quotes_as_of": now.isoformat()})
    snaps, metadata = {}, {}
    for side, strike, oi_date in (("C", 6810, "2026-12-03"), ("P", 6790, "2026-12-03"), ("C", 6900, "2026-12-02")):
        symbol = f"SPXW261204{side}{strike * 1000:08d}"
        snaps[symbol] = {"latestQuote": {"bp": 2, "ap": 2.1, "t": now.isoformat()}}
        metadata[symbol] = {"strike_price": strike, "size": 100, "open_interest": 100, "open_interest_date": oi_date}
    out = rt.context("SPXW", snaps, metadata, {"snapshots_complete": True, "contracts_complete": True}, now)
    gate, research = out, out["coverage_shadow"]
    assert gate["status"] == "INSUFFICIENT_EVIDENCE" and gate["stale_oi"] == 1  # the gate still refuses D-2 OI
    assert (research["eligible"]["prod"], research["valid"]["prod"]) == (gate["eligible"], gate["valid"])
    assert research["would_pass"]["lag_oi"] is True and research["oi_dates"]["lag"] == 1
    from scripts.run_options_hunter import public_diagnostics

    log = public_diagnostics({"gamma_contexts": [out]})
    assert log["gamma_shadow"]["SPXW"]["coverage"]["prod"] == research["coverage"]["prod"]
    assert "SPXW261204" not in str(log)  # no contract name in the public log
