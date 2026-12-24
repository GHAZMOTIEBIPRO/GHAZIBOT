import unittest

from datetime import (
    datetime, timedelta, timezone
)

from .historical_research import (
    make_features,
    fetch
)

from unittest.mock import patch


def sample_bars():

    start = datetime(
        2023, 1, 1, tzinfo=timezone.utc
    )

    return [
        {
            "symbol": "SPY",
            "timestamp": (
                start+timedelta(days=i)
            ).isoformat(),
            "open": 100+i*0.1,
            "close": 100+i*0.1+0.5,
            "high": 102+i*0.1,
            "low": 99+i*0.1,
            "volume": 10000
        }
        for i in range(400)
    ]


class HistoricalTests(unittest.TestCase):

    def test_features(self):

        rows = make_features(sample_bars())

        self.assertGreater(len(rows), 200)

        self.assertEqual(
            len(rows[0]["features"]), 7
        )

        self.assertTrue(all(
            r["label_end"] > r["time"]
            for r in rows
        ))

    def test_no_future_features(self):

        bars = sample_bars()

        first = make_features(bars)[0]

        bars[51]["close"] *= 1.1

        second = make_features(bars)[0]

        self.assertEqual(
            first["features"],
            second["features"]
        )

    @patch(
        "ghazi_omega_core.historical_research.request_page"
    )
    def test_wrong_symbol(self, request):

        request.return_value = {
            "symbol": "QQQ",
            "bars": []
        }

        with self.assertRaises(ValueError):
            fetch("SPY", "mock", "mock")


if __name__ == "__main__":
    unittest.main()
