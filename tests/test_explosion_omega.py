"""EXPLOSION Ω: tiers under $10, SEC supply facts with their dates, and nothing estimated or invented."""
from datetime import date
from pathlib import Path

from options_radar import explosion_omega as ex
from options_radar import smallcap_risk as risk
from options_radar import smallcap_scan as sc

AS_OF = date(2026, 12, 8)


def _sec(shares=18_500_000, shares_as_of="2026-11-03", amended=None, public_float=None, form="10-Q"):
    return {"shares_outstanding": {"shares": shares, "as_of": shares_as_of, "form": form} if shares else None,
            "other_risks": {"CHARTER_AMENDMENT": {"filed": amended}} if amended else {},
            "public_float": public_float, "short_interest": "GATED"}


def test_tiers_split_at_fifty_cents_and_ten_dollars():
    assert [ex.tier(p) for p in (0.49, 0.50, 9.99, 10.0, 15.0)] == ["ISOLATED", "MAIN", "MAIN", "ABOVE_10", "ABOVE_10"]
    assert ex.tier(None) is None and ex.tier(0) is None
    assert sc.PRICE_MIN == ex.MAIN_MIN  # the scan reaches down to the EXPLOSION floor and no lower


def test_supply_profile_buckets_dates_and_unknowns():
    p = ex.supply_profile(_sec(), 4.62, as_of=AS_OF)
    assert p["tier"] == "MAIN" and p["shares_bucket"] == "10M_TO_50M" and p["flags"] == []
    assert p["shares_bucket_as_of"] == "2026-11-03"
    assert not any("approx" in k or "cap" in k for k in p)  # nothing estimated from the count
    assert (p["float_shares"], p["halt_status"], p["borrow"], p["short_interest"]) == (
        "UNKNOWN", "UNKNOWN", "UNKNOWN", "GATED")
    assert p["probability"] is None and p["opportunity_confirmed"] is False
    assert ex.supply_profile(_sec(shares=6_000_000), 1.0, as_of=AS_OF)["shares_bucket"] == "UNDER_10M"
    assert ex.supply_profile(_sec(shares=None), 1.0, as_of=AS_OF)["shares_bucket"] == "UNKNOWN"


def test_a_stale_pre_split_or_foreign_share_count_is_flagged_and_a_bad_date_is_unknown():
    stale = ex.supply_profile(_sec(shares_as_of="2026-06-30"), 2.0, as_of=AS_OF)
    assert stale["flags"] == ["SHARE_COUNT_STALE"]
    split = ex.supply_profile(_sec(amended="2026-11-20"), 2.0, as_of=AS_OF)
    assert split["flags"] == ["SHARE_COUNT_MAY_PREDATE_SPLIT"]
    assert "قد يسبق تقسيماً" in ex.line_ar(split) and "≈" not in ex.line_ar(split)
    # a 20-F filer reports a reverse split on a 6-K, which carries no item 5.03: say the split is not tracked
    foreign = ex.supply_profile(_sec(form="20-F", shares_as_of="2026-09-01"), 2.0, as_of=AS_OF)
    assert foreign["flags"] == ["SPLITS_NOT_TRACKED"] and "6-K" in ex.line_ar(foreign)
    bad = ex.supply_profile(_sec(shares_as_of="not-a-date"), 2.0, as_of=AS_OF)  # one bad fact, not a lost run
    assert bad["shares_bucket"] == "UNKNOWN" and bad["flags"] == [] and bad["shares_bucket_as_of"] is None


def test_public_float_is_dated_dollars_filed_by_the_cutoff_and_never_a_share_count():
    facts = {"facts": {"dei": {"EntityPublicFloat": {"units": {"USD": [
        {"val": 30_000_000, "end": "2025-06-30", "filed": "2026-03-20", "form": "10-K"},
        {"val": 41_200_000, "end": "2026-06-30", "filed": "2026-12-10", "form": "10-K"}]}}}}}
    pf = risk.public_float(facts, as_of=AS_OF)
    assert pf == {"usd": 30_000_000.0, "as_of": "2025-06-30", "filed": "2026-03-20", "form": "10-K"}  # Dec 10 not yet filed
    two = {"facts": {"dei": {"EntityPublicFloat": {"units": {"USD": [
        {"val": 1, "end": "2026-06-30", "filed": "2026-09-01"}, {"val": 2, "end": "2026-06-30", "filed": "2026-09-01"}]}}}}}
    assert risk.public_float(two, as_of=AS_OF) is None
    for junk in (0, True, -5):  # zero, a flag or a negative is not a value
        bad = {"facts": {"dei": {"EntityPublicFloat": {"units": {"USD": [
            {"val": junk, "end": "2026-06-30", "filed": "2026-09-01"}]}}}}}
        assert risk.public_float(bad, as_of=AS_OF) is None
    a = risk.assess({"filings": {"recent": {}}}, facts, as_of=AS_OF)
    assert a["public_float"]["usd"] == 30_000_000.0 and a["float_shares"] == "UNKNOWN"
    assert a["short_interest"] == "GATED" and a["borrow"] == "UNKNOWN"
    assert "دولارات لا أسهم" in risk.line_ar(a) and "محجوب" in risk.line_ar(a)
    lines = risk.short_lines_ar(a)
    assert len(lines) == 3 and "قيمة غير المطلعين 30.0 مليون$ (2025-06-30)" in lines[1] and "محجوب" in lines[2]


