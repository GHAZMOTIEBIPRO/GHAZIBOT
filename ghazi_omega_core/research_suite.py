"""Private offline research integrations.

No live orders, public distribution or
execution-grade probability claims.
"""

from datetime import datetime, timezone
from math import isfinite


def utc(value):
    t = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if t.tzinfo is None:
        raise ValueError("Timezone required")

    return t.astimezone(timezone.utc)


def prepare_bars(rows):
    import duckdb

    records = []

    for row in rows:
        stamp = utc(row["timestamp"])
        price = float(row["close"])

        if not isfinite(price) or price <= 0:
            raise ValueError("Invalid close")

        records.append((stamp, price))

    with duckdb.connect(":memory:") as db:
        db.execute(
            "CREATE TABLE bars("
            "ts TIMESTAMPTZ PRIMARY KEY,"
            "close DOUBLE NOT NULL)"
        )

        if records:
            db.executemany(
                "INSERT INTO bars VALUES (?,?)",
                records
            )

        return db.execute(
            "SELECT ts, close FROM bars ORDER BY ts"
        ).fetchall()


def backtest(prices, fast=10, slow=30):
    import pandas as pd
    import vectorbt as vbt

    if not 1 <= fast < slow:
        raise ValueError("Invalid windows")

    if len(prices) < slow + 5:
        return {"status": "INSUFFICIENT_DATA"}

    p = pd.Series(
        [float(x) for x in prices],
        dtype=float
    )

    if not all(
        isfinite(x) and x > 0 for x in p
    ):
        raise ValueError("Invalid price")

    fast_ma = p.rolling(fast).mean()
    slow_ma = p.rolling(slow).mean()

    bullish = fast_ma > slow_ma

    entries = (
        bullish & ~bullish.shift(
            1, fill_value=False
        )
    ).shift(1, fill_value=False)

    exits = (
        ~bullish & bullish.shift(
            1, fill_value=False
        )
    ).shift(1, fill_value=False)

    portfolio = vbt.Portfolio.from_signals(
        p,
        entries,
        exits,
        init_cash=10000,
        fees=0.001,
        slippage=0.001,
        direction="longonly"
    )

    return {
        "status": "RESEARCH_BACKTEST",
        "fast": fast,
        "slow": slow,
        "total_return": float(
            portfolio.total_return()
        ),
        "max_drawdown": abs(float(
            portfolio.max_drawdown()
        )),
        "trades": int(
            portfolio.trades.count()
        ),
        "fees": 0.001,
        "slippage": 0.001,
        "trade_ready": False
    }


def optimize(prices, trials=20):
    import optuna

    if len(prices) < 200:
        return {"status": "INSUFFICIENT_DATA"}

    if not 1 <= trials <= 100:
        raise ValueError("Invalid trials")

    cut = int(len(prices) * 0.7)

    train = prices[:cut]
    holdout = prices[cut:]

    optuna.logging.set_verbosity(
        optuna.logging.WARNING
    )

    def objective(trial):
        fast = trial.suggest_int(
            "fast", 5, 15
        )

        slow = trial.suggest_int(
            "slow", 20, 40
        )

        result = backtest(
            train, fast, slow
        )

        if result["trades"] < 2:
            return -10.0

        return (
            result["total_return"]
            - result["max_drawdown"]
        )

    study = optuna.create_study(
        direction="maximize",
        sampler=optuna.samplers.TPESampler(
            seed=42
        )
    )

    study.optimize(
        objective,
        n_trials=trials
    )

    params = study.best_params

    return {
        "status": "RESEARCH_OPTIMIZED",
        "trials": trials,
        "train_samples": len(train),
        "holdout_samples": len(holdout),
        "parameters": params,
        "training_objective": float(
            study.best_value
        ),
        "holdout": backtest(
            holdout, **params
        ),
        "trade_ready": False
    }


def prepare_learning(rows):
    ordered = sorted(
        [
            dict(
                r,
                time=utc(r["time"]),
                label_end=utc(r["label_end"])
            )
            for r in rows
        ],
        key=lambda r: r["time"]
    )

    if len({
        r["time"] for r in ordered
    }) != len(ordered):
        raise ValueError("Duplicate timestamps")

    size = (
        len(ordered[0]["features"])
        if ordered else 0
    )

    for r in ordered:
        if r["label_end"] <= r["time"]:
            raise ValueError("Invalid label time")

        if r["label"] not in (0, 1):
            raise ValueError("Invalid label")

        if size < 1 or len(r["features"]) != size:
            raise ValueError("Feature mismatch")

        if not all(
            isfinite(float(v))
            for v in r["features"]
        ):
            raise ValueError("Invalid features")

    return ordered


