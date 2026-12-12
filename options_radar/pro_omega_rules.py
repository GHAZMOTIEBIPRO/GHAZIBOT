"""PRO Ω research rules: the Python reference for docs/omega/PRO_OMEGA_PREREG_2026-12-09.md §4–§8.

The same rules run in Pine (tradingview/ghazi_pro_omega_research.pine) on TradingView's servers; this
module is the reference that logic is checked against on synthetic sessions. It reads the bars it is
given and stores nothing. Every constant below is fixed by the pre-registration; none may be tuned.

R is measured on the underlying's move (1 R = 1 ATR of the last completed 15-minute bar). It is not an
option P&L and says nothing about trader intent.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

OR_BARS = 3                      # 09:30, 09:35, 09:40 (5-minute bars)
FIRST_SIGNAL_MIN = 9 * 60 + 45   # first bar that may carry a signal
LAST_SIGNAL_MIN = 14 * 60 + 30   # last bar that may carry a signal
TIME_EXIT_MIN = 15 * 60 + 55     # time exit at this bar's close (or the session's last bar)
RETEST_BARS = 6
RETEST_TOL_ATR = 0.1
INVALIDATION_ATR = 0.25
STOP_ATR = 1.0
TARGET_ATR = 1.0                 # T2: the exit target
T1_ATR, T3_ATR = 0.5, 1.5        # description only
COST_R = 0.05
COST_R_STRESS = 0.10
DELAY_BARS = {0: 1, 1: 2, 5: 2, 16: 5, 27: 7}  # entry bar after the signal bar, 5-minute chart
RULES = ("S0", "S1", "S2", "S3", "S4")
BLOCK = 5
RESAMPLES = 2000
SEED = 20261209
_MOD = 2_147_483_647             # MINSTD modulus (see _lcg)


@dataclass(frozen=True)
class Bar:
    minute: int        # bar start, minutes after midnight New York time
    open: float
    high: float
    low: float
    close: float
    atr: float         # ATR(14) of the last completed 15-minute bar
    trend60: int = 0   # +1 when the last completed 60m EMA20 > EMA50, -1 when below, 0 unknown
    conf15: int = 0    # +1 when the last completed 15m close > its EMA20, -1 when below, 0 unknown


@dataclass(frozen=True)
class Session:
    date_key: int                 # yyyymmdd
    bars: tuple[Bar, ...]         # regular session only, in time order
    pdh: float | None = None      # previous regular session's high
    pdl: float | None = None


@dataclass(frozen=True)
class Signal:
    index: int    # signal bar
    side: int     # +1 CALL zone (long underlying), -1 PUT zone


@dataclass(frozen=True)
class Trade:
    rule: str
    side: int
    signal_index: int
    entry_index: int
    exit_index: int
    exit_reason: str   # "stop" | "target" | "time"
    r_gross: float     # in R, before cost
    hit_t1: bool
    hit_t3: bool

    def r(self, cost: float = COST_R) -> float:
        return self.r_gross - cost


def _in_window(bar: Bar) -> bool:
    return FIRST_SIGNAL_MIN <= bar.minute <= LAST_SIGNAL_MIN


def opening_range(bars: Sequence[Bar]) -> tuple[float, float] | None:
    if len(bars) < OR_BARS or bars[0].minute != 9 * 60 + 30:
        return None
    first = bars[:OR_BARS]
    return max(b.high for b in first), min(b.low for b in first)


def _frames_agree(bar: Bar, side: int) -> bool:
    return bar.trend60 == side and bar.conf15 == side


def signal_s1(session: Session, frames: bool = False) -> Signal | None:
    """First bar (in the window) that closes beyond the opening range; with `frames`, S2's filter too."""
    rng = opening_range(session.bars)
    if rng is None:
        return None
    hi, lo = rng
    for i, bar in enumerate(session.bars):
        if i < OR_BARS or not _in_window(bar):
            continue
        for side, beyond in ((1, bar.close > hi), (-1, bar.close < lo)):
            if beyond and (not frames or _frames_agree(bar, side)):
                return Signal(i, side)
    return None


