"""V6 private underlying-direction research; no orders."""
import argparse
import json
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.utils.class_weight import compute_sample_weight
from sklearn.metrics import balanced_accuracy_score, matthews_corrcoef, average_precision_score
from .intraday_research import fetch_intraday, feature_engine, FEATURES, build_models, risk_metrics
from .historical_research import credentials, SYMBOLS

HORIZONS=(15,30,60)
LEGACY_POLICY="FIXED_GRID_V1"
THRESHOLD_POLICY="VALIDATION_ADAPTIVE_V2"

def drift_audit(y,p):
    from river.drift import ADWIN
    detector=ADWIN(delta=.002)
    changes=0
    for actual,prob in zip(y,p):
        detector.update(float((actual-prob)**2))
        changes+=int(detector.drift_detected)
    return changes

def select_threshold(val,p,*,diagnostics=None,policy=THRESHOLD_POLICY):
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    p=np.asarray(p,dtype=float)
    if p.ndim!=1 or len(p)!=len(val) or not np.isfinite(p).all() or np.any((p<0)|(p>1)):
        raise ValueError("Invalid validation probability series")
    if policy not in (LEGACY_POLICY,THRESHOLD_POLICY):
        raise ValueError("Unknown threshold policy")
    grid=[.35,.4,.45,.5,.55,.6,.65,.7,.75]
    # For rare targets, calibrated probabilities can all sit below 0.35.
    # Add only predeclared quantiles of the *validation* predictions.
    # No test predictions, returns or labels enter the proposal.
    # A constant model supplies no ranking evidence.
    if policy==THRESHOLD_POLICY and len(p)>0 and np.ptp(p)>1e-8:
        grid=sorted(set(grid+[float(x) for x in np.quantile(p,[.5,.65,.8,.9,.95]) if 0<x<1]))
    study=optuna.create_study(direction="maximize",sampler=optuna.samplers.GridSampler({"threshold":grid},seed=42))
    rejected={"too_few_trades":0,"too_few_sessions":0,"nonpositive_return":0,"return_not_above_drawdown":0,"eligible":0}
    def objective(trial):
        th=trial.suggest_categorical("threshold",grid)
        simulation=simulate(val,p,th)
        m=simulation["metrics"]
        if m["trades"]<10:
            rejected["too_few_trades"]+=1
            return -1.
        if policy==THRESHOLD_POLICY and len({t["entry_time"][:10] for t in simulation["trade_log"]})<3:
            rejected["too_few_sessions"]+=1
            return -1.
        if m["return"]<=0:
            rejected["nonpositive_return"]+=1
            return -1.
        if m["return"]<=m["max_drawdown"]:
            rejected["return_not_above_drawdown"]+=1
            return -1.
        rejected["eligible"]+=1
        return m["return"]-m["max_drawdown"]
    study.optimize(objective,n_trials=len(grid))
    best=float(study.best_params["threshold"]) if study.best_value>0 else None
    if diagnostics is not None:
        diagnostics.update(status="VALIDATION_THRESHOLD_FOUND" if best is not None else "NO_VALIDATION_THRESHOLD",
                           trial_counts=rejected,threshold=best,policy=policy,
                           candidate_count=len(grid),validation_probability_range=([float(p.min()),float(p.max())] if len(p) else None))
    return best

def liquidity_features(frame,features):
    # IEX volume proxy, not consolidated liquidity or options order flow.
    v=frame.volume
    c=frame.close
    slot=frame.index.hour*60+frame.index.minute
    prior=v.groupby(slot).transform(lambda x:x.shift().rolling(20,min_periods=5).median())
    features=features.copy()
    features["slot_rvol"]=(v/prior).replace([np.inf,-np.inf],np.nan)
    features["dollar_volume_log"]=np.log1p(v*c)
    features["range_ratio"]=(frame.high-frame.low)/c
    return features.dropna(subset=["slot_rvol","dollar_volume_log","range_ratio"])

COST=.001

