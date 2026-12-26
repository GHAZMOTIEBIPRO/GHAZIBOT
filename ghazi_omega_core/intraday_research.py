"""OMEGA V5 private intraday research.

No order execution or public distribution.
"""

import argparse
import json
import math
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from .historical_research import (
    credentials, request_page, SYMBOLS
)

from .research_suite import utc
from .radar_v8.master import Client, trading_calendar

FEATURES = [
    "momentum_1",
    "momentum_5",
    "momentum_12",
    "ma20_distance",
    "ma50_distance",
    "relative_volume",
    "atr_ratio",
    "vwap_distance",
    "range_position",
    "trend_strength",
    "volatility"
]

COST = 0.002
SEED = 42


def regular_session_frame(frame, minutes, calendar, start, end):
    """Validate completed bars against actual exchange sessions, not 16:00 every day."""
    step=timedelta(minutes=minutes)
    if frame.index.tz is None or frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise ValueError("Invalid historical timestamp index")
    valid=[]
    expected=0
    for opening,closing in calendar.values():
        slot=opening
        while slot+step<=closing:
            if start<=slot and slot+step<=end:
                expected+=1
            slot+=step
    for stamp in frame.index:
        bounds=calendar.get(stamp.date())
        if not bounds or not start<=stamp or stamp+step>min(bounds[1],end) or stamp<bounds[0]:
            valid.append(False)
            continue
        if (stamp-bounds[0]).total_seconds()%(minutes*60):
            raise ValueError("Misaligned regular-session bar")
        valid.append(True)
    result=frame.loc[valid].copy()
    if result.empty or not expected or len(result)>expected:
        raise ValueError("No valid historical regular-session coverage")
    result.attrs["session_coverage"]={"policy":"PROVIDER_REGULAR_SESSION_V1",
        "expected":expected,"observed":len(result),
        "missing":expected-len(result),"excluded":len(frame)-len(result)}
    return result


def validate_history_batch(frame):
    """Fail closed on malformed batches; native checks also run without Pandera."""
    columns=("open","high","low","close","volume")
    if (frame.empty or set(frame.columns)!=set(columns) or frame.columns.has_duplicates
            or not isinstance(frame.index,pd.DatetimeIndex) or frame.index.tz is None
            or frame.index.hasnans or frame.index.has_duplicates
            or not frame.index.is_monotonic_increasing):
        raise ValueError("Invalid OHLCV batch structure")
    # We do not coerce or silently drop invalid input.
    if not all(pd.api.types.is_float_dtype(frame[c]) for c in columns):
        raise ValueError("Invalid OHLCV batch numeric types")
    if (not np.isfinite(frame[list(columns)].to_numpy()).all()
            or (frame[list(columns[:4])]<=0).any().any() or (frame.volume<0).any()
            or (frame.low>frame[["open","close"]].min(axis=1)).any()
            or (frame.high<frame[["open","close"]].max(axis=1)).any()):
        raise ValueError("Invalid OHLCV batch values")
    try:
        import pandera.pandas as pa
    except ModuleNotFoundError as exc:
        if exc.name=="pandera":
            return "NATIVE_CHECKS_ONLY_PANDERA_NOT_INSTALLED"
        raise
    schema=pa.DataFrameSchema(
        {c:pa.Column(float,[pa.Check(lambda series: np.isfinite(series)),
                            pa.Check.ge(0) if c=="volume" else pa.Check.gt(0)],nullable=False)
         for c in columns},
        checks=pa.Check(lambda d:(d.low<=d[["open","close"]].min(axis=1)) &
                                  (d.high>=d[["open","close"]].max(axis=1))),
        strict=True,coerce=False,unique_column_names=True)
    schema.validate(frame)
    return "PANDERA_AND_NATIVE_VALIDATED"