def signal_s2(session: Session) -> Signal | None:
    return signal_s1(session, frames=True)


def _retest_signal(bars: Sequence[Bar], levels: dict[int, float], first_break: int, frames: bool) -> Signal | None:
    """Break -> retest held -> signal, per side; the earliest retest signal of either side wins.

    A break is the first close beyond the level (from `first_break` on). Within the next RETEST_BARS bars,
    a close back beyond the level by INVALIDATION_ATR cancels the setup; otherwise a bar that touches the
    level (within RETEST_TOL_ATR) and closes on the break side is the signal.
    """
    best: Signal | None = None
    for side, level in levels.items():
        brk = next((i for i in range(first_break, len(bars))
                    if (bars[i].close - level) * side > 0), None)
        if brk is None:
            continue
        for j in range(brk + 1, min(brk + 1 + RETEST_BARS, len(bars))):
            bar = bars[j]
            if (level - bar.close) * side > INVALIDATION_ATR * bar.atr:
                break  # invalidated before any entry
            touched = (bar.low <= level + RETEST_TOL_ATR * bar.atr) if side > 0 \
                else (bar.high >= level - RETEST_TOL_ATR * bar.atr)
            held = (bar.close - level) * side > 0
            if touched and held:
                if _in_window(bar) and (not frames or _frames_agree(bar, side)) \
                        and (best is None or j < best.index):
                    best = Signal(j, side)
                break  # the first retest decides this side's setup
    return best


def signal_s3(session: Session) -> Signal | None:
    rng = opening_range(session.bars)
    if rng is None:
        return None
    hi, lo = rng
    return _retest_signal(session.bars, {1: hi, -1: lo}, OR_BARS, frames=False)


def signal_s4(session: Session) -> Signal | None:
    if session.pdh is None or session.pdl is None:
        return None
    return _retest_signal(session.bars, {1: session.pdh, -1: session.pdl}, 0, frames=True)


