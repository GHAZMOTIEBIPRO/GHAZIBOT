"""Local-only 5m SIP replay. Read a private JSON envelope on stdin, emit aggregates."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import math
from statistics import mean, pstdev
import sys
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def clean(symbol, rows, days, asof):
    book, invalid, reasons = defaultdict(dict), set(), Counter()
    for row in rows:
        stamp = datetime.fromisoformat(row["timestamp"])
        if not stamp.tzinfo or stamp > asof or row["symbol"] != symbol:
            raise ValueError("future, naive or mixed symbol")
        local = stamp.astimezone(ET)
        day = local.date().isoformat()
        minute = local.hour * 60 + local.minute - 570
        if day not in days or not 0 <= minute < 390:
            continue
        values = tuple(row[k] for k in ("open", "high", "low", "close", "volume", "vwap"))
        o, h, l, c, _, w = values
        if (minute % 5 or local.second or local.microsecond or
                not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in values)
                or not l <= min(o, c) <= max(o, c) <= h):
            invalid.add(day)
            reasons["invalid"] += 1
        elif minute in book[day]:
            if book[day][minute] != values:
                invalid.add(day)
                reasons["conflicts"] += 1
            else:
                reasons["duplicates"] += 1
        else:
            book[day][minute] = values
    reasons["missing_slots"] = sum(78 - len(book[d]) for d in days)
    result = {d: [book[d][i] for i in range(0,390,5)] for d in sorted(days)
              if d not in invalid and len(book[d]) == 78}
    return result, dict(reasons, complete=len(result), expected=len(days))


def features(bars, breadth):
    close = bars[-1][3]
    changes = [b[3]/a[3]-1 for a,b in zip(bars,bars[1:])]
    vwap = sum(b[4]*b[5] for b in bars)/sum(b[4] for b in bars)
    high, low = max(b[1] for b in bars[:6]), min(b[2] for b in bars[:6])
    trend = close/bars[-4][3]-1
    reversal = -changes[-1] if changes[-1]*trend < 0 else 0
    vol = pstdev(changes[:-1])
    burst = int(abs(changes[-1]) > 2*vol and bars[-1][4] > mean(b[4] for b in bars[:-1]))
    # Approximate volume profile using one price bin per bar, not trade-level volume.
    bins = Counter()
    for b in bars:
        bins[round(1000*b[5]/bars[0][0])] += b[4]
    return [trend, reversal, burst, vol, int(close>high)-int(close<low),
            close/vwap-1, breadth, close/bars[0][0]-bins.most_common(1)[0][0]/1000]


def examples(panel, symbol):
    data = {}
    for day in sorted(set.intersection(*(set(s) for s in panel.values()))):
        bars = panel[symbol][day]
        data[day] = []
        for i in range(8,70,3):
            breadth = mean(book[day][i][3] > book[day][0][0] for book in panel.values())
            x = features(bars[:i+1], breadth)
            # 20 minutes after feature close, next non-overlapping 15m open-to-open.
            data[day].append((x, 10000*(bars[i+8][0]/bars[i+5][0]-1)))
    return data


def folds(days):
    for i in range(30,len(days),10):
        yield days[:i-6], days[i-6:i-1], days[i:i+10]


def experiment(data):
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline

    def arrays(ds):
        x, ret = zip(*(r for d in ds for r in data[d]))
        return np.array(x), np.array(ret) > 0, np.array(ret)

    scores = defaultdict(list)
    periods = []
    for train, cal, test in folds(sorted(data)):
        x,y,_ = arrays(train)
        a,b,_ = arrays(cal)
        z,t,r = arrays(test)
        if min(len(set(y)),len(set(b))) < 2:
            raise ValueError("degenerate training or calibration")
        probs = {"prior":np.full(len(t),y.mean()), "always_up":np.ones(len(t)),
                 "opening_breakout":(z[:,4]+1)/2, "above_vwap":(z[:,5]>0).astype(float)}
        models = {"linear":make_pipeline(StandardScaler(),LogisticRegression()),
                  "boost":HistGradientBoostingClassifier(max_iter=40,max_leaf_nodes=7,
                                                          random_state=10,early_stopping=False)}
        for name, model in models.items():
            model.fit(x,y)
            raw = model.decision_function(z)
            probs[name] = model.predict_proba(z)[:,1]
            platt = LogisticRegression().fit(model.decision_function(a)[:,None],b)
            probs[name+"_cal"] = platt.predict_proba(raw[:,None])[:,1]
        periods.append([train[-1],cal[-1],test[0],test[-1]])
        for key,p in probs.items():
            scores[key].extend(zip(p,t,r))
    if not periods:
        raise ValueError("insufficient common sessions")
    out = {}
    for key, rows in scores.items():
        p,t,r = np.array(rows).T
        take = p > .5
        out[key] = dict(brier=round(float(np.mean((p-t)**2)),6),
                        calibration_bias=round(float(np.mean(p-t)),6),
                        trades=int(take.sum()), windows=len(t),
                        net_bp_per_window={str(cost):round(float(np.mean((r-cost)*take)),4)
                                           for cost in (6,12,22)})
    return {"train_end_cal_end_test_bounds":periods,"models":out,"promotion_allowed":False}


def run(doc):
    if doc["private_research_allowed"] is not True or doc["feed"] != "sip" or doc["minutes"] != 5:
        raise ValueError("scope")
    cutoff = datetime.fromisoformat(doc["asof"])
    if cutoff.tzinfo is None or cutoff > datetime.now(timezone.utc):
        raise ValueError("asof")
    days = {s["date"] for s in doc["calendar"] if s["open"] == s["date"]+"T09:30:00"
            and s["close"] == s["date"]+"T16:00:00" and s["date"] < cutoff.astimezone(ET).date().isoformat()}
    panel, quality = {}, {}
    for sym, rows in doc["bars"].items():
        panel[sym],quality[sym] = clean(sym, rows, days, cutoff)
    return {"quality":quality,"origin":"Alpaca SIP historical, single lineage",
            "asof":doc["asof"], "results":{s:experiment(examples(panel,s)) for s in panel}}


if __name__ == "__main__":
    print(json.dumps(run(json.load(sys.stdin)), indent=2, allow_nan=False))
