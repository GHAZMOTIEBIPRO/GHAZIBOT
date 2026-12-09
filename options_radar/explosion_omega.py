"""EXPLOSION Ω: U.S.-listed stocks under $10 - price tiers and the supply facts SEC publishes (pure; no network).

Universe: the small-cap scan's listed universe (NasdaqTrader Nasdaq-listed equities and SEC company_tickers_exchange
NYSE-family rows). OTC is never included.

Tiers (by the latest IEX trade):
  MAIN      0.50 <= price < 10   EXPLOSION Ω proper: alerts may fire
  ISOLATED  price < 0.50         counted apart, never alerted (bid-price deficiency territory, extreme spreads)
  ABOVE_10  10 <= price          the small-cap scan's existing range, not EXPLOSION Ω

Supply facts come only from SEC XBRL (`smallcap_risk.assess`), each with its own date, and nothing is estimated
from them (no count x price: a reverse split filed on a 6-K or shares sold since the cover date would make it
wrong without any sign):
  shares outstanding (cover page) - not the float; bucketed with its date, flagged STALE when older than
  STALE_DAYS, MAY_PREDATE_SPLIT when an 8-K 5.03 charter amendment was filed after it, and SPLITS_NOT_TRACKED
  for a foreign private issuer (20-F/40-F filers report splits on 6-K, which has no item numbers);
  public float (10-K cover) - a dollar value of non-affiliate equity at the second fiscal quarter's end, shown
  as dollars with its date and never divided by a price.
Float shares, halts and borrow stay UNKNOWN; short interest is GATED (FINRA terms). Nothing here is a probability
or a confirmed opportunity, and nothing is stored: the profile rides on the owner-private alert only.
"""
from __future__ import annotations

from datetime import date
from typing import Any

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


FLAG_AR = {"SHARE_COUNT_STALE": "عدد الأسهم قديم", "SHARE_COUNT_MAY_PREDATE_SPLIT": "قد يسبق تقسيماً (8-K 5.03)",
           "SPLITS_NOT_TRACKED": "مُصدر أجنبي: التقسيم لا يُرصد (6-K)"}


def line_ar(p: dict[str, Any]) -> str:
    """One short line for the mobile card: tier, supply bucket with its date and its limits (facts only)."""
    bucket = BUCKET_AR[p["shares_bucket"]]
    if p.get("shares_bucket_as_of"):
        bucket += f" ({p['shares_bucket_as_of']})"
    return " • ".join([TIER_AR.get(p["tier"] or "", "—"), bucket, *(FLAG_AR[f] for f in p["flags"])])
