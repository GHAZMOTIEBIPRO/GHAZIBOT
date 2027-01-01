"""Owner-private, in-memory options paper session for one regular session (GHAZI Ω phase 2).

Decision rounds run at ROUNDS_NY, clear of the options digest windows (`run_options_hunter.DIGESTS`). Each round
scans with the hunter's own code (`hunt(..., keep_in_budget=True)`), lets every strategy's SCOUT propose, takes
a fresh quote AFTER the decision for the review and the fill, and then polls the open positions every POLL_S
seconds until the next round. Everything open is closed at the time stop (15:45 New York, or 15 minutes before
an early close). See `options_radar/paper_session.py` for the agents, the strategies and the fill model.

Nothing is written to disk, bot-state, artifacts or caches. The public log and the step summary carry
operational counts only (`PaperSession.public_summary`): no contract, price, dollar amount or performance figure,
because publishing derived Alpaca data is UNVERIFIED (`output_policy`). The R results go once, at the end, to the
owner's private chat (`telegram_private`), never resent when unconfirmed. A refusal (401/403/451) from the
market-data host, in a scan or a poll, stops the session and is never retried; 429 or a transport error leaves
that poll without a quote (the next poll is POLL_S later; the time stop retries EXIT_TRIES times). One failed
round is recorded by its exception type and the session continues. A push on a branch runs one dry round.
"""
from __future__ import annotations

import json
import os
import signal
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

import requests

from options_radar import paper_session as ps
from options_radar import run_window as rw
from options_radar.output_policy import decide
from scripts import run_options_hunter as hunter

NY = hunter.NY
ROUNDS_NY = ((10, 45), (12, 15), (13, 45), (15, 0))
TIME_STOP_NY = (15, 45)
EARLY_CLOSE_MARGIN = timedelta(minutes=15)
POLL_S = 120
LATE_START = timedelta(minutes=10)  # a round more than this late is skipped, never run on old timing
EARLIEST_START = timedelta(minutes=35)  # dispatched earlier than this before round 1, the timeout would cut it
REFUSED = (401, 403, 451)
SCAN_MARGIN = timedelta(minutes=5)  # a round's scan takes time: a round that would end inside the cut-off is skipped
EXIT_TRIES = 3
EXIT_RETRY_S = 20


class Refused(RuntimeError):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def at_ny(day: date, hm: tuple[int, int]) -> datetime:
    return datetime(day.year, day.month, day.day, hm[0], hm[1], tzinfo=NY).astimezone(timezone.utc)


def time_stop_for(day: date, close: datetime | None) -> datetime:
    stop = at_ny(day, TIME_STOP_NY)
    return min(stop, close - EARLY_CLOSE_MARGIN) if close is not None else stop


