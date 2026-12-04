"""Contract identity: official API fields first, the OCC symbol parsed by its documented layout as fallback."""
from datetime import date

import pytest

from options_radar import alpaca_chain as ac
from options_radar import occ


@pytest.mark.parametrize("symbol, root, expiry, typ, strike", [
    ("NFLX270115C00620000", "NFLX", date(2027, 1, 15), "CALL", 620.0),
    ("NFLX261211C00062500", "NFLX", date(2026, 12, 11), "CALL", 62.5),  # 62.5, never 620 or 6,250
    ("GOOG261218P00240000", "GOOG", date(2026, 12, 18), "PUT", 240.0),
    ("GOOGL261204C00250000", "GOOGL", date(2026, 12, 4), "CALL", 250.0),  # GOOGL is its own root, not GOOG + L
    ("SPY261202C00690000", "SPY", date(2026, 12, 2), "CALL", 690.0),
    ("QQQ261130P00610000", "QQQ", date(2026, 11, 30), "PUT", 610.0),
    ("SPXW261130P06800000", "SPXW", date(2026, 11, 30), "PUT", 6800.0),
    ("NDXP261204C21500000", "NDXP", date(2026, 12, 4), "CALL", 21500.0),
    ("SPY261130P00002500", "SPY", date(2026, 11, 30), "PUT", 2.5),
    ("F261218C00012125", "F", date(2026, 12, 18), "CALL", 12.125),
    ("SPXW  261130P06800000", "SPXW", date(2026, 11, 30), "PUT", 6800.0),  # OSI space padding
])
def test_parse_real_layouts(symbol, root, expiry, typ, strike):
    got = occ.parse(symbol)
    assert got == {"root": root, "expiry": expiry, "type": typ, "strike": strike, "adjusted": False}


def test_adjusted_root_is_flagged_not_guessed():
    got = occ.parse("NFLX1270115C00620000")
    assert got["root"] == "NFLX1" and got["adjusted"] is True and got["strike"] == 620.0


@pytest.mark.parametrize("bad", ["", "NFLX", "NFLX271315C00620000", "NFLX270115X00620000", "NFLX270115C0062000",
                                 "1NFLX270115C00620000", "TOOLONGX270115C00620000", None])
def test_malformed_symbols_return_none(bad):
    assert occ.parse(bad) is None


def test_api_fields_win_and_a_disagreement_is_recorded():
    api = {"strike_price": "62", "type": "call", "expiration_date": "2027-01-15", "size": "100",
           "root_symbol": "NFLX", "underlying_symbol": "NFLX"}
    got = occ.resolve("NFLX270115C00620000", api)
    assert got["strike"] == 62.0 and got["strike_source"] == "api" and got["symbol_mismatch"] == ["strike"]
    assert got["contract_size"] == 100.0 and got["expiry"] == date(2027, 1, 15) and got["type"] == "CALL"


def test_symbol_fallback_never_assumes_a_contract_size():
    got = occ.resolve("SPXW261130P06800000")
    assert got["strike"] == 6800.0 and got["strike_source"] == "symbol" and got["contract_size"] is None
    assert got["underlying"] == "SPX" and "symbol_mismatch" not in got


def test_api_alone_is_enough_and_nothing_is_none():
    api = {"strike_price": 380, "type": "put", "expiration_date": "2026-12-18", "size": 100, "root_symbol": "XYZ1"}
    got = occ.resolve("not-a-symbol", api)
    assert got["strike"] == 380.0 and got["adjusted"] is True  # the API's own root marks the adjustment
    assert occ.resolve("not-a-symbol", {"type": "put"}) is None and occ.resolve("junk") is None


@pytest.mark.parametrize("strike, text", [(620.0, "620"), (62.5, "62.5"), (6800.0, "6,800"), (12.125, "12.125"),
                                          (21500.0, "21,500"), (2.5, "2.5")])
def test_strike_text(strike, text):
    assert occ.strike_text(strike) == text


def _snap():
    return {"latestQuote": {"bp": 3.1, "ap": 3.15, "t": "2026-11-30T15:00:00Z"}, "dailyBar": {"v": 3002}}


def test_chain_rows_use_official_fields_and_reject_adjusted_contracts():
    rejects: dict[str, int] = {}
    snaps = {"NFLX270115C00620000": _snap(), "NFLX1270115C00620000": _snap(), "GOOGL261204C00250000": _snap()}
    oi = {"NFLX270115C00620000": {"open_interest": 3811, "open_interest_date": "2026-11-27", "strike_price": "620",
                                  "type": "call", "expiration_date": "2027-01-15", "size": "100"}}
    rows = {r["contract"]: r for r in ac.rows(snaps, today=date(2026, 11, 30), open_interest=oi, rejects=rejects)}
    assert rejects == {"adjusted_contract": 1}
    nflx, googl = rows["NFLX270115C00620000"], rows["GOOGL261204C00250000"]
    assert (nflx["strike"], nflx["type"], nflx["expiry"], nflx["strike_source"]) == (620.0, "CALL", "2027-01-15", "api")
    assert nflx["contract_size"] == 100.0 and nflx["open_interest"] == 3811.0
    assert googl["root"] == "GOOGL" and googl["strike"] == 250.0 and googl["contract_size"] is None  # unknown, not 100


@pytest.mark.parametrize("symbol, strike", [
    ("NFLX270115C00062000", 62),
    ("NFLX270108C00065000", 65),
    ("GOOG270115P00380000", 380),
    ("GOOGL270115P00370000", 370),
])
def test_owner_screenshot_exact_symbols(symbol, strike):
    assert occ.parse(symbol)["strike"] == strike


def test_conflicting_identity_is_not_ranked():
    rejects = {}
    symbol = "NFLX270115C00062000"
    assert ac.rows({symbol: _snap()}, today=date(2026, 11, 30),
                   open_interest={symbol: {"strike_price": "620"}}, rejects=rejects) == []
    assert rejects == {"contract_identity_mismatch": 1}


def test_invalid_provider_date_does_not_crash_scan():
    assert occ.resolve("NFLX270115C00062000", {"expiration_date": "bad"}) is None
