# PRO Ω out-of-sample test — results (2026-12-11)

Protocol: `docs/omega/PRO_OMEGA_PREREG_2026-12-09.md` (rules, splits, costs, verdicts), amendments A1–A7.
Script: `tradingview/ghazi_pro_omega_research.pine` at commit 246f044.

**Summary: 0 of 12 hypotheses PASS. 2 FAIL (S1 and S3 on the leaders, group B). 10 are INSUFFICIENT (fewer
than 100 test trades).** No rule may be labelled "tested out of sample". R is the underlying's move in
ATR units, not an option result, and says nothing about trader intent.

## How the runs were made

- **Self-test.** The `selftest` report was rerun on the committed script on 2026-12-11 at about 04:34Z. It
  read 15 of 15, with the diagnostics identical to the A7 table. The test runs started only after that, as A6
  and A7 require.
- **Primary runs.**
  - Time: 2026-12-11, 04:36–04:41Z, outside the regular session (A3).
  - Tool: `run-pine-indicator` on a 5-minute chart of each group's first symbol, with `calc_bars_count` set
    to 5000.
  - Only last-bar aggregates were read.
- **History served.** Every group got the same history:
  - 130 sessions, 2026-06-08 → 2026-12-10;
  - 0 lost trades;
  - splits: development is sessions 0–77, validation 79–103, test 105–129, so 25 test sessions remain after
    the embargo.
- **Bars served.** 130 regular sessions of 5-minute bars are about 10,140 bars, so the 5000 setting did not
  cap the history. The number of bars actually served was not recorded, and why the history starts on
  2026-06-08 is not established.
- **Consistency check.** S1 development trades in group A are 154 = 78 sessions × 2 symbols − 2. That is
  consistent with the first session having no ATR yet (A4); the aggregates cannot show which session the two
  missing trades came from.
- **Stored data.** Nothing but the aggregates below was copied. No bar, price, level or per-trade record left
  the platform.

## Results at d = 0 (means are R per trade after 0.05 R cost; "@0.10" uses 0.10 R)

### Group A — SP:SPX, NASDAQ:NDX (indices, identity kept)

| rule | dev N | dev mean | val N | val mean | test N | test mean | test @0.10 | p | 90% interval | T1 | T3 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S0 (control) | 154 | −0.103 | 50 | −0.090 | 50 | 0.030 | −0.020 | 0.377 | [−0.130, 0.190] | 0.74 | 0.06 |
| S1 | 154 | 0.004 | 50 | −0.210 | 50 | −0.330 | −0.380 | 0.941 | [−0.690, −0.090] | 0.62 | 0.10 |
| S2 | 85 | −0.209 | 30 | −0.121 | 34 | −0.222 | −0.272 | 0.857 | [−0.518, −0.074] | 0.68 | 0.09 |
| S3 | 91 | −0.138 | 35 | −0.021 | 33 | −0.080 | −0.130 | 0.565 | [−0.421, 0.150] | 0.61 | 0.09 |
| S4 | 16 | −0.175 | 5 | 0.150 | 8 | −0.050 | −0.100 | 0.587 | [−0.717, 0.950] | 0.63 | 0.13 |

### Group B — NVDA, AAPL, MSFT, AMZN, META, GOOGL, TSLA, AVGO (all 8; k = 8)

| rule | dev N | dev mean | val N | val mean | test N | test mean | test @0.10 | p | 90% interval | T1 | T3 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S0 (control) | 568 | −0.058 | 183 | −0.149 | 185 | 0.081 | 0.031 | 0.216 | [−0.033, 0.242] | 0.69 | 0.06 |
| S1 | 568 | −0.112 | 183 | −0.048 | 185 | 0.069 | 0.019 | 0.032 | [−0.102, 0.122] | 0.72 | 0.04 |
| S2 | 299 | −0.084 | 110 | −0.014 | 99 | 0.026 | −0.024 | 0.194 | [−0.172, 0.109] | 0.73 | 0.06 |
| S3 | 354 | −0.070 | 113 | 0.005 | 119 | 0.020 | −0.030 | 0.204 | [−0.268, 0.158] | 0.70 | 0.08 |
| S4 | 87 | −0.039 | 20 | 0.350 | 35 | 0.035 | −0.015 | 0.443 | [−0.213, 0.283] | 0.77 | 0.06 |

### Group C — SPY, QQQ, IWM, DIA (traded ETFs, not proxies for the indices)

| rule | dev N | dev mean | val N | val mean | test N | test mean | test @0.10 | p | 90% interval | T1 | T3 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S0 (control) | 303 | −0.152 | 100 | −0.130 | 99 | 0.005 | −0.045 | 0.376 | [−0.101, 0.082] | 0.73 | 0.09 |
| S1 | 303 | −0.060 | 100 | −0.250 | 99 | −0.105 | −0.155 | 0.595 | [−0.397, 0.032] | 0.66 | 0.06 |
| S2 | 181 | −0.239 | 66 | −0.231 | 62 | 0.036 | −0.014 | 0.276 | [−0.148, 0.184] | 0.71 | 0.06 |
| S3 | 192 | −0.048 | 75 | −0.197 | 70 | −0.068 | −0.118 | 0.516 | [−0.382, 0.150] | 0.67 | 0.06 |
| S4 | 41 | −0.221 | 13 | 0.027 | 19 | 0.003 | −0.047 | 0.384 | [−0.550, 0.283] | 0.74 | 0.05 |

