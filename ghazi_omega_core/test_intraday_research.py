import unittest
from datetime import datetime,timezone
from unittest.mock import patch
import numpy as np
import pandas as pd

from .intraday_research import (
    FEATURES,
    fetch_intraday,
    regular_session_frame,
    feature_engine,
    risk_metrics,
    score,
    walk_forward
)


def sample():

    days = pd.bdate_range(
        "2025-01-02",periods=25
    )

    index = pd.DatetimeIndex([
        pd.Timestamp(
            day.date(),
            tz="America/New_York"
        )+pd.Timedelta(
            hours=9,minutes=30+i*5
        )
        for day in days
        for i in range(78)
    ])

    x = np.arange(len(index))

    p = 100+np.sin(x/7)*2+x*0.001

    close = p + np.sin(x/3)*0.8

    return pd.DataFrame({
        "open": p,
        "close": close,
        "high": np.maximum(p, close)+0.2,
        "low": np.minimum(p, close)-0.2,
        "volume": 10000+(x%20)*1000
    },index=index)


class IntradayTests(unittest.TestCase):

    def test_frozen_history_end(self):
        anchor=datetime(2025,1,3,tzinfo=timezone.utc)
        def page(symbol,params,key,secret):
            self.assertEqual(params["end"],anchor.isoformat())
            return {"symbol":symbol,"bars":[{"t":"2025-01-02T15:00:00Z",
                "o":100,"h":102,"l":99,"c":101,"v":1000}]}
        op=pd.Timestamp("2025-01-02 09:30",tz="America/New_York")
        cl=pd.Timestamp("2025-01-02 16:00",tz="America/New_York")
        with patch("ghazi_omega_core.intraday_research.request_page",side_effect=page), \
             patch("ghazi_omega_core.intraday_research.trading_calendar",return_value={op.date():(op,cl)}):
            self.assertEqual(len(fetch_intraday("SPY","fake","fake","5Min",end=anchor)),1)
        with self.assertRaises(ValueError):
            fetch_intraday("SPY","fake","fake","5Min",end=datetime(2025,1,3))

    def test_short_session_and_missing_slots(self):
        op=pd.Timestamp("2025-11-28 09:30",tz="America/New_York")
        cl=pd.Timestamp("2025-11-28 13:00",tz="America/New_York")
        idx=pd.DatetimeIndex([op,op+pd.Timedelta(minutes=10),cl-pd.Timedelta(minutes=5),cl,cl+pd.Timedelta(minutes=5)])
        frame=pd.DataFrame({"close":100.},index=idx)
        result=regular_session_frame(frame,5,{op.date():(op,cl)},op,cl+pd.Timedelta(hours=3))
        self.assertEqual(list(result.index),list(idx[:3]))
        self.assertEqual(result.attrs["session_coverage"],{
            "policy":"PROVIDER_REGULAR_SESSION_V1","expected":42,"observed":3,"missing":39,"excluded":2})
        with self.assertRaises(ValueError):
            regular_session_frame(frame,5,{},op,cl)
        bad=frame.iloc[:1].set_axis(pd.DatetimeIndex([op+pd.Timedelta(minutes=1)]))
        with self.assertRaises(ValueError):
            regular_session_frame(bad,5,{op.date():(op,cl)},op,cl)

    def test_features(self):

        d = feature_engine(sample(),5)

        self.assertGreater(len(d),600)

        self.assertTrue(
            np.isfinite(
                d[FEATURES].to_numpy()
            ).all()
        )

    def test_no_future_features(self):

        frame = sample()

        a = feature_engine(frame,5)

        stamp = a.index[10]

        frame.loc[
            frame.index>stamp,"close"
        ] *= 1.1

        b = feature_engine(frame,5)

        np.testing.assert_allclose(
            a.loc[stamp,FEATURES].astype(float),
            b.loc[stamp,FEATURES].astype(float)
        )

    def test_label_timing(self):

        d = feature_engine(sample(),5)

        self.assertTrue(
            (d["label_end"]>
             d["signal_time"]).all()
        )

    def test_drawdown(self):

        r = risk_metrics([-0.1])

        self.assertAlmostEqual(
            r["max_drawdown"],0.1
        )

    def test_baseline(self):

        r = score(
            [0,1],[0.5,0.5],0.5
        )

        self.assertAlmostEqual(
            r["brier"],0.25
        )

    def test_insufficient_data(self):

        d = feature_engine(sample(),5)

        self.assertEqual(
            walk_forward(d.iloc[:10])["status"],
            "INSUFFICIENT_DATA"
        )

    def test_full_walk_forward(self):

        d = feature_engine(sample(),5)

        result = walk_forward(d,folds=3)

        self.assertEqual(
            result["status"],
            "WALK_FORWARD_COMPLETE"
        )

        self.assertFalse(
            result["trade_ready"]
        )


if __name__=="__main__":
    unittest.main()
