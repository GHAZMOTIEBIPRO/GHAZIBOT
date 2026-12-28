"""SEC MIDAS quarterly market-activity context; never a live signal.

Hidden-order executions refer to covered exchanges, not off-exchange
dark-pool activity, an institution's identity, or its buy/sell intention.
Only quarterly weighted ratios derived from SEC's published archive are
retained. No prices or raw archive are published.
"""
from __future__ import annotations

import csv
import io
import math
import os
import re
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone

SOURCE = "https://www.sec.gov/data-research/sec-markets-data/marketstructuredata-security"
URL = ("https://www.sec.gov/files/opa/data/market-structure/metrics-individual-security/"
       "individual_security_{year}_q{quarter}.zip")
SCHEMA = "ghazi.sec_midas_context.v1"
MAX_ZIP = 40 * 1024 * 1024
MAX_CSV = 180 * 1024 * 1024
MIN_DAYS = 20
MIN_ARCHIVE_DAYS = 50
WATCH = frozenset({
    "SPY", "QQQ", "IWM", "DIA", "AAPL", "MSFT", "NVDA", "AMZN", "GOOG",
    "GOOGL", "META", "TSLA", "AMD", "MU", "AVGO", "NFLX", "PLTR", "BABA",
    "JPM", "COST", "ORCL", "QCOM", "XOM",
})
NOTE = ("Historical exchange aggregates only. Hidden means executions against undisplayed "
        "orders on covered exchanges, not dark-pool volume, institutional intent, or a current market signal.")
# Numerator, denominator, scale, numerator is a subset of denominator.
RATIOS = {
    "hidden_trade_pct": ("Hidden", "TradesForHidden", 100, True),
    "hidden_volume_pct": ("HiddenVol('000)", "TradeVolForHidden('000)", 100, True),
    "odd_lot_trade_pct": ("OddLots", "TradesForOddLots", 100, True),
    "odd_lot_volume_pct": ("OddLotVol('000)", "TradeVolForOddLots('000)", 100, True),
    "lit_trade_to_order_volume_pct": ("LitVol('000)", "OrderVol('000)", 100, False),
    "cancel_to_lit_trade_ratio": ("Cancels", "LitTrades", 1, False),
}
REQUIRED = {"Date", "Ticker", "Security", *(c for a, b, _, _ in RATIOS.values() for c in (a, b))}


