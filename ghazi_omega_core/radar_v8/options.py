import math

def monitor(q):
    try:
        bid=float(q["bid"])
        ask=float(q["ask"])
        volume=float(q["volume"])
        baseline=float(q["baseline_volume"])
        oi=float(q["open_interest"])
    except (KeyError,ValueError,TypeError):
        return {"status":"MISSING_DATA"}

    values=[bid,ask,volume,baseline,oi]

    if not all(math.isfinite(x) for x in values):
        return {"status":"INVALID_DATA"}

    if min(values)<0 or ask<bid or bid<=0 or baseline<=0:
        return {"status":"INVALID_DATA"}

    mid=(bid+ask)/2
    spread=(ask-bid)/mid
    rvol=volume/baseline
    voi=volume/oi if oi>0 else None

    reasons=[]

    if rvol>=3:
        reasons.append("UNUSUAL_VOLUME")

    if voi is not None and voi>=2:
        reasons.append("HIGH_VOLUME_TO_OI")

    change=q.get("premium_change_pct")

    if isinstance(change,(int,float)) and math.isfinite(change):
        if change>=25:
            reasons.append("PREMIUM_ACCELERATION")

    if q.get("underlying_breakout") is True:
        reasons.append("UNDERLYING_BREAKOUT")

    liquid=spread<=0.15

    return {
        "status":"RESEARCH",
        "contract":q.get("contract"),
        "relative_volume":rvol,
        "volume_to_oi":voi,
        "spread_pct":spread*100,
        "reasons":reasons,
        "liquid":liquid,
        "watch":liquid and rvol>=3 and len(reasons)>=2,
        "profit_probability":None,
        "trade_ready":False
    }
