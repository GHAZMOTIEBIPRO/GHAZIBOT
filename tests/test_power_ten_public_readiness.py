"""Public health must never treat a just-written report as live market data."""
from datetime import datetime, timedelta, timezone
from unittest import TestCase

from options_radar.omega_observability import build_data_status, build_health
from options_radar.trust_verdict import assess


class PublicReadinessChecks(TestCase):
    def test_missing_naive_future_or_bad_report_time_fails_closed(self):
        now = datetime.now(timezone.utc)
        for stamp in (None, "not a timestamp", now.replace(tzinfo=None).isoformat(),
                      (now + timedelta(hours=1)).isoformat()):
            with self.subTest(stamp=stamp):
                payload = {"generated_at": stamp}
                status = build_data_status(payload)
                self.assertFalse(build_health(payload)["checks"]["dataset_fresh"])
                self.assertIsNone(status["dataset_age_minutes"])
                self.assertIsNone(status["last_successful_refresh"])
                self.assertNotEqual(status["status"], "healthy")

    def test_fresh_sec_only_run_not_a_successful_price_refresh(self):
        payload = {"generated_at": datetime.now(timezone.utc).isoformat(),
                   "catalysts": [{"symbol": "A"}],
                   "source_network": {"stocks": [{"name": "sec", "active": True}],
                                      "summary": {"active_stock_sources": 1}}}
        report = build_data_status(payload)
        self.assertEqual(report["status"], "degraded")
        self.assertTrue(report["report_fresh_at_generation"])
        self.assertFalse(report["market_price_freshness_verified"])
        self.assertIsNone(report["last_successful_refresh"])
        self.assertEqual(report["quality_counts"]["critical_errors"], 0)

    def sample(self):
        now = datetime(2026, 12, 28, 15, tzinfo=timezone.utc)
        stamp = now.isoformat()
        latest = {"generated_at": stamp}
        report = {"generated_at": stamp, "status": "healthy",
                  "row_counts": {"stocks": 2, "options": 2},
                  "quality_counts": {"critical_errors": 0},
                  "coverage_diagnostics": {
                      "stock_primary_non_yahoo_families_reported": ["alpaca", "tradier"],
                      "options_execution_quote_ready": True,
                      "options_trade_flow_ready": True},
                  "option_provider_readiness": {
                      "production_quote_ready": True, "production_flow_ready": True}}
        health = {"generated_at": stamp, "checks": {
            "dataset_fresh": True, "critical_pipeline_ok": True,
            "critical_pipeline_error_count": 0}}
        return now, latest, report, health

    def test_same_run_all_three_reports_required(self):
        now, latest, report, health = self.sample()
        valid = assess(latest, report, health, now=now)
        self.assertTrue(valid["data_ready_for_stock_analysis"])
        self.assertTrue(valid["option_execution_quotes_verified"])
        self.assertFalse(valid["trade_recommendations_authorized"])
        for field in (latest, report, health):
            original = field["generated_at"]
            for stamp in (None, (now + timedelta(seconds=1)).isoformat(),
                          (now - timedelta(seconds=1)).isoformat(),
                          (now - timedelta(minutes=21)).isoformat()):
                field["generated_at"] = stamp
                result = assess(latest, report, health, now=now)
                self.assertFalse(result["source_timestamp_consistent"])
                self.assertFalse(result["data_ready_for_stock_analysis"])
                self.assertFalse(result["option_execution_quotes_verified"])
            field["generated_at"] = original

    def test_pipeline_counter_zero_must_be_explicit_and_agree(self):
        now, latest, report, health = self.sample()
        for value in (None, 1, False, "0"):
            report["quality_counts"]["critical_errors"] = value
            verdict = assess(latest, report, health, now=now)
            self.assertFalse(verdict["option_execution_quotes_verified"])
            self.assertFalse(verdict["data_ready_for_stock_analysis"])
        report["quality_counts"]["critical_errors"] = 0
        health["checks"]["critical_pipeline_error_count"] = 1
        self.assertFalse(assess(latest, report, health, now=now)["option_execution_quotes_verified"])
