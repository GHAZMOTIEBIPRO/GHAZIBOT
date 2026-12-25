"""Compatibility entry point: use the same current private market path as master."""
import os

from ..historical_research import credentials
from .master import Client, SYMBOLS, markets, now, refresh_market_directions, save, session


def main():
    if os.getenv("ALPACA_INTERNAL_DATA_USE_AUTHORIZED")!="true":
        raise PermissionError("Authorization required")
    if "alpaca" not in os.getenv("DATA_TERMS_CONFIRMED","").split(","):
        raise PermissionError("Data terms required")
    key,secret=credentials()
    client=Client(key,secret)
    result=markets(client,session(client))
    clock=session(client)
    refresh_market_directions(result,clock)
    report={"version":"8.2","source":"ALPACA_IEX_PARTIAL_EXCHANGE",
            "created_at":now().isoformat(),"mode":"PRIVATE_RESEARCH",
            "markets":result,"session":clock,"auto_trade":False,"trade_ready":False,
            "publication":"DISABLED"}
    completed=sum(result.get(s,{}).get(str(m),{}).get("status")=="RESEARCH"
                  for s in SYMBOLS for m in (5,15))
    if completed and clock.get("status")=="VERIFIED":
        save("master_v82_market.json",report)
    print("COMPLETED:",completed,"/20")
    print("NO LIVE ORDERS")
    return 0 if completed==20 and clock.get("status")=="VERIFIED" else 2


if __name__=="__main__":
    raise SystemExit(main())
