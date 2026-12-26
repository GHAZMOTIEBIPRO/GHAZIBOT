import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from scripts import send_focus_bot_status as bot


class BulletinTests(unittest.TestCase):
    def test_proxy_cannot_verify_index_or_refresh_old_candles(self):
        now = datetime(2026, 12, 23, 15, 16, tzinfo=timezone.utc)
        row = dict(symbol="SPY", kind="etf_proxy", current_m5_confirmed=True,
                   current_intraday_bar_confirmed=True,
                   m5_source_bar_start="2026-12-23T15:10:00Z",
                   intraday_source_bar_start="2026-12-23T15:00:00Z")
        rows = {"SPY": row, "SPX": row}
        index = dict(schema="ghazi.index_research.v1", generated_at=now.isoformat(), symbols=rows)
        def summary():
            return bot.summarize({}, {}, index, {}, now=now)
        self.assertTrue(summary()["index_data_blocked"])
        self.assertEqual(summary()["current_research_symbols"], ["SPY"])
        rows["NDX"] = dict(row, symbol="NDX", kind="index")
        self.assertFalse(summary()["index_data_blocked"])
        rows["NDX"]["m5_source_bar_start"] = "2026-12-23T14:30:00Z"
        self.assertTrue(summary()["index_data_blocked"])
        index["status"] = "SOURCE_TERMS_BLOCKED"
        self.assertEqual(summary()["current_research_symbols"], [])

    def test_receipt_and_duplicate(self):
        now = datetime(2026, 12, 23, 15, 16, tzinfo=timezone.utc)
        state = {}
        def send(identifier):
            return bot.run({}, {}, {}, {}, state, now=now,
                           send=lambda _: SimpleNamespace(message_id=identifier))
        with self.assertRaises(RuntimeError):
            send(True)
        self.assertEqual(state, {})
        self.assertEqual(send(45), "TELEGRAM_ACCEPTED")
        self.assertEqual(send(46), "NOT_DUE")

    def test_flow_requires_agreement(self):
        now = datetime(2026, 12, 23, 15, 16, tzinfo=timezone.utc)
        checks = dict(critical_pipeline_ok=True, option_quotes_production_ready=True,
                      option_flow_production_ready=False)
        report = dict(status="healthy", generated_at=now.isoformat(), checks=checks,
                      coverage_diagnostics=dict(options_execution_quote_ready=True,
                                                options_trade_flow_ready=True))
        self.assertFalse(bot.summarize(report, report, {}, {}, now=now)["options_flow_verified"])
        checks["option_flow_production_ready"] = True
        self.assertTrue(bot.summarize(report, report, {}, {}, now=now)["options_flow_verified"])

    def test_two_local_runners_share_one_ack(self):
        import json
        import time
        from concurrent.futures import ThreadPoolExecutor
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        original = bot.run
        sent = []

        def deliver(text):
            sent.append(text)
            time.sleep(0.03)
            return SimpleNamespace(message_id=77)

        def frozen(*args, **kwargs):
            return original(*args, now=datetime(2026, 12, 23, 15, 16, tzinfo=timezone.utc),
                            send=deliver)

        with TemporaryDirectory() as tmp:
            state = Path(tmp) / "daily.json"
            with patch("sys.argv", ["bulletin", "--state", str(state)]), \
                    patch.object(bot, "run", frozen), ThreadPoolExecutor(2) as pool:
                jobs = [pool.submit(bot.main) for _ in range(2)]
                self.assertEqual([job.result(timeout=3) for job in jobs], [0, 0])
            self.assertEqual(len(sent), 1)
            self.assertEqual(json.loads(state.read_text())["last_message_id"], 77)