def triple_barrier(frame, features, minutes, horizon=30, side="CALL", cost=COST):
    if side not in ("CALL","PUT") or horizon<minutes or horizon%minutes or not 0<=cost<.05:
        raise ValueError("Invalid parameters")
    if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise ValueError("Invalid index")
    rows=[]
    steps=horizon//minutes
    direction=1 if side=="CALL" else -1
    for stamp,row in features.iterrows():
        i=frame.index.get_loc(stamp)+2
        w=frame.iloc[i:i+steps]
        expected=pd.date_range(stamp+pd.Timedelta(minutes=2*minutes),periods=steps,freq=f"{minutes}min")
        if not w.index.equals(expected) or w.index[-1].date()!=stamp.date():
            continue
        entry=float(w.iloc[0].open)
        atr=float(row.atr_ratio)
        if not np.isfinite(atr) or atr<=0 or entry<=0:
            continue
        target=entry*(1+direction*max(1.5*atr,2.5*cost))
        stop=entry*(1-direction*max(atr,1.5*cost))
        outcome="TIME"
        ambiguous=False
        exit_price=float(w.iloc[-1].close)
        t=w.index[-1]
        for t,bar in w.iterrows():
            if direction*(bar.open-stop)<=0:
                outcome,exit_price="STOP",float(bar.open)
            elif direction*(bar.open-target)>=0:
                outcome,exit_price="TARGET",target
            elif (bar.low<=stop if direction==1 else bar.high>=stop):
                ambiguous=(bar.high>=target if direction==1 else bar.low<=target)
                outcome,exit_price="STOP",stop
            elif (bar.high>=target if direction==1 else bar.low<=target):
                outcome,exit_price="TARGET",target
            else:
                continue
            break
        net=(direction*(exit_price-entry)-cost*(entry+exit_price))/entry
        rows.append(dict({k:float(row[k]) for k in FEATURES+ [k for k in ("slot_rvol","dollar_volume_log","range_ratio") if k in features]},signal_time=stamp+pd.Timedelta(minutes=minutes),entry_time=w.index[0],label_end=t+pd.Timedelta(minutes=minutes),label=int(outcome=="TARGET" and net>0),outcome=outcome,net_return=net,intrabar_order_ambiguous=bool(ambiguous)))
    return pd.DataFrame(rows)

def purge(a,b):
    return a[a.label_end<b.signal_time.iloc[0]]

def valid_classes(d,n):
    c=d.label.value_counts()
    return len(c)==2 and c.min()>=n

def logits(p):
    p=np.clip(p,1e-6,1-1e-6)
    return np.log(p/(1-p)).reshape(-1,1)

def metrics(y,p,prior):
    y=np.asarray(y); p=np.asarray(p); pred=p>=.5
    both=len(np.unique(y))==2
    return dict(accuracy=float(np.mean(pred==y)),balanced_accuracy=float(balanced_accuracy_score(y,pred)) if both else None,mcc=float(matthews_corrcoef(y,pred)) if both else None,pr_auc=float(average_precision_score(y,p)) if both else None,positive_rate=float(y.mean()),brier=float(np.mean((p-y)**2)),baseline_brier=float(np.mean((prior-y)**2)))

def simulate(d,p,threshold,*,risk_state=None):
    # Validation searches start fresh; chronological out-of-sample folds share
    # the same portfolio drawdown/overlap limits. No actual orders.
    p=np.asarray(p,dtype=float)
    if p.ndim!=1 or len(p)!=len(d) or not np.isfinite(p).all() or np.any((p<0)|(p>1)):
        raise ValueError("Invalid probability series")
    if not np.isfinite(threshold) or not 0<=threshold<=1:
        raise ValueError("Invalid threshold")
    state=risk_state if risk_state is not None else {}
    returns=[]; trades=[]
    last=state.get("last_exit")
    equity=state.get("equity",1.)
    peak=state.get("peak",1.)
    halted=state.get("halted",False)
    reasons=dict(probability=0,overlap=0,risk_halted=0,accepted=0)
    for (_,r),prob in zip(d.iterrows(),p):
        if halted: reasons["risk_halted"]+=1; continue
        if prob<threshold: reasons["probability"]+=1; continue
        if last is not None and r.entry_time<last: reasons["overlap"]+=1; continue
        value=float(r.net_return)*.1
        if not np.isfinite(value) or value<=-1:
            raise ValueError("Invalid portfolio simulation return")
        returns.append(value); last=r.label_end
        trades.append(dict(signal_time=str(r.signal_time) if "signal_time" in r else None, entry_time=str(r.entry_time), exit_time=str(r.label_end), outcome=str(r.outcome) if "outcome" in r else None, probability=float(prob), underlying_net_return=float(r.net_return), portfolio_return=value))
        equity*=1+value; peak=max(peak,equity)
        halted=1-equity/peak>=.05
        reasons["accepted"]+=1
    state.update(last_exit=last,equity=equity,peak=peak,halted=halted)
    return dict(metrics=risk_metrics(returns),diagnostics=reasons,trade_log=trades,
                carried_risk_halt=halted)

