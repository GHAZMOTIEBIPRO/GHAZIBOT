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
