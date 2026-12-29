"""Offline Telegram rendering regressions. No transport or market calls."""
from datetime import datetime, timezone

from options_radar.telegram_ar import LRM, check_html
from scripts.run_options_hunter import budget_card
from scripts.send_news_flash_24x7 import format_message


def test_watch_card_separates_cost_status_and_evidence():
    now = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
    row = {"root": "MU", "underlying": "MU", "type": "PUT", "strike": 745, "cost_usd": 204,
           "dte": 0, "quote_time": now.isoformat(), "peer_multiple": 133.2, "spread_pct": .055,
           "underlying_change_pct": -2.14, "class": "CONFIRMED_BY_AVAILABLE_DATA"}
    card = budget_card(row, now)
    assert "MU · PUT 745" in card.subject
    assert "204" in card.rows[0][0] and "0DTE" in card.rows[0][1]
    assert card.rows[0][2] == "نشاط إرشادي"
    assert "-2.14%" in card.rows[1][0] and "5.5%" in card.rows[1][1]
    assert "133.2" in card.rows[2][0]
    row["quote_time"] = "2026-12-28T17:20:00Z"
    assert "قديم" in budget_card(row, now).rows[0][2]


def test_news_symbol_first_no_duplicate_reason_and_safe_source():
    record = {"symbol": "A&B", "headline": "ABC <X> إفصاح", "material_reasons": ["إفصاح"],
              "source": "SEC", "url": "https://example.org/?a=1&b=2"}
    text = format_message(record)
    check_html(text)
    assert f"{LRM}A&amp;B{LRM}" in text.splitlines()[0]
    assert text.count("إفصاح") == 1 and "&lt;X&gt;" in text
    assert "a=1&amp;b=2" in text and "وصل بعد" not in text
    assert "شموع" in text and "نفس الرسالة" in text
    assert "href=" not in format_message(dict(record, url="javascript:bad"))
