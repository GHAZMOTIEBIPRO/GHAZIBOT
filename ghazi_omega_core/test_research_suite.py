import unittest

from datetime import (
    datetime, timedelta, timezone
)

from .research_suite import (
    run_suite, prepare_learning
)


def sample():
    from math import sin

    start = datetime(
        2025, 1, 1, tzinfo=timezone.utc
    )

    return {
        "authorized": True,
        "scope": "PRIVATE_RESEARCH",
        "dataset": "SYNTHETIC_ONLY",
        "bars": [
            {
                "symbol": "TEST",
                "timestamp": (
                    start+timedelta(days=i)
                ).isoformat(),
                "close": (
                    100+i*0.05+8*sin(i/8)
                )
            }
            for i in range(300)
        ],
        "learning": [
            {
                "time": (
                    start+timedelta(days=i)
                ).isoformat(),
                "label_end": (
                    start+timedelta(days=i+1)
                ).isoformat(),
                "features": [float(i%2)],
                "label": i%2
            }
            for i in range(250)
        ],
        "option": {
            "spot": 100,
            "strike": 100,
            "years": 1,
            "volatility": 0.2,
            "rate": 0.05,
            "type": "call"
        }
    }


class ResearchTests(unittest.TestCase):

    def test_authorization(self):
        self.assertEqual(
            run_suite({})["status"],
            "BLOCKED_UNAUTHORIZED"
        )

    def test_scope(self):
        self.assertEqual(
            run_suite({
                "authorized": True
            })["status"],
            "BLOCKED_SCOPE"
        )

    def test_label_chronology(self):
        rows = sample()["learning"]
        rows[0]["label_end"] = rows[0]["time"]

        with self.assertRaises(ValueError):
            prepare_learning(rows)

    def test_mixed_symbols(self):
        data = sample()
        data["bars"][0]["symbol"] = "OTHER"

        with self.assertRaises(ValueError):
            run_suite(data)

    def test_all_engines(self):
        try:
            import vectorbt
            import duckdb
            import river
            import optuna
            import shap
            import QuantLib

        except ImportError:
            self.skipTest(
                "Optional research dependencies missing"
            )

        result = run_suite(sample())

        self.assertFalse(result["trade_ready"])
        self.assertFalse(result["auto_trade"])

        self.assertEqual(
            result["duckdb"]["rows"], 300
        )

        self.assertEqual(
            result["vectorbt"]["status"],
            "RESEARCH_BACKTEST"
        )

        self.assertEqual(
            result["optuna"]["status"],
            "RESEARCH_OPTIMIZED"
        )

        self.assertEqual(
            result["river"]["status"],
            "RESEARCH_ONLINE_LEARNING"
        )

        self.assertEqual(
            result["shap"]["status"],
            "RESEARCH_EXPLAINED"
        )

        self.assertAlmostEqual(
            result["quantlib"]["value"],
            10.4506,
            places=3
        )


if __name__ == "__main__":
    unittest.main()
