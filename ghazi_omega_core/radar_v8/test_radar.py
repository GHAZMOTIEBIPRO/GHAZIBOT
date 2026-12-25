import unittest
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

if __name__=="__main__":
    unittest.main()
