from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

import requests

from .settings import Settings
from .source_permissions import allowed

LOGGER = logging.getLogger(__name__)
TREASURY_XML = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
FRED_OBSERVATIONS = "https://api.stlouisfed.org/fred/series/observations"
CFTC_TFF = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"

TREASURY_FIELDS = {
    "BC_3MONTH": "treasury_3m",
    "BC_2YEAR": "treasury_2y",
    "BC_10YEAR": "treasury_10y",
    "BC_30YEAR": "treasury_30y",
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def fetch_treasury_curve(now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    rollover = now.month == 1 and now.day <= 7
    rows = _treasury_rows(now.year, allow_empty=rollover)
    if not rows and rollover:
        rows = _treasury_rows(now.year - 1)
        rows = [r for r in rows if 0 < (now.date()-datetime.fromisoformat(r["date"]).date()).days <= 7]
        for row in rows:
            row["prior_year_fallback"] = True
    return _curve(rows)


def _treasury_rows(year: int, *, allow_empty: bool = False) -> list[dict[str, Any]]:
    response = requests.get(
        TREASURY_XML,
        params={"data": "daily_treasury_yield_curve", "field_tdr_date_value": year},
        timeout=30,
    )
    if allow_empty and getattr(response, "status_code", None) == 404:
        return []
    response.raise_for_status()
    root = ET.fromstring(response.content)
    rows: list[dict[str, Any]] = []
    for entry in root.iter():
        if _local(entry.tag) != "properties":
            continue
        row: dict[str, Any] = {}
        for child in entry:
            key = _local(child.tag)
            text = (child.text or "").strip()
            if not text:
                continue
            if key == "NEW_DATE":
                row["date"] = text
            elif key in TREASURY_FIELDS:
                try:
                    row[TREASURY_FIELDS[key]] = float(text)
                except ValueError:
                    pass
        if row.get("date"):
            rows.append(row)
    return rows


def _curve(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        raise RuntimeError("Treasury XML feed returned no yield-curve rows")
    rows.sort(key=lambda row: str(row.get("date", "")))
    latest = rows[-1]
    two = latest.get("treasury_2y")
    ten = latest.get("treasury_10y")
    three_month = latest.get("treasury_3m")
    latest["curve_10y_2y"] = round(float(ten) - float(two), 4) if ten is not None and two is not None else None
    latest["curve_10y_3m"] = round(float(ten) - float(three_month), 4) if ten is not None and three_month is not None else None
    slope = latest.get("curve_10y_2y")
    latest["curve_state"] = "inverted" if isinstance(slope, (int, float)) and slope < 0 else "normal"
    latest["source"] = "U.S. Treasury Daily Interest Rate XML Feed"
    return latest


def fetch_fred_latest(settings: Settings, series_id: str) -> dict[str, Any]:
    if not settings.fred_api_key or not allowed("fred"):
        return {}
    response = requests.get(
        FRED_OBSERVATIONS,
        params={
            "series_id": series_id,
            "api_key": settings.fred_api_key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": 10,
        },
        timeout=30,
    )
    response.raise_for_status()
    for observation in response.json().get("observations", []):
        value = observation.get("value")
        if value in (None, "."):
            continue
        return {
            "series_id": series_id,
            "date": observation.get("date"),
            "value": float(value),
            "source": "FRED",
        }
    return {}


def fetch_cftc_tff(limit: int = 200, market_contains: str | None = None) -> dict[str, Any]:
    """Fetch CFTC Traders in Financial Futures positioning as context only.

    The CFTC Public Reporting Environment currently allows API access without a
    token for reasonable usage. This feed is weekly positioning context and is
    never allowed to create CALL/PUT direction by itself.
    """
    params: dict[str, Any] = {
        "$limit": max(1, min(int(limit), 1000)),
        "$order": "report_date_as_yyyy_mm_dd DESC",
    }
    if market_contains:
        escaped = market_contains.replace("'", "''")
        params["$where"] = (
            "upper(contract_market_name) like "
            f"upper('%{escaped}%')"
        )
    response = requests.get(CFTC_TFF, params=params, timeout=30)
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list):
        raise RuntimeError("CFTC TFF endpoint returned an unexpected payload")
    latest_report_date = next(
        (
            row.get("report_date_as_yyyy_mm_dd")
            for row in rows
            if isinstance(row, dict) and row.get("report_date_as_yyyy_mm_dd")
        ),
        None,
    )
    return {
        "source": "CFTC Traders in Financial Futures public reporting API",
        "dataset": "gpe5-46if",
        "source_tier": "S_OFFICIAL_CONTEXT",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "latest_report_date": latest_report_date,
        "count": len(rows),
        "rows": rows,
        "context_only": True,
        "directional_signal": False,
        "frequency": "weekly",
    }


def build_macro_context(settings: Settings) -> tuple[dict[str, Any], dict[str, str]]:
    context: dict[str, Any] = {}
    errors: dict[str, str] = {}
    try:
        context["treasury"] = fetch_treasury_curve()
    except Exception as exc:
        errors["treasury"] = str(exc)
        LOGGER.debug("Treasury macro feed failed: %s", exc)
    try:
        context["cftc_tff"] = fetch_cftc_tff(limit=200)
    except Exception as exc:
        errors["cftc_tff"] = str(exc)
        LOGGER.debug("CFTC TFF macro feed failed: %s", exc)
    if settings.fred_api_key:
        for series in ("VIXCLS", "DFF"):
            try:
                value = fetch_fred_latest(settings, series)
                if value:
                    context[series.lower()] = value
            except Exception as exc:
                errors[f"fred:{series}"] = str(exc)
                LOGGER.debug("FRED series %s failed: %s", series, exc)
    return context, errors
