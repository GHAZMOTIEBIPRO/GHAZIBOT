"""Shared SEC filing and dated supply facts; no market data or network I/O.
Shared by the bot and the private Omega master.
"""
from __future__ import annotations

import math
import re
from datetime import date, timedelta
from typing import Any

WINDOW_DAYS = 180
SHELF = {"S-3", "S-3ASR", "F-3", "F-3ASR"}
REGISTRATION = {"S-1", "F-1", "S-1/A", "F-1/A"}
OFFERING_PROSPECTUS = {"424B4", "424B5"}  # final prospectus / shelf supplement: primary OR resale - read the text
RESALE_OR_OTHER = {"424B3", "424B7"}       # usually resale, merger or updated prospectus: not a new issuance

# Dilution evidence only (audit, RELEASE GATE): registration -> capacity -> announced offering -> sale reported.
# A filing type alone never proves a new issuance; only an 8-K item 3.02 reports a completed unregistered sale.
DILUTION_AR = {
    "SHELF_REGISTERED": "تسجيل رف S-3/F-3: قدرة على الإصدار لاحقاً، ليس إصداراً",
    "REGISTRATION_FILED": "تسجيل S-1/F-1: طرح أو إعادة بيع محتمل — يُقرأ النص، ليس إصداراً مؤكداً",
    "OFFERING_PROSPECTUS": "نشرة 424B4/424B5: طرح معلن بموجب تسجيل، أولي أو إعادة بيع — يُقرأ النص قبل الحكم",
    "RESALE_OR_OTHER_PROSPECTUS": "نشرة 424B3/424B7: غالباً إعادة بيع أو معاملة أخرى، لا تعني إصداراً جديداً",
    "UNREGISTERED_SALE_REPORTED": "8-K بند 3.02: بيع أسهم غير مسجل أُبلغ عنه (إصدار حدث)",
}
OTHER_AR = {  # not dilution: listed apart
    "LISTING_DEFICIENCY": "8-K بند 3.01: إشعار عدم استيفاء شروط الإدراج",
    "CHARTER_AMENDMENT": "8-K بند 5.03: تعديل النظام الأساسي (قد يكون تقسيماً عكسياً — يُراجع النص)",
}
RANK_LAST = ("ISSUANCE_REPORTED", "OFFERING_ANNOUNCED")
STATUS_AR = {"UNKNOWN": "التخفيف غير مفحوص (SEC غير متاح)",
             "ISSUANCE_REPORTED": "إصدار أُبلغ عنه",
             "OFFERING_ANNOUNCED": "طرح معلن (أولي أو إعادة بيع — غير محسوم)",
             "CAPACITY_ONLY": "قدرة على الإصدار فقط (تسجيل)",
             "NO_RELEVANT_FILING_FOUND_180D": "لم يُعثر على تسجيل أو طرح في SEC خلال 180 يوماً — لا يعني الأمان"}


def _kinds(form: str, items: str) -> tuple[list[str], list[str]]:
    dilution, other = [], []
    if form in SHELF:
        dilution.append("SHELF_REGISTERED")
    if form in REGISTRATION:
        dilution.append("REGISTRATION_FILED")
    if form in OFFERING_PROSPECTUS:
        dilution.append("OFFERING_PROSPECTUS")
    if form in RESALE_OR_OTHER:
        dilution.append("RESALE_OR_OTHER_PROSPECTUS")
    if form in ("8-K", "8-K/A"):
        codes = set(re.findall(r"\d\.\d\d", items))
        if "3.02" in codes:
            dilution.append("UNREGISTERED_SALE_REPORTED")
        other += [k for k, c in (("LISTING_DEFICIENCY", "3.01"), ("CHARTER_AMENDMENT", "5.03")) if c in codes]
    return dilution, other


def classify(payload: dict[str, Any], *, as_of: date) -> tuple[dict[str, dict], dict[str, dict]]:
    """(dilution evidence, other risks) by kind; only filings available on or before as_of."""
    recent = (payload.get("filings") or {}).get("recent") or {}
    forms, dates = recent.get("form") or [], recent.get("filingDate") or []
    items, accessions = recent.get("items") or [], recent.get("accessionNumber") or []
    dil: dict[str, dict[str, str]] = {}
    oth: dict[str, dict[str, str]] = {}
    since = (as_of - timedelta(days=WINDOW_DAYS)).isoformat()
    for i, form in enumerate(forms):
        filed = dates[i] if i < len(dates) else ""
        if not filed or filed < since or filed > as_of.isoformat():
            continue
        d, o = _kinds(form, str(items[i] if i < len(items) else ""))
        for target, kinds in ((dil, d), (oth, o)):
            for k in kinds:
                if k not in target or filed > target[k]["filed"]:
                    target[k] = {"filed": filed, "accession": accessions[i] if i < len(accessions) else ""}
    return dil, oth


def _positive(val: Any) -> bool:
    """A finite positive number: 0, a negative, a flag (bool), NaN or text is not a cover-page value."""
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val) and val > 0


