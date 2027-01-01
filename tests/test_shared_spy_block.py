from datetime import datetime, timezone

from options_radar.omega_observability import build_data_status
from scripts import send_focus_bot_status as bot


def test_shared_failure_preserves_errors_and_blocks_misleading_ready():
    now = datetime.now(timezone.utc)
    error = "stock_bars:SPY failed across all providers: a: SOURCE_TERMS_BLOCKED private-detail"
    payload = {"generated_at": now.isoformat(), "errors": {"stocks": error, "options": error}}
    report = build_data_status(payload)
    assert report["shared_price_blocker"] == "SPY_BARS_TERMS_BLOCKED"
    assert report["source_status"]["scope"] == "PUBLIC_EXPORT_ONLY"
    assert report["source_status"]["private_feeds_assessed"] is False
    assert report["quality_counts"]["critical_errors"] == 2
    assert "private-detail" not in str(report)
    report["coverage_diagnostics"]["options_execution_quote_ready"] = True
    health = {"generated_at": now.isoformat(), "status": "healthy",
              "checks": {"option_quotes_production_ready": True, "critical_pipeline_ok": True}}
    result = bot.summarize(health, report, {}, {}, now=now)
    assert not result["production_option_quotes_verified"]
    assert "شموع SPY" in bot.message(result, now=now)
    payload["errors"]["options"] += " | other: timeout"
    assert build_data_status(payload)["shared_price_blocker"] is None
    del payload["errors"]["options"]
    assert build_data_status(payload)["shared_price_blocker"] is None
