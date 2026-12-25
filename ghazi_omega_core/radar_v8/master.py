import os
import json
import math
import time
import argparse
import tempfile
import getpass
import unittest

from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlencode

from .market import analyze
from .options import monitor
from .explosion import scan
from .omega_expansion import market_intelligence, stock_intelligence, roadmap

ROOT=Path("/omega/results")

SYMBOLS=[
    "SPY","QQQ","TSLA","NVDA","AMD",
    "MU","MSFT","META","GOOG","BABA"
]

DATA="https://data.alpaca.markets"
BROKER="https://paper-api.alpaca.markets"

def now():
    return datetime.now(timezone.utc)

def save(name,data):
    ROOT.mkdir(mode=0o700,exist_ok=True)
    ROOT.chmod(0o700)
    fd,tmp=tempfile.mkstemp(dir=ROOT)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(data,f,indent=2,allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,ROOT/name)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def number(value):
    try:
        x=float(value)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):
        return None

def chunks(items,n):
    for i in range(0,len(items),n):
        yield items[i:i+n]

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Client:

    def __init__(self,key,secret):
        self.headers={
            "APCA-API-KEY-ID":key,
            "APCA-API-SECRET-KEY":secret,
            "Accept":"application/json"
        }

    def get(self,host,path,params=None):
        if host not in (DATA,BROKER):
            raise ValueError("Host not allowed")

        url=host+path
        if params:
            url+="?"+urlencode(params)

        req=Request(url,headers=self.headers)

        for attempt in range(3):
            try:
                with build_opener(NoRedirect()).open(req,timeout=30) as response:
                    return json.load(response)
            except Exception as e:
                code=getattr(e,"code",None)
                if code in (301,302,303,307,308,400,401,403,404):
                    raise
                if attempt==2:
                    raise
                time.sleep(2**attempt)

def error(e):
    return {
        "status":"BLOCKED_OR_FAILED",
        "type":type(e).__name__,
        "http_status":getattr(e,"code",None)
    }

# =====================================
# 02 - MARKET SESSION AND FRESHNESS
# =====================================

def session(client):
    try:
        d=client.get(BROKER,"/v2/clock")
        return {
            "status":"VERIFIED",
            "is_open":d.get("is_open") is True,
            "timestamp":d.get("timestamp"),
            "next_open":d.get("next_open")
        }
    except Exception as e:
        return error(e)

def age_minutes(stamp):
    try:
        dt=datetime.fromisoformat(
            stamp.replace("Z","+00:00")
        )
        return (now()-dt).total_seconds()/60
    except Exception:
        return None

# =====================================
# 03 - UNDERLYING MARKET ENGINE
# =====================================

def markets(client,clock):
    from ..intraday_research import fetch_intraday

    key=client.headers["APCA-API-KEY-ID"]
    secret=client.headers["APCA-API-SECRET-KEY"]

    results={}

    for symbol in SYMBOLS:
        result={}
        results[symbol]=result

        for minutes in (5,15):
            try:
                frame=fetch_intraday(
                    symbol,key,secret,
                    f"{minutes}Min",days=7
                ).sort_index()

                frame=frame[[a is not None and a>=minutes for a in (age_minutes(t.isoformat()) for t in frame.index)]]
                bars=frame[
                    ["close","high","low","volume"]
                ].tail(100).to_dict("records")

                data=analyze(bars)
                data["expansion"]=market_intelligence(bars)
                data["source"]="ALPACA_IEX"
                data["index_proxy"]={"SPY":"SPX","QQQ":"NDX"}.get(symbol)

                stamp=(
                    frame.index[-1].isoformat()
                    if len(frame) else None
                )

                age=age_minutes(stamp) if stamp else None

                fresh=(
                    clock.get("is_open") is True
                    and age is not None
                    and minutes<=age<=minutes+5
                )

                data.update(
                    timestamp=stamp,
                    age_minutes=age,
                    freshness_verified=fresh
                )

                if not fresh:
                    data["historical_direction"]=data.get(
                        "direction","WAIT"
                    )
                    data["direction"]="WAIT"

                result[str(minutes)]=data

            except Exception as e:
                result[str(minutes)]=error(e)

        a=result.get("5",{}).get("direction")
        b=result.get("15",{}).get("direction")

        result["consensus"]=(
            a if a==b and a in (
                "CALL_WATCH","PUT_WATCH"
            ) else "WAIT"
        )

        print("MARKET",symbol,
              result["consensus"],flush=True)

    return results

