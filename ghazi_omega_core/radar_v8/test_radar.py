import unittest
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import master
# Default pytest discovery also executes the unified CLI's built-in smoke tests.
from .master import Tests as MasterSmokeTests  # noqa: F401
from .market import analyze
from .options import monitor
from .explosion import scan
from .engine import run

class RadarTests(unittest.TestCase):

    def test_project_inventory_uses_repository_evidence(self):
        from .omega_expansion import project_inventory
        rows=project_inventory()
        by_name={row["name"].casefold():row for row in rows}
        self.assertEqual(len(by_name),len(rows))
        for name in ("river","optuna","lightgbm","xgboost","vectorbt","duckdb","shap","quantlib","pandera","arch","pyod","ruptures","mapie"):
            self.assertEqual(by_name[name]["status"],"PRIVATE_RESEARCH_CI_VERIFIED")
            self.assertFalse(by_name[name]["production_verified"])
            self.assertFalse(by_name[name]["device_install_verified"])
            self.assertEqual(by_name[name]["verified_commit"],"8d09c0c3d153ae74a63861421e683cdd2592c3e9")
            self.assertEqual(by_name[name]["workflow_run"],51918759150)
            self.assertEqual(by_name[name]["tests_passed"],113)
        for name in ("tsfresh","statsforecast","databento python","rapidfuzz"):
            self.assertEqual(by_name[name]["status"],"SOURCE_SAMPLE_REVIEWED_NOT_INSTALLED")
            self.assertFalse(by_name[name]["production_verified"])
        self.assertEqual(by_name["microsoft qlib"]["status"],"LICENSE_AND_COMPATIBILITY_REVIEW")
        proofless={"research_ci_evidence":{"scope":"PRIVATE_RESEARCH_CI_ONLY_NOT_PRODUCTION",
            "engines":["lightgbm"]},"models":{"lightgbm":"implemented"}}
        with patch("pathlib.Path.read_text",return_value=json.dumps(proofless)):
            self.assertNotIn("PRIVATE_RESEARCH_CI_VERIFIED",{r["status"] for r in project_inventory()})
        with patch("pathlib.Path.read_text",side_effect=OSError("not present")):
            self.assertTrue(all(row["status"]=="LICENSE_AND_COMPATIBILITY_REVIEW"
                                for row in project_inventory()))

    def test_market_missing(self):
        self.assertEqual(
            analyze([])["status"],
            "INSUFFICIENT_DATA"
        )

    def test_market_up(self):
        bars=[
            dict(close=100+i,high=100.5+i,
                 low=99.5+i,volume=1000)
            for i in range(60)
        ]
        self.assertEqual(
            analyze(bars)["direction"],
            "CALL_WATCH"
        )

    def test_market_down(self):
        bars=[
            dict(close=200-i,high=200.5-i,
                 low=199.5-i,volume=1000)
            for i in range(60)
        ]
        self.assertEqual(
            analyze(bars)["direction"],
            "PUT_WATCH"
        )

    def test_options_activity(self):
        q=dict(bid=1,ask=1.05,volume=500,
               baseline_volume=100,open_interest=100)
        self.assertTrue(monitor(q)["watch"])

    def test_options_bad_spread(self):
        q=dict(bid=1,ask=3,volume=500,
               baseline_volume=100,open_interest=100)
        self.assertFalse(monitor(q)["watch"])

    def test_options_missing(self):
        self.assertEqual(
            monitor({})["status"],"MISSING_DATA"
        )

    def test_stock_limit(self):
        self.assertEqual(
            scan(dict(price=20,relative_volume=5,
                      momentum_pct=10))["status"],
            "EXCLUDED"
        )

    def test_stock_explosion(self):
        s=dict(price=5,relative_volume=8,
               momentum_pct=10,breakout=True,
               verified_catalyst=True,
               float_shares=10000000,
               dilution_risk=False,halted=False)
        self.assertTrue(scan(s)["watch"])

    def test_stock_halted(self):
        s=dict(price=5,relative_volume=8,
               momentum_pct=10,breakout=True,
               verified_catalyst=True,halted=True)
        self.assertFalse(scan(s)["watch"])

    def test_missing_risk(self):
        s=dict(price=5,relative_volume=8,
               momentum_pct=10,breakout=True,
               verified_catalyst=True)
        self.assertFalse(scan(s)["watch"])

    def test_no_auto_trade(self):
        self.assertFalse(run({})["auto_trade"])



