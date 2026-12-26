from .decision import evaluate
from .data_quality import validate_option

def run_market(quotes, histories):
    results = []
    for quote in quotes:
        symbol = quote.get("symbol")
        if not symbol:
            continue

        result = evaluate(
            quote,
            histories.get(symbol, [])
        )
        results.append(result)

    return {
        "mode": "PRIVATE_RESEARCH",
        "results": results,
        "public_distribution": False,
        "auto_trade": False
    }

def run_options(quotes):
    return [
        {
            "contract": q.get("contract"),
            "quality": validate_option(q),
            "trade_ready": False
        }
        for q in quotes
    ]
