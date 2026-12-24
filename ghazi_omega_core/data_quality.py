from datetime import datetime, timezone
from math import isfinite

def validate_quote(q, max_age=120, now=None):
    errors = []
    now = now or datetime.now(timezone.utc)

    try:
        price = float(q["price"])
        if not isfinite(price) or price <= 0:
            errors.append("INVALID_PRICE")
    except (KeyError, ValueError, TypeError):
        errors.append("MISSING_PRICE")

    try:
        t = datetime.fromisoformat(
            q["timestamp"].replace("Z", "+00:00")
        )
        if t.tzinfo is None:
            raise ValueError("Timezone required")
        age = (now-t).total_seconds()
        if age < -5 or age > max_age:
            errors.append("STALE_OR_FUTURE_DATA")
    except (KeyError, ValueError, TypeError, AttributeError):
        errors.append("INVALID_TIMESTAMP")

    if not q.get("source"):
        errors.append("UNKNOWN_SOURCE")

    if q.get("authorized") is not True:
        errors.append("SOURCE_NOT_AUTHORIZED")

    if q.get("delayed") is not False:
        errors.append("REALTIME_NOT_CONFIRMED")

    return {
        "valid": not errors,
        "errors": errors
    }

def validate_option(q):
    result = validate_quote(q)
    errors = result["errors"]

    try:
        bid = float(q["bid"])
        ask = float(q["ask"])
        if not all(map(isfinite, [bid, ask])):
            errors.append("INVALID_QUOTE")
        elif bid <= 0 or ask < bid:
            errors.append("INVALID_SPREAD")
        elif (ask-bid)/((ask+bid)/2) > 0.15:
            errors.append("WIDE_SPREAD")
    except (KeyError, TypeError, ValueError):
        errors.append("MISSING_OPTION_QUOTE")

    if not q.get("contract"):
        errors.append("MISSING_CONTRACT")

    return {
        "valid": not errors,
        "errors": errors
    }