def brier_uncertainty(session_records):
    """Retrospective block bootstrap of paired OOS Brier improvements.

    Aggregate chronologically by NY session, not independent intraday rows.
    Positive differences favor the ensemble. This does not certify a strategy:
    multiple paths and repeated research reuse preclude a significance claim.
    """
    base={"method":"STATIONARY_SESSION_BLOCK_BOOTSTRAP_V1","scope":"RETROSPECTIVE_ONLY",
          "confidence_level":0.95,"block_length_sessions":5,"replicates":500,
          "profitability_verified":False,"trade_ready":False}
    if not session_records:
        return dict(base,status="INSUFFICIENT_SESSIONS",sessions=0)
    data=pd.concat(session_records,ignore_index=True)
    if (data.empty or not np.isfinite(data[["train_gain","calibration_gain"]].to_numpy()).all()):
        raise ValueError("Invalid paired Brier observations")
    grouped=data.groupby("session",sort=True).agg(
        train_gain=("train_gain","sum"),calibration_gain=("calibration_gain","sum"),
        observations=("train_gain","size"))
    n=len(grouped)
    if n<20:
        return dict(base,status="INSUFFICIENT_SESSIONS",sessions=n)
    try:
        from arch.bootstrap import StationaryBootstrap
    except ModuleNotFoundError as exc:
        if exc.name=="arch":
            return dict(base,status="ARCH_NOT_INSTALLED",sessions=n)
        raise
    values=grouped.to_numpy(dtype=float)
    def statistic(sample):
        return sample[:,:2].sum(axis=0)/sample[:,2].sum()
    point=statistic(values)
    bootstrap=StationaryBootstrap(5,values,seed=42)
    samples=np.array([statistic(args[0]) for args,_ in bootstrap.bootstrap(500)])
    intervals=np.quantile(samples,[.025,.975],axis=0)
    return dict(base,status="BOOTSTRAP_COMPUTED",sessions=n,observations=int(values[:,2].sum()),
                baseline_comparisons={name:{"paired_brier_improvement":float(point[i]),
                    "interval_low":float(intervals[0,i]),"interval_high":float(intervals[1,i])}
                    for i,name in enumerate(("training_prior","calibration_prior"))})


def conformal_challenger(model, train, calibration, test, columns):
    """Independent uncertainty audit on the already-fitted train-only logistic.

    Conformal calibration never fits this classifier. The test labels only score
    returned sets. Coverage on overlapping time-series observations is empirical,
    not an exchangeability guarantee or an ensemble trade veto.
    """
    base={"method":"MAPIE_SPLIT_CONFORMAL_LAC_LOGISTIC_V1","nominal_coverage":.9,
          "scope":"SHADOW_OOS_NOT_ENSEMBLE","exchangeability_verified":False,
          "trade_ready":False}
    if (len(calibration)<30 or not valid_classes(calibration,5) or test.empty):
        return dict(base,status="INSUFFICIENT_CALIBRATION")
    if not (train.label_end.max()<calibration.signal_time.min()
            and calibration.label_end.max()<test.signal_time.min()):
        return dict(base,status="CHRONOLOGY_NOT_VERIFIED")
    try:
        from mapie.classification import SplitConformalClassifier
    except ModuleNotFoundError as exc:
        if exc.name=="mapie":
            return dict(base,status="MAPIE_NOT_INSTALLED")
        raise
    if list(model.classes_)!=[0,1]:
        return dict(base,status="CLASS_IDENTITY_NOT_VERIFIED")
    conformal=SplitConformalClassifier(estimator=model,confidence_level=.9,
        conformity_score="lac",prefit=True,random_state=42,n_jobs=1)
    conformal.conformalize(calibration[columns],calibration.label.to_numpy())
    _,sets=conformal.predict_set(test[columns])
    if sets.shape!=(len(test),2,1) or sets.dtype!=np.bool_:
        raise ValueError("Invalid conformal prediction sets")
    membership=sets[:,:,0]
    labels=test.label.to_numpy()
    if not np.isin(labels,[0,1]).all():
        raise ValueError("Invalid out-of-sample labels")
    labels=labels.astype(int)
    hit=membership[np.arange(len(test)),labels]
    size=membership.sum(axis=1)
    singleton=size==1
    return dict(base,status="OOS_SETS_EVALUATED",calibration_samples=len(calibration),
        test_samples=len(test),empirical_coverage=float(hit.mean()),
        class_coverage={str(c):{"samples":int((labels==c).sum()),
            "coverage":float(hit[labels==c].mean()) if (labels==c).any() else None} for c in (0,1)},
        mean_set_size=float(size.mean()),singleton_fraction=float(singleton.mean()),
        empty_fraction=float((size==0).mean()),abstention_fraction=float((size!=1).mean()),
        singleton_coverage=float(hit[singleton].mean()) if singleton.any() else None)


