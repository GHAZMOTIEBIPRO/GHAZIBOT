from datetime import date, datetime, timedelta, timezone

from options_radar import spx_runtime as rt
from scripts import run_options_hunter as hunter, telegram_commands as tc

NOW = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
EXP = date(2026, 12, 4)


def test_pagination_failure_cannot_claim_complete(monkeypatch):
    replies = iter([(200, {"snapshots": {"A": {}}, "next_page_token": "more"}), (500, None)])
    monkeypatch.setattr(hunter, "_get", lambda *a: next(replies))
    audit = {}
    assert hunter.chain("SPXW", "2026-12-04", {}, audit=audit)[1] == 1
    assert audit["snapshots_complete"] is False


def test_empty_page_shape_is_not_complete(monkeypatch):
    monkeypatch.setattr(hunter, "_get", lambda *a: (200, {}))
    audit = {}
    hunter.chain("SPXW", "2026-12-04", {}, audit=audit)
    assert audit["snapshots_complete"] is False


def test_private_command_and_insufficient_data(monkeypatch, tmp_path):
    assert tc.parse("/gamma spx") == ("gamma", "SPX")
    assert tc.parse("/gamma SPY") == ("help", None)
    assert "صلاحية" in tc.answer("gamma", "SPX", NOW, {}, tmp_path)["text"]
    monkeypatch.setattr(rt, "_session", lambda now: (EXP, NOW + timedelta(hours=6), "2026-12-03"))
    out = rt.context("SPXW", {}, {}, {}, NOW)
    assert out["reason"] == "INCOMPLETE_PAGINATION" and out["call_wall"] is None
    assert "لم تكتمل" in rt.compact_context(out)


def test_context_rejects_stale_absolute_time(monkeypatch):
    monkeypatch.setattr(rt, "_session", lambda now: (EXP, NOW + timedelta(hours=6), "2026-12-03"))
    symbol = "SPXW261204C06800000"
    snaps = {symbol: {"latestQuote": {"bp": 2, "ap": 2.1, "t": (NOW - timedelta(minutes=20)).isoformat()}}}
    out = rt.context("SPXW", snaps, {}, {"snapshots_complete": True, "contracts_complete": True}, NOW)
    assert out["reason"] == "FORWARD_QUALITY"


def test_context_with_complete_synthetic_inventory(monkeypatch):
    monkeypatch.setattr(rt, "_session", lambda now: (EXP, NOW + timedelta(hours=6), "2026-12-03"))
    monkeypatch.setattr(rt.parity_reference, "implied_forward",
                        lambda *a, **k: {"status": "OK", "forward": 6800, "quotes_as_of": NOW.isoformat()})
    monkeypatch.setattr(rt.black76, "greeks", lambda **k: {"gamma": 0.01})
    snaps, metadata = {}, {}
    for side, strike in (("C", 6810), ("P", 6790)):
        symbol = f"SPXW261204{side}{strike * 1000:08d}"
        snaps[symbol] = {"latestQuote": {"bp": 2, "ap": 2.1, "t": NOW.isoformat()}}
        metadata[symbol] = {"strike_price": strike, "size": 100, "open_interest": 100,
                            "open_interest_date": "2026-12-03"}
    audit = {"snapshots_complete": True, "contracts_complete": True}
    out = rt.context("SPXW", snaps, metadata, audit, NOW)
    assert out["status"] == "RESEARCH_ONLY" and out["call_wall"] == 6810
    assert "ليس النقدي" in rt.compact_context(out)
    metadata.pop(next(iter(metadata)))
    assert rt.context("SPXW", snaps, metadata, audit, NOW)["reason"] == "INVENTORY_MISMATCH"


def test_future_quotes_not_reported_as_fresh():
    from options_radar.alpaca_chain import freshness

    rows = [{"quote_time": (NOW + timedelta(seconds=10)).isoformat()},
            {"quote_time": (NOW - timedelta(seconds=20)).isoformat()}]
    assert freshness(rows, NOW)["age_s"] == 20
    assert freshness(rows[:1], NOW)["age_s"] is None
