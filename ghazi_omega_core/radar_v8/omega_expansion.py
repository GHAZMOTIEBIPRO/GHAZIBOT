import math
import json
import re
import statistics
import unittest

from datetime import datetime, timezone
from pathlib import Path

MODULES = {
    "market": [
        "Market Regime",
        "Market Breadth",
        "Relative Strength",
        "Liquidity Mapping",
        "Volume Profile",
        "Intermarket Analysis",
        "Opening Range",
        "Market Internals",
        "Sector Rotation",
        "Volatility Regime",
        "Market Structure",
        "VWAP",
        "Wyckoff",
        "VSA",
        "SMC",
        "ICT",
        "Multi Timeframe",
        "Price Action"
    ],
    "options": [
        "Unusual Options Activity",
        "Options Flow",
        "Sweep Detection",
        "Block Trades",
        "Gamma Exposure",
        "Gamma Flip",
        "Call Walls",
        "Put Walls",
        "IV Acceleration",
        "Volume Acceleration",
        "Volume OI",
        "0DTE Radar",
        "Quote Acceleration",
        "Spread Guard"
    ],
    "stocks": [
        "Low Float Scanner",
        "Short Squeeze Radar",
        "Relative Volume",
        "Pre Market Scanner",
        "After Hours Scanner",
        "Gap Scanner",
        "SEC Filings Monitor",
        "Insider Trading Monitor",
        "Dilution Detector",
        "Halt Monitor",
        "FDA Catalyst",
        "Earnings Catalyst",
        "Momentum Scanner",
        "Breakout Scanner",
        "Volatility Squeeze"
    ],
    "intelligence": [
        "GHAZI EARLY WARNING",
        "GHAZI TRAP DETECTOR",
        "GHAZI NEWS INTELLIGENCE",
        "GHAZI PATTERN MEMORY",
        "GHAZI ERROR LAB",
        "GHAZI MARKET DNA",
        "GHAZI SMART CONSENSUS",
        "GHAZI DATA GUARD",
        "GHAZI REPLAY",
        "GHAZI RISK GUARD"
    ],
    "ai": [
        "Technical Intelligence",
        "Liquidity Intelligence",
        "Options Intelligence",
        "News Intelligence",
        "Statistical Intelligence",
        "Risk Intelligence",
        "Learning Intelligence"
    ]
}

PROJECTS = [
    "Microsoft Qlib",
    "VectorBT",
    "NautilusTrader",
    "FinRL",
    "FinGPT",
    "FinBERT",
    "PyOD",
    "STUMPY",
    "ruptures",
    "MLflow",
    "DuckDB",
    "Polars",
    "OpenBB",
    "QuantStats",
    "Evidently",
    "River",
    "XGBoost",
    "LightGBM",
    "CatBoost",
    "PyTorch",
    "Optuna",
    "SHAP"
]

SOURCES = [
    "Alpaca",
    "SEC EDGAR",
    "FRED",
    "CBOE",
    "FINRA",
    "Nasdaq",
    "Federal Reserve",
    "FDA",
    "GDELT",
    "TradingView"
]

def valid_number(x):
    return (
        isinstance(x, (float, int))
        and not isinstance(x, bool)
        and math.isfinite(x)
    )

def mean(values):
    return statistics.mean(values) if values else None

def anomaly(values, current):
    if len(values) < 20:
        return None
    if not all(valid_number(v) for v in values + [current]):
        return None
    center = statistics.median(values)
    mad = statistics.median(
        abs(v-center) for v in values
    )
    if mad <= 0:
        return None
    return 0.6745*(current-center)/mad

