"""The historical-options probe: no request without the owner's attestation, a refusal stops everything,
and no price or contract symbol reaches the log."""
from scripts import probe_alpaca_option_history as probe


class Resp:
    def __init__(self, status, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text

    def json(self):
        if self._body is None:
            raise ValueError
        return self._body


class Session:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, dict(params or {})))
        if url == probe.DOCS:
            return Resp(200, text="<p>Historical option data is available since February 2024.</p><p>Hi.</p>")
        return self.answers.pop(0)


ENV = {"ALPACA_INTERNAL_DATA_USE_AUTHORIZED": "true", "ALPACA_API_KEY": "k", "ALPACA_SECRET_KEY": "s"}
BARS = {"bars": {probe.CONTRACT_2024: [{"t": "2024-03-01T05:00:00Z", "o": 1.23, "c": 4.56, "v": 7},
                                        {"t": "2024-03-15T04:00:00Z", "o": 2.0, "c": 3.0, "v": 9}]},
        "next_page_token": None}


def test_no_alpaca_request_without_attestation():
    s = Session([])
    out = probe.run({"ALPACA_API_KEY": "k", "ALPACA_SECRET_KEY": "s"}, s)
    assert [u for u, _ in s.calls] == [probe.DOCS] and "SKIPPED" in out[-1]
    assert any("February 2024" in x for x in out)


def test_a_refusal_stops_every_later_request_and_is_not_retried():
    s = Session([Resp(200, BARS), Resp(403, {"message": "forbidden"})])
    out = probe.run(ENV, s)
    assert len(s.calls) == 3 and out[-1] == "alpaca: STOPPED_ON_403 at bars_minute; later steps not requested"


def test_the_log_carries_no_price_and_no_symbol():
    s = Session([Resp(200, BARS), Resp(200, BARS), Resp(404, None), Resp(404, None), Resp(200, {"bars": {}}),
                 Resp(403, None)])
    out = "\n".join(probe.run(ENV, s))
    assert "items=2" in out and "dates=2024-03-01..2024-03-15" in out and "fields=['c', 'o', 't', 'v']" in out
    assert "trades: HTTP 404" in out and "bars_2023: HTTP 200 items=0" in out and "STOPPED_ON_403 at bars_opra" in out
    for secret in ("1.23", "4.56", probe.CONTRACT_2024, probe.CONTRACT_2023, "SPY"):
        assert secret not in out
    assert s.calls[-1][1].get("feed") == "opra"  # the subscription-gated feed is asked last
