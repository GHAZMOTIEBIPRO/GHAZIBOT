"""Authorized private historical equity research."""

import argparse
import json
import os
import re
import time
import math
import getpass

from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError

from .ml_engine import fit
from .model_compare import compare
from .research_suite import (
    utc,
    prepare_bars,
    backtest,
    optimize,
    online_learning,
    explain
)

SYMBOLS = (
    "SPY", "QQQ", "TSLA", "NVDA",
    "AMD", "MU", "MSFT", "META",
    "GOOG", "BABA"
)

API = "https://data.alpaca.markets"


def credentials():

    consent = os.getenv(
        "ALPACA_INTERNAL_DATA_USE_AUTHORIZED"
    )

    terms = {
        x.strip().lower()
        for x in os.getenv(
            "DATA_TERMS_CONFIRMED", ""
        ).split(",")
    }

    if consent != "true" or "alpaca" not in terms:
        raise PermissionError(
            "Provider authorization required"
        )

    key = os.getenv("ALPACA_API_KEY", "")
    secret = os.getenv("ALPACA_SECRET_KEY", "")

    if not key:
        key = getpass.getpass("Alpaca API key: ")

    if not secret:
        secret = getpass.getpass("Alpaca secret: ")

    if not key.strip() or not secret.strip():
        raise PermissionError("Missing credentials")

    return key.strip(), secret.strip()


def request_page(symbol, params, key, secret):

    if not re.fullmatch(r"[A-Z]{1,6}", symbol):
        raise ValueError("Invalid symbol")

    url = (
        API + "/v2/stocks/" + symbol +
        "/bars?" + urlencode(params)
    )

    for attempt in range(4):

        req = Request(
            url,
            headers={
                "APCA-API-KEY-ID": key,
                "APCA-API-SECRET-KEY": secret,
                "Accept": "application/json"
            }
        )

        try:
            with urlopen(req, timeout=30) as response:
                raw = response.read(8_000_001)

            if len(raw) > 8_000_000:
                raise ValueError("Response too large")

            result = json.loads(raw)

            if not isinstance(result, dict):
                raise ValueError("Invalid response")

            return result

        except HTTPError as exc:

            if exc.code in (401, 403):
                raise PermissionError(
                    "Provider access denied"
                ) from None

            if exc.code not in (
                429, 500, 502, 503, 504
            ):
                raise RuntimeError(
                    f"HTTP_{exc.code}"
                ) from None

        except (URLError, TimeoutError):
            pass

        time.sleep(2 ** attempt)

    raise RuntimeError("Provider request failed")


def fetch(symbol, key, secret, days=1095):

    now = datetime.now(timezone.utc)

    # Exclude the current session and recent bars.
    end = now.replace(
        hour=0, minute=0, second=0, microsecond=0
    ) - timedelta(days=1)

    start = end - timedelta(days=days)

    params = {
        "timeframe": "1Day",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "feed": "iex",
        "adjustment": "split",
        "sort": "asc",
        "limit": 1000
    }

    seen = set()
    rows = []

    for _ in range(20):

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
                raise ValueError("Timestamp out of range")

            o, h, l, c, v = [
                float(b[k])
                for k in ("o", "h", "l", "c", "v")
            ]

            if not all(
                math.isfinite(x)
                for x in (o, h, l, c, v)
            ):
                raise ValueError("Nonfinite bar")

            if min(o, h, l, c) <= 0 or v < 0:
                raise ValueError("Invalid bar")

            if not l <= min(o, c) <= max(o, c) <= h:
                raise ValueError("Invalid OHLC")

            rows.append({
                "symbol": symbol,
                "timestamp": stamp.isoformat(),
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": v
            })

        token = page.get("next_page_token")

        if not token:
            break

        if not isinstance(token, str) or token in seen:
            raise ValueError("Invalid pagination")

        seen.add(token)
        params["page_token"] = token

        time.sleep(0.5)

    else:
        raise ValueError("Incomplete pagination")

    rows.sort(key=lambda b: utc(b["timestamp"]))

    if len({
        b["timestamp"] for b in rows
    }) != len(rows):
        raise ValueError("Duplicate bars")

    return rows


