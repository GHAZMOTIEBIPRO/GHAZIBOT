"""Independent owner-only connectivity checks. Only fixed operational statuses leave memory."""

import json
import math
import os
import re
from datetime import datetime, timedelta, timezone

import exchange_calendars as xc
import requests

from options_radar.bar_providers import AlpacaBars
from options_radar.core_options_strategy import number, stamp
from options_radar.desk_quotes import batch
from options_radar.output_policy import decide
from scripts.run_focus_options_private import NY, TRADING, _request_page, standard_contract

BENCHMARKS = ("SPY", "QQQ")


def history(rows, calendar, now):
    last = calendar.date_to_session(now.astimezone(NY).date(), direction="previous")
    if calendar.session_close(last).to_pydatetime() > now - timedelta(minutes=20):
        last = calendar.previous_session(last)
    days = [r["t"].astimezone(NY).date() for r in rows]
    if days and days[-1] > last.date():
        days, rows = days[:-1], rows[:-1]
    if len(days) < 200 or not all(math.isfinite(r["c"]) and r["c"] > 0 for r in rows[-200:]):
        return "SHORT_OR_INVALID"
    expected = [
        d.date() for d in calendar.sessions_in_range(last - timedelta(days=400), last)[-200:]
    ]
    return "COMPLETE_200" if days[-200:] == expected else "GAPS_OR_OLD"


def quality(q, now, opened):
    if not isinstance(q, dict):
        return "NO_QUOTE"
    time = stamp(q.get("t"))
    if not time or time > now:
        return "BAD_TIME"
    bid, ask = (number(q.get(k)) if type(q.get(k)) in (int, float) else None for k in ("bp", "ap"))
    if not bid or not ask or not 0 < bid <= ask:
        return "BAD_BOOK"
    if not opened:
        return "CLOSED_OBSERVATION"
    if (now - time).total_seconds() > 60:
        return "STALE"
    return "WIDE" if (ask - bid) / ask > 0.12 else "RECENT_TWO_SIDED"


def verified_listing(row, symbol, expiry, now):
    code = row.get("symbol")
    if symbol != "SPX":
        return standard_contract(row, symbol, code, now)
    if not isinstance(code, str) or not re.fullmatch(r"SPXW[0-9]{6}[CP][0-9]{8}", code):
        return False
    items = row.get("deliverables")
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        return False
    item = items[0]
    return (
        row.get("underlying_symbol") == "SPX"
        and row.get("root_symbol") == "SPXW"
        and row.get("expiration_date") == expiry.isoformat()
        and expiry >= now.astimezone(NY).date()
        and code[4:10] == expiry.strftime("%y%m%d")
        and row.get("type") == ("call" if code[10] == "C" else "put")
        and int(code[-8:]) > 0
        and number(row.get("strike_price")) == int(code[-8:]) / 1000
        and row.get("status") == "active"
        and row.get("tradable") is True
        and row.get("style") == "european"
        and number(row.get("multiplier")) == 100
        and number(row.get("size")) == 100
        and item.get("type") == "cash"
        and item.get("symbol") == "USD"
        and number(item.get("allocation_percentage")) == 100
        and number(item.get("amount")) == 0
        and item.get("delayed_settlement") is False
    )


def contract_sample(session, env, symbol, expiry, now):
    # Identity comes from a listing, not a constructed OCC or a stock-price dependency.
    result = _request_page(
        session,
        TRADING,
        "/v2/options/contracts",
        query={
            "underlying_symbols": symbol,
            "expiration_date": expiry.isoformat(),
            "status": "active",
            "show_deliverables": "true",
            "limit": 1000,
        },
        key=env["ALPACA_API_KEY"],
        secret=env["ALPACA_SECRET_KEY"],
    )
    rows = result.get("option_contracts")
    if not isinstance(rows, list):
        return set()
    sample = set()
    for side in ("call", "put"):
        codes = sorted(
            {
                r["symbol"]
                for r in rows
                if isinstance(r, dict)
                and r.get("type") == side
                and r.get("expiration_date") == expiry.isoformat()
                and verified_listing(r, symbol, expiry, now)
            }
        )
        mid = len(codes) // 2
        sample.update(codes[max(0, mid - 5) : mid + 5])
    return sample


