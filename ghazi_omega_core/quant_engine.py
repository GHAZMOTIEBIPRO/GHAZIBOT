from math import isfinite
from statistics import mean

def analyse(bars):
    if len(bars) < 50:
        return {"status": "INSUFFICIENT_DATA"}

    try:
        close = [float(x["close"]) for x in bars]
        volume = [float(x["volume"]) for x in bars]
        high = [float(x["high"]) for x in bars]
        low = [float(x["low"]) for x in bars]
    except (KeyError, TypeError, ValueError):
        return {"status": "INVALID_DATA"}

    if not all(isfinite(x) for x in close+volume+high+low):
        return {"status": "INVALID_DATA"}

    if any(x <= 0 for x in close+high+low):
        return {"status": "INVALID_PRICE"}

    if any(x < 0 for x in volume):
        return {"status": "INVALID_VOLUME"}

    if any(h < l or not l <= c <= h
           for h,l,c in zip(high,low,close)):
        return {"status": "INVALID_OHLC"}

    p = close[-1]
    ma20 = mean(close[-20:])
    ma50 = mean(close[-50:])
    momentum = p/close[-6]-1

    base_volume = mean(volume[-21:-1])
    if base_volume <= 0:
        return {"status": "INVALID_VOLUME_BASE"}

    relative_volume = volume[-1]/base_volume
    resistance = max(high[-21:-1])
    support = min(low[-21:-1])

    tr = [
        max(high[i]-low[i],
            abs(high[i]-close[i-1]),
            abs(low[i]-close[i-1]))
        for i in range(1,len(close))
    ]

    atr = mean(tr[-14:])

    bullish = sum([
        p > ma20,
        ma20 > ma50,
        momentum > 0.005,
        relative_volume >= 1.5,
        p > resistance
    ])

    bearish = sum([
        p < ma20,
        ma20 < ma50,
        momentum < -0.005,
        relative_volume >= 1.5,
        p < support
    ])

    direction = "NEUTRAL"

    if bullish >= 4 and bullish > bearish:
        direction = "BULLISH_RESEARCH"

    if bearish >= 4 and bearish > bullish:
        direction = "BEARISH_RESEARCH"

    return {
        "status": "RESEARCH_ONLY",
        "direction": direction,
        "bullish_score": bullish,
        "bearish_score": bearish,
        "price": p,
        "atr": round(atr,6),
        "relative_volume": round(relative_volume,3),
        "momentum": round(momentum,6),
        "support": support,
        "resistance": resistance,
        "probability": None,
        "trade_ready": False
    }


def underlying_watch(technical, structure, asof):
    """Delayed underlying-only research, independent of option-chain availability.

    Directional evidence with incomplete 15-minute history is explicitly
    distinct from aligned evidence. Never a probability or execution signal.
    """
    from datetime import datetime
    from zoneinfo import ZoneInfo
    result={"direction":"WAIT","status":"NO_CURRENT_DIRECTION",
            "aligned_5m_15m":False,"trade_ready":False}
    direction=technical.get("decision")
    if technical.get("status")!="RESEARCH_ONLY_IEX" or direction not in ("CALL","PUT"):
        return result
    try:
        stamp=datetime.fromisoformat(technical["last_bar_end"].replace("Z","+00:00"))
        if asof.tzinfo is None or stamp.tzinfo is None:
            raise ValueError("Naive timestamp")
        age=(asof-stamp).total_seconds()/60
        ny=ZoneInfo("America/New_York")
        if stamp.astimezone(ny).date()!=asof.astimezone(ny).date() or not 15<=age<=30:
            raise ValueError("Invalid delayed-bar age")
    except (KeyError,TypeError,ValueError,AttributeError):
        return dict(result,status="STALE_OR_UNVERIFIED_DELAYED_BAR")
    if structure.get("status")=="INCOMPLETE_INTRADAY_BAR_SEQUENCE":
        return dict(result,status="INCOMPLETE_BAR_SEQUENCE")
    if structure.get("status")!="RESEARCH_ONLY":
        return dict(result,status="STRUCTURE_NOT_VERIFIED")
    try:
        structure_end=datetime.fromisoformat(structure["last_completed_5m"].replace("Z","+00:00"))
        if structure_end.tzinfo is None or structure_end!=stamp:
            raise ValueError("Mismatched bar")
    except (KeyError,TypeError,AttributeError,ValueError):
        return dict(result,status="STRUCTURE_TIMESTAMP_MISMATCH")
    target="UP" if direction=="CALL" else "DOWN"
    opposite="DOWN" if target=="UP" else "UP"
    trends=(structure.get("trend_5m"),structure.get("trend_15m"))
    if opposite in trends:
        return dict(result,status="TIMEFRAME_CONFLICT")
    aligned=trends==(target,target)
    # 15-minute EMA may need more history, especially early in the day.
    if trends[0]!=target:
        return dict(result,status="FIVE_MINUTE_NOT_CONFIRMED")
    return dict(result,direction=direction,status=("ALIGNED_DELAYED_RESEARCH" if aligned
                                                 else "FIVE_MINUTE_DIRECTION_ONLY"),
                aligned_5m_15m=aligned)
