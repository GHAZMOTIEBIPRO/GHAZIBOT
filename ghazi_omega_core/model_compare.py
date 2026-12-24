"""Offline research comparison; no orders or data publishing."""

from datetime import datetime, timezone
from math import isfinite


def _time(value):
    t = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )
    if t.tzinfo is None:
        raise ValueError("Timezone required")
    return t.astimezone(timezone.utc)


def compare(rows):
    if len(rows) < 200:
        return {
            "status": "INSUFFICIENT_DATA",
            "trade_ready": False,
        }

    data = sorted(
        [
            dict(
                r,
                time=_time(r["time"]),
                label_end=_time(r["label_end"]),
            )
            for r in rows
        ],
        key=lambda r: r["time"],
    )

    if len({r["time"] for r in data}) != len(data):
        raise ValueError("Duplicate timestamps")

    size = len(data[0]["features"])

    if size < 1:
        raise ValueError("Empty features")

    for row in data:
        if row["label_end"] <= row["time"]:
            raise ValueError("Invalid label chronology")

        if row["label"] not in (0, 1):
            raise ValueError("Invalid label")

        if len(row["features"]) != size:
            raise ValueError("Feature mismatch")

        if not all(
            isfinite(float(x))
            for x in row["features"]
        ):
            raise ValueError("Invalid feature")

    cut = int(len(data) * 0.8)
    test = data[cut:]

    train = [
        r for r in data[:cut]
        if r["label_end"] < test[0]["time"]
    ]

    if len(train) < 100 or len(test) < 30:
        return {
            "status": "INSUFFICIENT_SPLIT",
            "trade_ready": False,
        }

    x_train = [
        list(map(float, r["features"]))
        for r in train
    ]
    y_train = [int(r["label"]) for r in train]

    x_test = [
        list(map(float, r["features"]))
        for r in test
    ]
    y_test = [int(r["label"]) for r in test]

    if len(set(y_train)) < 2:
        return {
            "status": "SINGLE_CLASS",
            "trade_ready": False,
        }

    prior = sum(y_train) / len(y_train)

    baseline_accuracy = sum(
        int(y == int(prior >= 0.5))
        for y in y_test
    ) / len(y_test)

    baseline_brier = sum(
        (prior - y) ** 2 for y in y_test
    ) / len(y_test)

    results = {}

    for name in ("lightgbm", "xgboost"):
        try:
            if name == "lightgbm":
                from lightgbm import LGBMClassifier

                model = LGBMClassifier(
                    n_estimators=100,
                    max_depth=4,
                    learning_rate=0.05,
                    random_state=42,
                    n_jobs=1,
                    verbosity=-1,
                )

            else:
                from xgboost import XGBClassifier

                model = XGBClassifier(
                    n_estimators=100,
                    max_depth=4,
                    learning_rate=0.05,
                    random_state=42,
                    n_jobs=1,
                    verbosity=0,
                    eval_metric="logloss",
                )

            model.fit(x_train, y_train)

            probabilities = [
                float(p[1])
                for p in model.predict_proba(x_test)
            ]

            if not all(
                isfinite(p) and 0 <= p <= 1
                for p in probabilities
            ):
                raise ValueError("Invalid probabilities")

            accuracy = sum(
                int((p >= 0.5) == bool(y))
                for p, y in zip(probabilities, y_test)
            ) / len(y_test)

            brier = sum(
                (p-y)**2
                for p, y in zip(probabilities, y_test)
            ) / len(y_test)

            results[name] = {
                "status": "RESEARCH_EVALUATED",
                "accuracy": accuracy,
                "accuracy_lift":
                    accuracy - baseline_accuracy,
                "brier_score": brier,
                "baseline_brier": baseline_brier,
                "beats_both_baselines":
                    accuracy > baseline_accuracy
                    and brier < baseline_brier,
                "calibrated": False,
            }

        except ImportError:
            results[name] = {
                "status": "DEPENDENCY_UNAVAILABLE"
            }

        except Exception as exc:
            results[name] = {
                "status": "MODEL_FAILED",
                "error_type": type(exc).__name__,
            }

    return {
        "status": "RESEARCH_ONLY",
        "train_samples": len(train),
        "test_samples": len(test),
        "baseline_accuracy": baseline_accuracy,
        "models": results,
        "trade_ready": False,
        "auto_trade": False,
    }
