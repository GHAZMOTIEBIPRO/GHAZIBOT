import os
import json
import math
import sqlite3
import statistics as st
import urllib.request
import urllib.parse
import subprocess
import tempfile
import time
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parent
DB = ROOT / "signals.db"
OUT = ROOT / "latest.json"

SYMBOLS = """
SPY QQQ IWM DIA NVDA TSLA AMD MU
MSFT AAPL META AMZN GOOG GOOGL
AVGO PLTR ARM SMCI INTC TSM
ORCL CRM NFLX COIN MSTR HOOD
SOFI RBLX UBER RKLB ASTS
IONQ RGTI QBTS ACHR JOBY
CRWD PANW NET DDOG SNOW
XLF XLK XLE XLI XLY XLP
XLV XLU XLB XLRE XLC
""".split()

def env(*names):
    return next(
        (os.environ[n] for n in names
         if os.environ.get(n)), ""
    )

def now():
    return datetime.now(timezone.utc)

def request(url, headers=None, payload=None):
    data = (
        json.dumps(payload).encode()
        if payload is not None else None
    )
    req = urllib.request.Request(
        url, data=data,
        headers=headers or {}
    )
    with urllib.request.urlopen(
        req, timeout=35
    ) as response:
        return json.load(response)

def fetch_bars(symbols):
    key = env(
        "APCA_API_KEY_ID", "ALPACA_API_KEY"
    )
    secret = env(
        "APCA_API_SECRET_KEY",
        "ALPACA_SECRET_KEY"
    )

    if not key or not secret:
        raise RuntimeError(
            "ALPACA_ENV_MISSING"
        )

    headers = {
        "APCA-API-KEY-ID": key,
        "APCA-API-SECRET-KEY": secret
    }

    end = now() - timedelta(minutes=20)
    start = end - timedelta(days=450)

    params = {
        "symbols": ",".join(symbols),
        "timeframe": "1Day",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "feed": "iex",
        "adjustment": "all",
        "limit": 10000
    }

    result = {}
    pages = 0

    while True:
        url = (
            "https://data.alpaca.markets/v2/"
            "stocks/bars?"
            + urllib.parse.urlencode(params)
        )

        response = request(url, headers)

        for symbol, bars in response.get(
            "bars", {}
        ).items():
            result.setdefault(
                symbol, []
            ).extend(bars)

        pages += 1
        token = response.get("next_page_token")

        if not token:
            break

        if pages >= 20:
            raise RuntimeError(
                "PAGINATION_INCOMPLETE"
            )

        params["page_token"] = token
        time.sleep(0.4)

    return result

def clamp(x):
    return max(0.0, min(1.0, x))

def returns(c, n):
    return c[-1] / c[-1-n] - 1

def clean(bars):
    valid = {}

    for b in bars:
        try:
            o,h,l,c,v = [
                float(b[k])
                for k in ("o","h","l","c","v")
            ]

            if not all(
                math.isfinite(x)
                for x in (o,h,l,c,v)
            ):
                continue

            if min(o,h,l,c) <= 0 or v < 0:
                continue

            if h < max(o,c,l):
                continue

            if l > min(o,c,h):
                continue

            valid[b["t"]] = {
                "t": b["t"], "o": o,
                "h": h, "l": l,
                "c": c, "v": v
            }

        except (KeyError, ValueError, TypeError):
            continue

    return [
        valid[t] for t in sorted(valid)
    ]

