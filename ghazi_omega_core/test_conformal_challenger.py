"""Synthetic tests: no live data, no investment-performance claim."""
import importlib.util
import unittest

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from .adaptive_v6 import conformal_challenger


class ConformalChallengerTests(unittest.TestCase):
    def fixture(self):
        n=400
        time=pd.date_range("2025-01-02",periods=n,freq="15min",tz="UTC")
        x=np.sin(np.arange(n)/5)
        frame=pd.DataFrame({"signal_time":time,"label_end":time+pd.Timedelta(minutes=5),
                            "feature":x,"label":(x>0).astype(int)})
        train=frame.iloc[:200].copy()
        cal=frame.iloc[200:300].copy()
        test=frame.iloc[300:].copy()
        model=LogisticRegression().fit(train[["feature"]],train.label)
        return model,train,cal,test

    def test_shadow_test_labels_only_score_sets(self):
        model,train,cal,test=self.fixture()
        r=conformal_challenger(model,train,cal,test,["feature"])
        if importlib.util.find_spec("mapie") is None:
            self.assertEqual(r["status"],"MAPIE_NOT_INSTALLED")
            return
        self.assertEqual(r["status"],"OOS_SETS_EVALUATED")
        self.assertFalse(r["exchangeability_verified"])
        self.assertFalse(r["trade_ready"])
        self.assertEqual(r["test_samples"],100)
        self.assertGreaterEqual(r["empirical_coverage"],0)
        self.assertLessEqual(r["empirical_coverage"],1)
        flipped=conformal_challenger(model,train,cal,test.assign(label=1-test.label),["feature"])
        for key in ("mean_set_size","singleton_fraction","empty_fraction","abstention_fraction"):
            self.assertEqual(r[key],flipped[key])

    def test_reject_leaking_or_too_small_calibration(self):
        model,train,cal,test=self.fixture()
        self.assertEqual(conformal_challenger(model,train,cal.iloc[:5],test,["feature"])["status"],
                         "INSUFFICIENT_CALIBRATION")
        self.assertEqual(conformal_challenger(model,train,cal,cal,["feature"])["status"],
                         "CHRONOLOGY_NOT_VERIFIED")