# =====================================
# 04 - OPTIONS ACTIVITY MONITOR
# =====================================

def quote_activity(current, previous, clock):
    # Indicative quote movement only; never label as executed order flow.
    if clock.get("is_open") is not True or not previous:
        return None
    a=age_minutes(current.get("quote_time"))
    b=age_minutes(previous.get("quote_time"))
    if a is None or b is None or not 0<=a<=5 or not 1<=b-a<=30:
        return None
    old=number(previous.get("mid"))
    new=number(current.get("mid"))
    if old is None or new is None or old<=0 or new<=0:
        return None
    change=100*(new/old-1)
    return {"mid_change_pct":change,"interval_minutes":b-a,
            "quote_alert":change>=25 and current["spread_pct"]<=15
                          and previous["spread_pct"]<=15,
            "activity_verified":False}

def options(client,clock=None):
    clock=clock or {}
    try:
        prior=json.loads((ROOT/"option_quote_baseline.json").read_text())
    except (OSError,ValueError):
        prior={}
    baseline={}

    results={}
    for symbol in SYMBOLS:
        try:
            snapshots={}
            token=None
            pages=0

            seen_tokens=set()
            pagination_reason="PAGE_LIMIT"
            while pages<30:
                params={
                    "feed":"indicative",
                    "limit":1000
                }

                if token:
                    params["page_token"]=token

                data=client.get(
                    DATA,
                    "/v1beta1/options/snapshots/"+symbol,
                    params
                )

                snapshots.update(
                    data.get("snapshots",{})
                )

                pages+=1
                token=data.get("next_page_token")

                if not token:
                    pagination_reason="COMPLETE"
                    break
                if token in seen_tokens:
                    pagination_reason="REPEATED_TOKEN"
                    break
                seen_tokens.add(token)

            rows=[]
            baseline[symbol]={}

            for contract,s in snapshots.items():
                quote=s.get("latestQuote") or {}
                trade=s.get("latestTrade") or {}
                bid=number(quote.get("bp"))
                ask=number(quote.get("ap"))

                if bid is None or ask is None:
                    continue

                if not 0<bid<=ask:
                    continue

                mid=(bid+ask)/2

                rows.append({
                    "contract":contract,
                    "mid":mid,
                    "bid":bid,
                    "ask":ask,
                    "spread_pct":100*(ask-bid)/mid,
                    "last_trade":number(trade.get("p")),
                    "quote_time":quote.get("t"),
                    "implied_volatility":number(
                        s.get("impliedVolatility")
                    ),
                    "activity_verified":False,
                    "watch":False
                })

            for row in rows:
                contract=row["contract"]
                movement=quote_activity(row,prior.get(symbol,{}).get(contract),clock)
                row["quote_movement"]=movement
                row["quote_alert"]=bool(movement and movement["quote_alert"])
                baseline[symbol][contract]={k:row[k] for k in ("mid","spread_pct","quote_time")}
            rows.sort(key=lambda r:(not r["quote_alert"],r["spread_pct"]))

            results[symbol]={
                "status":"SNAPSHOTS_AVAILABLE",
                "feed":"INDICATIVE",
                "contracts":len(snapshots),
                "valid_quotes":len(rows),
                "pagination_complete":pagination_reason=="COMPLETE",
                "pagination_reason":pagination_reason,
                "pages_scanned":pages,
                "quotes":rows[:30],
                "indicative_quote_alerts":sum(r["quote_alert"] for r in rows),
                "quote_comparisons":sum(r["quote_movement"] is not None for r in rows),
                "activity_status":
                    "VOLUME_BASELINE_AND_OI_REQUIRED"
            }

            print("OPTIONS",symbol,
                  len(snapshots),flush=True)

        except Exception as e:
            results[symbol]=error(e)
            print("OPTIONS",symbol,"BLOCKED",flush=True)

    if clock.get("is_open") is True:
        save("option_quote_baseline.json",baseline)
    return results

# =====================================
# 05 - US STOCK UNIVERSE
# =====================================

