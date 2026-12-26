"""Owner-private small-cap early-move scan on Alpaca IEX data; nothing about any detection is stored.

scan (regular session 09:45-15:45 New York): snapshots of the listed universe -> stages
(options_radar.smallcap_scan) -> Telegram for a first detection or a stage upgrade only.
Universe: NasdaqTrader listed equities and, once built, the SEC registrant list (NYSE, NYSE American).

Storage (owner and audit, RELEASE GATE): detections are Alpaca-derived, so no record, tag or count of
them is written anywhere (bot-state is public; Alpaca-key workflows never use actions/cache). Dedupe is
stateless (options_radar/run_window): for each current candidate the stage it had at this workflow's
last successful run today is recomputed from today's IEX minute bars, and only a first alert stage or an
upgrade is sent. Reconstruction from minute bars can differ slightly from the snapshot at a boundary:
a rare repeat or miss is possible and stated. Post-close accounting from the first detection cannot be
measured without an authorised private record and is not attempted. Dilution, shares outstanding and the
dollar public float come from SEC (options_radar/smallcap_risk, real UA only); float shares, halts and borrow
stay UNKNOWN and short interest GATED, and say so. EXPLOSION Ω (options_radar/explosion_omega): candidates priced
0.50-10 carry their SEC supply facts with dates; names under 0.50 are counted apart and never alerted.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd
import requests

from options_radar import explosion_omega
from options_radar import run_window as rw
from options_radar import smallcap_risk as risk
from options_radar import smallcap_scan as sc
from options_radar.output_policy import decide
from options_radar.telegram_ar import LRM, rtl_line

NY = ZoneInfo("America/New_York")
DATA = "https://data.alpaca.markets"
ORDER = {s: i for i, s in enumerate(("COMPRESSION", "EARLY_ACTIVITY", "BREAKOUT_WATCH", "CONFIRMED_MOVE", "EXTENDED"))}


def pseudo_snapshot(bars: list[dict], prev_day: dict | None) -> dict:
    """The snapshot a scan would have seen at the end of these minute bars (today, in time order)."""
    v = sum(b["v"] for b in bars)
    vw = sum((b.get("vw") or b["c"]) * b["v"] for b in bars) / v if v else None
    return {"dailyBar": {"o": bars[0]["o"], "h": max(b["h"] for b in bars), "l": min(b["l"] for b in bars),
                         "c": bars[-1]["c"], "v": v, "vw": vw},
            "latestTrade": {"p": bars[-1]["c"]}, "prevDailyBar": prev_day or {}}


def _history_rows(rows, sym, last, start, end, *, daily):
    """Protect both stage reconstruction and daily RVOL against overlapping pages."""
    if not isinstance(rows, list):
        raise SourceFailure("INVALID_HISTORY_BAR")
    for bar in rows:
        try:
            stamp = datetime.fromisoformat(bar["t"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError
            key = stamp.astimezone(NY).date() if daily else stamp
            if not start <= key <= end:
                raise ValueError
            for field in ("o", "h", "l", "c", "v", "vw"):
                if field == "vw" and bar.get(field) is None:
                    continue
                value = bar[field]
                if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                    raise ValueError
            if not (bar["l"] <= bar["c"] <= bar["h"] and bar["l"] <= bar["o"] <= bar["h"]):
                raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            raise SourceFailure("INVALID_HISTORY_BAR") from None
        if sym in last and key <= last[sym]:
            raise SourceFailure("INVALID_HISTORY_ORDER")
        last[sym] = key
        yield bar


def minute_bars(symbols: list[str], start: datetime, end: datetime, headers: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    last = {}
    # Alpaca end is inclusive. A bar starting during the checkpoint minute
    # may contain later trades that were unavailable at that checkpoint.
    end = end.replace(second=0, microsecond=0) - timedelta(minutes=1)
    if end < start:
        return out
    for i in range(0, len(symbols), 50):
        token = None
        seen = set()
        for _ in range(20):
            body = _get("/v2/stocks/bars", {"symbols": ",".join(symbols[i:i + 50]), "timeframe": "1Min", "feed": "iex",
                                            "start": start.isoformat(), "end": end.isoformat(), "limit": 10000,
                                            **({"page_token": token} if token else {})}, headers)
            page = body.get("bars")
            if not isinstance(page, dict) or set(page).difference(symbols[i:i + 50]):
                raise SourceFailure("INVALID_HISTORY_PAGE")
            for sym, bars in page.items():
                out.setdefault(sym, []).extend(_history_rows(bars, sym, last, start, end, daily=False))
            token = body.get("next_page_token")
            if not token:
                break
            if not isinstance(token, str) or token in seen:
                raise SourceFailure("REPEATED_HISTORY_PAGE")
            seen.add(token)
        else:
            raise SourceFailure("INCOMPLETE_HISTORY")
    return out


def new_since(candidates: list[dict], snaps: dict, hist: dict, prev: datetime | None, open_at: datetime,
              close_at: datetime, headers: dict, fetch=None) -> list[dict]:
    """Candidates whose alert stage is new since `prev` (None = first run today: every candidate is new)."""
    if prev is None or prev <= open_at:
        return list(candidates)
    bars = (fetch or minute_bars)([r["symbol"] for r in candidates], open_at, prev, headers)
    elapsed = min(max((prev - open_at) / (close_at - open_at), 0.0), 1.0)
    out = []
    for r in candidates:
        b = bars.get(r["symbol"]) or []
        if not b:
            # No reconstructible baseline is not proof of a new stage.
            continue
        before = sc.evaluate(r["symbol"], pseudo_snapshot(b, (snaps.get(r["symbol"]) or {}).get("prevDailyBar")),
                             hist.get(r["symbol"]) or [], elapsed).get("stage")
        if before not in sc.ALERT_STAGES or ORDER[r["stage"]] > ORDER[before]:
            out.append(r)
    return out


def universe(state_data: Path) -> list[str]:
    symbols: set[str] = set()
    nasdaq = state_data / "nasdaq_listed.json"
    if nasdaq.exists():
        d = json.loads(nasdaq.read_text())
        f = d["fields"]
        symbols |= {r[f.index("symbol")] for r in d["rows"] if r[f.index("equity")] == 1 and r[f.index("etf")] == 0}
    sec = state_data / "sec_company_tickers.json"
    if sec.exists():
        symbols |= {r[0] for r in json.loads(sec.read_text())["rows"] if r[3] in ("NYSE", "NYSE American")}
    return sorted(s for s in symbols if s.isalpha() and len(s) <= 5)


class SourceFailure(RuntimeError):
    """Only static failure labels may reach logs."""


def _get(path: str, params: dict, headers: dict) -> dict:
    for attempt in range(3):
        try:
            r = requests.get(DATA + path, params=params, headers=headers,
                             timeout=(4, 12), allow_redirects=False)
            if r.status_code == 200:
                body = r.json()
                if not isinstance(body, dict):
                    raise SourceFailure("INVALID_PAYLOAD")
                return body
            if r.status_code == 401:
                raise SourceFailure("AUTH_REJECTED")
            if r.status_code == 403:
                raise SourceFailure("ACCESS_DENIED")
            if r.status_code not in (429, 500, 502, 503, 504):
                raise SourceFailure("REQUEST_REJECTED")
            reason = "RATE_LIMITED" if r.status_code == 429 else "PROVIDER_UNAVAILABLE"
            wait = 2 ** attempt
            if r.status_code == 429:
                retry = r.headers.get("Retry-After", "")
                if retry and (not retry.isascii() or not retry.isdigit() or len(retry) > 2 or int(retry) > 30):
                    raise SourceFailure(reason)
                wait = max(wait, int(retry or 0))
        except (requests.RequestException, ValueError):
            reason, wait = "TRANSPORT_OR_JSON_ERROR", 2 ** attempt
        if attempt < 2:
            time.sleep(wait)
    raise SourceFailure(reason)


def _same_day_volume(bar, now):
    if not isinstance(bar, dict) or not isinstance(bar.get("t"), str):
        return False
    try:
        t = datetime.fromisoformat(bar["t"].replace("Z", "+00:00"))
        return (t.tzinfo is not None and t <= now
                and t.astimezone(NY).date() == now.astimezone(NY).date())
    except (ValueError, OverflowError):
        return False


def _fresh_trade(stamp, now, opening, closing):
    if not isinstance(stamp, str) or not opening <= now < closing:
        return False
    try:
        t = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        return (t.tzinfo is not None and opening <= t <= now
                and now - t <= timedelta(minutes=5))
    except (ValueError, OverflowError):
        return False


def snapshots(symbols: list[str], headers: dict, pause=time.sleep) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for i in range(0, len(symbols), 100):
        group = symbols[i:i + 100]
        data = _get("/v2/stocks/snapshots", {"symbols": ",".join(group), "feed": "iex"}, headers)
        if set(data).difference(group):
            raise SourceFailure("UNEXPECTED_SYMBOLS")
        out.update({k: v for k, v in data.items() if isinstance(v, dict) and v})
        pause(0.35)
    return out


def daily_history(symbols: list[str], start: str, end: str, headers: dict, pause=time.sleep) -> dict[str, list]:
    out: dict[str, list] = {}
    last = {}
    first_day, final_day = (datetime.fromisoformat(d).date() for d in (start, end))
    for i in range(0, len(symbols), 50):
        token = None
        seen = set()
        for _ in range(10):
            body = _get("/v2/stocks/bars", {"symbols": ",".join(symbols[i:i + 50]), "timeframe": "1Day", "feed": "iex",
                                            "start": start, "end": end, "limit": 10000, "adjustment": "split",
                                            **({"page_token": token} if token else {})}, headers)
            page = body.get("bars")
            if not isinstance(page, dict) or set(page).difference(symbols[i:i + 50]):
                raise SourceFailure("INVALID_HISTORY_PAGE")
            for sym, bars in page.items():
                valid = _history_rows(bars, sym, last, first_day, final_day, daily=True)
                out.setdefault(sym, []).extend({"o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]}
                                               for b in valid)
            token = body.get("next_page_token")
            pause(0.35)
            if not token:
                break
            if not isinstance(token, str) or token in seen:
                raise SourceFailure("REPEATED_HISTORY_PAGE")
            seen.add(token)
        else:
            raise SourceFailure("INCOMPLETE_HISTORY")
    return out


def message(rows: list[dict], now: datetime, coverage: dict) -> list[str]:
    from options_radar import tg_layout as ui

    head = "\n".join([ui.title("🚀", "أسهم صغيرة"), rtl_line(ui.times(now)),
                      ui.line(f"📊 الكون: {coverage['universe']:,}", f"مؤهل: {coverage['eligible']:,}"),
                      *([rtl_line(f"دون 0.50$ نشط ومعزول (لا تنبيه): {coverage['isolated_under_050']:,}")]
                        if coverage.get("isolated_under_050") else [])])
    blocks = []
    for r in rows:
        lv = r.get("levels") or {}
        targets = [f"T{i + 1} {t:,.2f}" for i, t in enumerate(lv.get("targets") or [])]
        sec = risk.short_lines_ar(r["sec_risk"]) if r.get("sec_risk") else []
        blocks.append(ui.block(  # a candidate and its SEC lines never split across messages
            ui.subject(f"{r['symbol']}{LRM} • {r['price']:,.2f} • {r['move_pct']:+.1f}%"),
            ui.line(f"{STAGE_ICON.get(r['stage'], '👀')} {r['stage_ar']}", f"RVOL {r['rvol_time_adjusted']}×"),
            ui.line(f"🎯 محفز {lv.get('trigger', 0):,.2f}", f"إبطال {lv.get('invalidation', 0):,.2f}"),
            ui.field("🏁 الأهداف", ui.DOT.join(targets)) if targets else "",
            ui.field("⚠️ تنبيه", "، ".join(ui.flag_ar(f) for f in r["risk_flags"])) if r.get("risk_flags") else "",
            ui.field("💥 EXPLOSION Ω", explosion_omega.line_ar(r["explosion"])) if r.get("explosion") else "",
            *(ui.field(SEC_LABELS[min(i, len(SEC_LABELS) - 1)], x) for i, x in enumerate(sec)),
        ))
    if not blocks:
        blocks.append(ui.block(rtl_line("لا مرشحين جدد بهذه المعايير الآن.")))
    return ui.pack(blocks, head, ui.note("مراقبة لا فرصة مؤكدة؛ IEX منصة واحدة (RVOL مقابل حجم IEX نفسه)؛ ليست توصية."))


SEC_LABELS = ("🧾 SEC", "🔎 الأسهم", "🚫 غير متاح")  # smallcap_risk.short_lines_ar, in order
MAIN_SLOTS, SUB_DOLLAR_SLOTS = 8, 2


def alert_slots(rows: list[dict]) -> list[dict]:
    """Names priced 1-20 keep the 8 slots they always had; 0.50-1 names (added with EXPLOSION Ω) get 2 of their
    own, so a sub-dollar name never pushes a 1-20 name out of an alert. Order within each group is kept."""
    return ([r for r in rows if r["price"] >= 1.0][:MAIN_SLOTS]
            + [r for r in rows if r["price"] < 1.0][:SUB_DOLLAR_SLOTS])


def _price(snap: dict) -> float:
    return (snap.get("latestTrade") or {}).get("p") or 0


def _liquid(snap: dict) -> bool:
    return ((snap.get("dailyBar") or {}).get("v") or 0) * _price(snap) >= sc.MIN_IEX_DOLLAR_VOLUME


# "watch" stages vs a stronger detection: the icon says which, the word comes from the scanner (STAGE_AR)
STAGE_ICON = {"COMPRESSION": "🌀", "EARLY_ACTIVITY": "👀", "BREAKOUT_WATCH": "👀", "CONFIRMED_MOVE": "🔷",
              "EXTENDED": "⏳"}


def scan(env: dict, now: datetime, state_data: Path, headers: dict, *, dry_run: bool = False) -> dict | None:
    """One scan of the listed universe (also used on demand by /smallcaps). None when not a session day."""
    cal = xcals.get_calendar("XNYS")
    day = now.astimezone(NY).date()
    sched = cal.schedule.loc[str(day):str(day)]
    if sched.empty and not dry_run:
        return None
    if sched.empty:  # dry run off-session: use the last session for elapsed time
        sched = cal.schedule.loc[:str(day)].tail(1)
    open_at = pd.Timestamp(sched.iloc[0]["open"]).to_pydatetime()
    close_at = pd.Timestamp(sched.iloc[0]["close"]).to_pydatetime()
    if not dry_run and not open_at <= now < close_at:
        return None
    elapsed = min(max((now - open_at) / (close_at - open_at), 0.0), 1.0)
    symbols = universe(state_data)
    # a symbol the provider answers with null (or anything but an object) is dropped, not allowed to end the run
    started = time.monotonic()
    snaps = {s: v for s, v in snapshots(symbols, headers).items() if isinstance(v, dict)}
    if not dry_run:
        checked = now + timedelta(seconds=time.monotonic() - started)
        snaps = {s: v for s, v in snaps.items() if isinstance(v.get("latestTrade"), dict)
                 and _fresh_trade(v["latestTrade"].get("t"), checked, open_at, close_at)
                 and _same_day_volume(v.get("dailyBar"), checked)}
    pre = [s for s, v in snaps.items() if sc.PRICE_MIN <= _price(v) < sc.PRICE_MAX and _liquid(v)]
    # under 0.50 with the same IEX dollar-volume floor: counted for the owner, never scanned or alerted
    isolated = sum(1 for v in snaps.values() if explosion_omega.tier(_price(v)) == "ISOLATED" and _liquid(v))
    hist = daily_history(pre, (open_at - timedelta(days=120)).date().isoformat(),
                         (open_at - timedelta(days=1)).date().isoformat(), headers)
    rows = [sc.evaluate(s, snaps[s], hist.get(s) or [], elapsed) for s in pre]
    eligible = [r for r in rows if r.get("eligible")]
    candidates = [r for r in sorted(eligible, key=lambda x: -(x.get("score") or 0)) if r.get("stage") in sc.ALERT_STAGES]
    return {"open_at": open_at, "close_at": close_at, "snaps": snaps, "hist": hist, "candidates": candidates,
            "coverage": {"universe": len(symbols), "snapshots": len(snaps), "prefiltered": len(pre),
                         "eligible": len(eligible), "isolated_under_050": isolated}}


def main() -> int:
    from options_radar.output_policy import deliver_private
    from scripts.telegram_transport import get_chat, send_html_message

    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("auto", "scan", "postclose"))
    parser.add_argument("--state-data", type=Path, default=Path("../state/runtime/public/data"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    env = dict(os.environ)
    if not decide("alpaca_iex", "fetch", env).allowed or not all(
            env.get(k, "").strip() for k in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY")):
        print("smallcaps: NOT_AUTHORIZED_OR_NO_KEYS")
        return 0
    if args.mode == "postclose":
        print("smallcaps postclose: NOT_MEASURABLE (no authorised private record of first detections)")
        return 0
    headers = {"APCA-API-KEY-ID": env["ALPACA_API_KEY"].strip(), "APCA-API-SECRET-KEY": env["ALPACA_SECRET_KEY"].strip()}
    now = datetime.now(timezone.utc)
    result = scan(env, now, args.state_data, headers, dry_run=args.dry_run)
    if result is None:
        print("smallcaps: outside trading session")
        return 0
    # Public log: operational coverage only. Filter and stage counts describe the market (Alpaca-derived).
    print("smallcaps scan:", json.dumps({"universe": result["coverage"]["universe"],
                                         "snapshots": result["coverage"]["snapshots"]}))
    if not result["coverage"]["snapshots"]:
        print("smallcaps: NO_USABLE_SNAPSHOTS")
        return 1
    # The previous scan's stage is rebuilt at its step's COMPLETION (after its snapshot), never earlier:
    # a stage reached within those seconds is then treated as seen (a rare miss, never a duplicate).
    window, prev = rw.previous_success(env, "smallcap-scan.yml", now, day_start=result["open_at"] - timedelta(hours=8),
                                       step="Scan or post-close review (owner-private)", mark="completed_at")
    if window == "UNKNOWN" and not args.dry_run:
        print("smallcaps: RUN_HISTORY_UNKNOWN: alerts skipped (fail safe)")
        return 1  # nothing processed: never this run as the next baseline
    new = alert_slots(new_since(result["candidates"], result["snaps"], result["hist"], prev, result["open_at"],
                                result["close_at"], headers))
    attach_sec_risk(new, env, args.state_data, result["open_at"].date())
    if args.dry_run:
        print("smallcaps: sec probe", json.dumps(sec_probe(env, result["open_at"].date())))
        print("smallcaps: run complete (dry run)")
        return 0
    send_at = datetime.now(timezone.utc)
    new = [row for row in new if _fresh_trade(row.get("price_time"), send_at,
                                               result["open_at"], result["close_at"])]
    statuses = rw.send_in_order(message(new, send_at, result["coverage"]) if new else [], lambda text: deliver_private(
        text, sources=["alpaca_iex"], env=env, get_chat=get_chat, send=lambda t, chat: send_html_message(t, chat_id=chat)))
    print("smallcaps: run complete")  # constant line: the public log never says whether anything fired
    return rw.exit_code(statuses)


SEC_PROBE_CIK = "320193"  # one large public filer: proves the identity, the two requests and the parsing


def sec_probe(env: dict, as_of, fetch=None) -> dict[str, bool]:
    """Booleans only, from public SEC data (no Alpaca value): does the alert path's SEC enrichment work here?"""
    ua = (env.get("SEC_USER_AGENT") or "").strip()
    subs, facts = (fetch or risk.fetch)(SEC_PROBE_CIK, ua) if "@" in ua else (None, None)
    a = risk.assess(subs, facts, as_of=as_of)
    return {"identity_declared": "@" in ua, "submissions": subs is not None, "facts": facts is not None,
            "shares_outstanding_dated": bool(a["shares_outstanding"]), "public_float_dated": bool(a["public_float"]),
            "short_interest": a["short_interest"]}


