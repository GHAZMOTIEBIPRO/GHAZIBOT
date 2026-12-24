from math import log,sqrt,exp,erf,pi,isfinite

def cdf(x):
    return (1+erf(x/sqrt(2)))/2

def pdf(x):
    return exp(-x*x/2)/sqrt(2*pi)

def calculate(s,k,t,r,vol,kind="call",q=0.0):
    values=[s,k,t,r,vol,q]

    if not all(isfinite(x) for x in values):
        raise ValueError("Nonfinite input")

    if min(s,k,t,vol)<=0:
        raise ValueError("Invalid inputs")

    if kind not in ("call","put"):
        raise ValueError("Invalid option type")

    d1=(log(s/k)+(r-q+vol**2/2)*t)/(vol*sqrt(t))
    d2=d1-vol*sqrt(t)

    discount=exp(-r*t)
    dividend=exp(-q*t)

    if kind=="call":
        price=s*dividend*cdf(d1)-k*discount*cdf(d2)
        delta=dividend*cdf(d1)
    else:
        price=k*discount*cdf(-d2)-s*dividend*cdf(-d1)
        delta=dividend*(cdf(d1)-1)

    gamma=dividend*pdf(d1)/(s*vol*sqrt(t))
    vega=s*dividend*pdf(d1)*sqrt(t)/100

    return {
        "model":"Black-Scholes-Merton",
        "theoretical_price":price,
        "delta":delta,
        "gamma":gamma,
        "vega_per_vol_point":vega,
        "live_quote":False,
        "trade_ready":False
    }
