"""GHAZI Ω (Wall Street mandate) P0 regressions: index-weekly contract inventory, the gamma reason for a
provider with no inventory, the classifier's peer baseline (shadow, counts only), and log safety."""
import json
from datetime import date, datetime, timedelta, timezone
from statistics import median

from options_radar import alpaca_chain as ac
from options_radar import budget_screen as bs
from options_radar import spx_runtime as rt
from scripts import run_options_hunter as hunter

NOW = datetime(2026, 12, 8, 16, 0, tzinfo=timezone.utc)


def _fake_trading(pages_by_filter):
    calls = []

    def fake_get(url, params, headers):
        calls.append(dict(params))
        if "paper-api" not in url:
            return 401, None
        key = "root" if "root_symbol" in params else "underlying"
        return 200, {"option_contracts": pages_by_filter.get(key, []), "next_page_token": None}

    return fake_get, calls


def test_index_weeklies_are_listed_by_root_and_equities_by_underlying(monkeypatch):
    contract = {"symbol": "SPXW261208C06000000", "open_interest": "12", "open_interest_date": "2026-12-07"}
    fake, calls = _fake_trading({"root": [contract]})  # the provider lists SPXW only under root_symbol
    monkeypatch.setattr(hunter, "_get", fake)
    audit = {}
    out = hunter.open_interest("SPXW", "2026-12-15", {}, audit=audit)
    assert calls[0]["root_symbol"] == "SPXW" and "underlying_symbols" not in calls[0]
    assert set(out) == {"SPXW261208C06000000"} and audit == {"contracts_complete": True, "contracts_empty": False}
    calls.clear()
    hunter.open_interest("SPY", "2026-12-15", {}, audit={})
    assert calls[0]["underlying_symbols"] == "SPY" and "root_symbol" not in calls[0]


def test_a_complete_but_empty_inventory_is_named_not_called_pagination(monkeypatch):
    fake, _ = _fake_trading({})
    monkeypatch.setattr(hunter, "_get", fake)
    audit = {"snapshots_complete": True}
    assert hunter.open_interest("NDXP", "2026-12-15", {}, audit=audit) == {}
    assert audit["contracts_empty"] is True and audit["contracts_complete"] is False
    monkeypatch.setattr(rt, "_session", lambda now: (date(2026, 12, 8), NOW + timedelta(hours=5), "2026-12-07"))
    out = rt.context("NDXP", {"A": {}}, {}, audit, NOW)
    assert out["reason"] == "NO_CONTRACT_INVENTORY" and out["gamma_flip"] is None and out["call_wall"] is None
    assert "لا ينشر قائمة عقود" in rt.compact_context(out)
    # a failed page is still incomplete, never "empty"
    assert rt.context("NDXP", {}, {}, {"snapshots_complete": True}, NOW)["reason"] == "INCOMPLETE_PAGINATION"


def test_a_host_that_read_its_whole_listing_ends_the_search_and_a_refused_host_falls_through(monkeypatch):
    contract = {"symbol": "SPXW261208C06000000", "open_interest": "12"}
    hosts = []

    def paper_empty(url, params, headers):  # paper accepts the key and lists nothing: the live host is never asked
        hosts.append(url.split("/v2")[0])
        return 200, {"option_contracts": [] if "paper-api" in url else [contract], "next_page_token": None}

    monkeypatch.setattr(hunter, "_get", paper_empty)
    audit = {}
    assert hunter.open_interest("NDXP", "2026-12-15", {}, audit=audit) == {}
    assert hosts == ["https://paper-api.alpaca.markets"]  # no 401 from the live host on every digest run
    assert audit == {"contracts_complete": False, "contracts_empty": True}

    def live_keys(url, params, headers):  # paper refuses live keys: the live host lists the chain
        return (401, None) if "paper-api" in url else (200, {"option_contracts": [contract], "next_page_token": None})

    monkeypatch.setattr(hunter, "_get", live_keys)
    assert set(hunter.open_interest("SPXW", "2026-12-15", {}, audit=audit)) == {"SPXW261208C06000000"}
    assert audit == {"contracts_complete": True, "contracts_empty": False}

    def failing(url, params, headers):  # paper fails, live refuses: unknown, never "empty"
        return (500, None) if "paper-api" in url else (401, None)

    monkeypatch.setattr(hunter, "_get", failing)
    hunter.open_interest("NDXP", "2026-12-15", {}, audit=audit)
    assert audit == {"contracts_complete": False, "contracts_empty": False}


def _r(root="AAA", dte=3, typ="CALL", volume=10.0, delta=None):
    return {"root": root, "dte": dte, "type": typ, "volume": volume, "delta": delta}


