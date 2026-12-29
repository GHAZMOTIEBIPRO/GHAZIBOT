from options_radar.alpaca_delayed_research import probe_feeds


class Client:
    def get(self, url, **kwargs):
        assert kwargs["allow_redirects"] is False
        self.feed = kwargs["params"]["feed"]
        self.status_code = 403 if self.feed in {"sip", "opra"} else 200
        self.content = b"{}"
        return self

    def json(self):
        q = {"t": "2026-02-12T16:00:00Z", "bp": 1, "ap": 2}
        return {"quotes": {"SPY": q, "QQQ": q}, "snapshots": {"SPY260212C00500000": {"latestQuote": q}}}


def test_distinct_feed_probes_and_no_data_leak():
    assert probe_feeds(api_key="a", secret="b", internal_use_allowed=False, session=None) == {
        "status": "DATA_USE_PERMISSION_REQUIRED"}
    result = probe_feeds(api_key="a", secret="b", internal_use_allowed=True, session=Client())
    assert result == {"iex": "QUOTE_RESPONSE_ONLY", "indicative": "QUOTE_RESPONSE_ONLY",
                      "sip": "ACCESS_DENIED", "opra": "ACCESS_DENIED"}
