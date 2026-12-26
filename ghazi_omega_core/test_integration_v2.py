import unittest
import tempfile
from datetime import datetime,timedelta,timezone

from .ml_engine import fit
from .options_math import calculate
from .performance import evaluate_returns
from .integration import run_market
from .output_adapter import save_private,public_status

class IntegrationTests(unittest.TestCase):

    def test_empty_ml(self):
        self.assertEqual(
            fit([])["status"],
            "INSUFFICIENT_DATA"
        )

    def test_ml_training(self):
        start=datetime(2025,1,1,tzinfo=timezone.utc)
        rows=[]

        for i in range(250):
            t=start+timedelta(days=i)
            rows.append({
                "time":t.isoformat(),
                "label_end":(
                    t+timedelta(hours=1)
                ).isoformat(),
                "features":[(-1)**i],
                "label":int(i%2==0)
            })

        result=fit(rows)
        self.assertEqual(
            result["status"],"RESEARCH_TRAINED"
        )
        self.assertGreater(result["accuracy"],0.9)
        self.assertFalse(result["trade_ready"])

    def test_ml_duplicate_instant(self):
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        rows = [
            {"time": (start+timedelta(days=i)).isoformat(),
             "label_end": (start+timedelta(days=i,hours=1)).isoformat(),
             "features": [i%2], "label": i%2}
            for i in range(200)
        ]
        rows[1]["time"] = start.astimezone(
            timezone(timedelta(hours=3))).isoformat()
        with self.assertRaisesRegex(ValueError, "Duplicate timestamps"):
            fit(rows)

    def test_ml_purges_overlapping_labels(self):
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        rows = [
            {"time": (start+timedelta(days=i)).isoformat(),
             "label_end": (start+timedelta(days=i+5)).isoformat(),
             "features": [i%2], "label": i%2}
            for i in range(250)
        ]
        result = fit(rows, epochs=2)
        self.assertEqual(result["train_samples"], 195)
        self.assertEqual(result["test_samples"], 50)
        self.assertIn("accuracy_lift", result)
        self.assertIn("baseline_brier_score", result)

    def test_option_math(self):
        result=calculate(100,100,1,0.05,0.2)
        self.assertAlmostEqual(
            result["theoretical_price"],
            10.4506,places=3
        )

    def test_performance(self):
        result=evaluate_returns([0.1,-0.1])
        self.assertAlmostEqual(
            result["compounded_return"],-0.01
        )
        self.assertAlmostEqual(
            result["max_drawdown"],0.1
        )

    def test_blocked_quote(self):
        result=run_market([{"symbol":"SPY"}],{})
        self.assertEqual(
            result["results"][0]["status"],
            "BLOCKED"
        )

    def test_private_output(self):
        with tempfile.TemporaryDirectory() as d:
            p=save_private({"test":True},d)
            self.assertTrue(p.exists())

    def test_public_status(self):
        self.assertFalse(
            public_status()["trade_ready"]
        )

if __name__=="__main__":
    unittest.main()