def test_group_medians_match_the_previous_bucket_loop_and_bands_split_moneyness():
    rows = [_r(volume=v, delta=d) for v, d in ((0, 0.05), (4, 0.05), (10, 0.3), (50, 0.5), (60, 0.52), (8, None))]
    rows.append(_r(typ="PUT", volume=7, delta=-0.7))
    old = {}
    for key in {(r["root"], ac.bucket(r["dte"]), r["type"]) for r in rows}:
        vols = [r["volume"] for r in rows if (r["root"], ac.bucket(r["dte"]), r["type"]) == key and r["volume"] > 0]
        old[key] = median(vols) if vols else 0.0
    assert ac.group_medians(rows, ac.bucket_key) == old
    assert [ac.delta_band(_r(delta=d)) for d in (0.05, 0.1, 0.3, -0.45, 0.6, None, float("nan"), True)] == \
        ["d0", "d1", "d2", "d3", "d4", "unknown", "unknown", "unknown"]
    peers = ac.group_medians(rows, ac.peer_key)
    assert peers[("AAA", "2-7", "CALL", "d3")] == 55.0 and peers[("AAA", "2-7", "CALL", "d0")] == 4.0


def test_activity_shadow_counts_both_rules_and_names_the_trigger():
    at = datetime(2026, 12, 7, 16, 0, tzinfo=timezone.utc)
    rows = [{"contract": f"C{i}", "root": "AAAA", "type": "CALL", "dte": 3, "bid": 2.4, "ask": 2.5, "mid": 2.45,
             "spread_pct": 0.04, "volume": v, "contract_size": 100.0, "quote_time": at.isoformat()}
            for i, v in enumerate((3000, 1500, 900))]

    def prod(r, age):
        return ("UNUSUAL_ACTIVITY", ["Vol/OI 2.0"]) if r["volume"] >= 1000 else ("REJECTED", ["no"])

    def shadow(r, age):
        return ("EARLY_WATCH", ["volume 2.1x bucket median"]) if r["volume"] >= 2000 else ("REJECTED", ["no"])

    out = bs.screen(rows, contracts_seen=3, at=at, in_session=True, classify_row=prod, shadow_classify_row=shadow)
    s = out["activity_shadow"]
    assert s["in_budget"] == 3 and s["production"]["active"] == 2 and s["production"]["by_trigger"] == {"vol_oi": 2}
    assert s["shadow_peer_delta_band"] == {"active": 1, "by_class": {"EARLY_WATCH": 1},
                                           "by_trigger": {"volume": 1}, "also_in_production": 1}
    assert "activity_shadow" not in bs.screen(rows, contracts_seen=3, at=at, in_session=True, classify_row=prod)


def _row(volume=100.0, voi=0.8, **kw):
    return {"contract": "X", "root": "AAA", "type": "CALL", "dte": 0, "spread_pct": 0.05, "mid": 1.0,
            "prev_close": 1.0, "volume": volume, "vol_to_oi_ratio": voi, **kw}


def test_h_c2_vol_oi_must_stand_out_against_its_band_and_production_is_unchanged():
    base = {"bucket_median_volume": 100.0, "underlying_change_pct": 0.0, "quote_age_s": 10.0, "in_session": True}
    assert ac.classify(_row(), **base) == ("EARLY_WATCH", ["Vol/OI 0.8"])  # production: the fixed 0.5 floor
    # H-C2: a Vol/OI of 0.8 among peers whose median is 0.6 is common for the band -> not active
    assert ac.classify(_row(), **base, voi_vs_peers=True, peer_median_voi=0.6)[0] == "REJECTED"
    assert ac.classify(_row(), **base, voi_vs_peers=True, peer_median_voi=0.4) == ("EARLY_WATCH", ["Vol/OI 0.8"])
    assert ac.classify(_row(), **base, voi_vs_peers=True, peer_median_voi=None)[0] == "REJECTED"  # no peers: no Vol/OI
    # a peer median of exactly 0 (rounded Vol/OI in a high-OI band) is a median, not a missing one (review #512)
    assert ac.classify(_row(voi=2.0), **base, voi_vs_peers=True, peer_median_voi=0.0) == \
        ("UNUSUAL_ACTIVITY", ["Vol/OI 2.0"])
    # the volume rule still fires on its own under H-C2
    assert ac.classify(_row(volume=250.0), **base, voi_vs_peers=True, peer_median_voi=None) == \
        ("EARLY_WATCH", ["volume 2.5x bucket median"])
    rows = [_row(voi=v, delta=d) for v, d in ((0.2, 0.5), (0.6, 0.5), (1.0, 0.5), (None, 0.5), (9.0, 0.05))]
    rows.append(_row(volume=0, voi=5.0, delta=0.5))  # untraded: not a peer
    assert ac.group_median_voi(rows, ac.peer_key) == {("AAA", "0DTE", "CALL", "d3"): 0.6, ("AAA", "0DTE", "CALL", "d0"): 9.0}