def run(env, session=requests, clock=lambda: datetime.now(timezone.utc)):
    summary = {"scope": "PRIVATE_CONNECTIVITY_ONLY", "execution_ready": False}
    if not all((env.get(k) or "").strip() for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY")):
        return dict(summary, status="MISSING_KEYS")
    if "alpaca" not in {s.strip().lower() for s in env.get("DATA_TERMS_CONFIRMED", "").split(",")}:
        return dict(summary, status="TERMS_UNCONFIRMED")

    def permitted(source):
        return all(decide(source, use, env).allowed for use in ("fetch", "compute"))

    if not permitted("alpaca_iex"):
        return dict(summary, status="DENIED")
    env = {k: v.strip() for k, v in env.items() if k.startswith("ALPACA_")}
    now = clock()
    calendar = xc.get_calendar("XNYS")
    day = now.astimezone(NY).date()
    target = calendar.date_to_session(day, direction="next")
    if now >= calendar.session_close(target).to_pydatetime():
        target = calendar.next_session(target)
    opening = calendar.session_open(target).to_pydatetime()
    closing = calendar.session_close(target).to_pydatetime()
    summary["expiry_scope"] = "TODAY" if target.date() == day else "NEXT_SESSION"
    bars = AlpacaBars({**env, "ALPACA_BARS_FEED": "iex"}, session=session, now=now)
    headers = {
        "APCA-API-KEY-ID": env["ALPACA_API_KEY"],
        "APCA-API-SECRET-KEY": env["ALPACA_SECRET_KEY"],
    }
    for symbol in BENCHMARKS:
        try:
            response = bars.bars(symbol, "1d", now - timedelta(days=425), now)
            summary[symbol + "_daily"] = (
                history(response["bars"], calendar, now)
                if response["status"] == "OK"
                else response["status"]
            )
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            summary[symbol + "_daily"] = "INVALID_RESPONSE"
    samples = {}
    spxw = set()
    if permitted("alpaca_indicative_options"):
        spxw = contract_sample(session, env, "SPX", target.date(), now)
        summary["SPXW_listed_sample"] = len(spxw)
        for symbol in BENCHMARKS:
            samples[symbol] = contract_sample(session, env, symbol, target.date(), now)
            summary[symbol + "_listed_sample"] = len(samples[symbol])
    for key, feed, source, names in (
        ("iex", "iex", "alpaca_iex", set(BENCHMARKS)),
        ("sip", "sip", "alpaca_sip", set(BENCHMARKS)),
        ("indicative", "indicative", "alpaca_indicative_options", set().union(*samples.values())),
        ("opra", "opra", "alpaca_opra", set().union(*samples.values())),
        ("SPXW_indicative", "indicative", "alpaca_indicative_options", spxw),
        ("SPXW_opra", "opra", "alpaca_opra", spxw),
    ):
        if (
            not permitted(source)
            or (feed == "opra" and env.get("ALPACA_OPTIONS_FEED") != "opra")
            or (feed == "sip" and env.get("ALPACA_BARS_FEED") != "sip")
        ):
            summary[key] = "NOT_ENABLED"
            continue
        if not names:
            summary[key] = "NO_VERIFIED_LISTINGS"
            continue
        quotes, error = batch(session, names, feed, headers)
        if error:
            summary[key] = error
            continue
        at = clock()
        counts = {}
        for name in names:
            status = quality(quotes.get(name), at, opening <= at < closing)
            counts[status] = counts.get(status, 0) + 1
        summary[key] = counts
    return summary


if __name__ == "__main__":
    print(json.dumps(run(os.environ), ensure_ascii=False, sort_keys=True))
