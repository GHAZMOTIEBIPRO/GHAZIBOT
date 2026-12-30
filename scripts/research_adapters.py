"""Optional read-only adapters. No order client, quote storage or execution authority."""
import argparse
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path
from statistics import mean, median

from options_radar import stock_walk_forward as wf
from options_radar.paper_session import FEE_PER_CONTRACT_SIDE


def checked_quotes(frame, *, asof_ns, max_age_ns):
    """One contract, provider timestamps in nanoseconds. Never impute missing sizes."""
    import pandera.pandas as pa

    schema = pa.DataFrameSchema({
        "timestamp": pa.Column(int, pa.Check.gt(0), unique=True),
        **{k: pa.Column(float, [pa.Check.gt(0), pa.Check(math.isfinite, element_wise=True)])
           for k in ("bid", "ask")},
        **{k: pa.Column(int, pa.Check.gt(0)) for k in ("bid_size", "ask_size")},
    }, strict=True)
    schema.validate(frame)
    if (frame.empty or not frame.timestamp.is_monotonic_increasing
            or not (frame.bid < frame.ask).all()
            or not 0 <= asof_ns - int(frame.timestamp.iloc[-1]) <= max_age_ns):
        raise ValueError("unusable quote window")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "quotes.csv"
        frame.to_csv(path, index=False)
        subprocess.run([os.environ["MARKETLINT"], "validate", str(path), "--kind", "quotes",
                        "--timestamp-unit", "ns"], timeout=20, check=True, capture_output=True)
    return frame


def daily_disagreements(left, right):
    """Two caller-supplied adjusted daily OHLC dataframes for one instrument."""
    import numpy as np
    from xprice_check import ProviderData, pairwise_compare

    fields = ["Open", "High", "Low", "Close"]
    for frame in (left, right):
        if (frame.empty or not frame.index.is_unique or frame.index.hasnans
                or not np.isfinite(frame[fields]).all().all() or (frame[fields] <= 0).any().any()):
            raise ValueError("invalid adjusted daily series")
    _, stats = pairwise_compare(ProviderData("left", left[fields]), ProviderData("right", right[fields]),
                                abs_tol=0.01, rel_tol=0.001)
    return {k: stats[k] for k in ("common_dates", "missing_from_first", "missing_from_second", "discrepancies")}


def quote_stream(key, secret, symbols, handler):
    """Return an unstarted indicative-only client. No credentials needed in CI."""
    from alpaca.data.enums import OptionsFeed
    from alpaca.data.live.option import OptionDataStream

    if not symbols or "*" in symbols:
        raise ValueError("explicit contracts required")
    stream = OptionDataStream(key, secret, feed=OptionsFeed.INDICATIVE)
    stream.subscribe_quotes(handler, *symbols)
    return stream


def filing_link(cik, company, form, filed, accession):
    """Generate EDGAR index link locally from filing metadata, without SEC traffic."""
    import re
    from edgar import Filing

    if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession) or int(cik) <= 0:
        raise ValueError("invalid filing identifier")
    filing = Filing(cik=int(cik), company=company, form=form, filing_date=filed, accession_no=accession)
    return filing.homepage_url


def replay(frame, *, asof_ns, slip_probability, tick=0.01):
    """One standard long option, two separate snapshots, one tick adverse stress."""
    from nautilus_trader.backtest.models import FillModel
    from options_backtester import Direction, MarketAtBidAsk, PerContractCommission

    checked_quotes(frame, asof_ns=asof_ns, max_age_ns=5_000_000_000)
    if len(frame) != 2 or not math.isfinite(tick) or tick <= 0 or not 0 <= slip_probability <= 1:
        raise ValueError("invalid replay parameters")
    model = FillModel(prob_slippage=slip_probability, random_seed=42)
    fills = MarketAtBidAsk()
    fee = PerContractCommission(rate=FEE_PER_CONTRACT_SIDE)
    buy = fills.get_fill_price(frame.iloc[0], Direction.BUY) + tick * model.is_slipped()
    sell = max(0, fills.get_fill_price(frame.iloc[1], Direction.SELL) - tick * model.is_slipped())
    costs = sum(fee.option_cost(price, 1, 100) for price in (buy, sell))
    return round(100 * (sell - buy) - costs, 2)


def compare(audit, train_size=10, cost_pct=0.06):
    """Compare scores above past median with all eligible records on the same days."""
    import pandas as pd
    from skfolio.model_selection import WalkForward

    rows, rejected = wf._timed_decisive_rows(audit)
    rows = [r for r in rows if r["_return_60m"] is not None and math.isfinite(float(r["entry_score"]))]
    days = sorted({wf._session(r) for r in rows})
    result = dict(sessions=len(days), timing_rejected=rejected, paired_sessions=0,
                  status="insufficient", execution_authority=False, cost_pct=cost_pct)
    if len(days) <= train_size:
        return result
    X = pd.DataFrame({"index": range(len(days))}, index=pd.to_datetime(days))
    pairs = []
    for train, test in WalkForward(train_size=train_size, test_size=1).split(X):
        session = days[test[0]]
        past = {days[i] for i in train}
        cutoff = wf._training_cutoff(session)
        if max(past) >= session:
            raise ValueError("future training day")
        scores = [r["_score"] for r in rows if wf._session(r) in past and r["_label_available_at"] < cutoff]
        if not scores:
            continue
        threshold = median(scores)
        base = [r for r in rows if wf._session(r) == session]
        selected = [r for r in base if r["_score"] > threshold]
        if selected:
            pairs.append([mean(r["_return_60m"] for r in group) - cost_pct for group in (selected, base)])
    if pairs:
        result.update(status="diagnostic_only", paired_sessions=len(pairs),
                      selected_net_pct=round(mean(a for a, b in pairs), 5),
                      baseline_net_pct=round(mean(b for a, b in pairs), 5))
    return result


