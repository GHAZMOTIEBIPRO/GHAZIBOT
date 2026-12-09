# External projects: what was checked this round and what was adopted (2026-12-09)

Earlier rounds screened more than 100 projects with license metadata:
- `docs/OSS_REEVALUATION_2026-10-20.md` and `docs/OSS_SELECTION_2026-10-29.md`;
- `docs/GITHUB_WEEKLY_INTEGRATION_20261022.md` and `docs/TELEGRAM_MARKET_BOTS_SMC_RESEARCH_2026-10-31.md`;
- `docs/OMEGA_INTEGRATION_STATUS.md`.

This round is not another listing. It asks one question per gap the owner named: does an external project do
something better than our code? It is answered with a test, not a README.

## 1. Model Greeks for SPXW / NDXP: py_vollib 1.0.1 (MIT), differential test

**Why now.**
- Index weeklies get model Greeks from `options_radar/black76.py` on the parity forward.
- Those deltas now set the |delta| peer bands of the activity shadows H-C1 and H-C2.
- The earlier cross-check against Cboe's published gamma is gone, because automated Cboe collection stays
  disabled. The only remaining check was the six QuantLib vectors in `tests/test_black76.py`.

**Isolation (owner rule: no secrets, no network for external code).**
- py_vollib 1.0.1 and py_lets_be_rational 1.0.1 were installed from PyPI into a separate venv.
- The check ran with `env -i` (an empty environment, so no token or key), `unshare -n` (a network namespace
  with no interface) and `python -I`.
- Our module was loaded from a copy. Only synthetic inputs were used, with no market data.

**Grid.** 3,024 cases = 3 × 9 × 7 × 4 × 2 × 2, every combination of:
- forward: 450, 6,000, 21,000;
- K/F: 0.90, 0.95, 0.98, 0.995, 1.0, 1.005, 1.02, 1.05, 1.10 (strike rounded to cents);
- time: 1, 3 and 6.5 hours, 1, 3, 7 and 30 days (365-day year);
- σ: 0.08, 0.15, 0.30, 0.60; rate: 0 or 4.5 %; call and put.
- The premium is py_vollib's price, so our solver must recover σ from a price it did not compute.
- A Greek counts as different only beyond half its output rounding unit.
- **This was a one-off run.** The harness imports py_vollib, which is not a dependency, so it is not committed.
  The grid above and the isolation command are enough to rerun it.

| Check | Result |
|---|---|
| Price | Identical to 5.5e-12 on all 3,024 |
| Compared (both solve σ) | 2,154 |
| Delta, gamma, vega, theta | Within the output rounding everywhere: max differences 5.0e-5, 5.0e-7, 5.0e-5, 5.0e-5 |
| σ beyond rounding | 24 cases, max 0.024, all where the price barely depends on σ. The Greeks still agree within rounding. |
| We refuse, py_vollib returns σ = 0 | 348. All are in the money with almost no time value. py_vollib's answer is **σ = 0 in all 348** (rerun in the same sandbox), which is not a recovered volatility, so there is no real disagreement. We refuse because the premium is not above intrinsic in floating point, or is below the price at the solver's 0.5 % floor. This is the no-arbitrage check, **not** a tick threshold (see the limitation below). |
| We solve, py_vollib refuses | 0 |
| Premium under 1e-4 (not quotable) | 522, skipped |

**Known limitation (found by the independent review, open, not changed here).**
- `black76.implied_vol` has no time-value threshold.
- With a small positive time value it still returns OK. The review reproduced time values from 1e-9 to 0.049
  giving σ anywhere from 0.03 to 0.94, at K 5700 / 3 hours, 5940 / 1 day and 5880 / 3 days on F 6000.
- Such a σ is noise. The time value is below one quoted tick: SPXW ticks are 0.05 under a 3.00 premium and
  0.10 from 3.00 up, and deep in-the-money premiums are far above 3.00.
- Effect on our outputs:
  - Delta stays close to ±1 there, so the |delta| peer bands barely move.
  - The IV and gamma of those rows are unreliable.
- A threshold is **not** added in this PR, because it would also change the SPX gamma gate's coverage:
  - Deep in-the-money 0DTE strikes sit inside its ±5 % band.
  - Refused rows count against coverage.
  - The gate currently fails on stale OI anyway, so the effect cannot be measured yet.
  - Conversely, once OI is current these sub-tick rows count as valid today, which slightly overstates coverage.
- Proposed rule, for a separate PR with measured coverage: refuse σ when the time value is below half the
  quoted spread.

**Maintenance finding.**
- py_lets_be_rational 1.0.1 does not import on this Python 3.13: it reads `DBL_MIN`/`DBL_MAX` from CPython's
  private `_testcapi`.
- The check used a shim with the same constants from `sys.float_info`.
- The library's last release is 1.0.1, so `requirements-research.txt` would not install a working copy here
  without that shim.

**Decision.**
- Keep `black76.py` and add no runtime dependency.
- The values (not code) of eight py_vollib cases are now a second oracle in `tests/test_black76.py`. They cover
  what the QuantLib set lacks: 3-hour 0DTE and an NDX-level forward.
- A test pins the refusal of a premium with no time value left (the intrinsic check). It does not claim a
  tick threshold; that is the open limitation above.

## 2. Activity selectivity: no external project replaces the measurement

- The open "unusual options activity" projects screened earlier compare volume with open interest or with a
  history the owner may not store. Unusual Volume Detector and unusualvolume are references only. optionlab is
  GPL-3.0 and optopsy AGPL-3.0, and neither is integrated.
- None can be run on our data without storing quotes, which is still BLOCKED.
- What was adopted is a method, peer-relative baselines, implemented in our code as shadows H-C1 and H-C2 (H-C2 in #512). It
  is measured in the public log as counts and pre-registered in `docs/omega/WALL_STREET_DIAGNOSIS_2026-12-08.md` §4.

## 3. Structure (breakout, retest, invalidation) and multi-timeframe

- smart-money-concepts (MIT) is already integrated in `options_radar/open_source_research.py`, with the
  confirmation lag its swings need.
- PRO Ω uses its own pre-registered rules so that the test is of our rules, not of a library's defaults.
  The protocol, `docs/omega/PRO_OMEGA_PREREG_2026-12-09.md`, is on draft PR #510 and **not yet on main**.
- Community Pine scripts were **NOT_RUN**:
  - tradingview.com is not resolvable from this environment;
  - the MCP's script search draws on the owner's free daily quota, which is kept for the PRO Ω test;
  - NFEXY and Mansa are excluded from formula extraction by the owner's rule.

## 4. Status

| Item | Status |
|---|---|
| py_vollib differential (3,024 cases) | RUN in an isolated sandbox; results above |
| Reference vectors and the at-intrinsic refusal test | TESTED (`tests/test_black76.py`, 8 passed) |
| Time-value threshold for σ | OPEN: limitation recorded above, no code change |
| New runtime dependency | None |
| Community Pine study | NOT_RUN (reasons above) |