def universe(client):
    assets=client.get(
        BROKER,"/v2/assets",
        {"status":"active","asset_class":"us_equity"}
    )

    return sorted({
        a["symbol"]
        for a in assets
        if a.get("tradable")
        and a.get("exchange") in (
            "NYSE","NASDAQ","AMEX","ARCA","BATS"
        )
        and a.get("symbol")
    })

# =====================================
# 06 - STOCKS BELOW $20
# =====================================

def cheap_stocks(client,clock):
    try:
        symbols=universe(client)
    except Exception as e:
        return error(e)

    rows=[]
    scanned=0
    missing=0
    failed=0
    failures=[]

    for batch in chunks(symbols,100):
        try:
            snapshots=client.get(
                DATA,"/v2/stocks/snapshots",
                {"symbols":",".join(batch),"feed":"iex"}
            )

            snapshots={k:v for k,v in snapshots.items() if k in batch}
            scanned+=len(snapshots)
            missing+=len(batch)-len(snapshots)

            for symbol,s in snapshots.items():
                daily=s.get("dailyBar") or {}
                prev=s.get("prevDailyBar") or {}
                trade=s.get("latestTrade") or {}

                price=number(trade.get("p"))
                previous=number(prev.get("c"))
                volume=number(daily.get("v"))
                old_volume=number(prev.get("v"))
                high=number(prev.get("h"))

                if price is None or not 0<price<20:
                    continue

                if previous is None or previous<=0:
                    continue

                if volume is None or volume<0 or old_volume is None or old_volume<=0:
                    continue

                ratio=volume/old_volume
                momentum=100*(price/previous-1)

                result=scan({
                    "symbol":symbol,
                    "price":price,
                    "relative_volume":ratio,
                    "momentum_pct":momentum,
                    "breakout":high is not None and price>high
                })

                age=age_minutes(trade.get("t"))
                fresh=clock.get("is_open") is True and age is not None and 0<=age<=5
                result["expansion"]=stock_intelligence({
                    "price":price,"momentum_pct":momentum,
                    "breakout":high is not None and price>high
                })
                result.update({
                    "preliminary_momentum_watch":fresh and momentum>=3 and high is not None and price>high,
                    "volume_baseline_verified":False,
                    "previous_day_volume_ratio":ratio,
                    "change_pct":momentum,
                    "quote_time":trade.get("t"),
                    "freshness_verified":fresh,
                    "watch":False,
                    "catalyst_verified":False
                })

                rows.append(result)

        except Exception as e:
            failed+=len(batch)
            failures.append(error(e))

        time.sleep(.35)

    rows.sort(
        key=lambda r:r.get("watch_score",0),
        reverse=True
    )

    return {
        "status":"PRELIMINARY_SCREEN",
        "universe":len(symbols),
        "scanned":scanned,
        "failed_symbols":failed,
        "missing_symbols":missing,
        "coverage_pct":round(100*scanned/len(symbols),2) if symbols else None,
        "failures":failures,
        "under_20":len(rows),
        "candidates":rows[:100],
        "volume_metric":"CURRENT_VS_PREVIOUS_DAY",
        "risk_and_catalyst_data_verified":False
    }

# =====================================
# 07 - SOURCE PROJECT INVENTORY
# =====================================

def registry():
    path=ROOT/"master_v8_registry.json"

    if not path.exists():
        return {"status":"MISSING"}

    data=json.loads(path.read_text())

    return {
        "downloaded":sum(
            bool(x.get("downloaded")) for x in data
        ),
        "license_files":sum(
            bool(x.get("license_files")) for x in data
        ),
        "projects":len(data),
        "external_code_integration_verified":False
    }

# =====================================
# 08 - UNIFIED REPORT AND HISTORY
# =====================================