def attach_sec_risk(rows: list[dict], env: dict, state_data: Path, as_of) -> None:
    """Official SEC dilution/share context for the (at most 10: 8 + 2 sub-dollar) new candidates; UNKNOWN without a real UA.

    Actual-issuance filings move a candidate behind the others (supported opportunities first).
    """
    from options_radar import sec_current_feed as scf

    ua = (env.get("SEC_USER_AGENT") or "").strip()
    reg = state_data / "sec_company_tickers.json"
    ciks = {t: c for c, t in scf.cik_map(json.loads(reg.read_text()) if reg.exists() else None,
                                          Path(__file__).resolve().parents[1] / "data/sec_cik_map.json").items()}
    for r in rows:
        subs, facts = risk.fetch(ciks.get(r["symbol"], ""), ua) if "@" in ua else (None, None)
        r["sec_risk"] = risk.assess(subs, facts, as_of=as_of)
        if r.get("tier") == "MAIN":  # EXPLOSION Ω: SEC supply facts with their dates; nothing estimated
            r["explosion"] = explosion_omega.supply_profile(r["sec_risk"], r.get("price"), as_of=as_of)
        time.sleep(0.25)  # SEC fair access: well under 10 requests per second
    rows.sort(key=lambda r: r["sec_risk"]["dilution"] in risk.RANK_LAST)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SourceFailure as exc:
        print("smallcaps: SOURCE_FAILURE", str(exc))
        raise SystemExit(1) from None
