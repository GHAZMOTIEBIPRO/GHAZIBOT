"""Read-only owner-local adapter for the independent Future Engine reports.

Never publishes, transmits, stores, fetches, or promotes market evidence.
A successful authentication or downloaded snapshot is not a trading signal.
The public repository contains code and synthetic tests only.
"""
from __future__ import annotations

import argparse
import json
import os
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

WATCH = ("SPY", "QQQ", "NVDA", "TSLA", "AMD", "MU")
PHASES = ("PRE", "DURING", "CONFIRMED")
MAX_BYTES = 8 * 1024 * 1024


def obj(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def stamp(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("INVALID_TIMESTAMP")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("INVALID_TIMESTAMP")
    return result.astimezone(UTC)


def elapsed(value: Any, clock: datetime) -> float:
    age = (clock - stamp(value)).total_seconds()
    if age < 0:
        raise ValueError("FUTURE_TIMESTAMP")
    return age


def header(report: Any, schema: str, authority: str, clock: datetime) -> bool:
    try:
        r = obj(report)
        return (r.get("schema") == schema and r.get("authority") == authority
                and elapsed(r.get("generated_at"), clock) <= 900)
    except (ValueError, OverflowError):
        return False


def captured_options(sync_row: dict, fusion_row: dict, clock: datetime) -> str:
    """Classification only, never a quote-quality or execution assertion."""
    if sync_row.get("status") != "SAVED":
        return "NOT_VERIFIED"
    if sync_row.get("market_open_at_capture") is False:
        return "CLOSED_AT_CAPTURE"
    if sync_row.get("market_open_at_capture") is not True:
        return "SESSION_UNKNOWN"
    try:
        if elapsed(sync_row.get("as_of"), clock) > 180:
            return "STALE_CAPTURE"
        if stamp(sync_row.get("as_of")) != stamp(fusion_row.get("as_of")):
            return "CAPTURE_MISMATCH"
    except (ValueError, OverflowError):
        return "INVALID_CAPTURE_TIME"
    if (fusion_row.get("status") == "ALIGNED_INDICATIVE_CONTEXT_ONLY"
            and fusion_row.get("feed") == "indicative"):
        return "INDICATIVE_CONTEXT_ONLY"
    return "CATALOG_CONTEXT_ONLY"


def price_path(asset: dict, generated: datetime, clock: datetime) -> tuple[str, list[str]]:
    price = obj(asset.get("price"))
    status = asset.get("status")
    if asset.get("decision") != "NO_AUTOMATED_TRADE_OR_MODEL_PROMOTION":
        return "UNVERIFIED_REPORT", []
    if price.get("fresh") is not True:
        return "NO_FRESH_PRICE", []
    try:
        if (elapsed(price.get("last_bar"), clock) > 2700
                or stamp(price.get("last_bar")) > generated):
            return "STALE_OR_INVALID_PRICE", []
    except (ValueError, OverflowError):
        return "INVALID_PRICE_TIME", []
    if status == "CONFLICTING_PRICE_RULES":
        return "CONFLICT_REVIEW", []
    if status == "PRICE_RULE_WITH_TIMEFRAME_DIVERGENCE":
        return "TIMEFRAME_REVIEW", []
    if status == "NO_PHASE_MATCH":
        return "NO_PHASE_MATCH", []
    if status != "PRICE_RULE_RESEARCH_ONLY" or price.get("status") != "RULE_MATCH_RESEARCH_ONLY":
        return "UNVERIFIED_REPORT", []
    matches = price.get("matches")
    if not isinstance(matches, list) or not matches:
        return "UNVERIFIED_REPORT", []
    sides, phases = set(), set()
    for row in matches:
        r = obj(row)
        phase, side = r.get("phase"), r.get("side")
        if phase not in PHASES or side not in ("UP", "DOWN"):
            return "UNVERIFIED_REPORT", []
        phases.add(phase)
        sides.add(side)
    if len(sides) != 1:
        return "CONFLICT_REVIEW", []
    return "PHASE_REVIEW_ONLY", [p for p in PHASES if p in phases]


def bridge(sync: Any, fusion: Any, clock: datetime) -> dict:
    """In-memory contract. Only fixed labels and configured symbols cross the boundary."""
    result = {
        "schema": "ghazi.future-bridge.v1",
        "authority": "OWNER_LOCAL_RESEARCH_ONLY",
        "public_export": False,
        "execution_authority": False,
        "notification_authority": False,
        "status": "REPORTS_NOT_CURRENT",
        "sources": {"paper": "UNKNOWN", "iex": "UNKNOWN", "news": "UNKNOWN", "sec": "UNKNOWN"},
        "assets": [],
    }
    if not header(sync, "ghazi.market-sync.v1", "RESEARCH_ONLY", clock):
        return result
    sync = obj(sync)
    auth = obj(sync.get("auth"))
    for key in ("paper", "iex"):
        result["sources"][key] = (
            "CONNECTED" if obj(auth.get(key)).get("status") == "CONNECTED" else "NOT_VERIFIED"
        )
    result["sources"]["news"] = (
        "FETCH_SAVED" if obj(sync.get("news")).get("status") == "SAVED" else "NOT_VERIFIED"
    )
    result["sources"]["sec"] = (
        "EXISTING_CONTEXT" if obj(sync.get("sec")).get("status") == "SAVED_SEC_CONTEXT"
        else "NOT_VERIFIED"
    )
    if not header(fusion, "ghazi.fusion.v1", "RESEARCH_CONTEXT_ONLY", clock):
        return result
    fusion = obj(fusion)
    generated = stamp(fusion["generated_at"])
    gap = (generated - stamp(sync["generated_at"])).total_seconds()
    if (gap < 0 or gap > 900
            or obj(sync.get("fusion")).get("status") != "REBUILT_LOCAL_RESEARCH"):
        result["status"] = "REPORT_PAIR_NOT_VERIFIED"
        return result
    if any(result["sources"][key] != "CONNECTED" for key in ("paper", "iex")):
        result["status"] = "AUTH_NOT_VERIFIED"
        return result
    assets = fusion.get("assets")
    if not isinstance(assets, list):
        result["status"] = "INVALID_ASSETS"
        return result
    by_symbol = {}
    for raw in assets:
        r = obj(raw)
        symbol = r.get("symbol")
        if symbol not in WATCH or symbol in by_symbol:
            result["status"] = "INVALID_OR_DUPLICATE_ASSET"
            return result
        by_symbol[symbol] = r
    result["status"] = "LOCAL_CONTEXT_READY"
    for symbol in WATCH:
        r = by_symbol.get(symbol, {})
        opts = captured_options(obj(obj(sync.get("options")).get(symbol)), obj(r.get("options")), clock)
        price, phases = price_path(r, generated, clock)
        if opts == "CLOSED_AT_CAPTURE":
            # Conservative session guard: no phase is admitted from this paired report.
            price, phases = "CLOSED_CAPTURE_REVIEW_ONLY", []
        atlas = obj(r.get("atlas"))
        try:
            historical = (atlas.get("status") == "SAVED_DAILY_ANCHOR"
                          and elapsed(atlas.get("anchor"), clock) <= 96 * 3600
                          and stamp(atlas["anchor"]) <= generated)
        except (ValueError, OverflowError):
            historical = False
        result["assets"].append({
            "symbol": symbol,
            "underlying_phase_path": price,
            "phases": phases,
            "historical_range_path": "HISTORICAL_CONTEXT_ONLY" if historical else "NOT_VERIFIED",
            "option_path": opts,
            "news_path": "CONTEXT_ONLY" if obj(r.get("news")).get("status") == "RECENT_CONTEXT" else "UNKNOWN",
            "filing_path": "CONTEXT_ONLY" if obj(r.get("sec")).get("status") == "RECENT_FILINGS" else "UNKNOWN",
        })
    return result


def read_report(path: Path) -> Any:
    with path.open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("REPORT_TOO_LARGE")
    return json.loads(data)


def local_context(home: Path | None = None) -> dict:
    # No private report reads in public GitHub Actions or any unattended CI.
    if os.environ.get("GITHUB_ACTIONS") or os.environ.get("CI"):
        raise ValueError("LOCAL_OWNER_ONLY")
    root = home or Path.home()
    return bridge(
        read_report(root / ".ghazi-sync/latest.json"),
        read_report(root / ".ghazi-fusion/latest.json"),
        datetime.now(UTC),
    )


def render(report: dict) -> str:
    lines = ["GHAZI FUTURE BRIDGE / OWNER LOCAL ONLY", report["status"]]
    lines.append("Sources: " + " | ".join(f"{k.upper()}={v}" for k, v in report["sources"].items()))
    for r in report["assets"]:
        phases = ",".join(r["phases"]) or "-"
        lines.append(
            f"{r['symbol']} | PRICE={r['underlying_phase_path']} ({phases}) "
            f"| RANGE={r['historical_range_path']} | OPTION={r['option_path']} "
            f"| NEWS={r['news_path']} | SEC={r['filing_path']}"
        )
    lines.append("NO PUBLIC EXPORT | NO ALERT SEND | NO EXECUTION")
    return "\n".join(lines)


class BridgeTests(unittest.TestCase):
    """Synthetic fixtures, no account keys and no actual reports."""

    def setUp(self):
        self.clock = datetime(2026, 1, 5, 16, tzinfo=UTC)
        at = self.clock.isoformat()
        self.sync = {"schema": "ghazi.market-sync.v1", "authority": "RESEARCH_ONLY",
                     "generated_at": at, "auth": {"paper": {"status": "CONNECTED"},
                     "iex": {"status": "CONNECTED"}}, "news": {"status": "SAVED"},
                     "sec": {"status": "SAVED_SEC_CONTEXT"}, "fusion": {"status": "REBUILT_LOCAL_RESEARCH"},
                     "options": {"SPY": {"status": "SAVED", "market_open_at_capture": True, "as_of": at}}}
        self.asset = {"symbol": "SPY", "status": "PRICE_RULE_RESEARCH_ONLY",
                      "decision": "NO_AUTOMATED_TRADE_OR_MODEL_PROMOTION",
                      "price": {"status": "RULE_MATCH_RESEARCH_ONLY", "fresh": True,
                                "last_bar": (self.clock - timedelta(minutes=20)).isoformat(),
                                "matches": [{"phase": "PRE", "side": "UP", "level": 12345.67}]},
                      "options": {"status": "ALIGNED_INDICATIVE_CONTEXT_ONLY", "feed": "indicative", "as_of": at},
                      "news": {"status": "RECENT_CONTEXT", "headline": "FAKE_PRIVATE_HEADLINE"},
                      "sec": {"status": "RECENT_FILINGS", "url": "FAKE_PRIVATE_URL"}}
        self.fusion = {"schema": "ghazi.fusion.v1", "authority": "RESEARCH_CONTEXT_ONLY",
                       "generated_at": at, "assets": [self.asset]}

    def run_bridge(self):
        return bridge(self.sync, self.fusion, self.clock)

    def test_ready_research(self):
        result = self.run_bridge()
        self.assertEqual(result["status"], "LOCAL_CONTEXT_READY")
        self.assertEqual(result["assets"][0]["phases"], ["PRE"])
        self.assertFalse(result["execution_authority"])
        self.assertFalse(result["notification_authority"])

    def test_closed(self):
        self.sync["options"]["SPY"]["market_open_at_capture"] = False
        r = self.run_bridge()["assets"][0]
        self.assertEqual(r["option_path"], "CLOSED_AT_CAPTURE")
        self.assertEqual(r["phases"], [])

    def test_stale_report(self):
        self.sync["generated_at"] = (self.clock - timedelta(hours=1)).isoformat()
        self.assertEqual(self.run_bridge()["assets"], [])

    def test_future_report(self):
        self.fusion["generated_at"] = (self.clock + timedelta(seconds=1)).isoformat()
        self.assertEqual(self.run_bridge()["status"], "REPORTS_NOT_CURRENT")

    def test_unpaired(self):
        self.fusion["generated_at"] = (self.clock - timedelta(seconds=1)).isoformat()
        self.assertEqual(self.run_bridge()["status"], "REPORT_PAIR_NOT_VERIFIED")

    def test_malformed_pair(self):
        self.fusion["assets"] = [self.asset, self.asset]
        self.assertEqual(self.run_bridge()["status"], "INVALID_OR_DUPLICATE_ASSET")

    def test_auth_failed(self):
        self.sync["auth"]["iex"]["status"] = "FAILED"
        self.assertEqual(self.run_bridge()["status"], "AUTH_NOT_VERIFIED")

    def test_conflicting_price(self):
        self.asset["price"]["matches"].append({"phase": "DURING", "side": "DOWN"})
        r = self.run_bridge()["assets"][0]
        self.assertEqual(r["underlying_phase_path"], "CONFLICT_REVIEW")
        self.assertEqual(r["phases"], [])

    def test_stale_price(self):
        self.asset["price"]["last_bar"] = (self.clock - timedelta(hours=1)).isoformat()
        self.assertEqual(self.run_bridge()["assets"][0]["underlying_phase_path"], "STALE_OR_INVALID_PRICE")

    def test_stale_options(self):
        self.sync["options"]["SPY"]["as_of"] = (self.clock - timedelta(minutes=4)).isoformat()
        self.assertEqual(self.run_bridge()["assets"][0]["option_path"], "STALE_CAPTURE")

    def test_capture_mismatch(self):
        self.asset["options"]["as_of"] = (self.clock - timedelta(seconds=2)).isoformat()
        self.assertEqual(self.run_bridge()["assets"][0]["option_path"], "CAPTURE_MISMATCH")

    def test_no_raw_fields(self):
        payload = json.dumps(self.run_bridge()) + render(self.run_bridge())
        for text in ("12345.67", "FAKE_PRIVATE_HEADLINE", "FAKE_PRIVATE_URL", "UP"):
            self.assertNotIn(text, payload)
        self.assertIn("NO PUBLIC EXPORT", payload)

    def test_future_anchor(self):
        self.asset["atlas"] = {"status": "SAVED_DAILY_ANCHOR",
                               "anchor": (self.clock + timedelta(days=1)).isoformat()}
        self.assertEqual(self.run_bridge()["assets"][0]["historical_range_path"], "NOT_VERIFIED")

    def test_unknown_fields_not_echoed(self):
        self.sync["auth"]["iex"]["status"] = "FAKE_SECRET"
        self.assertNotIn("FAKE_SECRET", json.dumps(self.run_bridge()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        tests = unittest.defaultTestLoader.loadTestsFromTestCase(BridgeTests)
        raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful() else 1)
    try:
        result = local_context()
    except (OSError, ValueError, OverflowError):
        # Never print file content, environment values, or private exception strings.
        print("OWNER LOCAL REPORT UNAVAILABLE (run market_sync_v1.py first; never run in CI)")
        raise SystemExit(1) from None
    print(render(result))
    if result["status"] != "LOCAL_CONTEXT_READY":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
