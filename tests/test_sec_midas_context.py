from __future__ import annotations

import csv
import importlib.util
import io
import unittest
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "midas_context", Path(__file__).resolve().parents[1] / "options_radar" / "sec_midas_context.py"
)
midas = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(midas)
NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def fixture(*, wrong_date=False, omit_column=False, conflict=False):
    keys = sorted(midas.REQUIRED)
    if omit_column:
        keys.remove("HiddenVol('000)")
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=keys)
    writer.writeheader()
    days = [date(2026, 7, 1) + timedelta(days=i) for i in range(92)
            if (date(2026, 7, 1) + timedelta(days=i)).weekday() < 5]
    for i, day in enumerate(days):
        row = dict.fromkeys(keys, "10")
        row.update(Date=day.strftime("%Y%m%d"),
                   Ticker="SPY", Security="ETF")
        if wrong_date and i == 0:
            row["Date"] = "20261001"
        row["Hidden"] = "1" if i < len(days) - 1 else "100"
        row["TradesForHidden"] = "10" if i < len(days) - 1 else "100"
        writer.writerow(row)
        if conflict and i == len(days) - 1:
            writer.writerow({**row, "Hidden": "90"})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("q3_2026_all.csv", buffer.getvalue())
    return out.getvalue()


class MidasTests(unittest.TestCase):
    def test_quarter_lag_and_year_boundary(self):
        self.assertEqual(midas.quarter_at(NOW.date()), (2026, 3))
        self.assertEqual(midas.quarter_at(date(2027, 1, 1)), (2026, 3))

    def test_weighted_hidden_rate_and_source_semantics(self):
        result = midas.parse_zip(fixture(), 2026, 3, {"SPY"}, NOW)
        self.assertEqual(result["archive_rows"], 66)
        self.assertFalse(result["live"])
        self.assertEqual(result["last_observation"], "2026-09-30")
        self.assertEqual(result["symbols"]["SPY"]["metrics"]["hidden_trade_pct"],
                         {"value": 22.0, "days": 66})
        self.assertIn("not dark-pool", result["note"])

    def test_duplicate_conflict_not_counted(self):
        result = midas.parse_zip(fixture(conflict=True), 2026, 3, {"SPY"}, NOW)
        self.assertEqual(result["conflicting_selected_observations"], 1)
        self.assertEqual(result["symbols"]["SPY"]["metrics"]["hidden_trade_pct"],
                         {"value": 10.0, "days": 65})

    def test_missing_schema_or_wrong_quarter_fails(self):
        for raw in (fixture(wrong_date=True), fixture(omit_column=True)):
            with self.assertRaises(ValueError):
                midas.parse_zip(raw, 2026, 3, {"SPY"}, NOW)

    def test_cache_and_retry_limited(self):
        calls = []

        def fetch(y, q, ua):
            calls.append((y, q))
            return fixture()

        initial = midas.refresh(NOW, fetch=fetch, user_agent="test")
        self.assertEqual(initial["status"], "VALIDATED_HISTORICAL")
        cached = midas.refresh(NOW + timedelta(days=1), initial, fetch=fetch)
        self.assertEqual(cached["data"], initial["data"])
        self.assertEqual(calls, [(2026, 3)])

        def failure(y, q, ua):
            calls.append((y, q))
            raise OSError("blocked")

        nxt = datetime(2027, 3, 3, tzinfo=timezone.utc)
        failed = midas.refresh(nxt, cached, fetch=failure)
        self.assertEqual(failed["status"], "KEPT_HISTORICAL")
        self.assertEqual(failed["data"]["quarter"], "2026Q3")
        self.assertEqual(midas.refresh(nxt + timedelta(days=1), failed, fetch=failure), failed)
        self.assertEqual(calls, [(2026, 3), (2026, 4)])


if __name__ == "__main__":
    unittest.main()