def fetch_intraday(symbol, key, secret,
                   timeframe, days=90, *, end=None):

    if timeframe not in ("5Min", "15Min"):
        raise ValueError("Invalid timeframe")

    reference=datetime.now(timezone.utc)
    if end is None:
        end=reference.replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=1)
    elif not isinstance(end,datetime) or end.tzinfo is None or end>reference:
        raise ValueError("Invalid historical window end")
    end=end.astimezone(timezone.utc)
    if not isinstance(days,int) or days<=0:
        raise ValueError("Invalid history days")
    start = end - timedelta(days=days)

    params = {
        "timeframe": timeframe,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "feed": "iex",
        "adjustment": "split",
        "sort": "asc",
        "limit": 1000
    }

    rows = []
    seen = set()

    for _ in range(100):

        page = request_page(
            symbol, params, key, secret
        )

        if page.get("symbol") != symbol:
            raise ValueError("Symbol mismatch")

        bars = page.get("bars")

        if not isinstance(bars, list):
            raise ValueError("Missing bars")

        for b in bars:

            stamp = utc(b["t"])

            if not start <= stamp <= end:
                raise ValueError("Invalid timestamp")

            o, h, l, c, v = [
                float(b[k])
                for k in ("o","h","l","c","v")
            ]

            if not all(map(math.isfinite,
                           (o,h,l,c,v))):
                raise ValueError("Invalid numbers")

            if min(o,h,l,c) <= 0 or v < 0:
                raise ValueError("Invalid prices")

            if not l <= min(o,c) <= max(o,c) <= h:
                raise ValueError("Invalid OHLC")

            rows.append({
                "timestamp": stamp,
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": v
            })

        token = page.get("next_page_token")

        if not token:
            break

        if token in seen:
            raise ValueError("Repeated page")

        seen.add(token)
        params["page_token"] = token

        time.sleep(0.25)

    else:
        raise ValueError("Incomplete pagination")

    if not rows:
        raise ValueError("No market data")

    frame = pd.DataFrame(rows)

    frame = frame.set_index(
        "timestamp"
    ).sort_index()

    if frame.index.has_duplicates:
        raise ValueError("Duplicate timestamps")

    frame.index = pd.to_datetime(
        frame.index, utc=True
    )

    frame = frame.tz_convert(
        "America/New_York"
    )

    batch_validation=validate_history_batch(frame)
    calendar=trading_calendar(Client(key,secret),end,days=days+2)
    result=regular_session_frame(frame,int(timeframe[:-3]),calendar,start,end)
    result.attrs["session_coverage"]["schema_validation"]=batch_validation
    return result


def feature_engine(frame, minutes):

    d = frame.copy()

    c = d["close"]
    h = d["high"]
    l = d["low"]
    v = d["volume"]

    d["momentum_1"] = c.pct_change()
    d["momentum_5"] = c.pct_change(5)
    d["momentum_12"] = c.pct_change(12)

    ma20 = c.rolling(20).mean()
    ma50 = c.rolling(50).mean()

    d["ma20_distance"] = c / ma20 - 1
    d["ma50_distance"] = c / ma50 - 1

    d["relative_volume"] = (
        v / v.shift(1).rolling(20).mean()
    )

    tr = pd.concat([
        h-l,
        (h-c.shift()).abs(),
        (l-c.shift()).abs()
    ], axis=1).max(axis=1)

    d["atr_ratio"] = tr.rolling(14).mean()/c

    typical = (h+l+c)/3

    sessions = d.index.date

    cumulative_volume = v.groupby(
        sessions
    ).cumsum()

    vwap = (typical*v).groupby(
        sessions
    ).cumsum() / cumulative_volume

    d["vwap_distance"] = c/vwap-1

    upper = h.shift(1).rolling(20).max()
    lower = l.shift(1).rolling(20).min()

    d["range_position"] = (
        (c-lower)/(upper-lower)
    )

    d["trend_strength"] = ma20/ma50-1

    d["volatility"] = (
        c.pct_change().rolling(20).std()
    )

    d["regime"] = np.select(
        [
            d["trend_strength"] > 0.002,
            d["trend_strength"] < -0.002
        ],
        ["BULL", "BEAR"],
        default="RANGE"
    )

    # Signal at bar completion.
    # Entry one additional bar later.
    # Exit at that bar's close.

    entry = d["open"].shift(-2)
    exit_price = d["close"].shift(-2)

    d["long_return"] = (
        exit_price*(1-COST)
        / (entry*(1+COST))-1
    )

    d["short_return"] = (
        entry*(1-COST)
        / exit_price-1-COST
    )

    # Explicit timestamps for signal and label.
    stamps = pd.Series(d.index, index=d.index)

    d["signal_time"] = (
        stamps + pd.Timedelta(minutes=minutes)
    )

    d["label_end"] = (
        stamps.shift(-2)
        + pd.Timedelta(minutes=minutes)
    )

    # Prevent overnight or missing-bar labels.
    valid = (
        stamps.shift(-2)-stamps
        == pd.Timedelta(minutes=minutes*2)
    )

    valid &= (
        stamps.shift(-2).dt.date
        == stamps.dt.date
    )

    d = d.loc[valid].copy()

    d["label"] = (
        d["long_return"] > 0
    ).astype(int)

    return d.replace(
        [np.inf,-np.inf], np.nan
    ).dropna(
        subset=FEATURES+[
            "long_return",
            "short_return",
            "label_end"
        ]
    )


