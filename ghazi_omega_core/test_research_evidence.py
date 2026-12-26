"""Independent synthetic checks for linked batch schema and uncertainty audit."""
import importlib.util
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from .intraday_research import validate_history_batch
from .adaptive_v6 import brier_uncertainty


class TestResearchEvidence(unittest.TestCase):
    def frame(self):
        return pd.DataFrame({"open": 100., "high": 102., "low": 98., "close": 101., "volume": 0.},
                            index=pd.date_range("2025-01-02", periods=3, freq="5min", tz="UTC"))

    def test_batch_validates_without_coercion(self):
        frame=self.frame()
        expected=("PANDERA_AND_NATIVE_VALIDATED" if importlib.util.find_spec("pandera")
                  else "NATIVE_CHECKS_ONLY_PANDERA_NOT_INSTALLED")
        self.assertEqual(validate_history_batch(frame),expected)
        for bad in (frame.assign(volume=-1.),frame.assign(close=np.nan),frame.assign(high=99.),
                    frame.drop(columns="low"),frame.assign(volume="0"),
                    pd.concat([frame, frame]),frame.tz_localize(None)):
            with self.assertRaises(ValueError):
                validate_history_batch(bad)

    def test_pandera_actually_called_when_available(self):
        if importlib.util.find_spec("pandera") is None:
            self.skipTest("Research wheel unavailable")
        import pandera.pandas as pa
        original=pa.DataFrameSchema.validate
        with patch.object(pa.DataFrameSchema,"validate",autospec=True,side_effect=original) as validate:
            self.assertEqual(validate_history_batch(self.frame()),"PANDERA_AND_NATIVE_VALIDATED")
            validate.assert_called_once()

    def test_insufficient_sessions_is_explicit(self):
        self.assertEqual(brier_uncertainty([])["status"],"INSUFFICIENT_SESSIONS")
        self.assertEqual(brier_uncertainty([pd.DataFrame({
            "session":[pd.Timestamp("2025-01-02").date()]*500,
            "train_gain":[.1]*500,"calibration_gain":[.2]*500})])["sessions"],1)

    def test_block_bootstrap_reports_both_predeclared_baselines(self):
        dates=pd.bdate_range("2025-01-02",periods=30).date
        data=pd.DataFrame({"session":np.repeat(dates,3),"train_gain":.1,"calibration_gain":-.1})
        result=brier_uncertainty([data])
        if importlib.util.find_spec("arch") is None:
            self.assertEqual(result["status"],"ARCH_NOT_INSTALLED")
            return
        self.assertEqual(result["status"],"BOOTSTRAP_COMPUTED")
        self.assertEqual(result["sessions"],30)
        self.assertEqual(result["observations"],90)
        positive=result["baseline_comparisons"]["training_prior"]
        negative=result["baseline_comparisons"]["calibration_prior"]
        self.assertGreater(positive["interval_low"],0)
        self.assertLess(negative["interval_high"],0)
        self.assertFalse(result["trade_ready"])
        self.assertEqual(result,brier_uncertainty([data]))
