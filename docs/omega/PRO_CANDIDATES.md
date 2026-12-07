# PRO candidates — tested, compared, decided (2026-12-07)

Tasking: `GHAZI_OMEGA_PRO_DEVELOPMENT.md` §2.3 and P2 ("test talipp, River, QuantLib/Hypothesis first, by
provable gaps"). The 19 earlier repositories and their statuses are in `docs/OMEGA_INTEGRATION_STATUS.md`; this
file adds only what was run in batch 3.

## Isolation
Every external package ran in a separate venv, in a process with:
- an empty environment (`env -i`: no tokens or keys);
- no network (`unshare -rn`: a new network namespace);
- isolated-mode Python (`-I`).

Installs were wheels only (`--only-binary=:all:`), so no package build code ran. Identity and licence come
from the installed wheel's metadata:

| Package | Version | Licence (wheel metadata) | Upstream |
|---|---|---|---|
| QuantLib | 1.44 | BSD-3-Clause | quantlib.org (lballabio/QuantLib SWIG wheels) |
| hypothesis | 6.170.32 | MPL-2.0 | hypothesis.works (HypothesisWorks/hypothesis) |
| talipp | 2.7.0 | MIT (classifier; LICENSE file shipped) | github.com/nardew/talipp |

No market data was used: every input is a synthetic grid, generated text, or a seeded random walk.

## Results

### QuantLib — independent oracle for Black-76 (gap found: Black-76 had only self-consistency tests)
- **The gap.** `options_radar/black76.py` (SPXW/NDXP model Greeks on the implied forward, used by the options
  digest and `spx_runtime`) was tested only for put-call parity and IV round trip. Greeks against a second
  implementation were checked only for the Black-Scholes engine (`tests/test_greeks_reference.py`, blackscholes
  and py_vollib).
- **The grid (1,680 cases).**
  - F ∈ {5000, 6000, 7690}, K/F ∈ {0.90 … 1.10}.
  - T from 6 hours to 6 months, σ ∈ {8%, 15%, 30%, 60%}, r ∈ {0, 4.5%}, calls and puts.
- **Comparison.** QuantLib `blackFormula`, `BlackCalculator` and `blackFormulaImpliedStdDev`. Theta uses a
  Richardson-extrapolated difference on QuantLib prices.
- **Result.**
  - Price: absolute error ≤ 1.4e-12.
  - The 1,216 quotable cases (premium and time value ≥ $0.05) were all solved, and IV, delta, gamma, vega and
    theta all agree within half a unit of their rounding.
  - The 27 IV mismatches all have premiums below any tick (around 1e-10), where no quote can exist.
  - Gamma is rounded to 6 decimals, so its relative error is at most 5e-7/gamma:
    - 1.9% at the smallest compared gamma (about 1e-5);
    - about 0.4% at the smallest ATM gamma in the grid (6 months, σ 60%);
    - at most 0.06% for ATM strikes up to 3 days.
  - `spx_runtime` uses the stored gamma only to keep strikes (a gamma that rounds to 0 is below 5e-7). The flip
    is a full revaluation in `gamma_sweep`.
- **Decision.** Not a runtime dependency. Six QuantLib-computed cases were frozen into
  `tests/test_black76.py::test_greeks_match_quantlib_reference`; the premium there is QuantLib's, not ours.
- **Mutation check.** With gamma divided by the strike instead of the forward, the test fails.

### Hypothesis — property tests of the Telegram message model (no defect found)
- **Target.** `options_radar/tg_message.to_html` / `to_rich` on arbitrary Unicode, plus
  `< > & <script> </b> &amp;`, RLM/LRM/RLO marks, newlines and emoji.
- **Volume.** 1,500 examples per property, plus 400 large messages built from repeated text, because Hypothesis
  caps its own input near 8 KB.
- **Properties.**
  - Every HTML page is ≤ 4,096 characters and passes `check_html`.
  - No raw `<script` appears.
  - Every page of a split message carries «صفحة i/n».
  - Every card subject survives the split.
  - Rich HTML is ≤ 32,768 characters, or the documented `ValueError` is raised.
- **Coverage observed.**
  - 385 oversize single blocks were refused with the documented error.
  - 337 rich messages over the limit were refused.
  - Splits went up to 8 pages.
- **Findings.** None.
- **Decision.** Not added to CI: no defect to pin, and it would be a new dev dependency (MPL-2.0 is file-level
  copyleft; we would not modify its files). Re-run when the model changes.

### talipp — incremental indicators (no gap)
- **Agreement with `daily_plan.ema/atr` on 600 seeded bars.**
  - After warm-up: EMA20 identical, EMA50 within 1.9e-9 relative, ATR14 identical.
  - The only difference is the seed: ours starts from the first close, talipp from the SMA of the first `span`.
    The earlier pandas-ta-classic parity work covers that.
- **Cost.** A full batch recompute (EMA20 + EMA50 + ATR14 on 600 bars) costs 147 µs per run; one talipp
  add+remove costs 0.8 µs.
- **Decision.** Not integrated. At our schedule (minutes) the batch recompute on completed bars is free and
  stateless, and an incremental state could drift.

### Not run in this batch (with reason)
- **River (drift / online anomalies).** No gap has been proven yet. A causal check needs intraday series whose
  storage right is unproven: the Alpaca option history has no bid/ask, see the P2 rights probe. Shadow-only
  when a stored, lawful series exists.
- **Lighthouse.** Not run. The P1 audit used Playwright and axe-core on five widths, and the runner UX suite
  passed 37/37 tasks.
- **KLineChart, ECharts, OpenAlgo Charts.** Not compared. Lightweight Charts already serves the public chart,
  and no chart defect was found in the P1 audit.
- **Framework7, Ionic.** Not needed. The five-tab shell was built on the existing vanilla code with no new
  runtime.
- **Workbox.** The existing service worker caches only the public shell; no private data. No change needed.
- **mlfinpy, bt, Qlib, PyBroker, vectorbt.** Not run:
  - PyBroker and vectorbt show a Commons Clause.
  - The others serve backtests that stay BLOCKED without an authorized bid/ask history.
