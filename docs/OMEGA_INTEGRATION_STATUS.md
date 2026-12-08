# OMEGA integration status (single progress log)

Reference: `GHAZI_OMEGA_CLAUDE_MASTER.md` (owner, 2026-12-05). The base was main `640e6c9`, after #484–#486.
Claude Code 2.1.337. External repos were fetched outside the tree to `/tmp/oss` as `--depth 1` clones. Blobs over
1 MB were filtered out, checkout hooks were disabled, and nothing was installed from a README. Original tests ran
under `unshare -rn` (no network) with no secrets present.

## Batch 1 — 2026-12-05 (branch `claude/omega-integration`)

### P0 data and operations (fixed, with regression tests in `tests/test_omega_p0.py`)
| Defect | Effect | Fix |
|---|---|---|
| More than `MAX_COMMANDS` (5) owner commands in one poll | The extra commands were consumed without an answer (offset = max update + 1) | The offset stops at the first unanswered owner command; strangers' messages are still consumed |
| Provider returns the same `next_page_token` | The loop ran to the page cap | It stops at once; the chain or inventory stays incomplete (`*_complete=False`) |
| Model Greeks for SPXW/NDXP used parity legs judged against the newest leg only | A leg up to 120 s older than the newest (up to 240 s absolute) could enter the forward | `parity_reference.fresh_only()`: every leg must be ≤120 s by our clock, with no future time. The same helper serves `spx_runtime` |

Re-verified and left unchanged:
- `spx_runtime.context` refuses outside the session, on early closes, on incomplete pages, without 0DTE, on stale or
  future quotes, and on identity mismatch.