def build_models():

    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from lightgbm import LGBMClassifier
    from xgboost import XGBClassifier

    return {
        "logistic": make_pipeline(
            StandardScaler(),
            LogisticRegression(
                max_iter=1000,
                random_state=SEED
            )
        ),
        "lightgbm": LGBMClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.03,
            random_state=SEED,
            n_jobs=1,
            verbosity=-1
        ),
        "xgboost": XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.03,
            random_state=SEED,
            n_jobs=1,
            verbosity=0,
            eval_metric="logloss"
        )
    }


def score(y, p, prior):

    y = np.asarray(y)
    p = np.asarray(p)

    if not np.all(np.isfinite(p)):
        raise ValueError("Invalid probability")

    if np.any((p<0)|(p>1)):
        raise ValueError("Probability range")

    accuracy = np.mean((p>=0.5)==y)
    baseline = np.mean((prior>=0.5)==y)

    return {
        "accuracy": float(accuracy),
        "baseline_accuracy": float(baseline),
        "accuracy_lift": float(
            accuracy-baseline
        ),
        "brier": float(np.mean((p-y)**2)),
        "baseline_brier": float(
            np.mean((prior-y)**2)
        )
    }


def risk_metrics(returns):

    r = np.asarray(returns, dtype=float)

    if not len(r):
        return {
            "trades": 0,
            "return": 0,
            "max_drawdown": 0,
            "win_rate": None
        }

    equity = np.concatenate([
        [1.0], np.cumprod(1+r)
    ])

    peak = np.maximum.accumulate(equity)

    losses = abs(r[r<0].sum())
    profits = r[r>0].sum()

    return {
        "trades": int(len(r)),
        "return": float(equity[-1]-1),
        "max_drawdown": float(
            np.max(1-equity/peak)
        ),
        "win_rate": float(np.mean(r>0)),
        "profit_factor": (
            float(profits/losses)
            if losses>0 else None
        )
    }


