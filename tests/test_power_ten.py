"""Power Ten regression checks. No network, credentials or market values."""
from datetime import datetime, timedelta, timezone

from options_radar import session_evidence as evidence

NOW = datetime(2026, 11, 30, 15, 15, tzinfo=timezone.utc)
WINDOW = (NOW.replace(hour=14, minute=30), NOW.replace(hour=21, minute=0), "2026-11-27")


def sample():
    row = {"contract": "S", "underlying": "META", "type": "CALL", "quote_time": NOW.isoformat(),
           "volume": 1000, "open_interest_date": "2026-11-01", "open_interest": 100, "dte": 2,
           "vol_to_oi_ratio": 10.0, "spread_pct": 0.05, "mid": 1.0}
    return row, {"META": {"S": {"dailyBar": {"v": 1000, "t": "2026-11-30T05:00:00Z"}}}}


def test_volume_and_quote_must_belong_to_this_session():
    row, chains = sample()
    for stamp in (None, "2026-11-27T05:00:00Z", "2026-12-01T05:00:00Z", "bad"):
        chains["META"]["S"]["dailyBar"]["t"] = stamp
        assert not evidence.screened([row], chains, NOW, WINDOW, {})
    row, chains = sample()
    for offset in (-901, 1):
        row["quote_time"] = (NOW + timedelta(seconds=offset)).isoformat()
        assert not evidence.screened([row], chains, NOW, WINDOW, {})


def test_stale_oi_never_confirms_and_independent_volume_survives():
    from options_radar import alpaca_chain as ac

    row, chains = sample()
    args = {"underlying_change_pct": 1, "quote_age_s": 0, "in_session": True}
    for day in ("2026-11-01", "2026-11-30", None):
        row["open_interest_date"] = day
        clean, = evidence.screened([row], chains, NOW, WINDOW, {"META": {"trade_time": NOW}})
        assert clean["vol_to_oi_ratio"] is None and clean["open_interest"] is None
        assert ac.classify(clean, bucket_median_volume=1000, **args)[0] == "REJECTED"
        assert ac.classify(clean, bucket_median_volume=100, **args)[0] == "CONFIRMED_BY_AVAILABLE_DATA"
    row["open_interest_date"] = "2026-11-27"
    clean, = evidence.screened([row], chains, NOW, WINDOW, {})
    assert clean["vol_to_oi_ratio"] == 10


def test_previous_session_and_early_close():
    assert evidence.bounds(NOW) == WINDOW
    assert evidence.bounds(NOW.replace(day=27, hour=18, minute=0)) is None
    assert evidence.bounds(NOW.replace(month=12, day=28))[2] == "2026-12-24"


def test_expired_confirmation_and_session_are_removed_before_delivery():
    row, _ = sample()
    row.update({"class": "CONFIRMED_BY_AVAILABLE_DATA", "confirmation_at": NOW})
    result = {"in_session": True, "session_bounds": WINDOW, "ranked": {"group": [row]},
              "budget": {"today_0dte": [], "later": [row], "decision": "CANDIDATES"}}
    assert evidence.recheck(result, NOW)["budget"]["later"]
    changed = evidence.recheck(result, NOW + timedelta(seconds=301))
    assert not changed["ranked"]["group"] and not changed["budget"]["later"]
    assert changed["budget"]["decision"] == "WAIT"
    assert evidence.recheck(result, WINDOW[1])["budget"]["decision"] == "HISTORICAL"
    assert result["budget"]["decision"] == "CANDIDATES"


def test_failure_marker_does_not_report_authorization_as_cause():
    from scripts.build_daily_plan import no_data_reason

    private = {"enabled": True, "reason": "OWNER_AUTHORIZED_INTERNAL_USE"}
    assert no_data_reason(private) == "NO_USABLE_PLAN"
    assert no_data_reason(dict(private, account_stop="HTTP_429")) == "HTTP_429"
    assert no_data_reason(dict(private, fetch_status={"x": {"daily": "HTTP_403"}})) == "HTTP_403"
    assert no_data_reason(dict(private, fetch_status={"x": {"daily": "sensitive"}})) == "NO_USABLE_PLAN"
