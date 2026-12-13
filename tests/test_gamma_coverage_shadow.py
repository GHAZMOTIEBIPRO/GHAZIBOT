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


def _row(kind: str, strike: float, *, oi: float | None = 100, oi_date: str = LAG, quote=None, size=100,
         forward: float = F, years: float = T) -> dict:
    """A row as spx_runtime builds it: gamma from greeks only for a quote within the 25 % spread rule."""
    if quote is None:
        quote = (b.price(forward, strike, years, 0.2, 0.0, kind == "CALL"), 0.05)
    gamma = None
    if quote and quote[1] <= 0.25:
        gamma = b.greeks(premium=quote[0], forward=forward, strike=strike, years=years, rate=0.0,
                         call=kind == "CALL").get("gamma")
    return {"type": kind, "strike": strike, "contract_size": size, "open_interest": oi, "open_interest_date": oi_date,
            "gamma": gamma, "greeks_source": b.SOURCE, "quote": quote}


def test_a_small_positive_gamma_no_longer_rounds_to_zero() -> None:
    day = 1 / 365
    premium = b.price(F, 6250.0, day, 0.15, 0.0, True)  # far below one tick: only a model value can be this small
    g = b.greeks(premium=premium, forward=F, strike=6250.0, years=day, rate=0.0, call=True)
    assert round(b.gamma_raw(F, 6250.0, day, 0.15), 6) == 0 and g["gamma"] > 0
    row = _row("CALL", 6250.0, oi=10, oi_date=EXPECTED, quote=(premium, 0.0), years=day)
    out = shadow.coverage([row], forward=F, years=day, expected_oi_date=EXPECTED)
    assert out["gamma_reasons"] == {"rounded_zero": 1} and out["valid"]["prod"] == 1  # valid, as the gate now reads it
    # A real quote of at least one tick (0.05) 5 % out of the money keeps gamma above the old cut (5e-7):
    # by about 100 times on SPX and about 13 times on NDX, at 6 h, 1 h and 15 min to the close.
    for forward, floor in ((6000.0, 5e-5), (21000.0, 6e-6)):
        for hours in (6.0, 1.0, 0.25):
            t = hours / (24 * 365)
            sigma, reason = b.implied_vol_status(0.05, forward, forward * 1.05, t, 0.0, True)
            assert reason == "OK" and b.gamma_raw(forward, forward * 1.05, t, sigma) > floor


def test_delayed_oi_and_edge_variants_are_counted_apart_from_production() -> None:
    rows = [
        _row("CALL", 6050.0), _row("PUT", 6050.0),
        _row("CALL", 5950.0, quote=(49.0, 0.02)),  # in the money, mid below intrinsic (50): no vol of its own
        _row("PUT", 5950.0),  # its out-of-the-money sibling prices fine: the call borrows this vol
        _row("CALL", 6100.0, quote=(0.5, 0.6)),  # wide quote; its sibling is valid, and still nothing is borrowed
        _row("PUT", 6100.0),
        _row("CALL", 6250.0, quote=(0.05, 1.0)),  # wide quote, sibling without a vol
        _row("PUT", 6250.0, quote=(250.0, 0.02)),  # deep in the money, mid at intrinsic: no vol, no donor
    ]
    out = shadow.coverage(rows, forward=F, years=T, expected_oi_date=EXPECTED)
    assert out["research_only"] is True and out["lag_days"] == 1
    assert out["oi_dates"] == {"prior_session": 0, "lag": 8, "other": 0, "missing": 0}
    assert out["gamma_reasons"] == {"below_intrinsic": 2, "ok": 4, "wide_quote": 2}
    assert out["eligible"] == {"prod": 8, "lag_oi": 8, "lag_oi_edge": 8}
    assert out["valid"] == {"prod": 0, "lag_oi": 4, "lag_oi_edge": 5}
    assert out["coverage"] == {"prod": 0.0, "lag_oi": 0.5, "lag_oi_edge": 0.625}
    assert out["pair_iv_used"] == {"below_intrinsic": 1}
    assert out["would_pass"] == {"prod": False, "lag_oi": False, "lag_oi_edge": False}
    assert not {"call_wall", "put_wall", "gross_proxy", "reference", "forward"} & set(out)  # no level, no price


def test_known_zero_missing_size_and_date_format() -> None:
    rows = [_row("CALL", 6050.0, oi_date=EXPECTED), _row("PUT", 6050.0, oi_date=EXPECTED),
            _row("CALL", 6100.0, oi=0, oi_date=EXPECTED),  # known zero: never eligible
            _row("PUT", 5900.0, oi=0, oi_date=LAG)]  # zero but dated D-2: stale for the gate, zero for the lag variants
    out = shadow.coverage(rows, forward=F, years=T, expected_oi_date=EXPECTED)
    assert out["eligible"] == {"prod": 3, "lag_oi": 2, "lag_oi_edge": 2}
    assert out["would_pass"] == {"prod": False, "lag_oi": True, "lag_oi_edge": True}
    missing = shadow.coverage([*rows, _row("CALL", 5980.0, oi=None)], forward=F, years=T, expected_oi_date=EXPECTED)
    assert missing["oi_dates"]["missing"] == 1 and not any(missing["would_pass"].values())
    no_size = shadow.coverage([_row("CALL", 6050.0, oi_date=EXPECTED, size=None)], forward=F, years=T,
                              expected_oi_date=EXPECTED)
    assert no_size["gamma_reasons"] == {"no_size": 1} and no_size["valid"]["prod"] == 0
    # The gate compares the OI date as a string: 20261209 is not 2026-12-09, for the gate or for any variant.
    basic = shadow.coverage([_row("CALL", 6050.0, oi_date="20261209")], forward=F, years=T, expected_oi_date=EXPECTED)
    assert basic["oi_dates"]["other"] == 1 and basic["lag_days"] is None and not any(basic["valid"].values())
    older = shadow.coverage([_row("CALL", 6050.0, oi_date="2026-12-01")], forward=F, years=T, expected_oi_date=EXPECTED)
    assert older["lag_days"] is None and older["oi_dates"]["other"] == 1 and older["valid"]["lag_oi"] == 0