def central_audit(report):
    """Deterministic research gate; not a trained model or trade signal."""
    market=report.get("markets",{})
    options_data=report.get("options",{})
    stocks=report.get("stocks_under_20",{})
    opened=report.get("session",{}).get("is_open") is True
    directions=[]
    quotes=[]
    candidates=[]
    for symbol in SYMBOLS:
        row=market.get(symbol,{})
        if opened and row.get("consensus") in ("CALL_WATCH","PUT_WATCH") and all(
            row.get(str(m),{}).get("freshness_verified") is True for m in (5,15)
        ):
            directions.append({"symbol":symbol,"direction":row["consensus"]})
        chain=options_data.get(symbol,{})
        if opened and chain.get("status")=="SNAPSHOTS_AVAILABLE":
            for q in chain.get("quotes",[]):
                age=age_minutes(q.get("quote_time"))
                if q.get("quote_alert") is True and age is not None and 0<=age<=5:
                    quotes.append({"symbol":symbol,"contract":q["contract"],
                                   "kind":"INDICATIVE_QUOTE_MOVEMENT"})
    if opened:
        for row in stocks.get("candidates",[]):
            age=age_minutes(row.get("quote_time"))
            if row.get("preliminary_momentum_watch") is True and age is not None and 0<=age<=5:
                candidates.append({"symbol":row.get("symbol"),"price":row.get("price"),
                                   "kind":"PRELIMINARY_MOMENTUM"})
    return {"status":"RESEARCH_ONLY" if opened else "SESSION_CLOSED_OR_UNVERIFIED",
            "underlying_observations":directions,"indicative_option_observations":quotes,
            "preliminary_stock_observations":candidates,
            "stock_coverage_pct":stocks.get("coverage_pct"),
            "incomplete_option_chains":[s for s in SYMBOLS if
                options_data.get(s,{}).get("pagination_complete") is not True],
            "validated_signals":0,"profit_probability":None,"trade_ready":False,
            "learning_status":"OUTCOME_LABELS_REQUIRED"}

def record_observations(report):
    # Private bounded research journal. Outcomes are not inferred.
    path=ROOT/"observation_journal.json"
    try:
        journal=json.loads(path.read_text())
        if not isinstance(journal,list):
            raise ValueError("Invalid journal")
    except FileNotFoundError:
        journal=[]
    audit=report["central_audit"]
    seen={r["id"] for r in journal}
    added=0
    for group in ("underlying_observations","indicative_option_observations","preliminary_stock_observations"):
        for row in audit[group]:
            symbol=row.get("symbol")
            market=report.get("markets",{}).get(symbol,{}).get("5",{})
            stamp=market.get("timestamp") if group=="underlying_observations" else report["timestamp"]
            ident="|".join(str(x) for x in (group,symbol,row.get("contract"),row.get("direction"),stamp))
            if ident in seen:
                continue
            journal.append({"id":ident,"group":group,"observed_at":report["timestamp"],
                            "observation":row,"reference_price":market.get("price") if group=="underlying_observations" else row.get("price"),
                            "outcomes":{str(m):None for m in (5,15,30,60)},
                            "status":"AWAITING_VERIFIED_OUTCOMES"})
            seen.add(ident)
            added+=1
    save("observation_journal.json",journal[-10000:])
    return {"added":added,"retained":min(len(journal),10000),"outcomes_verified":0,
            "retention_limit":10000,"training_enabled":False}

def news_research(client):
    # Authorized provider headlines; not verified catalysts.
    data=client.get(DATA,"/v1beta1/news",{"symbols":",".join(SYMBOLS),"limit":50})
    rows=[]
    for item in data.get("news",[]):
        rows.append({"id":item.get("id"),"symbols":item.get("symbols",[]),
                     "headline":item.get("headline"),"created_at":item.get("created_at"),
                     "source":item.get("source"),"verified_catalyst":False})
    return {"status":"HEADLINES_AVAILABLE","count":len(rows),"items":rows,
            "pagination_complete":not bool(data.get("next_page_token")),
            "publication":"DISABLED"}