def online_learning(rows):
    from river import linear_model
    from river import preprocessing
    from river import metrics
    import heapq

    ordered = prepare_learning(rows)

    if len(ordered) < 100:
        return {"status": "INSUFFICIENT_DATA"}

    model = (
        preprocessing.StandardScaler()
        | linear_model.LogisticRegression()
    )

    metric = metrics.Accuracy()
    pending = []
    evaluated = 0

    for i, row in enumerate(ordered):

        while pending and (
            pending[0][0] <= row["time"]
        ):
            _, _, x, y, pred = heapq.heappop(
                pending
            )

            if pred is not None:
                metric.update(y, pred)
                evaluated += 1

            model.learn_one(x, y)

        x = {
            f"f{j}": float(value)
            for j, value in enumerate(
                row["features"]
            )
        }

        pred = model.predict_one(x)

        heapq.heappush(
            pending,
            (
                row["label_end"],
                i,
                x,
                int(row["label"]),
                pred
            )
        )

    return {
        "status": "RESEARCH_ONLINE_LEARNING",
        "samples": len(ordered),
        "evaluated": evaluated,
        "pending_labels": len(pending),
        "accuracy": (
            float(metric.get())
            if evaluated else None
        ),
        "trade_ready": False
    }


def explain(rows):
    import numpy as np
    import shap

    from sklearn.ensemble import (
        RandomForestClassifier
    )

    ordered = prepare_learning(rows)

    if len(ordered) < 200:
        return {"status": "INSUFFICIENT_DATA"}

    cut = int(len(ordered) * 0.8)
    test = ordered[cut:]

    train = [
        r for r in ordered[:cut]
        if r["label_end"] < test[0]["time"]
    ]

    if len(train) < 100:
        return {"status": "INSUFFICIENT_SPLIT"}

    if len({
        r["label"] for r in train
    }) < 2:
        return {"status": "SINGLE_CLASS"}

    x_train = np.asarray([
        r["features"] for r in train
    ], dtype=float)

    y_train = np.asarray([
        r["label"] for r in train
    ], dtype=int)

    x_test = np.asarray([
        r["features"] for r in test[-20:]
    ], dtype=float)

    model = RandomForestClassifier(
        n_estimators=40,
        max_depth=5,
        random_state=42,
        n_jobs=1
    ).fit(x_train, y_train)

    values = shap.TreeExplainer(
        model
    ).shap_values(x_test)

    if isinstance(values, list):
        values = values[-1]

    values = np.asarray(values)

    if values.ndim == 3:
        values = values[:, :, -1]

    importance = np.mean(
        np.abs(values), axis=0
    )

    if not np.all(np.isfinite(importance)):
        raise ValueError("Invalid SHAP values")

    ranking = sorted(
        [
            {
                "feature": f"f{i}",
                "importance": float(v)
            }
            for i, v in enumerate(importance)
        ],
        key=lambda r: r["importance"],
        reverse=True
    )

    return {
        "status": "RESEARCH_EXPLAINED",
        "model": "random_forest_reference",
        "features": ranking,
        "explained_samples": len(x_test),
        "trade_ready": False
    }


def option_value(row):
    import QuantLib as ql
    from math import exp, sqrt

    spot = float(row["spot"])
    strike = float(row["strike"])
    years = float(row["years"])
    volatility = float(row["volatility"])
    rate = float(row.get("rate", 0.04))
    dividend = float(row.get("dividend", 0))

    if not all(map(isfinite, [
        spot, strike, years,
        volatility, rate, dividend
    ])):
        raise ValueError("Invalid option input")

    if min(
        spot, strike, years, volatility
    ) <= 0:
        raise ValueError("Invalid option input")

    side = row.get("type", "call").lower()

    if side not in ("call", "put"):
        raise ValueError("Invalid option type")

    kind = (
        ql.Option.Call
        if side == "call"
        else ql.Option.Put
    )

    payoff = ql.PlainVanillaPayoff(
        kind, strike
    )

    forward = spot * exp(
        (rate-dividend)*years
    )

    calculator = ql.BlackCalculator(
        payoff,
        forward,
        volatility*sqrt(years),
        exp(-rate*years)
    )

    return {
        "status": "THEORETICAL_ONLY",
        "type": side,
        "value": float(calculator.value()),
        "delta": float(calculator.delta(spot)),
        "gamma": float(calculator.gamma(spot)),
        "vega": float(calculator.vega(years)),
        "trade_ready": False
    }


def run_suite(data):
    if data.get("authorized") is not True:
        return {
            "status": "BLOCKED_UNAUTHORIZED",
            "trade_ready": False
        }

    if data.get("scope") != "PRIVATE_RESEARCH":
        return {
            "status": "BLOCKED_SCOPE",
            "trade_ready": False
        }

    result = {
        "status": "PRIVATE_RESEARCH",
        "public_distribution": False,
        "auto_trade": False,
        "trade_ready": False
    }

    bars = data.get("bars", [])

    if bars:
        symbols = {
            r.get("symbol") for r in bars
        }

        if None in symbols or len(symbols) != 1:
            raise ValueError(
                "One identified symbol required"
            )

        normalized = prepare_bars(bars)

        prices = [
            row[1] for row in normalized
        ]

        result["duckdb"] = {
            "status": "PROCESSED",
            "rows": len(prices)
        }

        result["vectorbt"] = backtest(prices)
        result["optuna"] = optimize(prices)

    learning = data.get("learning", [])

    if learning:
        result["river"] = online_learning(
            learning
        )

        result["shap"] = explain(learning)

    if data.get("option"):
        result["quantlib"] = option_value(
            data["option"]
        )

    return result
