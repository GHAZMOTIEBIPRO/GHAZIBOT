# GHAZI × TradingView: connection inventory and the levels indicator audit (2026-12-09)

- **Mode:** display and alert only. There are no orders and no probabilities.
  - Nothing was saved to the TradingView account.
  - No alert, watchlist or layout was created, changed or deleted.
- **Evidence rule:**
  - *observed*: seen in a tool result in this session.
  - *docs*: quoted from TradingView's public pages through a web search; the primary page was not fetched from this environment.
  - *inferred*: reasoning.
- **Data rule:** no TradingView price, level or series is stored in this repository or sent to the bot or the site. This file records only counts, bar timestamps and pass/fail.

## 1. Connection inventory (TV-0)

| Item | Value | Evidence |
|---|---|---|
| Connection | TradingView's official hosted MCP server (public beta), added as a claude.ai connector | observed (tool names `mcp__TRADINGVIEW__*`), docs |
| Authentication | OAuth 2.1 sign-in with the owner's TradingView account. No cookie or token passes through this session. | docs |
| Plan requirement | Essential or higher; trials have no MCP access | docs |
| Pine version | v6 (`//@version=6` compiles; the runner reports `calc_bars_limit` 5000) | observed |
| Data notice | "calculated under the user's plan and exchange subscriptions (realtime where subscribed, otherwise delayed); the last bar may still be forming; regular session only; split-adjusted; not saved or shown on a chart" | observed (every run result) |
| Request limits | The docs mention possible daily caps; the cap itself was not measured | docs, UNVERIFIED |
| Terms of use for the MCP | Not read: tradingview.com is not resolvable from this environment, and the network was not widened for it | BLOCKED |

**Tools by effect:**

