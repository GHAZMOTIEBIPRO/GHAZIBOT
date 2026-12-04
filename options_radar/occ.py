"""Option contract identity: the provider's official fields first, the OCC symbol only as a fallback.

Priority (owner, Telegram UX brief):
  1. strike_price, 2. type (call/put), 3. expiration_date, 4. size / multiplier
     from the provider's contracts endpoint (Alpaca /v2/options/contracts);
  5. the OCC symbol, parsed by its documented fixed layout, only where a field is missing.

OCC symbology (OSI, 2010; as Alpaca writes it, without padding spaces): ROOT + YYMMDD + C|P + 8-digit
strike, where the strike is dollars x 1000 (5 integer digits, 3 decimals). So the last 15 characters
are always the date, the type and the strike; the root is whatever precedes them (1-6 characters).
A root that ends in a digit (e.g. "NFLX1") marks an ADJUSTED contract after a corporate action: its
deliverable may differ from 100 shares, so it is flagged and never given an assumed multiplier.
Examples: NFLX270115C00620000 -> NFLX CALL 620 2027-01-15; SPXW261130P06800000 -> SPXW PUT 6800.
"""
from __future__ import annotations

import math
import re
from datetime import date
from typing import Any

_TAIL = re.compile(r"^(?P<ymd>\d{6})(?P<cp>[CP])(?P<strike>\d{8})$")
_ROOT = re.compile(r"^[A-Z][A-Z0-9.]{0,5}$")
INDEX_ROOTS = {"SPXW": "SPX", "SPX": "SPX", "NDXP": "NDX", "NDX": "NDX", "XSP": "XSP", "RUTW": "RUT", "RUT": "RUT"}


def parse(symbol: str) -> dict[str, Any] | None:
    """Parse an OCC/OSI option symbol; None if it does not follow the layout (never a guess)."""
    s = str(symbol or "").replace(" ", "").upper()
    if len(s) < 16:
        return None
    root, tail = s[:-15], _TAIL.match(s[-15:])
    if not tail or not _ROOT.match(root):
        return None
    ymd = tail.group("ymd")
    try:
        expiry = date(2000 + int(ymd[:2]), int(ymd[2:4]), int(ymd[4:]))
    except ValueError:
        return None
    return {"root": root, "expiry": expiry, "type": "CALL" if tail.group("cp") == "C" else "PUT",
            "strike": int(tail.group("strike")) / 1000, "adjusted": root[-1].isdigit()}


def _num(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) and number > 0 else None
    except (TypeError, ValueError):
        return None


def resolve(symbol: str, api: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Contract identity with each field's source; the API wins, a disagreement is recorded, not hidden."""
    parsed = parse(symbol)
    api = api or {}
    if parsed is None and not api:
        return None
    parsed = parsed or {}
    strike_api = _num(api.get("strike_price"))
    typ_api = str(api.get("type") or "").upper() or None
    exp_api = api.get("expiration_date")
    try:
        expiry_api = date.fromisoformat(str(exp_api)) if exp_api else None
    except ValueError:
        return None  # malformed official metadata: do not guess the identity
    size_api = _num(api.get("size")) or _num(api.get("multiplier"))
    out = {
        "symbol": str(symbol),
        "root": api.get("root_symbol") or parsed.get("root"),
        "underlying": api.get("underlying_symbol") or INDEX_ROOTS.get(str(parsed.get("root")), parsed.get("root")),
        "type": typ_api if typ_api in ("CALL", "PUT") else parsed.get("type"),
        "strike": strike_api if strike_api is not None else parsed.get("strike"),
        "expiry": expiry_api or parsed.get("expiry"),
        "contract_size": size_api,  # None = unknown: never assumed to be 100
        "adjusted": bool(parsed.get("adjusted")) or str(api.get("root_symbol") or "")[-1:].isdigit(),
        "strike_source": "api" if strike_api is not None else "symbol",
    }
    mismatch = [k for k, a, p in (("strike", strike_api, parsed.get("strike")),
                                  ("type", typ_api, parsed.get("type")),
                                  ("expiry", expiry_api, parsed.get("expiry")),
                                  ("root", api.get("root_symbol"), parsed.get("root"))) if a is not None and p is not None and a != p]
    if mismatch:
        out["symbol_mismatch"] = mismatch
    if not out["root"] or out["type"] is None or not out["strike"] or out["expiry"] is None:
        return None
    return out


def strike_text(strike: float) -> str:
    """620.0 -> 620, 62.5 -> 62.5, 6800 -> 6,800, 2.125 -> 2.125 (exact, no rounding)."""
    if float(strike).is_integer():
        return f"{int(strike):,}"
    return f"{strike:,.3f}".rstrip("0").rstrip(".")