def analyse(symbol, bars, market):
    bars = clean(bars)

    if len(bars) < 100:
        return None

    last = datetime.fromisoformat(
        bars[-1]["t"].replace("Z","+00:00")
    )

    if (now()-last).total_seconds() > 7*86400:
        return None

    c = [b["c"] for b in bars]
    h = [b["h"] for b in bars]
    l = [b["l"] for b in bars]
    v = [b["v"] for b in bars]

    price = c[-1]

    avg_volume = st.mean(v[-21:-1])
    if avg_volume <= 0:
        return None

    dollar_volume = st.mean(
        [a*b for a,b in zip(
            c[-21:-1],v[-21:-1]
        )]
    )

    if price < 1 or dollar_volume < 500000:
        return None

    logret = [
        math.log(c[i]/c[i-1])
        for i in range(1,len(c))
    ]

    vol10 = st.pstdev(logret[-10:])
    vol60 = st.pstdev(logret[-60:])

    compression = (
        vol10 / max(vol60,1e-9)
    )

    rvol = v[-1]/avg_volume

    resistance = max(h[-21:-1])
    support = min(l[-21:-1])

    ma20 = st.mean(c[-20:])
    ma50 = st.mean(c[-50:])

    daily = returns(c,1)
    weekly = returns(c,5)
    monthly = returns(c,21)

    market_map = {
        b["t"]:b["c"]
        for b in market
    }

    if (
        bars[-1]["t"] not in market_map
        or bars[-22]["t"] not in market_map
    ):
        return None

    market_return = (
        market_map[bars[-1]["t"]]
        / market_map[bars[-22]["t"]] - 1
    )

    rs = monthly-market_return

    atr = st.mean([
        max(
            h[i]-l[i],
            abs(h[i]-c[i-1]),
            abs(l[i]-c[i-1])
        )
        for i in range(len(c)-14,len(c))
    ])

    up = price >= ma20 >= ma50
    down = price <= ma20 <= ma50

    direction = (
        "UP" if up else
        "DOWN" if down else "NEUTRAL"
    )

    level = (
        support if down else resistance
    )

    distance = abs(price-level)/price

    factors = {
        "compression": 20*clamp(
            (1-compression)/0.65
        ),
        "relative_volume": 20*clamp(
            (rvol-0.8)/2.2
        ),
        "relative_strength": 20*clamp(
            (rs if up else -rs)/0.15
        ) if up or down else 0,
        "trend": 15 if up or down else 0,
        "level_proximity": 15*clamp(
            1-distance/0.08
        ),
        "momentum": 10*clamp(
            abs(weekly)/0.10
        )
    }

    score = round(sum(factors.values()),2)

    confirmed = (
        (up and price > resistance)
        or (down and price < support)
    ) and rvol >= 1.5

    stage = (
        "CONFIRMED_PATTERN"
        if confirmed and score >= 65
        else "EARLY_WATCH"
        if score >= 65 and direction != "NEUTRAL"
        else "MONITOR"
    )

    return {
        "symbol": symbol,
        "price": round(price,4),
        "score": score,
        "direction": direction,
        "stage": stage,
        "daily_pct": round(daily*100,2),
        "weekly_pct": round(weekly*100,2),
        "monthly_pct": round(monthly*100,2),
        "relative_strength": round(rs*100,2),
        "relative_volume": round(rvol,2),
        "compression": round(compression,3),
        "resistance": round(resistance,4),
        "support": round(support,4),
        "atr": round(atr,4),
        "factors": factors,
        "data_timestamp": bars[-1]["t"]
    }

def save_report(report):
    with tempfile.NamedTemporaryFile(
        mode="w",dir=ROOT,delete=False
    ) as f:
        json.dump(
            report,f,ensure_ascii=False,indent=2
        )
        temp = f.name

    os.replace(temp,OUT)

def telegram(message):
    token = env(
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_TOKEN",
        "BOT_TOKEN","TG_TOKEN"
    )
    chat = env(
        "TELEGRAM_CHAT_ID",
        "CHAT_ID","TG_CHAT_ID","TELEGRAM_OWNER_CHAT_ID"
    )

    if not token or not chat:
        return "NOT_CONFIGURED"

    try:
        result = request(
            "https://api.telegram.org/bot"
            +token+"/sendMessage",
            {"Content-Type":"application/json"},
            {
                "chat_id":chat,
                "text":message,
                "disable_web_page_preview":True
            }
        )
        return (
            "SENT" if result.get("ok")
            else "FAILED"
        )
    except Exception:
        return "FAILED"