| Effect | Tools | Rule in this mandate |
|---|---|---|
| Compile / compute (nothing kept) | `validate-pine-script`, `run-pine-indicator`, `run-pine-backtest` | used, sparingly |
| Read account state | `list-alerts`, `get-alerts`, `get-alerts-log`, `get-pine-script-info`, `get-pine-script-source`, `get-documents`, `get-document-view`, watchlist `list`/`get`/`get-active` | read-only use allowed; output is not stored |
| Read market data | `get-ohlcv`, `get-symbol-data(-batch)`, `search-symbols`, screener, technicals, news, economic data | not used for computation outside TradingView (non-display use needs the owner's explicit permission) |
| **Change the account** | `create-pine-script`, `update-pine-script`, `create-alert`, `update-alert`, `delete-alert`, `stop-alerts`, `restart-alerts`, watchlist `create`/`update`/`delete`/`add`/`remove` | **not used**; each needs the owner's approval of that specific act |

What the connection cannot do:

- Pine cannot make HTTP calls.
- TradingView data does not fill the options (OPRA) gap.
- An alert is not a delivery receipt for the bot.

## 2. The levels indicator: what changed from PR #507 (TV-P0)

| # | Problem in #507 | Change | Status |
|---|---|---|---|
| 1 | Python and Pine parsers were written separately, with looser rules in Pine, no length limit and no date check | One rule set in both parsers:<br>• 12 error codes<br>• strict symbol, date and value patterns<br>• required PDH/PDL and an order check<br>• a 400-character limit<br>• 108 shared cases (`tradingview/fixtures/gr1_cases.json`) | TESTED (Python 122 tests; Pine 108/108 on TradingView) |
| 1a | Pine reads `"\r"` as the letter r (proven on the runner), so the strip removed lowercase r and `orcl` became `OCL` | Both parsers strip only space, tab and newline. Python refuses a line that contains a CR. | TESTED (parity run) |
| 2 | Validity was "≤ 4 days" measured with `timenow` (the device clock), so on a replayed or older chart the levels could alert on the wrong session | Levels are valid only for the trading session after the measured one, taken from the chart's own bars (holidays and early closes included); no `timenow`. States:<br>• CURRENT / PENDING / HISTORICAL<br>• FUTURE / NOT_A_SESSION / BEFORE_HISTORY | TESTED (run below) |
| 3 | Any ticker equal to the line's symbol was accepted, including CFD copies | Allowed only when all hold:<br>• US exchange (NASDAQ/NYSE/AMEX/BATS)<br>• stock, fund or DR<br>• currency USD<br>The roots SPX, NDX, SPXW, NDXP, ES, NQ and VIX are refused by both parsers and by the writer. | CODED + unit-tested (writer); exchange check on AMEX:SPY observed |
| 4 | The hourly close (`close[1]` of "60" at the first chart bar of a new hour) came from the chart's session. Extended-hours bars counted, and the first bar of a session confirmed the previous session's last hour. | The hour is a regular-session hour (`ticker.modify(..., session.regular)`), read at the chart bar whose close equals the hour's close. That means no look-ahead and no prior-session or next-morning confirmation. | TESTED (run below) |
| 5 | A break and a session that opened already beyond the level looked the same | Event types:<br>• BREAKOUT / BREAKDOWN<br>• ALREADY_BEYOND<br>• RETEST_HELD (once)<br>• INVALIDATED (closes the scenario for the session)<br>`alert()` and `alertcondition` share the settings switches. | BREAKOUT path and ALREADY_BEYOND TESTED; RETEST_HELD / INVALIDATED CODED only |
| 6 | Every update of the last bar deleted and recreated all lines and labels. Labels sat at `bar_index` offsets, and close levels overlapped. | Objects are made once and reused. Close labels merge. Historical levels are drawn on their own session only. The JSON fields are safe by construction. The README notes that an old alert keeps the old script. | CODED, compiled |
| 7 | The levels message was one of the FINAL report's core items, so a failure could block the report or trigger a resend | It is now optional, with its own receipt per page (`optional_items`):<br>• never resent once DELIVERED or UNCONFIRMED<br>• a clean failure is retried in the FINAL window, up to the cap<br>• a failure leaves the report DELIVERED<br>• lines for a later session are dropped; no line is dropped for length | TESTED (unit) |

## 3. Runs on TradingView (official MCP, nothing saved)

| Run | Input | Result |
|---|---|---|
| Compile, earlier v2 draft | `validate-pine-script` | 0 errors |
| Parser parity | Harness generated from the repo parser block and the 108 cases (`scripts/tv_parity_harness.py`), on AMEX:SPY 1D | First run found the `\r` defect. After the fix: **0 mismatches / 108**. Field checks (symbol, session, levels) were also equal. |
| Behaviour, repo file before review (28 165 bytes) and after review fixes (29 106 bytes, sha256 `a42e616b71f2c5f5…`), each byte-identical to the file sent | AMEX:SPY 30m, 115 bars; line `GR1\|SPY\|2026-11-25\|PDH=2;PDL=1;BINV=1.5` (placeholder levels far below price) | Both compiled and ran; the second run is the compile evidence for the current file. The outputs of the two runs are identical. Valid session = 2026-11-27: the 11-26 holiday was skipped and 11-27 was an early close. See the details below. |

Details of the behaviour run:

- **Confirmed hours.** Exactly 4, with confirmation bars at 10:00, 11:00, 12:00 and 12:30 New York. Each one confirms an hour that closes at 10:30, 11:30, 12:30 and 13:00.
- **Bull event.** `2` (ALREADY_BEYOND) at the first hour only, and the bull `alertcondition` fired once.
- **Bear events.** None on any bar.
- **Other days.** No events on 11-24, 11-25 or 11-30 through 12-08.

Not tested on the runner, and why:

- **RETEST_HELD / INVALIDATED.** They need levels near the real price. Choosing such levels would mean taking TradingView prices into this session as inputs, which is non-display use without permission.
- **Extended-hours charts.** The runner computes regular session only.
- **Alert delivery.** No alert was created.

After the second run, TradingView reported that **less than 10 % of the daily tool-call quota remains**. The PRO indicator backtests (P1/P3) are therefore deferred to a later day.

## 4. Independent review (code-review, PR #508)

| Finding | Disposition |
|---|---|
| The levels message dropped symbols beyond 4000 characters (and beyond 40) with no notice | Fixed: `telegram_lines_messages` splits whole lines over pages marked (n/m). Each page has its own optional receipt `tvlevels:<n>`. Tested with 60 plans: none dropped. |
| `syminfo.tickerid` in the alert JSON is an encoded form with quotes on extended or adjusted charts, so the JSON breaks | Fixed: `symbol_id` = `syminfo.prefix:syminfo.ticker` (restricted characters) |
| A run without private data rebuilt the marker without `optional_items`, so a delivered levels message could be sent again | Fixed: every run carries `optional_items` over (tested) |
| A 60m chart with extended hours has bars that close on the hour, so no regular-session hour ever confirms, yet the panel shows green | Fixed: on extended-hours charts the frame must divide 30 minutes, otherwise the panel shows amber with the reason. Not runnable on the runner (regular session only). |
| The optional result was saved only at the end of the run | Fixed: saved after each message |
| A clean failure (nothing reached Telegram) was never retried once the report was DELIVERED | Fixed: retried within the FINAL window, up to `MAX_SLOT_ATTEMPTS`. UNCONFIRMED is never resent (both tested). |
| ATR14 of 0 put BINV at PDH, so the whole line was refused | Fixed: only the crossed BINV/SINV is left out. A measured level out of order still refuses the line (tested). |
| Labels merged in key order, not price order | Fixed: merged after `array.sort_indices` by price |

## 5. Owner actions (only these need you)

1. **Install.** Open Pine Editor, paste `tradingview/ghazi_radar_levels.pine`, Save, then Add to chart on the same US-listed symbol as the line.
2. **Alerts.** Create them yourself, or approve a specific alert (symbol, condition, message) for the assistant to create.
   - Use **Any alert() function call** and **once per bar close**.
   - Delete alerts made with the earlier version and create them again.
3. **Optional permission.** Allow or refuse using TradingView prices as test inputs. This would let RETEST_HELD and INVALIDATED be run-tested with real levels.

## 6. Runtime check after the session (2026-12-09, written after 21:00Z)

| Item | Evidence | Status |
|---|---|---|
| FINAL daily-plan report | `state/daily_plan/2026-12-09/report_FINAL.json` on bot-state, written 14:05:55Z by run 48319249877. That run used main 39e1f2ac1, which contains a196f8ab4 (#508). DELIVERED, 4 of 4 messages accepted. | RUNTIME_VERIFIED |
| Levels pages `tvlevels:0` and `tvlevels:1` | Optional items DELIVERED, 1 attempt each | DELIVERY_VERIFIED (accepted by the Telegram API; not a read receipt) |
| #47 SPX gamma gate in session | 5 runs, 15:18–20:34Z. SPXW fails on stale OI (275–282 of 286–290 contracts). NDXP has no contract inventory. See `docs/omega/SPX_GAMMA_OI_DATE_2026-12-09.md`. | RUNTIME_VERIFIED: the gate refuses correctly. Gamma is still not available. |
| TradingView MCP (validate, self-test, out-of-sample runs) | The daily quota was exhausted at 12:35Z and still at 21:15Z. Nothing bought; one retry scheduled for 00:20Z. | NOT_RUN |