def quotes(symbols: list[str], headers: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Latest indicative quote per contract, {symbol: {bid, ask, t}}; kept in memory only."""
    out: dict[str, dict[str, Any]] = {}
    for i in range(0, len(symbols), 100):
        params = {"symbols": ",".join(symbols[i:i + 100]), "feed": "indicative", "limit": 1000}
        try:
            r = requests.get(f"{hunter.DATA}/v1beta1/options/snapshots", params=params, headers=headers, timeout=25)
        except requests.RequestException:
            continue
        if r.status_code in REFUSED:
            raise Refused(str(r.status_code))
        if r.status_code != 200:
            continue
        try:
            snaps = (r.json() or {}).get("snapshots") or {}
        except ValueError:
            continue
        for symbol, snap in snaps.items():
            q = (snap or {}).get("latestQuote") or {}
            out[symbol] = {"bid": q.get("bp"), "ask": q.get("ap"), "t": q.get("t")}
    return out


def monitor(session: ps.PaperSession, headers: dict[str, str], until: datetime) -> None:
    while True:
        left = (until - utcnow()).total_seconds()
        if left <= 0:
            return
        time.sleep(min(POLL_S, left))
        symbols = session.open_instruments()
        if symbols:
            session.mark(quotes(symbols, headers), utcnow())


def run_round(session: ps.PaperSession, n: int, env: dict[str, str], headers: dict[str, str], dry: bool) -> dict:
    started = utcnow()
    result = hunter.hunt(env, started, keep_in_budget=True)
    scan_s = round((utcnow() - started).total_seconds(), 1)
    if session.open_instruments():  # the scan took time: mark the open positions before anything new
        session.mark(quotes(session.open_instruments(), headers), utcnow())
    if not result["in_session"] and not dry:
        return {"status": "SKIPPED_NOT_IN_SESSION", "scan_s": scan_s}
    rows = (result.get("budget") or {}).get("in_budget_rows") or []
    candidates = session.scout(n, rows, utcnow())
    fresh = quotes(sorted({c.decision.instrument_id for c in candidates}), headers)
    session.halted = session.halted or os.path.exists("STOP.flag")
    session.review_and_fill(candidates, fresh, utcnow())
    out = {"status": "RAN", "scan_s": scan_s, "in_budget": len(rows), "proposed": len(candidates),
           "funnel": (result.get("budget") or {}).get("funnel")}
    if dry:  # prove the multi-contract quote endpoint and its parsing before a live day (counts only)
        sample = [r["contract"] for items in (result.get("ranked") or {}).values() for r in items][:5]
        got = quotes(sample, headers)
        parsed = sum(1 for q in got.values() if ps.fresh_quote(q, utcnow(), 10.0 ** 9)[0] is not None)
        out["quote_probe"] = {"requested": len(sample), "returned": len(got), "two_sided_with_time": parsed}
    return out


def step_summary(text: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text)


def guard_market_data_refusals() -> None:
    """The scan uses the hunter's `_get`, which turns every non-200 into an empty page. A refusal from the market
    data host must stop the session instead of being asked again next round. A trading-host 401/403 is the key's
    environment (paper vs live) and stays the hunter's own fallback."""
    if getattr(hunter._get, "_paper_guard", False):
        return
    plain = hunter._get

    def guarded(url: str, params: dict[str, Any], headers: dict[str, str]) -> tuple[int, Any]:
        code, body = plain(url, params, headers)
        if code in REFUSED and url.startswith(hunter.DATA):
            raise Refused(str(code))
        return code, body

    guarded._paper_guard = True  # type: ignore[attr-defined]
    hunter._get = guarded


def exit_quotes(symbols: list[str], headers: dict[str, str]) -> dict[str, dict[str, Any]]:
    """The time stop has no later poll: up to EXIT_TRIES fetches, EXIT_RETRY_S apart, for every symbol whose quote
    is still missing or not bookable (no fresh bid)."""
    got: dict[str, dict[str, Any]] = {}
    for attempt in range(EXIT_TRIES):
        missing = [s for s in symbols if ps.exit_bid(got.get(s), utcnow(), ps.MARK_QUOTE_S) is None]
        if not missing:
            break
        if attempt:
            time.sleep(EXIT_RETRY_S)
        got.update(quotes(missing, headers))
    return got


def deliver_owner(session: ps.PaperSession, public: dict[str, Any], env: dict[str, str], dry: bool,
                  stopped: str | None = None) -> str:
    """R figures go to the owner's private chat only (telegram_private); a dry run renders and sends nothing.
    A session that stopped early is reported even with no closed trade: the owner learns it did not complete."""
    text = ps.owner_message(session.day, session.performance(), public, stopped)
    text += "\n".join(session.skip_review())
    if dry:
        return "NOT_SENT_DRY_RUN"
    if not stopped and not session.skips and not any(b.closed or b.open for b in session.books.values()):
        return "NOT_SENT_NO_CLOSED_TRADES"
    if not decide("alpaca_indicative_options", "telegram_private", env).allowed:
        return "NOT_SENT_POLICY"  # private alerts not authorized: the counts in the log are the whole output
    from options_radar.output_policy import deliver_private
    from scripts.telegram_transport import get_chat, send_html_message

    return deliver_private(text, sources=["alpaca_iex", "alpaca_indicative_options"], env=env, get_chat=get_chat,
                           send=lambda t, chat: send_html_message(t, chat_id=chat))


def _terminated(signum: int, frame: Any) -> None:
    raise SystemExit(128 + signum)  # unwinds through main's handlers, so `finally` prints what was gathered


def main() -> int:
    env = dict(os.environ)
    if not all(decide(source, use, env).allowed for source in ("alpaca_iex", "alpaca_indicative_options")
               for use in ("fetch", "compute")) or not env.get("ALPACA_API_KEY"):
        print("paper session: NOT_AUTHORIZED_OR_NO_KEYS")
        return 0
    headers = {"APCA-API-KEY-ID": env["ALPACA_API_KEY"].strip(), "APCA-API-SECRET-KEY": env["ALPACA_SECRET_KEY"].strip()}
    dry = env.get("PAPER_SESSION_DRY_RUN") == "true"
    now = utcnow()
    state = hunter.session_state(now)
    day = now.astimezone(NY).date()
    if not dry and state["is_session_day"] is not True:
        print("paper session: no XNYS session today, or the calendar is unavailable: nothing to test")
        return 0
    time_stop = time_stop_for(day, state["close"]) if not dry else now + timedelta(hours=1)
    rounds = [now] if dry else [at_ny(day, hm) for hm in ROUNDS_NY]
    if not dry and now < rounds[0] - EARLIEST_START:
        print("paper session: dispatched too early for the job timeout: nothing started")
        return 0
    guard_market_data_refusals()
    signal.signal(signal.SIGTERM, _terminated)  # a cancel or the job timeout still prints the summary
    session = ps.PaperSession(day=day.isoformat(), time_stop=time_stop)
    if env.get("DESK_PAPER_EQUITY"):
        session.capital = float(env["DESK_PAPER_EQUITY"])
    code, stopped = 0, None
    try:
        for n, t in enumerate(rounds, 1):
            key = f"r{n}"
            if t + SCAN_MARGIN >= time_stop - timedelta(minutes=ps.MIN_MINUTES_TO_TIME_STOP):
                session.rounds[key] = "SKIPPED_TOO_CLOSE_TO_TIME_STOP"
                continue
            if utcnow() > t + LATE_START:
                session.rounds[key] = "SKIPPED_LATE_START"
                continue
            monitor(session, headers, until=t)
            try:
                outcome = run_round(session, n, env, headers, dry)
            except Refused:
                raise
            except Exception as exc:  # noqa: BLE001 - one bad round must not end the session; type only, no values
                outcome = {"status": f"FAILED:{type(exc).__name__}"}
            session.rounds[key] = outcome["status"]
            print(f"paper session: round {n}", json.dumps(outcome))  # counts and durations only
        if not dry:
            monitor(session, headers, until=time_stop)
        session.close_all(exit_quotes(session.open_instruments(), headers), utcnow())
    except Refused as exc:
        stopped = f"PROVIDER_REFUSED {exc}"
        print(f"paper session: {stopped}: stopped, not retried; open positions left unvalued")
        code = 1
    except Exception as exc:  # noqa: BLE001 - the counts gathered so far are still printed below
        stopped = f"FAILED {type(exc).__name__}"
        print(f"paper session: {stopped}: open positions left unvalued")
        code = 1
    except BaseException as exc:  # a cancel or the job timeout: the summary says so, nothing is sent
        stopped = f"INTERRUPTED {type(exc).__name__}"
        raise
    finally:
        public = session.public_summary()
        public["dry_run"] = dry
        public["stopped"] = stopped
        print("paper session: summary", json.dumps(public))
        step_summary("## Options paper session (in memory; operational counts only)\n\n```json\n"
                     + json.dumps(public, indent=1) + "\n```\n")
    status = deliver_owner(session, public, env, dry, stopped)
    print("paper session: owner report", status)  # a status only: the report itself is owner-private
    if status.startswith("NOT_SENT"):
        return code
    return code or rw.exit_code([status])  # never resent: a run that sent nothing is visible as a failure


if __name__ == "__main__":
    raise SystemExit(main())
