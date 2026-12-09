# SPX 0DTE gamma: the quality gate fails on the OI date (measured 2026-12-09)

**Finding.**
- The SPXW gamma gate fails because every contract's open interest is one session older than the gate allows.
  It does not fail on quotes.
- With the current provider this holds through the whole session, so the gate cannot pass.
- The gate is right to refuse. Nothing was relaxed.

## Evidence (public logs, counts only)

**Gate counts.** In-session `options-hunter` runs on main, 2026-12-09. SPXW, 0DTE, contracts within ±5 % of the
implied forward. Counts come from `gamma_gate` in the public log line, added for item #47.

| Run | UTC | Eligible | Valid | Missing OI | Stale OI | No gamma | Coverage |
|---|---|---|---|---|---|---|---|
| 48334568549 | 15:18 | 290 | 0 | 9 | 281 | 0 | 0.0 |
| 48350669695 | 16:34 | 290 | 0 | 9 | 281 | 0 | 0.0 |
| 48369014542 | 18:02 | 290 | 0 | 8 | 282 | 0 | 0.0 |
| 48386806492 | 19:30 | 286 | 0 | 11 | 275 | 0 | 0.0 |
| 48399233680 | 20:34 | 288 | 0 | 11 | 277 | 0 | 0.0 |

- Every eligible contract had either no OI or OI with a date other than the prior session.
- "No gamma" is 0 because a contract with stale OI is set aside before its quote is checked. So the earlier
  hypothesis, that far strikes lack two-sided quotes (`docs/omega/PHASE2_2026-12-08.md`), is **untested**,
  not disproven.

**Provider OI date.** The inventory probe prints dates and counts only.

| Probe run | Checked (UTC) | Session D | Gate expects (D−1) | Provider's OI date |
|---|---|---|---|---|
| 48004170678 | 12-08 07:0x | 12-08 | 12-07 | 12-04 (SPXW and SPY) |
| 48407328706 | 12-09 21:17 | 12-09 | 12-08 | 12-07 (SPXW and SPY) |

- On both days the newest OI the provider lists is dated D−2: one session older than the gate expects.
- SPY, the control, shows the same date, so this is the provider's timing, not something specific to SPXW.
- 12-09 is the first day on which this is measured both in the session and after the close.
- NDXP: the provider lists 0 NDXP contracts against 4,752 snapshots, so the status stays `NO_CONTRACT_INVENTORY`,
  as documented. QQQ is not substituted.

## What it means

- Exposure built on D−2 open interest leaves out every position opened or closed in session D−1. For today's
  0DTE series, D−1 was its 1DTE session.
- The same D−2 open interest is in the Vol/OI ratio that the activity rules use (production, H-C1, H-C2). That
  ratio was already context only, never proof of opening. The lag makes it weaker: today's volume is divided by
  OI that is two sessions old.

## Options (owner decision; nothing changed)

1. **Keep the gate (recommended).**
   - SPX gamma stays `INSUFFICIENT_EVIDENCE:CHAIN_OR_OI_QUALITY`.
   - The gate counts in every run show at once if the provider's OI date catches up.
2. **Accept D−2 open interest with a visible label.**
   - Each display would read "OI dated <date>, one session older than standard".
   - This needs a separate PR with tests.
   - Levels built this way are not comparable to standard gamma exposure and must not be presented as such.
3. **Another lawful OI source dated D−1.**
   - OCC publishes daily open interest, but its terms for automated use have not been reviewed.
   - It stays BLOCKED until they are.
