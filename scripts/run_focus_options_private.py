"""Opt-in, private Alpaca Basic research collector for GHAZI CORE Ω.

Default: no network calls, no public price output, no Telegram price sharing.
Owner-supplied Alpaca account keys and acknowledged provider terms required.
Fetches IEX completed 5m/daily, indicative option chain and dated contract OI.
Only *non-price* health metadata is written; observations remain in process RAM.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

from options_radar.core_options_strategy import OCC, evaluate, number, ohlcv
from options_radar.focus_universe import FOCUS_STOCKS
from ghazi_omega_core.radar_v8.master import standard_contract
from ghazi_omega_core.quant_engine import analyse as omega_analyse, underlying_watch
from options_radar.structure_liquidity_shadow import analyze as market_structure_shadow

NY = ZoneInfo("America/New_York")
FOCUS = ("SPY", "QQQ", *FOCUS_STOCKS)
MARKET = "https://data.alpaca.markets"
TRADING = "https://paper-api.alpaca.markets"
NO_DATA = "BLOCKED_NO_INTERNAL_ENTITLEMENT"


def _authorized() -> bool:
    consent = os.getenv("DATA_TERMS_CONFIRMED", "")
    return (os.getenv("ALPACA_INTERNAL_DATA_USE_AUTHORIZED") == "true"
            and "alpaca" in {x.strip().lower() for x in consent.split(",")}
            and bool(os.getenv("ALPACA_API_KEY", "").strip())
            and bool(os.getenv("ALPACA_SECRET_KEY", "").strip()))


def _request_page(session: Any, host: str, endpoint: str, *,
                  query: dict[str, Any], key: str, secret: str) -> dict:
    """Bounded provider request; never print URLs, credentials or quote data."""
    if host not in (MARKET, TRADING) or not endpoint.startswith("/"):
        return {}
    try:
        result = session.get(
            host + endpoint, params=query,
            headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
            timeout=12, allow_redirects=False,
        )
        if result.status_code != 200 or len(result.content) > 2_500_000:
            return {}
        payload = result.json()
        return payload if isinstance(payload, dict) else {}
    except (requests.RequestException, ValueError, TypeError):
        return {}


def _request(session: Any, host: str, endpoint: str, *,
             query: dict[str, Any], key: str, secret: str) -> dict:
    """Require a complete single-page response for completed historical bars."""
    payload = _request_page(session, host, endpoint, query=query, key=key, secret=secret)
    return {} if payload.get("next_page_token") else payload


def _collect_pages(session: Any, host: str, endpoint: str, *,
                   query: dict[str, Any], key: str, secret: str,
                   field: str, max_pages: int = 3) -> dict:
    """Assemble a complete bounded snapshot/contract set or reject it entirely.

    Providers paginate even when limit=1000. An incomplete chain must not
    silently become a gamma wall or a missing-liquidity conclusion.
    """
    if field not in ("snapshots", "option_contracts") or max_pages < 1:
        return {}
    data: dict[str, Any] | list[Any] = {} if field == "snapshots" else []
    seen_tokens: set[str] = set()
    cursor = ""
    for _ in range(max_pages):
        params = dict(query)
        if cursor:
            params["page_token"] = cursor
        page = _request_page(session, host, endpoint, query=params,
                             key=key, secret=secret)
        rows = page.get(field)
        if not isinstance(rows, dict if field == "snapshots" else list):
            return {}
        if field == "snapshots":
            if set(rows).intersection(data):
                return {}
            data.update(rows)
        else:
            data.extend(rows)
        following = page.get("next_page_token")
        if not following:
            return {field: data, "pages": len(seen_tokens) + 1, "complete": True}
        if not isinstance(following, str) or following in seen_tokens:
            return {}
        seen_tokens.add(following)
        cursor = following
    # A provider that still has pages after the cap is not full coverage.
    return {}


def _bars(session: Any, symbol: str, *, minute: bool, now: datetime,
          key: str, secret: str) -> list[dict]:
    days = 6 if minute else 35
    latest = now - timedelta(minutes=20)
    result = _request(
        session, MARKET, f"/v2/stocks/{symbol}/bars",
        query={"timeframe": "5Min" if minute else "1Day",
               "start": (now - timedelta(days=days)).isoformat(),
               "end": latest.isoformat(),
               "feed": "iex", "adjustment": "raw", "sort": "asc", "limit": 10000},
        key=key, secret=secret)
    if result.get("symbol") != symbol:
        return []
    data = result.get("bars", [])
    return data if isinstance(data, list) else []


def _chain(session: Any, symbol: str, *, spot: float, now: datetime,
           key: str, secret: str) -> list[dict]:
    # Only search a defined strike/DTE neighborhood; no chain-exhaustiveness claim.
    today = now.astimezone(NY).date()
    expiry_end = today + timedelta(days=7 if symbol in ("SPY", "QQQ") else 21)
    query = {"feed": "indicative", "expiration_date_gte": (today + timedelta(days=1)).isoformat(),
             "expiration_date_lte": expiry_end.isoformat(),
             "strike_price_gte": round(spot * .95, 2),
             "strike_price_lte": round(spot * 1.05, 2), "limit": 1000}
    snapshots = _collect_pages(
        session, MARKET, f"/v1beta1/options/snapshots/{symbol}",
        query=query, key=key, secret=secret, field="snapshots")
    if not snapshots.get("snapshots"):
        return []
    listings = _collect_pages(
        session, TRADING, "/v2/options/contracts",
        query={"underlying_symbols": symbol, "status": "active", "show_deliverables": "true",
               "expiration_date_gte": query["expiration_date_gte"],
               "expiration_date_lte": query["expiration_date_lte"],
               "strike_price_gte": query["strike_price_gte"],
               "strike_price_lte": query["strike_price_lte"],
               "limit": 1000}, key=key, secret=secret, field="option_contracts")
    snapshot_rows = snapshots.get("snapshots", {})
    contracts = listings.get("option_contracts", [])
    if not isinstance(snapshot_rows, dict) or not isinstance(contracts, list):
        return []
    by_code = {str(c.get("symbol")): c for c in contracts if isinstance(c, dict)}
    if len(by_code) != len(contracts):
        return []
    combined = []
    for contract, snapshot in snapshot_rows.items():
        if not isinstance(snapshot, dict) or contract not in by_code:
            continue
        meta = by_code[contract]
        if not standard_contract(meta, symbol, contract, now):
            continue
        if "latestQuote" in snapshot and "latest_quote" in snapshot:
            continue
        quote = snapshot.get("latest_quote")
        if "latestQuote" in snapshot:
            raw = snapshot["latestQuote"]
            quote = ({name: raw.get(field) for name, field in (
                ("timestamp", "t"), ("bid_price", "bp"), ("ask_price", "ap"),
                ("bid_size", "bs"), ("ask_size", "as"))} if isinstance(raw, dict) else None)
        g = snapshot.get("greeks") if isinstance(snapshot.get("greeks"), dict) else {}
        combined.append({
            "symbol": contract, "type": meta.get("type"),
            "strike": number(meta.get("strike_price")),
            "expiration": meta.get("expiration_date"),
            "open_interest": number(meta.get("open_interest")),
            "open_interest_date": meta.get("open_interest_date"),
            "delta": number(g.get("delta")), "gamma": number(g.get("gamma")),
            "implied_volatility": number(snapshot.get("impliedVolatility", snapshot.get("implied_volatility"))),
            "latest_quote": quote,
            # Latest trade size is NOT daily contract volume.
            "volume": None,
        })
    return combined


def _completed_option_history(
    session: Any, contract: str, *, now: datetime, key: str, secret: str,
) -> dict[str, Any]:
    """Only actual completed delayed OPRA-derived 5-minute bars, never indicative quotes.

    This source does not measure all today's exchange sweeps, and observed
    volume is a PARTIAL sum over returned completed bars, not official daily
    contract volume. Nothing from here enters the public runtime vault.
    """
    if not OCC.fullmatch(contract) or now.tzinfo is None:
        return {"status": "INVALID_OCC_IDENTITY", "bar_count": 0}
    cutoff = now.astimezone(timezone.utc) - timedelta(minutes=20)
    response = _request(
        session, MARKET, "/v1beta1/options/bars",
        query={"symbols": contract, "timeframe": "5Min",
               "start": (cutoff - timedelta(days=3)).isoformat(),
               "end": cutoff.isoformat(), "sort": "asc", "limit": 1000},
        key=key, secret=secret,
    )
    raw = response.get("bars")
    if not isinstance(raw, dict) or set(raw) != {contract}:
        return {"status": "NO_VERIFIED_DELAYED_OPTION_BARS", "bar_count": 0}
    # At least a 15-minute historical delay in the Basic entitlement,
    # plus an independent 5-minute fully-completed-candle check.
    bars = ohlcv(raw[contract], now=now - timedelta(minutes=15), minutes=5)
    if not bars:
        return {"status": "NO_VERIFIED_DELAYED_OPTION_BARS", "bar_count": 0}
    latest = bars[-1]
    session_day = latest["time"].astimezone(NY).date()
    same_session = [bar for bar in bars if bar["time"].astimezone(NY).date() == session_day]
    return {
        "status": "VERIFIED_DELAYED_OPTION_OHLCV",
        "bar_count": len(bars),
        "latest_session_coverage_partial": True,
        "last_completed_bar_end": (latest["time"] + timedelta(minutes=5)).isoformat(),
        "last_delayed_close": latest["close"],
        "latest_session_observed_bar_count": len(same_session),
        "latest_session_observed_volume_partial": int(
            sum(x["volume"] for x in same_session)),
        "execution_eligible": False, "market_data_rights": "PRIVATE_INTERNAL_ONLY",
    }


def run(*, now: datetime | None = None, session: Any = requests) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    stamp = now.astimezone(timezone.utc).isoformat()
    result: dict[str, Any] = {
        "schema": "ghazi.focus_private_probe.v1", "generated_at": stamp,
        "status": NO_DATA, "source_family": "alpaca",
        "source_feeds": ["IEX_PARTIAL_EXCHANGE", "INDICATIVE_MODIFIED_OPTION_QUOTES"],
        "public_redistribution_allowed": False, "execution_authority": False,
        "index_cash_supported": False, "etf_proxies": {"SPX": "SPY", "NDX": "QQQ"},
        "symbols_requested": list(FOCUS), "completed": 0, "research_watches": 0,
        "eligible_execution_signals": 0, "no_data": 0, "by_symbol": {},
        "underlying_research_watches": 0, "underlying_aligned_watches": 0,
        "no_prices_or_keys_in_output": True,
    }
    if not _authorized():
        result["blocker"] = (
            "INTERNAL_USE_NOT_CONFIRMED" if os.getenv("ALPACA_INTERNAL_DATA_USE_AUTHORIZED") != "true"
            else "TERMS_NOT_CONFIRMED" if "alpaca" not in {
                item.strip().lower() for item in os.getenv("DATA_TERMS_CONFIRMED", "").split(",")}
            else "CREDENTIALS_MISSING")
        return result
    result["status"] = "PRIVATE_RESEARCH_SCAN"
    key, secret = os.getenv("ALPACA_API_KEY", "").strip(), os.getenv("ALPACA_SECRET_KEY", "").strip()
    private_cards: list[dict[str, Any]] = []
    option_history_requests = 0
    for symbol in FOCUS:
        daily = _bars(session, symbol, minute=False, now=now, key=key, secret=secret)
        intraday = _bars(session, symbol, minute=True, now=now, key=key, secret=secret)
        # Only use a source-validated NY-session, finished IEX candle as
        # strike-search reference. Raw list tails can contain after-hours or
        # incomplete candles and are not execution-price observations.
        session_bars = ohlcv(intraday, now=now - timedelta(minutes=15), minutes=5)
        session_day = now.astimezone(NY).date()
        matching = [bar for bar in session_bars
                    if bar["time"].astimezone(NY).date() == session_day]
        spot = matching[-1]["close"] if matching else None
        chain = (_chain(session, symbol, spot=spot, now=now, key=key, secret=secret)
                 if spot is not None and spot > 0 else [])
        plan = evaluate(symbol, daily=daily, bars5=intraday,
                        chain=chain, now=now, feed="indicative")
        # Reuse authorized IEX bars without a new provider call or public quote.
        structure = market_structure_shadow(
            intraday, now=now - timedelta(minutes=15))
        # Completed delayed IEX bars are research only, never realtime quotes.
        omega = omega_analyse(session_bars)
        technical = plan["technical"]
        underlying = underlying_watch(technical, structure, now)
        result["underlying_research_watches"] += int(underlying["direction"] in ("CALL","PUT"))
        result["underlying_aligned_watches"] += int(underlying["aligned_5m_15m"])
        entry = {"technical_status": technical["status"],
                 "technical_decision": technical["decision"],
                 "omega_quant_status": omega["status"],
                 "underlying_watch": underlying,
                 "omega_quant_research_only": True,
                 "omega_quant_feed": "IEX_DELAYED_PARTIAL",
                 "contracts_observed": len(chain),
                 "gamma_coverage": plan["gamma"].get("joint_coverage", 0),
                 "gamma_status": plan["gamma"]["status"],
                 "option_status": plan["option"]["status"],
                 "structure_status": structure["status"],
                 "structure_signal": structure["signal"],
                 "trend_5m": structure["trend_5m"],
                 "trend_15m": structure["trend_15m"],
                 "structure_direction": structure["direction"],
                 "structure_research_only": True,
                 "eligible_execution_signals": 0}
        result["by_symbol"][symbol] = entry
        result["completed"] += int(technical["status"] == "RESEARCH_ONLY_IEX")
        result["research_watches"] += int(
            plan["signal_type"] == "WATCH_RESEARCH_ONLY"
            and bool(plan["option"]["candidates"]))
        result["no_data"] += int(technical["status"] != "RESEARCH_ONLY_IEX")
        if (plan["signal_type"] == "WATCH_RESEARCH_ONLY"
                and plan["option"]["candidates"] and option_history_requests < 5):
            candidate = plan["option"]["candidates"][0]
            history = _completed_option_history(
                session, candidate["contract_symbol"], now=now,
                key=key, secret=secret)
            option_history_requests += 1
            entry["historical_option_bars_verified"] = (
                history["status"] == "VERIFIED_DELAYED_OPTION_OHLCV")
            entry["option_historical_bars_observed"] = history["bar_count"]
            if history["status"] == "VERIFIED_DELAYED_OPTION_OHLCV":
                private_cards.append({
                    "symbol": symbol, "direction_research": plan["decision_research"],
                    "levels": technical.get("levels") or {},
                    "contract": candidate["contract_symbol"],
                    "delta": candidate.get("delta"),
                    "gamma": candidate.get("gamma"),
                    "oi_date": next(
                        (item.get("open_interest_date") for item in chain
                         if item.get("symbol") == candidate["contract_symbol"]), None),
                    "history": history,
                })
    # Private detail is for verified personal Telegram only. main() removes
    # the complete list before any file write, log, artifact or public state.
    result["_private_cards"] = private_cards[:5]
    result["historical_option_candle_reads"] = option_history_requests
    result["verified_historical_candle_contracts"] = len(private_cards)
    return result


def owner_report(report: dict[str, Any]) -> str:
    """Only owner-private diagnostic; no market prices or gamma wall values."""
    import html
    status = html.escape(str(report.get("status") or "UNKNOWN"))
    messages = [
        "<b>GHAZI CORE Ω — الاستراتيجية الخاصة</b>",
        "النطاق: SPY / QQQ + TSLA AMD MU NVDA MSFT BABA GOOG GOOGL META",
        "SPX وNDX: يحتاجان مصدر مؤشرات وعقود مستقل؛ صناديق ETF ليست عقودهما.",
        f"حالة المصدر: {status}",
        f"تغطية فنية مكتملة: {int(report.get('completed') or 0)} / {len(FOCUS)}",
        f"متابعة الأصل مستقلة عن وجود عقود: {int(report.get('underlying_research_watches') or 0)}",
        f"متابعة الأصل بتوافق 5م و15م: {int(report.get('underlying_aligned_watches') or 0)}",
        f"عقود مرشحة للمراقبة البحثية: {int(report.get('research_watches') or 0)}",
        "<b>لا توجد توصيات تنفيذ أو أسعار OPRA في هذا التقرير.</b>",
    ]
    for card in (report.get("_private_cards") or [])[:5]:
        info = card.get("history") or {}
        levels = card.get("levels") or {}
        messages.extend([
            "",
            "<b>" + html.escape(str(card["symbol"])) + " "
            + html.escape(str(card["direction_research"])) + " — دراسة فقط</b>",
            "الحدود IEX: يوم سابق H/L " +
            f"{levels.get('previous_day_high', '—')} / {levels.get('previous_day_low', '—')}",
            "OR30 H/L: " + f"{levels.get('opening_range_30m_high', '—')} / "
            f"{levels.get('opening_range_30m_low', '—')}",
            "العقد (ليس توصية): " + html.escape(str(card["contract"])),
            "إغلاق بريميوم تاريخي OPRA متأخر: "
            + str(info.get("last_delayed_close", "—")) + " دولار",
            "آخر شمعة مكتملة: "
            + html.escape(str(info.get("last_completed_bar_end") or "—")),
            "حجم الشموع المتاحة لنفس الجلسة (جزئي وليس حجم اليوم الكامل): "
            + str(info.get("latest_session_observed_volume_partial", "—")),
            "دلتا/قاما إرشادية: " + f"{card.get('delta')} / {card.get('gamma')}"
            + " | تاريخ OI: " + html.escape(str(card.get("oi_date") or "غير متاح")),
        ])
    for symbol, item in (report.get("by_symbol") or {}).items():
        if not isinstance(item, dict):
            continue
        watch = item.get("underlying_watch") or {}
        if not isinstance(watch,dict):
            watch = {}
        side = str(watch.get("direction") or "WAIT")
        if side not in ("CALL", "PUT", "WAIT"):
            side = "WAIT"
        structure = str(item.get("structure_signal") or "WAIT")
        safe_structures = {
            "HIGH_SWEEP_PRICE_PROXY": "سحب علوي محتمل",
            "LOW_SWEEP_PRICE_PROXY": "سحب سفلي محتمل",
            "HIGH_SWEEP_THEN_DOWN_STRUCTURAL_BREAK": "سحب علوي ثم كسر هيكل هابط",
            "LOW_SWEEP_THEN_UP_STRUCTURAL_BREAK": "سحب سفلي ثم كسر هيكل صاعد",
            "WAIT": "لا تأكيد هيكل حديث",
        }
        structural = safe_structures.get(structure, "بحث فني غير حاسم")
        five = str(item.get("trend_5m") or "INSUFFICIENT")
        fifteen = str(item.get("trend_15m") or "INSUFFICIENT")
        messages.append(
            f"{html.escape(str(symbol))}: {side} (IEX متأخر؛ بحثي)؛ "
            f"{html.escape(structural)}؛ اتجاه 5م/15م: "
            f"{html.escape(five)}/{html.escape(fifteen)}")
    return "\n".join(messages)


def deliver_owner_status(report: dict[str, Any]) -> str:
    """Send only through the repo's existing owner-chat identity/rights gate."""
    if report.get("status") != "PRIVATE_RESEARCH_SCAN":
        return "NOT_AUTHORIZED_OR_NOT_RUN"
    from options_radar.output_policy import deliver_private
    from scripts.telegram_transport import get_chat, send_html_message
    return deliver_private(
        owner_report(report), sources=["alpaca_iex", "alpaca_indicative_options"],
        env=os.environ, get_chat=get_chat,
        send=lambda body, chat: send_html_message(body, chat_id=chat),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path,
                        default=Path("data/live/focus_private_strategy_health.json"))
    args = parser.parse_args()
    result = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # This is metadata only; never save raw OHLC, chain or option quote.
    temp = args.output.with_suffix(".tmp")
    public_safe = dict(result)
    public_safe.pop("_private_cards", None)
    temp.write_text(json.dumps(public_safe, ensure_ascii=False, allow_nan=False),
                    encoding="utf-8")
    temp.replace(args.output)
    delivery = deliver_owner_status(result) if os.getenv(
        "ALPACA_PRIVATE_ALERTS_AUTHORIZED") == "true" else "PRIVATE_SEND_NOT_AUTHORIZED"
    print("GHAZI CORE Omega private owner delivery:", delivery)
    print("GHAZI CORE Omega private scan:", result["status"],
          "blocker=", result.get("blocker", "NONE"),
          "completed=", result["completed"],
          "research_watches=", result["research_watches"],
          "execution_signals=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
