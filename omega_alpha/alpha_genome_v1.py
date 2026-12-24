import math
import json
import statistics as st
from pathlib import Path
from datetime import datetime, timezone
from explosion_v1 import fetch_bars, clean, SYMBOLS

ROOT = Path(__file__).resolve().parent

HORIZON = 5
EXPLOSION = 0.08

def features(b,i):
    c = [x["c"] for x in b[i-60:i+1]]
    v = [x["v"] for x in b[i-60:i+1]]

    r = [
        math.log(c[j]/c[j-1])
        for j in range(1,len(c))
    ]

    vol10 = st.pstdev(r[-10:])
    vol60 = st.pstdev(r)

    resistance = max(
        x["h"] for x in b[i-20:i]
    )

    return {
        "compression":
            vol10/max(vol60,1e-9),
        "relative_volume":
            v[-1]/max(st.mean(v[-21:-1]),1),
        "momentum_5":
            c[-1]/c[-6]-1,
        "momentum_21":
            c[-1]/c[-22]-1,
        "distance_high":
            c[-1]/resistance-1,
        "trend_20":
            c[-1]/st.mean(c[-20:])-1,
        "trend_50":
            c[-1]/st.mean(c[-50:])-1,
        "volatility":vol10
    }

def build(data):
    rows = []

    for symbol,bars in data.items():
        b = clean(bars)

        for i in range(
            60,len(b)-HORIZON,HORIZON
        ):
            future = max(
                x["c"]
                for x in b[i+1:i+HORIZON+1]
            )

            gain = future/b[i]["c"]-1

            rows.append({
                "symbol":symbol,
                "date":b[i]["t"],
                "end_date":b[i+HORIZON]["t"],
                "features":features(b,i),
                "event":int(gain>=EXPLOSION)
            })

    return sorted(
        rows,key=lambda x:x["date"]
    )

def train(rows):
    positives = [
        r for r in rows if r["event"]
    ]
    negatives = [
        r for r in rows if not r["event"]
    ]

    if min(len(positives),len(negatives)) < 20:
        raise ValueError("INSUFFICIENT_EVENTS")

    model = {}

    for key in rows[0]["features"]:
        a = [
            r["features"][key]
            for r in positives
        ]
        b = [
            r["features"][key]
            for r in negatives
        ]

        mean = st.mean(a+b)
        sd = max(st.pstdev(a+b),1e-9)

        effect = (
            st.mean(a)-st.mean(b)
        )/sd

        model[key] = {
            "mean":mean,
            "sd":sd,
            "weight":max(-2,min(2,effect))
        }

    return model

def score(row,model):
    total = 0
    norm = 0

    for key,m in model.items():
        z = (
            row["features"][key]-m["mean"]
        )/m["sd"]

        z = max(-3,min(3,z))
        total += z*m["weight"]
        norm += abs(m["weight"])

    return total/max(norm,1e-9)

def evaluate(rows,model,threshold):
    selected = [
        r for r in rows
        if score(r,model)>=threshold
    ]

    tp = sum(r["event"] for r in selected)
    fp = len(selected)-tp
    events = sum(r["event"] for r in rows)

    base = events/max(len(rows),1)
    precision = tp/max(len(selected),1)

    return {
        "samples":len(rows),
        "events":events,
        "alerts":len(selected),
        "true_positives":tp,
        "false_positives":fp,
        "precision":round(precision,4),
        "recall":round(tp/max(events,1),4),
        "base_rate":round(base,4),
        "lift":round(
            precision/max(base,1e-9),4
        )
    }

def main():
    print("GHAZI ALPHA GENOME OMEGA")

    data = fetch_bars(SYMBOLS)
    rows = build(data)

    dates = sorted({
        r["date"] for r in rows
    })

    if len(dates)<30:
        raise SystemExit("INSUFFICIENT_HISTORY")

    cut1 = dates[int(len(dates)*0.60)]
    cut2 = dates[int(len(dates)*0.80)]

    training = [
        r for r in rows
        if r["end_date"]<cut1
    ]

    validation = [
        r for r in rows
        if r["date"]>=cut1
        and r["end_date"]<cut2
    ]

    test = [
        r for r in rows
        if r["date"]>=cut2
    ]

    if min(
        len(training),
        len(validation),
        len(test)
    )<50:
        raise SystemExit("INSUFFICIENT_SAMPLES")

    model = train(training)

    thresholds = [
        -0.5,-0.25,0,0.25,
        0.5,0.75,1.0
    ]

    candidates = []

    for t in thresholds:
        result = evaluate(
            validation,model,t
        )

        if result["alerts"]>=20:
            candidates.append((t,result))

    if not candidates:
        raise SystemExit(
            "NO_VALID_THRESHOLD"
        )

    threshold,val = max(
        candidates,
        key=lambda x:x[1]["lift"]
    )

    final = evaluate(
        test,model,threshold
    )

    report = {
        "timestamp":datetime.now(
            timezone.utc
        ).isoformat(),
        "target":"8_PERCENT_UPSIDE",
        "horizon_sessions":HORIZON,
        "training_samples":len(training),
        "threshold":threshold,
        "validation":val,
        "out_of_sample":final,
        "model":model,
        "status":(
            "RESEARCH_CANDIDATE"
            if final["lift"]>1.2
            and final["alerts"]>=20
            else "NOT_VALIDATED"
        )
    }

    p = ROOT/"alpha_genome_latest.json"
    p.write_text(json.dumps(report,indent=2))

    print("\n=== FEATURE IMPORTANCE ===")

    for k,m in sorted(
        model.items(),
        key=lambda x:abs(x[1]["weight"]),
        reverse=True
    ):
        print(k,round(m["weight"],4))

    print("\n=== UNSEEN TEST DATA ===")

    for k,v in final.items():
        print(k.upper()+":",v)

    print("STATUS:",report["status"])
    print("ALPHA GENOME COMPLETE")

if __name__ == "__main__":
    main()
