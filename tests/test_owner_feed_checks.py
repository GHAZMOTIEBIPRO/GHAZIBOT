"""Synthetic samples only. No network or Telegram."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
import requests

from scripts import build_daily_plan as bdp

ENV = {"ALPACA_API_KEY": "fake", "ALPACA_SECRET_KEY": "fake",
       "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true"}
NOW = datetime(2026, 12, 28, 16, tzinfo=timezone.utc)


def sample(sym, stamp, bid=1, ask=2):
    return {sym + "261229C00500000": {"latestQuote": {"bp": bid, "ap": ask, "t": stamp}}}


def probe(get, private=None, env=ENV):
    return bdp.benchmark_options(private or {}, env, get=get, clock=lambda: NOW)


def test_no_request_without_rights_or_after_account_stop():
    def forbidden(*args, **kwargs):
        pytest.fail("no provider call allowed")

    assert probe(forbidden, env={**ENV, "ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "false"}) == {}
    assert probe(forbidden, env={**ENV, "ALPACA_SECRET_KEY": ""}) == {}
    assert probe(forbidden, {"account_stop": "HTTP_429"}) == {}


def test_separate_channels_no_prices_or_keys():
    def get(url, **kw):
        assert kw["params"]["feed"] == "indicative" and not kw["allow_redirects"]
        sym = url.split("/")[-1]
        stamp = "2026-12-28T15:59:10Z" if sym == "SPY" else "2026-12-24T18:00:00Z"
        return SimpleNamespace(status_code=200, json=lambda: {"snapshots": sample(sym, stamp)})

    checks = probe(get)
    assert checks == {"SPY": "RECENT_INDICATIVE", "QQQ": "HISTORICAL"}
    private = {"plans": {"SPY": {"available": True, "frames_available": ["5m", "15m"]},
                         "QQQ": {"available": True, "frames_available": ["5m"]}}}
    assert bdp.owner_feed_counts(private, checks) == {
        "benchmarks_with_both_frames": 1, "option_probes": 2, "recent_indicative": 1, "historical_only": 1}


def test_bad_data_is_not_a_source():
    def get(url, **kw):
        if url.endswith("SPY"):
            raise requests.Timeout()
        snaps = sample("SPY", NOW.isoformat()) | sample("QQQ", "2026-12-28T16:10:00Z")
        return SimpleNamespace(status_code=200, json=lambda: {"snapshots": snaps})

    assert probe(get) == {"SPY": "UNAVAILABLE", "QQQ": "UNAVAILABLE"}


@pytest.mark.parametrize("status", [401, 403, 429])
def test_account_stop(status):
    assert probe(lambda *a, **kw: SimpleNamespace(status_code=status)) == {"SPY": "UNAVAILABLE"}
