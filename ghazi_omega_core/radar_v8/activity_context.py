"""Private, causal underlying activity context used by the existing radar.

No option valuation, direction prediction or trading action. Same-clock
normalization only uses earlier sessions and completed contiguous bars.
The fitted anomaly model excludes the query bar; change points describe
the already-observed prefix, not the time they would have been detected.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median
from math import isfinite, log, log1p
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
MIN_SLOT_SESSIONS = 5
MIN_TRAIN = 60
MAX_TRAIN = 240
MIN_REGIME = 18


def prior_slot_features(bars, minutes, calendar, reference):
    """Return dated vectors using past-only, same-session data, never fill gaps."""
    if minutes not in (5,15) or reference.tzinfo is None:
        raise ValueError("Invalid activity timeframe")
    step = timedelta(minutes=minutes)
    slots = defaultdict(list)
    vectors = []
    previous = None
    last_seen = None
    for row in bars:
        stamp = row.get("timestamp")
        if not isinstance(stamp,datetime) or stamp.tzinfo is None:
            raise ValueError("Missing bar timestamp")
        if last_seen is not None and stamp <= last_seen:
            raise ValueError("Unordered or duplicate bars")
        last_seen = stamp
        if stamp+step > reference:
            continue
        day = stamp.astimezone(NY).date()
        bounds = calendar.get(day)
        if bounds is None or not bounds[0]<=stamp or stamp+step>bounds[1]:
            previous = None
            continue
        offset = (stamp-bounds[0]).total_seconds()
        if offset % (minutes*60):
            raise ValueError("Misaligned bar")
        slot = int(offset // (minutes*60))
        try:
            c,h,l,v = (float(row[k]) for k in ("close","high","low","volume"))
        except (ValueError,TypeError,KeyError):
            raise ValueError("Invalid activity OHLCV") from None
        if not all(map(isfinite,(c,h,l,v))) or min(c,h,l)<=0 or v<0 or not l<=c<=h:
            raise ValueError("Invalid activity OHLCV")
        if previous is not None and previous[0]+step == stamp and previous[1] == day:
            raw = (abs(log(c)-log(previous[2])),log(h)-log(l),v)
            history = [value for earlier,value in slots[slot] if earlier<day]
            if len(history)>=MIN_SLOT_SESSIONS:
                base = [median(r[i] for r in history) for i in range(3)]
                if base[2]>0:
                    feature = tuple(log1p(x/max(b,1e-6)) for x,b in zip(raw,base))
                    vectors.append((stamp,feature))
            slots[slot].append((day,raw))
        previous = (stamp,day,c)
    return vectors


def _insufficient(status):
    return {"status":status,"research_only":True,"trade_ready":False}


def activity_context(bars, minutes, calendar, reference):
    """Compute a bounded frozen-fit anomaly and a current-session regime audit."""
    result={"status":"CONTEXT_ONLY","research_only":True,"trade_ready":False,
            "source":"ALPACA_IEX_PARTIAL_EXCHANGE",
            "normalization":"EARLIER_SESSIONS_SAME_CLOCK_NO_GAP_FILL",
            "anomaly":_insufficient("INSUFFICIENT_COMPARABLE_HISTORY"),
            "regime":_insufficient("INSUFFICIENT_CONTIGUOUS_PREFIX")}
    features=prior_slot_features(bars,minutes,calendar,reference)
    step=timedelta(minutes=minutes)
    if not features or not bars or features[-1][0]!=bars[-1]["timestamp"]:
        return dict(result,status="LATEST_BAR_NOT_COMPARABLE")
    stamp,query=features[-1]
    if stamp.astimezone(NY).date()!=reference.astimezone(NY).date() or not (
            step<=reference-stamp<=step+timedelta(minutes=5)):
        return dict(result,status="STALE_OR_INCOMPLETE_LATEST_BAR")
    # Freeze all anomaly fitting before today's session: repeated observations
    # during an event must not silently train away this day's unusual behavior.
    day=stamp.astimezone(NY).date()
    train=[item for item in features[:-1] if item[0].astimezone(NY).date()<day][-MAX_TRAIN:]
    result["completed_through"]=(stamp+step).isoformat()
    result["latest_features"]={"absolute_return_ratio_log1p":query[0],
        "range_ratio_log1p":query[1],"volume_ratio_log1p":query[2]}
    training_days={t.astimezone(NY).date() for t,_ in train}
    if len(train)<MIN_TRAIN or len(training_days)<3:
        return result
    # Pin model hyperparameters; rank/threshold is descriptive, not probability.
    try:
        from pyod.models.iforest import IForest
        import numpy as np
    except ModuleNotFoundError as exc:
        if exc.name in ("pyod","numpy"):
            result["anomaly"]=_insufficient("PYOD_NOT_INSTALLED")
        else:
            raise
    else:
        x=np.asarray([v for _,v in train],dtype=float)
        model=IForest(n_estimators=64,max_samples=min(128,len(x)),contamination=.05,
                     random_state=42,n_jobs=1)
        model.fit(x)
        score=float(model.decision_function(np.asarray([query],dtype=float))[0])
        threshold=float(model.threshold_)
        if not isfinite(score) or not isfinite(threshold):
            raise ValueError("Non-finite anomaly score")
        result["anomaly"]={"status":"FROZEN_FIT_SCORED","method":"PYOD_IFOREST",
            "training_rows":len(train),"earlier_training_sessions":len(training_days),
            "training_through":(train[-1][0]+step).isoformat(),"score":score,
            "training_threshold":threshold,"above_training_threshold":score>threshold,
            "prior_score_percentile":float(np.mean(model.decision_scores_<=score)),
            "threshold_contamination_assumption":.05,"probability":None,
            "research_only":True,"trade_ready":False}

    # Regime changes only on the contiguous current-session suffix. No overnight
    # jump or missing bar is treated as a change. Scaling uses the earlier prefix.
    suffix=[features[-1]]
    for item in reversed(features[:-1]):
        if item[0]+step!=suffix[-1][0] or item[0].astimezone(NY).date()!=stamp.astimezone(NY).date():
            break
        suffix.append(item)
    suffix=list(reversed(suffix))
    if len(suffix)<MIN_REGIME:
        return result
    prior=[v for t,v in train if t<suffix[0][0]]
    if len(prior)<MIN_TRAIN:
        result["regime"]=_insufficient("INSUFFICIENT_PRE_SESSION_SCALING")
        return result
    try:
        import numpy as np
        import ruptures as rpt
    except ModuleNotFoundError as exc:
        if exc.name in ("ruptures","numpy"):
            result["regime"]=_insufficient("RUPTURES_NOT_INSTALLED")
            return result
        raise
    raw=np.asarray([v for _,v in suffix],dtype=float)
    baseline=np.asarray(prior,dtype=float)
    center=np.median(baseline,axis=0)
    scale=np.maximum(np.quantile(baseline,.75,axis=0)-np.quantile(baseline,.25,axis=0),.1)
    signal=(raw-center)/scale
    penalty=3*log(len(signal))
    breaks=rpt.Pelt(model="l2",min_size=4,jump=1).fit(signal).predict(pen=penalty)
    # ruptures returns the terminal index too; do not treat it as a break.
    internal=[i for i in breaks if 0<i<len(signal)]
    regime={"status":"OBSERVED_PREFIX_SEGMENTED","method":"RUPTURES_PELT_L2",
        "prefix_bars":len(signal),"change_points":len(internal),"penalty":penalty,
        "historical_boundary_not_detection_timestamp":True,"direction_probability":None,
        "observed_through":(stamp+step).isoformat(),"research_only":True,"trade_ready":False}
    if internal:
        i=internal[-1]
        before=internal[-2] if len(internal)>1 else 0
        shift=np.median(raw[i:],axis=0)-np.median(raw[before:i],axis=0)
        regime.update(last_boundary=suffix[i][0].isoformat(),bars_since_boundary=len(signal)-i,
                      normalized_absolute_return_shift=float(shift[0]),
                      normalized_range_shift=float(shift[1]),normalized_volume_shift=float(shift[2]))
    result["regime"]=regime
    return result
