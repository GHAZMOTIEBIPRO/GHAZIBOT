import unittest
from datetime import datetime, timedelta, timezone

from .model_compare import compare


def samples():
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [
        {
            "time": (
                start + timedelta(days=i)
            ).isoformat(),
            "label_end": (
                start + timedelta(days=i+1)
            ).isoformat(),
            "features": [float(i % 2)],
            "label": i % 2,
        }
        for i in range(250)
    ]


class MasterTests(unittest.TestCase):

    def test_empty(self):
        self.assertEqual(
            compare([])["status"],
            "INSUFFICIENT_DATA"
        )

    def test_duplicate(self):
        rows = samples()
        rows[1]["time"] = rows[0]["time"]

        with self.assertRaises(ValueError):
            compare(rows)

    def test_invalid_label(self):
        rows = samples()
        rows[0]["label"] = 9

        with self.assertRaises(ValueError):
            compare(rows)

    def test_nonfinite(self):
        rows = samples()
        rows[0]["features"] = [float("nan")]

        with self.assertRaises(ValueError):
            compare(rows)

    def test_research_models(self):
        result = compare(samples())

        self.assertFalse(result["trade_ready"])
        self.assertFalse(result["auto_trade"])
        self.assertEqual(result["train_samples"], 199)
        self.assertEqual(result["test_samples"], 50)

        for model in result["models"].values():
            if model["status"] == "RESEARCH_EVALUATED":
                self.assertGreaterEqual(
                    model["accuracy"], 0.5
                )


if __name__ == "__main__":
    unittest.main()
