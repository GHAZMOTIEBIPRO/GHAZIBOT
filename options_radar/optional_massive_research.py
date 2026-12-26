"""Permission-gated Massive EOD client; NEVER feed public prices or live option orders.

Massive Individual Basic market-data terms may prohibit non-display use and
derived analytics. Credentials alone cannot authorize such uses. This adapter
stays disabled until the operator has documented appropriate permissions.
"""
from __future__ import annotations

import math
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import requests

STOCK_SYMBOL = re.compile(r"^[A-Z][A-Z0-9]{0,5}(?:[.-][A-Z])?$")
OPTION_SYMBOL = re.compile(r"^O:[A-Z]{1,6}\d{6}[CP]\d{8}$")
BASE = "https://api.massive.com"
MAX_CALLS_PER_RUN = 4


def permission_state(*, key: str = "", permitted: bool = False) -> dict[str, Any]:
    if not permitted:
        return {"enabled": False, "reason": "NONDISPLAY_LICENSE_NOT_CONFIRMED",
                "source_family": "polygon_massive", "execution_eligible": False}
    if not key.strip():
        return {"enabled": False, "reason": "API_KEY_NOT_CONFIGURED",
                "source_family": "polygon_massive", "execution_eligible": False}
    return {"enabled": True, "reason": "EXPLICIT_LICENSE_CONFIRMED",
            "source_family": "polygon_massive", "execution_eligible": False}


def from_environment() -> dict[str, Any]:
    """Do not interpret possession of a free key as data-use permission."""
    return permission_state(
        key=os.getenv("MASSIVE_API_KEY", ""),
        permitted=os.getenv("MASSIVE_NONDISPLAY_LICENSE_CONFIRMED") == "true",
    )


def validate_daily_aggregates(payload: Any, ticker: str, *, end_date: date) -> list[dict]:
    if not isinstance(payload, dict) or payload.get("status") != "OK":
        return []
    if payload.get("ticker") != ticker or not isinstance(payload.get("results"), list):
        return []
    results = []
    seen = set()
    for row in payload["results"][:80]:
        if not isinstance(row, dict):
            continue
        stamp = row.get("t")
        if type(stamp) is not int or stamp < 946684800000:
            continue
        session = datetime.fromtimestamp(stamp / 1000, timezone.utc).date()
        prices = [row.get(k) for k in ("o", "h", "l", "c")]
        vol = row.get("v")
        if (session > end_date or session in seen
                or any(type(n) not in (int, float) or not math.isfinite(n) or n <= 0
                       for n in prices)
                or type(vol) not in (int, float) or not math.isfinite(vol) or vol < 0
                or prices[1] < max(prices[0], prices[3], prices[2])
                or prices[2] > min(prices[0], prices[3])):
            continue
        seen.add(session)
        results.append({"date": session.isoformat(), "open": float(prices[0]),
                        "high": float(prices[1]), "low": float(prices[2]),
                        "close": float(prices[3]), "volume": float(vol)})
    return sorted(results, key=lambda x: x["date"])


def fetch_eod(
    ticker: str, *,
    key: str, permitted: bool,
    end_date: date, lookback_days: int = 10,
    session: Any = requests,
) -> dict[str, Any]:
    state = permission_state(key=key, permitted=permitted)
    if not state["enabled"]:
        return {**state, "bars": []}
    allowed = STOCK_SYMBOL.fullmatch(ticker) or OPTION_SYMBOL.fullmatch(ticker)
    if not allowed or not 1 <= lookback_days <= 30:
        return {**state, "enabled": False, "reason": "INVALID_REQUEST", "bars": []}
    from_date = end_date - timedelta(days=lookback_days)
    url = (f"{BASE}/v2/aggs/ticker/{quote(ticker, safe=':')}/range/1/day/"
           f"{from_date.isoformat()}/{end_date.isoformat()}")
    try:
        response = session.get(
            url,
            params={"apiKey": key, "adjusted": "false", "sort": "asc", "limit": "80"},
            timeout=12,
        )
        if getattr(response, "status_code", 0) != 200:
            return {**state, "reason": "PROVIDER_HTTP_FAILURE",
                    "bars": [], "http_status": response.status_code}
        if len(getattr(response, "content", b"")) > 150_000:
            return {**state, "reason": "TOO_LARGE", "bars": []}
        bars = validate_daily_aggregates(response.json(), ticker, end_date=end_date)
        return {**state, "reason": "RESEARCH_BARS" if bars else "INVALID_OR_EMPTY",
                "bars": bars, "internal_only": True, "research_only": True}
    except (requests.RequestException, ValueError, TypeError, OverflowError):
        # Never stringify a request URL or HTTPError: URLs may contain API keys.
        return {**state, "reason": "REQUEST_FAILED", "bars": []}


# A separate route for the owner. An EOD grant is not an intraday grant.
INSTRUMENTS = ("I:NDX", "I:SPX", "QQQ", "SPY")


