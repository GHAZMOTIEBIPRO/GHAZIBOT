"""EXPLOSION Ω: tiers under $10, SEC supply facts with their dates, and nothing estimated or invented."""
from datetime import date

from options_radar import explosion_omega as ex
from options_radar import smallcap_risk as risk
from options_radar import smallcap_scan as sc

AS_OF = date(2026, 12, 8)


def _sec(shares=18_500_000, shares_as_of="2026-11-03", amended=None, public_float=None):
    return {"shares_outstanding": {"shares": shares, "as_of": shares_as_of} if shares else None,
            "other_risks": {"CHARTER_AMENDMENT": {"filed": amended}} if amended else {},
            "public_float": public_float, "short_interest": "GATED"}


def test_tiers_split_at_fifty_cents_and_ten_dollars():
    assert [ex.tier(p) for p in (0.49, 0.50, 9.99, 10.0, 15.0)] == ["ISOLATED", "MAIN", "MAIN", "ABOVE_10", "ABOVE_10"]
    assert ex.tier(None) is None and ex.tier(0) is None
    assert sc.PRICE_MIN == ex.MAIN_MIN  # the scan reaches down to the EXPLOSION floor and no lower


def test_supply_profile_buckets_dates_and_unknowns():
    p = ex.supply_profile(_sec(), 4.62, as_of=AS_OF)
    assert p["tier"] == "MAIN" and p["shares_bucket"] == "10M_TO_50M" and p["flags"] == []
    assert p["outstanding_value_approx_usd"] == round(4.62 * 18_500_000)
    assert (p["float_shares"], p["halt_status"], p["borrow"], p["short_interest"]) == (
        "UNKNOWN", "UNKNOWN", "UNKNOWN", "GATED")
    assert p["probability"] is None and p["opportunity_confirmed"] is False
    assert ex.supply_profile(_sec(shares=6_000_000), 1.0, as_of=AS_OF)["shares_bucket"] == "UNDER_10M"
    assert ex.supply_profile(_sec(shares=None), 1.0, as_of=AS_OF)["shares_bucket"] == "UNKNOWN"


def test_a_stale_or_pre_split_share_count_is_flagged_and_not_multiplied():
    stale = ex.supply_profile(_sec(shares_as_of="2026-06-30"), 2.0, as_of=AS_OF)
    assert stale["flags"] == ["SHARE_COUNT_STALE"] and stale["outstanding_value_approx_usd"] is None
    split = ex.supply_profile(_sec(amended="2026-11-20"), 2.0, as_of=AS_OF)
    assert split["flags"] == ["SHARE_COUNT_MAY_PREDATE_SPLIT"] and split["outstanding_value_approx_usd"] is None
    assert "قد يسبق تقسيماً" in ex.line_ar(split) and "≈" not in ex.line_ar(split)


def test_public_float_is_dated_dollars_filed_by_the_cutoff_and_never_a_share_count():
    facts = {"facts": {"dei": {"EntityPublicFloat": {"units": {"USD": [
        {"val": 30_000_000, "end": "2025-06-30", "filed": "2026-03-20", "form": "10-K"},
        {"val": 41_200_000, "end": "2026-06-30", "filed": "2026-12-10", "form": "10-K"}]}}}}}
    pf = risk.public_float(facts, as_of=AS_OF)
    assert pf == {"usd": 30_000_000.0, "as_of": "2025-06-30", "filed": "2026-03-20", "form": "10-K"}  # Dec 10 not yet filed
    two = {"facts": {"dei": {"EntityPublicFloat": {"units": {"USD": [
        {"val": 1, "end": "2026-06-30", "filed": "2026-09-01"}, {"val": 2, "end": "2026-06-30", "filed": "2026-09-01"}]}}}}}
    assert risk.public_float(two, as_of=AS_OF) is None
    a = risk.assess({"filings": {"recent": {}}}, facts, as_of=AS_OF)
    assert a["public_float"]["usd"] == 30_000_000.0 and a["float_shares"] == "UNKNOWN"
    assert a["short_interest"] == "GATED" and a["borrow"] == "UNKNOWN"
    assert "دولارات لا أسهم" in risk.line_ar(a) and "محجوب" in risk.line_ar(a)
    lines = risk.short_lines_ar(a)
    assert len(lines) == 3 and "قيمة غير المطلعين 30.0 مليون$ (2025-06-30)" in lines[1] and "محجوب" in lines[2]


def test_the_scan_workflow_gives_the_sec_identity_so_supply_facts_are_not_always_unknown():
    with open(".github/workflows/smallcap-scan.yml", encoding="utf-8") as fh:
        text = fh.read()
    assert "SEC_USER_AGENT: ${{ secrets.SEC_USER_AGENT }}" in text
    assert '"options_radar/explosion_omega.py"' in text and '"options_radar/smallcap_risk.py"' in text


def test_sec_probe_reports_booleans_only_and_asks_nothing_without_an_identity(monkeypatch):
    from scripts import run_smallcap_scan as run

    monkeypatch.delenv("FINRA_API_AUTOMATION_APPROVED", raising=False)
    calls = []
    assert run.sec_probe({}, AS_OF, fetch=lambda *a: calls.append(a)) == {
        "identity_declared": False, "submissions": False, "facts": False, "shares_outstanding_dated": False,
        "public_float_dated": False, "short_interest": "GATED"} and not calls
    facts = {"facts": {"dei": {
        "EntityCommonStockSharesOutstanding": {"units": {"shares": [{"val": 5, "end": "2026-10-01", "filed": "2026-10-30"}]}},
        "EntityPublicFloat": {"units": {"USD": [{"val": 9.0, "end": "2026-03-31", "filed": "2026-10-30"}]}}}}}
    out = run.sec_probe({"SEC_USER_AGENT": "Name a@b.c"}, AS_OF, fetch=lambda cik, ua: ({"filings": {}}, facts))
    assert out == {"identity_declared": True, "submissions": True, "facts": True, "shares_outstanding_dated": True,
                   "public_float_dated": True, "short_interest": "GATED"}


def test_short_interest_opens_only_with_the_owner_record(monkeypatch):
    monkeypatch.delenv("FINRA_API_AUTOMATION_APPROVED", raising=False)
    assert risk.short_interest_status() == "GATED"
    monkeypatch.setenv("FINRA_API_AUTOMATION_APPROVED", "true")
    assert risk.short_interest_status() == "NOT_FETCHED"  # a recorded account is not data: still nothing shown