def market_intelligence(bars):
    if len(bars) < 51:
        return {"status": "INSUFFICIENT_DATA"}

    try:
        c = [float(b["close"]) for b in bars]
        h = [float(b["high"]) for b in bars]
        l = [float(b["low"]) for b in bars]
        v = [float(b["volume"]) for b in bars]
    except (KeyError, ValueError, TypeError):
        return {"status": "INVALID_DATA"}

    if not all(math.isfinite(x) for x in c+h+l+v):
        return {"status": "INVALID_DATA"}

    if any(
        low <= 0 or not low <= close <= high or vol < 0
        for low, close, high, vol in zip(l,c,h,v)
    ):
        return {"status": "INVALID_DATA"}

    ma20 = mean(c[-20:])
    ma50 = mean(c[-50:])

    regime = "RANGE"
    if c[-1] > ma20 > ma50:
        regime = "BULLISH"
    elif c[-1] < ma20 < ma50:
        regime = "BEARISH"

    resistance = max(h[-21:-1])
    support = min(l[-21:-1])

    base_volume = mean(v[-21:-1])
    rvol = v[-1]/base_volume if base_volume > 0 else None

    returns = [
        c[i]/c[i-1]-1
        for i in range(1,len(c))
    ]

    short_vol = statistics.pstdev(returns[-10:])
    long_vol = statistics.pstdev(returns[-40:])

    squeeze = long_vol > 0 and short_vol < long_vol*0.6

    bull_breakout = c[-1] > resistance
    bear_breakout = c[-1] < support

    bull_trap = h[-1] > resistance and c[-1] <= resistance
    bear_trap = l[-1] < support and c[-1] >= support

    return {
        "status": "RESEARCH",
        "regime": regime,
        "support": support,
        "resistance": resistance,
        "relative_bar_volume": rvol,
        "momentum_pct": 100*(c[-1]/c[-6]-1),
        "volatility_squeeze": squeeze,
        "bull_breakout": bull_breakout,
        "bear_breakout": bear_breakout,
        "possible_bull_trap": bull_trap,
        "possible_bear_trap": bear_trap,
        "volume_anomaly": anomaly(v[-41:-1],v[-1]),
        "trade_ready": False
    }

def options_intelligence(data):
    volume = data.get("volume")
    baseline = data.get("baseline_volume")
    oi = data.get("open_interest")
    bid = data.get("bid")
    ask = data.get("ask")

    if not all(valid_number(x) for x in
               [volume,baseline,oi,bid,ask]):
        return {"status": "MISSING_DATA"}

    if volume < 0 or baseline <= 0 or oi < 0:
        return {"status": "INVALID_DATA"}

    if not 0 < bid <= ask:
        return {"status": "INVALID_QUOTE"}

    spread = 100*(ask-bid)/((ask+bid)/2)
    rvol = volume/baseline

    return {
        "status": "RESEARCH",
        "relative_volume": rvol,
        "volume_oi": volume/oi if oi > 0 else None,
        "spread_pct": spread,
        "unusual_activity_candidate": rvol >= 3 and spread <= 15,
        "source_verified": False,
        "trade_ready": False
    }

def stock_intelligence(stock):
    price = stock.get("price")
    if not valid_number(price) or not 0 < price < 20:
        return {"status": "EXCLUDED"}

    rvol = stock.get("relative_volume")
    momentum = stock.get("momentum_pct")
    reasons = []
    score = 0

    if valid_number(rvol) and rvol >= 3:
        score += 25
        reasons.append("VOLUME_SURGE")

    if valid_number(momentum) and momentum >= 3:
        score += 15
        reasons.append("MOMENTUM")

    for key, points in [
        ("breakout",20),
        ("verified_catalyst",20),
        ("volatility_squeeze",10)
    ]:
        if stock.get(key) is True:
            score += points
            reasons.append(key)

    floating = stock.get("float_shares")
    if valid_number(floating) and 0 < floating <= 20_000_000:
        score += 10
        reasons.append("LOW_FLOAT")

    if stock.get("dilution_risk") is True:
        score = max(0,score-30)

    if stock.get("halted") is True:
        score = 0

    return {
        "status": "RESEARCH",
        "score": score,
        "reasons": reasons,
        "risk_verified": False,
        "trade_ready": False
    }

