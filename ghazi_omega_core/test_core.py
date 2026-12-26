import unittest
import tempfile
from pathlib import Path
from datetime import datetime,timezone,timedelta

from ghazi_omega_core.data_quality import (
    validate_quote,validate_option
)
from ghazi_omega_core.quant_engine import analyse
from ghazi_omega_core.decision import evaluate
from ghazi_omega_core.learning import LearningStore

class CoreTests(unittest.TestCase):

    def quote(self):
        return {
            "symbol":"SPY",
            "price":500,
            "source":"synthetic_test",
            "authorized":True,
            "delayed":False,
            "timestamp":datetime.now(
                timezone.utc
            ).isoformat()
        }

    def test_valid_quote(self):
        self.assertTrue(
            validate_quote(self.quote())["valid"]
        )

    def test_stale(self):
        q=self.quote()
        q["timestamp"]=(
            datetime.now(timezone.utc)
            -timedelta(hours=2)
        ).isoformat()
        self.assertFalse(validate_quote(q)["valid"])

    def test_unauthorized(self):
        q=self.quote()
        q["authorized"]=False
        self.assertFalse(validate_quote(q)["valid"])

    def test_nan(self):
        q=self.quote()
        q["price"]=float("nan")
        self.assertFalse(validate_quote(q)["valid"])

    def test_delayed(self):
        q=self.quote()
        q["delayed"]=True
        self.assertFalse(validate_quote(q)["valid"])

    def test_option_missing(self):
        self.assertFalse(
            validate_option(self.quote())["valid"]
        )

    def test_option_spread(self):
        q=self.quote()
        q.update(contract="TEST",bid=1,ask=2)
        self.assertFalse(validate_option(q)["valid"])

    def test_empty(self):
        self.assertEqual(
            analyse([])["status"],
            "INSUFFICIENT_DATA"
        )

    def test_quant(self):
        bars=[
            {
                "close":100+i,
                "high":100+i+0.2,
                "low":100+i-0.2,
                "volume":1000
            }
            for i in range(60)
        ]
        bars[-1]["volume"]=2500
        result=analyse(bars)
        self.assertEqual(
            result["direction"],
            "BULLISH_RESEARCH"
        )
        self.assertFalse(result["trade_ready"])

    def test_underlying_watch_independent_of_contracts(self):
        from ghazi_omega_core.quant_engine import underlying_watch
        now=datetime(2026,11,2,18,0,tzinfo=timezone.utc)
        stamp=(now-timedelta(minutes=20)).isoformat()
        tech={"status":"RESEARCH_ONLY_IEX","decision":"CALL","last_bar_end":stamp}
        structure={"status":"RESEARCH_ONLY","last_completed_5m":stamp,
                   "trend_5m":"UP","trend_15m":"UP"}
        r=underlying_watch(tech,structure,now)
        self.assertEqual(r["direction"],"CALL")
        self.assertTrue(r["aligned_5m_15m"])
        self.assertFalse(r["trade_ready"])
        early=underlying_watch(tech,dict(structure,trend_15m="INSUFFICIENT"),now)
        self.assertEqual(early["status"],"FIVE_MINUTE_DIRECTION_ONLY")
        self.assertFalse(early["aligned_5m_15m"])
        self.assertEqual(underlying_watch(tech,dict(structure,trend_15m="DOWN"),now)["direction"],"WAIT")
        self.assertEqual(underlying_watch(tech,dict(structure,last_completed_5m=now.isoformat()),now)["direction"],"WAIT")
        self.assertEqual(underlying_watch(tech,structure,now+timedelta(hours=1))["direction"],"WAIT")
        self.assertEqual(underlying_watch(tech,dict(structure,status="INCOMPLETE_INTRADAY_BAR_SEQUENCE"),now)["direction"],"WAIT")

    def test_block(self):
        result=evaluate({},[])
        self.assertEqual(result["status"],"BLOCKED")

    def test_history_provenance(self):
        q = self.quote()
        end = datetime.fromisoformat(q["timestamp"])
        bars = [
            {"symbol": "SPY",
             "timestamp": (end - timedelta(minutes=60-i)).isoformat(),
             "close": 100+i, "high": 101+i, "low": 99+i,
             "volume": 1000}
            for i in range(60)
        ]
        self.assertEqual(evaluate(q, bars)["status"], "RESEARCH_ONLY")
        self.assertEqual(evaluate(q, list(reversed(bars)))["status"], "BLOCKED")
        self.assertEqual(evaluate(q, bars[:1])["status"], "BLOCKED")
        bars[-1]["timestamp"] = (end + timedelta(minutes=1)).isoformat()
        self.assertEqual(evaluate(q, bars)["status"], "BLOCKED")
        bars[-1]["timestamp"] = end.isoformat()
        bars[-1]["symbol"] = "QQQ"
        self.assertEqual(evaluate(q, bars)["status"], "BLOCKED")

    def test_learning(self):
        with tempfile.TemporaryDirectory() as d:
            db=LearningStore(Path(d)/"test.db")
            self.assertEqual(db.metrics(),[])
            db.record({
                "signal_id":"synthetic-1",
                "symbol":"TEST",
                "strategy":"test",
                "direction":"bullish",
                "entry_time":"2026-01-01T10:00:00+00:00",
                "exit_time":"2026-01-01T11:00:00+00:00",
                "net_return":0.01,
                "verified":True,
                "instrument":"stock"
            })
            self.assertEqual(
                db.metrics()[0]["samples"],1
            )
            self.assertFalse(
                db.metrics()[0]["trade_ready"]
            )

if __name__=="__main__":
    unittest.main()
