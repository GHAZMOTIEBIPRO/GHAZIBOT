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
