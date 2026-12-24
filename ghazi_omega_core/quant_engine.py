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
