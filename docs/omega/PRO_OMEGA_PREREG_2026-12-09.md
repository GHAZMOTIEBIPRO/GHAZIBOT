# GHAZI RADAR PRO Ω: pre-registered research protocol (2026-12-09)

This document is committed **before** any PRO Ω test run on TradingView. Its git commit time is the
registration time. Nothing below may change after a run's output has been seen. If a run exposes a code
defect, the fix is recorded in the "Amendments" section with its time, and every later run is labelled as a
re-run. The holdout (test) split is evaluated once per hypothesis. Losing trades are never removed.

## 1. Question

Do four fixed intraday rules make money in the **underlying's** move, measured in R after costs, on data
they never saw? The rules come from the PRO Ω indicator's CALL / PUT / WAIT zones.

- A positive answer says nothing about options P&L. Option prices, spreads, IV and decay are not modelled.
  Real bid/ask is never replaced by OHLC or Black-Scholes.
- A positive answer is not a profitability claim and not trader intent.
- The result is a research verdict per (rule, group) only.

## 2. Data, rights and limits

- **Source.** TradingView, through the owner's connected account (MCP tools `run-pine-indicator` and
  `search-symbols`).
- **Approval.** The owner approved temporary internal-test use on 2026-12-09, on three conditions:
  - the use is allowed by the platform terms and the account;
  - nothing is stored or published;
  - the free quota is not exceeded.
- **Terms.** TradingView's terms page could not be read from this environment, so the terms stay
  **UNVERIFIED** and are reported as such.
- **What the runs do.** All computation runs inside the platform: the Pine script computes on TradingView's
  own servers. Only aggregate statistics are copied into this repository:
  - trade counts;
  - mean R;
  - hit rates;
  - p-values and intervals.

  No bar, price, level or per-trade record is written to the repository, to bot-state, to artifacts, to
  logs or to the site. Nothing is sent to the bot.
- **Session.** The runner computes the regular session only (09:30–16:00 America/New_York). Every rule
  below is RTH-only.
- **History depth.** History is whatever the platform serves for a 5-minute chart. The number of sessions
  per split is recorded from the run itself. Nothing is padded or extrapolated.
- **Quota.** The quota is the free daily allowance. No add-on is bought. When the quota is exhausted, runs
  wait for the next day. Run order is in §9.

## 3. Instruments and groups (identity kept)

Symbols are confirmed with `search-symbols` before the first run. An index is never replaced by an ETF.

| group | instruments | notes |
|---|---|---|
| A — indices | `SP:SPX`, `NASDAQ:NDX` | no volume: no rule uses volume or VWAP |
| B — leaders | NVDA, AAPL, MSFT, AMZN, META, GOOGL, TSLA, AVGO (their primary US listing) | if the platform limits a run to fewer symbols, the first *k* in this order are used and *k* is recorded |
| C — index ETFs | `AMEX:SPY`, `NASDAQ:QQQ`, `AMEX:IWM`, `AMEX:DIA` | traded instruments in their own right, **not** proxies for SPX/NDX |

## 4. Common definitions (identical for every rule and group)

- **Chart and session.**
  - Chart: 5-minute bars, RTH only.
  - Opening range (OR): the high and low of 09:30–09:45, which are the first three bars. The OR is known
    only after the 09:45 bar has closed.
- **ATR.** ATR(14) on 15-minute bars, taken from the last *completed* 15-minute bar:
  `request.security(sym, "15", ta.atr(14)[1], lookahead = barmerge.lookahead_on)`.
- **Trend frames** (both from completed bars only, by the same `[1]` + `lookahead_on` pattern):
  - 60-minute trend: EMA20 vs EMA50 of the last completed 60-minute bar.
  - 15-minute confirmation: close of the last completed 15-minute bar vs its EMA20.
- **Daily reference.** PDH and PDL are the previous RTH session's high and low.
- **Trade window and count.**
  - A signal can occur from the 09:45 bar to the 14:30 bar.
  - At most one trade per symbol per rule per session: the first valid signal.
- **Entry.** At the **open** of the bar after the signal bar (delay 0). Delays are in §7.
- **R unit and exits.**
  - Stop: entry ∓ 1.0 × ATR. 1 R = 1 ATR.
  - Target T2: entry ± 1.0 × ATR (+1 R).
  - Time exit: close of the 15:55 bar.
  - If stop and target are both touched inside one bar, the trade is counted as a stop (conservative).
- **Descriptive targets.** T1 = 0.5 ATR, T2 = 1.0 ATR, T3 = 1.5 ATR. Hit rates for T1 and T3 are reported
  as description only; exits use T2.
- **Costs.**
  - 0.05 R per round trip is subtracted from every trade.
  - Sensitivity: 0.10 R.
- **Look-ahead guards.**
  - No `lookahead_on` without `[1]`.
  - The OR is used only after it is complete.
  - PDH and PDL come from the previous session.
  - Entries are at the next bar's open or later.
  - No future bar enters any decision.

## 5. Rules (parameters fixed here; none are fitted)

