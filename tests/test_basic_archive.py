from datetime import date, datetime, timezone

from options_radar.basic_archive import STEP, compare_closes, coverage, fifteen, history, massive_csv, parse_rows, window

DAY = date(2026, 12, 28)
NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
START = window(DAY)[0]


def sample(n):
    return {"t": (START + STEP * n).isoformat(), "o": 71, "h": 74, "l": 70, "c": 72, "v": 10}


class Fake:
    status_code = 200
    content = b"{}"
    page = None

    def __init__(self):
        self.calls = []

    def get(self, url, **kwargs):
        assert kwargs["allow_redirects"] is False
        params = kwargs["params"]
        self.calls.append((url, params))
        return self

    def json(self):
        sym = self.calls[-1][1]["symbols"]
        return {"bars": {sym: [sample(i) for i in range(78)]}, "next_page_token": self.page}


def test_archive():
    client = Fake()
    args = dict(now=NOW, key="testkey", secret="testsecret", authorized=True, client=client)
    result = coverage(DAY, **args)
    assert result["SPY"] == result["QQQ_0dte"] == [78, 26]
    assert result["execution_eligible"] is result["redistribution"] is False
    assert len(client.calls) == 4
    assert client.calls[0][1]["feed"] == "sip"
    assert client.calls[-1][1]["symbols"] == "QQQ261228P00071000"
    assert "testkey" not in str(result)
    client.page = "more"
    assert not history("SPY", DAY, **args)
    assert not history("SPY261229C00071000", DAY, **args)
    assert not history("SPY", DAY, **{**args, "authorized": False})
    assert not history("SPY", DAY, **{**args, "now": window(DAY)[1]})
    assert len(client.calls) == 5


def test_gaps_and_bad_bars():
    assert not fifteen(parse_rows([sample(0), sample(2), sample(3)], DAY))
    assert not parse_rows([sample(0), sample(0)], DAY)
    assert not parse_rows([dict(sample(0), c=99)], DAY)
    assert not parse_rows([dict(sample(0), c=float("nan"))], DAY)
    assert not parse_rows([sample(78)], DAY)
    csv_text = f"t,o,h,l,c,v\n{int(START.timestamp()*1000)},71,74,70,72,10"
    assert compare_closes(massive_csv(csv_text, DAY), parse_rows([sample(0)], DAY))["equal_closes"] == 1
    overnight = int((START - 12 * STEP * 12).timestamp() * 1000)
    assert len(massive_csv(csv_text + f"\n{overnight},71,74,70,72,10", DAY)) == 1


def test_short_equity_sessions():
    for day in (date(2026, 12, 24), date(2026, 11, 27), date(2028, 7, 3)):
        start, end = window(day)
        assert end - start == 42 * STEP
        assert not parse_rows([dict(sample(0), t=end.isoformat())], day)
