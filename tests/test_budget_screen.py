"""Budget research screen: stage counts, own quote age, no forced contract, 0DTE apart, transparent order."""
from datetime import datetime, timedelta, timezone

from options_radar import budget_screen as bs
from options_radar.telegram_ar import check_html
from scripts import run_options_hunter as hunter

AT = datetime(2026, 12, 7, 16, 0, tzinfo=timezone.utc)  # Monday 11:00 New York


def row(contract, ask, *, bid=None, dte=3, spread=0.04, age=30, size=100.0, volume=500.0, typ="CALL"):
    return {"contract": contract, "root": contract[:4], "underlying": contract[:4], "type": typ, "strike": 100.0,
            "expiry": "2026-12-10", "dte": dte, "bid": ask * 0.96 if bid is None else bid, "ask": ask,
            "mid": ask * 0.98, "spread_pct": spread, "volume": volume, "open_interest": 1000.0,
            "contract_size": size, "quote_time": None if age is None else (AT - timedelta(seconds=age)).isoformat()}


def by_volume(r, age):
    """A stand-in classifier: activity from volume only (the real one is alpaca_chain.classify)."""
    if r["volume"] >= 2000:
        return "UNUSUAL_ACTIVITY", ["Vol/OI 2.0"]
    return ("EARLY_WATCH", ["Vol/OI 0.6"]) if r["volume"] >= 1000 else ("REJECTED", ["activity not above"])


def run(rows, **kw):
    kw.setdefault("in_session", True)
    return bs.screen(rows, contracts_seen=len(rows) + 10, at=AT, classify_row=by_volume, **kw)


def test_each_stage_is_counted_and_the_budget_band_is_inclusive():
    rows = [row("AAAA1", 2.50, volume=3000), row("BBBB1", 2.00, volume=1500), row("CCCC1", 3.00, volume=900),
            row("DDDD1", 1.99, volume=5000),  # 199 $: below the band
            row("EEEE1", 3.01, volume=5000),  # 301 $: above the band
            row("FFFF1", 2.50, age=1200, volume=5000),  # its own quote is 20 minutes old
            row("GGGG1", 2.50, age=None, volume=5000),  # quote time unknown
            row("HHHH1", 2.50, spread=0.30, volume=5000),
            row("IIII1", 2.50, size=None, volume=5000),  # official size unknown: no cost, 100 never assumed
            row("JJJJ1", 2.50, bid=0.0, volume=5000)]  # one-sided
    out = run(rows)
    assert out["funnel"] == {"scanned": 20, "two_sided": 9, "screenable": 6, "in_budget": 3, "with_activity": 2}
    assert out["decision"] == "CANDIDATES" and [r["contract"] for r in out["later"]] == ["AAAA1", "BBBB1"]
    assert out["later"][0]["cost_usd"] == 250.0 and out["later"][0]["quote_age_s"] == 30.0


def test_no_contract_is_forced_and_the_stopping_stage_is_named():
    quiet = run([row("AAAA1", 2.50, volume=10)])
    assert quiet["decision"] == "WAIT" and quiet["stopped_at"] == "with_activity" and not quiet["later"]
    rich = run([row("AAAA1", 9.00, volume=9000)])
    assert rich["decision"] == "WAIT" and rich["stopped_at"] == "in_budget"
    assert run([])["stopped_at"] == "two_sided"


def test_outside_the_session_nothing_is_a_current_candidate():
    out = run([row("AAAA1", 2.50, volume=3000)], in_session=False)
    assert out["decision"] == "HISTORICAL" and out["today_0dte"] == [] and out["later"] == []
    assert out["funnel"]["with_activity"] == 1  # the counts stay true; only the presentation changes


def test_0dte_is_its_own_section_and_the_order_is_transparent():
    rows = [row("ZERO1", 2.50, dte=0, volume=1500), row("LATE1", 2.50, volume=1500, spread=0.08),
            row("LATE2", 2.50, volume=1500, spread=0.02), row("LATE3", 2.50, volume=2500, spread=0.20),
            row("LATE4", 2.50, volume=1500, spread=0.02, age=5)]
    out = run(rows)
    assert [r["contract"] for r in out["today_0dte"]] == ["ZERO1"]
    # unusual before early watch; then narrower spread; then the fresher quote; at most three per section
    assert [r["contract"] for r in out["later"]] == ["LATE3", "LATE4", "LATE2"]


def test_quote_age_uses_each_contracts_own_time_and_rejects_the_future():
    assert bs.quote_age_s(row("A", 2.5, age=42), AT) == 42.0
    assert bs.quote_age_s(row("A", 2.5, age=-30), AT) is None and bs.quote_age_s({"quote_time": "x"}, AT) is None
    later = AT + timedelta(minutes=3)  # a long sequential fetch: the age at send is larger than at decision
    assert bs.quote_age_s(row("A", 2.5, age=42), later) == 222.0


def test_the_budget_section_renders_whole_and_arabic():
    out = run([row("ZERO1", 2.50, dte=0, volume=1500), row("LATE1", 2.20, volume=3000)])
    text = "".join(hunter.budget_blocks(out, AT + timedelta(seconds=20)))
    check_html(text)
    assert "فرز ميزانية 200–300$" in text and "ضمن الميزانية 2" in text and "اليوم 0DTE" in text
    assert "عمر العرض 50 ث" in text and "ليس تأكيد دخول" in text and "_" not in text.replace("<", "")
    wait = "".join(hunter.budget_blocks(run([row("AAAA1", 9.0, volume=9000)]), AT, compact=True))
    assert "قرار: انتظار" in wait and "توقف عند: ضمن الميزانية" in wait
    assert hunter.age_ar(None) == "غير معروف" and hunter.age_ar(600) == "10 د" and hunter.age_ar(7200) == "2 س"