def walk_forward(data, folds=5):

    if len(data)<600:
        return {
            "status": "INSUFFICIENT_DATA",
            "samples": len(data)
        }

    initial = len(data)//2
    blocks = np.array_split(
        np.arange(initial,len(data)), folds
    )

    reports = []
    all_returns = []
    model_scores = {
        k: [] for k in build_models()
    }

    last_exit = None
    risk_equity = 1.0
    risk_peak = 1.0
    halted = False

    for block in blocks:

        if len(block)<30:
            continue

        test = data.iloc[block]

        train = data.iloc[:block[0]]

        train = train[
            train["label_end"]
            < test["signal_time"].iloc[0]
        ]

        if len(train)<300:
            continue

        if train["label"].nunique()<2:
            continue

        # Internal validation for ensemble weights.
        cut = int(len(train)*0.8)

        validation = train.iloc[cut:]
        base = train.iloc[:cut]

        base = base[
            base["label_end"]
            < validation["signal_time"].iloc[0]
        ]

        if len(base)<100:
            continue

        if base["label"].nunique()<2:
            continue

        prior = float(train["label"].mean())

        predictions = {}
        weights = {}
        metrics = {}

        for name, model in build_models().items():

            model.fit(
                base[FEATURES],
                base["label"]
            )

            vp = model.predict_proba(
                validation[FEATURES]
            )[:,1]

            vm = score(
                validation["label"],
                vp,
                float(base["label"].mean())
            )

            # Only reward validation improvement.
            weights[name] = max(
                0.0,
                vm["baseline_brier"]-vm["brier"]
            )

            model.fit(
                train[FEATURES],
                train["label"]
            )

            p = model.predict_proba(
                test[FEATURES]
            )[:,1]

            predictions[name] = p

            metrics[name] = score(
                test["label"], p, prior
            )

            model_scores[name].append(
                metrics[name]
            )

        weight_sum = sum(weights.values())

        if weight_sum>0:

            ensemble = sum(
                predictions[name]*weights[name]
                for name in predictions
            )/weight_sum

        else:
            ensemble = np.full(
                len(test), prior
            )

        ensemble_metrics = score(
            test["label"], ensemble, prior
        )

        selected = []

        # Research-only risk gates.
        # 10% hypothetical capital allocation.
        # Stop research entries at 5% drawdown.
        # No overlapping positions per symbol.

        for i, (_, row) in enumerate(
            test.iterrows()
        ):

            if halted or weight_sum<=0:
                continue

            if last_exit is not None:
                if row["signal_time"]<last_exit:
                    continue

            if row["relative_volume"]<1.2:
                continue

            if row["atr_ratio"]>0.02:
                continue

            if row["regime"]=="BEAR":
                continue

            if row["vwap_distance"]<=0:
                continue

            if ensemble[i]<0.65:
                continue

            result = (
                float(row["long_return"])*0.10
            )

            selected.append(result)
            all_returns.append(result)

            last_exit = row["label_end"]

            risk_equity *= 1+result
            risk_peak = max(
                risk_peak,risk_equity
            )

            if 1-risk_equity/risk_peak>=0.05:
                halted = True

        reports.append({
            "train_samples": len(train),
            "test_samples": len(test),
            "models": metrics,
            "ensemble": ensemble_metrics,
            "validation_weights": weights,
            "strategy": risk_metrics(selected),
            "regimes": {
                str(k): int(v)
                for k,v in
                test["regime"].value_counts().items()
            }
        })

    if not reports:
        return {"status": "NO_VALID_FOLDS"}

    summary = {}

    for name, items in model_scores.items():

        if not items:
            continue

        summary[name] = {
            key: float(np.mean([
                r[key] for r in items
            ]))
            for key in items[0]
        }

    return {
        "status": "WALK_FORWARD_COMPLETE",
        "samples": len(data),
        "completed_folds": len(reports),
        "models": summary,
        "ensemble_mean_accuracy": float(
            np.mean([
                r["ensemble"]["accuracy"]
                for r in reports
            ])
        ),
        "ensemble_mean_brier": float(
            np.mean([
                r["ensemble"]["brier"]
                for r in reports
            ])
        ),
        "risk_halted": halted,
        "strategy": risk_metrics(all_returns),
        "folds": reports,
        "calibrated": False,
        "trade_ready": False
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output", required=True
    )

    parser.add_argument(
        "--symbols",
        default=",".join(SYMBOLS)
    )

    args = parser.parse_args()

    output = Path(args.output).resolve()

    for parent in (output,*output.parents):
        if (parent/".git").exists():
            raise PermissionError(
                "Private output inside repository"
            )

    output.mkdir(
        parents=True,
        exist_ok=True,
        mode=0o700
    )

    output.chmod(0o700)

    symbols = list(dict.fromkeys(
        x.strip().upper()
        for x in args.symbols.split(",")
        if x.strip()
    ))

    if not symbols or any(
        x not in SYMBOLS for x in symbols
    ):
        raise ValueError("Invalid symbols")

    key,secret = credentials()

    report = {
        "project": "GHAZI OMEGA MASTER V5",
        "source": "ALPACA_IEX",
        "dataset": "REAL_HISTORICAL_INTRADAY",
        "days": 90,
        "features": FEATURES,
        "results": {},
        "trade_ready": False,
        "auto_trade": False,
        "public_distribution": False,
        "actual_options_tested": False
    }

    path = output/"master_v5.json"

    blocked = False

    for symbol in symbols:

        for minutes in (5,15):

            name = f"{symbol}_{minutes}M"

            print("PROCESSING:",name,flush=True)

            try:

                frame = fetch_intraday(
                    symbol,key,secret,
                    f"{minutes}Min"
                )

                data = feature_engine(
                    frame,minutes
                )

                result = walk_forward(data)

                result["bars"] = len(frame)
                result["session_coverage"] = frame.attrs.get("session_coverage")

            except PermissionError:

                result = {
                    "status": "PROVIDER_DENIED"
                }

                blocked = True

            except Exception as exc:

                result = {
                    "status": "FAILED",
                    "error_type": type(exc).__name__
                }

            report["results"][name] = result

            print(
                name,result["status"],
                flush=True
            )

            report["completed"] = sum(
                r["status"]=="WALK_FORWARD_COMPLETE"
                for r in report["results"].values()
            )

            report["requested"] = len(symbols)*2

            report["status"] = (
                "COMPLETE"
                if report["completed"]
                == report["requested"]
                else "PARTIAL_OR_BLOCKED"
            )

            temporary = path.with_suffix(".tmp")

            temporary.write_text(
                json.dumps(
                    report,indent=2,
                    allow_nan=False
                )
            )

            temporary.chmod(0o600)
            temporary.replace(path)

            if blocked:
                break

        if blocked:
            break

    print(
        "COMPLETED:",
        report["completed"],
        "/",report["requested"]
    )

    print("PRIVATE REPORT:",path)

    return (
        0 if report["status"]=="COMPLETE"
        else 2
    )


if __name__=="__main__":
    raise SystemExit(main())