def project_inventory():
    """Report repository evidence; this never asserts installation on a device."""
    names=list(dict.fromkeys(PROJECTS+["QuantLib"]))
    verified=set()
    candidates={}
    try:
        record=json.loads((Path(__file__).resolve().parents[1]/"model_registry.json").read_text())
        evidence=record.get("research_ci_evidence",{})
        if (evidence.get("scope")=="PRIVATE_RESEARCH_CI_ONLY_NOT_PRODUCTION"
                and re.fullmatch(r"[0-9a-f]{40}",str(evidence.get("verified_commit","")))
                and type(evidence.get("workflow_run")) is int and evidence["workflow_run"]>0
                and type(evidence.get("tests_passed")) is int and evidence["tests_passed"]>0):
            verified={str(k).casefold() for k in evidence.get("engines",[])
                      if record.get("models",{}).get(k)=="implemented"}
        review=record.get("source_review",{})
        for row in review.get("candidates",[]):
            if not isinstance(row,dict) or row.get("status") not in ("SOURCE_SAMPLE_REVIEWED_NOT_INSTALLED","PRIVATE_RESEARCH_LOCAL_FIXTURE_VERIFIED"):
                continue
            name=row.get("name")
            if not isinstance(name,str) or not name:
                continue
            candidates[name.casefold()]=row
            if name.casefold() not in {n.casefold() for n in names}:
                names.append(name)
    except (OSError,ValueError,TypeError,AttributeError):
        # Missing/malformed metadata cannot upgrade an unverified project.
        names=list(dict.fromkeys(PROJECTS+["QuantLib"]))
        verified=set()
        candidates={}
    result=[]
    for name in names:
        key=name.casefold()
        if key in verified:
            result.append({"name":name,"status":"PRIVATE_RESEARCH_CI_VERIFIED",
                           "verified_commit":evidence["verified_commit"],
                           "workflow_run":evidence["workflow_run"],
                           "tests_passed":evidence["tests_passed"],
                           "production_verified":False,"device_install_verified":False})
        elif key in candidates:
            row=candidates[key]
            status=row["status"]
            if status=="PRIVATE_RESEARCH_LOCAL_FIXTURE_VERIFIED" and (
                    row.get("integration",{}).get("scope")!="OFFLINE_SYNTHETIC_FIXTURES_NOT_PRODUCTION"
                    or record.get("models",{}).get(key)!="implemented"):
                status="SOURCE_SAMPLE_REVIEWED_NOT_INSTALLED"
            result.append({"name":name,"status":status,
                           "license":row.get("license"),"repository":row.get("repository"),
                           "priority":row.get("priority"),"production_verified":False,
                           "device_install_verified":False})
        else:
            result.append({"name":name,"status":"LICENSE_AND_COMPATIBILITY_REVIEW"})
    return result

def roadmap():
    return {
        "project": "GHAZI MASTER OMEGA",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "modules": {
            group: [
                {"name": name,
                 "status": "REQUIRES_INTEGRATION_AND_VALIDATION"}
                for name in names
            ]
            for group,names in MODULES.items()
        },
        "projects": project_inventory(),
        "sources": [
            {"name": s, "status": "ACCESS_AND_TERMS_REVIEW"}
            for s in SOURCES
        ],
        "implemented_research_functions": [
            "market_intelligence",
            "options_intelligence",
            "stock_intelligence",
            "anomaly"
        ],
        "auto_trade": False,
        "publication": False
    }

class Tests(unittest.TestCase):

    def test_anomaly(self):
        self.assertIsNone(anomaly([1,2],100))

    def test_market_missing(self):
        self.assertEqual(
            market_intelligence([])["status"],
            "INSUFFICIENT_DATA"
        )

    def test_options_missing(self):
        self.assertEqual(
            options_intelligence({})["status"],
            "MISSING_DATA"
        )

    def test_options_valid(self):
        result = options_intelligence({
            "volume":300,
            "baseline_volume":100,
            "open_interest":500,
            "bid":1,
            "ask":1.1
        })
        self.assertTrue(result["unusual_activity_candidate"])
        self.assertFalse(result["trade_ready"])

    def test_stock_limit(self):
        self.assertEqual(
            stock_intelligence({"price":20})["status"],
            "EXCLUDED"
        )

    def test_halt(self):
        result = stock_intelligence({
            "price":5,
            "relative_volume":10,
            "momentum_pct":20,
            "halted":True
        })
        self.assertEqual(result["score"],0)

    def test_market_valid(self):
        bars = [
            {"close":100+i,
             "high":101+i,
             "low":99+i,
             "volume":1000}
            for i in range(60)
        ]
        self.assertEqual(
            market_intelligence(bars)["regime"],
            "BULLISH"
        )

if __name__ == "__main__":
    import sys
    if "--test" in sys.argv:
        unittest.main(argv=[sys.argv[0]])
    else:
        print(json.dumps(roadmap(),indent=2))
