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

from ghazi_omega_core.filing_context import (
    MAIN_MIN, MAIN_MAX, STALE_DAYS, FOREIGN_ANNUAL_FORMS, SHARE_BUCKETS,
    BUCKET_AR, TIER_AR, tier, _day, supply_profile,
)


FLAG_AR = {"SHARE_COUNT_STALE": "عدد الأسهم قديم", "SHARE_COUNT_MAY_PREDATE_SPLIT": "قد يسبق تقسيماً (8-K 5.03)",
           "SPLITS_NOT_TRACKED": "مُصدر أجنبي: التقسيم لا يُرصد (6-K)"}


def line_ar(p: dict[str, Any]) -> str:
    """One short line for the mobile card: tier, supply bucket with its date and its limits (facts only)."""
    bucket = BUCKET_AR[p["shares_bucket"]]
    if p.get("shares_bucket_as_of"):
        bucket += f" ({p['shares_bucket_as_of']})"
    return " • ".join([TIER_AR.get(p["tier"] or "", "—"), bucket, *(FLAG_AR[f] for f in p["flags"])])
