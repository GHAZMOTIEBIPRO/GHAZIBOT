"""In-memory options paper session (GHAZI Ω phase 2): a forward test at the quoted executable side.

Why it exists: tests passing is not trading evidence. Options quote history may not be stored (no proven
storage right), so the one lawful effectiveness measurement is forward, during the session, in memory, with
nothing kept. The runner (`scripts/run_paper_session.py`) feeds it the budget screen's in-budget rows and fresh
quotes; this module holds no network or file code.

Each decision round, for every strategy, the same agents and the same limits apply:
- SCOUT (one per strategy) proposes up to `picks` contracts from the in-budget set:
  S0 random control (seeded), S1 production activity flag, S2 shadow peer-band flag, S3 in budget but not
  flagged, S4 production flag whose type agrees with the underlying's move today, S5 production flag before
  the move (underlying still within 0.3 %, contract premium not yet up 25 % on its prior close);
- ANALYST checks the plan: a known multiplier, a live expiry, and enough time before the time stop;
- DATA_GUARD reads a quote taken AFTER the decision: two-sided, not crossed, age <= FRESH_QUOTE_S, spread
  within the screen's bound;
- SKEPTIC vetoes a move that already happened (mid >= 2x prior close) and a fresh ask above the decision's
  limit (no chasing);
- RISK applies the book's limits (`decision_gate.risk_reasons`);
- GATEKEEPER and EXECUTOR are `decision_gate.may_execute_paper` / `paper_fill`: one contract, local simulation.
Positions are marked at the bid on every poll: a stop when bid <= STOP_FRACTION x entry, a target when
bid >= TARGET_MULTIPLE x entry, otherwise the time stop. Strategies differ only in what their SCOUT picks.

What it is not, stated in every summary:
- the feed is Alpaca indicative, not OPRA; a fill at its ask is an assumption, quote size and queue unknown;
- a stop is checked on each poll, so a gap through it exits at the next observed bid;
- fees are an assumed FEE_PER_CONTRACT_SIDE per contract per side;
- at the time stop a quiet contract's standing quote (up to 900 s old) is used and labelled; no usable quote
  counts as a total loss (fail closed, counted separately); a fresh zero bid is a stop at 0.
Results are R multiples of the full premium at risk (premium x multiplier + fees). Dollars, prices and
contracts never leave memory. `public_summary()` is operational counts only (the public log);
`performance()` and `owner_message()` carry R figures and go to the owner's private chat only, because
publishing derived Alpaca data is UNVERIFIED in `output_policy`.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import mean, median
from typing import Any

from options_radar import decision_gate as dg

STRATEGIES = ("S0_random_control", "S1_production", "S2_shadow_peer_band", "S3_unflagged", "S4_aligned",
              "S5_early")
ACTIVE = ("CONFIRMED_BY_AVAILABLE_DATA", "UNUSUAL_ACTIVITY", "EARLY_WATCH")
EARLY_MAX_MOVE_PCT = 0.3  # the same 0.3 % the classifier uses for "underlying in the same direction"
EARLY_MAX_PREMIUM_GAIN = 1.25
FEE_PER_CONTRACT_SIDE = 2.29  # Derayah estimate incl. VAT, https://web.derayah.com/ar/fees/
STOP_FRACTION = 0.5
TARGET_MULTIPLE = 1.5
FRESH_QUOTE_S = 60.0  # entry evidence
MARK_QUOTE_S = 180.0  # a mark or exit needs a quote no older than this (polls are 120 s apart)
AGED_EXIT_QUOTE_S = 900.0  # at the time stop only: a quiet contract's standing quote, the screen's own bound
CLOCK_SKEW_S = 2.0  # a provider stamp this far ahead of the runner's clock is drift, not a future quote
LASTING_REJECTIONS = ("ANALYST:MULTIPLIER_UNKNOWN", "ANALYST:SIDE_UNKNOWN", "ANALYST:EXPIRED_CONTRACT")
MAX_PASSING_REJECTIONS = 2  # a contract rejected this often by one strategy is retired for the day: a reason that
# passes in name (a wide spread, the move already made) can persist, and a deterministic pick would re-propose it
# every round and starve the strategy's other candidates
CONTRACT_REJECTION_ROLES = ("DATA_GUARD:", "SKEPTIC:", "GATEKEEPER:EVIDENCE")  # about the contract's own data
MAX_SPREAD = 0.25
MIN_MINUTES_TO_TIME_STOP = 30
DECISION_TTL = timedelta(minutes=10)
LIMITS = {"max_position": 1, "max_trade_loss": 302.0, "max_daily_loss": 1200.0, "max_open_risk": 1210.0,
          "max_positions": 4, "max_quote_age_s": FRESH_QUOTE_S}
ASSUMPTIONS = {"feed": "alpaca_indicative_not_opra", "entry": "fresh_ask_at_or_below_decision_limit",
               "exit": "bid_on_poll", "fees_per_contract_side": FEE_PER_CONTRACT_SIDE,
               "stop_fraction": STOP_FRACTION, "target_multiple": TARGET_MULTIPLE, "quantity": 1,
               "quote_size_and_queue": "unknown", "no_exit_quote": "total_loss",
               "r_unit": "premium_x_multiplier_plus_fees"}


def _ts(value: Any) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def _age(t: datetime | None, now: datetime) -> float | None:
    """Seconds since the quote; a stamp up to CLOCK_SKEW_S ahead of our clock (NTP drift) counts as 0, a stamp
    further ahead is unknown (None), never fresh."""
    if t is None:
        return None
    age = (now - t).total_seconds()
    if age < -CLOCK_SKEW_S:
        return None
    return max(age, 0.0)


def _num(x: Any) -> bool:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    return isinstance(x, int) or math.isfinite(x)  # an int is finite (isfinite overflows on a huge one)


def fresh_quote(q: dict[str, Any] | None, now: datetime, max_age_s: float) -> tuple[dict[str, Any] | None, str]:
    """(quote, "") when two-sided, not crossed and no older than max_age_s at `now`; else (None, reason)."""
    if not q:
        return None, "NO_QUOTE"
    bid, ask, t = q.get("bid"), q.get("ask"), _ts(q.get("t"))
    if not (_num(bid) and _num(ask)) or bid <= 0 or ask <= 0:
        return None, "NOT_TWO_SIDED"
    if bid > ask:
        return None, "CROSSED"
    if t is None:
        return None, "NO_QUOTE_TIME"
    age = _age(t, now)
    if age is None or age > max_age_s:
        return None, "QUOTE_STALE"
    # a stamp within the skew allowance is clamped to `now`: the gatekeeper never sees evidence from the future
    return {"bid": float(bid), "ask": float(ask), "t": min(t, now), "age_s": age}, ""


def exit_bid(q: dict[str, Any] | None, now: datetime, max_age_s: float) -> float | None:
    """The bid an exit can be booked at: a timed quote no older than max_age_s whose bid is 0 (worthless) or
    positive and not above a positive ask. The ask may be missing: selling needs only the bid."""
    if not q:
        return None
    bid, ask = q.get("bid"), q.get("ask")
    age = _age(_ts(q.get("t")), now)
    if age is None or age > max_age_s or not _num(bid) or bid < 0:
        return None
    if _num(ask) and ask > 0 and bid > ask:
        return None  # crossed: not a price to book
    if bid == 0 and not (_num(ask) and ask > 0):
        return None  # an empty book, not a zero bid
    return float(bid)


AGE_BUCKETS = ((5.0, "<=5s"), (15.0, "<=15s"), (60.0, "<=60s"), (300.0, "<=300s"), (900.0, "<=900s"))


def _age_bucket(q: dict[str, Any] | None, now: datetime) -> str:
    t = _ts((q or {}).get("t"))
    if t is None:
        return "no_quote_time"
    age = _age(t, now)
    if age is None:
        return "future"
    return next((label for edge, label in AGE_BUCKETS if age <= edge), ">900s")


@dataclass
class Candidate:
    strategy: str
    decision: dg.Decision
    row: dict[str, Any]
    state: str = "DISCOVERED"


@dataclass
class Position:
    strategy: str
    decision_id: str
    instrument_id: str
    entry: float
    multiplier: int
    fees: float
    opened_at: datetime
    best_bid: float
    worst_bid: float
    last_bid: float | None = None
    decision_hash: str = ""
    family: str = ""

    def risk(self) -> float:
        return self.entry * self.multiplier + self.fees


@dataclass
class Book:
    locked: bool = False
    proposed: int = 0
    rejected: dict[str, int] = field(default_factory=dict)
    filled: int = 0
    open: list[Position] = field(default_factory=list)
    closed: list[dict[str, Any]] = field(default_factory=list)
    traded: set[str] = field(default_factory=set)
    passing: dict[str, int] = field(default_factory=dict)  # passing rejections per contract (MAX_PASSING_REJECTIONS)
    realized: float = 0.0  # in memory only, never reported in dollars

    def account(self) -> dict[str, Any]:
        return {"kill_switch": False, "open_risk": sum(p.risk() for p in self.open),
                "realized_loss_today": max(0.0, -self.realized), "positions": len(self.open)}


def _count(d: dict[str, int], key: str) -> None:
    d[key] = d.get(key, 0) + 1


def _spread_key(r: dict[str, Any]) -> tuple:
    return r["spread_pct"], r["quote_age_s"], -float(r.get("volume") or 0), r["contract"]


def _class_key(cls_field: str):
    return lambda r: (ACTIVE.index(r[cls_field]), *_spread_key(r))


def _aligned(r: dict[str, Any]) -> bool:
    change = r.get("underlying_change_pct")
    if not isinstance(change, (int, float)) or isinstance(change, bool) or change == 0:
        return False
    return (r["type"] == "CALL") == (change > 0)


def pick(strategy: str, rows: list[dict[str, Any]], *, n: int, seed: str) -> list[dict[str, Any]]:
    """SCOUT for one strategy: up to n rows, deterministic for a given seed."""
    if strategy == "S0_random_control":
        pool = sorted(rows, key=lambda r: r["contract"])
        return random.Random(seed).sample(pool, min(n, len(pool)))
    if strategy == "S1_production":
        return sorted((r for r in rows if r.get("class") in ACTIVE), key=_class_key("class"))[:n]
    if strategy == "S2_shadow_peer_band":
        return sorted((r for r in rows if r.get("shadow_class") in ACTIVE), key=_class_key("shadow_class"))[:n]
    if strategy == "S3_unflagged":
        return sorted((r for r in rows if r.get("class") not in ACTIVE), key=_spread_key)[:n]
    if strategy == "S4_aligned":
        return sorted((r for r in rows if r.get("class") in ACTIVE and _aligned(r)), key=_class_key("class"))[:n]
    if strategy == "S5_early":
        return sorted((r for r in rows if r.get("class") in ACTIVE and not_moved_yet(r)), key=_class_key("class"))[:n]
    raise ValueError(f"unknown strategy {strategy}")


def not_moved_yet(r: dict[str, Any]) -> bool:
    """Early-detection hypothesis: activity BEFORE the move. The underlying has moved less than EARLY_MAX_MOVE_PCT
    today and the contract's mid is at most EARLY_MAX_PREMIUM_GAIN x its prior close. Unknown inputs are excluded."""
    change, prev_close = r.get("underlying_change_pct"), r.get("prev_close")
    if not isinstance(change, (int, float)) or isinstance(change, bool):
        return False
    if not isinstance(prev_close, (int, float)) or isinstance(prev_close, bool) or prev_close <= 0:
        return False
    mid = (r["bid"] + r["ask"]) / 2
    return abs(change) < EARLY_MAX_MOVE_PCT and mid <= EARLY_MAX_PREMIUM_GAIN * prev_close


