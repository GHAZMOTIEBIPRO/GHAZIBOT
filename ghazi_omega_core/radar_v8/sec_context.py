"""Bounded, owner-private SEC context for the existing under-$20 scanner."""
from __future__ import annotations

import json
import os
import time
from datetime import date, timedelta
from urllib.request import Request, build_opener, HTTPRedirectHandler

from ..filing_context import assess, supply_profile, WINDOW_DAYS

MAP_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
LIMIT = 8
MAX_BYTES = 20_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_json(url, agent):
    # The caller supplies only fixed SEC endpoints; no broker credentials.
    request = Request(url, headers={"User-Agent": agent, "Accept": "application/json"})
    with build_opener(NoRedirect()).open(request, timeout=8) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("SEC response too large")
    return json.loads(raw)


def _cik(value):
    if isinstance(value, bool) or not str(value).isdigit():
        raise ValueError("Invalid CIK")
    n = int(value)
    if not 0 < n < 10**10:
        raise ValueError("Invalid CIK")
    return n


def ticker_index(payload):
    fields, rows = payload["fields"], payload["data"]
    if not isinstance(fields, list) or not isinstance(rows, list):
        raise ValueError("Invalid SEC ticker map")
    si, ci = fields.index("ticker"), fields.index("cik")
    found = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != len(fields):
            raise ValueError("Invalid SEC ticker row")
        symbol = row[si]
        if not isinstance(symbol, str) or not symbol:
            continue
        found.setdefault(symbol.upper(), set()).add(_cik(row[ci]))
    return {s: next(iter(ids)) for s, ids in found.items() if len(ids)==1}


def _valid_date(value):
    return isinstance(value, str) and date.fromisoformat(value).isoformat() == value


def validated_submissions(payload, cik, as_of):
    if _cik(payload["cik"]) != cik:
        raise ValueError("SEC CIK mismatch")
    recent = payload["filings"]["recent"]
    fields = [recent[k] for k in ("form", "filingDate", "items", "accessionNumber")]
    if not all(isinstance(x, list) for x in fields) or len({len(x) for x in fields}) != 1:
        raise ValueError("Incomplete filing rows")
    if not all(isinstance(v, str) for x in fields for v in x) or not all(
            _valid_date(v) and date.fromisoformat(v) <= as_of for v in fields[1]):
        raise ValueError("Invalid filing dates")
    # The recent list may not reach the lookback boundary for very active issuers.
    # A lack of evidence is not a clean 180-day history unless the window is covered.
    older = payload["filings"]["files"]
    if not isinstance(older, list):
        raise ValueError("Invalid filing history manifest")
    complete = not older or bool(fields[1]) and min(fields[1]) <= (as_of-timedelta(days=WINDOW_DAYS)).isoformat()
    return payload, complete


def validated_facts(payload, cik, as_of):
    if _cik(payload["cik"]) != cik or not isinstance(payload["facts"], dict):
        raise ValueError("Invalid SEC company facts")
    # Validate only the fields we consume; absent facts remain unknown.
    dei = payload["facts"].get("dei", {})
    if not isinstance(dei, dict):
        raise ValueError("Invalid DEI facts")
    cleaned = {}
    for name, unit in (("EntityCommonStockSharesOutstanding", "shares"), ("EntityPublicFloat", "USD")):
        if name not in dei:
            continue
        points = dei[name]["units"].get(unit, [])
        if not isinstance(points, list):
            raise ValueError("Invalid SEC facts rows")
        valid = []
        for point in points:
            if not isinstance(point, dict):
                raise ValueError("Invalid SEC fact")
            if not point.get("filed") or not point.get("end"):
                continue  # undated is unknown, never silently current
            if not _valid_date(point["filed"]) or not _valid_date(point["end"]):
                raise ValueError("Invalid SEC facts dates")
            if point["end"] <= point["filed"] <= as_of.isoformat():
                valid.append(point)
        cleaned[name] = {"units": {unit: valid}}
    return {"facts": {"dei": cleaned}}


def attach(rows, as_of, *, get=get_json, sleep=time.sleep, user_agent=None):
    """Enrich at most eight already identified candidates; never a signal gate."""
    selected = [r for r in rows if r.get("preliminary_momentum_watch") is True][:LIMIT]
    summary = {"status": "NO_PRELIMINARY_CANDIDATES",
               "eligible": sum(r.get("preliminary_momentum_watch") is True for r in rows),
               "limit": LIMIT, "requests": 0, "identity_matches": 0,
               "submissions_verified": 0, "facts_verified": 0,
               "complete_filing_windows": 0, "halt_or_float_verified": False,
               "catalyst_verified": False, "private": True}
    for row in selected:
        row["sec_context_status"] = "NOT_FETCHED"
    if not selected:
        return summary
    agent = os.environ.get("SEC_USER_AGENT", "") if user_agent is None else user_agent
    if not agent or "@" not in agent or "\r" in agent or "\n" in agent:
        summary["status"] = "BLOCKED_NO_SEC_IDENTITY"
        return summary

    blocked = False

    def request(url):
        nonlocal blocked
        if blocked:
            return None
        if summary["requests"]:
            sleep(.35)
        summary["requests"] += 1
        try:
            return get(url, agent)
        except Exception as exc:
            if getattr(exc, "code", None) in (403, 429):
                blocked = True
            return None

    try:
        mapping = ticker_index(request(MAP_URL))
    except (TypeError, KeyError, ValueError):
        summary["status"] = "SEC_ACCESS_BLOCKED" if blocked else "TICKER_MAP_UNAVAILABLE"
        return summary
    for row in selected:
        if blocked:
            row["sec_context_status"] = "SEC_ACCESS_BLOCKED"
            continue
        cik = mapping.get(row["symbol"])
        if cik is None:
            row["sec_context_status"] = "NO_UNAMBIGUOUS_SEC_CIK"
            continue
        summary["identity_matches"] += 1
        submissions = facts = None
        complete = False
        try:
            submissions, complete = validated_submissions(request(SUBMISSIONS.format(cik=cik)), cik, as_of)
            summary["submissions_verified"] += 1
            summary["complete_filing_windows"] += int(complete)
        except (TypeError, KeyError, ValueError, AttributeError):
            pass
        try:
            facts = validated_facts(request(FACTS.format(cik=cik)), cik, as_of)
            summary["facts_verified"] += 1
        except (TypeError, KeyError, ValueError, AttributeError):
            pass
        risk = assess(submissions, facts, as_of=as_of)
        if not complete and risk["dilution"] == "NO_RELEVANT_FILING_FOUND_180D":
            risk["dilution"] = "UNKNOWN"
        row["sec_context_status"] = ("VERIFIED_CONTEXT" if submissions is not None and facts is not None and complete
                                     else "PARTIAL_CONTEXT" if submissions is not None or facts is not None else
                                     "SEC_ACCESS_BLOCKED" if blocked else "UNAVAILABLE")
        row["sec_filing_window_complete"] = complete
        row["sec_risk"] = risk
        row["supply_context"] = supply_profile(risk, row.get("price"), as_of=as_of)
    summary["status"] = "SEC_ACCESS_BLOCKED" if blocked else "BOUNDED_CONTEXT_ATTEMPTED"
    return summary
