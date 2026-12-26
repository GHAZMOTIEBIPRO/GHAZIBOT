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
