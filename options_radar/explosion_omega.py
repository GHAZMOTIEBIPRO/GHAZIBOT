"""EXPLOSION Ω: U.S.-listed stocks under $10 - price tiers and the supply facts SEC publishes (pure; no network).

Universe: the small-cap scan's listed universe (NasdaqTrader Nasdaq-listed equities and SEC company_tickers_exchange
NYSE-family rows). OTC is never included.

Tiers (by the latest IEX trade):
  MAIN      0.50 <= price < 10   EXPLOSION Ω proper: alerts may fire
  ISOLATED  price < 0.50         counted apart, never alerted (bid-price deficiency territory, extreme spreads)
  ABOVE_10  10 <= price          the small-cap scan's existing range, not EXPLOSION Ω

Supply facts come only from SEC XBRL (`smallcap_risk.assess`), each with its own date:
  shares outstanding (cover page) - not the float; bucketed, flagged STALE when older than STALE_DAYS and
  MAY_PREDATE_SPLIT when an 8-K 5.03 charter amendment was filed after it;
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


def supply_profile(sec: dict[str, Any] | None, price: float | None, *, as_of: date) -> dict[str, Any]:
    """What SEC says about supply for one candidate, with dates and the flags that limit it."""
    sec = sec or {}
    s = sec.get("shares_outstanding")
    flags: list[str] = []
    bucket, approx_value = "UNKNOWN", None
    if s:
        bucket = next((name for edge, name in SHARE_BUCKETS if s["shares"] < edge), "50M_PLUS")
        if (as_of - date.fromisoformat(s["as_of"])).days > STALE_DAYS:
            flags.append("SHARE_COUNT_STALE")
        amended = (sec.get("other_risks") or {}).get("CHARTER_AMENDMENT")
        if amended and amended["filed"] > s["as_of"]:
            flags.append("SHARE_COUNT_MAY_PREDATE_SPLIT")
        if price and not flags:
            approx_value = round(price * s["shares"])  # outstanding x price: not the float, not a market cap feed
    return {"tier": tier(price), "shares_bucket": bucket, "flags": flags,
            "outstanding_value_approx_usd": approx_value, "public_float": sec.get("public_float"),
            "float_shares": "UNKNOWN", "short_interest": sec.get("short_interest", "GATED"),
            "halt_status": "UNKNOWN", "borrow": "UNKNOWN", "probability": None, "opportunity_confirmed": False}


FLAG_AR = {"SHARE_COUNT_STALE": "عدد الأسهم قديم", "SHARE_COUNT_MAY_PREDATE_SPLIT": "قد يسبق تقسيماً (8-K 5.03)"}


def line_ar(p: dict[str, Any]) -> str:
    """One short line for the mobile card: tier, supply bucket and its limits (facts only, no score)."""
    parts = [TIER_AR.get(p["tier"] or "", "—"), BUCKET_AR[p["shares_bucket"]]]
    parts += [FLAG_AR[f] for f in p["flags"]]
    v = p.get("outstanding_value_approx_usd")
    if v:
        parts.append(f"القائمة×السعر ≈ {v / 1e6:,.1f} مليون$")
    return " • ".join(parts)