def test_the_scan_workflow_gives_the_sec_identity_so_supply_facts_are_not_always_unknown():
    text = (Path(__file__).resolve().parents[1] / ".github/workflows/smallcap-scan.yml").read_text(encoding="utf-8")
    assert "SEC_USER_AGENT: ${{ secrets.SEC_USER_AGENT }}" in text
    job_env = text.split("steps:", 1)[0]
    assert "SEC_USER_AGENT" not in job_env  # scoped to the scan step, not handed to every step of the job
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


def test_sub_dollar_names_get_their_own_two_slots_and_never_displace_a_name_over_one_dollar():
    from scripts import run_smallcap_scan as run

    over = [{"symbol": f"A{i}", "price": 2.0 + i} for i in range(9)]
    under = [{"symbol": f"P{i}", "price": 0.6} for i in range(3)]
    picked = run.alert_slots(under[:1] + over[:4] + under[1:] + over[4:])  # sub-dollar names ranked first
    assert [r["symbol"] for r in picked] == [*(f"A{i}" for i in range(8)), "P0", "P1"]
    assert run.alert_slots(over[:3]) == over[:3] and run.alert_slots([]) == []


def test_the_isolated_count_is_liquid_names_under_fifty_cents_only(monkeypatch, tmp_path):
    from datetime import datetime, timezone

    from scripts import run_smallcap_scan as run

    def snap(price, shares):
        return {"latestTrade": {"p": price}, "dailyBar": {"v": shares}}

    snaps = {"LIQ": snap(0.30, 1_000_000), "THIN": snap(0.30, 1_000), "MAIN": snap(4.0, 1_000_000),
             "NOPRICE": {"dailyBar": {"v": 10_000_000}}}
    monkeypatch.setattr(run, "universe", lambda _p: list(snaps))
    monkeypatch.setattr(run, "snapshots", lambda symbols, headers: snaps)
    asked = []
    monkeypatch.setattr(run, "daily_history", lambda symbols, *a: asked.extend(symbols) or {})
    monkeypatch.setattr(run.sc, "evaluate", lambda s, *a: {"symbol": s, "eligible": False})
    out = run.scan({}, datetime(2026, 12, 8, 17, 0, tzinfo=timezone.utc), tmp_path, {}, dry_run=True)
    assert out["coverage"]["isolated_under_050"] == 1  # 0.30 x 1M passes the dollar floor; 0.30 x 1k does not
    assert asked == ["MAIN"] and out["coverage"]["prefiltered"] == 1  # nothing under 0.50 is ever scanned
    snaps["NULL"] = None  # a symbol answered with null is dropped, not allowed to end the run
    assert run.scan({}, datetime(2026, 12, 8, 17, 0, tzinfo=timezone.utc), tmp_path, {}, dry_run=True)


def _ranked():
    return ([{"symbol": "P0", "price": 0.6}] + [{"symbol": f"A{i}", "price": 2.0 + i} for i in range(9)]
            + [{"symbol": f"P{i}", "price": 0.7} for i in (1, 2)])


def test_the_scan_run_and_the_smallcaps_command_both_alert_through_the_slots(monkeypatch, tmp_path):
    import sys
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from scripts import run_smallcap_scan as run
    from scripts import telegram_commands as tc

    want = [*(f"A{i}" for i in range(8)), "P0", "P1"]
    result = {"candidates": _ranked(), "snaps": {}, "hist": {}, "coverage": {"universe": 1, "snapshots": 1},
              "open_at": datetime(2026, 12, 8, 14, 30, tzinfo=timezone.utc), "close_at": None}
    seen = []
    monkeypatch.setattr(run, "scan", lambda *a, **k: result)
    monkeypatch.setattr(run, "decide", lambda *a: SimpleNamespace(allowed=True))
    monkeypatch.setattr(run.rw, "previous_success", lambda *a, **k: ("OK", None))
    monkeypatch.setattr(run, "new_since", lambda candidates, *a: candidates)
    monkeypatch.setattr(run, "attach_sec_risk", lambda rows, *a: seen.append([r["symbol"] for r in rows]))
    monkeypatch.setattr(run, "sec_probe", lambda *a: {})
    monkeypatch.setattr(sys, "argv", ["run_smallcap_scan", "scan", "--dry-run"])
    monkeypatch.setenv("ALPACA_API_KEY", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")
    assert run.main() == 0 and seen == [want]
    shown = []
    monkeypatch.setattr(run, "message", lambda rows, *a: shown.append([r["symbol"] for r in rows]) or ["x"])
    tc.answer("smallcaps", None, result["open_at"], {"ALPACA_API_KEY": "k", "ALPACA_SECRET_KEY": "s"},
              tmp_path / "state" / "telegram")
    assert shown == [want] and seen[-1] == want


def test_a_share_count_must_be_a_positive_number_and_a_split_compares_dates_not_text():
    for junk in (0, -5, True, "12"):
        bad = {"facts": {"dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
            {"val": junk, "end": "2026-11-03", "filed": "2026-11-05"}]}}}}}
        assert risk.shares_outstanding(bad, as_of=AS_OF) is None
    compact = ex.supply_profile(_sec(shares_as_of="20261103", amended="2026-11-20"), 2.0, as_of=AS_OF)
    assert compact["flags"] == ["SHARE_COUNT_MAY_PREDATE_SPLIT"]
    assert ex.supply_profile(_sec(amended="not-a-date"), 2.0, as_of=AS_OF)["flags"] == []
