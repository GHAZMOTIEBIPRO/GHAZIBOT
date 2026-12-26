"""Small-cap risk context from official SEC data: registrations vs actual issuance, share count, splits.

Owner (PHASE 5): a registration is a possibility, not an issuance; shares outstanding are not the float;
an unknown is UNKNOWN, never "no risk". Sources: SEC submissions (form types, filing dates, 8-K item
numbers) and XBRL companyfacts (dei:EntityCommonStockSharesOutstanding and dei:EntityPublicFloat, each with
its own date; the public float is a dollar value at the second fiscal quarter's end, never a share float). Short
interest is GATED by FINRA's terms; borrow is UNKNOWN. Only with a real
SEC_USER_AGENT and within fair access (two requests per candidate, at most 8 candidates per scan).
Halts are NOT available here: NasdaqTrader's halt feed is closed by its terms (source_permissions) and
the free IEX stream carries no trading-status channel, so halt status is always UNKNOWN on this path.
Nothing here is stored or published; it is attached to the private alert only.
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any
from urllib.request import Request, urlopen

SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
# One shared implementation for both existing execution paths.
from ghazi_omega_core.filing_context import (
    WINDOW_DAYS, SHELF, REGISTRATION, OFFERING_PROSPECTUS, RESALE_OR_OTHER,
    DILUTION_AR, OTHER_AR, RANK_LAST, STATUS_AR, _kinds, _positive,
    classify, shares_outstanding, public_float, assess as _shared_assess,
)


def assess(submissions: dict[str, Any] | None, facts: dict[str, Any] | None, *, as_of: date) -> dict[str, Any]:
    return _shared_assess(submissions, facts, as_of=as_of,
                          short_interest=short_interest_status())


def short_interest_status() -> str:
    """FINRA publishes short interest, but its API needs FINRA-issued credentials and finra.org forbids scraping
    (source_permissions.finra_api): GATED until the owner records an account. No fetcher exists even then
    (NOT_FETCHED). Reg SHO daily short VOLUME is a different measure and never stands in for it."""
    from options_radar.source_permissions import allowed

    return "NOT_FETCHED" if allowed("finra_api") else "GATED"


def _money_ar(usd: float) -> str:
    return f"{usd / 1e9:,.2f} مليار$" if usd >= 1e9 else f"{usd / 1e6:,.1f} مليون$"


def line_ar(a: dict[str, Any]) -> str:
    parts = [STATUS_AR[a["dilution"]]]
    parts += [f"{DILUTION_AR[k]} ({v['filed']})" for k, v in sorted(a.get("filings", {}).items())]
    parts += [f"خطر آخر: {OTHER_AR[k]} ({v['filed']})" for k, v in sorted(a.get("other_risks", {}).items())]
    s = a.get("shares_outstanding")
    parts.append(f"الأسهم القائمة {s['shares']:,} حتى {s['as_of']} (ليست الأسهم الحرة؛ قبل أي تقسيم لاحق)" if s
                 else "الأسهم القائمة غير متاحة")
    f = a.get("public_float")
    parts.append(f"القيمة السوقية لغير المطلعين {_money_ar(f['usd'])} في {f['as_of']} (غلاف 10-K؛ دولارات لا أسهم)"
                 if f else "القيمة السوقية لغير المطلعين غير متاحة")
    parts.append(f"الأسهم الحرة: غير متاحة؛ الشورت: {SHORT_INTEREST_AR[a.get('short_interest', 'GATED')]}؛ "
                 "التوقف والاقتراض: غير متاح من مصدر مرخص")
    return "؛ ".join(parts)


SHORT_INTEREST_AR = {"GATED": "محجوب (FINRA تتطلب اعتماداً)", "NOT_FETCHED": "غير مجلوب"}


SHORT_AR = {"SHELF_REGISTERED": "تسجيل رف S-3/F-3", "REGISTRATION_FILED": "تسجيل S-1/F-1",
            "OFFERING_PROSPECTUS": "نشرة طرح 424B4/B5", "RESALE_OR_OTHER_PROSPECTUS": "نشرة 424B3/B7",
            "UNREGISTERED_SALE_REPORTED": "8-K بند 3.02 (بيع غير مسجل)",
            "LISTING_DEFICIENCY": "8-K بند 3.01 (شروط الإدراج)", "CHARTER_AMENDMENT": "8-K بند 5.03 (تعديل النظام)"}


def short_lines_ar(a: dict[str, Any]) -> list[str]:
    """The same facts as line_ar, as two short lines for a mobile card (no fact dropped, none added)."""
    filings = [f"{SHORT_AR[k]} {v['filed']}" for k, v in sorted({**a.get("filings", {}), **a.get("other_risks", {})}.items())]
    first = STATUS_AR[a["dilution"]] + (" — " + "، ".join(filings[:2]) if filings else "")
    s = a.get("shares_outstanding")
    shares = f"القائمة {s['shares'] / 1e6:,.1f} مليون ({s['as_of']}، ليست الحرة)" if s else "القائمة: غير متاحة"
    f = a.get("public_float")
    held = f"قيمة غير المطلعين {_money_ar(f['usd'])} ({f['as_of']})" if f else "قيمة غير المطلعين: غير متاحة"
    si = SHORT_INTEREST_AR[a.get("short_interest", "GATED")]
    return [first, f"{shares} • {held}", f"الأسهم الحرة، التوقف، الاقتراض • الشورت: {si}"]


def fetch(cik: str, user_agent: str, *, opener=urlopen, timeout: float = 10.0) -> tuple[dict | None, dict | None]:
    """Two official requests; any failure (403 included) leaves that part UNKNOWN, never retried around."""
    if "@" not in (user_agent or "") or not str(cik).isdigit():
        return None, None
    out = []
    for url in (SUBMISSIONS, FACTS):
        try:
            req = Request(url.format(cik=str(int(cik)).zfill(10)),
                          headers={"User-Agent": user_agent, "Accept": "application/json"})
            with opener(req, timeout=timeout) as r:
                out.append(json.loads(r.read(20_000_001)))
        except Exception:  # noqa: BLE001 - refusal or outage: UNKNOWN, not a workaround
            out.append(None)
    return out[0], out[1]
