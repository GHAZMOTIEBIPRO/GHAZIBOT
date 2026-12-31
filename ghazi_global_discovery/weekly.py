"""One bounded metadata pass per source, ranked for human review only."""
import argparse
import datetime as dt
import os
import re
from urllib.parse import urlsplit

from .engine import HOSTS, PROFILES, SOURCES, read_json, scan

NEEDS = ("SPY options historical", "intraday options bid ask", "US stock minute data",
         "equity options transaction costs backtesting")


def safe(value):
    return re.sub(r"[^\w./ -]+", " ", str(value))[:120].strip()


def stale(row, now):
    if row.get("archived"):
        return True
    if row["kind"] != "code":
        return False
    try:
        when = dt.datetime.fromisoformat(row["last_activity"].replace("Z", "+00:00"))
        return not dt.timedelta(0) <= now - when <= dt.timedelta(days=730)
    except (TypeError, ValueError):
        return False  # unknown activity stays quarantined


# The SKS mirror carries the identical original Dubach README used by the EOD audit.
KNOWN_ARCHIVES = {("github.com", "/waterscep/sks-options-dataset-hist"),
                  ("github.com", "/anahatsingh-ui/options-dataset-hist")}


# Metadata classification is intentionally conservative, not proof of US coverage.
FOREIGN = {"india", "indian", "nse", "nifty", "sensex", "bse", "shanghai", "shenzhen",
           "nikkei", "hangseng", "kospi", "korean", "pakistan", "pakistani",
           "brazilian", "bovespa", "saudi", "tadawul"}
NONFINANCE = {"espionage", "satellite", "satellites", "telescope", "telescopes",
              "hubble", "fiction", "spyware", "robot", "robots", "covert",
              "gravity", "ligo", "glitch", "glitches", "coldwar", "nasa"}
TICKERS = {"spy", "qqq", "ndx", "spx", "nvda", "tsla", "amd", "iwm"}
FINANCE = {"stock", "stocks", "equity", "equities", "etf", "etfs", "market",
           "markets", "trading", "finance", "financial", "option", "options",
           "volatility", "greeks", "hedging", "ohlcv", "opra", "0dte",
           "backtest", "backtesting", "futures", "portfolio", "nasdaq", "nyse"}
TECHNICAL = {"tick", "minute", "intraday", "volatility", "slippage", "liquidity",
             "quotes", "quote", "ohlcv", "spread", "microstructure", "backtest",
             "backtesting", "execution", "bid", "greeks", "trading", "transaction",
             "historical", "data", "dataset", "pricing", "hedging", "market", "markets"}


def relevant(text):
    words = set(re.findall("[a-z0-9]+", text.casefold()))
    # Negative evidence takes precedence even when a ticker appears.
    if words & (FOREIGN | {"bitcoin", "crypto", "housing", "forex"}):
        return False
    if words & NONFINANCE or {"cold", "war"} <= words or {"spy", "vs"} <= words:
        return False
    # SPY alone is ambiguous. Demand independent financial context.
    if words & TICKERS and words & FINANCE:
        return True
    if words & {"0dte", "opra"} and words & (FINANCE - {"0dte", "opra"}):
        return True
    # General financial tools are retained as unverified research candidates.
    return bool(words & {"equity", "equities", "option", "options", "stock", "stocks", "etf", "etfs"}
                and words & TECHNICAL and words & FINANCE)


def collect(profile="master", sources=SOURCES, transport=read_json):
    now = dt.datetime.now(dt.timezone.utc)
    queries = NEEDS if profile == "master" else PROFILES[profile]
    week = (now.date() - dt.date(2026, 12, 28)).days // 7
    rows, runs, seen = [], [], set()
    excluded = 0
    for i, source in enumerate(dict.fromkeys(sources)):
        query = queries[(week + i) % len(queries)]
        result = scan(query, [source], limit=5, transport=transport)
        runs.append(dict(result["runs"][0], query=query))
        for row in result["candidates"]:
            url = urlsplit(row["url"])
            if stale(row, now) or url.hostname not in HOSTS[source] or not url.path.strip("/"):
                excluded += 1
                continue
            host = "doi.org" if url.hostname == "dx.doi.org" else url.hostname
            key = (host, url.path.rstrip("/").casefold() if host in {"doi.org", "github.com"}
                   else url.path.rstrip("/"))
            text = (row["name"] + " " + row["description"]).lower()
            if key in seen or (profile == "master" and (key in KNOWN_ARCHIVES or not relevant(text))):
                excluded += 1
                continue
            seen.add(key)
            words = set(re.findall(r"\w+", query.lower()))
            hits = sorted(w for w in words if w in text)
            rows.append(dict(row, query=query, hits=hits))
    rows.sort(key=lambda row: -len(row["hits"]))
    return dict(profile=profile, generated_at=now.isoformat(), runs=runs, candidates=rows,
                excluded=excluded, approved=0, execution_grade=False)


def render(report):
    yield "## GHAZI GLOBAL DISCOVERY Ω"
    yield "فحص وصفي فقط · الاعتماد صفر · لا تنزيل ولا تنفيذ"
    yield ""
    yield "| المصدر | الاستعلام | الحالة | عدد النتائج |"
    yield "|---|---|---|---|"
    for run in report["runs"]:
        status = run.get("http_status") or run.get("error_type") or "OK"
        yield f'| {run["source"]} | {run["query"]} | {safe(status)} | {run.get("count", 0)} |'
    yield ""
    yield f'بعد التصفية {len(report["candidates"])} · المستبعد والمكرر {report["excluded"]}'
    yield ""
    yield "### المرشحون قيد العزل مرتبين بعدد الكلمات المطابقة"
    for item in report["candidates"]:
        origin = urlsplit(item["url"])
        path = safe(origin.hostname + origin.path)
        license_id = safe(item["declared_license"]) or "غير مذكور"
        yield f'- {item["source"]} · {safe(item["name"])} · {license_id} · {len(item["hits"])} · `{path}`'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=PROFILES, default="master")
    parser.add_argument("--cache", default=":memory:")
    parser.add_argument("--cooldown", action="store_true")
    args = parser.parse_args()
    from .v10 import Gate, codeberg_transport
    sources = [s for s in SOURCES if not (args.cooldown and s == "codeberg")]
    report = collect(args.profile, sources=sources, transport=codeberg_transport(Gate(args.cache)))
    if args.cooldown:
        report["runs"].append(dict(source="codeberg",query="cooldown",error_type="skipped",status="skipped",count=0))
    summary = "\n".join(render(report))
    print(summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            print(summary, file=out)
    return 0 if any(run["status"] == "ok" for run in report["runs"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
