import json
import unittest

from ghazi_global_discovery.v10_contracts import audit, instant, summary


def event():
    return {
        "signal_id": "private-case", "status": "closed", "standard_100": True,
        "feed": "opra", "research_permitted": True, "rights_ref": "fixture-only",
        "last_trade_at": "2026-08-14T20:00:00Z", "barrier_status": "time_exit",
        "entry": {"contract": "SPY260814C00600000", "at": "2026-08-14T15:00:00Z",
                  "quoted_at": "2026-08-14T14:59:55Z", "bid": 1.98, "ask": 2,
                  "bid_size": 2, "ask_size": 1},
        "exit": {"contract": "SPY260814C00600000", "at": "2026-08-14T15:30:00Z",
                 "quoted_at": "2026-08-14T15:29:59Z", "bid": 2.05, "ask": 2.1,
                 "bid_size": 1, "ask_size": 1},
        "round_trip_fees_usd": 4, "slippage_per_share_per_side": 0.01,
    }


NOW = instant("2026-08-15T00:00:00Z")


class ContractTests(unittest.TestCase):
    def test_cost_reverses_gain(self):
        result = audit([event()], NOW)
        self.assertEqual(result["simulated_net_usd"], "-1.00")
        self.assertFalse(result["decision_authority"])
        self.assertNotIn("SPY", json.dumps(result))
        self.assertNotIn("private-case", json.dumps(result))

    def test_duplicate_excludes_both(self):
        self.assertEqual(audit([event(), event()], NOW)["reasons"], {"missing_or_duplicate_id": 2})

    def test_reject(self):
        for scope, changes in [
            ("exit", {"contract": "SPY260814P00600000"}),
            ("exit", {"quoted_at": "2026-08-14T15:30:01Z"}),
            ("entry", {"quoted_at": "2026-08-14T14:59:54Z"}),
            ("exit", {"at": "2026-08-14T15:30:00"}),
            ("entry", {"ask": 1.97}), ("entry", {"ask": 3}),
            ("exit", {"bid": "NaN"}), ("exit", {"bid_size": 0}),
            (None, {"feed": "indicative"}), (None, {"research_permitted": 1}),
            (None, {"barrier_status": "both_same_bar"}),
            (None, {"round_trip_fees_usd": -2}), (None, {"standard_100": False}),
            (None, {"last_trade_at": "2026-08-14T15:30:00Z"}),
        ]:
            with self.subTest(scope=scope, changes=changes):
                row = event()
                (row[scope] if scope else row).update(changes)
                self.assertIsNone(audit([row], NOW)["simulated_net_usd"])

    def test_summary_no_inferred_qualification(self):
        report = {"schema_version": 1, "generated_at": NOW.isoformat(),
                  "path": "options_performance_auditor", "independent_from_stock_radar": True,
                  "decision_authority": False,
                  "counts": {"tracked_total": 0, "open": 0, "closed": 0, "expired_unobserved": 0}}
        self.assertEqual(summary(report)["qualified_closed"], 0)
        report["counts"]["closed"] = 1
        with self.assertRaises(ValueError):
            summary(report)
        report["counts"]["tracked_total"] = 1
        self.assertIsNone(summary(report)["qualified_closed"])