def filing_audit(payload):
    """Compare existing SEC links against the archive path built by EdgarTools."""
    from urllib.parse import urlsplit

    filings = payload.get("filings")
    if payload.get("schema") != "ghazi.sec_issuer_pulse.v1" or not isinstance(filings, list):
        raise ValueError("invalid SEC report")
    matched = 0
    for row in filings:
        try:
            index = filing_link(row["cik"], row["issuer"], row["form"], row["filing_date"],
                                row["accession_number"])
            actual = urlsplit(row["source_url"])
            parent = "/Archives/edgar/data/{}/{}/".format(int(row["cik"]), row["accession_number"].replace("-", ""))
            if (row.get("original_filing_confirmed") is True and actual.scheme == "https"
                    and actual.netloc == "www.sec.gov" and actual.path.startswith(parent)
                    and "/" not in actual.path[len(parent):] and actual.path[len(parent):] not in ("", ".", "..")
                    and index.startswith("https://www.sec.gov" + parent)):
                matched += 1
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
    return {"links": len(filings), "matching_archive_path": matched}


def check_splits():
    import pandas as pd
    records = {}
    for day in pd.bdate_range("2025-03-03", periods=12).strftime("%Y-%m-%d"):
        for score, ret in [(20, -1), (80, 1)]:
            records[day + str(score)] = {
                "signal_session_date": day, "signal_session_valid": True, "entry_score": score,
                "signal_time": day + "T15:00:00Z", "audit_terminal_at": day + "T16:00:00Z",
                "audited_at": day + "T17:00:00Z", "audit_status": "success" if ret > 0 else "failed",
                "checkpoints": {"60m": {"observed_at": day + "T16:00:00Z", "coverage_qualified": True,
                                        "directional_return_pct": ret}}}
    report = compare({"records": records})
    assert report["paired_sessions"] == 2 and report["selected_net_pct"] == 0.94
    assert report["baseline_net_pct"] == -0.06
    assert compare({"records": {}})["status"] == "insufficient"


def smoke():
    import pandas as pd
    import pandera.pandas as pa

    async def discard(_quote):
        return None

    quote_stream("offline", "offline", ["SPY261230C00735000"], discard)
    print("Alpaca offline subscription configured")
    assert "0000320193" in filing_link(320193, "Apple Inc.", "10-K", "2023-11-03", "0000320193-23-000106")
    print("EdgarTools offline filing link OK")
    a = pd.DataFrame({"Open": [10.], "High": [12.], "Low": [9.], "Close": [11.]},
                     index=pd.to_datetime(["2025-01-02"]))
    assert daily_disagreements(a, a.assign(Close=10.5))["discrepancies"] == 1
    print("Price Check disagreement found")
    now = 1760000000000000000
    q = pd.DataFrame({"timestamp": [now - 1000000000, now], "bid": [2.41, 2.41],
                      "ask": [2.43, 2.43], "bid_size": [3, 5], "ask_size": [2, 4]})
    for bad in (q.assign(bid=2.5), q.assign(ask_size=0), q.iloc[::-1], q.assign(timestamp=now),
                q.assign(timestamp=[now - 10, now - 1])):
        try:
            checked_quotes(bad, asof_ns=now, max_age_ns=0)
        except (ValueError, pa.errors.SchemaError):
            continue
        raise AssertionError("bad quote accepted")
    with tempfile.TemporaryDirectory() as folder:
        crossed = Path(folder) / "crossed.csv"
        q.assign(bid=3.0).to_csv(crossed, index=False)
        failure = subprocess.run([os.environ["MARKETLINT"], "validate", str(crossed), "--kind", "quotes",
                                  "--timestamp-unit", "ns"], timeout=20, capture_output=True)
        assert failure.returncode != 0 and b"crossed_quote" in failure.stdout + failure.stderr
    assert replay(q, asof_ns=now, slip_probability=0.0) == -6.58
    assert replay(q, asof_ns=now, slip_probability=1.0) == -8.58
    print("Pandera, MarketLint, NautilusTrader and Options Portfolio Backtester OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--sec", type=Path, required=True)
    args = parser.parse_args()
    check_splits()
    print("SKfolio chronology fixture OK")
    sec = filing_audit(json.loads(args.sec.read_text()))
    print("EdgarTools", sec)
    smoke()
    result = compare(json.loads(args.audit.read_text()))
    line = f"SEC {sec} | SKfolio | بحث تاريخي فقط · " + json.dumps(result, allow_nan=False)
    print(line)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            print(line, file=summary)