class PaperSession:
    def __init__(self, *, day: str, time_stop: datetime, picks: int = 2, limits: dict[str, Any] | None = None,
                 strategies: tuple[str, ...] = STRATEGIES):
        self.day, self.time_stop, self.picks = day, time_stop, picks
        self.limits = dict(LIMITS if limits is None else limits)
        self.books = {s: Book() for s in strategies}
        # Private, session-scoped counterfactuals. No entries in any trading book.
        self.capital: float | None = None
        self.halted = False
        self.skips: dict[tuple[str, str], dict[str, Any]] = {}
        self.log: list[dict] = []
        self.filled_ids: set[str] = set()
        self.rounds: dict[str, str] = {}
        self.polls = {"polls": 0, "stale_marks": 0}
        self.quote_ages: dict[str, int] = {}  # how fresh the free feed is when an entry is checked (counts)

    # --- SCOUT -------------------------------------------------------------------------------------------
    def scout(self, round_no: int, rows: list[dict[str, Any]], at: datetime) -> list[Candidate]:
        out = []
        for strategy, book in self.books.items():
            pool = [r for r in rows if r["contract"] not in book.traded]
            for r in pick(strategy, pool, n=self.picks, seed=f"{self.day}:{round_no}:{strategy}"):
                d = self._decision(strategy, round_no, r, at)
                book.proposed += 1  # `traded` is marked at a fill or a lasting rejection, not here (`_retire`)
                self.log = dg.log_append(self.log, "DISCOVERED", dg.decision_hash(d), at, {"strategy": strategy})
                out.append(Candidate(strategy, d, r))
        return out

    def _decision(self, strategy: str, round_no: int, r: dict[str, Any], at: datetime) -> dg.Decision:
        size = r.get("contract_size")
        multiplier = int(size) if isinstance(size, (int, float)) and not isinstance(size, bool) and size == int(size) else 0
        return dg.Decision(
            decision_id=f"{self.day}:{round_no}:{strategy}:{r['contract']}", version=1, author=f"SCOUT/{strategy}",
            engine="paper_session", instrument_id=r["contract"],
            side="BUY_CALL" if r.get("type") == "CALL" else "BUY_PUT" if r.get("type") == "PUT" else "UNKNOWN",
            quantity=1, unit_premium=float(r["ask"]), multiplier=multiplier, fees=2 * FEE_PER_CONTRACT_SIDE,
            trigger="fresh ask at or below the decision ask", invalidation=f"bid <= {STOP_FRACTION} x entry",
            targets=(f"bid >= {TARGET_MULTIPLE} x entry",), exit_plan="stop, target or time stop at the bid",
            expires_at=at + DECISION_TTL)

    # --- review, gate and fill -----------------------------------------------------------------------------
    def _retire(self, c: Candidate, key: str) -> None:
        """After a rejection: a lasting one retires the contract for this strategy today, and so does its
        MAX_PASSING_REJECTIONS-th rejection about the contract itself (DATA_GUARD, SKEPTIC). RISK and timing
        reasons describe the book or the clock, not the contract, and are not counted. (A fill retires it in
        `_review_one`.)"""
        book, cid = self.books[c.strategy], c.decision.instrument_id
        if key in LASTING_REJECTIONS:
            book.traded.add(cid)
            return
        if not key.startswith(CONTRACT_REJECTION_ROLES):
            return
        book.passing[cid] = book.passing.get(cid, 0) + 1
        if book.passing[cid] >= MAX_PASSING_REJECTIONS:
            book.traded.add(cid)

    def _reject(self, c: Candidate, role: str, reason: str, now: datetime) -> None:
        c.state = dg.transition(c.state, "REJECTED")
        _count(self.books[c.strategy].rejected, f"{role}:{reason}")
        self._retire(c, f"{role}:{reason}")
        self.log = dg.log_append(self.log, "REJECTED", dg.decision_hash(c.decision), now,
                                 {"strategy": c.strategy, "role": role, "reason": reason})

    def review_and_fill(self, candidates: list[Candidate], quotes: dict[str, dict[str, Any]], now: datetime) -> None:
        for c in candidates:
            q = quotes.get(c.decision.instrument_id)
            _count(self.quote_ages, _age_bucket(q, now))
            self._review_one(c, q, now)
            if c.state == "REJECTED":
                self._observe_skip(c, q, now)

    def _observe_skip(self, c: Candidate, raw: dict | None, now: datetime) -> None:
        d = c.decision
        key = (c.strategy, d.instrument_id)
        detail = self.log[-1]["detail"]
        if key in self.skips or len(self.skips) >= 60 or detail["role"] == "ANALYST":
            return
        q, _ = fresh_quote(raw, now, FRESH_QUOTE_S)
        if not q or not d.expires_at - DECISION_TTL <= q["t"] <= now < d.expires_at:
            return
        if _ts(raw["t"]) > now:
            return
        self.skips[key] = {"reason": detail["reason"], "entry": q["ask"], "at": now,
                           "multiplier": d.multiplier, "fees": d.fees, "status": "pending"}

    def _mark_skips(self, quotes: dict, now: datetime, *, final: bool = False) -> None:
        for (_, symbol), item in self.skips.items():
            if item["status"] != "pending":
                continue
            raw = quotes.get(symbol) or {}
            t = _ts(raw.get("t"))
            bid = exit_bid(raw, now, MARK_QUOTE_S)
            if bid is None or not t or not item["at"] < t <= now:
                if final:
                    item["status"] = "missing"
                continue
            if final or bid <= STOP_FRACTION * item["entry"] or bid >= TARGET_MULTIPLE * item["entry"]:
                pnl = (bid - item["entry"]) * item["multiplier"] - item["fees"]
                item["status"] = "positive" if pnl > 0 else "nonpositive"

    def skip_review(self) -> list[str]:
        labels = {"ASK_ABOVE_LIMIT": "تجاوز سعر الرصد", "SPREAD_WIDE": "اتساع الفارق",
                  "MOVE_ALREADY_HAPPENED": "سبق حدوث الحركة"}
        groups: dict[str, list[str]] = {}
        for item in self.skips.values():
            groups.setdefault(labels.get(item["reason"], "حدود المخاطر"), []).append(item["status"])
        if not groups:
            return []
        lines = ["", "<b>مراجعة المستبعد • افتراضي خارج الرصيد</b>",
                 "أول رفض قابل للقياس لكل عقد واستراتيجية. قد يتكرر العقد بين الاستراتيجيات."]
        for label, values in sorted(groups.items(), key=lambda x: -len(x[1])):
            missing = values.count("pending") + values.count("missing")
            lines.append(f"{label} • موجب {values.count('positive')} • غير موجب {values.count('nonpositive')} • غير محسوم {missing}")
        questions = {"اتساع الفارق": "هل يتحسن القياس بعد انكماش الفارق؟",
                     "تجاوز سعر الرصد": "هل تنجح إعادة اختبار السعر الأول خلال 5 دقائق؟",
                     "سبق حدوث الحركة": "هل ظهرت إشارة على الأصل قبل تمدد العقد؟",
                     "حدود المخاطر": "هل تزامنت فرص مترابطة على الأصل نفسه؟"}
        for label, values in sorted(groups.items(), key=lambda x: -len(x[1]))[:3]:
            lines.append(f"للبحث فقط • {label} ({len(values)}) — {questions[label]}")
        return lines

    def _review_one(self, c: Candidate, quote: dict[str, Any] | None, now: datetime) -> None:
        d, r, book = c.decision, c.row, self.books[c.strategy]
        h = dg.decision_hash(d)

        def approve(role: str) -> dg.Approval:
            return dg.Approval(role, f"{role}/paper_session", h, "APPROVE")

        # ANALYST: the plan itself
        if d.multiplier <= 0:
            return self._reject(c, "ANALYST", "MULTIPLIER_UNKNOWN", now)
        if d.side not in dg.SIDES:
            return self._reject(c, "ANALYST", "SIDE_UNKNOWN", now)
        if r.get("dte", -1) < 0:
            return self._reject(c, "ANALYST", "EXPIRED_CONTRACT", now)
        if self.time_stop - now < timedelta(minutes=MIN_MINUTES_TO_TIME_STOP):
            return self._reject(c, "ANALYST", "TOO_CLOSE_TO_TIME_STOP", now)
        c.state = dg.transition(c.state, "WATCH")
        # DATA_GUARD: a quote taken after the decision
        q, why = fresh_quote(quote, now, FRESH_QUOTE_S)
        if q is None:
            return self._reject(c, "DATA_GUARD", why, now)
        if (q["ask"] - q["bid"]) / ((q["ask"] + q["bid"]) / 2) > MAX_SPREAD:
            return self._reject(c, "DATA_GUARD", "SPREAD_WIDE", now)
        c.state = dg.transition(c.state, "WAIT_TRIGGER")
        # SKEPTIC: no chasing, no buying after the move
        prev_close = r.get("prev_close")
        if isinstance(prev_close, (int, float)) and prev_close > 0 and (q["bid"] + q["ask"]) / 2 >= 2 * prev_close:
            return self._reject(c, "SKEPTIC", "MOVE_ALREADY_HAPPENED", now)
        if q["ask"] > d.unit_premium:
            return self._reject(c, "SKEPTIC", "ASK_ABOVE_LIMIT", now)
        # RISK: the book's limits
        family = str(r.get("underlying") or r.get("root") or "UNKNOWN").upper()
        if self.halted:
            return self._reject(c, "RISK", "STOP_FLAG", now)
        if self.capital is not None:
            capital = self.capital
            if not math.isfinite(capital) or capital <= 0:
                return self._reject(c, "RISK", "INVALID_CAPITAL", now)
            # One independent hypothetical account per strategy. Full premium at risk.
            loss = d.max_loss()
            same = sum(p.risk() for p in book.open if p.family == family)
            if loss + same > .005 * capital:
                return self._reject(c, "RISK", "FAMILY_LIMIT", now)
            if loss + sum(p.risk() for p in book.open) > .015 * capital:
                return self._reject(c, "RISK", "TOTAL_LIMIT", now)
            unrealized = sum(((p.last_bid or 0) - p.entry) * p.multiplier - p.fees for p in book.open)
            if book.locked or book.realized + unrealized <= -.01 * capital:
                book.locked = True
                return self._reject(c, "RISK", "DAY_LOCK", now)
        risk = dg.risk_reasons(d, self.limits, book.account())
        if risk:
            return self._reject(c, "RISK", risk[0], now)
        c.state = dg.transition(c.state, "APPROVED_PAPER")
        self.log = dg.log_append(self.log, "PRE_EXECUTION", h, now, {"strategy": c.strategy})
        order = {"decision_hash": h, "instrument_id": d.instrument_id, "side": d.side, "quantity": d.quantity}
        result = dg.paper_fill(
            d, order, state=c.state, evidence={"complete": True, "conflict": False, "as_of": q["t"]},
            approvals=[approve(role) for role in dg.REQUIRED_ROLES], limits=self.limits, account=book.account(),
            log=self.log, now=now, filled=self.filled_ids)
        if result["status"] != "PAPER_FILLED":
            c.state = dg.transition(c.state, "CANCELLED")
            _count(book.rejected, "GATEKEEPER:" + result["reasons"][0])
            self._retire(c, "GATEKEEPER:" + result["reasons"][0])
            self.log = dg.log_append(self.log, "CANCELLED", h, now, {"strategy": c.strategy,
                                                                    "reasons": result["reasons"]})
            return None
        c.state = dg.transition(c.state, "PAPER_FILLED")
        self.filled_ids.add(d.decision_id)
        book.traded.add(d.instrument_id)
        book.filled += 1
        book.open.append(Position(c.strategy, d.decision_id, d.instrument_id, q["ask"], d.multiplier, d.fees, now,
                                  best_bid=q["bid"], worst_bid=q["bid"], last_bid=q["bid"], decision_hash=h, family=family))
        self.log = dg.log_append(self.log, "PAPER_FILLED", h, now, {"strategy": c.strategy})
        return None

    # --- marks and exits -------------------------------------------------------------------------------------
    def open_instruments(self) -> list[str]:
        return sorted({p.instrument_id for b in self.books.values() for p in b.open}
                      | {symbol for (_, symbol), item in self.skips.items() if item["status"] == "pending"})

    def mark(self, quotes: dict[str, dict[str, Any]], now: datetime) -> None:
        self._mark_skips(quotes, now)
        self.polls["polls"] += 1
        for book in self.books.values():
            for p in list(book.open):
                # the same bookable bid as the time stop (`exit_bid`): the ask may be missing, a fresh zero bid
                # with a positive ask is a breached stop at 0, and a crossed quote or an empty book is no mark
                bid = exit_bid(quotes.get(p.instrument_id), now, MARK_QUOTE_S)
                if bid is None:
                    self.polls["stale_marks"] += 1
                    continue
                p.best_bid, p.worst_bid, p.last_bid = max(p.best_bid, bid), min(p.worst_bid, bid), bid
                if bid <= STOP_FRACTION * p.entry:
                    self._close(book, p, bid, "STOP", now)
                elif bid >= TARGET_MULTIPLE * p.entry:
                    self._close(book, p, bid, "TARGET", now)

    def close_all(self, quotes: dict[str, dict[str, Any]], now: datetime) -> None:
        """The time stop, at the bid (`exit_bid`: the ask may be missing; a fresh zero bid exits at 0). A quiet
        contract's standing quote (older than a poll, within the screen's 900 s) is used and labelled; no bookable
        bid counts as a total loss (fail closed, labelled apart)."""
        self._mark_skips(quotes, now, final=True)
        for book in self.books.values():
            for p in list(book.open):
                raw = quotes.get(p.instrument_id)
                bid, reason = exit_bid(raw, now, MARK_QUOTE_S), "TIME_STOP"
                if bid is None:
                    bid, reason = exit_bid(raw, now, AGED_EXIT_QUOTE_S), "TIME_STOP_QUOTE_AGED"
                if bid is None:
                    self._close(book, p, 0.0, "NO_EXIT_QUOTE_TOTAL_LOSS", now)
                    continue
                p.best_bid, p.worst_bid = max(p.best_bid, bid), min(p.worst_bid, bid)
                self._close(book, p, bid, reason, now)

    def _close(self, book: Book, p: Position, exit_bid: float, reason: str, now: datetime) -> None:
        pnl = (exit_bid - p.entry) * p.multiplier - p.fees
        book.realized += pnl
        if self.capital is not None and book.realized <= -.01 * self.capital:
            book.locked = True
        book.open.remove(p)
        book.closed.append({"r": pnl / p.risk(), "reason": reason,
                            "mfe_r": (p.best_bid - p.entry) * p.multiplier / p.risk(),
                            "mae_r": (min(p.worst_bid, exit_bid) - p.entry) * p.multiplier / p.risk(),
                            "hold_min": (now - p.opened_at).total_seconds() / 60})
        self.log = dg.log_append(self.log, "CLOSED", p.decision_hash, now, {"strategy": p.strategy, "reason": reason})

    # --- summaries ----------------------------------------------------------------------------------------------
    def public_summary(self) -> dict[str, Any]:
        """Operational counts only, for the public log (`output_policy`: publish_derived for Alpaca data is
        UNVERIFIED, so no performance figure is published): rounds, polls, entry quote ages, proposals, fills,
        rejection reasons, open/closed counts, the audit chain."""
        return {"day": self.day, "rounds": dict(sorted(self.rounds.items())), "polls": self.polls,
                "entry_quote_age": dict(sorted(self.quote_ages.items())), "assumptions": ASSUMPTIONS,
                "strategies": {name: {"proposed": b.proposed, "filled": b.filled,
                                      "rejected": dict(sorted(b.rejected.items())), "closed": len(b.closed),
                                      "open": len(b.open)} for name, b in self.books.items()},
                "log": {"entries": len(self.log), "verified": dg.log_verify(self.log),
                        "head": self.log[-1]["hash"][:12] if self.log else None}}

    def performance(self) -> dict[str, dict[str, Any]]:
        """R statistics per strategy, derived from Alpaca quotes: the owner's private chat only, never a log."""
        out = {}
        for name, b in self.books.items():
            rs = [t["r"] for t in b.closed]
            wins, losses = [x for x in rs if x > 0], [x for x in rs if x <= 0]
            exits: dict[str, int] = {}
            for t in b.closed:
                _count(exits, t["reason"])
            out[name] = {
                "filled": b.filled, "closed": len(b.closed), "exits": dict(sorted(exits.items())),
                "wins": len(wins), "losses": len(losses),
                "win_rate": round(len(wins) / len(rs), 3) if rs else None,
                "expectancy_r": round(mean(rs), 3) if rs else None, "sum_r": round(sum(rs), 3) if rs else 0.0,
                "profit_factor": round(sum(wins) / -sum(losses), 3) if losses and sum(losses) < 0 else None,
                "mfe_r_mean": round(mean(t["mfe_r"] for t in b.closed), 3) if rs else None,
                "mae_r_mean": round(mean(t["mae_r"] for t in b.closed), 3) if rs else None,
                "hold_min_median": round(median(t["hold_min"] for t in b.closed), 1) if rs else None,
                "r_sorted": sorted(round(x, 3) for x in rs)}
        return out


