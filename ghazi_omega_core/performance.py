from statistics import mean
from math import isfinite

def evaluate_returns(returns):
    values=[float(x) for x in returns]

    if not values:
        return {"status":"NO_VERIFIED_RESULTS"}

    if any(not isfinite(x) or x < -1 for x in values):
        raise ValueError("Invalid returns")

    equity=1.0
    peak=1.0
    drawdown=0.0

    for value in values:
        equity*=1+value
        peak=max(peak,equity)
        drawdown=max(drawdown,1-equity/peak)

    wins=sum(x>0 for x in values)
    gains=sum(x for x in values if x>0)
    losses=-sum(x for x in values if x<0)

    return {
        "samples":len(values),
        "win_rate":wins/len(values),
        "average_net_return":mean(values),
        "compounded_return":equity-1,
        "max_drawdown":drawdown,
        "profit_factor":gains/losses if losses else None,
        "trade_ready":False
    }
