from .data_quality import validate_quote
from .quant_engine import analyse

def evaluate(quote, bars):
    quality = validate_quote(quote)

    if not quality["valid"]:
        return {
            "status": "BLOCKED",
            "reason": quality["errors"],
            "trade_ready": False
        }

    result = analyse(bars)

    return {
        "status": "RESEARCH_ONLY",
        "symbol": quote.get("symbol"),
        "source": quote.get("source"),
        "analysis": result,
        "trade_ready": False,
        "auto_trade": False
    }
