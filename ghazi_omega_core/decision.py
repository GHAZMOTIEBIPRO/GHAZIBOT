from datetime import datetime
from .data_quality import validate_quote
from .quant_engine import analyse

def _timestamp(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("Timezone required")
    return t

def evaluate(quote, bars):
    quality = validate_quote(quote)
    if not quality["valid"]:
        return {"status": "BLOCKED", "reason": quality["errors"],
                "trade_ready": False}

    try:
        cutoff = _timestamp(quote["timestamp"])
        times = [_timestamp(bar["timestamp"]) for bar in bars]
        if any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("Unordered history")
        if times and times[-1] > cutoff:
            raise ValueError("Future history")
        if any(bar.get("symbol") != quote.get("symbol") for bar in bars):
            raise ValueError("Symbol mismatch")
    except (KeyError, TypeError, ValueError, AttributeError):
        return {"status": "BLOCKED", "reason": ["INVALID_HISTORY_PROVENANCE"],
                "trade_ready": False}

    result = analyse(bars)
    return {
        "status": "RESEARCH_ONLY" if result.get("status") == "RESEARCH_ONLY" else "BLOCKED",
        "symbol": quote.get("symbol"),
        "source": quote.get("source"),
        "analysis": result,
        "trade_ready": False,
        "auto_trade": False
    }