- OCC identity tests already include NFLX 62/65, GOOG/GOOGL and conflicting identities (#484). They were not
  duplicated here.

### Gamma flip by full revaluation (INTEGRATED, owner-private runtime only)
- `options_radar/gamma_sweep.py`:
  - Total signed exposure is recomputed at each level of a fixed grid (±5%, SPX 0.5 and NDX 1.0 points), and every
    sign change is returned, so several roots are possible.
  - Regime is MIXED when |net| is under 2% of gross.
  - Each contract is weighted by its own contract size.
- Wiring: `spx_runtime.context`. The flip is computed only after the quality gate passes, on the same rows (OI dated
  the expected session), and is displayed by `/gamma SPX` and `/gamma NDX`.
- When it fails it shows «غير محسوب» (not computed) or «لا تقاطع ضمن ±5%» (no crossing within ±5%), never a guess.
- Tests: `tests/test_gamma_sweep.py`, 11 tests (several roots, no root, plateau, touch, MIXED, non-100 size, invalid
  input, no flip when OI is stale).
- **Comparison** (`research/omega/compare_gex.py`, result in `docs/omega/compare_gex_result.json`; same synthetic
  SPXW chain of 114 contracts, reference 6800, 3 hours to expiry):

| Engine | Call / Put wall | Flip | Regime |
|---|---|---|---|
| Ours (new) | 6810 / 6790 | 6805.9 | NEGATIVE |
| Edge-GEX-Lab @cda0125537b0 | 6810 / 6790 | 6805.9 | negative |
| traders-edge-mcp @22576f237187 (81 points over ±10%) | — | 6806.2 (r=0), 6806.1 (r=4.3%) | — |
| Old static method `free_gamma_engine._gamma_flip` (cumulative over strikes) | — | **6680.0** | — |

Result: the new method agrees with two independent sources to 0.3 points. The static method is 126 points off on
the same data. `free_gamma_engine` serves the gated public path; changing it is a separate decision (next).

### Telegram (live senders checked against logs since 2026-11-30)
- **Senders that delivered with old templates, now on the unified format:**
  - `private_market_scan` (8 DELIVERED): best 5 plus the count of the rest; exclusion reasons in Arabic.
  - `send_catalyst_watchlist_alerts` (events sent): title, then the event, then 5 short lines.
  - `opening_fib_scan.render_private_digest` (DELIVERED): compact header and footer. «|» stays out of this title
    because an existing test forbids it.
- **Already on `tg_layout` since #484:** options, small caps, news, pre-open, session, IEX, `/gamma`.
- **No delivery markers in the last 8 runs (left unchanged):** classical-direction, fda-events, ops-digest,
  options-radar, options-contract-radar, vcp-private, v10, auditor, radar-health, watchdog.
- Samples: `docs/omega/TELEGRAM_SAMPLES_2026-12-05.md`, synthetic, with `/gamma` and the private scan added. No
  test message was sent in this batch.

### Release evidence (batch 1)
- PR #487 merged into main at `dc35e72`, with its CI checks green (test, hunt, scan, serve).
- Options hunter run 47444278631 on main (push, 2026-12-04 23:08 UTC, dry run, after the close):
  - 63,995 contracts seen, 39,268 eligible.
  - The newest quote was 6885.6 s old.
  - All 10 SPXW/NDXP forwards were `NO_PAIRED_QUOTES`, because `fresh_only` excluded every stale leg: a correct
    refusal.
  - The private message validated (dry run).
- **This proves:** the new code runs in production, and it refuses stale data.
- **It does not prove** a valid gamma level during a session, or that a message reached the owner. Both wait for
  Monday 2026-12-07.

## Project register (fetched 2026-12-05; SHA = HEAD of the default branch)
Status values: FETCHED, ORIGINAL_TESTED, COMPARED, INTEGRATED, RIGHTS_BLOCKED, NOT_RUN.

| # | Repository | SHA | Licence (LICENSE file) | Status | Decision and reason |
|---|---|---|---|---|---|
| A1 | simonro/Edge-GEX-Lab | cda0125537b0 | MIT | FETCHED, ORIGINAL_TESTED (`pytest`: 405 passed, 4 failed, 1 skipped, exit 1; the 4 failures are Schwab tests needing `schwabdev`, which was deliberately not installed), COMPARED, INTEGRATED | Flip and crossings adapted with the MIT notice in `gamma_sweep.py`. Their Cboe/Schwab sources were not used |
| A2 | jsconiers/traders-edge-mcp | 22576f237187 | MIT | FETCHED, ORIGINAL_TESTED (selftest, freshness lint, SQLite and `test_traders_edge`: PASS; B26 fails without `robin_stocks`, a deliberately uninstalled broker library), COMPARED | Not integrated: the same flip method on a coarser grid, and the multiplier is a fixed 100. Max Pain matched (6805) but is not yet in our runtime (next) |
| A3 | chris-c-thomas/chrd-tradingview-pine-scripts | 628b0c63bac1 | MIT | FETCHED, NOT_RUN (no TradingView environment) | 14 Pine v6 scripts. Static review: higher timeframes use `lookahead_off` or `[1]` + `lookahead_on` (no repainting). A methodology reference only, not integrated |
| A4 | mrose105/apex-gamma | 3943dbf2152d | None | RIGHTS_BLOCKED | No licence: nothing imported. An independent implementation of the idea needs a causal test first |
| A5 | emlama/gex-backtesting | ec501fc6b61b | None | RIGHTS_BLOCKED | No licence. Polygon data not downloaded. The 513/305-day claim was not verified (needs data) |
| B1 | itsfabtrading/Gex-Multi | de5a27368a93 | Apache-2.0 | FETCHED | Already has a counterpart, `ghazi_gex_multi.py`. Its Cboe source stays gated |
| B2 | nguyen-derrick/GammaBoard | 58dd6d0abd23 | None | RIGHTS_BLOCKED | Concept only; multi-root flip is now covered by `gamma_sweep` |
| B3 | Alexduanran/spx-0dte-archive | 8e8aa5619b0d | None | RIGHTS_BLOCKED | Archive with Yahoo/Cboe provenance; not downloaded and not used |
| B4 | EazyDuz1t/EzOptions-Schwab | cbbffabfd9a9 | GPL-3.0 | FETCHED | No integration: requires Schwab, and GPL obligations |
| B5 | tony3641/spx_0dte_option_trading_framework_ib | a815aadb14c2 | None | RIGHTS_BLOCKED | IBKR, no licence |
| B6 | TradingSignalBot/tradingview-strategies | 431040f88dd5 | MIT | FETCHED | ORB/retest definitions for comparison in a later batch |
| B7 | jayadevrana/tradestation-0dte-options-bot | 33334210e1ea | MIT | FETCHED | ATM, multiplier and cost: we already have them (`occ.py`, `indicative_cost`). Execution excluded |
| B8 | fineticlabs/spy-signal-platform | 926864f2acb5 | None | RIGHTS_BLOCKED | Concept only; README performance is not independent |
| B9 | PineGen-AI/range-compression-expansion-strategy | 850450b28d09 | None | RIGHTS_BLOCKED | A single file, no licence; compression needs its own causal test |
| B10 | toomanyforks/ema-vwap-0dte-study | be03a1fef235 | None | RIGHTS_BLOCKED | A negative study (per its author); not replicated without data |
| + | M-man2591/0dte-research-platform | 2a6fecf1a088 | MIT | FETCHED | walk-forward/leakage reference for P2 |
| + | lambdaclass/options_portfolio_backtester | 2cda1e7c1351 | MIT | FETCHED | Requires historical bid/ask data, which we do not have |
| + | joaquinbejar/OptionStratLib | 0cf8223d1ec6 | MIT | FETCHED | Rust; computational reference, no dependency |
| + | goldspanlabs/optopsy | e6b31379891d | AGPL-3.0 | FETCHED | No integration (AGPL) |

The `gh api` licence endpoints were blocked by this session's permissions, so licences were read from the LICENSE
file in each clone. «None» means no LICENSE file at HEAD.

**New candidates.** Searched GitHub by the specified paths:
- Two searches returned nothing: "0dte backtest bid" and "zero gamma sweep".
- Three results were relevant: khalid-naami/CME-options-data (MIT), mdsohelmondal/Vectorized-Options-Backtester (MIT)
  and joaquinbejar/Option-Chain-OrderBook (no licence).

None was selected: no proven gap they solve without lawful historical data.

## Blocked and next
- **Real profitability: BLOCKED.** No lawful historical bid/ask series for 0DTE. P2 (preregistration, walk-forward,
  ask/bid costs) has not started in this batch.
- **Next:**
  - Max Pain and the expected move (straddle) in `/gamma`, as descriptive measures.
  - Decide on `free_gamma_engine._gamma_flip` (the static method) on the public path.
  - ORB/retest comparison (B6) against causal replay.
  - Verify `/gamma` during a real session (Monday 2026-12-07) and the owner's receipt.

## Batch 2 — 2026-12-06 (`GHAZI_OMEGA_DEVELOPMENT_NEXT.md`, base main `2089501`)

### P0.1 Operational status: one source of truth
- **Root cause, proven from run history.** `live_dashboard_status.json` stopped on 2026-11-28 12:42Z.
  - Its only inputs are the fast-explosion, stock and options-contract radars.
  - Since the orchestrator dispatches them with `GITHUB_TOKEN`, their completions raise no `workflow_run`. The board
    ran only after owner pushes (last: options-contract-radar push 46145931672 → board 46145949687).
  - The relay (`relay_dependent_workflows.py`) needs the `independent-options-radar` artifact. The radar has no
    permitted price source and uploads no artifact: runs 47552752539, 47394208300 and 46145931672 have none.
  - So the board cannot refresh while its sources are blocked by terms.
- **Fix.** `data_hub.json` gains `operations`, the single judgement of the current delivery paths
  (`options_radar/ops_status.py`).
  - **Inputs.** `oracle_status.json` (session tracker, statuses and counts only) and the XNYS calendar.
  - **Windows.** The ones from `verify_session_day` (EARLY, FINAL, OPENING, LASTHOUR, POSTCLOSE, early closes
    included).
  - **States.** DELIVERED, LATE, PARTIAL, UNCONFIRMED, FAILED, NO_SIGNAL, SKIPPED, BLOCKED, STALE, NOT_DUE and
    MARKET_CLOSED.
  - **Closed days.** MARKET_CLOSED only when the last session's due slots were delivered. A failure or an
    unconfirmed send stays visible over a weekend or holiday.
  - **Missing records.** FAILED only when the tracker looked after the window closed; otherwise STALE. A future
    source time is not trusted.
  - **`evaluated_at`.** The time of the evaluation only; each slot keeps its own `sent_at`.
- **Legacy board.** Registered as «لوحة المحركات القديمة», `TERMS_RESTRICTED` (sources blocked), instead of the
  misleading «حالة المحركات: قديم» ("engine status: stale").
- **Calendar-aware freshness in `assess`.**
  - Weekday producers: time on closed exchange days is excluded (weekends and holidays, not a 72 h weekend guess).
  - The 18 h overnight floor is kept.
  - 24x7 producers (`site_smoke`, `platform_scorecards`, `site_strength`; daily cron) get no excuse.
  - The hub job now installs `requirements.txt` for `exchange_calendars`.
- **Real data, Sunday 2026-12-06.** Reference session 2026-12-04, five slots DELIVERED, overall `MARKET_CLOSED`.
  Data states: before STALE 1 / LICENSE_BLOCKED 9 → after STALE 0 / LICENSE_BLOCKED 10 (+ `oracle_status.json`).
- **Tests.** `tests/test_ops_status.py` (9) covers:
  - Sunday, a holiday (Thanksgiving), an early close (11-27) and a stale record on a holiday;
  - blocked, zero eligible, partial and missing slots;
  - a future timestamp, a fresh-but-failed slot and an unconfirmed send;
  - a session in progress (NOT_DUE, LATE);
  - closed-day exclusion vs 24x7.

### P0.2 Ops digest on the BLACK BOX layout
- **Layout.** `scripts/send_ops_digest.py` now uses `tg_layout`. The message holds:
  - market state and data sets (available / blocked / needs attention);
  - a technical alert with the problem type and age;
  - the paths for the reference session, FDA, and the site with its check time in Riyadh.
- Every dynamic text is HTML-escaped. There is no trading disclaimer on an operations report.
- **Receipt gate.** DELIVERED only with a positive int `message_id`. A timeout, a connection drop or a missing or
  boolean id is UNCONFIRMED: it is logged with `status` and never resent automatically. An explicit rejection is
  FAILED, and the change is retried next run.
- **Alerts.** The delivery paths alert once on entering a problem state and once on recovery.
- **Real data.** Before: 466 characters ending «حالة المحركات: قديم». After: 441 characters, «المسارات (جلسة
  الجمعة 4 ديسمبر): سُلِّم في الموعد 5 من 5».
- **Status.** P0.1 and P0.2 are MERGED (PR #491, squash `41ef913`, 7/7 checks green).

### P0.3 Telegram audit: lost pages, sender inventory, wording
- **Lost pages (fixed).** Every `pack(...)[0]` in an owner reply silently dropped the later pages. Affected:
  `/options`, `/smallcaps`, `/news`, `/market` (`scripts/telegram_commands.py`) and the private market scan
  (`scripts/private_market_scan.py`).
  - **Commands.** `messages()` returns every page as a whole message, up to `MAX_PARTS = 4`. Above that, three
    pages go out plus a note «أُرسلت 3 من N رسائل؛ لم تُرسل البقية تجنبًا للإغراق».
  - **`deliver_parts()`.** Sends pages in order through `deliver_private` (one receipt per page:
    `cmd:<update>:<i>`) and stops at the first page not DELIVERED, so an UNCONFIRMED page is never resent.
    The stored result is DELIVERED, the first page's own status, or PARTIAL, with `parts` and `delivered` counts.
  - **Private scan.** Stays one message. When the rows do not fit, fewer are shown and the count of the rest is
    stated (never cut mid-HTML). The last-bar time is shown in Riyadh time instead of raw UTC.
- **Wording.** `volume Xx bucket median` read as «X× المعتاد» ("the usual"). It is the median of the same
  maturity/moneyness bucket in the same snapshot, not a historical norm. It now reads «الحجم X× وسيط فئته في
  اللقطة نفسها».
- **OCC strikes (no regression).** NFLX270115C00062000 = CALL 62, NFLX270108C00065000 = 65,
  GOOG270115P00380000 = 380 and GOOGL270115P00370000 = 370 stay pinned in `tests/test_occ.py`.
- **Tests.**
  - `tests/test_telegram_commands.py`: pages and the flood cap, order and stop on the first failure, and `serve`
    sending every page.
  - `tests/test_private_market_scan.py`: 40 long rows give one message ≤ 4096 with `check_html`, the Riyadh time
    and the stated remainder.
  - Full suite 2085 passed, 2 skipped. Ruff: no new findings (repo count unchanged at 435).
- **TEST batch to the owner.** Not sent: no owner-only dispatch path was exercised from this session. The next
  `/news` or `/options` from the owner runs the new path, and its result row (`parts`, `delivered`) is in
  `telegram_commands_offset.json` on bot-state.

#### Sender inventory (workflow triggers and last run from the Actions API, 2026-12-06 ~16:00Z)
| Class | Senders (workflow) |
|---|---|
| ACTIVE (ran ≤ 7 days) | `send_ops_digest` (ops-digest), `send_fda_alerts` (fda-events), `send_catalyst_watchlist_alerts` + `send_keyless_official_context` (catalyst-watchlist), `send_material_news_alerts` + `send_free_macro_reminders` (company-news-watch), `send_contract_guardian_updates` + `send_focus_bot_status` + `send_omega_watch_alerts` (options-radar), `send_strict_options_alerts` + `run_signal_ledger` (options-contract-radar), `send_classical_direction_alerts` (classical-direction-radar), `run_options_hunter` (options-hunter, orchestrator), `run_smallcap_scan`, `private_market_scan` + `run_focus_options_private` (private-market-scan), `run_iex_stream`, `run_session_tracker`, `build_daily_plan`, `run_opening_fib_daily` / `run_opening_fib_shadow` (+ helper `telegram_owner_setup`), `alpaca_vcp_private`, `options_performance_auditor`, `run_weekly_official_brief`, `send_stock_intelligence_v10` + `send_options_intelligence_v8` (standalone-intelligence-v10; helpers `*_v7`), `send_radar_health`, `send_news_flash_24x7` (its Yahoo part stays gated), `telegram_watchdog_status`, `telegram_commands` |
| IDLE (no run in 7 days, workflow kept) | `private_acceptance` (never run), `run_opening_fib_history` (11-19, manual), `run_realtime_options_intelligence` (10-02), `send_independent_path_alerts` (stock-radar 11-19; stock-telegram-alerts 08-16), `send_strict_options_alerts` via explosion-options-crosscheck (11-19) and options-telegram-alerts (08-16) |
| BLOCKED (source gated by terms) | `fast_explosion_scan` (Nasdaq.com prices; last run 11-19). This also starves the legacy board (P0.1). |
| LEGACY (no workflow runs it) | `options_radar/black_box_bot` (plain text `text[:4096]`, only `bot_server.py`), `sniper_webhook_server` (only `main.py`), `send_stock_intelligence_v8`, `send_arabic_alerts_with_options` → `arabic_explosion_notifier`, `telegram_notifier`, `telegram_status`, `explosion_intelligence`, `asymmetric_explosion` |

LEGACY senders are left unchanged: they are not run, and editing them would add risk with no delivery benefit.
- **Status.** MERGED: PR #492, squash `7faa5af`, Tests green.

### P1 Budget screen, per-contract quote age, Max Pain and expected move
- **Budget screen.** `options_radar/budget_screen.py` is a research path separate from the activity radar.
  - **Funnel.** Each stage is counted: scanned → two-sided → screenable → in budget → with activity.
    - Screenable means not expired, spread ≤ 25 %, and the contract's own quote ≤ 15 min old at decision time.
    - In budget means ask × official contract size within 200–300 $. Size unknown means no cost; 100 is never
      assumed. The band is never widened.
  - **Decisions.**
    - WAIT names the stage that emptied the funnel; no contract is forced.
    - Outside the session the result is HISTORICAL, with true counts and no current candidate.
  - **Ranking.** Class, then narrower spread, then fresher quote, then volume. It is not a probability.
  - **0DTE.** Today's 0DTE contracts get their own section.
  - **Where it shows.** `hunt()` returns `budget`. `/options` shows the funnel and up to 3 candidates per section;
    the scheduled digest shows the funnel and the decision only.
- **Quote age per contract.** Every card shows «عمر العرض» ("quote age") from that contract's own quote time:
  - at send time when rendered;
  - at decision time otherwise.

  A long sequential fetch therefore shows the larger age (tested). The chain's newest quote is no longer read as
  every contract's freshness.
- **Max Pain and expected move.** `options_radar/expiry_metrics.py` computes both, each with its own gate. They are
  wired into `spx_runtime.context` for the 0DTE SPXW/NDXP expiry, the private path only.
  - **Max Pain** is the minimum total intrinsic payout over the listed strikes of the whole expiry.
    - Gate: one root and expiry; OI dated the previous session; official size known and equal; both sides
      present; ≥ 5 strikes with OI; finite values.
    - Ties are shown as a range.
  - **Expected move** is the mid of the ATM straddle at the listed strike nearest the implied forward.
    - Both legs must be two-sided, ≤ 120 s old and have a spread ≤ 25 %.
    - It is labelled as a size, not a direction or a probability, and as relative to the forward (not cash).
  - A failed gate shows «غير محسوب» ("not computed") instead of a number. Each metric is independent: an OI-date
    mismatch hides Max Pain only.
  - **Fixture.** On the 114-contract chain in `research/omega/compare_gex.py`, Max Pain = **6805**, matching
    traders-edge-mcp@22576f237187 (`docs/omega/compare_gex_result.json`). This is an independent implementation:
    no external code was copied.
- **Not done in this batch.**
  - The `classify` out-of-session quote-age rule is unchanged. The budget screen covers it by returning
    HISTORICAL, and `render` already flags stale quotes.
  - The deeper edge-case review of `gamma_sweep` (B.) is deferred.
- **Tests.**
  - `tests/test_budget_screen.py` (6): funnel counts, band edges 199/200/300/301, unknown size, stale or unknown
    quote time, one-sided quotes, WAIT and HISTORICAL, 0DTE split, order, rendering.
  - `tests/test_expiry_metrics.py` (5): the fixture 6805, a hand-computed case, ties, every gate reason, the
    straddle and its gates.
  - `tests/test_spx_runtime.py` (+1): both metrics wired with independent gates.
  - Full suite 2097 passed, 2 skipped. Ruff: no new findings.
- **Runtime.** Not yet RUNTIME_VERIFIED. The first real reading needs a regular session: Monday 2026-12-07, with
  `/options` and `/gamma` SPX/NDX between 09:30 and 16:00 New York.
- **Status.**
  - MERGED: PR #493, squash `cb321fb`, Tests green.
  - DRY_RUN_VERIFIED: options-hunter push run 47668864519 ran `hunt()` and the budget screen on 56,441 real
    contracts on the runner. The private render was validated and nothing was delivered. It was Sunday, so
    the decision was HISTORICAL.

### P2 Rights to historical option data (Alpaca, owner account)
The probe is `scripts/probe_alpaca_option_history.py` with `.github/workflows/alpaca-option-history-probe.yml`. Run
47669168770 (2026-12-06):
- It was read-only and made each request once.
- It printed only statuses, counts, field names and dates. Nothing was stored or bought.

| Request (expired SPY contracts) | Result |
|---|---|
| Docs page (fetched by the runner) | History "since February 2024". Indicative = "a free derivative of the original OPRA feed: the quotes are not actual OPRA quotes"; its trades are "delayed by 15 minutes". OPRA "only available to subscribed users". Nothing about storage or redistribution. |
| Daily bars, 2024-03-01..15 | HTTP 200, 11 bars, fields `o h l c v n vw t` |
| 1-minute bars, 2024-03-14 session | HTTP 200, 281 bars of 390 minutes (a minute without trades has no bar) |
| Trades, one hour | HTTP 200, 134 trades, fields `p s x c t` |
| **Historical quotes (bid/ask)** | **HTTP 404: not offered** |
| Contract that expired 2023-11 | HTTP 200, 0 bars: nothing before February 2024 |
| Bars with `feed=opra` | HTTP 400: the bars endpoint does not accept the parameter. This is not a rights answer, and the call was not repeated. |

**What this means**
- **Option profitability stays BLOCKED.** There is no authorized historical bid/ask, so buying at the ask and
  selling at the bid cannot be measured. Bars and trades are trade prices of a derived feed, not an executable
  quote. No OHLC or Black-Scholes price stands in for them.
- **Allowed research.** Signal timing on trade prices since 2024-02, labelled as such.
- **Storage.** Storing that history needs a rights check first. The owner's attestation variable is the owner's
  record, not Alpaca's permission. Nothing was stored.
- **Underlying-only research.** Research on the underlying continues under `docs/PREREGISTRATION_PHASE4.md`
  without changing its hypotheses: forward shadow from 2026-11-30, 40 sessions or more. No result is claimed
  for the option premium.

### Monday 2026-12-07 acceptance (scheduled check-in 18:20 New York, after POSTCLOSE)
1. `verify_session_day --date 2026-12-07`: EARLY, FINAL, OPENING, LASTHOUR and POSTCLOSE.
2. The data hub `operations` block for reference session 2026-12-07.
3. The options digests: the budget decision, the quote age, and SPX/NDX Max Pain or expected move (or the gate
   reason).
4. Results of the owner's commands (`parts`, `delivered`).
5. The ops-digest log: DELIVERED with a `message_id`, and no UNCONFIRMED resend.

## Batch 3 — 2026-12-07 (`GHAZI_OMEGA_PRO_DEVELOPMENT.md`, base main `276361e`)

### PRO-P0a Session, quote age and classification outside the session (MERGED #495, `276361e`)
- **Before.**
  - `hunt()` decided the session with `weekday()` and fixed 09:30–16:00 hours.
  - The orchestrator dispatches digests every weekday, so an exchange holiday or the hours after an early close
    counted as a live session.
  - `classify` could return CONFIRMED_BY_AVAILABLE_DATA outside the session.
  - Ages were measured at the start of the run, not at send time.
- **After.**
  - `session_state` uses XNYS (`options_radar.market_clock`); any calendar fault fails closed.
  - `dte_anchor` uses the real close.
  - Outside the session nothing is confirmed, and the first reason is «خارج الجلسة: لقطة تاريخية لا تأكيد».
  - There is no digest on an exchange holiday.
  - The digest and `/options` render at the send time.
- **Tests.** `tests/test_options_session.py` (7): the regular session and the 08:30 pre-open slot, Christmas,
  the 2026-11-27 early close and its DTE anchor, a calendar failure, classification outside the session, the
  header age at send time, and no digest on a holiday.
- **Runtime (runner dry run 47730036039, Monday 01:40Z).** The log printed `"in_session": false, "calendar": "XNYS"`
  with the newest quote from Friday's close, and the private render validated. No private value is in the public log.

### PRO-P0b Telegram: one message model, digest sample A, Rich Messages pilot
- **Message model.** `options_radar/tg_message.py` has `Message`/`Card`: title, status, status facts, cards,
  sections, actions and disclaimer, as plain text.
  - `to_html` is the production baseline (sendMessage, `tg_layout.pack`).
  - `to_rich` writes rich HTML for sendRichMessage.
  - Both escape every value. The facts are the same in both, which a test checks.
- **Options digest (scheduled, owner-private) on sample A.** The decision is read first, and WAIT is the status
  when nothing passes («انتظار — لا عقد اجتاز حد العمر والفرق والميزانية»).
  - Card rows: name · type and strike, then expiry, then bid | ask, then cost | spread, then quote age | activity,
    then the reason.
  - The activity word is about this snapshot only («مرتفع في اللقطة», never «مبكر»).
  - The rest is folded into short lines, followed by the funnel and `/options /gamma` for the details.
  - The raw OCC symbol, Greeks, volume and OI stay on `/options`.
- **Synthetic before/after** (`scripts/render_message_samples.py` through the production renderer): 1,547 → 1,156
  characters in one message. The decision line moved from the end of the message to line 3.
- **Shared layout.**
  - One brand, «BLACK BOX Ω»: three senders that wrote the title by hand now match `tg_layout.title`.
  - A message that splits says «صفحة 1/2» and «صفحة 2/2 (تابع)».
- **Rich Messages schema.**
  - Read from the official docs on the runner (runs 47729314239 and 47730651543): `sendRichMessage` needs
    `chat_id` and `rich_message` = InputRichMessage{`html` | `markdown` | `blocks`, `is_rtl`, `skip_entity_detection`}.
  - Limits: 32,768 characters, 500 blocks, 20 table columns.
  - It was added in Bot API 10.1 (2026-06-11); the latest is 10.5 (2026-11-22).
  - `allow_paid_broadcast` exists and is never sent.
- **Pilot.**
  - `scripts/telegram_rich_pilot.py` and `telegram-rich-pilot.yml`: workflow_dispatch with `send=true` only.
    A push renders only, with no token in the job.
  - It sends ONE synthetic TEST batch to the owner's verified private chat (`destination_status`), silently:
    the rich message, then the same model as HTML for a side-by-side look.
  - An explicit refusal is recorded and the HTML copy is still sent. An ambiguous outcome stops the batch.
  - The log holds status words only.
  - Production senders stay on HTML until the owner's phone confirms the rich rendering. A Bot API receipt
    proves acceptance, not how Android draws it.
- **Pilot result (MERGED #496 `11b612eb2`; dispatched once, run 47731731824, 01:51Z, silent).** The log shows
  `rich DELIVERED` and `html DELIVERED`: Telegram accepted both, each with a positive `message_id`.
  - **Not proven:** how the Android client draws the rich message. That needs the owner's look at the two TEST
    messages.

### PRO-P1 Site: real-browser audit, the five tabs, accessibility
- **Harness.** Local Chromium (Playwright) on `public/`, with public data from `bot-state/runtime/public/data`
  (54 files, git) routed in place of raw.githubusercontent.
  - Widths: 360×800, 393×870, 412×915, 768×1024 and 1280×800.
  - Checks: horizontal overflow, navigation tap targets under 44px, console errors, same-origin 404s, and axe-core
    4.10.2 serious/critical violations.
  - The production domains are refused by this container's proxy; they are checked on the runner after deploy.
- **Before (main `11b612e`).**
  - Watchlist section: `aria-required-children` (critical) on `#gr-list`, a role=list holding only an
    empty-state paragraph.
  - `/spx/`: `color-contrast` (serious) in the footer, #52617a at 10px on #050b14 (about 3.2:1).
  - Four footer links were 22px tall, at every width.
  - `/spx/` requested `data/options_latest.json` (404 on every load): no public options file exists.
- **After.** axe serious/critical = 0 on all 40 page/section × width checks; no overflow; no target under 44px;
  the 404 is gone.
- **Navigation per the tasking document.** Bottom tabs «السوق | الرادار | العقود | الأخبار | المزيد».
  - «متابعتي» (with its count) is the fourth market sub-tab, in the slot the options sub-tab left: still one tap
    from «السوق».
  - «العقود» shows the public truth: chains are not published, contract readings reach the owner only in the
    private Telegram chat (/options), plus the expiry calculator.
  - The calculator's contract-type select no longer clips at 360px.
  - The PWA manifest already carries 192/512 icons and a maskable icon; the service-worker shell version and the
    asset versions are bumped.
- **Tests.** `tests/radar_ui.cjs` (the tab contract); `scripts/ux_tasks.cjs` (the watchlist task now opens
  «السوق» → «متابعتي»).
- **Runner (ui-compare run 47732556439, branch head `3b0978b`).** `37/37 tasks passed` on real public data,
  `page_errors: 0`.
  - The job then failed in its last step: the offline bot acceptance installed only `requests` and stopped on
    `ModuleNotFoundError: dotenv`.
  - The cause predates this batch: the last green run was 2026-10-29, before the senders imported `options_radar`.
  - `tests/test_workflow_dependencies.py` missed it because `from scripts import X as bot` was read as a module
    named "X as bot". The test now drops the alias and flags the step, and the step installs `requirements.txt`.
- **Not run.** Lighthouse.
- **Merged** as #497 (`a42b527`, together with PRO-P2). Gates before the merge, on `f2ec84f`:
  - Tests 47734256901 and the security audit 47734256871;
  - ui-compare 47734268580: 37/37 tasks, and the offline acceptance step now completes.
- **Production (RUNTIME VERIFIED).** Vercel status success at 02:19Z. Live probe run 47734866772 (log-only) found
  the same result on ghazibot.vercel.app and ghazir.vercel.app:
  - HTTP 200 and `radar.js?v=20261207-1`;
  - the tabs «السوق | الرادار | العقود | الأخبار | المزيد»;
  - the platform card with 3 blocks and 16 source rows.

### PRO-P2 Candidates tested in isolation (`docs/omega/PRO_CANDIDATES.md`)
- **Isolation.** A separate venv with wheels only, run with `env -i` (no secrets), `unshare -rn` (no network) and
  `python -I`. Synthetic inputs only.
- **QuantLib 1.44 (BSD-3).** It closes a real gap: Black-76 had only self-consistency tests.
  - On 1,680 cases, the 1,216 quotable ones agree on IV, delta, gamma, vega and theta within rounding.
  - Six QuantLib cases are now frozen in `tests/test_black76.py`, and a mutation check fails as it should.
  - QuantLib is not a runtime dependency.
- **Hypothesis 6.170.32 (MPL-2.0).** Message-model properties (limits, escaping, page markers, no lost card):
  - 3,800 examples in all, including 385 oversize blocks and 337 rich messages over the limit;
  - no defect, and not added to CI.
- **talipp 2.7.0 (MIT).** Identical to `daily_plan` after warm-up, and the batch recompute costs 147 µs per run:
  no gap, so it is not integrated.
- **River.** Not run: no proven gap, and a causal check needs a lawful stored intraday series.

### PRO-P3 Analysis: what changed and what stays BLOCKED
- **Outside the session.** `classify` never confirms outside the session (PRO-P0a).
- **Activity wording.** Snapshot-only activity is worded «مرتفع في اللقطة», so a cross-sectional snapshot is never
  presented as early or historical evidence (PRO-P0b).
- **Contract selection.** Budget, quote age and spread gate before any card (P1 of batch 2).
- **Contract acceleration and causal experiments.** BLOCKED for the option premium: there is no authorized
  historical bid/ask (see the P2 rights probe).
  - The underlying-only forward shadow continues under `docs/PREREGISTRATION_PHASE4.md` (from 2026-11-30,
    40 sessions or more). No result is claimed before that.

### Data-rights delta (batch 3)
No source was added, re-enabled or widened:
- Alpaca stays owner-private.
- Option bid/ask history stays absent (HTTP 404, run 47669168770).
- Yahoo, Nasdaq.com, Stooq and Cboe stay gated; BLS and FRED automation stay gated.
- The Telegram Bot API rich-message pilot carries no market data. QuantLib, Hypothesis and talipp were run on
  synthetic inputs only.

### Monday 2026-12-07 acceptance (read-only, 23:20Z, after POSTCLOSE)
Read from `bot-state` (`0ee74a7`, 23:11Z) and the public run logs. Status words, times and counts only.

1. **`verify_session_day --date 2026-12-07`: RUNTIME VERIFIED.** All five stages PASS: DELIVERED inside their
   windows, 0 UNCONFIRMED. Accepted times, New York:
   - EARLY 08:32 (5/5 messages) and FINAL 09:02 (5/5);
   - OPENING 10:04, LASTHOUR 15:07 and POSTCLOSE 16:27.
2. **Data Hub `operations`.** `overall = DELIVERED`, `reference_session = 2026-12-07`, all five slots DELIVERED,
   `evaluated_at` 22:19Z.
3. **Options digests: DELIVERY VERIFIED (Telegram accepted).** Five scheduled digests, each logging
   `digest statuses DELIVERED`:
   - runs 47851804906, 47867362385, 47886127494, 47900967520 and 47913169023;
   - 10:15, 11:30, 13:03, 14:31 and 15:35 New York.
   - Every run logged `in_session: true` and calendar XNYS, with the newest quote under 1 s old at hunt time and
     a two-sided share of 0.84–0.85.
   - **Not checked from here:** the budget decision, quote ages and gamma context. They are in the private
     message only; the renderer tests cover them, and the owner's look confirms them.
4. **Owner commands.**
   - From 12-06 21:00Z to 12-07 23:30Z, 82 command-bot runs succeeded and none answered a command; the other two ended as `startup_failure` (19:14Z)
     and with no conclusion (19:26Z). So no `/options`, `/gamma` or `/news` result exists for the day.
   - The offset file has never been committed to `bot-state`.
   - The peek step logged only `pending=0`, so "no command" could not be told from "Telegram unreachable". The
     step now logs the peek line itself.
5. **Ops digest daily: NOT DELIVERED for 2026-12-07 (as of 23:20Z).**
   - `last_daily = 2026-12-06`. No UNCONFIRMED, and no resend.
   - **Cause (run history).** The digest follows the Evidence workflow by `workflow_run`:
     - Only one scheduled Evidence run fired today (09:50Z), and its digest at 09:51Z was before the 12:00Z
       window.
     - The other 19 Evidence runs were started by the orchestrator's relay with `GITHUB_TOKEN`. GitHub raises no
       `workflow_run` for those.
     - The digest's own cron (12:23Z) fired at 21:01Z, 20:43Z and 20:44Z on 12-04..12-06, and not at all by 23:20Z
       today.
   - **Fix.** `scripts/relay_dependent_workflows.py` relays the strength run to `ops-digest.yml` (dispatch mode
     `scheduled`). The relay's grace period and the newest-start check stop a duplicate when a genuine
     `workflow_run` already started it. The digest's concurrency group and its `last_daily` check keep one daily
     per day.
   - **Test.** `test_strength_run_relays_the_ops_digest_unless_workflow_run_already_did`.
   - **RUNTIME VERIFIED after the merge (#501, `6287afc`).** The relay dispatched the digest at 23:33:55Z
     (run 47945579896, success, actor `github-actions[bot]`). On `bot-state`, `last_daily = 2026-12-07`, and the
     newest log entry is `kind daily`, DELIVERED with a `message_id`, at 23:34:33Z.

## Ω Wall Street mandate, run 1 (2026-12-08, `GHAZI_WALL_STREET_OMEGA_MASTER_PROMPT_1.md`, base main `f8598be`)

Details and evidence are in `docs/omega/WALL_STREET_DIAGNOSIS_2026-12-08.md`.

- **SPX gamma "pages incomplete".** Root cause proven by probe run 48004170678:
  - SPXW contracts are listed under the underlying `SPX`, so `underlying_symbols=SPXW` returned 0.
  - Fixed: index weeklies are now selected by `root_symbol`.
- **NDX gamma.** NDXP has no contract inventory at the provider. It is now reported as `NO_CONTRACT_INVENTORY`.
- **The "27 minutes".**
  - Measured over three sessions: bucket close → send p50 22.5–23.2 min, p95 27.7–29.8 min.
  - Breakdown: a 16-minute SIP floor, a 0–11.4-minute cadence wait and about 1 minute of run time.
  - Dispatching the tracker more often was rejected: about twice the cost, and the data floor and the verdict stay the same.
- **Classifier selectivity.** 70 % of in-budget contracts were labelled active.
  - The peer-band shadow is logged with counts only. There is no switch without evidence from three sessions.
- **Decision gate.** A paper-only decision gate (`options_radar/decision_gate.py`) is coded and tested, and wired to nothing. LIVE DISABLED.