def control_side(date_key: int, symbol_index: int) -> int:
    """S0's fixed pseudo-random direction (integer arithmetic that Pine reproduces exactly)."""
    x = _lcg((date_key * 31 + symbol_index) % _MOD or 1)
    return 1 if (x // 65536) % 2 else -1


def signal_s0(session: Session, symbol_index: int) -> Signal | None:
    s1 = signal_s1(session)
    return None if s1 is None else Signal(s1.index, control_side(session.date_key, symbol_index))


def _exit_bar(bars: Sequence[Bar]) -> int:
    last = len(bars) - 1
    return next((i for i, b in enumerate(bars) if b.minute == TIME_EXIT_MIN), last)


def simulate(session: Session, signal: Signal | None, rule: str, delay_min: int = 0) -> Trade | None:
    """One trade: entry at the open of the delayed bar, stop/target at 1 ATR, time exit at 15:55.

    A bar touching both stop and target counts as a stop. T1/T3 record the favourable excursion up to the
    exit bar (the exit bar is left out when the trade stopped there).
    """
    if signal is None:
        return None
    bars = session.bars
    entry_i = signal.index + DELAY_BARS[delay_min]
    last_i = _exit_bar(bars)
    if entry_i > last_i:
        return None
    atr = bars[signal.index].atr
    if not (atr > 0):
        return None
    side = signal.side
    entry = bars[entry_i].open
    stop = entry - side * STOP_ATR * atr
    target = entry + side * TARGET_ATR * atr
    best = 0.0
    for i in range(entry_i, last_i + 1):
        bar = bars[i]
        adverse = bar.low if side > 0 else bar.high
        favour = bar.high if side > 0 else bar.low
        stop_hit = (adverse - stop) * side <= 0
        target_hit = (favour - target) * side >= 0
        if stop_hit:
            return Trade(rule, side, signal.index, entry_i, i, "stop", -STOP_ATR,
                         best >= T1_ATR * atr, best >= T3_ATR * atr)
        best = max(best, (favour - entry) * side)
        if target_hit:
            return Trade(rule, side, signal.index, entry_i, i, "target", TARGET_ATR,
                         best >= T1_ATR * atr, best >= T3_ATR * atr)
    r = (bars[last_i].close - entry) * side / atr
    return Trade(rule, side, signal.index, entry_i, last_i, "time", r,
                 best >= T1_ATR * atr, best >= T3_ATR * atr)


def trades_for(session: Session, symbol_index: int, delay_min: int = 0) -> dict[str, Trade | None]:
    signals = {"S0": signal_s0(session, symbol_index), "S1": signal_s1(session), "S2": signal_s2(session),
               "S3": signal_s3(session), "S4": signal_s4(session)}
    return {rule: simulate(session, sig, rule, delay_min) for rule, sig in signals.items()}


def splits(n_sessions: int) -> tuple[range, range, range]:
    """60/20/20 by session, rounded down; the first session of validation and of test is embargoed."""
    dev_end = math.floor(0.6 * n_sessions)
    val_end = math.floor(0.8 * n_sessions)
    return range(dev_end), range(dev_end + 1, val_end), range(val_end + 1, n_sessions)


def _lcg(state: int) -> int:
    """MINSTD (Park-Miller): state in 1..2**31-2; every product stays below 2**53, exact in Pine floats."""
    return (state * 48271) % _MOD


def block_bootstrap(sessions: Sequence[tuple[float, int]], *, block: int = BLOCK,
                    resamples: int = RESAMPLES, seed: int = SEED) -> dict[str, float | int | None]:
    """Moving-block bootstrap of mean R per trade over sessions (each item: summed R, trade count).

    One-sided recentred p for H0 "mean <= 0": share of resamples with (mean* - mean) >= mean.
    Resamples with no trade are left out and counted.
    """
    m = len(sessions)
    trades = sum(n for _, n in sessions)
    if m == 0 or trades == 0:
        return {"sessions": m, "trades": trades, "mean": None, "p": None, "lo90": None, "hi90": None,
                "empty_resamples": 0}
    mean = sum(r for r, _ in sessions) / trades
    width = min(block, m)
    starts = m - width + 1
    blocks = math.ceil(m / width)
    state = seed % _MOD or 1
    stats: list[float] = []
    empty = 0
    for _ in range(resamples):
        total_r, total_n, taken = 0.0, 0, 0
        for _ in range(blocks):
            state = _lcg(state)
            start = state % starts
            for k in range(start, start + width):
                if taken == m:
                    break
                total_r += sessions[k][0]
                total_n += sessions[k][1]
                taken += 1
        if total_n == 0:
            empty += 1
            continue
        stats.append(total_r / total_n)
    stats.sort()
    p = sum(1 for s in stats if s - mean >= mean) / len(stats) if stats else None
    lo = stats[int(0.05 * (len(stats) - 1))] if stats else None
    hi = stats[int(0.95 * (len(stats) - 1))] if stats else None
    return {"sessions": m, "trades": trades, "mean": mean, "p": p, "lo90": lo, "hi90": hi,
            "empty_resamples": empty}


def holm(pvalues: dict[str, float | None]) -> dict[str, float | None]:
    """Holm step-down adjusted p-values (monotone, capped at 1); a missing p stays missing."""
    known = sorted(((p, k) for k, p in pvalues.items() if p is not None))
    m = len(known)
    out: dict[str, float | None] = {k: None for k in pvalues}
    running = 0.0
    for rank, (p, key) in enumerate(known):
        running = max(running, min(1.0, (m - rank) * p))
        out[key] = running
    return out


def verdict(test_trades: int, test_mean: float | None, p_holm: float | None,
            val_mean: float | None, test_mean_d5: float | None, *, alpha: float = 0.05) -> str:
    if test_trades < 100:
        return "INSUFFICIENT"
    ok = (test_mean is not None and test_mean > 0 and p_holm is not None and p_holm < alpha
          and val_mean is not None and val_mean > 0 and test_mean_d5 is not None and test_mean_d5 > 0)
    return "PASS" if ok else "FAIL"
