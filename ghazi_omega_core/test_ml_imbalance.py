"""Synthetic holdout checks for the private logistic research path."""
import math
import unittest
from datetime import datetime, timedelta, timezone

from .ml_engine import fit, sigmoid


class ImbalanceTests(unittest.TestCase):
    def rows(self):
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        return [
            {"time": (start + timedelta(days=i)).isoformat(),
             "label_end": (start + timedelta(days=i, hours=1)).isoformat(),
             "features": [0.0], "label": int(i % 20 == 0)}
            for i in range(250)
        ]

    def test_no_signal_restores_train_prior_after_balancing(self):
        result = fit(self.rows(), epochs=1)
        self.assertAlmostEqual(sigmoid(result["bias"]), .05)
        self.assertAlmostEqual(result["brier_score"], result["baseline_brier_score"])
        self.assertAlmostEqual(result["balanced_accuracy"], .5)
        self.assertFalse(result["calibrated"])
        self.assertFalse(result["trade_ready"])

    def test_purged_and_holdout_labels_never_set_class_weights(self):
        rows = self.rows()
        rows[199]["label_end"] = rows[200]["time"]
        rows[199]["label"] = 1
        for i, row in enumerate(rows):
            row["features"] = [i % 7]
        first = fit(rows, epochs=5)
        for row in rows[199:]:
            row["label"] = 0
        second = fit(rows, epochs=5)
        self.assertIsNone(second["balanced_accuracy"])
        for key in ("class_weights", "weights", "bias", "train_positive_rate"):
            self.assertEqual(first[key], second[key])
        self.assertAlmostEqual(first["train_positive_rate"], 10 / 199)
        for label, count in (("0", 189), ("1", 10)):
            self.assertAlmostEqual(first["class_weights"][label] * count, 199 / 2)
        self.assertTrue(math.isfinite(first["brier_score"]))

    def test_rare_separable_signal(self):
        rows = self.rows()
        for row in rows:
            row["features"] = [row["label"]]
        result = fit(rows)
        self.assertEqual(result["balanced_accuracy"], 1)
        self.assertLess(result["brier_score"], result["baseline_brier_score"])
