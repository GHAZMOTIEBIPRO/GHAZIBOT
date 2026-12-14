# Gamma gate: delayed-OI research shadow and Black-76 edge cases (2026-12-11)

Owner decisions 1 and 5 of 2026-12-11: keep the gamma quality gate as it is; test delayed open interest (OI) on a
separate research path; treat the Black-76 edge cases and measure what they do to gamma coverage, without
inventing data.

## 1. Why the gate fails today

`docs/omega/SPX_GAMMA_OI_DATE_2026-12-09.md` measured it: the provider's OI for SPX/NDX 0DTE contracts is dated
two sessions back (D-2), and the gate requires the prior session (D-1). Every contract therefore counts as stale
and the gate reports `INSUFFICIENT_EVIDENCE`. That rule is unchanged here.

## 2. What changed in production

One thing, in `options_radar/black76.py`: `greeks()` reports gamma to six significant digits instead of six
decimals. Rounding to six decimals turned a positive gamma below 5e-7 into 0, and the gate drops a zero gamma.
The thresholds (95 % coverage, prior-session OI, 25 % spread) are not touched.

How often it matters, measured with the model on synthetic inputs (`tests/test_gamma_coverage_shadow.py`):

- a quote of one tick (0.05) on a contract 5 % out of the money gives the same gamma at 6 h, 1 h and 15 min to
  the close, because the premium fixes σ√t:
  - on SPX (forward 6,000) about 5.6e-5, roughly 100 times the old cut;
  - on NDX (forward 21,000) about 6.6e-6, roughly 13 times the old cut;
- the cut is reached only with premiums far below a tick (about 9e-7 in the test case).

So the fix is expected to change almost nothing in practice; the shadow below counts it on every run
(`gamma_reasons.rounded_zero`) instead of assuming it.

`black76.implied_vol_status()` now names why a premium has no implied vol: `BELOW_INTRINSIC` (at or below
intrinsic value), `ABOVE_UPPER_BOUND` (at or above the discounted forward for a call, the discounted strike for a put), `BEYOND_VOL_BRACKET` (a vol outside
0.5 %–500 %). `greeks()` passes that reason on; `implied_vol()` behaves as before.

## 3. The research shadow

`options_radar/gamma_coverage_shadow.py`, called from `spx_runtime.context` after the gate, reads the gate's own
rows for the ±5 % band (gamma, contract size, OI and its date as the gate saw them) plus each contract's quote, and
returns counts only:

| Field | Meaning |
|---|---|
| `oi_dates` | band contracts by OI date: the prior session, the one earlier date (`lag`), another or an unreadable date (`other`), or no OI (`missing`). Contracts with a known zero are counted too, so this is not the eligible set |
| `lag_days` | calendar days between the expected date and the lag date; none when no exactly written date lies within 4 days |
| `gamma_reasons` | for contracts with OI (a known zero dated the prior session left out): `ok`, `rounded_zero`, `no_quote`, `wide_quote`, `below_intrinsic`, `above_upper_bound`, `beyond_vol_bracket`, `no_input`, `no_size`, `no_gamma` |
| `eligible`, `valid`, `coverage`, `would_pass` | per variant, below |
| `pair_iv_used` | per reason, contracts made valid in `lag_oi_edge` by the other side's vol; the only reason is `below_intrinsic` |

Every variant applies the gate's own validity rule: a positive finite gamma, a positive contract size, a call or
put, the Black-76 forward source, and a finite exposure. OI dates are compared as the gate compares them, as
the same string, so `20261209` is not `2026-12-09` for any variant.

Variants:

- `prod`: the production rule. Its `eligible` and `valid` must equal the gate's own counts. A test checks this
  through `spx_runtime.context` on a mixed chain:
  - a wide quote, a missing quote, a mid below intrinsic;
  - a known zero, a missing OI, a missing contract size;
  - OI dated D-2, and a date in another format.
- `lag_oi`: OI dated the prior session or the one earlier date is accepted.
- `lag_oi_edge`: `lag_oi`, and a contract whose own mid is at or below intrinsic value takes the vol of the other
  side at the same strike, when that side has a valid gamma of its own. On one forward, a call and a put at one
  strike have the same Black-76 gamma, so no price is invented; only the vol is borrowed. Nothing else borrows:
  - a missing or wide quote stays invalid, so the gate's two-sided, 25 % spread rule is never bypassed;
  - a premium at or above the upper bound means the quote itself is inconsistent;
  - a vol outside the bracket on one side and inside it on the other means the two quotes disagree.

What the shadow does not do:

- it computes no level, wall, exposure, price or contract name;
- `lag_oi` describes positioning one session older than the gate's rule. A level built from it would not be the
  standard reading, so none is built;
- nothing reaches Telegram, the site, bot-state or an artifact. The counts go to the options-hunter run log under
  `gamma_shadow` (counts only; a test checks that no contract name is in it).

## 4. How the result will be read

After merge, in-session options-hunter runs log the counts. The questions, in order:

