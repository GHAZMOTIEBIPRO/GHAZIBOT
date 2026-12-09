"""Black-76 model Greeks on the parity forward: arbitrage-consistent, refused on bad inputs."""
from datetime import datetime, timedelta, timezone

from options_radar import alpaca_chain as ac
from options_radar import black76 as b

F, K, T = 6000.0, 6000.0, 3 / 365


def test_put_call_parity_and_iv_round_trip():
    c, p = b.price(F, K, T, 0.15, 0.0, True), b.price(F, K, T, 0.15, 0.0, False)
    assert abs((c - p) - (F - K)) < 1e-9
    g = b.greeks(premium=c, forward=F, strike=K, years=T, rate=0.0, call=True)
    assert g["status"] == "OK" and abs(g["iv"] - 0.15) < 1e-3 and 0.45 < g["delta"] < 0.55
    put = b.greeks(premium=p, forward=F, strike=K, years=T, rate=0.0, call=False)
    assert abs(g["delta"] - put["delta"] - 1) < 1e-3 and g["gamma"] == put["gamma"] and g["theta"] < 0


def test_refuses_without_valid_inputs():
    assert b.greeks(premium=None, forward=F, strike=K, years=T, rate=0, call=True)["status"] == "INPUT_MISSING"
    assert b.greeks(premium=5, forward=None, strike=K, years=T, rate=0, call=True)["status"] == "INPUT_MISSING"
    below_intrinsic = b.greeks(premium=50, forward=6100, strike=6000, years=T, rate=0, call=True)
    assert below_intrinsic["status"] == "NO_IMPLIED_VOL"


def test_model_greeks_fill_only_missing_index_rows_on_an_ok_forward(monkeypatch):
    from scripts import run_options_hunter as h

    now = datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc)
    rows = [{"root": "SPXW", "expiry": "2026-12-02", "type": "CALL", "strike": 6000.0, "mid": 30.0, "delta": None},
            {"root": "SPXW", "expiry": "2026-12-02", "type": "PUT", "strike": 6000.0, "mid": 28.0, "delta": -0.4,
             "greeks_source": "provider_indicative"},
            {"root": "NDXP", "expiry": "2026-12-02", "type": "CALL", "strike": 21000.0, "mid": 90.0, "delta": None}]
    for row in rows:
        row["quote_time"] = now.isoformat()
    monkeypatch.setattr(h.pr, "implied_forward", lambda snaps, root, **kw: (
        {"status": "OK", "forward": 6002.0, "quotes_as_of": now.isoformat()} if root == "SPXW" else {"status": "LOW_QUALITY"}))
    status = h.model_greeks(rows, {"SPXW": {}, "NDXP": {}}, now)
    assert status == {"SPXW:2026-12-02": "OK", "NDXP:2026-12-02": "LOW_QUALITY"}
    assert rows[0]["greeks_source"] == b.SOURCE and rows[0]["forward_basis"] == "IMPLIED_FORWARD_NOT_CASH_INDEX"
    assert rows[1]["delta"] == -0.4 and rows[1]["greeks_source"] == "provider_indicative"  # provider kept
    assert rows[2]["delta"] is None  # a low-quality forward gives no Greeks


def test_coverage_counts_eligible_and_dte_buckets_and_confirmed_wording():
    rows = [{"contract": "A", "root": "SPY", "expiry": "2026-12-01", "dte": 0, "spread_pct": 0.05, "volume": 1,
             "iv": 0.2, "greeks_source": "provider_indicative"},
            {"contract": "B", "root": "SPY", "expiry": "2026-12-01", "dte": 20, "spread_pct": 0.6, "volume": 0,
             "iv": None, "greeks_source": None}]
    cov = ac.coverage({"SPY": {"A": {}, "B": {}, "C": {}}}, rows, {"zero_bid": 1}, {"SPY": 1})
    assert cov["eligible"] == 1 and cov["with_iv"] == 1 and cov["greeks_by_source"] == {"none": 1, "provider_indicative": 1}
    assert sum(cov["by_dte_bucket"].values()) == 2
    assert "ليس تأكيد دخول" in ac.CLASS_AR["CONFIRMED_BY_AVAILABLE_DATA"]


def test_model_greeks_refuse_stale_parity_and_stale_contract(monkeypatch):
    from scripts import run_options_hunter as h

    now = datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc)
    row = {"root": "SPXW", "expiry": "2026-12-02", "type": "CALL", "strike": 6000.0,
           "mid": 30.0, "delta": None, "quote_time": now.isoformat()}
    stale = (now - timedelta(minutes=10)).isoformat()
    monkeypatch.setattr(h.pr, "implied_forward", lambda *a, **k: {
        "status": "OK", "forward": 6002.0, "quotes_as_of": stale})
    assert h.model_greeks([row], {}, now)["SPXW:2026-12-02"] == "STALE_OR_FUTURE_PARITY"
    assert row["delta"] is None
    monkeypatch.setattr(h.pr, "implied_forward", lambda *a, **k: {
        "status": "OK", "forward": 6002.0, "quotes_as_of": now.isoformat()})
    row["quote_time"] = stale
    h.model_greeks([row], {}, now)
    assert row["delta"] is None