def test_extra_shadow_counts_overlap_and_flags_before_the_move():
    at = datetime(2026, 12, 9, 16, 0, tzinfo=timezone.utc)
    rows = [{"contract": f"C{i}", "root": "AAAA", "type": "CALL", "dte": 3, "bid": 2.4, "ask": 2.5, "mid": 2.45,
             "spread_pct": 0.04, "volume": v, "contract_size": 100.0, "quote_time": at.isoformat()}
            for i, v in enumerate((3000, 1500, 900))]

    def prod(r, age):
        return ("UNUSUAL_ACTIVITY", ["Vol/OI 2.0"]) if r["volume"] >= 1000 else ("REJECTED", ["no"])

    def shadow(r, age):
        return ("EARLY_WATCH", ["volume 2.1x bucket median"]) if r["volume"] >= 1000 else ("REJECTED", ["no"])

    def shadow2(r, age):
        return ("EARLY_WATCH", ["volume 3.0x bucket median"]) if r["volume"] >= 2000 else ("REJECTED", ["no"])

    out = bs.screen(rows, contracts_seen=3, at=at, in_session=True, classify_row=prod, shadow_classify_row=shadow,
                    extra_shadows={"shadow_peer_band_voi": shadow2}, before_move=lambda r: r["volume"] < 2000)
    s = out["activity_shadow"]
    assert s["production"]["before_move"] == 1 and s["shadow_peer_delta_band"]["before_move"] == 1
    assert s["shadow_peer_band_voi"] == {"active": 1, "by_class": {"EARLY_WATCH": 1}, "by_trigger": {"volume": 1},
                                         "before_move": 0, "also_in_production": 1, "also_in_peer_delta_band": 1}
    text = json.dumps(s)
    assert "C0" not in text and "2.4" not in text  # counts only: no contract, no price
    # each flagged row is judged on its own, even if two rows shared an id (review #512)
    twins = [{**rows[0], "contract": "SAME"}, {**rows[2], "contract": "SAME", "volume": 1200}]
    dup = bs.screen(twins, contracts_seen=2, at=at, in_session=True, classify_row=prod, shadow_classify_row=shadow,
                    before_move=lambda r: r["volume"] < 2000)["activity_shadow"]
    assert dup["production"]["active"] == 2 and dup["production"]["before_move"] == 1


def test_public_diagnostics_carry_statuses_and_counts_only():
    result = {"gamma_contexts": [{"root": "SPXW", "status": "RESEARCH_ONLY", "reason": None, "gamma_flip": 6012.5,
                                  "reference": 6020.1, "call_wall": 6050.0},
                                 {"root": "NDXP", "status": "INSUFFICIENT_EVIDENCE", "reason": "NO_CONTRACT_INVENTORY"}],
              "budget": {"funnel": {"scanned": 5, "in_budget": 1}, "decision": "WAIT", "today_0dte": [{"bid": 2.4}],
                         "activity_shadow": {"in_budget": 1}}}
    out = hunter.public_diagnostics(result)
    assert out["gamma"] == {"SPXW": "RESEARCH_ONLY:-", "NDXP": "INSUFFICIENT_EVIDENCE:NO_CONTRACT_INVENTORY"}
    assert out["gamma_gate"] == {}  # no gate counts were computed: nothing invented
    text = json.dumps(out)
    for private in ("6012", "6020", "6050", "2.4", "today_0dte"):
        assert private not in text


def test_the_gamma_gate_counts_say_which_condition_failed_and_nothing_else():
    """2026-12-08 in session: SPXW read CHAIN_OR_OI_QUALITY with no way to tell low quote coverage from bad OI."""
    ctx = {"root": "SPXW", "status": "INSUFFICIENT_EVIDENCE", "reason": "CHAIN_OR_OI_QUALITY", "eligible": 120,
           "valid": 54, "missing_oi": 3, "stale_oi": 0, "observed_coverage": 0.45, "reference": 6020.1,
           "call_wall": None, "max_pain": {"strike": 6000.0}}
    out = hunter.public_diagnostics({"gamma_contexts": [ctx, {"root": "NDXP", "reason": "NO_CONTRACT_INVENTORY"}]})
    assert out["gamma_gate"] == {"SPXW": {"eligible": 120, "valid": 54, "missing_oi": 3, "stale_oi": 0,
                                          "no_gamma": 63, "coverage": 0.45}}
    text = json.dumps(out)
    assert "6020" not in text and "6000" not in text and "max_pain" not in text
    assert hunter.gamma_gate_counts({"eligible": 0, "valid": 0, "missing_oi": 0, "stale_oi": 0})["coverage"] is None
    # floored, so a failing 227/240 (0.9458) never reads as the 0.95 the gate requires
    assert hunter.gamma_gate_counts({"eligible": 240, "valid": 227, "missing_oi": 0, "stale_oi": 0})["coverage"] == 0.945
    assert hunter.gamma_gate_counts({"eligible": True, "valid": 1, "missing_oi": 0, "stale_oi": 0}) is None
