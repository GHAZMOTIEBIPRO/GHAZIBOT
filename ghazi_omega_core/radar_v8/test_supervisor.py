import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch, call
from . import master


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(master, "ROOT", self.root))

    def health(self):
        return json.loads((self.root / "master_health.json").read_text())

    def test_clock_failure_stops_fanout(self):
        client = Mock()
        client.get.side_effect = TimeoutError("private")
        with self.assertRaises(master.CycleUnavailable):
            master.supervise(client, False)
        client.get.assert_called_once_with(master.BROKER, "/v2/clock")
        self.assertIsNone(self.health()["retry_seconds"])
        self.assertNotIn("private", str(self.health()))

    def test_backoff_recovery_reset_and_auth_stop(self):
        report = dict(session={}, status="RESEARCH_REPORT",
                      cycle_finished_at=master.now().isoformat(), market_research_paths=1)
        failures = [master.CycleUnavailable()] * 6
        with patch.object(master, "cycle", side_effect=failures+[report, TimeoutError(), PermissionError()]), \
                patch.object(master.time, "sleep") as sleep:
            with self.assertRaises(PermissionError):
                master.supervise(None, True)
        self.assertEqual(sleep.call_args_list,[call(t) for t in (60,120,240,480,900,900,900,60)])
        self.assertEqual(self.health()["status"], "ACCESS_DENIED")

    def test_noninteractive_credentials(self):
        with patch.dict(os.environ, {"ALPACA_API_KEY":"a","ALPACA_SECRET_KEY":"b"},clear=True), \
                patch.object(master.getpass,"getpass") as prompt:
            self.assertEqual(master.credentials(),("a","b"))
            del os.environ["ALPACA_SECRET_KEY"]
            with self.assertRaises(PermissionError):
                master.credentials()
            prompt.assert_not_called()


class AccessTests(unittest.TestCase):
    def test_no_request_without_both_gates_and_credentials(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(master, "Client") as client:
            self.assertEqual(master.check_access()["blocked"], "INTERNAL_USE_NOT_CONFIRMED")
            os.environ["ALPACA_INTERNAL_DATA_USE_AUTHORIZED"] = "true"
            self.assertEqual(master.check_access()["blocked"], "TERMS_NOT_CONFIRMED")
            os.environ["DATA_TERMS_CONFIRMED"] = "alpaca"
            self.assertEqual(master.check_access()["blocked"], "CREDENTIALS_MISSING")
            client.assert_not_called()

    def test_spy_bars_do_not_disable_qqq_or_indicative_probe(self):
        from datetime import datetime, timedelta, timezone
        from urllib.error import HTTPError
        ref = datetime(2026, 12, 23, 21, 1, tzinfo=timezone.utc)

        class Provider:
            def get(self, host, path, params):
                if path.endswith("/calendar"):
                    return [dict(date=f"2026-12-{day}", open="09:30", close="16:00")
                            for day in (21, 22, 23)]
                if "SPY/bars" in path:
                    raise HTTPError("hidden", 403, "private detail", None, None)
                if "QQQ/bars" in path:
                    minutes = int(params["timeframe"][:-3])
                    start = ref.replace(hour=14, minute=30)
                    bars = [dict(t=(start-timedelta(days=d)+timedelta(minutes=m)).isoformat(),
                                 o=100, h=102, l=99, c=101, v=42)
                            for d in (2, 1, 0) for m in range(0, 390, minutes)]
                    return dict(symbol="QQQ", bars=bars)
                if path.endswith("/SPY"):
                    return {"snapshots":{"SPY261228C00600000":{"latestQuote":{
                        "t":ref.isoformat(),"bp":123.4,"ap":125.9}}}}
                raise TimeoutError("hidden")

        with patch.object(master, "now", return_value=ref):
            result = master.source_checks(Provider())
        for m in (5, 15):
            self.assertEqual(result[f"SPY_{m}m"], "ACCESS_DENIED")
            self.assertEqual(result[f"QQQ_{m}m"], "HISTORY_ANALYZED")
        self.assertEqual(result["SPY_options"], "INDICATIVE_SAMPLE_ONLY")
        self.assertEqual(result["QQQ_options"], "TRANSPORT_ERROR")
        self.assertFalse(result["trade_ready"])
        for secret in ("123.4", "hidden", "private detail", "SPY261228C"):
            self.assertNotIn(secret, json.dumps(result))

    def test_calendar_failure_preserves_separate_option_diagnostics(self):
        provider = Mock()
        provider.get.side_effect = [TimeoutError(), {"snapshots": {}}, {"snapshots": {}}]
        result = master.source_checks(provider)
        self.assertEqual(result["SPY_5m"], "CALENDAR_UNAVAILABLE")
        self.assertEqual(result["QQQ_options"], "NO_VALID_SAMPLE")
        self.assertEqual(provider.get.call_count, 3)


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(master, "ROOT", self.root))
        self.enterContext(patch.dict(os.environ, {
            "MASSIVE_API_KEY": "placeholder", "MASSIVE_NONDISPLAY_LICENSE_CONFIRMED": "true",
            "MASSIVE_INTRADAY_AUTHORIZED_TICKERS": "SPY"}, clear=True))

    def test_denied_clock_switches_once_and_stops_on_secondary_denial(self):
        from urllib.error import HTTPError
        client = Mock()
        client.get.side_effect = HTTPError("hidden", 401, "private", None, None)
        checks = [dict(routes={"SPY": s}, blocked=None, completed_paths=n)
                  for s, n in [("HISTORICAL_ANALYSIS_ONLY", 1), ("AUTH_REJECTED", 0)]]
        with patch.object(master, "history_check", side_effect=checks), patch.object(master.time, "sleep") as wait:
            with self.assertRaises(master.ProviderDenied):
                master.supervise(client, True)
        wait.assert_called_once_with(21600)
        self.assertEqual(client.get.call_count, 1)
        state = json.loads((self.root / "master_health.json").read_text())
        self.assertEqual(state["status"], "UNAVAILABLE")
        self.assertIsNone(state["next_check_seconds"])
        self.assertFalse((self.root / "master_latest.json").exists())

    def test_no_primary_grant_or_key_needed_for_independent_licensed_history(self):
        with patch.object(master.sys, "argv", ["master", "--loop"]), patch.object(master, "Client") as primary, \
                patch.object(master, "history_check", return_value=dict(routes={}, blocked=None, completed_paths=1)), \
                patch.object(master.time, "sleep", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                master.main()
        primary.assert_not_called()
        state = json.loads((self.root / "master_health.json").read_text())
        self.assertEqual(state["status"], "HISTORY_ONLY")
        self.assertFalse(state["live"] or state["trade_ready"])

    def test_no_implicit_permission_or_storage_fallback(self):
        with patch.object(master, "history_check") as fallback:
            with patch.object(master, "cycle", side_effect=PermissionError()), self.assertRaises(PermissionError):
                master.supervise(None, True)
            del os.environ["MASSIVE_NONDISPLAY_LICENSE_CONFIRMED"]
            with patch.object(master, "cycle", side_effect=master.ProviderDenied()), self.assertRaises(PermissionError):
                master.supervise(None, True)
            fallback.assert_not_called()
