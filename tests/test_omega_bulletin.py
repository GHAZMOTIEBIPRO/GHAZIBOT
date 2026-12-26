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
