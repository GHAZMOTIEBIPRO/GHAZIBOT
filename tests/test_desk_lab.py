import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from options_radar.desk_quotes import describe, owner_quotes, render
from scripts.desk_lab import evaluate

NOW = datetime(2026, 10, 12, 16, tzinfo=timezone.utc)
QUOTE = {"bp": 2.23, "ap": 2.25, "t": NOW.isoformat()}


def test_freshness():
    assert "19:00:00" in describe(QUOTE, NOW)
    for bad in (
        {"t": None},
        {"t": (NOW + timedelta(seconds=1)).isoformat()},
        {"bp": 2.35},
        {"ap": float("nan")},
        {"bp": True},
        {"bp": 0.1},
    ):
        assert "طلب 2.23" not in describe(QUOTE | bad, NOW)
    assert "2.23" not in describe(QUOTE, NOW + timedelta(seconds=61))


def test_owner_quotes_partial_fallback():
    feeds = []

    def get(url, params, **kwargs):
        feed = params["feed"]
        feeds.append(feed)
        name = params["symbols"]
        assert kwargs["allow_redirects"] is False
        return SimpleNamespace(
            status_code=403 if feed in ("sip", "opra") else 200,
            content=b"ok",
            json=lambda: {"quotes": {name: QUOTE}},
        )

    env = {
        "ALPACA_API_KEY": "a",
        "ALPACA_SECRET_KEY": "b",
        "ALPACA_BARS_FEED": "sip",
        "ALPACA_OPTIONS_FEED": "opra",
        "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
        "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true",
    }
    report = {
        "_private_cards": [
            {"symbol": "SPY", "direction_research": "CALL", "contract": "SPY270104C00720000"}
        ]
    }
    session = SimpleNamespace(get=get)
    owner_quotes(report, env, session, lambda: NOW)
    assert feeds == ["iex", "indicative"]
    env.update(
        ALPACA_SIP_PRIVATE_QUOTES_AUTHORIZED="true", ALPACA_OPRA_PRIVATE_QUOTES_AUTHORIZED="true"
    )
    quotes, _ = owner_quotes(report, env, session, lambda: NOW)
    assert feeds[-4:] == ["sip", "iex", "opra", "indicative"]
    text = render(report, quotes)
    assert "IEX جزئي" in text and "إرشادي معدّل" in text and "2.2300" in text
    assert "2.23" not in str(report)


def test_lab():
    idea = {
        "behavior": "open",
        "trigger": "break",
        "window": "15m",
        "settings": {},
        "lead": "a",
        "critic": "b",
        "lead_scores": [3] * 4,
        "critic_scores": [3] * 4,
    }
    rows = []
    for i in range(120):
        t = NOW - timedelta(days=121 - i)
        rows.append(
            {
                "known": t.isoformat(),
                "start": t.isoformat(),
                "end": (t + timedelta(minutes=15)).isoformat(),
                "gross": 0.002 if i % 4 else -0.001,
                "control": 0,
                "early_twin": 0,
                "late_twin": 0,
                "benchmark": 0,
                "late": 0.001,
                "fee": 0.0001,
                "slippage": 0.0001,
            }
        )
    db = sqlite3.connect(":memory:")
    assert evaluate(idea, rows[:90], lambda: rows[90:], db) == "PAPER_REVIEW_ONLY"
    assert evaluate(idea | {"name": "other"}, [], None, db) == "DUPLICATE"
    assert evaluate(idea | {"window": "5m", "critic_scores": [2] * 4}, [], None, db) == "SCORE"
    assert (
        evaluate(idea | {"window": "10m"}, [r | {"early_twin": 0.004} for r in rows[:90]], None, db)
        == "CONTROL_early_twin"
    )
    assert evaluate(idea | {"window": "3m"}, rows[:90], lambda: rows[:30], db) == "OVERLAP"
