import unittest
import numpy as np
import pandas as pd
from .adaptive_v6 import triple_barrier, metrics, purge, walk_forward, simulate, FEATURES

class AdaptiveTests(unittest.TestCase):
    def fixture(self):
        idx=pd.date_range("2025-01-02 09:30",periods=30,freq="5min",tz="America/New_York")
        frame=pd.DataFrame(dict(open=100.,close=100.,high=102.,low=98.),index=idx)
        features=pd.DataFrame({k:.01 for k in FEATURES},index=idx[:5])
        return frame,features
    def test_ambiguous(self):
        f,x=self.fixture()
        for side in ("CALL","PUT"):
            d=triple_barrier(f,x,5,15,side)
            self.assertEqual(len(d),5)
            self.assertTrue((d.outcome=="STOP").all())
    def test_targets(self):
        for side in ("CALL","PUT"):
            f,x=self.fixture()
            f["low" if side=="CALL" else "high"]=99.9 if side=="CALL" else 100.1
            d=triple_barrier(f,x,5,15,side)
            self.assertTrue((d.label==1).all())
    def test_metrics(self):
        self.assertAlmostEqual(metrics([0]*90+[1]*10,[.1]*100,.1)["balanced_accuracy"],.5)
    def test_purge(self):
        f,x=self.fixture()
        d=triple_barrier(f,x,5,15)
        self.assertTrue((purge(d.iloc[:3],d.iloc[3:]).label_end<d.iloc[3].signal_time).all())
    def test_empty(self):
        self.assertEqual(walk_forward(pd.DataFrame())["status"],"INSUFFICIENT_DATA")
    def test_overlap(self):
        f,x=self.fixture()
        f["high"]=100.1
        f["low"]=99.9
        d=triple_barrier(f,x,5,15)
        self.assertTrue((d.outcome=="TIME").all())
        self.assertGreater(simulate(d,np.ones(len(d)),.5)["diagnostics"]["overlap"],0)
    def test_walk_forward(self):
        n=1800
        t=pd.date_range("2024-01-01",periods=n,freq="15min",tz="UTC")
        x=np.arange(n)
        d=pd.DataFrame({k:np.sin(x/9+i) for i,k in enumerate(FEATURES)})
        d["signal_time"]=t
        d["entry_time"]=t+pd.Timedelta(minutes=5)
        d["label_end"]=t+pd.Timedelta(minutes=10)
        d["label"]=(d[FEATURES[0]]>0).astype(int)
        d["net_return"]=np.where(d.label==1,.01,-.01)
        r=walk_forward(d,3)
        self.assertEqual(r["status"],"WALK_FORWARD_COMPLETE")
        self.assertFalse(r["trade_ready"])

    def test_v62_drift(self):
        from .adaptive_v6 import drift_audit
        self.assertEqual(drift_audit(np.zeros(100),np.zeros(100)),0)

    def test_v62_no_forced_trade(self):
        from .adaptive_v6 import select_threshold
        f,x=self.fixture()
        d=triple_barrier(f,x,5,15)
        self.assertIsNone(select_threshold(d,np.ones(len(d))))

    def test_v62_liquidity_causal(self):
        from .adaptive_v6 import liquidity_features
        idx=pd.date_range("2025-01-01 09:30",periods=30,freq="D")
        f=pd.DataFrame(dict(volume=np.arange(30)+100.,close=100.,high=101.,low=99.),index=idx)
        x=pd.DataFrame(index=idx)
        a=liquidity_features(f,x)
        f.loc[idx[-1],"volume"]=999999.
        b=liquidity_features(f,x)
        pd.testing.assert_frame_equal(a.iloc[:-1],b.iloc[:-1])