def make_features(bars):

    rows = []

    closes = [b["close"] for b in bars]
    volumes = [b["volume"] for b in bars]

    for i in range(50, len(bars)-2):

        p = closes[i]

        ma20 = sum(
            closes[i-19:i+1]
        ) / 20

        ma50 = sum(
            closes[i-49:i+1]
        ) / 50

        average_volume = sum(
            volumes[i-20:i]
        ) / 20

        if average_volume <= 0:
            continue

        returns = [
            closes[j]/closes[j-1]-1
            for j in range(i-19, i+1)
        ]

        mean_return = sum(returns)/20

        volatility = math.sqrt(
            sum(
                (x-mean_return)**2
                for x in returns
            ) / 20
        )

        # Signal after day i is complete.
        # Hypothetical entry next session open.
        # Outcome at next session close.
        entry = bars[i+1]["open"]
        exit_price = bars[i+1]["close"]

        net = (
            exit_price * (1-0.002)
            / (entry * (1+0.002))
            - 1
        )

        rows.append({
            "time": bars[i+1]["timestamp"],
            "label_end": bars[i+2]["timestamp"],
            "features": [
                p/ma20-1,
                p/ma50-1,
                p/closes[i-5]-1,
                p/closes[i-20]-1,
                volumes[i]/average_volume,
                volatility,
                (
                    bars[i]["high"]
                    - bars[i]["low"]
                )/p
            ],
            "label": int(net > 0)
        })

    return rows


def metrics_only(result):

    allowed = {
        "status", "model",
        "train_samples", "test_samples",
        "accuracy", "accuracy_lift", "balanced_accuracy", "train_positive_rate",
        "baseline_accuracy",
        "brier_score",
        "baseline_brier_score",
        "calibrated", "trade_ready"
    }

    return {
        k: v for k, v in result.items()
        if k in allowed
    }


def evaluate_symbol(bars):

    if len(bars) < 350:
        return {
            "status": "INSUFFICIENT_HISTORY",
            "bars": len(bars)
        }

    normalized = prepare_bars(bars)

    prices = [
        price for _, price in normalized
    ]

    learning = make_features(bars)

    if len(learning) < 200:
        return {
            "status": "INSUFFICIENT_FEATURES"
        }

    # Existing OMEGA engines.
    logistic = fit(learning)
    models = compare(learning)
    river = online_learning(learning)
    explanation = explain(learning)

    tuned = optimize(prices, trials=20)

    cut = int(len(prices)*0.7)

    # Compare both strategies on the SAME holdout.
    baseline = backtest(prices[cut:])

    return {
        "status": "HISTORICAL_RESEARCH",
        "bars": len(bars),
        "feature_samples": len(learning),
        "logistic": metrics_only(logistic),
        "model_comparison": models,
        "online_learning": river,
        "explanation": explanation,
        "strategy": {
            "baseline_holdout": baseline,
            "optimized": tuned
        },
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

    output = Path(args.output).expanduser().resolve()

    for parent in (
        output, *output.parents
    ):
        if (parent / ".git").exists():
            raise PermissionError(
                "Private output inside repository"
            )

    output.mkdir(
        parents=True,
        exist_ok=True,
        mode=0o700
    )

    output.chmod(0o700)

    key, secret = credentials()

    report = {
        "project": "GHAZI OMEGA MASTER V4",
        "dataset": "REAL_HISTORICAL_EQUITY_IEX",
        "source": "ALPACA",
        "timeframe": "1Day",
        "adjustment": "split",
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "results": {},
        "public_distribution": False,
        "trade_ready": False,
        "auto_trade": False,
        "actual_option_contract_tested": False
    }

    symbols = list(dict.fromkeys(
        x.strip().upper()
        for x in args.symbols.split(",")
        if x.strip()
    ))

    if not symbols or any(
        s not in SYMBOLS for s in symbols
    ):
        raise ValueError("Unsupported symbol")

    for symbol in symbols:

        print("RESEARCH:", symbol, flush=True)

        try:
            bars = fetch(symbol, key, secret)

            report["results"][symbol] = (
                evaluate_symbol(bars)
            )

        except PermissionError:

            report["results"][symbol] = {
                "status": "BLOCKED_PROVIDER_ACCESS"
            }

            break

        except Exception as exc:

            report["results"][symbol] = {
                "status": "FAILED",
                "error_type": type(exc).__name__
            }

        print(
            symbol,
            report["results"][symbol]["status"],
            flush=True
        )

    report["completed"] = sum(
        r["status"] == "HISTORICAL_RESEARCH"
        for r in report["results"].values()
    )

    report["requested"] = len(symbols)

    report["status"] = (
        "COMPLETE"
        if report["completed"] == len(symbols)
        else "PARTIAL_OR_BLOCKED"
    )

    path = output / "master_v4.json"

    temporary = output / "master_v4.tmp"

    with temporary.open("w") as file:
        json.dump(
            report, file,
            indent=2,
            allow_nan=False
        )

    temporary.chmod(0o600)
    temporary.replace(path)

    print(
        "COMPLETED:",
        report["completed"],
        "/",
        len(symbols)
    )

    print("PRIVATE REPORT:", path)

    return (
        0 if report["status"] == "COMPLETE"
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
