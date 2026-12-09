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

**Grid.** 3,024 cases:
- forwards 450, 6,000 and 21,000; K/F from 0.90 to 1.10;
- 1 hour to 30 days; σ from 0.08 to 0.60; rate 0 or 4.5 %; calls and puts.
- The premium is py_vollib's price, so our solver must recover σ from a price it did not compute.

| Check | Result |
|---|---|
| Price | Identical to 5.5e-12 on all 3,024 |
| Compared (both solve σ) | 2,154 |
| Delta, gamma, vega, theta | Within the output rounding everywhere: max differences 5.0e-5, 5.0e-7, 5.0e-5, 5.0e-5 |
| σ beyond rounding | 24 cases, max 0.024, all where the price barely depends on σ. The Greeks still agree within rounding. |
| py_vollib solves, we refuse | 348. **Every one** is in the money with time value under 0.05, one SPXW tick. A quote cannot carry a volatility there, so refusing (`NO_IMPLIED_VOL`, delta left empty) is the correct fail-closed answer. |
| We solve, py_vollib refuses | 0 |
| Premium under 1e-4 (not quotable) | 522, skipped |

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
- A test pins the fail-closed refusal below one tick.

## 2. Activity selectivity: no external project replaces the measurement

- The open "unusual options activity" projects screened earlier compare volume with open interest or with a
  history the owner may not store. Unusual Volume Detector and unusualvolume are references only. optionlab is
  GPL-3.0 and optopsy AGPL-3.0, and neither is integrated.
- None can be run on our data without storing quotes, which is still BLOCKED.
- What was adopted is a method, peer-relative baselines, implemented in our code as shadows H-C1 and H-C2. It
  is measured in the public log as counts and pre-registered in `docs/omega/WALL_STREET_DIAGNOSIS_2026-12-08.md` §4.

## 3. Structure (breakout, retest, invalidation) and multi-timeframe

- smart-money-concepts (MIT) is already integrated in `options_radar/open_source_research.py`, with the
  confirmation lag its swings need.
- PRO Ω uses its own pre-registered rules (`docs/omega/PRO_OMEGA_PREREG_2026-12-09.md`) so that the test is
  of our rules, not of a library's defaults.
- Community Pine scripts were **NOT_RUN**:
  - tradingview.com is not resolvable from this environment;
  - the MCP's script search draws on the owner's free daily quota, which is kept for the PRO Ω test;
  - NFEXY and Mansa are excluded from formula extraction by the owner's rule.

## 4. Status

| Item | Status |
|---|---|
| py_vollib differential (3,024 cases) | RUN in an isolated sandbox; results above |
| Reference vectors and fail-closed test | TESTED (`tests/test_black76.py`, 8 passed) |
| New runtime dependency | None |
| Community Pine study | NOT_RUN (reasons above) |