def message(rows):
    lines = [
        "GHAZI EXPLOSION DNA Ω",
        "رادار الفرص الأمريكية",
        "US Market Opportunity Radar",
        "درجة فنية وليست احتمال نجاح",
        "Technical score, not probability",
        ""
    ]

    labels = {
        "UP":"صاعد / Bullish",
        "DOWN":"هابط / Bearish",
        "NEUTRAL":"محايد / Neutral"
    }

    for r in rows[:5]:
        lines.extend([
            f'{r["symbol"]} | ${r["price"]}',
            f'التقييم / Score: {r["score"]}/100',
            labels[r["direction"]],
            f'المرحلة / Stage: {r["stage"]}',
            f'الحجم النسبي / RVOL: {r["relative_volume"]}',
            f'المقاومة / Resistance: {r["resistance"]}',
            f'الدعم / Support: {r["support"]}',
            f'يومي / Daily: {r["daily_pct"]}%',
            f'أسبوعي / Weekly: {r["weekly_pct"]}%',
            f'شهري / Monthly: {r["monthly_pct"]}%',
            f'Data: {r["data_timestamp"]}',
            ""
        ])

    return "\n".join(lines)

def main():
    print("GHAZI EXPLOSION DNA OMEGA")
    print("WATCHLIST:",len(SYMBOLS))

    try:
        data = fetch_bars(SYMBOLS)
    except Exception as exc:
        print("DATA ERROR:",type(exc).__name__)
        print("CHECK ALPACA CONFIGURATION")
        return

    market = clean(data.get("SPY",[]))

    if len(market) < 100:
        print("MARKET BENCHMARK MISSING")
        return

    results = []

    for symbol in SYMBOLS:
        result = analyse(
            symbol,data.get(symbol,[]),market
        )
        if result:
            results.append(result)

    results.sort(
        key=lambda r:r["score"],reverse=True
    )

    opportunities = [
        r for r in results
        if r["stage"] != "MONITOR"
    ]

    con = sqlite3.connect(DB)

    con.execute("""
        CREATE TABLE IF NOT EXISTS signals (
            symbol TEXT,
            stamp TEXT,
            stage TEXT,
            payload TEXT,
            notified INTEGER DEFAULT 0,
            PRIMARY KEY(symbol,stamp,stage)
        )
    """)

    fresh = []

    for r in opportunities:
        key = (
            r["symbol"],
            r["data_timestamp"],
            r["stage"]
        )

        con.execute("""
            INSERT OR IGNORE INTO signals
            (symbol,stamp,stage,payload)
            VALUES (?,?,?,?)
        """,(*key,json.dumps(r)))

        sent = con.execute("""
            SELECT notified FROM signals
            WHERE symbol=? AND stamp=? AND stage=?
        """,key).fetchone()

        if sent and not sent[0]:
            fresh.append(r)

    con.commit()

    report = {
        "version":"1.0",
        "timestamp":now().isoformat(),
        "source":"ALPACA_IEX",
        "timeframe":"1Day",
        "universe":len(SYMBOLS),
        "analysed":len(results),
        "opportunities":len(opportunities),
        "signals":opportunities,
        "rankings":results,
        "calibrated":False
    }

    save_report(report)

    if fresh:
        batch = fresh[:5]
        status = telegram(message(batch))

        if status == "SENT":
            for r in batch:
                con.execute("""
                    UPDATE signals SET notified=1
                    WHERE symbol=? AND stamp=? AND stage=?
                """,(
                    r["symbol"],
                    r["data_timestamp"],
                    r["stage"]
                ))
            con.commit()
    else:
        status = "NO_NEW_SIGNALS"

    con.close()

    print("\n=== TOP OPPORTUNITIES ===")
    for r in results[:10]:
        print(
            r["symbol"],
            r["score"],
            r["direction"],
            r["stage"]
        )

    print("ANALYSED:",len(results))
    print("OPPORTUNITIES:",len(opportunities))
    print("TELEGRAM:",status)
    print("REPORT:",OUT)
    print("EXPLOSION SCAN COMPLETE")

if __name__ == "__main__":
    main()
