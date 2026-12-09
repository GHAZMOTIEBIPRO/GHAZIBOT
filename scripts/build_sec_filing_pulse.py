"""Bounded, keyless SEC EDGAR issuer filing pulse (research-only).

Unlike generic headlines, each link is grounded in an official ticker->CIK
association and the issuer's own SEC submissions JSON. A filing's *existence*
is verifiable; its impact on a stock price is NEVER inferred from the form.
Do not scrape EDGAR HTML or exceed SEC fair-access.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
# Keep this lightweight SEC workflow independent of options_radar/__init__,
# which imports pandas, TA libraries and optional trade engines.
BULK_MODULE_DIR = ROOT / "options_radar"
if str(BULK_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(BULK_MODULE_DIR))

from sec_bulk_fallback import read_issuer  # noqa: E402
from sec_forms import canonical_form  # noqa: E402

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FALLBACK_TICKER_MAP = "https://raw.githubusercontent.com/jadchaar/sec-cik-mapper/main/mappings/stocks/ticker_to_cik.json"
SUBMISSIONS_BASE = "https://data.sec.gov/submissions/"
MAX_SYMBOLS = 24
MAX_FILINGS = 70
MAX_INSIDER_PER_ISSUER = 3
WATCH_EXTRA = ("RGC", "BNAI", "RKLB", "IONQ", "RGTI", "ASTS", "SOUN")
OFFERING_FORMS = frozenset({
    "S-1", "S-1/A", "S-3", "S-3/A", "F-1", "F-3", "S-4",
    "424B1", "424B2", "424B3", "424B4", "424B5", "424B7",
})
# Form 3/4/5: insider ownership statements filed under the issuer's CIK.
INSIDER_FORMS = frozenset({"3", "4", "5", "4/A"})
FORMS = frozenset({
    "8-K", "8-K/A", "6-K", "10-Q", "10-K", "10-Q/A", "10-K/A",
    "SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A", "425",
}) | OFFERING_FORMS | INSIDER_FORMS
TICKER = re.compile(r"[A-Z][A-Z0-9.\-]{0,8}\Z")
DOCUMENT = re.compile(r"[A-Za-z0-9._-]{1,180}\Z")
ACCESSION = re.compile(r"\d{10}-\d{2}-\d{6}\Z")


def symbols_from_brief(brief: dict, limit: int = MAX_SYMBOLS) -> list[str]:
    stocks = brief.get("stocks") if isinstance(brief.get("stocks"), list) else []
    candidates = []
    for row in stocks:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").strip().upper()
        direction = str(row.get("direction_research") or "")
        volume = row.get("rvol")
        if TICKER.fullmatch(symbol):
            candidates.append((symbol, 1 if direction in {"CALL","UP"} else 0,
                               float(volume) if isinstance(volume,(int,float)) else 0))
    candidates.sort(key=lambda x:(x[1], x[2]),reverse=True)
    result = []
    # Keep compact-capitalization watch symbols even if scanner ranks mega-caps.
    for symbol in (*WATCH_EXTRA, *(x[0] for x in candidates)):
        if symbol not in result and TICKER.fullmatch(symbol):
            result.append(symbol)
        if len(result)>=limit:
            break
    return result


def sec_refusal(exc: Exception) -> str:
    """Host and kind of an SEC failure, without the User-Agent or any content.

    data.sec.gov answers an undeclared tool with "Your Request Originates from
    an Undeclared Automated Tool" (identity); www.sec.gov can answer "Request
    Rate Threshold Exceeded" (rate/IP, seen from shared GitHub runners).
    Neither is retried within a run, and the identity is never changed.
    """
    response = getattr(exc, "response", None)
    url = str(getattr(response, "url", "") or getattr(getattr(exc, "request", None), "url", "") or "")
    host = url.split("/")[2] if url.count("/") >= 2 else "sec"
    if response is None:
        return f"{host}:NETWORK_{type(exc).__name__}"
    code = getattr(response, "status_code", None)
    text = str(getattr(response, "text", "") or "")[:4000]
    if code == 429 or "Request Rate Threshold Exceeded" in text:
        return f"{host}:RATE_LIMITED"
    if "Undeclared Automated Tool" in text:
        return f"{host}:IDENTITY_REFUSED"
    return f"{host}:HTTP_{code}"


def _get(session: Any, url: str, agent: str) -> dict:
    response = session.get(url,headers={
        "User-Agent":agent,
        "Accept":"application/json",
        "Accept-Encoding":"gzip, deflate",
    },timeout=10)
    response.raise_for_status()
    if len(getattr(response,"content",b""))>5_000_000:
        raise ValueError("SEC response exceeds safe size limit")
    data = response.json()
    if not isinstance(data,dict):
        raise ValueError("malformed SEC JSON")
    return data


def ticker_cik_map(payload: dict) -> dict[str,tuple[int,str]]:
    result={}
    for row in payload.values():
        if not isinstance(row,dict):
            continue
        symbol=str(row.get("ticker") or "").upper().strip()
        try:cik=int(row.get("cik_str"))
        except (ValueError,TypeError):continue
        if TICKER.fullmatch(symbol) and cik>0:
            result[symbol]=(cik,str(row.get("title") or symbol)[:125])
    return result


def mirror_ticker_cik_map(payload: dict) -> dict[str,tuple[int,str]]:
    """Third-party 2025 SEC-derived ticker map, CIK verified on SEC itself.

    This is *not* independent SEC confirmation; use only to nominate a CIK.
    Publication requires that fresh data.sec.gov submissions list the ticker.
    """
    result={}
    for symbol,raw_cik in payload.items():
        ticker=str(symbol).upper().strip()
        try:cik=int(raw_cik)
        except (ValueError,TypeError):continue
        if TICKER.fullmatch(ticker) and cik>0:
            result[ticker]=(cik,ticker)
    return result


def candidate_local_cik_map(path: Path | None) -> dict[str, tuple[int, str]]:
    """Local CIKs are *hints*, never authenticated issuer facts.

    The issuer's current SEC submissions JSON must independently include
    the exact ticker before any filing is published. Do not use this path
    to bypass a refused SEC host or an active request cooldown.
    """
    if path is None:
        return {}
    try:
        if not path.is_file() or path.stat().st_size > 40_000:
            return {}
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    result: dict[str, tuple[int, str]] = {}
    for key, val in raw.items():
        symbol = str(key).strip().upper()
        if not TICKER.fullmatch(symbol):
            continue
        try:
            cik = int(val)
        except (TypeError, ValueError):
            continue
        if 0 < cik <= 9999999999:
            result[symbol] = (cik, symbol)
    return result


def _category(form: str) -> str:
    if form in OFFERING_FORMS:
        return "OFFERING_OR_DILUTION_REVIEW"
    if form in {"10-Q","10-K","10-Q/A","10-K/A"}:
        return "EARNINGS_OR_PERIODIC_REPORT_REVIEW"
    if form in INSIDER_FORMS:
        return "INSIDER_TRANSACTION_REVIEW"
    if form in {"8-K","8-K/A","6-K"}:
        return "MATERIAL_EVENT_REVIEW"
    if form == "425":
        return "MERGER_COMMUNICATION_REVIEW"
    return "OWNERSHIP_CHANGE_REVIEW"


def filing_topics(form: str, raw_items: Any) -> tuple[list[str], list[str]]:
    """Describe official form and 8-K item labels, never infer price impact.

    SEC item codes identify disclosure sections. Item 2.02 is *not* an
    earnings surprise or a verified beat, and offering documents do not
    prove any sale or increase in outstanding shares.
    """
    codes: list[str] = []
    if form in {"8-K", "8-K/A"} and isinstance(raw_items, str):
        # SEC submissions 'items' field may contain comma-delimited labels.
        codes = list(dict.fromkeys(re.findall(r"(?<![\d.])\d{1,2}\.\d{2}(?![\d.])", raw_items)))[:16]
    topics: list[str] = []
    if form in {"10-Q", "10-K", "10-Q/A", "10-K/A"}:
        topics.append("PERIODIC_FINANCIAL_REPORT_REVIEW")
    if form in OFFERING_FORMS:
        topics.append("OFFERING_OR_REGISTRATION_TERMS_REVIEW")
    if form in INSIDER_FORMS:
        # The direction (buy/sell) and size are in the form's XML, not here.
        topics.append("INSIDER_OWNERSHIP_STATEMENT_REVIEW")
    if "2.02" in codes:
        topics.append("EARNINGS_RELEASE_REVIEW")
    if "3.02" in codes:
        topics.append("UNREGISTERED_EQUITY_SALE_REVIEW")
    if "1.01" in codes:
        topics.append("MATERIAL_AGREEMENT_REVIEW")
    if "2.01" in codes:
        topics.append("ACQUISITION_OR_DISPOSITION_REVIEW")
    if form in {"S-4", "425"}:
        # Merger registration or business-combination communications.
        topics.append("MERGER_REGISTRATION_REVIEW")
    if form in {"SC 13D", "SC 13D/A"}:
        topics.append("ACTIVIST_STAKE_REVIEW")
    if "2.03" in codes:
        topics.append("DEBT_OBLIGATION_REVIEW")
    if "5.02" in codes:
        topics.append("MANAGEMENT_CHANGE_REVIEW")
    if "3.03" in codes or "5.03" in codes:
        # Reverse splits are disclosed under these items, among other changes.
        topics.append("SHAREHOLDER_RIGHTS_OR_CHARTER_CHANGE_REVIEW")
    if "3.01" in codes:
        topics.append("LISTING_STANDARD_NOTICE_REVIEW")
    return codes, topics


def parse_submissions(symbol: str, cik: int, issuer: str, payload: dict, *,
                      now: datetime, lookback_days: int=14) -> list[dict]:
    # Detect wrong CIK responses rather than associating documents with
    # similarly named issuers / ticker changes.
    try:
        payload_cik=int(payload.get("cik"))
    except (TypeError,ValueError):
        return []
    if payload_cik!=cik:
        return []
    recent=payload.get("filings",{}).get("recent",{})
    if not isinstance(recent,dict):
        return []
    forms=recent.get("form",[])
    dates=recent.get("filingDate",[])
    accessions=recent.get("accessionNumber",[])
    docs=recent.get("primaryDocument",[])
    raw_items=recent.get("items")
    if not all(isinstance(x,list) for x in (forms,dates,accessions,docs)):
        return []
    # Older submissions snapshots can omit items. Never shift index alignment.
    has_items=isinstance(raw_items,list) and len(raw_items)==len(forms)
    values=raw_items if has_items else [""]*len(forms)
    cutoff=now.date()-timedelta(days=max(1,lookback_days))
    rows=[]
    insider_rows=0
    for form,day,acc,doc,items in zip(
        forms[:200],dates[:200],accessions[:200],docs[:200],values[:200]
    ):
        # EDGAR's own name is kept on the row; checks use the old 13D/13G spelling (sec_forms.py).
        kind=canonical_form(form) if isinstance(form,str) else form
        if kind not in FORMS or not isinstance(day,str):
            continue
        if kind in INSIDER_FORMS:
            # Large issuers file dozens of Form 4s; keep the newest few so
            # they cannot crowd material events out of the shared cap.
            if insider_rows>=MAX_INSIDER_PER_ISSUER:
                continue
            insider_rows+=1
        try:filed=date.fromisoformat(day)
        except ValueError:continue
        if not (cutoff<=filed<=now.date()):
            continue
        if not isinstance(acc,str) or not ACCESSION.fullmatch(acc):
            continue
        if not isinstance(doc,str) or not DOCUMENT.fullmatch(doc) or doc in {".",".."}:
            continue
        url=(f"https://www.sec.gov/Archives/edgar/data/{cik}/"
             f"{acc.replace('-','')}/{doc}")
        item_codes, topics=filing_topics(kind,items)
        rows.append({
            "symbol":symbol,"issuer":issuer,"cik":cik,
            "form":form,"filing_date":filed.isoformat(),
            "accession_number":acc,"source_url":url,
            "source":"SEC EDGAR issuer submissions",
            "event_type":_category(kind),
            "eight_k_items":item_codes,
            "eight_k_items_available":bool(has_items and kind in {"8-K","8-K/A"}),
            "event_topics":topics,
            "potential_dilution_review":(
                "OFFERING_OR_REGISTRATION_TERMS_REVIEW" in topics
                or "UNREGISTERED_EQUITY_SALE_REVIEW" in topics),
            "earnings_release_reported": "EARNINGS_RELEASE_REVIEW" in topics,
            "earnings_beat_verified":False,
            "new_shares_issued_verified":False,
            "original_filing_confirmed":True,
            "issuer_cik_mapping_used":True,
            "positive_price_impact_verified":False,
            "price_direction":"UNKNOWN",
            "research_only":True,
        })
    return rows


def _active_refusal_cooldown(previous: dict | None, now: datetime) -> str | None:
    """Persist a bounded official-SEC refusal, not a fabricated lack of filings."""
    if not isinstance(previous, dict) or previous.get("schema") != "ghazi.sec_issuer_pulse.v1":
        return None
    try:
        reported = datetime.fromisoformat(
            str(previous["generated_at"]).replace("Z", "+00:00")
        )
        retry = datetime.fromisoformat(
            str(previous["source_retry_after"]).replace("Z", "+00:00")
        )
        if reported.tzinfo is None or retry.tzinfo is None:
            return None
        if not (timedelta(0) <= now-reported <= timedelta(days=2)):
            return None
        if not (timedelta(0) < retry-now <= timedelta(hours=6)):
            return None
        if previous.get("refusal_reason") not in ("HTTP_403", "HTTP_429"):
            return None
        return retry.astimezone(timezone.utc).isoformat()
    except (KeyError, ValueError, TypeError, OverflowError):
        return None


def collect_local_sec_bulk(brief: dict, *, now: datetime, archive: Path,
                           cik_map_path: Path, max_symbols: int) -> dict:
    """Use only a manually provisioned SEC ZIP. Its download time is unverified.

    A ZIP is not equivalent to a live SEC feed, and the archive's file
    modification time never becomes an observed issuer filing timestamp.
    """
    selected = symbols_from_brief(brief, max_symbols)
    try:
        local = json.loads(cik_map_path.read_text(encoding="utf-8"))
        if not isinstance(local, dict):
            local = {}
    except (OSError, ValueError):
        local = {}
    errors = {}
    rows = []
    inspected = 0
    for symbol in selected:
        value = local.get(symbol)
        try:
            cik = int(value) if isinstance(value, (str, int)) else -1
        except ValueError:
            cik = -1
        payload = read_issuer(archive, cik, symbol)
        if payload is None:
            errors[symbol] = "OFFLINE_ARCHIVE_NOT_VERIFIED_FOR_ISSUER"
            continue
        inspected += 1
        rows.extend(parse_submissions(symbol, cik, str(payload.get("name") or symbol)[:125],
                                      payload, now=now))
    unique = {}
    for row in sorted(rows, key=lambda x: x["filing_date"], reverse=True):
        unique.setdefault((row["cik"], row["accession_number"]), row)
    filings = list(unique.values())[:MAX_FILINGS]
    for item in filings:
        item["from_offline_archive"] = True
        item["source_snapshot_date_verified"] = False
        item["official_live_response_verified"] = False
    return {
        "schema": "ghazi.sec_issuer_pulse.v1",
        "generated_at": now.astimezone(timezone.utc).isoformat(),
        "status": "BULK_ARCHIVE_UNDATED" if inspected else "UNAVAILABLE",
        "source_retry_after": None,
        "refusal_reason": None,
        "source": "Operator-provisioned SEC submissions bulk ZIP (historical cache)",
        "source_observed_at": None,
        "coverage": {"symbols_requested": len(selected),
                     "issuers_inspected": inspected,
                     "filings_verified": len(filings), "errors": errors},
        "ticker_mapping_source": "LOCAL_CIK_MAP_RECHECKED_IN_ZIP",
        "filings": filings,
        "policy": {"free_no_api_key": True,
                   "primary_document_linked": True,
                   "positive_news_inferred": False,
                   "dilution_forms_are_risk_not_bullish": True,
                   "public_latest_close_redistribution": False,
                   "no_execution_signals": True,
                   "offline_archive_not_live": True},
    }


def collect(brief: dict, *, now: datetime, session: Any = requests,
            agent: str, pause: Any=time.sleep, max_symbols:int=MAX_SYMBOLS,
            previous: dict | None = None,
            bulk_archive: Path | None = None,
            bulk_cik_map: Path | None = None,
            bulk_official_origin_attested: bool = False,
            local_cik_path: Path | None = None) -> dict:
    if now.tzinfo is None:
        raise ValueError("Timezone-aware now required")
    now=now.astimezone(timezone.utc)
    if (bulk_official_origin_attested and bulk_archive is not None
            and bulk_archive.is_file()):
        return collect_local_sec_bulk(
            brief, now=now, archive=bulk_archive,
            cik_map_path=bulk_cik_map or Path("data/sec_cik_map.json"),
            max_symbols=max_symbols)
    selected=symbols_from_brief(brief,max_symbols)
    failures={}
    failure_kinds={}  # host:kind (IDENTITY_REFUSED, RATE_LIMITED, NETWORK_*, HTTP_*) per failure
    reports=[]
    inspected=0
    map_origin="OFFICIAL_SEC_TICKER_MAP"
    cooldown = _active_refusal_cooldown(previous, now)
    mapping = {}
    if cooldown:
        map_origin = "OFFICIAL_SEC_ACCESS_COOLDOWN"
        failures["sec_api"] = "COOLDOWN_ACTIVE"
    else:
        try:
            mapping=ticker_cik_map(_get(session,TICKERS_URL,agent))
        except (requests.RequestException,ValueError,TypeError) as exc:
            failures["ticker_map"]=getattr(getattr(exc,"response",None),"status_code",None) or type(exc).__name__
            failure_kinds["ticker_map"]=sec_refusal(exc)
    if not mapping and not cooldown:
        # A mirror is a *lookup only* and cannot authenticate a company by
        # itself. All mirrored matches require ticker confirmation by the
        # fresh official SEC issuer JSON before publishing any filing.
        try:
            mapping=mirror_ticker_cik_map(_get(session,FALLBACK_TICKER_MAP,agent))
            map_origin="UNVERIFIED_2025_MIRROR_REQUIRES_SEC_TICKER_CONFIRMATION"
        except (requests.RequestException,ValueError,TypeError) as exc:
            mapping={}
            code=getattr(getattr(exc,"response",None),"status_code",None)
            failures["mirror_ticker_map"]=f"HTTP_{code}" if code else type(exc).__name__
    if not mapping and not cooldown and local_cik_path is not None:
        local_candidates = candidate_local_cik_map(local_cik_path)
        mapping = {ticker: local_candidates[ticker]
                   for ticker in selected if ticker in local_candidates}
        if mapping:
            map_origin = "LOCAL_CIK_INDEX_REQUIRES_OFFICIAL_CONFIRMATION"
    if mapping:
        for symbol in selected:
            entry=mapping.get(symbol)
            if not entry:
                failures[symbol]="CIK_NOT_FOUND"
                continue
            cik,issuer=entry
            pause(0.4)  # SEC fair access, no multiworker burst, no retries on 429.
            try:
                result=_get(session,f"{SUBMISSIONS_BASE}CIK{cik:010d}.json",agent)
                if int(result.get("cik",-1))!=cik:
                    failures[symbol]="CIK_RESPONSE_MISMATCH"
                    continue
                if map_origin!="OFFICIAL_SEC_TICKER_MAP":
                    declared=result.get("tickers")
                    if (not isinstance(declared,list)
                            or symbol not in {str(x).upper() for x in declared}):
                        failures[symbol]="SEC_ISSUER_TICKER_NOT_CONFIRMED"
                        continue
                    issuer=str(result.get("name") or symbol)[:125]
                inspected+=1
                reports.extend(parse_submissions(symbol,cik,issuer,result,now=now))
            except (requests.RequestException,ValueError,TypeError) as exc:
                status=getattr(getattr(exc,"response",None),"status_code",None)
                failures[symbol]=f"HTTP_{status}" if status else type(exc).__name__
                failure_kinds[symbol]=sec_refusal(exc)
                # Refusal is not an empty filing list.
                if status in (403,429):
                    break
    reports.sort(key=lambda x:(x["filing_date"],x["event_type"]=="MATERIAL_EVENT_REVIEW"),reverse=True)
    deduped={}
    for row in reports:
        key=(row["cik"],row["accession_number"])
        deduped.setdefault(key,row)
    filings=list(deduped.values())[:MAX_FILINGS]
    status=("UNAVAILABLE" if inspected==0 else
            "PARTIAL" if failures else
            "OK" if filings else "NO_RECENT_FILINGS")
    refusal = None
    if not cooldown and inspected == 0:
        # Failed official endpoints may reject shared GitHub runner IPs.
        # Cooldown is scoped to the report; no speculative mirror is verified.
        errors = {str(value) for value in failures.values()}
        if "403" in errors or "HTTP_403" in errors:
            refusal = "HTTP_403"
        elif "429" in errors or "HTTP_429" in errors:
            refusal = "HTTP_429"
    retry_after = (
        cooldown if cooldown else
        (now + timedelta(hours=6 if refusal == "HTTP_403" else 2)).isoformat()
        if refusal else None
    )
    return {
        "schema":"ghazi.sec_issuer_pulse.v1",
        "generated_at":now.isoformat(),
        "status":status,
        "source_retry_after": retry_after,
        "refusal_reason": (previous.get("refusal_reason")
                           if cooldown and isinstance(previous, dict) else refusal),
        "source":"US SEC EDGAR submissions and official ticker-CIK map",
        "coverage":{
            "symbols_requested":len(selected),"issuers_inspected":inspected,
            "filings_verified":len(filings),"errors":failures,"error_kinds":failure_kinds,
        },
        "ticker_mapping_source":map_origin,
        "ticker_mapping_mirror_snapshot_date":("2025-02-28" if map_origin.startswith("UNVERIFIED") else None),
        "filings":filings,
        "policy":{
            "free_no_api_key":True,
            "primary_document_linked":True,
            "positive_news_inferred":False,
            "dilution_forms_are_risk_not_bullish":True,
            "public_latest_close_redistribution":False,
            "no_execution_signals":True,
        },
    }


def main() -> int:
    p=argparse.ArgumentParser()
    p.add_argument("--brief",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--max-symbols",type=int,default=MAX_SYMBOLS)
    p.add_argument("--bulk-archive",type=Path,
                   default=Path(os.environ["SEC_BULK_SUBMISSIONS_ZIP"])
                   if os.getenv("SEC_BULK_SUBMISSIONS_ZIP") else None)
    p.add_argument("--bulk-cik-map",type=Path,default=Path("data/sec_cik_map.json"))
    p.add_argument("--local-cik-map",type=Path,default=None)
    args=p.parse_args()
    brief=json.loads(args.brief.read_text(encoding="utf-8"))
    if brief.get("schema")!="ghazi.public_decision.v1":
        raise ValueError("unexpected market research source schema")
    agent=os.getenv("SEC_USER_AGENT","GHAZI Market Research ghazi-bot@users.noreply.github.com")
    previous = None
    if args.output.is_file() and args.output.stat().st_size <= 1_000_000:
        try:
            previous = json.loads(args.output.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            previous = None
    result=collect(brief,now=datetime.now(timezone.utc),agent=agent,
                   max_symbols=max(1,min(30,args.max_symbols)),previous=previous,
                   bulk_archive=args.bulk_archive,bulk_cik_map=args.bulk_cik_map,
                   local_cik_path=args.local_cik_map,
                   bulk_official_origin_attested=(
                       os.getenv("SEC_BULK_OFFICIAL_ORIGIN_ATTESTED") == "true"))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    temp=args.output.with_suffix(args.output.suffix+".tmp")
    temp.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    temp.replace(args.output)
    print("SEC official filing pulse:",result["status"],result["coverage"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