def cycle(client):
    report={
        "version":"MASTER_OMEGA",
        "timestamp":now().isoformat(),
        "private":True,
        "auto_trade":False,
        "trade_ready":False,
        "session":session(client),
        "projects":registry(),
        "publication":"DISABLED",
        "model_retraining":"NOT_PERFORMED"
    }

    save("master_in_progress.json",report)
    if report["session"].get("http_status")==401:
        report["status"]="AUTHENTICATION_FAILED"
        report["cycle_finished_at"]=now().isoformat()
        save("master_failed_auth.json",report)
        raise PermissionError("Alpaca authentication failed; check paper credentials")

    tasks=[
        ("news",lambda:news_research(client)),
        ("markets",lambda:markets(
            client,report["session"]
        )),
        ("options",lambda:options(client,report["session"])),
        ("stocks_under_20",lambda:cheap_stocks(
            client,report["session"]
        ))
    ]

    for name,task in tasks:
        try:
            report[name]=task()
        except Exception as e:
            report[name]=error(e)

        save("master_in_progress.json",report)

    stamp=now().strftime("%Y%m%d_%H%M%S_%f")
    report["central_audit"]=central_audit(report)
    try:
        report["observation_journal"]=record_observations(report)
    except Exception as e:
        report["observation_journal"]=error(e)
    report["expansion_integration"]={"market":"CONNECTED","stocks":"CONNECTED_PARTIAL","options":"VOLUME_AND_OI_REQUIRED","roadmap":roadmap(),"live_validation":False}
    report["cycle_finished_at"]=now().isoformat()
    save("master_"+stamp+".json",report)
    save("master_latest.json",report)

    print("\n=== MASTER REPORT ===")
    print("SESSION:",report["session"])
    print("PROJECTS:",report["projects"])
    print("MARKET ASSETS:",len(
        report.get("markets",{})
    ))
    print("OPTIONS SOURCES:",len(
        report.get("options",{})
    ))

    stocks=report.get("stocks_under_20",{})

    print("STOCK UNIVERSE:",stocks.get("universe"))
    print("STOCKS SCANNED:",stocks.get("scanned"))
    print("STOCKS UNDER 20:",stocks.get("under_20"))
    print("FAILED SYMBOLS:",stocks.get("failed_symbols"))
    print("REPORT:",ROOT/"master_latest.json")
    print("AUTO TRADE: FALSE")
    print("PUBLICATION: DISABLED")

# =====================================
# 09 - MASTER TESTS
# =====================================

class Tests(unittest.TestCase):

    def test_redirect_blocked(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,None,None,"https://example.org"))

    def test_closed_quote_alert(self):
        self.assertIsNone(quote_activity({}, {}, {"is_open":False}))

    def test_central_closed(self):
        r=central_audit({"session":{"is_open":False},"markets":{"SPY":{"consensus":"CALL_WATCH"}}})
        self.assertEqual(r["underlying_observations"],[])
        self.assertEqual(r["validated_signals"],0)
        self.assertFalse(r["trade_ready"])

    def test_central_stale(self):
        r=central_audit({"session":{"is_open":True},"markets":{"SPY":{"consensus":"CALL_WATCH"}}})
        self.assertEqual(r["underlying_observations"],[])

    def test_number(self):
        self.assertIsNone(number("nan"))
        self.assertEqual(number("5"),5)

    def test_chunks(self):
        self.assertEqual(
            list(chunks([1,2,3],2)),
            [[1,2],[3]]
        )

    def test_age(self):
        self.assertIsNone(age_minutes("invalid"))

    def test_stock_limit(self):
        self.assertEqual(
            scan({
                "price":20,
                "relative_volume":5,
                "momentum_pct":10
            })["status"],"EXCLUDED"
        )

    def test_missing_options(self):
        self.assertEqual(
            monitor({})["status"],"MISSING_DATA"
        )

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--test",action="store_true")
    parser.add_argument("--loop",action="store_true")
    args=parser.parse_args()

    if args.test:
        result=unittest.TextTestRunner(
            verbosity=2
        ).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(
                Tests
            )
        )
        return 0 if result.wasSuccessful() else 1

    if os.getenv(
        "ALPACA_INTERNAL_DATA_USE_AUTHORIZED"
    )!="true":
        raise PermissionError("Authorization required")

    if "alpaca" not in os.getenv(
        "DATA_TERMS_CONFIRMED",""
    ).split(","):
        raise PermissionError("Data terms required")

    key=getpass.getpass("Alpaca API key: ").strip()
    secret=getpass.getpass("Alpaca secret: ").strip()

    if not key or not secret:
        raise ValueError("Missing credentials")

    client=Client(key,secret)

    while True:
        cycle(client)

        if not args.loop:
            break

        time.sleep(900)

    return 0

if __name__=="__main__":
    raise SystemExit(main())
