"""Offline regression tests for retrospective scoring only."""
import json
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from . import adaptive_v6 as engine


class OOSDiagnosticsTests(unittest.TestCase):
    def test_rare_event_ranking_and_threshold_are_distinct(self):
        result = engine.oos_diagnostics([0]*19+[1], [.01]*19+[.8], .1, .05, .9, fallback=False)
        self.assertAlmostEqual(result["average_precision_gain_over_prevalence"], .95)
        self.assertTrue(result["beats_both_priors_and_ranking"])
        crossings = result["pre_risk_threshold_crossings"]
        self.assertEqual(crossings["count"], 0)
        self.assertIsNone(crossings["precision"])
        self.assertEqual(crossings["recall"], 0)
        self.assertFalse(result["trade_ready"])

    def test_ranking_lift_alone_is_insufficient(self):
        result = engine.oos_diagnostics([0]*9+[1], [.7]*9+[.8], .95, .1, .75, fallback=False)
        gains = result["brier_gain_over_priors"]
        self.assertGreater(gains["training"], 0)
        self.assertLess(gains["calibration"], 0)
        self.assertFalse(result["beats_both_priors_and_ranking"])
        self.assertEqual(result["pre_risk_threshold_crossings"]["precision"], 1)

    def test_single_class_is_unscorable_for_ranking(self):
        result = engine.oos_diagnostics([0]*10, [.05]*10, .2, .1, .04, fallback=False)
        self.assertIsNone(result["average_precision_gain_over_prevalence"])
        self.assertIsNone(result["beats_both_priors_and_ranking"])
        self.assertIsNone(result["pre_risk_threshold_crossings"]["recall"])
        json.dumps(result, allow_nan=False)

    def test_invalid_label_windows_are_rejected_before_training(self):
        time = pd.date_range("2025-01-02", periods=800, freq="5min", tz="UTC")
        frame = pd.DataFrame(dict(signal_time=time, entry_time=time + pd.Timedelta(minutes=1),
                                  label_end=time + pd.Timedelta(minutes=5),
                                  label=np.arange(800) % 2))
        for field, value in (("signal_time", time[398]), ("label_end", time[398]),
                             ("entry_time", time[400]), ("label_end", pd.NaT),
                             ("signal_time", pd.NaT)):
            broken = frame.copy()
            broken.loc[399, field] = value
            with self.subTest(field=field, value=value), patch.object(
                    engine, "build_models", return_value={}) as models:
                with self.assertRaisesRegex(ValueError, "chronology"):
                    engine.walk_forward(broken, folds=1)
                models.assert_not_called()
        naive = frame.assign(signal_time=time.tz_localize(None))
        with self.assertRaisesRegex(ValueError, "chronology"):
            engine.walk_forward(naive)

    def test_walk_forward_prior_fallback_remains_inactive(self):
        time = pd.date_range("2025-01-02", periods=800, freq="5min", tz="UTC")
        frame = pd.DataFrame({key: np.zeros(800) for key in engine.FEATURES})
        frame["signal_time"] = time
        frame["label_end"] = time + pd.Timedelta(minutes=5)
        frame["label"] = np.arange(800) % 2
        with patch.object(engine, "build_models", return_value={}), \
             patch.object(engine, "drift_audit", return_value=0):
            result = engine.walk_forward(frame, folds=1)
        fold = result["folds"][0]
        audit = fold["oos_diagnostics"]
        self.assertEqual(audit["prediction_source"], "TRAIN_PRIOR")
        self.assertIsNone(audit["beats_both_priors_and_ranking"])
        self.assertIsNone(audit["pre_risk_threshold_crossings"])
        self.assertIsNone(fold["threshold"])
        self.assertEqual(result["total_simulated_trades"], 0)
        self.assertEqual(audit["positives"], 200)
        json.dumps(result, allow_nan=False)