STRATEGY_AR = {"S0_random_control": "S0 عشوائي (ضابط)", "S1_production": "S1 المصنّف الحالي",
               "S2_shadow_peer_band": "S2 الظل (نطاق دلتا)", "S3_unflagged": "S3 بلا إشارة",
               "S4_aligned": "S4 متوافق مع السهم", "S5_early": "S5 مبكر قبل الحركة"}
EXIT_AR = {"STOP": "وقف", "TARGET": "هدف", "TIME_STOP": "وقت", "TIME_STOP_QUOTE_AGED": "وقت (عرض قديم)",
           "NO_EXIT_QUOTE_TOTAL_LOSS": "بلا عرض = خسارة كاملة"}


def owner_message(day: str, perf: dict[str, dict[str, Any]], public: dict[str, Any],
                  stopped: str | None = None) -> str:
    """Fixed Arabic template over computed facts (no model call). Owner-private only: it carries R figures.
    A session that stopped early, or left positions unvalued, says so first: its figures are partial."""
    from html import escape

    from options_radar.telegram_ar import LRM

    lines = [f"🧪 <b>جلسة ورقية — {escape(day)}</b>", "محاكاة داخلية فقط: لا أوامر ولا وسيط.", ""]
    still_open = sum(s.get("open", 0) for s in (public.get("strategies") or {}).values())
    if stopped or still_open:
        why = f" ({escape(stopped)})" if stopped else ""
        lines += [(f"⚠️ الجلسة لم تكتمل{why}: {still_open} مركز مفتوح لم يُقيَّم. الأرقام أدناه جزئية "
                   "ولا تُستخدم في المقارنة."), ""]
    for name, p in perf.items():
        label = escape(STRATEGY_AR.get(name, name))
        if not p["closed"]:
            lines.append(f"• {label}: لا صفقات مغلقة")
            continue
        pf = "—" if p["profit_factor"] is None else f"{p['profit_factor']:.2f}"
        exits = "، ".join(f"{EXIT_AR.get(k, k)} {v}" for k, v in p["exits"].items())
        lines.extend([
            f"<b>{label}</b> · المغلقة {p['closed']}",
            f"ربح {p['wins']} / خسارة {p['losses']} · {escape(exits)}",
            f"متوسط {LRM}{p['expectancy_r']:+.2f}R{LRM} · {LRM}PF {pf}{LRM}",
            "",
        ])
    ages = public.get("entry_quote_age") or {}
    age_text = escape(", ".join(f"{k}: {v}" for k, v in ages.items())) or "—"
    lines += [f"عمر عرض الدخول: {LRM}{age_text}{LRM}",
              "محاكاة بأسعار Alpaca الإرشادية وليست OPRA.",
              f"شراء بسعر البائع وبيع بسعر المشتري · عمولة دراية التقديرية مع الضريبة {FEE_PER_CONTRACT_SIDE:.2f}$ لكل جهة.",
              "لا استنتاج قبل 30 صفقة مغلقة لكل استراتيجية."]
    return "\n".join(lines)
