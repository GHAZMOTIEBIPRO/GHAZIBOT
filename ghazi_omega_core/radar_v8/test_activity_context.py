"""Synthetic fixtures for causal underlying activity and contract context."""
import importlib.util
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from .activity_context import prior_slot_features, activity_context, NY
from . import master


def fixture(minutes=5):
    days=[]
    day=datetime(2026,12,7,tzinfo=NY)
    while len(days)<11:
        if day.weekday()<5:
            days.append(day)
        day+=timedelta(days=1)
    bars=[]
    calendar={}
    step=timedelta(minutes=minutes)
    for index, day in enumerate(days):
        opening=day.replace(hour=9,minute=30)
        closing=day.replace(hour=16,minute=0)
        calendar[day.date()]=(opening,closing)
        last=index==len(days)-1
        count=30 if last and minutes==5 else int((closing-opening)//step)
        if last and minutes==15:
            count=22
        for slot in range(count):
            unusual=last and slot>=14
            close=100+slot*.02+(slot%3)*.003*(1+index%3)
            width=(.08+.005*(index%4))*(6 if unusual else 1)
            volume=(1000+20*slot+index*13)*(12 if unusual else 1)
            bars.append({"timestamp":opening+slot*step,"open":close,"close":close,
                         "high":close+width,"low":close-width,"volume":float(volume)})
    return bars,calendar,bars[-1]["timestamp"]+step


class ActivityContextTests(unittest.TestCase):
    def test_future_bar_never_changes_past_features(self):
        bars,calendar,reference=fixture()
        features=prior_slot_features(bars,5,calendar,reference)
        future=dict(bars[-1],timestamp=reference,volume=1e9)
        self.assertEqual(features,prior_slot_features(bars+[future],5,calendar,reference))
        self.assertEqual(features[:-1],prior_slot_features(bars[:-1],5,calendar,reference))
        self.assertGreater(len(features),60)

    def test_anomaly_scores_query_and_reports_observed_prefix(self):
        bars,calendar,reference=fixture()
        result=activity_context(bars,5,calendar,reference)
        self.assertFalse(result["trade_ready"])
        if importlib.util.find_spec("pyod") is not None:
            anomaly=result["anomaly"]
            self.assertEqual(anomaly["status"],"FROZEN_FIT_SCORED")
            self.assertGreater(anomaly["score"],anomaly["training_threshold"])
            self.assertLess(datetime.fromisoformat(anomaly["training_through"]).astimezone(NY).date(),
                            bars[-1]["timestamp"].astimezone(NY).date())
            earlier=[r for r in bars if r["timestamp"]<reference-timedelta(minutes=30)]
            earlier_ref=earlier[-1]["timestamp"]+timedelta(minutes=5)
            frozen=activity_context(earlier,5,calendar,earlier_ref)
            self.assertEqual(frozen["anomaly"]["training_threshold"],anomaly["training_threshold"])
            self.assertIsNone(anomaly["probability"])
        else:
            self.assertEqual(result["anomaly"]["status"],"PYOD_NOT_INSTALLED")
        if importlib.util.find_spec("ruptures") is not None:
            regime=result["regime"]
            self.assertEqual(regime["status"],"OBSERVED_PREFIX_SEGMENTED")
            self.assertGreater(regime["change_points"],0)
            self.assertTrue(regime["historical_boundary_not_detection_timestamp"])
            self.assertIsNone(regime["direction_probability"])
        else:
            self.assertEqual(result["regime"]["status"],"RUPTURES_NOT_INSTALLED")

    def test_gap_and_staleness_do_not_generate_context(self):
        bars,calendar,reference=fixture()
        missing=bars[:-2]+bars[-1:]
        self.assertEqual(activity_context(missing,5,calendar,reference)["status"],
                         "LATEST_BAR_NOT_COMPARABLE")
        self.assertEqual(activity_context(bars,5,calendar,reference+timedelta(minutes=20))["status"],
                         "STALE_OR_INCOMPLETE_LATEST_BAR")
        # A small recent contiguous suffix does not get a false change point.
        result=activity_context(bars[:-3]+bars[-2:],5,calendar,reference)
        self.assertEqual(result["regime"]["status"],"INSUFFICIENT_CONTIGUOUS_PREFIX")

    def test_real_entry_path_attaches_context_without_modifying_direction(self):
        bars,calendar,reference=fixture()
        clock={"status":"VERIFIED","is_open":True,"timestamp":reference.isoformat()}
        with patch.object(master,"SYMBOLS",["SPY"]),patch.object(master,"now",return_value=reference), \
             patch.object(master,"trading_calendar",return_value=calendar), \
             patch.object(master,"completed_bars",side_effect=lambda c,s,m,*a: bars if m==5 else []):
            result=master.markets(object(),clock)["SPY"]["5"]
        self.assertEqual(result["activity_context"]["status"],"CONTEXT_ONLY")
        self.assertEqual(result["direction"],master.analyze(bars[-100:])["direction"])
        self.assertFalse(result["trade_ready"])
        self.assertTrue(result["activity_context"]["freshness_verified"])
        with patch.object(master,"SYMBOLS",["SPY"]), \
             patch.object(master,"now",return_value=reference+timedelta(minutes=20)):
            row={"SPY":{"5":result}}
            master.refresh_market_directions(row,clock)
        self.assertFalse(result["activity_context"]["freshness_verified"])

    def test_activity_report_does_not_require_direction_or_claim_trade(self):
        ref=datetime(2026,12,24,15,30,tzinfo=timezone.utc)
        clock={"status":"VERIFIED","is_open":True,"timestamp":ref.isoformat()}
        market={"SPY":{"consensus":"WAIT","5":{"status":"RESEARCH","direction":"WAIT",
                    "timestamp":(ref-timedelta(minutes=5)).isoformat(),"freshness_verified":True,
                    "activity_context":{"freshness_verified":True,"completed_through":ref.isoformat(),
                        "anomaly":{"status":"FROZEN_FIT_SCORED","above_training_threshold":True},
                        "regime":{"status":"OBSERVED_PREFIX_SEGMENTED","bars_since_boundary":4}}}}}
        with patch.object(master,"now",return_value=ref):
            audit=master.central_audit({"session":clock,"markets":market})
            self.assertEqual(audit["underlying_observations"],[])
            self.assertEqual(len(audit["underlying_activity_observations"]),1)
            self.assertFalse(audit["underlying_activity_observations"][0]["trade_ready"])
            market["SPY"]["5"]["activity_context"]["freshness_verified"]=False
            self.assertEqual(master.central_audit({"session":clock,"markets":market})["underlying_activity_observations"],[])

    def test_option_alignment_is_context_not_flow_or_prediction(self):
        ref=datetime(2026,12,24,15,30,tzinfo=timezone.utc)
        clock={"status":"VERIFIED","is_open":True,"timestamp":ref.isoformat()}
        direction={"consensus":"CALL_WATCH"}
        for m in (5,15):
            direction[str(m)]={"freshness_verified":True,"status":"RESEARCH","direction":"CALL_WATCH",
                "timestamp":(ref-timedelta(minutes=m)).isoformat()}
        call="SPY261224C00500000"
        put="SPY261224P00500000"
        chain={"status":"SNAPSHOTS_AVAILABLE","quotes":[{"contract":call,"quote_alert":True,
            "quote_time":(ref-timedelta(minutes=1)).isoformat()}],
            "delayed_volume_research":{"contract":put,"activity_candidate":True,"ratio":4.,
                "completed_through":(ref-timedelta(minutes=20)).isoformat(),"prior_sample_context":{"prior_sessions":3}}}
        report={"session":clock,"markets":{"SPY":direction},"options":{"SPY":chain}}
        with patch.object(master,"now",return_value=ref):
            audit=master.central_audit(report)
            quote=audit["indicative_option_observations"][0]["underlying_context"]
            delayed=audit["delayed_option_volume_observations"][0]["underlying_context"]
            self.assertEqual(quote["alignment"],"ALIGNED")
            self.assertEqual(delayed["alignment"],"OPPOSITE")
            self.assertFalse(delayed["causal_link_verified"])
            self.assertFalse(audit["trade_ready"])
            direction["5"]["timestamp"]=(ref-timedelta(minutes=30)).isoformat()
            self.assertEqual(master.central_audit(report)["indicative_option_observations"][0]
                             ["underlying_context"]["alignment"],"UNKNOWN")
        self.assertEqual(master.underlying_option_context("QQQ",call,"CALL_WATCH")["alignment"],"UNKNOWN")
