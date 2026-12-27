import os
import sys
import json
import math
import time
import argparse
import tempfile
import getpass
import unittest
import re
import fcntl
from email.utils import parsedate_to_datetime
from statistics import median

from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlencode

from .market import analyze
from .options import monitor
from .sec_context import attach as attach_sec_context
from .activity_context import activity_context
from .explosion import scan
from .omega_expansion import market_intelligence, stock_intelligence, roadmap

ROOT=Path(os.getenv("GHAZI_MASTER_RESULTS","/omega/results"))

SYMBOLS=[
    "SPY","QQQ","TSLA","NVDA","AMD",
    "MU","MSFT","META","GOOG","BABA"
]

DATA="https://data.alpaca.markets"
BROKER="https://paper-api.alpaca.markets"
NY=ZoneInfo("America/New_York")
OPTION_ID=re.compile(r"^[A-Z]{1,6}\d{6}[CP]\d{8}$")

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

class RateLimited(ConnectionError):
    code = 429


def retry_delay(headers):
    """Respect Retry-After seconds or HTTP-date. Never busy-loop on invalid values."""
    raw = (headers or {}).get("Retry-After", "")
    try:
        seconds = int(raw)
    except (TypeError, ValueError):
        try:
            seconds = math.ceil((parsedate_to_datetime(raw) - now()).total_seconds())
        except (TypeError, ValueError, OverflowError, AttributeError):
            return 60
    return max(60, seconds)


class Client:

    def __init__(self,key,secret):
        self.cooldown_until = {}
        self.headers={
            "APCA-API-KEY-ID":key,
            "APCA-API-SECRET-KEY":secret,
            "Accept":"application/json"
        }

    def get(self,host,path,params=None):
        if host not in (DATA,BROKER):
            raise ValueError("Host not allowed")

        if time.monotonic() < self.cooldown_until.get(host, 0):
            raise RateLimited("Provider cooldown active")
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
                if code == 429:
                    delay = retry_delay(getattr(e, "headers", None))
                    self.cooldown_until[host] = time.monotonic() + delay
                    raise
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
        age=age_minutes(d.get("timestamp"))
        if not isinstance(d.get("is_open"),bool) or age is None or not -0.1<=age<=2:
            raise ValueError("Invalid or stale market clock")
        return {
            "status":"VERIFIED",
            "is_open":d.get("is_open") is True,
            "timestamp":d.get("timestamp"),
            "next_open":d.get("next_open")
        }
    except Exception as e:
        return error(e)

