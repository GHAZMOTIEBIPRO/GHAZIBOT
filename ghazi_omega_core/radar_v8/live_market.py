import json
import os
from datetime import datetime,timezone
from pathlib import Path

from ..historical_research import credentials
from ..intraday_research import fetch_intraday
from .market import analyze

SYMBOLS=[
    "SPY","QQQ","TSLA","NVDA","AMD",
    "MU","MSFT","META","GOOG","BABA"
]

def main():
    if os.getenv("ALPACA_INTERNAL_DATA_USE_AUTHORIZED")!="true":
        raise PermissionError("Authorization required")

    if "alpaca" not in os.getenv("DATA_TERMS_CONFIRMED","").split(","):
        raise PermissionError("Data terms required")

    key,secret=credentials()

    report={
        "version":"8.2",
        "source":"ALPACA_IEX",
        "created_at":datetime.now(timezone.utc).isoformat(),
        "mode":"PRIVATE_RESEARCH",
        "markets":{},
        "auto_trade":False,
        "trade_ready":False
    }

    for symbol in SYMBOLS:
        result={}
        report["markets"][symbol]=result

        for minutes in (5,15):
            try:
                frame=fetch_intraday(
                    symbol,key,secret,
                    f"{minutes}Min",days=90
                )

                frame=frame.sort_index()
                bars=frame[
                    ["close","high","low","volume"]
                ].tail(100).to_dict("records")

                data=analyze(bars)

                if len(frame):
                    data["last_bar"]=str(frame.index[-1])

                data["freshness_verified"]=False
                result[str(minutes)]=data

                print(
                    symbol,minutes,
                    data.get("direction","WAIT"),
                    data["status"],flush=True
                )

            except Exception as exc:
                result[str(minutes)]={
                    "status":"FAILED",
                    "error":type(exc).__name__
                }
                print(symbol,minutes,"FAILED",flush=True)

        a=result.get("5",{}).get("direction")
        b=result.get("15",{}).get("direction")

        result["consensus"]=(
            a if a==b and a in (
                "CALL_WATCH","PUT_WATCH"
            ) else "WAIT"
        )

    out=Path("/omega/results")
    out.mkdir(mode=0o700,exist_ok=True)

    dest=out/"master_v82_market.json"
    tmp=out/"master_v82_market.tmp"

    with open(tmp,"w") as f:
        json.dump(report,f,indent=2,allow_nan=False)

    tmp.chmod(0o600)
    tmp.replace(dest)

    completed=sum(
        r.get(str(m),{}).get("status")=="RESEARCH"
        for r in report["markets"].values()
        for m in (5,15)
    )

    print("COMPLETED:",completed,"/20")
    print("REPORT:",dest)
    print("NO LIVE ORDERS")

    return 0 if completed==20 else 2

if __name__=="__main__":
    raise SystemExit(main())