def oos_diagnostics(y, p, prior, calibration_prior, threshold, *, fallback):
    """Score frozen predictions after simulation, never tune on holdout labels."""
    y=np.asarray(y)
    p=np.asarray(p,dtype=float)
    if (not len(y) or y.ndim!=1 or p.shape!=y.shape or not np.isin(y,[0,1]).all()
            or not np.isfinite(p).all() or np.any((p<0)|(p>1))):
        raise ValueError("Invalid holdout observations")
    positives=int(y.sum())
    prevalence=float(y.mean())
    brier=float(np.mean((p-y)**2))
    gains={key:float(np.mean((value-y)**2))-brier for key,value in
           (("training",prior),("calibration",calibration_prior))}
    ap_gain=None
    if 0<positives<len(y):
        ap_gain=float(average_precision_score(y,p))-prevalence
    # Threshold crossings precede the separate overlap and risk checks.
    crossings=None
    if threshold is not None:
        mask=p>=threshold
        hits=int(y[mask].sum())
        count=int(mask.sum())
        crossings=dict(threshold=float(threshold),count=count,
                       precision=hits/count if count else None,
                       recall=hits/positives if positives else None)
    return dict(scope="RETROSPECTIVE_ONLY",trade_ready=False,
                prediction_source="TRAIN_PRIOR" if fallback else "ENSEMBLE",
                positives=positives,negatives=len(y)-positives,
                average_precision_gain_over_prevalence=ap_gain,
                brier_gain_over_priors=gains,
                beats_both_priors_and_ranking=(
                    None if fallback or ap_gain is None else
                    min(gains.values())>1e-12 and ap_gain>1e-12),
                pre_risk_threshold_crossings=crossings)


def post_risk_diagnostics(test, strategy, threshold):
    """Score simulated decisions per labelled bar, after overlap and risk gates.

    A positive is a net-positive underlying target, not an option profit.
    A blocked positive is a missed observation, not a separate price event.
    """
    base = dict(scope="SIMULATED_OOS_AFTER_RISK_PER_BAR", trade_ready=False,
                observations=len(test), threshold=threshold)
    if threshold is None:
        return dict(base, status="ABSTAINED_NO_VALID_THRESHOLD")
    stamps = test.signal_time.map(str)
    accepted = [trade["signal_time"] for trade in strategy["trade_log"]]
    selected = stamps.isin(accepted).to_numpy()
    if (not stamps.is_unique or len(set(accepted)) != len(accepted)
            or selected.sum() != len(accepted)):
        raise ValueError("Cannot match simulated decisions to holdout bars")
    actual = test.label.to_numpy() == 1
    tp = int((selected & actual).sum())
    fp = int((selected & ~actual).sum())
    fn = int((~selected & actual).sum())
    tn = int((~selected & ~actual).sum())
    return dict(base, status="SCORED" if accepted else "NO_ACCEPTED_SIGNALS",
                true_positives=tp, false_positives=fp,
                false_negatives=fn, true_negatives=tn,
                precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn) if tp+fn else None,
                false_positive_rate=fp/(fp+tn) if fp+tn else None,
                false_discovery_rate=fp/(tp+fp) if tp+fp else None)


