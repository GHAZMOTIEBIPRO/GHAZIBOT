import math
from statistics import mean

def analyze(bars):
    if len(bars)<51:
        return {"status":"INSUFFICIENT_DATA"}

    c=[float(b["close"]) for b in bars]
    h=[float(b["high"]) for b in bars]
    l=[float(b["low"]) for b in bars]
    v=[float(b["volume"]) for b in bars]

    if not all(math.isfinite(x) for x in c+h+l+v):
        return {"status":"INVALID_DATA"}

    if min(c+l)<=0 or min(v)<0:
        return {"status":"INVALID_DATA"}

    if any(not lo<=cl<=hi for lo,cl,hi in zip(l,c,h)):
        return {"status":"INVALID_DATA"}

    price=c[-1]
    ma20=mean(c[-20:])
    ma50=mean(c[-50:])
    resistance=max(h[-21:-1])
    support=min(l[-21:-1])

    volume_base=mean(v[-21:-1])
    rvol=v[-1]/volume_base if volume_base else None

    atr=mean([
        max(h[i]-l[i],
            abs(h[i]-c[i-1]),
            abs(l[i]-c[i-1]))
        for i in range(len(c)-14,len(c))
    ])

    momentum=price/c[-6]-1

    window_volume=sum(v[-20:])
    vwma=(
        sum(x*y for x,y in zip(c[-20:],v[-20:]))
        /window_volume
        if window_volume else None
    )

    bull=sum([
        price>ma20,
        ma20>ma50,
        momentum>0,
        price>resistance,
        vwma is not None and price>vwma
    ])

    bear=sum([
        price<ma20,
        ma20<ma50,
        momentum<0,
        price<support,
        vwma is not None and price<vwma
    ])

    direction=(
        "CALL_WATCH" if bull>=4 and bull>bear
        else "PUT_WATCH" if bear>=4 and bear>bull
        else "WAIT"
    )

    return {
        "status":"RESEARCH",
        "price":price,
        "direction":direction,
        "bull_score":bull,
        "bear_score":bear,
        "support":support,
        "resistance":resistance,
        "atr":atr,
        "relative_volume":rvol,
        "momentum_pct":momentum*100,
        "vwma20":vwma,
        "bull_trigger":resistance,
        "bear_trigger":support,
        "bull_target":resistance+atr,
        "bear_target":max(0,support-atr),
        "probability":None,
        "trade_ready":False
    }
