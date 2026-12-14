# GHAZI Ω Wall Street mandate: diagnosis and run 1 (2026-12-08)

- **Mandate:** `GHAZI_WALL_STREET_OMEGA_MASTER_PROMPT_1.md`.
- **Base:** main `f8598be`.
- **Mode:** PAPER ONLY / LIVE DISABLED.
- **Evidence rule:** observed results are marked *observed*, and inferences are marked *inferred*.

## 1. The four prior observations, checked

| Observation (12-07 report) | Finding | Evidence |
|---|---|---|
| 59,386 scanned, 41,870 screenable, 978 in budget, 690 active | **The counters are sound. The classifier is not selective.** Each figure is a count of unique contracts within one run, not repeated sightings. Snapshots are keyed by OCC symbol per chain, and GOOG and GOOGL are separate chains. But 690 of 978 contracts (70 %) were labelled "active". See §4. | `options_radar/budget_screen.py` funnel; hunter run 47913169023 *observed*: contracts_seen 59,386, unique_two_sided 49,995 |
| SPX/NDX gamma not computed: "contract pages incomplete" | **Root cause proven. Pagination was never the problem.** SPX and NDX have separate causes. See §2. | probe run 48004170678 *observed* |
| 27-minute delay between confirmation and the session update | **Structural, and measured.** A 16-minute data-delay floor, plus waiting for the next run (0–11.4 min), plus run time (about 1 min). See §3. | run metadata, 3 sessions *observed* |
| High activity is not early detection | **Agreed.** No outcome is recorded for any flagged contract, because options quote history is not authorized. So precision and recall of early detection are **NOT VERIFIED**. | §4, §6 |

## 2. P0-A: SPX/NDX gamma

The probe is `scripts/probe_realtime_entitlements.py` → `contracts_inventory`. It prints counts, roots, underlyings and OI dates only. Results for run 48004170678:

| Root | Snapshots (indicative) | Trading API contracts by `underlying_symbols=<root>` | by `root_symbol=<root>` | by `underlying_symbols=<index>` |
|---|---|---|---|---|
| SPXW | 3,908 (4 pages, complete) | **0** (HTTP 200) | 3,388; 2,750 with OI; underlying `SPX` | 3,388 (same set) |
| NDXP | 5,354 (6 pages, complete) | HTTP 422 "invalid underlying symbols" | 0 | HTTP 422 for `NDX` |
| SPY (control) | 2,390 | 2,044 | 2,044 | n/a |

**Cause (SPX).**
- The hunter asked for SPXW contracts by `underlying_symbols=SPXW`.
- The provider lists them under the underlying `SPX`, so the inventory came back empty, `contracts_complete` stayed False, and gamma said "pages incomplete".
- Every SPXW row also had no OI, which is part of why `with_open_interest` covered only 26,113 of 49,995 rows.

**Cause (NDX).** The provider publishes no contract inventory for NDXP under any filter. That is a provider gap, not pagination.

**Fix.**
- `run_options_hunter.open_interest` selects index weeklies by `root_symbol` and keeps `underlying_symbols` for equities and ETFs.
- A complete but empty inventory is recorded as `contracts_empty`.
- `spx_runtime.context` now names it `NO_CONTRACT_INVENTORY`, worded in Arabic as "the provider publishes no contract list and no OI for this index", rather than "pages incomplete".
- No gate was relaxed: SPX gamma still needs fresh parity legs, an OI date equal to the prior session, and a consistent inventory.

