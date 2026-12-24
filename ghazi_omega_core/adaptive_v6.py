"""V6 private underlying-direction research; no orders."""
import argparse
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.utils.class_weight import compute_sample_weight
from sklearn.metrics import balanced_accuracy_score, matthews_corrcoef, average_precision_score
from .intraday_research import fetch_intraday, feature_engine, FEATURES, build_models, risk_metrics
from .historical_research import credentials, SYMBOLS

HORIZONS=(15,30,60)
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
        exit_price=float(w.iloc[-1].close)
        t=w.index[-1]
        for t,bar in w.iterrows():
            if direction*(bar.open-stop)<=0:
                outcome,exit_price="STOP",float(bar.open)
            elif direction*(bar.open-target)>=0:
                outcome,exit_price="TARGET",target
            elif (bar.low<=stop if direction==1 else bar.high>=stop):
                outcome,exit_price="STOP",stop
            elif (bar.high>=target if direction==1 else bar.low<=target):
                outcome,exit_price="TARGET",target
            else:
                continue
            break
        net=(direction*(exit_price-entry)-cost*(entry+exit_price))/entry
        rows.append(dict({k:float(row[k]) for k in FEATURES},signal_time=stamp+pd.Timedelta(minutes=minutes),entry_time=w.index[0],label_end=t+pd.Timedelta(minutes=minutes),label=int(outcome=="TARGET" and net>0),outcome=outcome,net_return=net))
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

def simulate(d,p,threshold):
    returns=[]; last=None; equity=peak=1.; halted=False
    reasons=dict(probability=0,overlap=0,risk_halted=0,accepted=0)
    for (_,r),prob in zip(d.iterrows(),p):
        if halted: reasons["risk_halted"]+=1; continue
        if prob<threshold: reasons["probability"]+=1; continue
        if last is not None and r.entry_time<last: reasons["overlap"]+=1; continue
        value=float(r.net_return)*.1
        returns.append(value); last=r.label_end
        equity*=1+value; peak=max(peak,equity)
        halted=1-equity/peak>=.05
        reasons["accepted"]+=1
    return dict(metrics=risk_metrics(returns),diagnostics=reasons)

def walk_forward(data,folds=5):
    if len(data)<800: return dict(status="INSUFFICIENT_DATA",samples=len(data))
    data=data.sort_values("signal_time").reset_index(drop=True)
    reports=[]; skipped=[]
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
            skipped.append("INSUFFICIENT_CLASSES"); continue
        prior=float(train.label.mean())
        weights={}; vp={}; tp={}; scores={}
        for name,model in build_models().items():
            sw=compute_sample_weight("balanced",train.label)
            kw={"logisticregression__sample_weight":sw} if hasattr(model,"named_steps") else {"sample_weight":sw}
            model.fit(train[FEATURES],train.label,**kw)
            calibrator=LogisticRegression(max_iter=1000).fit(logits(model.predict_proba(cal[FEATURES])[:,1]),cal.label)
            def predict(d):
                return calibrator.predict_proba(logits(model.predict_proba(d[FEATURES])[:,1]))[:,1]
            vp[name]=predict(val); tp[name]=predict(test)
            m=metrics(val.label,vp[name],prior)
            weights[name]=max(0.,m["baseline_brier"]-m["brier"])
            scores[name]=metrics(test.label,tp[name],prior)
        total=sum(weights.values()); threshold=None
        pred=np.full(len(test),prior)
        if total>0:
            v=sum(vp[k]*weights[k] for k in weights)/total
            pred=sum(tp[k]*weights[k] for k in weights)/total
            candidates=[]
            for th in (.35,.4,.45,.5,.55,.6,.65,.7,.75):
                m=simulate(val,v,th)["metrics"]
                if m["trades"]>=10 and m["return"]>m["max_drawdown"]:
                    candidates.append((m["return"]-m["max_drawdown"],th))
            if candidates: threshold=max(candidates)[1]
        strategy=simulate(test,pred,threshold) if threshold is not None else dict(metrics=risk_metrics([]),diagnostics={"no_valid_strategy":len(test)})
        reports.append(dict(models=scores,weights=weights,threshold=threshold,ensemble=metrics(test.label,pred,prior),strategy=strategy))
    return dict(status="WALK_FORWARD_COMPLETE" if len(reports)==folds else "PARTIAL_FOLDS" if reports else "NO_VALID_FOLDS",completed_folds=len(reports),skipped=skipped,folds=reports,total_simulated_trades=sum(r["strategy"]["metrics"]["trades"] for r in reports),trade_ready=False)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",required=True)
    parser.add_argument("--symbols",default=",".join(SYMBOLS))
    args=parser.parse_args()
    if os.environ.get("ALPACA_INTERNAL_DATA_USE_AUTHORIZED")!="true" or "alpaca" not in os.environ.get("DATA_TERMS_CONFIRMED","").split(","):
        raise PermissionError("Authorization required")
    out=Path(args.output).resolve()
    if any((p/".git").exists() for p in (out,*out.parents)): raise PermissionError("Repository output forbidden")
    out.mkdir(mode=0o700,parents=True,exist_ok=True); out.chmod(0o700)
    symbols=list(dict.fromkeys(s.strip().upper() for s in args.symbols.split(",")))
    if not symbols or any(s not in SYMBOLS for s in symbols): raise ValueError("Invalid symbols")
    key,secret=credentials()
    report=dict(project="GHAZI OMEGA V6",source="ALPACA_IEX",dataset="REAL_HISTORICAL_UNDERLYING",requested=len(symbols)*12,results={},trade_ready=False,actual_options_tested=False,auto_trade=False,public_distribution=False)
    for symbol in symbols:
        for minutes in (5,15):
            name=f"{symbol}_{minutes}M"; print("PROCESSING",name,flush=True)
            r=dict(status="RESEARCH_EVALUATED",strategies={})
            try:
                frame=fetch_intraday(symbol,key,secret,f"{minutes}Min")
                features=feature_engine(frame,minutes)
                r["bars"]=len(frame)
                for side in ("CALL","PUT"):
                    for horizon in HORIZONS:
                        label=f"{side}_{horizon}M"
                        s=walk_forward(triple_barrier(frame,features,minutes,horizon,side))
                        r["strategies"][label]=s
                        print(label,s["status"],flush=True)
            except Exception as e:
                r.update(status="FAILED",error_type=type(e).__name__)
            report["results"][name]=r
            all_s=[s for x in report["results"].values() for s in x["strategies"].values()]
            report.update(evaluated=len(all_s),completed=sum(s["status"]=="WALK_FORWARD_COMPLETE" for s in all_s),simulated_trades=sum(s.get("total_simulated_trades",0) for s in all_s))
            report["status"]="COMPLETE" if report["completed"]==report["requested"] else "PARTIAL_OR_BLOCKED"
            tmp=out/"master_v6.tmp"; tmp.write_text(json.dumps(report,allow_nan=False,indent=2)); tmp.chmod(0o600); tmp.replace(out/"master_v6.json")
            if r.get("error_type")=="PermissionError": return 2
    print("COMPLETED",report["completed"],"/",report["requested"])
    return 0 if report["status"]=="COMPLETE" else 2

if __name__=="__main__":
    raise SystemExit(main())