def quarter_at(day: date) -> tuple[int, int]:
    """Candidate quarter at least 60 days past its end; avoid premature requests."""
    candidate = day - timedelta(days=60)
    first = candidate.replace(month=((candidate.month - 1) // 3) * 3 + 1, day=1)
    previous = first - timedelta(days=1)
    return previous.year, (previous.month - 1) // 3 + 1


def archive_url(year: int, quarter: int) -> str:
    if not (2012 <= year <= 2100 and 1 <= quarter <= 4):
        raise ValueError("unsupported SEC quarter")
    return URL.format(year=year, quarter=quarter)


def _number(raw):
    try:
        x = float(raw)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and 0 <= x <= 1e14 else None


def parse_zip(raw: bytes, year: int, quarter: int, symbols: set[str] | frozenset[str],
              now: datetime) -> dict:
    """Read the named CSV in memory; fail closed on date/schema surprises."""
    if len(raw) > MAX_ZIP or not symbols or len(symbols) > 100 or now.tzinfo is None:
        raise ValueError("archive/input outside limits")
    source = archive_url(year, quarter)
    selected: dict[tuple[str, str], tuple] = {}
    conflicts: set[tuple[str, str]] = set()
    all_symbols: set[str] = set()
    days: set[str] = set()
    raw_rows = 0
    date_cache: dict[str, date] = {}
    today = now.astimezone(timezone.utc).date()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files = [item for item in z.infolist() if not item.is_dir()]
        if len(files) > 8 or sum(i.file_size for i in files) > MAX_CSV:
            raise ValueError("SEC archive too large")
        csvs = [item for item in files if item.filename == f"q{quarter}_{year}_all.csv"]
        if len(csvs) != 1:
            raise ValueError("unexpected SEC archive contents")
        with z.open(csvs[0]) as f:
            rows = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))
            if not rows.fieldnames or not REQUIRED.issubset(rows.fieldnames) or len(rows.fieldnames) != len(set(rows.fieldnames)):
                raise ValueError("SEC archive schema changed")
            for row in rows:
                raw_rows += 1
                if raw_rows > 2_000_000:
                    raise ValueError("SEC archive row limit")
                ticker, d = row.get("Ticker", ""), row.get("Date", "")
                if not d or not re.fullmatch(r"\d{8}", d):
                    raise ValueError("invalid observation date")
                where = date_cache.get(d)
                if where is None:
                    where = datetime.strptime(d, "%Y%m%d").date()
                    if (where.year != year or (where.month - 1) // 3 + 1 != quarter
                            or where >= today):
                        raise ValueError("observation outside historical quarter")
                    date_cache[d] = where
                if ticker:
                    all_symbols.add(ticker)
                days.add(where.isoformat())
                if ticker not in symbols or row.get("Security") not in ("Stock", "ETF"):
                    continue
                metrics = []
                for top, bottom, _, subset in RATIOS.values():
                    a, b = _number(row.get(top)), _number(row.get(bottom))
                    metrics.append((a, b) if a is not None and b and (not subset or a <= b) else None)
                key = (ticker, where.isoformat())
                value = (row["Security"], *metrics)
                if key in selected and selected[key] != value:
                    conflicts.add(key)
                else:
                    selected[key] = value
    # Require near-quarter coverage; no partial file masquerades as a full
    # quarter. Also report the exact observed dates and number of sessions.
    start = date(year, (quarter - 1) * 3 + 1, 1)
    end = (date(year + 1, 1, 1) if quarter == 4 else date(year, quarter * 3 + 1, 1)) - timedelta(days=1)
    if (len(days) < MIN_ARCHIVE_DAYS or
            date.fromisoformat(min(days)) > start + timedelta(days=7) or
            date.fromisoformat(max(days)) < end - timedelta(days=7)):
        raise ValueError("insufficient archive history")
    rows_out = {}
    for symbol in sorted(symbols):
        observations = [v for k, v in selected.items() if k[0] == symbol and k not in conflicts]
        if len(observations) < MIN_DAYS or len({v[0] for v in observations}) != 1:
            continue
        metrics_out = {}
        for i, (name, (_, _, scale, _)) in enumerate(RATIOS.items(), start=1):
            values = [v[i] for v in observations if v[i] is not None]
            if len(values) < MIN_DAYS:
                continue
            numerator = math.fsum(v[0] for v in values)
            denominator = math.fsum(v[1] for v in values)
            metrics_out[name] = {"value": round(scale * numerator / denominator, 3), "days": len(values)}
        if metrics_out:
            rows_out[symbol] = {"security": observations[0][0], "days": len(observations), "metrics": metrics_out}
    if not rows_out:
        raise ValueError("no covered watch symbols")
    return {
        "schema": SCHEMA, "source": SOURCE, "archive_url": source,
        "quarter": f"{year}Q{quarter}", "first_observation": min(days), "last_observation": max(days),
        "archive_rows": raw_rows, "archive_unique_symbols": len(all_symbols), "archive_days": len(days),
        "selected_symbols": len(rows_out), "conflicting_selected_observations": len(conflicts),
        "retrieved_at": now.isoformat(), "live": False, "scope": "HISTORICAL_EXCHANGE_AGGREGATES",
        "note": NOTE, "symbols": rows_out,
    }


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_archive(year: int, quarter: int, user_agent: str) -> bytes:
    if not user_agent or "@" not in user_agent:
        raise ValueError("SEC_IDENTITY_MISSING")
    request = urllib.request.Request(archive_url(year, quarter), headers={"User-Agent": user_agent})
    opener = urllib.request.build_opener(_NoRedirect())
    with opener.open(request, timeout=30) as response:
        if response.status != 200:
            raise OSError("SEC response unavailable")
        data = response.read(MAX_ZIP + 1)
        if len(data) > MAX_ZIP:
            raise ValueError("SEC archive too large")
        return data


def _previous_data(previous: dict | None, now: datetime) -> dict | None:
    if not isinstance(previous, dict):
        return None
    data = previous.get("data")
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or data.get("live") is not False:
        return None
    try:
        as_of = date.fromisoformat(data["last_observation"])
        retrieved = datetime.fromisoformat(data["retrieved_at"])
        if as_of >= now.date() or retrieved.tzinfo is None or retrieved > now:
            return None
    except (TypeError, KeyError, ValueError):
        return None
    return data


def refresh(now: datetime, previous: dict | None = None, *, fetch=fetch_archive,
            user_agent: str | None = None) -> dict:
    """Reuse validated quarter; after failure, try at most once per week."""
    year, q = quarter_at(now.astimezone(timezone.utc).date())
    target = f"{year}Q{q}"
    old = _previous_data(previous, now)
    if old and old.get("quarter") == target:
        return {"status": "VALIDATED_HISTORICAL", "requested_quarter": target, "data": old}
    if isinstance(previous, dict) and previous.get("requested_quarter") == target:
        try:
            attempted = datetime.fromisoformat(previous["attempted_at"])
            if attempted.tzinfo is not None and 0 <= (now - attempted).total_seconds() < 7 * 86400:
                return {"status": "KEPT_HISTORICAL" if old else "UNAVAILABLE",
                        "requested_quarter": target, "attempted_at": attempted.isoformat(), "data": old}
        except (TypeError, KeyError, ValueError):
            pass
    try:
        raw = fetch(year, q, user_agent if user_agent is not None else os.environ.get("SEC_USER_AGENT", ""))
        data = parse_zip(raw, year, q, WATCH, now)
        return {"status": "VALIDATED_HISTORICAL", "requested_quarter": target, "data": data}
    except (OSError, ValueError, TypeError, zipfile.BadZipFile, csv.Error):
        return {"status": "KEPT_HISTORICAL" if old else "UNAVAILABLE",
                "requested_quarter": target, "attempted_at": now.isoformat(), "data": old}