def walk_forward(data,folds=5,*,threshold_policy=THRESHOLD_POLICY):
    if threshold_policy not in (LEGACY_POLICY,THRESHOLD_POLICY):
        raise ValueError("Unknown threshold policy")
    columns=FEATURES+[k for k in ("slot_rvol","dollar_volume_log","range_ratio") if k in data.columns]
    if len(data)<800: return dict(status="INSUFFICIENT_DATA",samples=len(data),threshold_policy=threshold_policy)
    # Purging assumes a unique decision instant and a later, observable label.
    # A malformed end timestamp could otherwise admit future outcomes to fit.
    times=["signal_time","label_end"]
    if "entry_time" in data:
        times.append("entry_time")
    if any(k not in data or not isinstance(data[k].dtype,pd.DatetimeTZDtype)
           or data[k].isna().any() for k in times):
        raise ValueError("Unverifiable walk-forward chronology")
    if (data.signal_time.duplicated().any()
            or (data.label_end<=data.signal_time).any()
            or ("entry_time" in data and ((data.entry_time<data.signal_time).any()
                                         or (data.entry_time>=data.label_end).any()))):
        raise ValueError("Invalid walk-forward chronology")
    data=data.sort_values("signal_time").reset_index(drop=True)
    reports=[]; skipped=[]; session_records=[]
    if not isinstance(folds,int) or not 1<=folds<=20:
        raise ValueError("Invalid fold count")
    risk_state={}
    for block in np.array_split(np.arange(len(data)//2,len(data)),folds):
        test=data.iloc[block]
        hist=purge(data.iloc[:block[0]],test)
        a,b=int(len(hist)*.6),int(len(hist)*.8)
        val=hist.iloc[b:]
        if val.empty: skipped.append("EMPTY_VALIDATION"); continue
        cal=purge(hist.iloc[a:b],val)
        if cal.empty: skipped.append("EMPTY_CALIBRATION"); continue
        train=purge(hist.iloc[:a],cal)
        if len(train)<200 or not all(valid_classes(d,n) for d,n in [(train,20),(cal,5),(val,5)]):
            skipped.append({"reason":"INSUFFICIENT_CLASSES","train":{str(k):int(v) for k,v in train.label.value_counts().items()},"calibration":{str(k):int(v) for k,v in cal.label.value_counts().items()},"validation":{str(k):int(v) for k,v in val.label.value_counts().items()}}); continue
        prior=float(train.label.mean())
        # The calibration-era base rate is also known before validation.
        calibration_prior=float(cal.label.mean())
        weights={}; vp={}; tp={}; scores={}
        conformal={"status":"LOGISTIC_NOT_AVAILABLE","trade_ready":False}
        for name,model in build_models().items():
            sw=compute_sample_weight("balanced",train.label)
            kw={"logisticregression__sample_weight":sw} if hasattr(model,"named_steps") else {"sample_weight":sw}
            model.fit(train[columns],train.label,**kw)
            if name=="logistic":
                try:
                    conformal=conformal_challenger(model,train,cal,test,columns)
                except Exception as exc:
                    conformal={"status":"MAPIE_AUDIT_FAILED","error_type":type(exc).__name__,"trade_ready":False}
            calibrator=LogisticRegression(max_iter=1000).fit(logits(model.predict_proba(cal[columns])[:,1]),cal.label)
            def predict(d):
                return calibrator.predict_proba(logits(model.predict_proba(d[columns])[:,1]))[:,1]
            vp[name]=predict(val); tp[name]=predict(test)
            m=metrics(val.label,vp[name],prior)
            baseline=m["baseline_brier"]
            if threshold_policy==THRESHOLD_POLICY:
                baseline=min(baseline,float(np.mean((calibration_prior-val.label.to_numpy())**2)))
            weights[name]=max(0.,baseline-m["brier"])
            # Reject a model with no validation ranking lift for rare movements.
            if threshold_policy==THRESHOLD_POLICY and (m["pr_auc"] is None or m["pr_auc"]<=m["positive_rate"]):
                weights[name]=0.
            scores[name]=metrics(test.label,tp[name],prior)
        total=sum(weights.values()); threshold=None
        threshold_diagnostics={"status":("NO_MODEL_BEAT_VALIDATION_BASELINES" if threshold_policy==THRESHOLD_POLICY else "NO_MODEL_BEAT_VALIDATION_BRIER"),"policy":threshold_policy}
        pred=np.full(len(test),prior)
        if total>0:
            v=sum(vp[k]*weights[k] for k in weights)/total
            pred=sum(tp[k]*weights[k] for k in weights)/total
            threshold=select_threshold(val,v,diagnostics=threshold_diagnostics,policy=threshold_policy)
        strategy=simulate(test,pred,threshold,risk_state=risk_state) if threshold is not None else dict(metrics=risk_metrics([]),diagnostics={"no_valid_strategy":len(test)},trade_log=[],carried_risk_halt=risk_state.get("halted",False))
        actual=test.label.to_numpy(dtype=float)
        session_dates=pd.to_datetime(test.signal_time,utc=True).dt.tz_convert("America/New_York").dt.date
        session_records.append(pd.DataFrame({"session":session_dates.to_numpy(),
            "train_gain":(prior-actual)**2-(pred-actual)**2,
            "calibration_gain":(calibration_prior-actual)**2-(pred-actual)**2}))
        reports.append(dict(test_samples=len(test),baseline_priors={"train":prior,"calibration":calibration_prior},drift_events=drift_audit(test.label,pred),models=scores,weights=weights,threshold=threshold,validation_threshold_search=threshold_diagnostics,ensemble=metrics(test.label,pred,prior),conformal_challenger=conformal,strategy=strategy))
        reports[-1]["post_risk_diagnostics"]=post_risk_diagnostics(test,strategy,threshold)
        reports[-1]["oos_diagnostics"]=oos_diagnostics(
            actual,pred,prior,calibration_prior,threshold,fallback=total<=0)
    all_returns=[trade["portfolio_return"] for fold in reports
                 for trade in fold["strategy"]["trade_log"]]
    return dict(status="WALK_FORWARD_COMPLETE" if len(reports)==folds else "PARTIAL_FOLDS" if reports else "NO_VALID_FOLDS",completed_folds=len(reports),skipped=skipped,folds=reports,threshold_policy=threshold_policy,brier_uncertainty=brier_uncertainty(session_records),total_simulated_trades=len(all_returns),aggregate_simulation_metrics=risk_metrics(all_returns),risk_halted_across_folds=risk_state.get("halted",False),risk_policy="CARRY_ACROSS_OUT_OF_SAMPLE_FOLDS",trade_ready=False)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",required=True)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--days",type=int,default=365)
    parser.add_argument("--symbols",default=",".join(SYMBOLS))
    args=parser.parse_args()
    if not 90<=args.days<=365: raise ValueError("days must be 90..365")
    if os.environ.get("ALPACA_INTERNAL_DATA_USE_AUTHORIZED")!="true" or "alpaca" not in os.environ.get("DATA_TERMS_CONFIRMED","").split(","):
        raise PermissionError("Authorization required")
    out=Path(args.output).resolve()
    if any((p/".git").exists() for p in (out,*out.parents)): raise PermissionError("Repository output forbidden")
    out.mkdir(mode=0o700,parents=True,exist_ok=True); out.chmod(0o700)
    symbols=list(dict.fromkeys(s.strip().upper() for s in args.symbols.split(",")))
    if not symbols or any(s not in SYMBOLS for s in symbols): raise ValueError("Invalid symbols")
    import fcntl
    lock=os.open(out/"run.lock",os.O_CREAT|os.O_RDWR,0o600)
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    history_end=datetime.now(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=1)
    report=dict(project="GHAZI OMEGA V6.3",threshold_policy=THRESHOLD_POLICY,history_end=history_end.isoformat(),mixed_fetch_dates_possible=False,history_days=args.days,source="ALPACA_IEX",dataset="REAL_HISTORICAL_UNDERLYING",requested=len(symbols)*12,results={},trade_ready=False,actual_options_tested=False,auto_trade=False,public_distribution=False)
    dest=out/"master_v62.json"
    allowed={f"{symbol}_{minutes}M" for symbol in symbols for minutes in (5,15)}
    labels={f"{side}_{horizon}M" for side in ("CALL","PUT") for horizon in HORIZONS}
    if dest.exists():
        if not args.resume: raise ValueError("Existing report; use --resume")
        old=json.loads(dest.read_text())
        for k in ("history_days","source","dataset","requested"):
            if old.get(k)!=report[k]: raise ValueError("Incompatible checkpoint: "+k)
        if old.get("project") not in ("GHAZI OMEGA V6.2","GHAZI OMEGA V6.3"): raise ValueError("Unknown checkpoint")
        if not set(old["results"])<=allowed: raise ValueError("Symbol mismatch")
        for r in old["results"].values():
            if not set(r["strategies"])<=labels: raise ValueError("Strategy mismatch")
        report["results"]=old["results"]
        saved_end=old.get("history_end")
        if saved_end:
            anchor=datetime.fromisoformat(saved_end.replace("Z","+00:00"))
            if anchor.tzinfo is None or anchor>history_end:
                raise ValueError("Invalid checkpoint history end")
            history_end=anchor.astimezone(timezone.utc)
            report["history_end"]=history_end.isoformat()
        # Do not invent timestamps for strategies completed before this change.
        report["mixed_fetch_dates_possible"]=(
            not saved_end or old.get("mixed_fetch_dates_possible") is True)
    def save():
        all_s=[s for x in report["results"].values() for s in x["strategies"].values()]
        report["mixed_threshold_policies"]=any(s.get("threshold_policy")!=THRESHOLD_POLICY for s in all_s)
        report["brier_bootstrap_paths_computed"]=sum(
            s.get("brier_uncertainty",{}).get("status")=="BOOTSTRAP_COMPUTED" for s in all_s)
        report["brier_bootstrap_paths_not_computed"]=len(all_s)-report["brier_bootstrap_paths_computed"]
        report["conformal_paths_evaluated"]=sum(
            bool(s.get("folds")) and all(f.get("conformal_challenger",{}).get("status")=="OOS_SETS_EVALUATED"
                                        for f in s["folds"]) for s in all_s)
        report["conformal_paths_not_fully_evaluated"]=len(all_s)-report["conformal_paths_evaluated"]
        report.update(evaluated=len(all_s),completed=sum(s["status"]=="WALK_FORWARD_COMPLETE" for s in all_s),simulated_trades=sum(s.get("total_simulated_trades",0) for s in all_s))
        report["status"]="COMPLETE" if report["completed"]==report["requested"] else "PARTIAL_OR_BLOCKED"
        tmp=out/"master_v62.tmp"
        with open(tmp,"w",opener=lambda p,flags:os.open(p,flags,0o600)) as stream:
            json.dump(report,stream,allow_nan=False,indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.chmod(0o600)
        tmp.replace(dest)
    save()
    key,secret=credentials()
    for symbol in symbols:
        for minutes in (5,15):
            name=f"{symbol}_{minutes}M"
            r=report["results"].setdefault(name,dict(status="RESEARCH_EVALUATED",strategies={}))
            if all(r["strategies"].get(label,{}).get("status")=="WALK_FORWARD_COMPLETE" for label in labels):
                print("RESTORED",name,flush=True)
                continue
            print("PROCESSING",name,flush=True)
            try:
                frame=fetch_intraday(symbol,key,secret,f"{minutes}Min",days=args.days,end=history_end)
                features=liquidity_features(frame,feature_engine(frame,minutes))
                r["bars"]=len(frame)
                r["session_coverage"]=frame.attrs.get("session_coverage")
                r.pop("error_type",None)
                r["status"]="RESEARCH_EVALUATED"
                for side in ("CALL","PUT"):
                    for horizon in HORIZONS:
                        label=f"{side}_{horizon}M"
                        if r["strategies"].get(label,{}).get("status")=="WALK_FORWARD_COMPLETE": continue
                        result=walk_forward(triple_barrier(frame,features,minutes,horizon,side))
                        result["history_end"]=history_end.isoformat()
                        r["strategies"][label]=result
                        save()
                        print(label,result["status"],flush=True)
            except Exception as e:
                r.update(status="FAILED",error_type=type(e).__name__)
                print("FAILED",name,type(e).__name__,flush=True)
            save()
            if r.get("error_type")=="PermissionError": return 2
    print("COMPLETED",report["completed"],"/",report["requested"])
    return 0 if report["status"]=="COMPLETE" else 2

if __name__=="__main__":
    raise SystemExit(main())
