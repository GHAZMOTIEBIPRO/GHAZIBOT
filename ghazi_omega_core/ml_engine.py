import math
from datetime import datetime, timezone
from statistics import mean

def sigmoid(x):
    return 1/(1+math.exp(-max(-35,min(35,x))))

def fit(rows, epochs=200, rate=0.03):
    if len(rows)<200:
        return {
            "status":"INSUFFICIENT_DATA",
            "required":200
        }

    # Normalize offsets before splitting and purging overlapping labels.
    def utc(value):
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if t.tzinfo is None:
            raise ValueError("Timezone required")
        return t.astimezone(timezone.utc)

    if not isinstance(epochs, int) or not 1 <= epochs <= 10000:
        raise ValueError("Invalid epochs")
    if not math.isfinite(rate) or not 0 < rate <= 1:
        raise ValueError("Invalid learning rate")
    ordered=sorted(
        (dict(r, time=utc(r["time"]), label_end=utc(r["label_end"]))
         for r in rows), key=lambda r:r["time"])
    if any(r["label_end"] <= r["time"] for r in ordered):
        raise ValueError("Invalid label chronology")
    if len({r["time"] for r in ordered})!=len(ordered):
        raise ValueError("Duplicate timestamps")

    cut=int(len(ordered)*0.8)
    train=ordered[:cut]
    test=ordered[cut:]

    if any(r["label_end"]>=test[0]["time"]
           for r in train):
        train=[
            r for r in train
            if r["label_end"]<test[0]["time"]
        ]

    if len(train)<100 or len(test)<30:
        return {"status":"INSUFFICIENT_SPLIT"}

    if any(r["label"] not in (0,1) for r in ordered):
        raise ValueError("Invalid label")

    positives=sum(int(r["label"]) for r in train)
    negatives=len(train)-positives
    if not positives or not negatives:
        return {"status":"SINGLE_CLASS"}
    # Only the purged training partition determines the class prior.
    prior=positives/len(train)
    class_weights=(len(train)/(2*negatives),len(train)/(2*positives))

    size=len(train[0]["features"])

    if size<1:
        raise ValueError("Empty features")

    for row in ordered:
        if len(row["features"])!=size:
            raise ValueError("Feature mismatch")
        if not all(math.isfinite(float(x))
                   for x in row["features"]):
            raise ValueError("Invalid feature")

    centers=[
        mean(float(r["features"][i]) for r in train)
        for i in range(size)
    ]

    scales=[
        max(1e-8,math.sqrt(mean(
            (float(r["features"][i])-centers[i])**2
            for r in train
        )))
        for i in range(size)
    ]

    def transform(row):
        return [
            max(-10,min(10,
                (float(x)-m)/s))
            for x,m,s in zip(
                row["features"],centers,scales
            )
        ]

    weights=[0.0]*size
    bias=0.0
    samples=[(transform(r),int(r["label"])) for r in train]

    for _ in range(epochs):
        gradient=[0.0]*size
        bg=0.0

        for x,label in samples:
            p=sigmoid(
                bias+sum(a*b for a,b in zip(weights,x))
            )
            error=(p-label)*class_weights[label]
            bg+=error

            for i in range(size):
                gradient[i]+=error*x[i]

        for i in range(size):
            weights[i]-=rate*(
                gradient[i]/len(train)+0.001*weights[i]
            )

        bias-=rate*bg/len(train)

    # Undo the class-weight odds shift for both scoring and saved parameters.
    # This is a prior correction, not evidence of probability calibration.
    bias+=math.log(positives/negatives)
    probabilities=[
        sigmoid(bias+sum(
            a*b for a,b in zip(weights,transform(r))
        ))
        for r in test
    ]

    labels=[r["label"] for r in test]

    accuracy=mean(
        int((p>=0.5)==bool(y))
        for p,y in zip(probabilities,labels)
    )

    brier=mean(
        (p-y)**2 for p,y in zip(probabilities,labels)
    )

    baseline_label=int(prior>=0.5)
    recalls=[
        mean(int((p>=0.5)==bool(c)) for p,y in zip(probabilities,labels) if y==c)
        for c in (0,1) if c in labels
    ]

    baseline=mean(
        int(y==baseline_label) for y in labels
    )

    return {
        "status":"RESEARCH_TRAINED",
        "model":"logistic_regression",
        "train_samples":len(train),
        "test_samples":len(test),
        "accuracy":accuracy,
        "balanced_accuracy":mean(recalls) if len(recalls)==2 else None,
        "class_weights":{str(i):w for i,w in enumerate(class_weights)},
        "train_positive_rate":prior,
        "baseline_accuracy":baseline,
        "accuracy_lift":accuracy-baseline,
        "baseline_brier_score":mean((prior-y)**2 for y in labels),
        "brier_score":brier,
        "weights":weights,
        "bias":bias,
        "centers":centers,
        "scales":scales,
        "calibrated":False,
        "trade_ready":False
    }