1. Is `oi_dates.lag` the whole band on every run, and is `lag_days` as expected? That confirms the measured D-2
   lag. `lag_days` should be:
   - 1 on most days, a Monday run included (expected Friday, lag Thursday);
   - 3 on a Tuesday (expected Monday, lag Friday);
   - up to 4 after a holiday.
2. With the lag accepted, does `coverage.lag_oi` reach 0.95? If not, the missing part is in `gamma_reasons`.
3. Does `lag_oi_edge` add anything (`pair_iv_used`)?
4. Is `rounded_zero` ever above 0?

A `would_pass.lag_oi` of `true` would mean only that delayed OI is complete enough. It would not make delayed OI
acceptable for the production gate: that needs an owner decision on reading positioning one session older, and it
is not proposed here.

## 5. Alternative OI sources

| Source | Status | Reason |
|---|---|---|
| Alpaca (current) | in use | OI dated D-2 for SPX/NDX 0DTE (measured 2026-12-09) |
| OCC market-data pages and batch files | BLOCKED | recorded as LICENSE_RESTRICTED in `docs/data-source-registry.md` (row 23): OCC's terms prohibit automated systems |
| Cboe pages and files | BLOCKED | standing decision: automated Cboe collection stays off |
| Nasdaq.com, Yahoo | BLOCKED | standing decision: gated by their terms |
| TradingView | not a source | terms unverified for non-display use; TradingView data is not sent to the bot |
| MCP connectors in an assistant session | not a source | not a GitHub Actions credential; terms for storage and non-display use unknown |

No source that could supply prior-session OI lawfully was found today. The gate stays as it is.

## 6. Runtime results, 2026-12-14 (first session after merge)

Five in-session options-hunter runs (49320331471 15:20Z, 49336028841 16:32Z, 49354835758 18:00Z,
49373876028 19:32Z, 49385687169 20:30Z), on main heads 277ce14 and 65d6c03. Counts only, from the public run
log.
- Every run and its `hunt` job succeeded, and no shadow logged an error.
- NDXP had no contract inventory in any run (`NO_CONTRACT_INVENTORY`), so there is no NDX shadow.
- At 19:32Z the gate stopped at `FORWARD_QUALITY` before gamma, so that run has neither a gate block nor a
  shadow.

**The shadow's `prod` equals the gate in every run that has both.** Eligible and valid counts match, and the
shadow's OI dates match the gate's `stale_oi` and `missing_oi`.

| Run (UTC) | Gate eligible / valid | Gate stale OI / missing OI | Shadow `prod` eligible / valid | `oi_dates` lag / missing |
|---|---|---|---|---|
| 15:20 | 284 / 0 | 261 / 23 | 284 / 0 | 261 / 23 |
| 16:32 | 284 / 0 | 252 / 32 | 284 / 0 | 252 / 32 |
| 18:00 | 282 / 0 | 235 / 47 | 282 / 0 | 235 / 47 |
| 20:30 | 282 / 0 | 235 / 47 | 282 / 0 | 235 / 47 |

**Answers to §4, SPXW.**

1. **The lag is confirmed.** Every contract with OI carries the D-2 date, and the rest carry none:
   `prior_session` 0, `other` 0, `lag_days` 1. A Monday run expects Friday and gets Thursday, as predicted.
2. **Delayed OI would not pass.** `coverage.lag_oi` is 0.517, 0.489, 0.468 and 0.269, against 0.95. The
   contracts with lag OI, by gamma reason (`ok` is the valid ones):

   | Run (UTC) | ok | below intrinsic | no quote | wide quote |
   |---|---|---|---|---|
   | 15:20 | 147 | 42 | 32 | 40 |
   | 16:32 | 139 | 44 | 35 | 34 |
   | 18:00 | 132 | 31 | 19 | 53 |
   | 20:30 | 76 | 42 | 98 | 19 |

3. **`lag_oi_edge` adds 14, 11, 5 and 2 contracts** (`pair_iv_used.below_intrinsic`). Coverage becomes 0.566,
   0.528, 0.485 and 0.276, still far below 0.95.
4. **`rounded_zero` was 0 in every run.**

`would_pass` was `false` for every variant in every run.

**What this means for an alternative OI source.** Timely OI alone is very unlikely to make the gate pass on this
session.
Take the generous case: every contract now missing OI gets timely OI and a good quote. Coverage would still be at
most about 0.60, 0.60, 0.63 and 0.44.

That bound keeps the eligible set fixed. Timely OI could remove contracts whose prior-session OI is zero, and
those leave the denominator. Reaching 0.95 that way would need about 106, 104, 94 and 153 of the 284, 284, 282
and 282 contracts to show zero timely OI, every one of them among the badly quoted contracts. These counts do
not exclude that, but nothing in them suggests it. Today none of the contracts with D-2 OI was dropped for zero
OI (`lag_oi` eligible equals `prod` eligible).
- The binding losses are quotes: no usable quote, a spread above 25 % of the mid, or a premium below intrinsic.
- They grow late in the session; at 20:30Z, 98 contracts had no usable quote.

Those are quote-quality limits. A new OI source does not change them, and the gate is not relaxed for them.
This is one session; the reading is repeated as more sessions run.
