import unittest
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from . import adaptive_v6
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
            self.assertTrue(d.intrabar_order_ambiguous.all())
    def test_targets(self):
        for side in ("CALL","PUT"):
            f,x=self.fixture()
            f["low" if side=="CALL" else "high"]=99.9 if side=="CALL" else 100.1
            d=triple_barrier(f,x,5,15,side)
            self.assertTrue((d.label==1).all())
    def test_metrics(self):
        self.assertAlmostEqual(metrics([0]*90+[1]*10,[.1]*100,.1)["balanced_accuracy"],.5)
    def test_post_risk_alert_quality(self):
        t=pd.date_range("2025-01-02 14:30",periods=5,freq="5min",tz="UTC")
        d=pd.DataFrame(dict(signal_time=t, entry_time=t+pd.Timedelta(minutes=5),
                           label_end=t+pd.Timedelta(minutes=15),
                           label=[1,1,0,0,1], net_return=[.01,.01,-.6,-.01,.01]))
        audit=adaptive_v6.post_risk_diagnostics
        run=simulate(d,np.ones(len(d)),.5)
        self.assertEqual(run["diagnostics"]["overlap"],1)
        self.assertEqual(run["diagnostics"]["risk_halted"],2)
        result=audit(d,run,.5)
        self.assertEqual(result["true_positives"],1)
        self.assertEqual(result["false_positives"],1)
        self.assertEqual(result["false_negatives"],2)
        self.assertEqual(result["true_negatives"],1)
        self.assertEqual(result["precision"],.5)
        self.assertEqual(result["recall"],1/3)
        self.assertEqual(result["false_positive_rate"],.5)
        self.assertEqual(result["false_discovery_rate"],.5)
        self.assertFalse(result["trade_ready"])
        self.assertEqual(audit(d,{},None)["status"],"ABSTAINED_NO_VALID_THRESHOLD")
        with self.assertRaises(ValueError):
            audit(d.iloc[1:],run,.5)
        no_signals=audit(d,simulate(d,np.zeros(len(d)),.5),.5)
        self.assertIsNone(no_signals["precision"])
        self.assertIsNone(no_signals["false_discovery_rate"])
        self.assertEqual(no_signals["recall"],0)
        self.assertEqual(no_signals["status"],"NO_ACCEPTED_SIGNALS")
        json.dumps(result,allow_nan=False)

    def test_walk_forward_post_risk_is_retrospective(self):
        from sklearn.linear_model import LogisticRegression
        n=1000
        t=pd.date_range("2025-01-02 14:30",periods=n,freq="5min",tz="UTC")
        x=np.arange(n)%5==0
        d=pd.DataFrame({k:x.astype(float) for k in FEATURES})
        d["signal_time"]=t
        d["entry_time"]=t+pd.Timedelta(minutes=5)
        d["label_end"]=t+pd.Timedelta(minutes=10)
        d["label"]=x.astype(int)
        d["net_return"]=np.where(x,.01,-.01)
        with patch.object(adaptive_v6,"build_models",return_value={"test":LogisticRegression()}), \
             patch.object(adaptive_v6,"select_threshold",return_value=.5), \
             patch.object(adaptive_v6,"drift_audit",return_value=0):
            report=walk_forward(d,1)
            d.loc[500:,"label"]=1-d.loc[500:,"label"]
            inverted=walk_forward(d,1)
        original=report["folds"][0]
        changed=inverted["folds"][0]
        self.assertEqual(original["strategy"],changed["strategy"])
        self.assertEqual(original["post_risk_diagnostics"]["true_positives"],100)
        self.assertEqual(changed["post_risk_diagnostics"]["false_positives"],100)
        self.assertEqual(changed["post_risk_diagnostics"]["false_discovery_rate"],1)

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
        self.assertEqual(r["aggregate_simulation_metrics"]["trades"],r["total_simulated_trades"])
        self.assertEqual(r["risk_policy"],"CARRY_ACROSS_OUT_OF_SAMPLE_FOLDS")
        self.assertEqual(r["brier_uncertainty"]["status"],"INSUFFICIENT_SESSIONS")
        expected="OOS_SETS_EVALUATED" if importlib.util.find_spec("mapie") else "MAPIE_NOT_INSTALLED"
        self.assertTrue(all(f["conformal_challenger"]["status"]==expected for f in r["folds"]),
                        [f["conformal_challenger"] for f in r["folds"]])

    def test_risk_halt_and_overlap_survive_fold_boundary(self):
        t=pd.Timestamp("2025-01-02 15:00",tz="UTC")
        state={}
        loss=pd.DataFrame({"entry_time":[t],"label_end":[t+pd.Timedelta(minutes=30)],"net_return":[-.6]})
        first=simulate(loss,[1.0],.5,risk_state=state)
        self.assertTrue(first["carried_risk_halt"])
        later=pd.DataFrame({"entry_time":[t+pd.Timedelta(hours=1)],"label_end":[t+pd.Timedelta(hours=2)],"net_return":[.2]})
        second=simulate(later,[1.0],.5,risk_state=state)
        self.assertEqual(second["metrics"]["trades"],0)
        self.assertEqual(second["diagnostics"]["risk_halted"],1)
        independent={}
        win=loss.assign(net_return=.1)
        simulate(win,[1.0],.5,risk_state=independent)
        overlapping=later.assign(entry_time=t+pd.Timedelta(minutes=5))
        self.assertEqual(simulate(overlapping,[1.0],.5,risk_state=independent)["diagnostics"]["overlap"],1)
        with self.assertRaises(ValueError):
            simulate(later,[float("nan")],.5)

    def test_checkpoint_reuses_frozen_window_without_replacing_completed_path(self):
        anchor="2025-01-03T00:00:00+00:00"
        old_path={"status":"WALK_FORWARD_COMPLETE","total_simulated_trades":1,"sentinel":"retained"}
        for anchored in (True,False):
            with self.subTest(anchored=anchored), TemporaryDirectory() as tmp:
                dest=Path(tmp)/"master_v62.json"
                old={"project":"GHAZI OMEGA V6.3","history_days":90,"source":"ALPACA_IEX",
                     "dataset":"REAL_HISTORICAL_UNDERLYING","requested":12,
                     "results":{"SPY_5M":{"strategies":{"CALL_15M":dict(old_path)}}}}
                if anchored:
                    old["history_end"]=anchor
                dest.write_text(json.dumps(old))
                def research(*args):
                    return {"status":"WALK_FORWARD_COMPLETE","total_simulated_trades":0}
                with patch("sys.argv",["adaptive_v6","--output",tmp,"--resume","--days","90","--symbols","SPY"]), \
                        patch.dict("os.environ",{"ALPACA_INTERNAL_DATA_USE_AUTHORIZED":"true","DATA_TERMS_CONFIRMED":"alpaca"}), \
                        patch.object(adaptive_v6,"credentials",return_value=("fake","fake")), \
                        patch.object(adaptive_v6,"fetch_intraday",return_value=self.fixture()[0]) as fetch, \
                        patch.object(adaptive_v6,"liquidity_features",return_value=self.fixture()[1]), \
                        patch.object(adaptive_v6,"feature_engine",return_value=self.fixture()[1]), \
                        patch.object(adaptive_v6,"triple_barrier",return_value=self.fixture()[1]), \
                        patch.object(adaptive_v6,"walk_forward",side_effect=research):
                    self.assertEqual(adaptive_v6.main(),0)
                final=json.loads(dest.read_text())
                self.assertEqual(final["completed"],12)
                self.assertEqual(final["results"]["SPY_5M"]["strategies"]["CALL_15M"],old_path)
                self.assertEqual(final["mixed_fetch_dates_possible"],not anchored)
                self.assertTrue(final["mixed_threshold_policies"])
                if anchored:
                    self.assertEqual(final["history_end"],anchor)
                self.assertTrue(all(call.kwargs["end"].isoformat()==final["history_end"]
                                    for call in fetch.call_args_list))
                self.assertEqual(final["results"]["SPY_15M"]["strategies"]["PUT_60M"]["history_end"],
                                 final["history_end"])

    def test_v62_drift(self):
        from .adaptive_v6 import drift_audit
        self.assertEqual(drift_audit(np.zeros(100),np.zeros(100)),0)

    def test_v62_no_forced_trade(self):
        from .adaptive_v6 import select_threshold
        f,x=self.fixture()
        d=triple_barrier(f,x,5,15)
        diagnostics={}
        self.assertIsNone(select_threshold(d,np.ones(len(d)),diagnostics=diagnostics))
        self.assertEqual(diagnostics["status"],"NO_VALIDATION_THRESHOLD")
        self.assertEqual(sum(diagnostics["trial_counts"].values()),9)
        self.assertEqual(diagnostics["trial_counts"]["too_few_trades"],9)

    def test_adaptive_thresholds_rare_probabilities(self):
        # Synthetic known validation behavior: separated low probabilities,
        # sufficient independent observations with a real positive net return.
        n=60
        t=pd.date_range("2025-01-01 15:00",periods=n,freq="12h",tz="UTC")
        p=np.linspace(.01,.20,n)
        d=pd.DataFrame({"signal_time":t,"entry_time":t+pd.Timedelta(minutes=5),
                        "label_end":t+pd.Timedelta(minutes=10),
                        "net_return":np.where(p>.12,.004,-.004)})
        from .adaptive_v6 import select_threshold,LEGACY_POLICY,THRESHOLD_POLICY
        self.assertIsNone(select_threshold(d,p,policy=LEGACY_POLICY))
        detail={}
        threshold=select_threshold(d,p,diagnostics=detail,policy=THRESHOLD_POLICY)
        self.assertIsNotNone(threshold)
        self.assertLess(threshold,.35)
        self.assertGreaterEqual(simulate(d,p,threshold)["metrics"]["trades"],10)
        self.assertGreater(detail["trial_counts"]["eligible"],0)
        self.assertGreater(detail["candidate_count"],9)
        # Identical scores and zero qualifying net returns cannot be forced.
        self.assertIsNone(select_threshold(d.assign(net_return=-.004),p))
        self.assertIsNone(select_threshold(d,np.full(n,.15)))
        # Multiple intraday observations on one date do not meet diversity gate.
        single=pd.date_range("2025-01-01 00:00",periods=n,freq="15min",tz="UTC")
        concentrated=d.assign(entry_time=single,label_end=single+pd.Timedelta(minutes=5))
        self.assertIsNone(select_threshold(concentrated,p))
        with self.assertRaises(ValueError):
            select_threshold(d,np.full(n,float("nan")))

    def test_v62_liquidity_causal(self):
        from .adaptive_v6 import liquidity_features
        idx=pd.date_range("2025-01-01 09:30",periods=30,freq="D")
        f=pd.DataFrame(dict(volume=np.arange(30)+100.,close=100.,high=101.,low=99.),index=idx)
        x=pd.DataFrame(index=idx)
        a=liquidity_features(f,x)
        f.loc[idx[-1],"volume"]=999999.
        b=liquidity_features(f,x)
        pd.testing.assert_frame_equal(a.iloc[:-1],b.iloc[:-1])