def completed_sessions(now: datetime):
    """Use the exchange schedule, including holidays, DST and shortened sessions."""
    import exchange_calendars as xcals
    from zoneinfo import ZoneInfo
    if now.tzinfo is None:
        raise ValueError("Timezone required")
    today = now.astimezone(ZoneInfo("America/New_York")).date()
    schedule = xcals.get_calendar("XNYS").schedule
    closed = schedule.loc[str(today-timedelta(days=14)):str(today-timedelta(days=1))].tail(4)
    if len(closed) != 4:
        raise ValueError("Missing calendar")
    return [(r.open.to_pydatetime(), r.close.to_pydatetime()) for r in closed.itertuples()]


def intraday_frames(payload, ticker, sessions):
    """Build aligned frames without imputing missing bars or index volume."""
    import pandas as pd
    if (ticker not in INSTRUMENTS or not isinstance(payload, dict)
            or payload.get("status") != "OK" or payload.get("ticker") != ticker
            or payload.get("next_url") or not isinstance(payload.get("results"), list)
            or len(payload["results"]) > 5000):
        raise ValueError("Invalid history")
    step = timedelta(minutes=5)
    expected = []
    for start, close in sessions:
        if start.tzinfo is None or close.tzinfo is None or start >= close or (close-start) % (step*3):
            raise ValueError("Invalid schedule")
        expected.extend(start + i * step for i in range((close-start)//step))
    if not expected or len(expected) != len(set(expected)):
        raise ValueError("Invalid slots")
    slots = set(expected)
    observed = {}
    for row in payload["results"]:
        if not isinstance(row, dict) or type(row.get("t")) is not int or row["t"] % 300000:
            raise ValueError("Invalid start")
        t = datetime.fromtimestamp(row["t"] // 1000, timezone.utc)
        if t not in slots:
            continue  # includes the isolated closing index print
        values = [row.get(k) for k in ("o", "h", "l", "c")]
        if (t in observed or any(type(x) not in (float, int) or not math.isfinite(x) or x <= 0
                                 for x in values)):
            raise ValueError("Duplicate or invalid bar")
        o, h, low, c = values
        if not low <= min(o, c) <= max(o, c) <= h:
            raise ValueError("Invalid range")
        observed[t] = values
    if set(observed) != slots:
        raise ValueError("Incomplete session")
    five = pd.DataFrame([observed[t] for t in expected], index=pd.DatetimeIndex(expected),
                        columns=["Open", "High", "Low", "Close"])
    quarters = five.groupby(five.index.floor("15min"))
    if not quarters.size().eq(3).all():
        raise ValueError("Partial quarter")
    fifteen = quarters.agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"})
    return five, fifteen


def private_history(env, *, now=None, session=requests):
    """No Alpaca dependency, substitutions, quote exports, or publication."""
    result = {"source_family": "polygon_massive", "scope": "COMPLETED_HISTORY_ONLY",
              "trade_ready": False, "live": False, "routes": {}, "analysis": {}}
    key = env.get("MASSIVE_API_KEY", "").strip()
    state = permission_state(key=key, permitted=env.get("MASSIVE_NONDISPLAY_LICENSE_CONFIRMED") == "true")
    if not state["enabled"]:
        return dict(result, blocked=state["reason"])
    grants = {s.strip() for s in env.get("MASSIVE_INTRADAY_AUTHORIZED_TICKERS", "").split(",")}
    if not grants.intersection(INSTRUMENTS):
        return dict(result, blocked="INTRADAY_SCOPE_NOT_CONFIRMED")
    from scripts.build_index_context import technical
    sessions = completed_sessions(now or datetime.now(timezone.utc))
    first, last = sessions[0][0].date(), sessions[-1][1].date()
    for ticker in INSTRUMENTS[:MAX_CALLS_PER_RUN]:
        if ticker not in grants:
            result["routes"][ticker] = "OUT_OF_SCOPE"
            continue
        url = f"{BASE}/v2/aggs/ticker/{ticker}/range/5/minute/{first}/{last}"
        try:
            response = session.get(url, headers={"Authorization": f"Bearer {key}"},
                                   params={"sort": "asc", "adjusted": "true", "limit": 50000},
                                   timeout=(4, 15), allow_redirects=False)
            status = response.status_code
            if status != 200:
                result["routes"][ticker] = {401:"AUTH_REJECTED", 403:"ACCESS_DENIED",
                                             429:"RATE_LIMITED"}.get(status,"HTTP_ERROR")
                if status in (401, 429):
                    break
                continue
            if len(response.content) > 2_000_000:
                result["routes"][ticker] = "OVERSIZED"
                continue
            payload = response.json()
            if isinstance(payload, dict) and payload.get("status") in ("NOT_ENTITLED", "NOT_AUTHORIZED"):
                result["routes"][ticker] = "ACCESS_DENIED"
                continue
            five, fifteen = intraday_frames(payload, ticker, sessions)
            result["analysis"][ticker] = {
                "kind": "cash_index" if ticker.startswith("I:") else "etf_proxy",
                "completed_through": sessions[-1][1].isoformat(),
                "5m": technical(five, fast=9, slow=21),
                "15m": technical(fifteen, fast=20, slow=50),
                "trade_ready": False, "volume_analysis": False}
            result["routes"][ticker] = "HISTORICAL_ANALYSIS_ONLY"
        except requests.RequestException:
            result["routes"][ticker] = "TRANSPORT_ERROR"
        except (TypeError, ValueError, OverflowError, OSError):
            result["routes"][ticker] = "INVALID_OR_INCOMPLETE"
    return result