def test_production_variant_matches_the_gate_on_a_mixed_chain(monkeypatch) -> None:
    now = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
    years = 6 / (24 * 365)
    monkeypatch.setattr(rt, "_session", lambda _now: (now.date(), now + timedelta(hours=6), "2026-12-03"))
    monkeypatch.setattr(rt.parity_reference, "implied_forward",
                        lambda *a, **k: {"status": "OK", "forward": 6800, "quotes_as_of": now.isoformat()})

    def fair(side: str, strike: int) -> tuple[float, float]:
        p = b.price(6800.0, float(strike), years, 0.6, 0.0, side == "C")
        return round(p * 0.99, 2), round(p * 1.01, 2)

    chain = [  # side, strike, (bid, ask) or None, open interest, OI date, size
        ("C", 6810, fair("C", 6810), 100, "2026-12-03", 100),
        ("P", 6790, fair("P", 6790), 100, "2026-12-03", 100),
        ("C", 6750, (45.0, 46.0), 100, "2026-12-03", 100),  # mid below intrinsic (50)
        ("P", 6750, fair("P", 6750), 100, "2026-12-03", 100),
        ("C", 6850, (1.0, 2.0), 100, "2026-12-03", 100),  # wide quote, valid sibling
        ("P", 6850, fair("P", 6850), 100, "2026-12-03", 100),
        ("C", 6900, None, 100, "2026-12-03", 100),  # no quote
        ("P", 6700, fair("P", 6700), 0, "2026-12-03", 100),  # known zero OI
        ("P", 6650, fair("P", 6650), None, "2026-12-03", 100),  # missing OI
        ("C", 6880, fair("C", 6880), 100, "2026-12-03", None),  # missing contract size
        ("C", 6950, fair("C", 6950), 100, "2026-12-02", 100),  # D-2 OI
        ("P", 6600, fair("P", 6600), 100, "20261203", 100),  # basic-format date
    ]
    snaps, metadata = {}, {}
    for side, strike, quote, oi, oi_date, size in chain:
        symbol = f"SPXW261204{side}{strike * 1000:08d}"
        if quote:
            snaps[symbol] = {"latestQuote": {"bp": quote[0], "ap": quote[1], "t": now.isoformat()}}
        metadata[symbol] = {"strike_price": strike, "open_interest": oi, "open_interest_date": oi_date,
                            **({"size": size} if size else {})}
    gate = rt.context("SPXW", snaps, metadata, {"snapshots_complete": True, "contracts_complete": True}, now)
    research = gate["coverage_shadow"]
    assert "error" not in research and gate["status"] == "INSUFFICIENT_EVIDENCE"
    assert (gate["eligible"], gate["valid"], gate["missing_oi"], gate["stale_oi"]) == (11, 4, 1, 2)
    assert (research["eligible"]["prod"], research["valid"]["prod"]) == (gate["eligible"], gate["valid"])
    assert research["gamma_reasons"] == {"below_intrinsic": 1, "no_quote": 1, "no_size": 1, "ok": 6, "wide_quote": 1}
    assert research["valid"] == {"prod": 4, "lag_oi": 5, "lag_oi_edge": 6}  # D-2 accepted; one below-intrinsic borrow
    assert research["pair_iv_used"] == {"below_intrinsic": 1} and research["oi_dates"]["other"] == 1
    from scripts.run_options_hunter import public_diagnostics

    log = public_diagnostics({"gamma_contexts": [gate]})
    assert log["gamma_shadow"]["SPXW"]["coverage"]["prod"] == research["coverage"]["prod"]
    assert "SPXW261204" not in str(log)  # no contract name in the public log


def test_a_shadow_failure_never_stops_the_gate(monkeypatch) -> None:
    def boom(*_a, **_k):
        raise RuntimeError("research bug")

    monkeypatch.setattr(rt.gamma_coverage_shadow, "coverage", boom)
    now = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(rt, "_session", lambda _now: (now.date(), now + timedelta(hours=6), "2026-12-03"))
    monkeypatch.setattr(rt.parity_reference, "implied_forward",
                        lambda *a, **k: {"status": "OK", "forward": 6800, "quotes_as_of": now.isoformat()})
    symbol = "SPXW261204C06810000"
    out = rt.context("SPXW", {symbol: {"latestQuote": {"bp": 20, "ap": 20.4, "t": now.isoformat()}}},
                     {symbol: {"strike_price": 6810, "size": 100, "open_interest": 100,
                               "open_interest_date": "2026-12-03"}},
                     {"snapshots_complete": True, "contracts_complete": True}, now)
    assert out["coverage_shadow"] == {"research_only": True, "error": "RuntimeError"} and out["eligible"] == 1