def timestamp(stamp):
    if not isinstance(stamp, str):
        return None
    try:
        dt=datetime.fromisoformat(stamp.replace("Z","+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def age_minutes(stamp, reference=None):
    dt=timestamp(stamp)
    return ((reference or now())-dt).total_seconds()/60 if dt else None


def clock_open(clock, reference=None):
    age=age_minutes(clock.get("timestamp"), reference)
    return (clock.get("status")=="VERIFIED"
            and clock.get("is_open") is True
            and age is not None and -0.1<=age<=2)


def trading_calendar(client, reference, days=14):
    """Use the provider's actual session boundaries, including short sessions."""
    today=reference.astimezone(NY).date()
    first=today-timedelta(days=days)
    raw=client.get(BROKER,"/v2/calendar",
                   {"start":first.isoformat(),"end":today.isoformat()})
    if not isinstance(raw,list):
        raise ValueError("Invalid exchange calendar")
    calendar={}
    for row in raw:
        day=datetime.fromisoformat(row["date"]).date()
        if not first<=day<=today or day in calendar:
            raise ValueError("Invalid calendar date")
        opening=datetime.fromisoformat(row["date"]+"T"+row["open"]).replace(tzinfo=NY)
        closing=datetime.fromisoformat(row["date"]+"T"+row["close"]).replace(tzinfo=NY)
        if opening>=closing:
            raise ValueError("Invalid session hours")
        calendar[day]=(opening,closing)
    if not calendar:
        raise ValueError("Empty calendar")
    return calendar


def completed_bars(client, symbol, minutes, calendar, reference, *, option=False):
    """Current endpoint, completed regular-session bars only. No backtest changes."""
    if minutes not in (5,15):
        raise ValueError("Unsupported timeframe")
    if option and not OPTION_ID.fullmatch(symbol):
        raise ValueError("Invalid contract identity")
    delay=timedelta(minutes=15 if option else 0)
    cutoff=reference-delay
    start=min(pair[0] for pair in calendar.values()).astimezone(timezone.utc)
    params={"timeframe":f"{minutes}Min","start":start.isoformat(),
            "end":cutoff.isoformat(),"sort":"asc","limit":1000}
    path="/v1beta1/options/bars" if option else f"/v2/stocks/{symbol}/bars"
    if option:
        params["symbols"]=symbol
    else:
        params.update(feed="iex",adjustment="split")
    interval=timedelta(minutes=minutes)
    records={}
    tokens=set()
    for _ in range(20):
        page=client.get(DATA,path,params.copy())
        raw=page.get("bars")
        if option:
            if not isinstance(raw,dict) or set(raw)-{symbol}:
                raise ValueError("Invalid option bar identity")
            raw=raw.get(symbol,[])
        elif page.get("symbol")!=symbol:
            raise ValueError("Invalid stock bar identity")
        if not isinstance(raw,list):
            raise ValueError("Invalid bars")
        for row in raw:
            dt=timestamp(row.get("t"))
            if dt is None or not start<=dt<=cutoff:
                raise ValueError("Invalid bar timestamp")
            if dt in records:
                raise ValueError("Duplicate bar")
            bounds=calendar.get(dt.astimezone(NY).date())
            if not bounds or not bounds[0]<=dt or dt+interval>min(bounds[1],cutoff):
                continue
            offset=(dt-bounds[0]).total_seconds()
            if offset%(minutes*60):
                raise ValueError("Misaligned candle")
            o,h,l,c,v=(number(row.get(k)) for k in ("o","h","l","c","v"))
            if (None in (o,h,l,c,v) or min(o,h,l,c)<=0 or v<0
                    or not l<=min(o,c)<=max(o,c)<=h):
                raise ValueError("Invalid OHLCV")
            records[dt]={"timestamp":dt,"open":o,"high":h,"low":l,"close":c,"volume":v}
        token=page.get("next_page_token")
        if not token:
            return [records[k] for k in sorted(records)]
        if not isinstance(token,str) or token in tokens:
            raise ValueError("Repeated pagination token")
        tokens.add(token)
        params["page_token"]=token
    raise ValueError("Incomplete bar pagination")


def market_fresh(data,minutes,clock,reference=None):
    reference=reference or now()
    age=age_minutes(data.get("timestamp"),reference)
    stamp=timestamp(data.get("timestamp"))
    return (clock_open(clock,reference) and data.get("status")=="RESEARCH"
            and age is not None and minutes<=age<=minutes+5
            and stamp.astimezone(NY).date()==reference.astimezone(NY).date())


def markets(client,clock):
    calendar=trading_calendar(client,now())
    results={}
    for symbol in SYMBOLS:
        result={}
        results[symbol]=result
        # Long option/universe scans never supply the session authority here.
        if not clock_open(clock) and clock.get("is_open") is True:
            clock=session(client)
        for minutes in (5,15):
            try:
                reference=now()
                history=completed_bars(client,symbol,minutes,calendar,reference)
                bars=history[-100:]
                data=analyze(bars)
                data["expansion"]=market_intelligence(bars)
                data["source"]="ALPACA_IEX_PARTIAL_EXCHANGE"
                data["index_proxy"]={"SPY":"SPX","QQQ":"NDX"}.get(symbol)
                data["cash_index_supported"]=False if symbol in ("SPY","QQQ") else None
                data["timestamp"]=bars[-1]["timestamp"].isoformat() if bars else None
                data["age_minutes"]=age_minutes(data["timestamp"])
                data["freshness_verified"]=market_fresh(data,minutes,clock)
                data["activity_context"]={"status":"NOT_CURRENT","trade_ready":False}
                if data["freshness_verified"]:
                    try:
                        data["activity_context"]=activity_context(history,minutes,calendar,reference)
                    except Exception as exc:
                        # Optional research failure cannot erase base analysis.
                        data["activity_context"]=error(exc)
                        data["activity_context"]["trade_ready"]=False
                data["activity_context"]["freshness_verified"]=(
                    data["freshness_verified"] and data["activity_context"].get("status")=="CONTEXT_ONLY")
                if not data["freshness_verified"]:
                    data["historical_direction"]=data.get("direction","WAIT")
                    data["direction"]="WAIT"
                result[str(minutes)]=data
            except Exception as e:
                result[str(minutes)]=error(e)
        a=result.get("5",{}).get("direction")
        b=result.get("15",{}).get("direction")
        result["consensus"]=a if a==b and a in ("CALL_WATCH","PUT_WATCH") else "WAIT"
        print("MARKET",symbol,result["consensus"],flush=True)
    return results


def refresh_market_directions(results, clock):
    """Fail closed if a previously fresh candle/clock has aged during collection."""
    for symbol in SYMBOLS:
        row=results.get(symbol,{})
        for m in (5,15):
            data=row.get(str(m),{})
            if "timestamp" not in data:
                continue
            data["age_minutes"]=age_minutes(data["timestamp"])
            data["freshness_verified"]=market_fresh(data,m,clock)
            if isinstance(data.get("activity_context"),dict):
                data["activity_context"]["freshness_verified"]=(
                    data["freshness_verified"] and data["activity_context"].get("status")=="CONTEXT_ONLY")
            if not data["freshness_verified"]:
                data.setdefault("historical_direction",data.get("direction","WAIT"))
                data["direction"]="WAIT"
        if row.get("consensus") and not all(
            row.get(str(m),{}).get("freshness_verified") is True for m in (5,15)
        ):
            row["consensus"]="WAIT"


def same_clock_volume(bars,calendar,reference, *, delay_minutes=0, minimum_sessions=5):
    """Require all comparable 5-minute slots; gaps are neither zero nor evidence."""
    cutoff=reference-timedelta(minutes=delay_minutes)
    day=cutoff.astimezone(NY).date()
    bounds=calendar.get(day)
    missing={"status":"INSUFFICIENT_COMPARABLE_VOLUME","ratio":None,"sample_sessions":0}
    if not bounds or cutoff<bounds[0]+timedelta(minutes=5):
        return missing
    step=timedelta(minutes=5)
    slots=int((min(cutoff,bounds[1])-bounds[0])//step)
    by_time={row["timestamp"]:row["volume"] for row in bars}
    def cumulative(pair):
        opening,closing=pair
        if opening+slots*step>closing:
            return None
        values=[by_time.get(opening+i*step) for i in range(slots)]
        return sum(values) if values and all(v is not None for v in values) else None
    current=cumulative(bounds)
    historical=[]
    for d,pair in sorted(calendar.items()):
        if d<day:
            value=cumulative(pair)
            if value is not None and value>0:
                historical.append(value)
    if current is None or len(historical)<minimum_sessions:
        return dict(missing,sample_sessions=len(historical),expected_slots=slots)
    base=median(historical)
    return {"status":"COMPARABLE_COMPLETED_BARS","ratio":current/base,
            "sample_sessions":len(historical),"expected_slots":slots,
            "observed_volume":current,"baseline_median":base,
            "completed_through":(bounds[0]+slots*step).isoformat(),
            "delay_minutes":delay_minutes,"research_only":True,
            # Observed position in a small sample; not a calibrated tail probability.
            "prior_sample_context":{"prior_sessions":len(historical),
                "prior_max_volume":max(historical),
                "prior_sessions_at_or_above_observed":sum(v>=current for v in historical),
                "exceeds_all_prior_sessions":current>max(historical),
                "statistical_significance_verified":False}}


def standard_contract(meta, underlying, contract, reference):
    """Consistent OCC, expiry, strike and single equity deliverable required."""
    if (not isinstance(contract, str) or not OPTION_ID.fullmatch(contract)
            or contract[:-15] != underlying or not isinstance(meta, dict)):
        return False
    try:
        expiry = datetime.strptime(contract[-15:-9], "%y%m%d").date()
    except ValueError:
        return False
    items = meta.get("deliverables")
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        return False
    d = items[0]
    return (meta.get("symbol") == contract and meta.get("underlying_symbol") == underlying
            and meta.get("root_symbol") == underlying and expiry >= reference.astimezone(NY).date()
            and meta.get("expiration_date") == expiry.isoformat()
            and meta.get("type") == ("call" if contract[-9] == "C" else "put")
            and number(meta.get("strike_price")) == int(contract[-8:]) / 1000
            and meta.get("status") == "active" and meta.get("tradable") is True
            and number(meta.get("multiplier")) == 100 and number(meta.get("size")) == 100
            and d.get("type") == "equity" and d.get("symbol") == underlying
            and number(d.get("amount")) == 100 and number(d.get("allocation_percentage")) == 100)


def dated_option_context(client,underlying,contract,calendar,reference):
    """Validate standard OCC identity and dated OI; never call it live flow."""
    blocked={"contract_identity_verified":False,"open_interest_verified":False,
             "open_interest_is_realtime":False,"status":"CONTRACT_METADATA_UNVERIFIED"}
    if not isinstance(contract,str) or not OPTION_ID.fullmatch(contract) or contract[:-15]!=underlying:
        return blocked
    try:
        meta=client.get(BROKER,"/v2/options/contracts/"+contract)
        day=reference.astimezone(NY).date()
        if not standard_contract(meta,underlying,contract,reference):
            return blocked
        context=dict(blocked,contract_identity_verified=True,status="OI_MISSING_OR_STALE")
        oi=number(meta.get("open_interest"))
        stamp=meta.get("open_interest_date")
        # Only prior, provider-confirmed trading dates. Do not infer today's OI.
        prior_sessions=sorted(d for d in calendar if d<day)[-3:]
        if (oi is None or oi<0 or not oi.is_integer() or not isinstance(stamp,str)
                or stamp not in [d.isoformat() for d in prior_sessions]):
            return context
        return dict(context,status="DATED_OPEN_INTEREST_AVAILABLE",open_interest_verified=True,
                    open_interest=int(oi),open_interest_date=stamp,
                    source="ALPACA_CONTRACT_METADATA")
    except Exception:
        return blocked


def delayed_option_activity(client,underlying,contract,calendar,reference):
    bars=completed_bars(client,contract,5,calendar,reference,option=True)
    profile=same_clock_volume(bars,calendar,reference,delay_minutes=15,minimum_sessions=3)
    context=dated_option_context(client,underlying,contract,calendar,reference)
    oi=context.get("open_interest")
    volume=profile.get("observed_volume")
    ratio=volume/oi if oi is not None and oi>0 and volume is not None else None
    return dict(profile,source="ALPACA_HISTORICAL_OPTION_BARS",
                contract=contract,bar_count=len(bars),open_interest_context=context,
                open_interest_verified=context["open_interest_verified"],
                delayed_volume_to_dated_oi=ratio,execution_eligible=False,
                activity_candidate=(context["contract_identity_verified"]
                    and profile["ratio"] is not None and profile["ratio"]>=3))

# =====================================
# 04 - OPTIONS ACTIVITY MONITOR
# =====================================

def quote_activity(current, previous, clock):
    # Indicative quote movement only; never label as executed order flow.
    if not clock_open(clock) or not isinstance(previous,dict):
        return None
    a=age_minutes(current.get("quote_time"))
    b=age_minutes(previous.get("quote_time"))
    if a is None or b is None or not 0<=a<=5 or not 1<=b-a<=30:
        return None
    old=number(previous.get("mid"))
    new=number(current.get("mid"))
    if old is None or new is None or old<=0 or new<=0:
        return None
    current_spread=number(current.get("spread_pct"))
    previous_spread=number(previous.get("spread_pct"))
    if current_spread is None or previous_spread is None:
        return None
    change=100*(new/old-1)
    return {"mid_change_pct":change,"interval_minutes":b-a,
            "quote_alert":change>=25 and 0<=current_spread<=15
                          and 0<=previous_spread<=15,
            "activity_verified":False}

def options(client,clock=None):
    clock=clock or {}
    try:
        prior=json.loads((ROOT/"option_quote_baseline.json").read_text())
    except (OSError,ValueError):
        prior={}
    if not isinstance(prior,dict):
        prior={}
    baseline={}
    calendar=None
    if clock_open(clock):
        try:
            calendar=trading_calendar(client,now())
        except Exception:
            # Quotes can still be observed; volume history is blocked.
            pass

    results={}
    for symbol in SYMBOLS:
        try:
            if not clock_open(clock) and clock.get("is_open") is True:
                clock=session(client)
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

                page=data.get("snapshots")
                if not isinstance(page,dict):
                    raise ValueError("Missing option snapshots")
                if set(page).intersection(snapshots):
                    pagination_reason="DUPLICATE_CONTRACT"
                    break
                snapshots.update(page)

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
            if not clock_open(clock) and clock.get("is_open") is True:
                clock=session(client)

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
                old=prior.get(symbol,{})
                movement=quote_activity(row,old.get(contract) if isinstance(old,dict) else None,clock)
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
                    "INDICATIVE_QUOTES_ONLY_SEPARATE_DELAYED_ACTIVITY_PROBE"
            }

            # Bounded historical volume probe; separate from indicative quotes
            # and independent of the underlying direction. Dated OI is context only.
            candidate=next((r for r in rows if OPTION_ID.fullmatch(r["contract"])
                            and r["spread_pct"]<=15
                            and (age:=age_minutes(r["quote_time"])) is not None
                            and 0<=age<=5),None)
            if calendar is not None and clock_open(clock) and candidate:
                try:
                    results[symbol]["delayed_volume_research"]=delayed_option_activity(
                        client,symbol,candidate["contract"],calendar,now())
                except Exception as e:
                    results[symbol]["delayed_volume_research"]=error(e)
            else:
                results[symbol]["delayed_volume_research"]={"status":"NO_ELIGIBLE_PROBE"}
            print("OPTIONS",symbol,len(snapshots),flush=True)

        except Exception as e:
            results[symbol]=error(e)
            print("OPTIONS",symbol,"BLOCKED",flush=True)

    if clock_open(clock):
        # Preserve unaffected baselines when one chain failed or was incomplete.
        for symbol in SYMBOLS:
            if results.get(symbol,{}).get("pagination_complete") is not True:
                baseline.pop(symbol,None)
        save("option_quote_baseline.json",dict(prior,**baseline))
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
    snapshots={}
    failed=set()
    failures=[]
    def request(batch):
        result=client.get(DATA,"/v2/stocks/snapshots",
                          {"symbols":",".join(batch),"feed":"iex"})
        if not isinstance(result,dict):
            raise ValueError("Invalid snapshot payload")
        return {k:v for k,v in result.items() if k in batch}
    # Missing symbols get one retry. A denied / throttled endpoint stops
    # the whole scan immediately, retaining already validated snapshots.
    stopped = None
    attempted_symbols = set()
    for _ in range(2):
        pending = [symbol for symbol in symbols if symbol not in snapshots]
        for batch in chunks(pending, 100):
            attempted_symbols.update(batch)
            try:
                snapshots.update(request(batch))
                failed.difference_update(batch)
            except Exception as exc:
                failed.update(batch)
                failures.append(error(exc))
                if getattr(exc, "code", None) in (401, 403, 429):
                    stopped = exc.code
                    break
            time.sleep(.35)
        if stopped is not None:
            break
    invalid=0
    under_20=0
    for symbol,s in snapshots.items():
        if not isinstance(s,dict):
            invalid+=1
            continue
        daily=s.get("dailyBar") or {}
        prev=s.get("prevDailyBar") or {}
        trade=s.get("latestTrade") or {}
        if not isinstance(trade,dict):
            invalid+=1
            continue
        price=number(trade.get("p"))
        if price is None or price<=0:
            invalid+=1
            continue
        if not price<20:
            continue
        under_20+=1
        if not isinstance(prev,dict) or not isinstance(daily,dict):
            continue
        previous=number(prev.get("c"))
        volume=number(daily.get("v"))
        old_volume=number(prev.get("v"))
        high=number(prev.get("h"))
        if previous is None or previous<=0:
            continue
        ratio=(volume/old_volume if volume is not None and volume>=0
               and old_volume is not None and old_volume>0 else None)
        momentum=100*(price/previous-1)
        breakout=high is not None and price>high
        # A whole previous day is not a same-time RVOL baseline.
        inputs={"symbol":symbol,"price":price,"relative_volume":0,
                "momentum_pct":momentum,"breakout":breakout}
        result=scan(inputs)
        age=age_minutes(trade.get("t"))
        fresh=clock.get("is_open") is True and age is not None and 0<=age<=5
        result.update(expansion=stock_intelligence(inputs),
                      preliminary_momentum_watch=fresh and momentum>=3 and breakout,
                      volume_baseline_verified=False,previous_day_volume_ratio=ratio,
                      change_pct=momentum,breakout=breakout,trade_time=trade.get("t"),
                      freshness_verified=fresh,watch=False,catalyst_verified=False)
        rows.append(result)
    rows.sort(key=lambda r:(not r["preliminary_momentum_watch"],
                            -r.get("watch_score",0),-r["change_pct"]))
    # Only probe top 10 current preliminary candidates; no new dependency or
    # claim of same-time volume coverage for the full universe.
    attempted=0
    comparable=0
    if stopped is None and clock.get("is_open") is True and rows:
        fresh_clock=session(client)
        if clock_open(fresh_clock):
            try:
                calendar=trading_calendar(client,now())
                for row in rows:
                    if attempted>=10 or not row["preliminary_momentum_watch"]:
                        break
                    age=age_minutes(row["trade_time"])
                    if age is None or not 0<=age<=5:
                        continue
                    attempted+=1
                    try:
                        reference=now()
                        bars=completed_bars(client,row["symbol"],5,calendar,reference)
                        profile=same_clock_volume(bars,calendar,reference)
                        row["same_clock_volume"]=profile
                        # Reuse already fetched and validated underlying bars.
                        try:
                            row["activity_context"]=activity_context(bars,5,calendar,reference)
                        except Exception as exc:
                            row["activity_context"]=dict(error(exc),trade_ready=False)
                        context=row["activity_context"]
                        age=age_minutes(context.get("completed_through"))
                        context["freshness_verified"]=(context.get("status")=="CONTEXT_ONLY"
                            and age is not None and 0<=age<=5)
                        if profile["ratio"] is not None:
                            comparable+=1
                            row["volume_baseline_verified"]=True
                            inputs={"symbol":row["symbol"],"price":row["price"],
                                    "relative_volume":profile["ratio"],
                                    "momentum_pct":row["change_pct"],"breakout":row["breakout"]}
                            scored=scan(inputs)
                            row["watch_score"]=scored["watch_score"]
                            row["reasons"]=scored["reasons"]
                            row["expansion"]=stock_intelligence(inputs)
                    except Exception as e:
                        row["same_clock_volume"]=error(e)
            except Exception as e:
                failures.append(error(e))
    rows.sort(key=lambda r:(not r["preliminary_momentum_watch"],
                            -r.get("watch_score",0),-r["change_pct"]))
    # SEC context is a private, bounded enrichment of fresh preliminary rows.
    reference=now()
    sec_rows=[row for row in rows if row.get("preliminary_momentum_watch") is True
              and (age:=age_minutes(row.get("trade_time"),reference)) is not None and 0<=age<=5]
    sec_context=attach_sec_context(sec_rows,reference.astimezone(NY).date())
    received=len(snapshots)
    scanned=received-invalid
    failed_count=len(failed)
    skipped = len(symbols) - len(attempted_symbols)
    missing=len(symbols)-received-failed_count-skipped
    return {"status":"PRELIMINARY_SCREEN","universe":len(symbols),
            "scanned":scanned,"snapshots_received":received,"invalid_price_symbols":invalid,
            "scan_stopped_http_status":stopped,"unattempted_symbols":skipped,
            "failed_symbols":failed_count,"missing_symbols":missing,
            "coverage_pct":round(100*scanned/len(symbols),2) if symbols else None,
            "failures":failures,"under_20":under_20,"screened_under_20":len(rows),
            "candidates":rows[:100],
            "volume_metric":"SAME_CLOCK_RVOL_WHEN_COMPLETE_ELSE_UNVERIFIED",
            "same_clock_volume_attempted":attempted,"same_clock_volume_available":comparable,
            "sec_context":sec_context,
            "risk_and_catalyst_data_verified":False}

# =====================================
# 07 - SOURCE PROJECT INVENTORY
# =====================================

def registry():
    path=ROOT/"master_v8_registry.json"

    if not path.exists():
        return {"status":"MISSING"}

    try:
        data=json.loads(path.read_text())
        if not isinstance(data,list) or not all(isinstance(row,dict) for row in data):
            raise ValueError("Invalid registry")
    except (OSError,ValueError) as e:
        return error(e)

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

def underlying_option_context(symbol,contract,direction):
    """Attach only current underlying direction, not synchronized flow or payoff."""
    if (not isinstance(contract,str) or not OPTION_ID.fullmatch(contract)
            or contract[:-15]!=symbol):
        return {"status":"UNVERIFIED_CONTRACT_IDENTITY","alignment":"UNKNOWN",
                "causal_link_verified":False,"trade_ready":False}
    side="CALL" if contract[-9]=="C" else "PUT"
    current=direction if direction in ("CALL_WATCH","PUT_WATCH") else None
    return {"status":"CURRENT_UNDERLYING_CONTEXT_NOT_SYNCHRONIZED",
            "contract_side":side,"underlying_direction":current,
            "alignment":("UNKNOWN" if current is None else "ALIGNED"
                         if current==side+"_WATCH" else "OPPOSITE"),
            "causal_link_verified":False,"trade_ready":False}


def central_audit(report):
    """Deterministic research gate; not a trained model or trade signal."""
    market=report.get("markets",{})
    options_data=report.get("options",{})
    stocks=report.get("stocks_under_20",{})
    reference=now()
    clock=report.get("session",{})
    opened=clock_open(clock,reference)
    directions=[]
    quotes=[]
    candidates=[]
    delayed=[]
    activity=[]
    for symbol in SYMBOLS:
        row=market.get(symbol,{})
        direction=None
        if opened and row.get("consensus") in ("CALL_WATCH","PUT_WATCH") and all(
            row.get(str(m),{}).get("freshness_verified") is True
            and row.get(str(m),{}).get("direction")==row["consensus"]
            and market_fresh(row.get(str(m),{}),m,clock,reference) for m in (5,15)
        ):
            direction=row["consensus"]
            directions.append({"symbol":symbol,"direction":direction})
        # An activity watch can exist without directional consensus. It is not an entry signal.
        for m in (5,15):
            frame=row.get(str(m),{})
            context=frame.get("activity_context",{})
            if not (opened and market_fresh(frame,m,clock,reference)
                    and context.get("freshness_verified") is True):
                continue
            anomaly=context.get("anomaly",{})
            regime=context.get("regime",{})
            reasons=[]
            if anomaly.get("status")=="FROZEN_FIT_SCORED" and anomaly.get("above_training_threshold") is True:
                reasons.append("PRIOR_SESSION_ANOMALY_THRESHOLD")
            since=regime.get("bars_since_boundary")
            if regime.get("status")=="OBSERVED_PREFIX_SEGMENTED" and isinstance(since,int) and 1<=since<=6:
                reasons.append("RECENT_BOUNDARY_IN_OBSERVED_PREFIX")
            if reasons:
                activity.append({"symbol":symbol,"minutes":m,"kind":"UNDERLYING_ACTIVITY_CONTEXT",
                                 "completed_through":context.get("completed_through"),
                                 "reasons":reasons,"direction":direction,"trade_ready":False})
        chain=options_data.get(symbol,{})
        if opened and chain.get("status")=="SNAPSHOTS_AVAILABLE":
            for q in chain.get("quotes",[]):
                age=age_minutes(q.get("quote_time"),reference)
                if q.get("quote_alert") is True and age is not None and 0<=age<=5:
                    quotes.append({"symbol":symbol,"contract":q["contract"],
                                   "kind":"INDICATIVE_QUOTE_MOVEMENT","source_timestamp":q["quote_time"],
                                   "underlying_context":underlying_option_context(symbol,q["contract"],direction)})
        volume=chain.get("delayed_volume_research",{})
        elapsed=age_minutes(volume.get("completed_through"),reference)
        # Deliberately delayed research, not a realtime option flow signal.
        if (opened and volume.get("activity_candidate") is True
                and elapsed is not None and 15<=elapsed<=25):
            delayed.append({"symbol":symbol,"contract":volume["contract"],
                            "kind":"DELAYED_COMPARABLE_VOLUME","ratio":volume["ratio"],
                            "completed_through":volume["completed_through"],
                            "dated_oi_verified":volume.get("open_interest_verified") is True,
                            "delayed_volume_to_dated_oi":volume.get("delayed_volume_to_dated_oi"),
                            "prior_sample_context":volume.get("prior_sample_context"),
                            "underlying_context":underlying_option_context(symbol,volume["contract"],direction)})
    if opened:
        for row in stocks.get("candidates",[]):
            age=age_minutes(row.get("trade_time"),reference)
            if row.get("preliminary_momentum_watch") is True and age is not None and 0<=age<=5:
                candidates.append({"symbol":row.get("symbol"),"price":row.get("price"),
                                   "kind":"PRELIMINARY_MOMENTUM","source_timestamp":row["trade_time"],
                                   "volume_baseline_verified":row.get("volume_baseline_verified") is True,
                                   "sec_context_status":row.get("sec_context_status","NOT_FETCHED"),
                                   "dilution_status":row.get("sec_risk",{}).get("dilution","UNKNOWN")})
    return {"status":"RESEARCH_ONLY" if opened else "SESSION_CLOSED_OR_UNVERIFIED",
            "underlying_observations":directions,"underlying_activity_observations":activity,
            "indicative_option_observations":quotes,
            "preliminary_stock_observations":candidates,
            "delayed_option_volume_observations":delayed,
            "stock_coverage_pct":stocks.get("coverage_pct"),
            "incomplete_option_chains":[s for s in SYMBOLS if
                options_data.get(s,{}).get("pagination_complete") is not True],
            "validated_signals":0,"profit_probability":None,"trade_ready":False,
            "learning_status":"OUTCOME_LABELS_REQUIRED"}

OUTCOME_HORIZONS=(5,15,30,60)
OUTCOME_GROUPS=("underlying_observations","preliminary_stock_observations")
OUTCOME_STATUS="OBSERVED_UNDERLYING_MOVE"
OUTCOME_SYMBOL=re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,14}$")


def load_observation_journal():
    try:
        journal=json.loads((ROOT/"observation_journal.json").read_text())
    except FileNotFoundError:
        return []
    if (not isinstance(journal,list) or any(
        not isinstance(row,dict) or not isinstance(row.get("id"),str)
        or not isinstance(row.get("observation"),dict)
        or not isinstance(row.get("outcomes"),dict) for row in journal
    ) or len({row["id"] for row in journal})!=len(journal)):
        raise ValueError("Invalid observation journal; previous file preserved")
    return journal


def pending_outcome_windows(row,calendar,reference):
    """First strictly subsequent full 5m slot; never reuse the signal candle."""
    if row.get("group") not in OUTCOME_GROUPS:
        return {},{}
    seen=timestamp(row.get("observed_at"))
    if seen is None or seen>reference:
        return {},{}
    session_day=seen.astimezone(NY).date()
    bounds=calendar.get(session_day)
    remaining=[m for m in OUTCOME_HORIZONS if row["outcomes"].get(str(m)) is None]
    if session_day<reference.astimezone(NY).date()-timedelta(days=14):
        return {},{m:"HISTORY_WINDOW_EXPIRED" for m in remaining}
    if not bounds:
        # Missing calendar evidence inside the retrieval window stays unknown.
        return {},{}
    opening,closing=bounds
    if not opening<=seen<closing:
        return {},{m:"OUTSIDE_REGULAR_SESSION" for m in remaining}
    step=timedelta(minutes=5)
    start=opening+((seen-opening)//step+1)*step
    ready={}
    terminal={}
    for horizon in remaining:
        end=start+timedelta(minutes=horizon)
        if end>closing:
            terminal[horizon]="SESSION_END_BEFORE_HORIZON"
        elif end<=reference:
            ready[horizon]=(start,end)
    return ready,terminal


def evaluate_observation_window(row,bars,start,end):
    """Gross underlying price movement only; neither fill nor option P&L."""
    step=timedelta(minutes=5)
    n=(end-start)//step
    if n not in (1,3,6,12):
        raise ValueError("Invalid observation horizon")
    slots=[bars.get(start+i*step) for i in range(n)]
    if any(slot is None for slot in slots):
        return None
    entry=number(slots[0].get("open"))
    exit_price=number(slots[-1].get("close"))
    if entry is None or exit_price is None or min(entry,exit_price)<=0:
        return None
    if row["group"]=="underlying_observations":
        direction=row["observation"].get("direction")
        if direction not in ("CALL_WATCH","PUT_WATCH"):
            return None
        sign=1 if direction=="CALL_WATCH" else -1
    elif row["group"]=="preliminary_stock_observations":
        sign=1
    else:
        return None
    move=100*(exit_price/entry-1)
    if not math.isfinite(move):
        return None
    return {"status":OUTCOME_STATUS,"start":start.isoformat(),"end":end.isoformat(),
            "entry_bar_open":entry,"exit_bar_close":exit_price,
            "underlying_move_pct":move,"directional_move_pct":sign*move,
            "source":"ALPACA_IEX_PARTIAL_EXCHANGE","completed_bars":n,
            "execution_eligible":False,"is_trade_return":False}


def verified_outcome_count(journal):
    return sum(isinstance(value,dict) and value.get("status")==OUTCOME_STATUS
               for row in journal for value in row["outcomes"].values())


def backfill_observations(client):
    """Bounded private outcome collection. Option observations stay unlabelled."""
    journal=load_observation_journal()
    reference=now()
    pending=[]
    for row in journal:
        if row.get("group") not in OUTCOME_GROUPS:
            continue
        if not any(row["outcomes"].get(str(m)) is None for m in OUTCOME_HORIZONS):
            continue
        seen=timestamp(row.get("observed_at"))
        symbol=row["observation"].get("symbol")
        if not seen or seen+timedelta(minutes=5)>reference:
            continue
        if not isinstance(symbol,str) or not OUTCOME_SYMBOL.fullmatch(symbol):
            continue
        if row["group"]=="underlying_observations" and row["observation"].get("direction") not in ("CALL_WATCH","PUT_WATCH"):
            continue
        last=timestamp(row.get("outcome_last_attempt"))
        if last and reference-last<timedelta(minutes=15):
            continue
        pending.append((last or datetime.min.replace(tzinfo=timezone.utc),seen,symbol,row))
    result={"status":"NO_MATURE_PENDING_OBSERVATIONS","newly_verified":0,
            "outcomes_verified":verified_outcome_count(journal),"symbols_probed":0,
            "provider_failures":0,"unavailable_windows":0,"missing_windows":0,
            "options_outcome_policy":"NO_CONTRACT_RETURN_INFERRED",
            "training_enabled":False,"trade_ready":False}
    if not pending:
        return result
    calendar=trading_calendar(client,reference)
    pending.sort(key=lambda x:(x[0],x[1],x[2]))
    by_symbol={}
    changed=False
    for _,_,symbol,row in pending:
        ready,terminal=pending_outcome_windows(row,calendar,reference)
        for m,reason in terminal.items():
            row["outcomes"][str(m)]={"status":reason,"execution_eligible":False}
            result["unavailable_windows"]+=1
            changed=True
        if not ready:
            if terminal and all(row["outcomes"].get(str(m)) is not None for m in OUTCOME_HORIZONS):
                row["status"]="OUTCOME_REVIEW_COMPLETE"
            continue
        if symbol not in by_symbol and len(by_symbol)>=8:
            continue
        queue=by_symbol.setdefault(symbol,[])
        if len(queue)<100:
            queue.append((row,ready))
    for symbol,queue in by_symbol.items():
        result["symbols_probed"]+=1
        try:
            bars={b["timestamp"]:b for b in completed_bars(client,symbol,5,calendar,reference)}
        except Exception:
            bars={}
            result["provider_failures"]+=1
        for row,ready in queue:
            row["outcome_last_attempt"]=reference.isoformat()
            changed=True
            for m,(start,end) in ready.items():
                value=evaluate_observation_window(row,bars,start,end)
                if value is None:
                    result["missing_windows"]+=1
                    continue
                row["outcomes"][str(m)]=value
                result["newly_verified"]+=1
            if all(row["outcomes"].get(str(m)) is not None for m in OUTCOME_HORIZONS):
                row["status"]="OUTCOME_REVIEW_COMPLETE"
    if changed:
        save("observation_journal.json",journal)
    result["outcomes_verified"]=verified_outcome_count(journal)
    result["status"]="PRIVATE_OBSERVATION_AUDIT" if changed else "NO_MATURE_PENDING_OBSERVATIONS"
    return result


def record_observations(report):
    # Private bounded research journal. Outcomes are not inferred.
    journal=load_observation_journal()
    audit=report["central_audit"]
    seen={r["id"] for r in journal}
    added=0
    for group in ("underlying_observations","indicative_option_observations","preliminary_stock_observations","delayed_option_volume_observations"):
        for row in audit.get(group,[]):
            symbol=row.get("symbol")
            market=report.get("markets",{}).get(symbol,{}).get("5",{})
            stamp=(market.get("timestamp") if group=="underlying_observations"
                   else row.get("completed_through") or row.get("source_timestamp") or report["timestamp"])
            ident="|".join(str(x) for x in (group,symbol,row.get("contract"),row.get("direction"),stamp))
            if ident in seen:
                continue
            journal.append({"id":ident,"group":group,"observed_at":report["timestamp"],
                            "observation":row,"reference_price":market.get("price") if group=="underlying_observations" else row.get("price"),
                            "outcomes":{str(m):None for m in OUTCOME_HORIZONS},
                            "outcome_policy":("UNDERLYING_NEXT_FULL_BAR" if group in OUTCOME_GROUPS
                                              else "NO_CONTRACT_RETURN_INFERRED"),
                            "status":("AWAITING_VERIFIED_OUTCOMES" if group in OUTCOME_GROUPS
                                      else "CONTRACT_OUTCOME_UNVERIFIED")})
            seen.add(ident)
            added+=1
    retained=journal[-10000:]
    save("observation_journal.json",retained)
    return {"added":added,"retained":len(retained),"outcomes_verified":verified_outcome_count(retained),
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
    if report["session"].get("http_status") in (401,403):
        report["status"]="AUTHENTICATION_FAILED"
        report["cycle_finished_at"]=now().isoformat()
        save("master_failed_auth.json",report)
        raise ProviderDenied("Alpaca authentication failed; check paper credentials")

    if report["session"].get("status")!="VERIFIED":
        report.update(status="BLOCKED",cycle_finished_at=now().isoformat())
        save("master_failed_cycle.json",report)
        raise CycleUnavailable("No verified provider clock")

    tasks=[
        ("news",lambda:news_research(client)),
        ("options",lambda:options(client,session(client))),
        ("stocks_under_20",lambda:cheap_stocks(client,session(client))),
        # Backfill only previously observed rows before the time-sensitive engine.
        ("outcome_audit",lambda:backfill_observations(client)),
        # Run the time-sensitive direction engine last.
        ("markets",lambda:markets(client,session(client)))
    ]
    for name,task in tasks:
        try:
            report[name]=task()
        except Exception as e:
            report[name]=error(e)
        save("master_in_progress.json",report)

    report["session_at_start"]=report["session"]
    report["session"]=session(client)
    report["timestamp"]=now().isoformat()
    refresh_market_directions(report.get("markets",{}),report["session"])
    for row in report.get("stocks_under_20",{}).get("candidates",[]):
        age=age_minutes(row.get("trade_time"))
        row["freshness_verified"]=clock_open(report["session"]) and age is not None and 0<=age<=5
        row["preliminary_momentum_watch"]=(
            row.get("preliminary_momentum_watch") is True and row["freshness_verified"])
        context=row.get("activity_context")
        if isinstance(context,dict):
            current_age=age_minutes(context.get("completed_through"))
            context["freshness_verified"]=(row["freshness_verified"] and context.get("status")=="CONTEXT_ONLY"
                                            and current_age is not None and 0<=current_age<=5)
    stamp=now().strftime("%Y%m%d_%H%M%S_%f")
    report["central_audit"]=central_audit(report)
    try:
        report["observation_journal"]=record_observations(report)
        if report["observation_journal"]["outcomes_verified"]>0:
            report["central_audit"]["learning_status"]="PRIVATE_MOVEMENT_OUTCOMES_AVAILABLE_NOT_TRAINED"
    except Exception as e:
        report["observation_journal"]=error(e)
    report["expansion_integration"]={"market":"CONNECTED","stocks":"CONNECTED_PARTIAL","options":"BOUNDED_DELAYED_VOLUME_AND_DATED_OI_CONTEXT","roadmap":roadmap(),"live_validation":False}
    report["cycle_finished_at"]=now().isoformat()
    usable=(any(report.get("markets",{}).get(s,{}).get(str(m),{}).get("status")=="RESEARCH"
                for s in SYMBOLS for m in (5,15))
            or any(report.get("options",{}).get(s,{}).get("valid_quotes",0)>0 for s in SYMBOLS)
            or report.get("stocks_under_20",{}).get("scanned",0)>0)
    report["status"]="RESEARCH_REPORT" if usable and report["session"].get("status")=="VERIFIED" else "BLOCKED"
    report["market_research_paths"]=sum(
        report.get("markets",{}).get(s,{}).get(str(m),{}).get("status")=="RESEARCH"
        for s in SYMBOLS for m in (5,15))
    save("master_"+stamp+".json",report)
    if report["status"]=="RESEARCH_REPORT":
        save("master_latest.json",report)
    else:
        save("master_failed_cycle.json",report)
        raise CycleUnavailable("No usable verified-session report; previous latest preserved")

    print("\n=== MASTER REPORT ===")
    print("SESSION:",report["session"])
    print("PROJECTS:",report["projects"])
    print("MARKET ASSETS:",len(
        report.get("markets",{})
    ))
    print("SYMBOLS WITH INDICATIVE QUOTES:",sum(
        report.get("options",{}).get(symbol,{}).get("valid_quotes",0)>0
        for symbol in SYMBOLS
    ))

    stocks=report.get("stocks_under_20",{})

    print("STOCK UNIVERSE:",stocks.get("universe"))
    print("STOCKS SCANNED:",stocks.get("scanned"))
    print("STOCKS UNDER 20:",stocks.get("under_20"))
    print("FAILED SYMBOLS:",stocks.get("failed_symbols"))
    print("REPORT:",ROOT/"master_latest.json")
    print("AUTO TRADE: FALSE")
    print("PUBLICATION: DISABLED")
    return report

# =====================================
# 09 - MASTER TESTS
# =====================================

class Tests(unittest.TestCase):

    def test_snapshot_denial_preserves_partial_coverage(self):
        from unittest.mock import Mock, patch
        from urllib.error import HTTPError
        for code in (401, 403, 429):
            client = Mock()
            stocks = [{"symbol": f"S{i:03}", "tradable": True, "exchange": "NYSE"}
                      for i in range(235)]
            client.get.side_effect = [stocks, {"S000": {"latestTrade": {"p": 11}}},
                                      HTTPError(DATA, code, "denied", {}, None)]
            with patch.object(time, "sleep"):
                report = cheap_stocks(client, {"is_open": False})
            self.assertEqual(client.get.call_count, 3)
            self.assertEqual(report["scan_stopped_http_status"], code)
            self.assertEqual(report["scanned"], 1)
            self.assertEqual(report["under_20"], 1)
            self.assertEqual(report["failed_symbols"], 100)
            self.assertEqual(report["missing_symbols"], 99)
            self.assertEqual(report["unattempted_symbols"], 35)

    def test_rate_limit_by_host(self):
        from unittest.mock import patch
        from urllib.error import HTTPError
        client = Client("dummy", "dummy")
        with patch(__name__ + ".build_opener") as opener, patch.object(time, "monotonic") as timer:
            timer.return_value = 10
            send = opener.return_value.open
            send.side_effect = HTTPError(DATA, 429, "slow", {"Retry-After":"120"}, None)
            with self.assertRaises(HTTPError):
                client.get(DATA, "/v2/stocks/snapshots")
            timer.return_value = 129
            with self.assertRaises(RateLimited):
                client.get(DATA, "/v2/stocks/bars")
            self.assertEqual(send.call_count, 1)
            send.side_effect = HTTPError(BROKER, 403, "denied", {}, None)
            with self.assertRaises(HTTPError):
                client.get(BROKER, "/v2/clock")
            timer.return_value = 130
            with self.assertRaises(HTTPError):
                client.get(DATA, "/v2/stocks/bars")
            self.assertEqual(send.call_count, 3)
        self.assertEqual(retry_delay({"Retry-After":"invalid"}), 60)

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

class CycleUnavailable(RuntimeError):
    """A completed but unusable scan, safe to try again later."""


class ProviderDenied(PermissionError):
    """Only a rejected provider clock can switch the running supervisor."""


def history_enabled():
    return (os.getenv("MASSIVE_NONDISPLAY_LICENSE_CONFIRMED") == "true"
            and bool(os.getenv("MASSIVE_API_KEY", "").strip())
            and bool(os.getenv("MASSIVE_INTRADAY_AUTHORIZED_TICKERS", "").strip()))


def history_check():
    from options_radar.optional_massive_research import private_history
    result = private_history(os.environ)
    routes = result["routes"]
    # No market data, derived levels or provider response bodies in health.
    return {"routes": routes, "blocked": result.get("blocked"),
            "completed_paths": sum(v == "HISTORICAL_ANALYSIS_ONLY" for v in routes.values())}


def history_only(reason, loop):
    """Keep the single supervisor lock. Restart after replacing primary credentials."""
    while True:
        started = now().isoformat()
        try:
            audit = history_check()
        except (ImportError, RuntimeError, ValueError, OSError, KeyError, TypeError):
            audit = {"blocked": "HISTORY_CHECK_FAILED", "routes": {}, "completed_paths": 0}
        stop = audit["blocked"] or "AUTH_REJECTED" in audit["routes"].values()
        delay = 21600 if loop and not stop else None
        save("master_health.json", dict(started_at=started, finished_at=now().isoformat(),
             status="HISTORY_ONLY" if audit["completed_paths"] else "UNAVAILABLE",
             primary=reason, live=False, trade_ready=False, history=audit,
             next_check_seconds=delay, primary_restart_required=True))
        if delay is None:
            raise ProviderDenied("Primary unavailable")
        time.sleep(delay)


def supervise(client, loop):
    failures=0
    while True:
        started=now().isoformat()
        state={"started_at":started,"status":"RUNNING","trade_ready":False}
        save("master_health.json",state)
        try:
            report=cycle(client)
        except ProviderDenied:
            if history_enabled():
                return history_only("ACCESS_DENIED", loop)
            save("master_health.json",dict(state,status="ACCESS_DENIED",finished_at=now().isoformat()))
            raise
        except PermissionError:
            save("master_health.json",dict(state,status="ACCESS_DENIED",finished_at=now().isoformat()))
            raise
        except (CycleUnavailable,ConnectionError,TimeoutError) as exc:
            failures+=1
            delay=min(900,60*2**min(failures-1,4))
            save("master_health.json",dict(state,status="UNAVAILABLE",finished_at=now().isoformat(),
                failure_type=type(exc).__name__,failures=failures,retry_seconds=delay if loop else None))
            if not loop:
                raise
        else:
            failures=0
            delay=300 if clock_open(report["session"]) else 900
            save("master_health.json",dict(state,status=report["status"],
                finished_at=report["cycle_finished_at"],market_paths=report["market_research_paths"],
                next_check_seconds=delay if loop else None))
            if not loop:
                return
        time.sleep(delay)


def credentials():
    key=os.getenv("ALPACA_API_KEY","").strip()
    secret=os.getenv("ALPACA_SECRET_KEY","").strip()
    if not key and not secret and sys.stdin.isatty():
        key=getpass.getpass("Alpaca API key: ").strip()
        secret=getpass.getpass("Alpaca secret: ").strip()
    if not key or not secret:
        raise PermissionError("Missing Alpaca credentials")
    return key,secret


def source_checks(client):
    """Independent, read-only transport checks. Never expose payloads or provider messages."""
    def check(call):
        try:
            return call()
        except Exception as exc:
            code = getattr(exc, "code", None)
            if code in (401, 403, 429):
                return {401: "AUTH_REJECTED", 403: "ACCESS_DENIED", 429: "RATE_LIMITED"}[code]
            if isinstance(exc, OSError):
                return "TRANSPORT_ERROR"
            return "INVALID_RESPONSE"

    reference = now()
    result = {"trade_ready": False, "scope": "PRIVATE_ACCESS_ONLY"}
    calendar = {}

    def calendar_check():
        calendar.update(trading_calendar(client, reference))
        return "VERIFIED"

    result["calendar"] = check(calendar_check)
    for symbol in ("SPY", "QQQ"):
        for minutes in (5, 15):
            def bars_check():
                if not calendar:
                    return "CALENDAR_UNAVAILABLE"
                bars = completed_bars(client, symbol, minutes, calendar, reference)
                if not bars:
                    return "EMPTY"
                expected = max((end for _, end in calendar.values() if end <= reference), default=None)
                if not expected or bars[-1]["timestamp"] + timedelta(minutes=minutes) < expected:
                    return "HISTORY_BEHIND"
                return "HISTORY_ANALYZED" if analyze(bars[-100:])["status"] == "RESEARCH" else "INSUFFICIENT"

            result[f"{symbol}_{minutes}m"] = check(bars_check)

        def indicative_check():
            payload = client.get(DATA, "/v1beta1/options/snapshots/"+symbol,
                                 {"feed": "indicative", "limit": 10})
            rows = payload.get("snapshots")
            if not isinstance(rows, dict):
                return "INVALID_RESPONSE"
            for contract, row in rows.items():
                if not OPTION_ID.fullmatch(contract) or contract[:-15] != symbol:
                    return "IDENTITY_MISMATCH"
                quote = row.get("latestQuote") or {}
                bid, ask = number(quote.get("bp")), number(quote.get("ap"))
                age = age_minutes(quote.get("t"))
                if bid and ask and 0 < bid < ask and age is not None and age >= 0:
                    return "INDICATIVE_SAMPLE_ONLY"
            return "NO_VALID_SAMPLE"

        result[symbol+"_options"] = check(indicative_check)
    return result


def check_access():
    if os.getenv("ALPACA_INTERNAL_DATA_USE_AUTHORIZED") != "true":
        return {"blocked": "INTERNAL_USE_NOT_CONFIRMED"}
    if "alpaca" not in os.getenv("DATA_TERMS_CONFIRMED", "").split(","):
        return {"blocked": "TERMS_NOT_CONFIRMED"}
    key = os.getenv("ALPACA_API_KEY", "").strip()
    secret = os.getenv("ALPACA_SECRET_KEY", "").strip()
    if not key or not secret:
        return {"blocked": "CREDENTIALS_MISSING"}
    return source_checks(Client(key, secret))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--test",action="store_true")
    parser.add_argument("--loop",action="store_true")
    parser.add_argument("--check-sources", action="store_true")
    parser.add_argument("--alternative-history", action="store_true")
    args=parser.parse_args()
    if args.alternative_history:
        if args.test or args.loop or args.check_sources:
            parser.error("--alternative-history must run alone")
        from options_radar.optional_massive_research import private_history
        report = private_history(os.environ)
        report.pop("analysis", None)  # Never serialize or publish private analysis.
        print(json.dumps(report, sort_keys=True))
        return 0
    if args.check_sources:
        if args.test or args.loop:
            parser.error("--check-sources must run alone")
        print(json.dumps(check_access(), sort_keys=True))
        return 0

    if args.test:
        result=unittest.TextTestRunner(
            verbosity=2
        ).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(
                Tests
            )
        )
        return 0 if result.wasSuccessful() else 1

    client = None
    try:
        if os.getenv("ALPACA_INTERNAL_DATA_USE_AUTHORIZED") != "true":
            raise PermissionError("Authorization required")
        if "alpaca" not in os.getenv("DATA_TERMS_CONFIRMED", "").split(","):
            raise PermissionError("Data terms required")
        key, secret = credentials()
        client = Client(key, secret)
    except PermissionError:
        if not args.loop or not history_enabled():
            raise

    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    ROOT.chmod(0o700)
    fd=os.open(ROOT/"master_cycle.lock",os.O_CREAT|os.O_RDWR,0o600)
    with os.fdopen(fd,"w") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Master cycle already running") from None
        if client is None:
            return history_only("PRIMARY_NOT_CONFIGURED", args.loop)
        supervise(client,args.loop)

    return 0

if __name__=="__main__":
    try:
        raise SystemExit(main())
    except PermissionError:
        print("Access denied. Check data terms, credentials and storage permissions.",file=sys.stderr)
        raise SystemExit(77) from None