| id | rule | long side (CALL zone) | short side (PUT zone) |
|---|---|---|---|
| S0 | **control** | same signal bars as S1, direction from a fixed pseudo-random bit (hash of date and symbol index) | — |
| S1 | ORB break | a bar closes above OR high | a bar closes below OR low |
| S2 | ORB break + frames (the PRO Ω CALL/PUT zone) | S1 long, and 60m EMA20 > EMA50, and 15m close > 15m EMA20 | mirror |
| S3 | ORB break → retest held | after an S1 long break, within the next 6 bars a bar has low ≤ ORH + 0.1 ATR and closes > ORH; entry after that bar. A close < ORH − 0.25 ATR first cancels the setup (invalidation) | mirror around ORL |
| S4 | PDH/PDL break → retest held + frames | a bar closes above PDH, then a retest as in S3 with PDH as the level, and the S2 frame filter holds at the retest bar | mirror around PDL |

- The WAIT zone is every bar where no rule gives a signal.
- S0 should come out near −cost. A clearly positive S0 means a defect or a drift bias: verdicts are then
  flagged and not issued.

## 6. Splits, folds, embargo

- **Chronological split by session:** the first 60% of sessions are development, the next 20% are
  validation, the last 20% are test. The proportions are rounded down to whole sessions.
- **Embargo.** The first session of validation and the first session of test are dropped. Trades close the
  same day, so no trade spans a split; the embargo also removes overnight carry of the PDH/PDL reference.
- **Walk-forward description.** All sessions are cut into five consecutive folds and the mean R is reported
  per fold. Nothing is fitted, so the folds show stability only.
- **Use of each split.**
  - Development is used only to check that the code runs and the counts are sane.
  - No parameter is changed after any split's output has been seen.

## 7. Delays (latency stress)

A delay of *d* minutes means entry at the first bar open at or after (signal-bar close + *d*). On 5-minute
bars this gives:

| d (min) | 0 | 1 | 5 | 16 | 27 |
|---|---|---|---|---|---|
| entry bar after the signal bar | +1 | +2 | +2 | +5 | +7 |

Delays 1 and 5 therefore coincide on this chart, and that is reported. The primary test uses d = 0. Other
delays report test-split mean R and trade count.

## 8. Statistics and verdicts

- **Unit of resampling: the session.** Within a group, R is summed per session across all its symbols, and
  the number of trades per session is kept. This joint treatment preserves the correlation between symbols
  on the same day.
- **Bootstrap.**
  - Moving-block bootstrap over test-split sessions.
  - Block length: 5 sessions. Resamples: 2000.
  - Fixed linear-congruential seed: 20261209.
  - Statistic: mean R per trade, which is Σ R divided by the number of trades.
  - One-sided p-value for H0 "mean ≤ 0", recentred:
    p = share of resamples with (mean* − mean) ≥ mean.
  - 90% percentile interval.
- **Family.** S1–S4 × groups A, B, C = **12 hypotheses**, tested with Holm at α = 0.05 family-wise. S0 is
  not in the family.
- **Verdict** per (rule, group), on the test split:
  - **INSUFFICIENT**: fewer than 100 test trades.
  - **PASS**: all of the following hold:
    - test mean R after 0.05 R cost is above 0;
    - the Holm-adjusted p is below 0.05;
    - validation mean R is above 0;
    - test mean R at d = 5 is still above 0.
  - **FAIL**: anything else with 100 or more test trades.
- **What a verdict allows.**
  - A PASS allows the rule's zone to be labelled "tested out of sample (underlying move)".
  - Nothing is ever labelled "confirmed".
  - FAIL and INSUFFICIENT verdicts are published with the same prominence as PASS.

## 9. Run plan (free quota)

1. `search-symbols` for `SP:SPX` and `NASDAQ:NDX`, to confirm identity and type `index`.
2. Compile the research script once (`validate-pine-script`).
3. Primary runs at d = 0: group A, then C, then B (B has the most symbols, so it is most likely to hit
   platform limits).
4. Delay runs, worst first: d = 27, then d = 16, then d = 1/5, in the order A, C, B.
5. Cost sensitivity at 0.10 R: computed in the same runs, no extra calls.

If the quota runs out, the remaining runs wait for the next day. Work that needs no connection continues
meanwhile: the Python reference and its unit tests, the Telegram templates, and the docs.

## 10. Implementation checks before the first test run

- A Python reference of §4–§5 with unit tests on synthetic sessions covers:
  - break;
  - break with no retest;
  - retest held;
  - invalidation before entry;
  - stop and target in the same bar;
  - time exit;
  - delays;
  - embargo.
- The Pine research script is checked against the same synthetic cases where Pine allows. Where it does
  not, the check is written down as not done.

## Amendments

All amendments below were committed on 2026-12-09, **before any test run**: no market data had been
computed by the research script at that time. Each is an implementation detail that §4–§8 left open or that
the platform forces; none changes a rule parameter, a split, a cost, a delay or a verdict criterion.