# Independent oracle: QuantLib 1.44 (BSD-3-Clause), run once in an isolated environment (no network, no
# secrets) by docs/omega/PRO_CANDIDATES.md. The premium is QuantLib's Black-76 price, so our solver
# must recover sigma and the Greeks from a price it did not compute. Theta is Richardson-extrapolated
# on QuantLib prices. Tolerances are half a unit of each output's rounding plus solver slack.
# F, K, T (years), r, call, premium, reference
QUANTLIB_1_44 = [
    (6000.0, 6000.0, 1 / 365, 0.0, True, 18.79338573,
     {"iv": 0.15, "delta": 0.5015661155, "gamma": 0.008468580929, "vega": 1.252885946, "theta": -9.396643788}),
    (6000.0, 6060.0, 3 / 365, 0.045, True, 11.09578828,
     {"iv": 0.15, "delta": 0.2341704133, "gamma": 0.003758257704, "vega": 1.668048625, "theta": -4.168753806}),
    (6000.0, 5820.0, 3 / 365, 0.0, False, 10.6007115,
     {"iv": 0.3, "delta": -0.1285002774, "gamma": 0.001285947735, "vega": 1.141498811, "theta": -5.707494727}),
    (7690.0, 7767.0, 30 / 365, 0.045, False, 173.9769251,
     {"iv": 0.15, "delta": -0.5810835615, "gamma": 0.001175653332, "vega": 8.571396944, "theta": -2.12139988}),
    (5000.0, 4850.0, 0.25 / 365, 0.0, False, 0.7704399203,
     {"iv": 0.6, "delta": -0.02573187103, "gamma": 0.0007626064035, "vega": 0.07834997296, "theta": -9.40199517}),
    (7690.0, 7690.0, 0.5, 0.045, True, 169.6609389,
     {"iv": 0.08, "delta": 0.499906889, "gamma": 0.0008963206317, "vega": 21.2019626, "theta": -0.4437834071}),
]
TOL = {"iv": 1e-4, "delta": 1e-4, "gamma": 1e-6, "vega": 1e-4, "theta": 1e-4}


def test_greeks_match_quantlib_reference():
    for f, k, t, r, call, premium, ref in QUANTLIB_1_44:
        g = b.greeks(premium=premium, forward=f, strike=k, years=t, rate=r, call=call)
        assert g["status"] == "OK", (f, k, t)
        for name, want in ref.items():
            # theta also gets a relative allowance: its reference is a finite difference.
            assert abs(g[name] - want) <= TOL[name] + 1e-6 * abs(want), (name, f, k, t, g[name], want)


# Second independent oracle: py_vollib 1.0.1 (MIT) analytical Black-76, run once in an isolated sandbox
# (separate venv, empty environment, no network namespace) by docs/omega/EXTERNAL_STUDY_2026-12-09.md.
# It adds what the QuantLib set lacks: hour-scale 0DTE and an NDX-level forward. Values only, no code.
# F, K, T (years), r, call, premium, sigma, delta, gamma, vega (per vol point), theta (per calendar day)
PY_VOLLIB_1_0_1 = [
    (6000.0, 6000.0, 0.00034246575342465754, 0.0, True, 6.644480177077082, 0.15, 0.5005537066814231,
     0.02395292550452833, 0.4429650607001815, -26.57790364201088),
    (6000.0, 5970.0, 0.00034246575342465754, 0.0, False, 0.5779126145097839, 0.18, -0.0659746787779101,
     0.006417703574038781, 0.14242027109510721, -10.254259518847718),
    (6000.0, 6060.0, 0.0027397260273972603, 0.0, True, 1.7765945159478964, 0.14, 0.08783646199457203,
     0.0036271099543911584, 0.5008392923323682, -3.505875046326578),
    (6000.0, 5880.0, 0.00821917808219178, 0.0, False, 9.629563084741351, 0.22, -0.15318067369941107,
     0.0019757014663068953, 1.2861004613548448, -4.715701691634431),
    (21000.0, 21100.0, 0.005479452054794521, 0.0, True, 80.67071312893135, 0.2, 0.37695678586416814,
     0.0012216668115599954, 5.904165083813238, -29.52082541906619),
    (21000.0, 20500.0, 0.019178082191780823, 0.0, False, 112.39813112815287, 0.26, -0.24595746524810225,
     0.000416628140244549, 9.161481586933695, -17.01418009001972),
    (450.0, 455.0, 0.019178082191780823, 0.045, True, 5.258425120280377, 0.3, 0.40280423000452986,
     0.020689199627728513, 0.2410433463477137, -0.5158731574719546),
    (450.0, 430.0, 0.0821917808219178, 0.045, False, 9.34635237040978, 0.35, -0.30626092455220866,
     0.007755595046341419, 0.4517899717063957, -0.26239186014379445),
]


def test_greeks_match_py_vollib_reference_for_0dte_hours_and_ndx_level_forwards():
    for f, k, t, r, call, premium, sigma, delta, gamma, vega, theta in PY_VOLLIB_1_0_1:
        g = b.greeks(premium=premium, forward=f, strike=k, years=t, rate=r, call=call)
        assert g["status"] == "OK", (f, k, t)
        want = {"iv": sigma, "delta": delta, "gamma": gamma, "vega": vega, "theta": theta}
        for name, value in want.items():
            assert abs(g[name] - value) <= TOL[name] + 1e-6 * abs(value), (name, f, k, t, g[name], value)
        assert abs(b.price(f, k, t, sigma, r, call) - premium) < 1e-9


def test_premium_with_no_time_value_left_is_refused_not_guessed():
    """Deep in the money at 3 hours the model's own time value is 0.0 in floating point: py_vollib returns
    sigma = 0 (no volatility), we refuse. This is the intrinsic check only. A small positive time value is still solved, which is
    the open limitation in docs/omega/EXTERNAL_STUDY_2026-12-09.md (no tick threshold)."""
    f, k, t = 6000.0, 5700.0, 3 / (365 * 24)
    premium = b.price(f, k, t, 0.15, 0.0, True)
    assert premium <= f - k  # no time value left
    assert b.greeks(premium=premium, forward=f, strike=k, years=t, rate=0.0, call=True)["status"] == "NO_IMPLIED_VOL"