## Family test (Holm, α = 0.05, 12 hypotheses S1–S4 × A, B, C)

- **Raw p, smallest first:** B-S1 0.032, B-S2 0.194, B-S3 0.204, C-S2 0.276, C-S4 0.384, B-S4 0.443,
  C-S3 0.516, A-S3 0.565, A-S4 0.587, C-S1 0.595, A-S2 0.857, A-S1 0.941.
- **First Holm step.** 0.032 is above 0.05 / 12 = 0.0042, so Holm rejects nothing. The Holm-adjusted p of
  B-S1 is 12 × 0.032 = 0.384; every other adjusted p is 1.000.

## Control check (§5)

§5 says S0 should come out near −cost, and that a clearly positive S0 means a defect or a drift bias, in
which case the verdicts are flagged and not issued. §5 gives no numeric threshold, so the check is stated
here in full:

| group | dev S0 | val S0 | test S0 | test p | 90% interval |
|---|---|---|---|---|---|
| A | −0.103 | −0.090 | +0.030 | 0.377 | [−0.130, 0.190] |
| B | −0.058 | −0.149 | +0.081 | 0.216 | [−0.033, 0.242] |
| C | −0.152 | −0.130 | +0.005 | 0.376 | [−0.101, 0.082] |

S0 is negative in development and validation in every group. In the test split it is above zero in all
three, but every 90% interval contains zero and every p is at least 0.2. S0 is therefore not clearly
positive, and the verdicts below are issued.

## Verdicts (§8)

| | S1 | S2 | S3 | S4 |
|---|---|---|---|---|
| A (SPX, NDX) | INSUFFICIENT (50 trades) | INSUFFICIENT (34) | INSUFFICIENT (33) | INSUFFICIENT (8) |
| B (leaders) | **FAIL** (185: Holm p 0.384; validation −0.048) | INSUFFICIENT (99) | **FAIL** (119: Holm p 1.000) | INSUFFICIENT (35) |
| C (index ETFs) | INSUFFICIENT (99) | INSUFFICIENT (62) | INSUFFICIENT (70) | INSUFFICIENT (19) |

C-S1 and B-S2 have 99 test trades. The threshold is 100, and nothing is rounded. With one trade per symbol
and session at most, group C can reach at most 100 test trades (4 symbols × 25 sessions) and group A at most
50, so neither group can in practice pass the 100-trade threshold on this history.

## What this does and does not show

- **Signals with no evidence of an edge.** None of the four rules shows an edge in the underlying's move
  after costs that survives the family test. The indicator's zones are signals with no out-of-sample support.
- **Opening-range breakout on the indices.** S1 on SPX/NDX has a test mean of −0.33 R, with a 90% interval
  entirely below zero (−0.69 to −0.09). This is not a family verdict, because the sample is under 100 trades.
- **Rules versus the random control.** On the leaders, none of S1–S3 beats the random-direction control S0
  in the test split (S0 +0.081, S1 +0.069). S0 itself is not distinguishable from zero (see the control
  check), so this says only that the rules do not beat a random direction; it is not a finding of drift.
- **Bootstrap caveat.** For B-S1 the 90% interval includes zero although the recentred p is 0.032. The
  registered moving-block bootstrap is not circular, so it under-samples the first and last four test
  sessions, and its distribution is not centred on the sample mean. Here it sits below the mean (the interval
  is centred near +0.01, the mean is +0.069), and the p is recentred on the sample mean, so 0.032 is if
  anything too small: the FAIL holds more firmly. The rule was applied as registered.
- **Sample size.** The history served was 130 sessions. With a test split of 25 sessions, group A can reach at
  most 50 trades, and group C can reach 100 only if every symbol trades in every session. A larger sample
  needs more history, which is not bought.

## Deviation from the protocol: runs not made

§6 requires the per-fold report and §7 the delay results; §9 allows waiting only when the quota has run out.
The quota had not run out: the platform reported that more than half of the daily tool-call quota was used.
The runs below were skipped, and that was decided **after** the d = 0 results had been seen.

| run | status | effect |
|---|---|---|
| Delays d = 27, 16, 1/5 (A, C, B) | Deviation from §7/§9, pending | No §8 verdict depends on them: a delay result can only block a PASS, there is none, and both FAILs already fail Holm. |
| Walk-forward folds (A, C, B) | Deviation from §6/§9, pending | Descriptive only (§6); no verdict depends on them. |

Both are to be run on a later day with the script at commit 246f044, unchanged, and reported here.

## Effect on the indicator

`tradingview/ghazi_radar_pro_omega.pine` now reads each rule's status from this table, by the chart's group:

| group | symbols | S1 and S3 | S2 and S4 |
|---|---|---|---|
| A | SPX/NDX | "عينة الاختبار غير كافية" | "عينة الاختبار غير كافية" |
| B | the 8 leaders | "فشلت في الاختبار خارج العينة" | "عينة الاختبار غير كافية" |
| C | AMEX:SPY, NASDAQ:QQQ, AMEX:IWM, AMEX:DIA (the tested listings only) | "عينة الاختبار غير كافية" | "عينة الاختبار غير كافية" |

- Any other symbol reads "لم تُختبر خارج العينة بعد", including another venue's chart of the same fund.
- The same value is in every alert's `research_status` field.
- The version at commit 4d2838d was validated on the platform (`validate-pine-script`: valid, no errors or
  warnings). The later restriction of group C to the tested listings changes one expression and has not been
  validated on the platform yet; it will be with the pending runs. Nothing was saved to the account.