- **A1. Higher frames built in the script from the 5-minute RTH bars** (replaces the `request.security(sym,
  "15" / "60", …[1], lookahead_on)` pattern in §4).
  - Reason: every symbol of a group is evaluated inside one `request.security(sym, "5", …)` call. A second,
    nested request per symbol and frame would multiply the requests and the platform cost, and the runner
    computes RTH only, so RTH-built frames are what the platform would return anyway.
  - 15-minute buckets start at 09:30 (09:30, 09:45, …, 15:45). 60-minute buckets start at 09:30 (09:30, 10:30,
    …, 15:30); the last one covers 15:30–16:00.
  - A bucket counts as completed only when the first 5-minute bar of the next bucket arrives, and that
    update runs **before** any decision on that bar. A decision therefore sees the last completed 15m and 60m
    bars and nothing later, which is the look-ahead guard of §4.
  - ATR(14): true range against the previous 15m close (high − low for the very first bar), Wilder smoothing
    seeded with the simple mean of the first 14 true ranges (as `ta.atr`).
  - EMAs: α = 2 / (n + 1), seeded with the first close. The 15m confirmation reads 0 (unknown) until 20 15m
    bars have completed; the 60m trend reads 0 until 50 60m bars have completed. A frame that reads 0 never
    agrees with a side, so S2 and S4 cannot signal during warm-up.
- **A2. Random generators.** The "fixed linear-congruential" generator of §8 is MINSTD (Park–Miller):
  `x ← 48271 · x mod (2³¹ − 1)`, started at `20261209 mod (2³¹ − 1)`. Each block start is `x mod (m − w + 1)`
  for m sessions and block width w = min(5, m). S0's direction is the parity of `⌊x / 65536⌋` after one step
  from `(yyyymmdd · 31 + symbol index) mod (2³¹ − 1)`. Every product stays below 2⁵³, so Pine floats and
  Python integers give identical sequences.
- **A3. Trades without a 15:55 bar.** A session that has no 15:55 bar (an early close) ends an open trade at
  the close of that session's last bar, as `_exit_bar` in the Python reference does. A signal whose entry
  bar would come after the time-exit bar is not traded. The final session on the chart is included only if
  its trades have closed; a run is made outside the regular session so that no session is partial.
- **A4. A signal with no ATR yet** (the first sessions, before 14 15m bars have completed) is not traded, and
  it still uses up that rule's one trade for the session. This is what `simulate` does when ATR is missing.
- **A5. Report layout.** The platform plots at most 64 series, so the script has three report modes
  (`main`, `folds`, `selftest`) on 60 numbered outputs plus four fixed ones (sessions, first and last session
  date, trades that were emitted but could not be placed on a chart session). The meaning of every output is
  written in the script's header. A non-zero "lost trades" count is reported next to the verdicts.
- **A6. Self-test.** The `selftest` report runs 15 synthetic checks on the same engine, with no market data:
  - the cases of `tests/test_pro_omega_rules.py` (target, stop-first, time exit, delays, S2 frames,
    S3 held / invalidated / untouched, S4 with and without frames and without a previous session, S0 bar);
  - the S0 directions and one bootstrap result, both against values computed by the Python reference;
  - the split arithmetic.

  The test runs only if all 15 checks pass. A failed check is a code defect: it is fixed and recorded here
  before any test run.

- **A7. Compile fix and self-test comparison fix (2026-12-11 04:32Z, before any test run).** No market-data
  report (`main` or `folds`) had been run. Only the `selftest` report had been run; it computes nothing from
  market data.
  - Compile: the script did not compile on the platform. The `retest` method's `if` branches ended in
    different types. The method now ends with `s.done`; its logic is unchanged.
  - Self-test run 1 (2026-12-10 00:11Z, SP:SPX 5m): 13 of 15. o03 (time exit) and o14 (bootstrap) failed.
  - Diagnostic run 2 (2026-12-11 04:2xZ, same chart, synthetic values only) printed the raw values. Each is
    identical to the Python reference:

    | Value | Result |
    |---|---|
    | Time-exit R | −0.3333333333333333 |
    | Time-exit code | 0 |
    | Entry bar, signal bar | 4, 3 |
    | Bootstrap p | 0.1135 |
    | Bootstrap lo90 | −0.020000000000000025 |
    | Bootstrap hi90 | 0.22000000000000006 |
    | MINSTD after 1 step | 923760254 |
    | MINSTD after 12000 steps | 1996526964 |
    | That state mod 26 | 16 |

  - The engine and the bootstrap were right. The two failing checks were the only ones written as
    `|x − y| < 1e-12`, and they read false although `x − y` is 0. Why the platform evaluates that comparison
    as false is not established.
  - Fix: both checks now use `|x − y| <= 1e-9`, the tolerance the Python test uses for the time exit.
  - The `selftest` report keeps the diagnostic values as o17–o26.
  - Nothing changes in a rule, a parameter, a split, a cost, a delay or a verdict criterion. The test runs
    only after the self-test reads 15 of 15.