**Verified on the runner after the fix** (probe runs 48005918275 and 48006374971, which run the hunter's own code):
- SPXW: `contracts_complete` is True, and 3,336 of 3,908 snapshots match a contract. All 572 unmatched snapshots expire on 2026-12-07, an already settled expiry that the snapshot endpoint still lists. Every live expiry matches fully.
- NDXP: `contracts_empty` is True.
- SPY (control): unchanged.
- In the hunter dry run 48005836244, OI-bearing rows rose to 29,476 (12-07: 26,113).

**Not proven yet.**
- At probe time (06:40 UTC) the OI date was 2026-12-04, one session behind 12-07, for SPXW and for SPY alike.
- If the provider's OI date has not moved by the time of a scheduled digest, the gate holds gamma at `CHAIN_OR_OI_QUALITY`. That is the correct outcome, not a defect.
- That 06:40Z reading predates the normal publication of the prior session's OI, so it shows no lag by itself.
- **Measured 2026-12-09** (`docs/omega/SPX_GAMMA_OI_DATE_2026-12-09.md`):
  - In all 5 in-session runs, every contract that had OI failed the date check.
  - After the close, the newest OI was still dated D−2, which fits a provider lag of one session.
  - The gate counts in each run re-check this.
- Runtime check: the hunter's public log now carries `gamma: {SPXW: status:reason, NDXP: status:reason}`.

**RUNTIME VERIFIED, 2026-12-08 in session** (orchestrator-dispatched digest on main, run 48091745858, started
15:17Z = 10:17 New York, digest DELIVERED; public log line, counts only):
- SPXW: `INSUFFICIENT_EVIDENCE:CHAIN_OR_OI_QUALITY`. The pagination failure did not recur: the chain reached the
  quality gate. Which part of the gate failed (coverage, missing OI or stale OI) is not in that log line; the gate's
  counts are logged once that change is merged (PHASE2 §8), so a later session says which.
- NDXP: `INSUFFICIENT_EVIDENCE:NO_CONTRACT_INVENTORY`, as expected.
- `coverage.with_open_interest`: 28,855 of 58,934 contracts seen.
- `budget_funnel`: 58,934 scanned → 49,967 two-sided → 40,992 screenable → 979 in budget → 662 with activity.
- `activity_shadow`: present (production 662 active, shadow 511, overlap 506; PHASE2 §8).

**NDX.** GEX, walls and the flip stay **UNAVAILABLE**: no OI source is authorized. NDX is never substituted with QQQ. A QQQ proxy would have to be labelled as a different instrument, and none is shown.

## 3. P0-B: latency (session tracker)

**What was measured.**
- The data is GitHub run metadata only (`created_at`, `run_started_at`, `updated_at` of `session-tracker.yml`). Message times are owner-private and are not stored.
- The lag is computed for every 5-minute bucket close T in the regular session. It runs from T to the end of the first run that starts at or after T + 16 min.

| Session | Successful runs | Gap between starts p50 / p95 / max | Queue p95 | Run time p50 / p95 | **Bucket close → send p50 / p95 / max** |
|---|---|---|---|---|---|
| 2026-12-03 | 44 | 11.6 / 12.5 / 12.8 min | 0.0 | — | 23.0 / 28.2 / 29.4 min |
| 2026-12-04 | 44 | 11.4 / 12.2 / 12.3 min | 0.0 | — | 22.5 / 27.7 / 28.8 min |
| 2026-12-07 | 43 | 11.4 / 12.4 / 23.9 min | 0.0 | 0.9 / 1.2 min | 23.2 / 29.8 / 39.8 min |

**Decomposition** (*observed* + *inferred*):
1. **Data floor: 16 min.** Alpaca SIP history on the owner's plan is at least 15 minutes old, so the tracker uses completed bars that are at least 16 minutes old (`run_window.data_horizon`).
2. **Cadence wait: 0–11.4 min.** The orchestrator dispatches the tracker when its last run is more than 9 minutes old. Its passes are about 5.7 minutes apart, so runs land about 11.4 minutes apart.
3. **Run: about 1 min.**
4. **Queue: 0.**

The "27 minutes" sits at p95 of this structure. **No provider or service fault was found.**

The slot markers on bot-state (12-07) match the design:

| Slot | Sent | Window opens |
|---|---|---|
| EARLY | 08:32 | 08:30 |
| FINAL | 09:02 | 09:00 |
| OPENING | 10:04 | 10:01 |
| LASTHOUR | 15:07 | 15:00 |
| POSTCLOSE | 16:27 | 16:20 |

**Change considered and rejected (round 2).**
- *The change:* dispatch the tracker on every orchestrator pass.
- *Expected effect:* the cadence wait p95 falls from about 11 to about 5.5 minutes.
- *Cost:* about 2× the runs (more than 40 extra runs per session). *Corrected in phase 2:* Actions minutes are free for public repositories, so the cost is load, not money: twice the requests on the shared Alpaca limit (200 requests/minute) and on the orchestrator.
- *Why rejected:* the repository's own pre-registered study records that the 16-minute delay already turns the best stage rule negative (`session_tracker.py`: V5 +0.004R → −0.074R with a 16-minute delay). Shaving minutes off the cadence does not change that verdict, and the added load is certain.

**The lever that would change the verdict is the data floor.** Real-time consolidated (SIP) data is a paid entitlement. That is the **owner's decision**; no subscription was added. The free alternative would be IEX real-time, a single venue. It needs its own pre-registered study before any switch, because RVOL on one venue is not RVOL on the tape.

## 4. P0-C: activity classifier selectivity (shadow, counts only)

**Baseline.**
- 690 of 978 in-budget contracts (70 %) were labelled active.
- *Inferred cause:* relative volume compares a contract with the median of **every traded strike** of its root, DTE bucket and type.
- Near-the-money contracts trade far more than the wings, so they clear the 2× and 5× thresholds by construction.
- Vol/OI ≥ 0.5 is also common on short-dated contracts late in the day.

**Hypothesis H-C1.**
- Compare volume with **peers in the same |delta| band** (edges 0.10, 0.25, 0.40, 0.60), within the same root, DTE bucket and type.
- Thresholds unchanged, Vol/OI rule unchanged.

**Measurement.**
- `budget_screen.activity_shadow` logs, for the same in-budget contracts, three things:
  - the production rule's active count by class and by trigger (Vol/OI vs volume);
  - the shadow rule's counts;
  - the overlap between the two.
- Counts only, in the public log.
- **Nothing is sent from the shadow, and production ranking is unchanged.**

**Acceptance criterion (fixed before seeing the data).** Switch only if **all** of these hold, and the switch still needs a separate PR:
1. The shadow is materially more selective on at least 3 sessions.
2. Its flags are mostly a subset of production's.
3. The trigger split shows which rule drives the 70 %.

Selectivity is not effectiveness. Effectiveness stays **NOT VERIFIED** until outcomes can be recorded (§6).

The SPXW inventory fix in §2 adds OI to SPXW rows. Vol/OI becomes available for those rows, and the rule ORs it in, so the SPXW active count may rise. The trigger split in the log shows it either way.

### 4a. Session 1 evidence for H-C1 (2026-12-08, options-hunter runs, public log, counts only)

| Run | In budget | Production active (share) | Production trigger vol_oi / volume | H-C1 active (share) | H-C1 trigger vol_oi / volume | H-C1 flags also in production |
|---|---|---|---|---|---|---|
| 48091745858 (15:17Z) | 979 | 662 (67.6 %) | 148 / 514 | 511 (52.2 %) | 183 / 328 | 506 / 511 |
| 48107399951 (16:33Z) | 1,057 | 762 (72.1 %) | 216 / 546 | 594 (56.2 %) | 267 / 327 | 590 / 594 |
| 48125244570 (18:01Z) | 1,102 | 807 (73.2 %) | 277 / 530 | 651 (59.1 %) | 323 / 328 | 649 / 651 |
| 48143900397 (19:35Z) | 1,090 | 819 (75.1 %) | 296 / 523 | 664 (60.9 %) | 349 / 315 | 661 / 664 |
| 48155275573 (20:34Z) | 1,139 | 849 (74.5 %) | 314 / 535 | 685 (60.1 %) | 372 / 313 | 682 / 685 |

- **Trigger split (criterion 3).** In production the relative-volume rule fires first in 63–78 % of the flags.
  Under H-C1 the volume trigger stays between 313 and 328 per run. Its Vol/OI trigger grows over the day (183 → 372) and
  is the larger half from 19:35Z on.
- **Subset (criterion 2).** 99.0–99.7 % of H-C1 flags are also production flags.
- **Selectivity (criterion 1).** H-C1 cuts the active share by 14–16 points, but it still labels more than half
  of the in-budget contracts active. "Materially more selective" was not quantified in the pre-registration, so
  this session is reported, not scored. One session of three: **no switch**.
- *Inferred:* the Vol/OI floor (0.5 / 1.5) is fixed while day volume accumulates against the prior day's open
  interest, so late in the day a short-dated contract clears it without standing out from its peers.

### 4a-2. Session 2 evidence for H-C1 (2026-12-09, same source and method)

| Run | In budget | Production active (share) | Production trigger vol_oi / volume | H-C1 active (share) | H-C1 trigger vol_oi / volume | H-C1 flags also in production |
|---|---|---|---|---|---|---|
| 48334568549 (15:18Z) | 1,027 | 639 (62.2 %) | 122 / 517 | 481 (46.8 %) | 153 / 328 | 478 / 481 |
| 48350669695 (16:34Z) | 1,089 | 727 (66.8 %) | 185 / 542 | 574 (52.7 %) | 230 / 344 | 573 / 574 |
| 48369014542 (18:02Z) | 1,146 | 775 (67.6 %) | 244 / 531 | 632 (55.1 %) | 296 / 336 | 628 / 632 |
| 48386806492 (19:30Z) | 947 | 716 (75.6 %) | 234 / 482 | 565 (59.7 %) | 277 / 288 | 565 / 565 |
| 48399233680 (20:34Z) | 938 | 740 (78.9 %) | 282 / 458 | 609 (64.9 %) | 334 / 275 | 607 / 609 |

- The pattern repeats session 1:
  - H-C1 cuts the active share by 12.5–15.9 points.
  - 99.4–100 % of its flags are also production flags.
  - It still labels 47–65 % of the in-budget contracts active, rising through the day.
  - In production the volume rule fires first in 62–81 % of the flags.
  - Under H-C1 the Vol/OI trigger rises from 153 to 334, dipping from 296 to 277 at 19:30Z, and is the larger
    half at 20:34Z.
- This is two sessions of three for H-C1, reported, not scored: its criterion 1 has no number. **No switch.**
- New since session 1 (`docs/omega/SPX_GAMMA_OI_DATE_2026-12-09.md`): on 12-09 the provider's open interest was not
  dated the prior session. After the close it was dated two sessions back. This fits the inferred cause above. The Vol/OI floor is compared
  with today's volume over even older OI.
- H-C2 (§4b), whose criteria are numeric, was merged after this session's close (#512). Its evaluation sessions
  therefore start on 2026-12-10.

### 4b. H-C2, pre-registered 2026-12-09 before that day's session (fixed before any H-C2 count exists)

**Rule (shadow only, `shadow_peer_band_voi` in the log).**
- H-C1's volume rule is unchanged.
- The Vol/OI rule fires only when the absolute floor holds **and** the contract's Vol/OI is at least
  2 × (`VOI_PEER_MULTIPLE`) the median Vol/OI of its peers.
- Peers are the traded contracts with a known Vol/OI under the same peer key: root, DTE bucket, type and |delta| band.
  The contract itself is one of them, as in H-C1's volume median. So a contract alone in its band never fires
  (it would need twice its own ratio), and with one peer it fires only when that peer's rounded Vol/OI is 0.
  This is accepted as conservative.
- With no peer median, the Vol/OI rule does not fire. A median of exactly 0 is a median: Vol/OI is rounded to
  3 decimals, so a high-OI band can have one.

**Also logged for every rule (counts only).** `before_move`: flags raised while the underlying is within
0.3 % of its prior close and the mid is at most 1.25 × the contract's prior close. This is the paper session's
S5 predicate, `paper_session.not_moved_yet`. It measures how early the flags come, not whether they work.

**Evaluation data.**
- The first three regular sessions on or after 2026-12-09 with at least three in-session options-hunter runs
  that log `shadow_peer_band_voi`.
- Only those runs count. Runs from before the merge carry no H-C2 block and are left out. A session with fewer
  than three such runs does not qualify.
- The 2026-12-08 data above designed H-C2 and is excluded.

**Acceptance (all must hold, every evaluated session):**
1. The median over the session's runs of H-C2 active / in budget is ≤ 0.40.
2. The median over runs of (production share − H-C2 share) is ≥ 0.20.
3. In every run, `also_in_production` / H-C2 active is ≥ 0.95. A run with no H-C2 flag meets this criterion,
   because none of its flags falls outside production.

**Verdicts.**
- **PASS:** all three criteria hold on all three sessions.
- **FAIL:** any criterion misses on any evaluated session.
- **INSUFFICIENT:** fewer than three qualifying sessions.

PASS only allows a separate PR that proposes the switch. Selectivity is still not effectiveness, which stays
**NOT VERIFIED** (see §6).

### 4c. Evaluation, 2026-12-10 and 2026-12-11 (written 2026-12-13)

**Data.** Every in-session options-hunter run on those days, from the `activity_shadow` block of the public log
(counts only). Each run logs `shadow_peer_band_voi`.
- 2026-12-10: 3 runs (48578651649, 48629059822, 48641573268); the 16:30Z and 18:00Z windows did not run.
- 2026-12-11: 5 runs (48811556359, 48826076506, 48842560770, 48859856720, 48870052362).

Both sessions qualify (at least three runs).

| Run (UTC) | In budget | Production active | H-C1 active | H-C2 active | H-C2 also in production | Production trigger vol_oi / volume | H-C2 trigger vol_oi / volume |
|---|---|---|---|---|---|---|---|
| 12-10 15:18 | 819 | 576 (70.3 %) | 453 (55.3 %) | 402 (49.1 %) | 401 | 137 / 439 | 110 / 292 |
| 12-10 19:31 | 990 | 681 (68.8 %) | 560 (56.6 %) | 448 (45.3 %) | 448 | 282 / 399 | 180 / 268 |
| 12-10 20:34 | 1,055 | 692 (65.6 %) | 576 (54.6 %) | 458 (43.4 %) | 457 | 289 / 403 | 183 / 275 |
| 12-11 15:15 | 833 | 544 (65.3 %) | 413 (49.6 %) | 395 (47.4 %) | 391 | 137 / 407 | 138 / 257 |
| 12-11 16:32 | 918 | 650 (70.8 %) | 522 (56.9 %) | 474 (51.6 %) | 473 | 176 / 474 | 164 / 310 |
| 12-11 18:00 | 991 | 711 (71.7 %) | 572 (57.7 %) | 492 (49.6 %) | 489 | 243 / 468 | 204 / 288 |
| 12-11 19:35 | 1,019 | 760 (74.6 %) | 609 (59.8 %) | 506 (49.7 %) | 505 | 292 / 468 | 222 / 284 |
| 12-11 20:33 | 910 | 701 (77.0 %) | 575 (63.2 %) | 463 (50.9 %) | 462 | 306 / 395 | 218 / 245 |

**H-C2, by the registered criteria:**

| Session | 1. median H-C2 share ≤ 0.40 | 2. median (production − H-C2) share ≥ 0.20 | 3. every run's subset ≥ 0.95 |
|---|---|---|---|
| 2026-12-10 | 0.453 — **miss** | 0.222 — holds | lowest 0.998 — holds |
| 2026-12-11 | 0.497 — **miss** | 0.221 — holds | lowest 0.990 — holds |

**Verdict: H-C2 FAIL**, issued after two of the three registered sessions. Criterion 1 misses on both evaluated
sessions. Under the registration one miss on any evaluated session is a FAIL, so a third session cannot change it.
H-C2 cuts the active share by about 22 points and stays almost entirely inside production. It still labels
43–52 % of the in-budget contracts active, against a registered ceiling of 40 %. **No switch.**

**H-C1, third session (2026-12-10), with 2026-12-11 added:**
- Active share 49.6–63.2 %, against 65.3–77.0 % for production; cut 11.0–15.7 points.
- 99.0–100 % of its flags are also production flags.
- Production's volume rule fires first in 56–76 % of the flags.
- Criterion 1 ("materially more selective") was registered without a number. Any threshold picked now would be
  picked after seeing three sessions, so H-C1 is **not scorable as registered**. **No switch.**
- Descriptively, H-C1 flags at least as many contracts as H-C2 in every run, so it cannot be more selective than a
  rule that already failed a 40 % ceiling.

**What this does not say.**
- Fewer flags are not better flags. Neither rule was tested against what the contracts did afterwards, so
  effectiveness stays **NOT VERIFIED** (§6) for production, H-C1 and H-C2 alike.
- `before_move` counts how many flags came before the underlying and the premium moved: H-C2 0–96 per run,
  production 0–142. It measures timing, not whether the flags worked.
- All three rules read Vol/OI over open interest dated two sessions back (`SPX_GAMMA_OI_DATE_2026-12-09.md`). Any
  later rule should be registered with that known.

## 5. P0-D: decision governance (`options_radar/decision_gate.py`)

A deterministic, paper-only gate, enforced in code rather than in prompt wording:

**Decision states and approvals.**
- States: DISCOVERED → WATCH → WAIT_TRIGGER → APPROVED_PAPER → PAPER_FILLED → CLOSED, plus the terminal states REJECTED, EXPIRED and CANCELLED. There is no way back.
- Required roles: DATA_GUARD, ANALYST, SKEPTIC and RISK. Each must be a **distinct actor**, and **the author can never approve its own decision**.
- Each approval binds the SHA-256 of the exact decision. Any material edit voids earlier approvals.
- RISK may only reduce the size, and a reduction is a new version that needs fresh approvals.
- The EXECUTOR fills only an order identical to the approved version, and only once (the hash is the idempotency key). The fill is a `LOCAL_SIMULATION`.

**Fail-closed conditions.** Each of these blocks execution:
- Live mode, or a sell/uncovered side.
- Expiry.
- Incomplete, stale, future-dated or conflicting evidence.
- Any missing risk limit (`max_position`, `max_trade_loss`, `max_daily_loss`, `max_open_risk`, `max_positions`, `max_quote_age_s`).
- An active **or unknown** kill switch.
- No pre-execution record in the hash-chained, append-only log, or a broken chain.

**Maximum loss.** Full premium × the contract's own multiplier × quantity + fees. Neither a stop nor a multiplier of 100 is assumed.

**Status.** CODED + TESTED (`tests/test_decision_gate.py`, 11 tests). **Not wired to any delivery path.** Phase 2 wires it into the in-memory paper session only (`PHASE2_2026-12-08.md`). The production digests are research and attention states, and no execution path exists. Independence level: separate identities checked deterministically, not separate models.

## 6. Not done, blocked, and owner-only

| Item | State | Why |
|---|---|---|
| Option strategy backtest / profitability | **NOT VERIFIED** | No authorized historical bid/ask for options (see the earlier Alpaca rights probe). An OHLC or Black-Scholes stand-in would not be execution evidence. |
| Recording outcomes of flagged contracts (precision, recall, lead time) | BLOCKED | Needs the right to store private Alpaca quotes and how long they may be kept. Being able to call the API is not proof of that right. |
| NDX gamma | UNAVAILABLE | Provider gap (§2) |
| Real-time intraday (below the 16-min floor) | Owner decision | Paid SIP entitlement (§3) |
| EXPLOSION (<$10) universe, float, short interest, borrow, dilution | Not started | Needs licensed float, short-interest and borrow sources. The existing small-cap scan (`run_smallcap_scan.py`) is the base to extend. |
| News intelligence beyond the current gated sources | Unchanged | Source terms (DATA_RIGHTS matrix) |

## 7. Improvement rounds (this run)

| Round | Change | Result |
|---|---|---|
| 1 | SPXW contract inventory by root; `NO_CONTRACT_INVENTORY` for NDXP; gamma statuses in the public log | ACCEPTED: root cause proven by probe; tests |
| 2 | Tracker dispatched on every orchestrator pass | REJECTED: cost about 2×; floor and verdict unchanged (§3) |
| 3 | Peer-band activity baseline | SHADOW ONLY: measured in the log, no switch (§4) |
| 4 | Paper-only decision gate | ACCEPTED as a library: not wired, LIVE DISABLED (§5) |
