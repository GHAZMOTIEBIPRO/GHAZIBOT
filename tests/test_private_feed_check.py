from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from options_radar.desk_quotes import owner_quotes
from options_radar.macro import fetch_treasury_curve
from scripts import private_feed_check as probe

NOW = datetime(2027, 1, 1, 18, tzinfo=timezone.utc)
ENV = {
    "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true",
    "DATA_TERMS_CONFIRMED": "alpaca",
    "ALPACA_API_KEY": "abc",
    "ALPACA_SECRET_KEY": "secret",
}


def test_complete_and_gap():
    cal = probe.xc.get_calendar("XNYS")
    days = cal.sessions_in_range("2026-01-01", "2026-12-31")
    rows = [
        {"t": d.to_pydatetime().replace(tzinfo=timezone.utc) + timedelta(hours=5), "c": 100.5}
        for d in days
    ]
    assert probe.history(rows, cal, NOW) == "COMPLETE_200"
    assert probe.history(rows[:-1], cal, NOW) == "GAPS_OR_OLD"


def test_independent_quote_check_without_bars_or_prices_in_logs(monkeypatch):
    assert probe.run({})["status"] == "MISSING_KEYS"
    monkeypatch.setattr(probe.AlpacaBars, "bars", lambda *args: {"status": "HTTP_403"})
    monkeypatch.setattr(
        probe,
        "contract_sample",
        lambda session, env, symbol, expiry, now: {symbol + "270104C00720000"},
    )
    monkeypatch.setattr(
        probe,
        "batch",
        lambda session, names, *args: (
            {n: {"bp": 12.34, "ap": 12.35, "t": NOW.isoformat()} for n in names},
            "",
        ),
    )
    r = probe.run(ENV, clock=lambda: NOW)
    assert r["SPY_daily"] == "HTTP_403" and r["expiry_scope"] == "NEXT_SESSION"
    assert r["indicative"] == r["iex"] == {"CLOSED_OBSERVATION": 2}
    assert r["opra"] == "NOT_ENABLED" and not r["execution_ready"]
    assert not any(x in str(r) for x in ("12.34", "secret", "C00720000"))


def test_bad_primary_does_not_prevent_secondary(monkeypatch):
    def fake(session, names, feed, headers):
        dt = NOW - timedelta(seconds=95 if feed == "sip" else 2)
        return {s: {"bp": 99, "ap": 100, "t": dt.isoformat()} for s in names}, ""

    monkeypatch.setattr("options_radar.desk_quotes.batch", fake)
    env = ENV | {
        "ALPACA_PRIVATE_ALERTS_AUTHORIZED": "true",
        "ALPACA_SIP_PRIVATE_QUOTES_AUTHORIZED": "true",
        "ALPACA_BARS_FEED": "sip",
    }
    q, _ = owner_quotes({"by_symbol": {"SPY": {}}}, env, clock=lambda: NOW)
    assert "قديم" in q["SPY"] and "IEX جزئي" in q["SPY"] and "طلب 99" in q["SPY"]


def test_treasury_rollover(monkeypatch):
    xml = b"<root><properties><NEW_DATE>2026-12-31</NEW_DATE><BC_2YEAR>3.6</BC_2YEAR><BC_10YEAR>4.0</BC_10YEAR></properties></root>"

    def get(url, params, timeout):
        return SimpleNamespace(
            status_code=404 if params["field_tdr_date_value"] == 2027 else 200,
            content=xml,
            raise_for_status=lambda: None,
        )

    monkeypatch.setattr("options_radar.macro.requests.get", get)
    result = fetch_treasury_curve(NOW)
    assert (
        result["date"] == "2026-12-31"
        and result["prior_year_fallback"]
        and result["curve_10y_2y"] == 0.4
    )


def test_spxw_requires_exact_cash_contract_identity():
    row = {
        "symbol": "SPXW270104C02800000",
        "type": "call",
        "underlying_symbol": "SPX",
        "root_symbol": "SPXW",
        "expiration_date": "2027-01-04",
        "strike_price": "2800",
        "size": "100",
        "multiplier": "100",
        "style": "european",
        "status": "active",
        "tradable": True,
        "deliverables": [
            {
                "type": "cash",
                "symbol": "USD",
                "amount": "0",
                "allocation_percentage": "100",
                "delayed_settlement": False,
            }
        ],
    }
    expiry = NOW.date() + timedelta(days=3)
    assert probe.verified_listing(row, "SPX", expiry, NOW)
    for change in [
        {"symbol": "SPY270104C02800000"},
        {"strike_price": "2805"},
        {"type": "put"},
        {"deliverables": []},
        {"underlying_symbol": "NDX"},
        {"multiplier": "10"},
        {"expiration_date": "2027-01-05"},
    ]:
        assert not probe.verified_listing(row | change, "SPX", expiry, NOW)