def shares_outstanding(facts: dict[str, Any], *, as_of: date | None = None) -> dict[str, Any] | None:
    """Latest cover-page shares outstanding filed by as_of, with its date (not the float).

    Several values for the latest date (share classes) or no date -> None (UNKNOWN), never summed or guessed.
    Not split-adjusted: a later reverse split makes it stale (the caller flags 5.03 amendments).
    """
    units = (((facts.get("facts") or {}).get("dei") or {}).get("EntityCommonStockSharesOutstanding") or {}).get("units") or {}
    cutoff = as_of.isoformat() if as_of else "9999"
    points = [p for p in units.get("shares") or [] if _positive(p.get("val")) and p.get("end")
              and (p.get("filed") or "") <= cutoff]
    if not points:
        return None
    last_end = max(p["end"] for p in points)
    latest = [p for p in points if p["end"] == last_end]
    if len({p["val"] for p in latest}) > 1:
        return None
    p = max(latest, key=lambda x: x.get("filed", ""))
    return {"shares": int(p["val"]), "as_of": p["end"], "filed": p.get("filed"), "form": p.get("form")}


def public_float(facts: dict[str, Any], *, as_of: date | None = None) -> dict[str, Any] | None:
    """dei:EntityPublicFloat filed by as_of, with its date: the U.S.-dollar market value of common equity held by
    non-affiliates on the last business day of the second fiscal quarter (10-K cover). A dollar value at an old
    date, never divided by a price to make a share float. Several values for the latest date -> None (UNKNOWN)."""
    units = (((facts.get("facts") or {}).get("dei") or {}).get("EntityPublicFloat") or {}).get("units") or {}
    cutoff = as_of.isoformat() if as_of else "9999"
    points = [p for p in units.get("USD") or []
              if _positive(p.get("val")) and p.get("end") and (p.get("filed") or "") <= cutoff]
    if not points:
        return None
    last_end = max(p["end"] for p in points)
    latest = [p for p in points if p["end"] == last_end]
    if len({p["val"] for p in latest}) > 1:
        return None
    p = max(latest, key=lambda x: x.get("filed", ""))
    return {"usd": float(p["val"]), "as_of": p["end"], "filed": p.get("filed"), "form": p.get("form")}


def assess(submissions: dict[str, Any] | None, facts: dict[str, Any] | None, *, as_of: date, short_interest: str = "GATED") -> dict[str, Any]:
    if submissions:
        dil, oth = classify(submissions, as_of=as_of)
        status = ("ISSUANCE_REPORTED" if "UNREGISTERED_SALE_REPORTED" in dil else
                  "OFFERING_ANNOUNCED" if "OFFERING_PROSPECTUS" in dil else
                  "CAPACITY_ONLY" if dil else "NO_RELEVANT_FILING_FOUND_180D")
    else:
        dil, oth, status = {}, {}, "UNKNOWN"
    return {"dilution": status, "filings": dil, "other_risks": oth,
            "shares_outstanding": shares_outstanding(facts, as_of=as_of) if facts else None,
            "public_float": public_float(facts, as_of=as_of) if facts else None,
            "float_shares": "UNKNOWN", "short_interest": short_interest, "halt_status": "UNKNOWN",
            "borrow": "UNKNOWN", "opportunity_confirmed": False}


MAIN_MIN, MAIN_MAX = 0.50, 10.0
STALE_DAYS = 135  # a quarter plus the 45-day 10-Q filing window
FOREIGN_ANNUAL_FORMS = ("20-F", "20-F/A", "40-F", "40-F/A")
SHARE_BUCKETS = ((10_000_000, "UNDER_10M"), (50_000_000, "10M_TO_50M"))
BUCKET_AR = {"UNDER_10M": "أقل من 10 مليون سهم قائم", "10M_TO_50M": "10–50 مليون سهم قائم",
             "50M_PLUS": "50 مليون سهم قائم فأكثر", "UNKNOWN": "عدد الأسهم القائمة غير معروف"}
TIER_AR = {"MAIN": "فئة 0.50–10$", "ISOLATED": "دون 0.50$ (معزول، لا تنبيه)", "ABOVE_10": "فوق 10$"}


def tier(price: float | None) -> str | None:
    if price is None or price <= 0:
        return None
    if price < MAIN_MIN:
        return "ISOLATED"
    return "MAIN" if price < MAIN_MAX else "ABOVE_10"


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def supply_profile(sec: dict[str, Any] | None, price: float | None, *, as_of: date) -> dict[str, Any]:
    """What SEC says about supply for one candidate, with dates and the flags that limit it. A count without a
    readable date is UNKNOWN for this profile (never a guess); it does not stop the other candidates."""
    sec = sec or {}
    s = sec.get("shares_outstanding")
    counted = _day(s.get("as_of")) if s else None
    flags: list[str] = []
    bucket, bucket_as_of = "UNKNOWN", None
    if s and counted:
        bucket, bucket_as_of = next((name for edge, name in SHARE_BUCKETS if s["shares"] < edge), "50M_PLUS"), s["as_of"]
        if (as_of - counted).days > STALE_DAYS:
            flags.append("SHARE_COUNT_STALE")
        amended = _day(((sec.get("other_risks") or {}).get("CHARTER_AMENDMENT") or {}).get("filed"))
        if amended and amended > counted:  # parsed dates on both sides, as for staleness
            flags.append("SHARE_COUNT_MAY_PREDATE_SPLIT")
        if s.get("form") in FOREIGN_ANNUAL_FORMS:
            flags.append("SPLITS_NOT_TRACKED")
    return {"tier": tier(price), "shares_bucket": bucket, "shares_bucket_as_of": bucket_as_of, "flags": flags,
            "public_float": sec.get("public_float"), "float_shares": "UNKNOWN",
            "short_interest": sec.get("short_interest", "GATED"), "halt_status": "UNKNOWN", "borrow": "UNKNOWN",
            "probability": None, "opportunity_confirmed": False}


