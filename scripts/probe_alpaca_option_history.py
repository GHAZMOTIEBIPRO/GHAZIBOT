"""Read-only probe: which historical option data does the owner's Alpaca account actually return?

Log only. Nothing is stored, published or sent. No price, size or contract symbol is printed: each request
reports its HTTP status, the item count, the field names, the first/last DATE and whether a next page exists.
Every request is made once (no retry). A 401/403/451 stops every later Alpaca request: a refusal is an
answer, never something to work around. Nothing is bought; no subscription is changed.

Steps (in order; the OPRA feed is asked last because a refusal there is the expected rights answer):
  docs           the public documentation page (sentences about history depth, feeds, quotes, terms)
  bars_daily     daily bars of an expired 2024 contract (history depth)
  bars_minute    one-minute bars of the same contract on one session (resolution, sparseness)
  trades         historical trades of that contract in one hour
  quotes         historical quotes (bid/ask) of that contract in one hour (may not be offered: 404/400)
  bars_2023      daily bars of a contract that expired before February 2024 (the stated start of history)
  bars_opra      daily bars with feed=opra (subscription-gated)
"""
from __future__ import annotations

import html
import os
import re
import sys
from typing import Any

import requests

DATA = "https://data.alpaca.markets"
DOCS = "https://docs.alpaca.markets/us/docs/historical-option-data"
REFUSED = (401, 403, 451)
# Expired SPY contracts (listed $1 strikes near the money then); labels only are printed, never the symbols.
CONTRACT_2024 = "SPY240315C00510000"
CONTRACT_2023 = "SPY231117C00450000"
KEYWORDS = ("february 2024", "indicative", "opra", "historical", "quotes", "trades", "15 minute", "subscription",
            "redistribut", "display", "store")


def steps() -> list[tuple[str, str, dict[str, Any]]]:
    day = {"start": "2024-03-14T13:30:00Z", "end": "2024-03-14T20:00:00Z"}
    hour = {"start": "2024-03-14T14:00:00Z", "end": "2024-03-14T15:00:00Z"}
    return [
        ("bars_daily", "/v1beta1/options/bars",
         {"symbols": CONTRACT_2024, "timeframe": "1Day", "start": "2024-03-01", "end": "2024-03-16"}),
        ("bars_minute", "/v1beta1/options/bars", {"symbols": CONTRACT_2024, "timeframe": "1Min", "limit": 1000, **day}),
        ("trades", "/v1beta1/options/trades", {"symbols": CONTRACT_2024, "limit": 1000, **hour}),
        ("quotes", "/v1beta1/options/quotes", {"symbols": CONTRACT_2024, "limit": 1000, **hour}),
        ("bars_2023", "/v1beta1/options/bars",
         {"symbols": CONTRACT_2023, "timeframe": "1Day", "start": "2023-11-01", "end": "2023-11-18"}),
        ("bars_opra", "/v1beta1/options/bars",
         {"symbols": CONTRACT_2024, "timeframe": "1Day", "start": "2024-03-01", "end": "2024-03-16", "feed": "opra"}),
    ]


def describe(name: str, status: int, body: Any) -> str:
    """Status, count, field names and first/last date only."""
    if status != 200 or not isinstance(body, dict):
        return f"{name}: HTTP {status}"
    groups = [v for k, v in body.items() if k in ("bars", "trades", "quotes") and isinstance(v, dict)]
    items = [x for g in groups for series in g.values() if isinstance(series, list) for x in series]
    keys = sorted(items[0]) if items and isinstance(items[0], dict) else []
    dates = sorted(str(x.get("t", ""))[:10] for x in items if isinstance(x, dict) and x.get("t"))
    span = f"{dates[0]}..{dates[-1]}" if dates else "none"
    return (f"{name}: HTTP 200 items={len(items)} fields={keys} dates={span} "
            f"next_page={'yes' if body.get('next_page_token') else 'no'}")


def docs_sentences(session: Any) -> list[str]:
    try:
        r = session.get(DOCS, timeout=20, headers={"User-Agent": "research-probe"})
    except requests.RequestException as exc:
        return [f"docs: {type(exc).__name__}"]
    if r.status_code != 200:
        return [f"docs: HTTP {r.status_code}"]
    text = html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", r.text, flags=re.DOTALL))
    text = re.sub(r"\s+", " ", text)
    found = []
    for s in re.split(r"(?<=[.!?])\s+", text):
        if any(k in s.lower() for k in KEYWORDS) and 20 < len(s) < 400 and s not in found:
            found.append(s)
    return [f"docs: {s}" for s in found[:20]] or ["docs: no matching sentence"]


def run(env: dict[str, str], session: Any) -> list[str]:
    out = docs_sentences(session)
    if (env.get("ALPACA_INTERNAL_DATA_USE_AUTHORIZED") or "").strip().lower() != "true":
        return [*out, "alpaca: SKIPPED (no owner attestation ALPACA_INTERNAL_DATA_USE_AUTHORIZED=true)"]
    key, secret = (env.get("ALPACA_API_KEY") or "").strip(), (env.get("ALPACA_SECRET_KEY") or "").strip()
    if not key or not secret:
        return [*out, "alpaca: SKIPPED (keys not configured)"]
    headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
    for name, path, params in steps():
        try:
            r = session.get(DATA + path, params=params, headers=headers, timeout=20)
        except requests.RequestException as exc:
            out.append(f"{name}: {type(exc).__name__} (not retried)")
            continue
        try:
            body = r.json()
        except ValueError:
            body = None
        out.append(describe(name, r.status_code, body))
        if r.status_code in REFUSED:
            out.append(f"alpaca: STOPPED_ON_{r.status_code} at {name}; later steps not requested")
            break
    return out


def main() -> int:
    for line in run(dict(os.environ), requests.Session()):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
