from .market import analyze
from .options import monitor
from .explosion import scan

def run(payload):
    markets={}
    for symbol,bars in payload.get("markets",{}).items():
        markets[symbol]=analyze(bars)

    options=[
        monitor(q)
        for q in payload.get("options",[])
    ]

    stocks=[
        scan(s)
        for s in payload.get("stocks",[])
    ]

    stocks.sort(
        key=lambda x:x.get("watch_score",0),
        reverse=True
    )

    return {
        "version":"8.1",
        "mode":"RESEARCH_ONLY",
        "markets":markets,
        "options":options,
        "stocks_under_20":stocks,
        "auto_trade":False,
        "trade_ready":False
    }
