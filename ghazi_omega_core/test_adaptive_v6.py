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
