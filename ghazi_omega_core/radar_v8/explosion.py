import math

def scan(stock):
    try:
        price=float(stock["price"])
        rvol=float(stock["relative_volume"])
        momentum=float(stock["momentum_pct"])
    except (KeyError,ValueError,TypeError):
        return {"status":"MISSING_DATA"}

    if not all(math.isfinite(x) for x in [price,rvol,momentum]):
        return {"status":"INVALID_DATA"}

    if not 0<price<20 or rvol<0:
        return {"status":"EXCLUDED"}

    score=0
    reasons=[]

    if rvol>=3:
        score+=25
        reasons.append("VOLUME_SURGE")

    if momentum>=3:
        score+=15
        reasons.append("MOMENTUM")

    if stock.get("breakout") is True:
        score+=20
        reasons.append("BREAKOUT")

    if stock.get("verified_catalyst") is True:
        score+=20
        reasons.append("CATALYST")

    float_shares=stock.get("float_shares")

    if isinstance(float_shares,(int,float)):
        if 0<float_shares<=20_000_000:
            score+=10
            reasons.append("LOW_FLOAT")

    if stock.get("volatility_squeeze") is True:
        score+=10
        reasons.append("SQUEEZE")

    risk=stock.get("dilution_risk")
    halted=stock.get("halted")

    if risk is True:
        score=max(0,score-30)
        reasons.append("DILUTION_RISK")

    if halted is True:
        score=0
        reasons.append("TRADING_HALTED")

    return {
        "status":"RESEARCH",
        "symbol":stock.get("symbol"),
        "price":price,
        "watch_score":score,
        "reasons":reasons,
        "watch":score>=65 and risk is False and halted is False,
        "risk_data_complete":risk is not None and halted is not None,
        "profit_probability":None,
        "trade_ready":False
    }
