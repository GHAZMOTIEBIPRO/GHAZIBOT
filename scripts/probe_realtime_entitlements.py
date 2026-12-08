"""What the owner's Alpaca account really returns *now* (runtime entitlement, not key presence).

Prints metadata only - HTTP status, counts, feed, the age of the newest quote/trade timestamp in
seconds, whether greeks/IV are present - never a price, size, strike list or contract symbol.

Checks:
- stocks latest snapshot, feed=iex (real-time single venue on the Basic plan)
- stocks latest snapshot, feed=sip (expected refused on Basic: latest SIP is paid)
- option chain snapshots, feed=indicative, for SPY, QQQ (ETF options) and SPX, NDX (index options)
- put-call parity forward quality for the nearest SPXW / NDXP expiry (options_radar.parity_reference):
  status, strikes, dispersion, spread, quote age, and for SPX the ratio to 10 x SPY - never the level
- contract inventory (Trading API) for SPXW / NDXP / SPY under each filter, with the options hunter's own
  completeness flags: counts, root and underlying names, OI dates - never a contract or a value
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

import requests

from options_radar import parity_reference as pr
from options_radar.output_policy import decide

BASE = "https://data.alpaca.markets"


def _age(stamp: Any, now: datetime) -> float | None:
    try:
        t = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return round((now - t).total_seconds(), 1) if t.tzinfo else None


def _get(path: str, params: dict[str, Any], headers: dict[str, str]) -> tuple[int, Any]:
    try:
        r = requests.get(BASE + path, params=params, headers=headers, timeout=20)
    except requests.RequestException as exc:
        return -1, type(exc).__name__
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, None


def stocks(feed: str, headers: dict[str, str], now: datetime) -> dict[str, Any]:
    code, body = _get("/v2/stocks/snapshots", {"symbols": "SPY,QQQ,NVDA", "feed": feed}, headers)
    out: dict[str, Any] = {"http": code}
    if code == 200 and isinstance(body, dict):
        quotes = [_age((v.get("latestQuote") or {}).get("t"), now) for v in body.values() if isinstance(v, dict)]
        trades = [_age((v.get("latestTrade") or {}).get("t"), now) for v in body.values() if isinstance(v, dict)]
        out.update(symbols=len(body), newest_quote_age_s=min((a for a in quotes if a is not None), default=None),
                   newest_trade_age_s=min((a for a in trades if a is not None), default=None))
    return out


def chain(underlying: str, headers: dict[str, str], now: datetime) -> dict[str, Any]:
    code, body = _get(f"/v1beta1/options/snapshots/{underlying}", {"feed": "indicative", "limit": 1000}, headers)
    out: dict[str, Any] = {"http": code}
    if code == 200 and isinstance(body, dict):
        snaps = body.get("snapshots") or {}
        ages = [_age((s.get("latestQuote") or {}).get("t"), now) for s in snaps.values() if isinstance(s, dict)]
        roots = sorted({str(k).rstrip("0123456789CP")[:-6] for k in snaps})  # OCC root only (e.g. SPXW), no strikes
        out.update(contracts_first_page=len(snaps), more_pages=bool(body.get("next_page_token")), roots=roots,
                   with_two_sided_quote=sum(1 for s in snaps.values() if (s.get("latestQuote") or {}).get("bp")
                                            and (s.get("latestQuote") or {}).get("ap")),
                   with_greeks=sum(1 for s in snaps.values() if s.get("greeks")),
                   with_iv=sum(1 for s in snaps.values() if s.get("impliedVolatility") is not None),
                   newest_quote_age_s=min((a for a in ages if a is not None), default=None))
    elif isinstance(body, dict):
        out["message"] = str(body.get("message") or "")[:120]
    return out


def _paged_chain(underlying: str, params: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict]:
    snaps: dict = {}
    token = None
    for _ in range(10):
        query = {**params, "feed": "indicative", "limit": 1000, **({"page_token": token} if token else {})}
        code, body = _get(f"/v1beta1/options/snapshots/{underlying}", query, headers)
        if code != 200 or not isinstance(body, dict):
            return code, snaps
        snaps.update(body.get("snapshots") or {})
        token = body.get("next_page_token")
        if not token:
            break
    return 200, snaps


def parity(underlying: str, root: str, headers: dict[str, str], now: datetime, spy_price: float | None) -> dict:
    """Nearest-expiry parity forward; prints quality metrics and, for SPX, the ratio to 10 x SPY only."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    ny = ZoneInfo("America/New_York")
    start = now.astimezone(ny).date()
    # which filters does the endpoint honour? counts only (first page)
    diag = {}
    for name, params in (("date_gte", {"expiration_date_gte": start.isoformat()}),
                         ("root", {"root_symbol": root}),
                         ("root_date_gte", {"root_symbol": root, "expiration_date_gte": start.isoformat()})):
        code, body = _get(f"/v1beta1/options/snapshots/{underlying}", {**params, "feed": "indicative", "limit": 1000},
                          headers)
        snaps = (body or {}).get("snapshots") or {} if code == 200 and isinstance(body, dict) else {}
        expiries = sorted({str(p["expiry"]) for p in (pr.parse_occ(k) for k in snaps) if p})
        roots = sorted({p["root"] for p in (pr.parse_occ(k) for k in snaps) if p})
        diag[name] = {"http": code, "contracts": len(snaps), "roots": roots, "first_expiries": expiries[:3]}
    code, ranged = _paged_chain(underlying, {"expiration_date_gte": start.isoformat(),
                                             "expiration_date_lte": (start + timedelta(days=10)).isoformat()}, headers)
    hist: dict[str, int] = {}
    for k in ranged:
        p = pr.parse_occ(k)
        if p:
            key = f"{p['root']}:{p['expiry']}"
            hist[key] = hist.get(key, 0) + 1
    diag["range_10d_all_pages"] = {"http": code, "contracts": len(ranged), "root_expiry_counts": hist}
    print("chain filter diagnostic", underlying, json.dumps(diag))
    for offset in range(8):
        expiry = start + timedelta(days=offset)
        if datetime.combine(expiry, datetime.min.time(), ny).replace(hour=16) <= now:
            continue  # this expiry has already settled
        # weeklies are their own underlyings (SPXW, NDXP); root_symbol is not honoured (diagnostic 2026-11-28): filter the date only and pick
        # the root in code (weekly SPXW/NDXP preferred, else the monthly SPX/NDX of that date)
        code, snaps = _paged_chain(underlying, {"expiration_date": expiry.isoformat()}, headers)
        snaps = {k: v for k, v in snaps.items() if (pr.parse_occ(k) or {}).get("expiry") == expiry}
        roots = {(pr.parse_occ(k) or {}).get("root") for k in snaps}
        root = root if root in roots else (underlying if underlying in roots else root)
        if code != 200:
            return {"http": code}
        if snaps:
            close = datetime.combine(expiry, datetime.min.time(), ny).replace(hour=16)
            years = max((close - now).total_seconds(), 0) / (365 * 86400)
            out = pr.implied_forward(snaps, root=root, expiry=expiry, years_to_expiry=years)
            metrics = pr.public_metrics(out)
            if underlying in ("SPX", "SPXW") and out.get("forward") and spy_price:
                # sanity only: SPX forward vs 10 x SPY (SPY tracks SPX/10 less fees and dividends)
                metrics["ratio_to_10x_spy_minus_1_pct"] = round((out["forward"] / (10 * spy_price) - 1) * 100, 3)
            metrics["contracts_in_expiry"] = len(snaps)
            return metrics
    return {"status": "NO_EXPIRY_WITHIN_7_DAYS"}