class MasterRuntimeRegressionTests(unittest.TestCase):
    """Synthetic provider responses only: no API keys, live requests or orders."""

    def setUp(self):
        self.ref=datetime(2026,12,23,15,2,tzinfo=timezone.utc)
        self.opening=self.ref.replace(hour=14,minute=30)
        self.calendar={}
        for d in (0,1,2,5,6,7):
            opening=self.opening-timedelta(days=d)
            self.calendar[opening.astimezone(master.NY).date()]=(
                opening,opening+timedelta(hours=6,minutes=30))
        self.clock={"status":"VERIFIED","is_open":True,"timestamp":self.ref.isoformat()}

    @staticmethod
    def bar(stamp,volume=100,price=10):
        return {"t":stamp.isoformat(),"o":price,"h":price+1,"l":price-1,"c":price,"v":volume}

    def test_current_window_and_only_completed_candles(self):
        class Provider:
            def get(inner,host,path,params):
                self.assertEqual(path,"/v2/stocks/SPY/bars")
                self.assertEqual(params["end"],self.ref.isoformat())
                self.assertEqual(params["feed"],"iex")
                return {"symbol":"SPY","bars":[
                    self.bar(self.opening+timedelta(minutes=25)),
                    self.bar(self.opening+timedelta(minutes=30)),
                ]}
        bars=master.completed_bars(Provider(),"SPY",5,self.calendar,self.ref)
        self.assertEqual(len(bars),1)
        self.assertEqual(bars[0]["timestamp"],self.opening+timedelta(minutes=25))

    def test_early_close_and_calendar(self):
        class CalendarProvider:
            def get(inner,host,path,params):
                self.assertEqual(path,"/v2/calendar")
                return [{"date":"2026-12-23","open":"09:30","close":"10:00"}]
        calendar=master.trading_calendar(CalendarProvider(),self.ref)
        class Provider:
            def get(inner,host,path,params):
                return {"symbol":"SPY","bars":[
                    self.bar(self.opening+timedelta(minutes=25)),
                    self.bar(self.opening+timedelta(minutes=30)),
                ]}
        bars=master.completed_bars(Provider(),"SPY",5,calendar,self.ref+timedelta(minutes=10))
        self.assertEqual(len(bars),1)

    def test_repeated_page_rejected(self):
        class Provider:
            def get(inner,*args):
                return {"symbol":"SPY","bars":[],"next_page_token":"repeat"}
        with self.assertRaisesRegex(ValueError,"Repeated"):
            master.completed_bars(Provider(),"SPY",5,self.calendar,self.ref)

    def test_duplicate_and_wrong_symbol_rejected(self):
        class Provider:
            def get(inner,*args):
                return {"symbol":"SPY","bars":[self.bar(self.opening),self.bar(self.opening)]}
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            master.completed_bars(Provider(),"SPY",5,self.calendar,self.ref)
        class Wrong:
            def get(inner,*args):
                return {"symbol":"QQQ","bars":[]}
        with self.assertRaisesRegex(ValueError,"identity"):
            master.completed_bars(Wrong(),"SPY",5,self.calendar,self.ref)

    def test_delayed_options_cutoff(self):
        contract="SPY261223C00600000"
        class Provider:
            def get(inner,host,path,params):
                self.assertEqual(path,"/v1beta1/options/bars")
                self.assertEqual(params["end"],(self.ref-timedelta(minutes=15)).isoformat())
                return {"bars":{contract:[self.bar(self.opening+timedelta(minutes=10)),
                                          self.bar(self.opening+timedelta(minutes=15))]}}
        bars=master.completed_bars(Provider(),contract,5,self.calendar,self.ref,option=True)
        self.assertEqual(len(bars),1)
        self.assertEqual(bars[0]["timestamp"],self.opening+timedelta(minutes=10))

    def test_dated_oi_and_standard_contract_identity(self):
        symbol="SPY261228C00600000"
        metadata={"symbol":symbol,"underlying_symbol":"SPY","root_symbol":"SPY",
                  "expiration_date":"2026-12-28","strike_price":"600","type":"call",
                  "status":"active","tradable":True,"size":"100","multiplier":"100",
                  "deliverables":[{"type":"equity","symbol":"SPY","amount":"100","allocation_percentage":"100"}],
                  "open_interest":"50","open_interest_date":"2026-12-22"}
        class Provider:
            def get(inner,host,path):
                self.assertEqual(host,master.BROKER)
                self.assertEqual(path,"/v2/options/contracts/"+symbol)
                return metadata
        context=master.dated_option_context(Provider(),"SPY",symbol,self.calendar,self.ref)
        self.assertTrue(context["contract_identity_verified"])
        self.assertTrue(context["open_interest_verified"])
        self.assertEqual(context["open_interest"],50)
        self.assertFalse(context["open_interest_is_realtime"])
        metadata["open_interest_date"]="2026-12-23"
        context=master.dated_option_context(Provider(),"SPY",symbol,self.calendar,self.ref)
        self.assertTrue(context["contract_identity_verified"])
        self.assertFalse(context["open_interest_verified"])
        metadata["deliverables"][0]["amount"]="150"
        self.assertFalse(master.dated_option_context(Provider(),"SPY",symbol,self.calendar,self.ref)["contract_identity_verified"])

    def test_delayed_volume_ratio_and_oi_are_separate_research_evidence(self):
        symbol="SPY261228C00600000"
        volume={"ratio":4,"observed_volume":200,"baseline_median":50}
        oi={"contract_identity_verified":True,"open_interest_verified":True,"open_interest":100}
        with patch.object(master,"completed_bars",return_value=[]), \
                patch.object(master,"same_clock_volume",return_value=volume), \
                patch.object(master,"dated_option_context",return_value=oi):
            result=master.delayed_option_activity(object(),"SPY",symbol,self.calendar,self.ref)
            self.assertTrue(result["activity_candidate"])
            self.assertEqual(result["delayed_volume_to_dated_oi"],2)
            self.assertFalse(result["execution_eligible"])
        with patch.object(master,"completed_bars",return_value=[]), \
                patch.object(master,"same_clock_volume",return_value=volume), \
                patch.object(master,"dated_option_context",return_value={"contract_identity_verified":False,"open_interest_verified":False}):
            result=master.delayed_option_activity(object(),"SPY",symbol,self.calendar,self.ref)
            self.assertFalse(result["activity_candidate"])
            self.assertIsNone(result["delayed_volume_to_dated_oi"])

    def test_same_clock_volume_requires_complete_matching_slots(self):
        bars=[]
        today=self.ref.astimezone(master.NY).date()
        for day,(opening,_) in self.calendar.items():
            for i in range(6):
                bars.append({"timestamp":opening+i*timedelta(minutes=5),
                             "volume":400 if day==today else 100})
        profile=master.same_clock_volume(bars,self.calendar,self.ref)
        self.assertEqual(profile["ratio"],4)
        self.assertEqual(profile["sample_sessions"],5)
        self.assertEqual(profile["expected_slots"],6)
        self.assertTrue(profile["prior_sample_context"]["exceeds_all_prior_sessions"])
        self.assertEqual(profile["prior_sample_context"]["prior_sessions_at_or_above_observed"],0)
        self.assertFalse(profile["prior_sample_context"]["statistical_significance_verified"])
        self.assertIsNone(master.same_clock_volume(bars[1:],self.calendar,self.ref)["ratio"])

    def test_expired_clock_and_market_data_fail_closed(self):
        def row(minutes):
            return {"status":"RESEARCH","direction":"CALL_WATCH","freshness_verified":True,
                    "timestamp":(self.ref-timedelta(minutes=minutes+1)).isoformat()}
        report={"session":self.clock,"markets":{"SPY":{"consensus":"CALL_WATCH","5":row(5),"15":row(15)}}}
        with patch.object(master,"now",return_value=self.ref):
            self.assertEqual(len(master.central_audit(report)["underlying_observations"]),1)
        with patch.object(master,"now",return_value=self.ref+timedelta(minutes=10)):
            self.assertEqual(master.central_audit(report)["underlying_observations"],[])
            master.refresh_market_directions(report["markets"],report["session"])
            self.assertEqual(report["markets"]["SPY"]["consensus"],"WAIT")
        self.assertIsNone(master.age_minutes("2026-12-23T15:00:00",self.ref))

    def test_stock_retry_accounting_and_under_20_count(self):
        valid={"latestTrade":{"p":10,"t":self.ref.isoformat()},
               "dailyBar":{"v":10000},"prevDailyBar":{"v":100,"c":9,"h":9.5}}
        class Provider:
            calls=0
            def get(inner,*args):
                inner.calls+=1
                if inner.calls==1:
                    return {"A":valid,"B":{"latestTrade":{"p":12}},"C":None}
                return {"D":{"latestTrade":{"p":25}}}
        with patch.object(master,"universe",return_value=list("ABCDE")),patch.object(master.time,"sleep"):
            result=master.cheap_stocks(Provider(),{"is_open":False})
        self.assertEqual(result["universe"],5)
        self.assertEqual(result["scanned"],3)
        self.assertEqual(result["under_20"],2)
        self.assertEqual(result["screened_under_20"],1)
        self.assertEqual(result["invalid_price_symbols"],1)
        self.assertEqual(result["missing_symbols"],1)
        self.assertEqual(result["failed_symbols"],0)
        self.assertNotIn("VOLUME_SURGE",result["candidates"][0]["reasons"])
        self.assertFalse(result["candidates"][0]["watch"])

    def observation(self, *, group="underlying_observations",direction="CALL_WATCH",
                    when=None, ident="obs1"):
        return {"id":ident,"group":group,"observed_at":(when or self.ref).isoformat(),
                "observation":{"symbol":"SPY","direction":direction},
                "outcomes":{str(m):None for m in master.OUTCOME_HORIZONS}}

    def test_outcomes_start_after_observation_and_require_complete_horizon(self):
        row=self.observation()
        reference=self.ref+timedelta(minutes=25)
        ready,terminal=master.pending_outcome_windows(row,self.calendar,reference)
        self.assertEqual(list(ready),[5,15])
        self.assertFalse(terminal)
        start,end=ready[15]
        self.assertGreater(start,self.ref)
        self.assertEqual(start.minute%5,0)
        bars={start+i*timedelta(minutes=5):{"open":100+i,"close":101+i}
              for i in range(3)}
        value=master.evaluate_observation_window(row,bars,start,end)
        self.assertEqual(value["status"],master.OUTCOME_STATUS)
        self.assertAlmostEqual(value["directional_move_pct"],3)
        self.assertFalse(value["is_trade_return"])
        self.assertFalse(value["execution_eligible"])
        row["observation"]["direction"]="PUT_WATCH"
        self.assertAlmostEqual(master.evaluate_observation_window(row,bars,start,end)["directional_move_pct"],-3)
        del bars[start+timedelta(minutes=5)]
        self.assertIsNone(master.evaluate_observation_window(row,bars,start,end))

    def test_early_close_and_expired_history_do_not_create_returns(self):
        day=self.ref.astimezone(master.NY).date()
        opening,closing=self.calendar[day]
        short={day:(opening,opening+timedelta(minutes=40))}
        seen=opening+timedelta(minutes=32)
        row=self.observation(when=seen)
        ready,terminal=master.pending_outcome_windows(row,short,opening+timedelta(minutes=45))
        self.assertEqual(list(ready),[5])
        self.assertEqual(terminal[15],"SESSION_END_BEFORE_HORIZON")
        old=self.observation(when=seen-timedelta(days=15))
        ready,terminal=master.pending_outcome_windows(old,short,opening+timedelta(minutes=45))
        self.assertFalse(ready)
        self.assertEqual(set(terminal.values()),{"HISTORY_WINDOW_EXPIRED"})

    def test_backfill_private_dedup_and_never_infers_option_profit(self):
        base=self.observation()
        option=self.observation(group="indicative_option_observations",ident="option")
        stock=self.observation(group="preliminary_stock_observations",ident="stock")
        reference=self.ref+timedelta(minutes=70)
        start=master.pending_outcome_windows(base,self.calendar,reference)[0][5][0]
        bars=[{"timestamp":start+i*timedelta(minutes=5),"open":100,"close":101}
              for i in range(12)]
        with TemporaryDirectory() as tmp,patch.object(master,"ROOT",Path(tmp)), \
                patch.object(master,"now",return_value=reference), \
                patch.object(master,"trading_calendar",return_value=self.calendar), \
                patch.object(master,"completed_bars",return_value=bars) as fetch:
            master.save("observation_journal.json",[base,option,stock])
            summary=master.backfill_observations(object())
            self.assertEqual(summary["newly_verified"],8)
            self.assertEqual(summary["symbols_probed"],1)
            self.assertEqual(fetch.call_count,1)
            saved=master.load_observation_journal()
            self.assertEqual(saved[0]["status"],"OUTCOME_REVIEW_COMPLETE")
            self.assertEqual(saved[1]["outcomes"],option["outcomes"])
            self.assertEqual(master.backfill_observations(object())["newly_verified"],0)
            self.assertEqual(fetch.call_count,1)
            summary=master.record_observations({"central_audit":{},"timestamp":reference.isoformat()})
            self.assertEqual(summary["outcomes_verified"],8)

    def test_missing_provider_never_turns_missing_window_into_loss(self):
        row=self.observation()
        reference=self.ref+timedelta(minutes=70)
        with TemporaryDirectory() as tmp,patch.object(master,"ROOT",Path(tmp)), \
                patch.object(master,"now",return_value=reference), \
                patch.object(master,"trading_calendar",return_value=self.calendar), \
                patch.object(master,"completed_bars",side_effect=OSError("offline")) as fetch:
            master.save("observation_journal.json",[row])
            summary=master.backfill_observations(object())
            self.assertEqual(summary["newly_verified"],0)
            self.assertEqual(summary["provider_failures"],1)
            self.assertEqual(summary["missing_windows"],4)
            self.assertEqual(master.load_observation_journal()[0]["outcomes"],row["outcomes"])
            master.backfill_observations(object())
            self.assertEqual(fetch.call_count,1)

    def test_all_failed_cycle_keeps_last_report(self):
        class Provider:
            def get(inner,*args):
                raise OSError("offline")
        with TemporaryDirectory() as tmp,patch.object(master,"ROOT",Path(tmp)):
            previous=Path(tmp)/"master_latest.json"
            previous.write_text('{"previous":true}')
            with self.assertRaises(RuntimeError):
                master.cycle(Provider())
            self.assertEqual(json.loads(previous.read_text()),{"previous":True})
            self.assertTrue((Path(tmp)/"master_failed_cycle.json").exists())

    def test_unified_cycle_persists_private_research_only(self):
        class Provider:
            def get(inner,host,path,params=None):
                if path=="/v2/clock":
                    return {"is_open":True,"timestamp":self.ref.isoformat()}
                if path=="/v2/calendar":
                    return [{"date":day.isoformat(),"open":"09:30","close":"16:00"}
                            for day in self.calendar]
                if path=="/v1beta1/news":
                    return {"news":[]}
                if path.startswith("/v1beta1/options/snapshots/"):
                    return {"snapshots":{}}
                if path=="/v2/assets":
                    return [{"symbol":"SPY","tradable":True,"exchange":"ARCA"}]
                if path=="/v2/stocks/snapshots":
                    return {"SPY":{"latestTrade":{"p":500,"t":self.ref.isoformat()}}}
                if path=="/v2/stocks/SPY/bars":
                    interval=int(params["timeframe"].replace("Min",""))
                    rows=[]
                    for _,(opening,closing) in sorted(self.calendar.items()):
                        t=opening
                        while t+timedelta(minutes=interval)<=min(closing,self.ref):
                            rows.append(self.bar(t,price=100+len(rows)))
                            t+=timedelta(minutes=interval)
                    return {"symbol":"SPY","bars":rows}
                self.fail("Unexpected endpoint")
        with TemporaryDirectory() as tmp,patch.object(master,"ROOT",Path(tmp)), \
                patch.object(master,"SYMBOLS",["SPY"]),patch.object(master,"now",return_value=self.ref), \
                patch.object(master.time,"sleep"):
            master.cycle(Provider())
            result=json.loads((Path(tmp)/"master_latest.json").read_text())
            self.assertEqual(result["market_research_paths"],2)
            self.assertEqual(result["markets"]["SPY"]["consensus"],"CALL_WATCH")
            self.assertFalse(result["auto_trade"])
            self.assertFalse(result["trade_ready"])
            self.assertEqual(result["publication"],"DISABLED")
            self.assertEqual(result["central_audit"]["validated_signals"],0)
            self.assertIsNone(result["central_audit"]["profit_probability"])


if __name__=="__main__":
    unittest.main()
