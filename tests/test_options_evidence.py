"""IEX corroboration is optional, timestamp-checked, and stays in private cards."""
from datetime import datetime, timezone

from scripts import render_message_samples as samples
from scripts import run_options_hunter as h


def snapshot(stamp="2026-11-30T15:14:12Z", prior="2026-11-27T05:00:00Z", price=101):
    return {"latestTrade": {"p": price, "t": stamp}, "prevDailyBar": {"c": 100, "t": prior}}


def test_only_current_equity_trades_and_prior_xnys_close():
    rows = {"SPY": snapshot(), "SPXW": snapshot(), "NDXP": snapshot(), "QQQ": snapshot(price=99),
            "NVDA": snapshot("2026-11-30T15:16:00Z"), "AMD": snapshot("2026-11-30T15:09:59Z"),
            "META": snapshot(prior="2026-11-26T05:00:00Z"), "MU": snapshot(price=float("nan")),
            "GOOG": snapshot("2026-11-30T15:15:00"), "AAPL": {}, "BABA": None}
    changes = h.fresh_moves(rows, samples.NOW)
    assert {k: round(v, 2) for k, v in changes.items()} == {"SPY": 1, "QQQ": -1}
    assert not h.fresh_moves(rows, datetime(2026, 11, 30, 21, 0, tzinfo=timezone.utc))
    assert not h.fresh_moves({"SPY": snapshot("2026-11-30T14:29:00Z")},
                             datetime(2026, 11, 30, 14, 31, tzinfo=timezone.utc))


def test_activity_evidence_in_digest_and_options_command():
    result = samples.options_result()
    for group in [*result["ranked"].values(), result["budget"]["today_0dte"], result["budget"]["later"]]:
        for row in group:
            row.update(peer_multiple=3.2, underlying_change_pct=None if row["root"] == "SPXW" else 1.25)
    for compact in (False, True):
        text = samples.plain("\n".join(h.render(result, samples.NOW, compact=compact)))
        assert "الحجم 3.2× وسيط الفئة" in text and "الفرق " in text
        assert "حركة الأصل غير موثقة" in text and "IEX +1.25%" in text
    assert "peer_multiple" not in str(h.public_diagnostics(result))