TRADING = (("paper", "https://paper-api.alpaca.markets"), ("live", "https://api.alpaca.markets"))


def _contracts_page(base: str, params: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    """First page of the Trading API contract inventory: counts, roots, underlyings and OI dates only."""
    try:
        r = requests.get(base + "/v2/options/contracts", params={**params, "limit": 10000}, headers=headers, timeout=25)
    except requests.RequestException as exc:
        return {"http": -1, "error": type(exc).__name__}
    out: dict[str, Any] = {"http": r.status_code}
    try:
        body = r.json()
    except ValueError:
        return out
    if r.status_code == 200 and isinstance(body, dict):
        items = [c for c in body.get("option_contracts") or [] if isinstance(c, dict)]
        out.update(contracts=len(items), more_pages=bool(body.get("next_page_token")),
                   roots=sorted({str(c.get("root_symbol")) for c in items})[:5],
                   underlyings=sorted({str(c.get("underlying_symbol")) for c in items})[:5],
                   with_open_interest=sum(1 for c in items if c.get("open_interest") not in (None, "")),
                   open_interest_dates=sorted({str(c["open_interest_date"]) for c in items
                                               if c.get("open_interest_date")})[-3:])
    elif isinstance(body, dict):
        out["message"] = str(body.get("message") or "")[:120]
    return out


def contracts_inventory(headers: dict[str, str], now: datetime) -> dict[str, Any]:
    """Why the 0DTE gamma says INCOMPLETE_PAGINATION: the hunter's own audit flags for SPXW/NDXP (SPY as the
    control), then the contract endpoint under each filter (by root, by index, by root_symbol). Counts only."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    from scripts import run_options_hunter as hunter

    until = (now.astimezone(ZoneInfo("America/New_York")).date() + timedelta(days=7)).isoformat()
    out: dict[str, Any] = {}
    for root, index in (("SPXW", "SPX"), ("NDXP", "NDX"), ("SPY", None)):
        audit: dict = {}
        snaps, pages = hunter.chain(root, until, headers, audit=audit)
        meta = hunter.open_interest(root, until, headers, audit=audit)
        unmatched: dict[str, int] = {}
        for s in snaps:
            if s not in meta:
                expiry = str((pr.parse_occ(s) or {}).get("expiry"))
                unmatched[expiry] = unmatched.get(expiry, 0) + 1
        row: dict[str, Any] = {"hunter_audit": audit, "snapshot_pages": pages, "snapshots": len(snaps),
                               "contracts": len(meta), "snapshots_with_contract": sum(1 for s in snaps if s in meta),
                               "unmatched_by_expiry": dict(sorted(unmatched.items()))}
        filters = {"underlying=root": {"underlying_symbols": root}, "root_symbol": {"root_symbol": root}}
        if index:
            filters["underlying=index"] = {"underlying_symbols": index}
        for host, base in TRADING:
            for name, params in filters.items():
                row[f"{host}:{name}"] = _contracts_page(base, {**params, "expiration_date_lte": until}, headers)
        out[root] = row
    return out


def main() -> int:
    env = os.environ
    if not decide("alpaca_iex", "fetch", env).allowed or not env.get("ALPACA_API_KEY"):
        print("probe: NOT_AUTHORIZED_OR_NO_KEYS")
        return 0
    headers = {"APCA-API-KEY-ID": env["ALPACA_API_KEY"].strip(), "APCA-API-SECRET-KEY": env["ALPACA_SECRET_KEY"].strip()}
    now = datetime.now(timezone.utc)
    code, snap = _get("/v2/stocks/snapshots", {"symbols": "SPY", "feed": "iex"}, headers)
    spy = ((snap or {}).get("SPY") or {}).get("latestTrade", {}).get("p") if code == 200 else None
    result = {"checked_at": now.isoformat(),
              "stocks_iex_latest": stocks("iex", headers, now), "stocks_sip_latest": stocks("sip", headers, now),
              "options_indicative": {u: chain(u, headers, now) for u in ("SPY", "QQQ", "SPX", "NDX", "SPXW", "NDXP", "XSP")},
              "parity_forward_quality": {"SPXW": parity("SPXW", "SPXW", headers, now, spy),
                                         "NDXP": parity("NDXP", "NDXP", headers, now, None)},
              "contracts_inventory": contracts_inventory(headers, now)}
    text = json.dumps(result, indent=1)
    print("Realtime entitlement probe (metadata only):", text)
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("## Realtime entitlement probe\n\n```json\n" + text + "\n```\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
