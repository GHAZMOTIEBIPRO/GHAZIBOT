from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from options_radar.catalysts import CatalystScanner
from options_radar.optionable_universe import IndependentOptionableUniverse
from options_radar.providers import load_universe
from options_radar.settings import Settings
from scripts.telegram_transport import send_html_message


def _safe(value: Any, limit: int = 360) -> str:
    text = str(value or "").strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return html.escape(text)


def _number(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _load(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"sent": {}}
    return raw if isinstance(raw, dict) else {"sent": {}}


def _save(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _fingerprint(row: pd.Series) -> str:
    raw = "|".join(
        str(row.get(key) or "")
        for key in ("symbol", "event_date", "category", "headline", "source", "form", "url")
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _format(row: pd.Series) -> str:
    from options_radar import tg_layout as ui

    score = _number(row.get("score"))
    icon = "🟢" if score > 0 else "🔴" if score < 0 else "🟡"
    direction = "إيجابي" if score > 0 else "سلبي" if score < 0 else "محايد"
    category = str(row.get("category") or "").strip()
    categories = {
        "registered direct offering": "طرح مباشر مسجل",
        "public offering": "طرح عام",
        "merger agreement": "اتفاقية اندماج",
        "fda approval": "موافقة دوائية",
        "earnings": "نتائج مالية",
    }
    label = categories.get(category.casefold(), category)
    lines = [
        ui.title("📰", "خبر جوهري"),
        ui.subject(_safe(row.get("symbol"), 20)),
        "",
        ui.field("التصنيف الآلي", _safe(label, 100)),
        ui.line(f"{icon} تقدير آلي {score:+.0f} ({direction})"),
        "",
        ui.field("المصدر", _safe(row.get("source"), 90)),
        ui.field("تاريخ الحدث", _safe(row.get("event_date"), 24)),
    ]
    form = str(row.get("form") or "").strip()
    if form:
        lines.append(ui.field("النموذج", ui.code(form[:60])))
    headline = _safe(row.get("headline"), 180)
    if headline:
        lines.extend(["", ui.field("عنوان المصدر", headline)])
    url = str(row.get("url") or "").strip()
    if url.startswith("https://"):
        lines.append(f'<a href="{html.escape(url, quote=True)}">فتح الوثيقة الأصلية</a>')
    lines.extend(["", ui.note("التصنيف آلي غير مؤكد؛ لا يثبت الأثر السعري ولا يعد توصية.")])
    return "\n".join(lines)


def send_news(frame: pd.DataFrame, state: dict[str, Any]) -> int:
    if frame is None or frame.empty:
        state.update({"last_run_at": datetime.now(timezone.utc).isoformat(), "last_sent_count": 0})
        return 0

    minimum = abs(_number(os.getenv("NEWS_ALERT_MIN_ABS_SCORE", "15"), 15.0))
    maximum = max(1, min(10, int(_number(os.getenv("NEWS_ALERT_MAX_PER_RUN", "5"), 5))))
    sent_map = state.setdefault("sent", {})
    if not isinstance(sent_map, dict):
        sent_map = {}
        state["sent"] = sent_map

    candidates = frame[pd.to_numeric(frame.get("score"), errors="coerce").abs() >= minimum].copy()
    if candidates.empty:
        state.update({"last_run_at": datetime.now(timezone.utc).isoformat(), "last_sent_count": 0, "minimum_abs_score": minimum})
        return 0

    candidates["abs_score"] = pd.to_numeric(candidates["score"], errors="coerce").abs()
    candidates = candidates.sort_values(["abs_score", "event_date"], ascending=[False, False])

    sent = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    for _, row in candidates.iterrows():
        if sent >= maximum:
            break
        fp = _fingerprint(row)
        if fp in sent_map:
            continue
        result = send_html_message(_format(row))
        sent_map[fp] = {
            "sent_at": now_iso,
            "message_id": getattr(result, "message_id", None),
            "symbol": str(row.get("symbol") or ""),
            "headline": str(row.get("headline") or "")[:240],
        }
        sent += 1

    # Bound the persisted dedupe registry.
    if len(sent_map) > 1200:
        ordered = sorted(
            sent_map.items(),
            key=lambda item: str(item[1].get("sent_at") if isinstance(item[1], dict) else ""),
            reverse=True,
        )[:900]
        state["sent"] = dict(ordered)

    state.update(
        {
            "last_run_at": now_iso,
            "last_sent_count": sent,
            "minimum_abs_score": minimum,
            "state_schema": "material_news_registry_v1",
        }
    )
    return sent


def main() -> None:
    parser = argparse.ArgumentParser(description="Send deduplicated material company/catalyst alerts to BLACK BOX Telegram")
    parser.add_argument("--universe", default="data/universe.txt")
    parser.add_argument("--state", default="data/live/sniper_news_alert_state.json")
    parser.add_argument("--lookback-days", type=int, default=3)
    parser.add_argument("--max-symbols", type=int, default=120)
    args = parser.parse_args()

    settings = Settings()
    settings.validate()
    configured = load_universe(args.universe)
    limit = max(20, min(args.max_symbols, settings.max_universe_size))

    # Rotate across OCC's official optionable-underlying directory so the news
    # watcher is not permanently limited to a hand-maintained watchlist. A small
    # liquid/configured core is repeated every run; the remainder is a deterministic
    # 15-minute shard that advances through the official universe.
    universe_builder = IndependentOptionableUniverse(user_agent=settings.sec_user_agent)
    official, _, _, occ_errors, cache_used = universe_builder.fetch_official()
    non_company_roots = {"SPX", "VIX", "NDX", "RUT"}
    official = [symbol for symbol in official if symbol not in non_company_roots]

    priority = []
    seen = set()
    for symbol in configured:
        symbol = str(symbol).strip().upper()
        if symbol and symbol not in seen and symbol not in non_company_roots:
            priority.append(symbol)
            seen.add(symbol)

    pool = official or priority
    if not pool:
        raise RuntimeError("News watch universe is empty")

    core_count = min(24, max(8, limit // 4), len(priority))
    core = priority[:core_count]
    shard_size = max(1, limit - len(core))
    # One shard per 15-minute slot. With ~100 symbols/run the watcher can cycle
    # through several thousand OCC-optionable underlyings during an extended day.
    slot = int(datetime.now(timezone.utc).timestamp() // (15 * 60))
    start = (slot * shard_size) % len(pool)
    rotated = pool[start:] + pool[:start]
    symbols = []
    selected = set()
    for symbol in [*core, *rotated]:
        if symbol in selected:
            continue
        selected.add(symbol)
        symbols.append(symbol)
        if len(symbols) >= limit:
            break

    frame = CatalystScanner(settings).scan(symbols, lookback_days=max(1, args.lookback_days))
    state_path = Path(args.state)
    state = _load(state_path)
    try:
        sent = send_news(frame, state)
    finally:
        _save(state_path, state)
    print(
        f"Material news sender: symbols={len(symbols)} events={len(frame)} sent={sent} "
        f"official_occ={bool(official)} cache={cache_used} occ_errors={len(occ_errors)}"
    )


if __name__ == "__main__":
    main()
