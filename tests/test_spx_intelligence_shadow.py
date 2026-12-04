from options_radar.spx_intelligence_shadow import assess


def row(symbol, side, strike, **changes):
    return {"contract": symbol, "root": "SPXW", "expiry": "2026-12-04",
            "strike": strike, "type": side, "gamma": 0.01,
            "open_interest": 100, "open_interest_date": "2026-12-03",
            "contract_size": 100, "greeks_source": "model_black76_forward", **changes}


def run(rows, **changes):
    args = {"root": "SPXW", "expiry": "2026-12-04", "reference": 6800,
            "reference_kind": "implied_forward", "expected_oi_date": "2026-12-03",
            "complete_chain": True}
    return assess(rows, **(args | changes))


def test_research_only_walls_and_concentration():
    r = run([row("A", "CALL", 6810), row("B", "PUT", 6790)])
    assert r["status"] == "RESEARCH_ONLY"
    assert r["call_wall"] == 6810 and r["put_wall"] == 6790
    assert r["gamma_flip"] is None and r["net_to_gross"] == 0
    assert r["gross_concentration_hhi"] == 0.5 and not r["decision_authority"]


def test_unknown_and_stale_oi_block_levels():
    for changes in ({"open_interest": None}, {"open_interest_date": "2026-12-02"}):
        r = run([row("A", "CALL", 6810), row("B", "PUT", 6790, **changes)])
        assert r["status"] == "INSUFFICIENT_EVIDENCE" and r["call_wall"] is None


def test_partial_chain_and_wrong_greek_basis_block_levels():
    rows = [row("A", "CALL", 6810), row("B", "PUT", 6790)]
    assert run(rows, complete_chain=False)["call_wall"] is None
    rows[1]["greeks_source"] = "provider_indicative"
    assert run(rows)["put_wall"] is None


def test_duplicate_identity_and_one_sided_data_block_levels():
    a = row("A", "CALL", 6810)
    assert run([a, a])["reason"] == "DUPLICATE_OR_MISSING_IDENTITY"
    assert run([a])["reason"] == "ONE_SIDED_OR_NO_EXPOSURE"
