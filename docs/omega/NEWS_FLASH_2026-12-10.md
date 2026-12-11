# 24x7 News Flash: why it sent nothing, and the orchestrated cadence that replaces the cron (2026-12-10)

Owner decision 2 (2026-12-09): run news through the central orchestrator, measure discovery and delivery
speed, prevent duplicates, cover the whole day.

## What was measured before the change

| Check | Result |
|---|---|
| Live sources in run 48303157423 (12-09 12:35Z) | SEC EDGAR latest filings only. GlobeNewswire, Business Wire and PR Newswire: `SOURCE_TERMS_BLOCKED`. Alpha Vantage and Finnhub: no key. |
| That run | discovered=200, fresh_material=0, sent=0 |
| News-flash state commits on bot-state, 2026-11-10 to 12-09 | 1 (12-07 14:17Z) |
| The one send | `8-K … Acquisition Corp II: أحداث أخرى` scored 4 on the word "acquisition" in the company name; the filing itself was an "other events" 8-K |
| Every SEC label (12 items, 6 forms) through `classify_materiality` | 0 of 18 reach the send line (≥ 2) |
| Cron deliveries of `2,7,…,57 * * * *` on 12-09 | 2 of 288 |

Cause: an SEC event's headline is an Arabic label plus the company name, while materiality was read from
English keywords. A label never matched; only a company name could, and then wrongly.

## Changes

1. **Weight from the filing itself.** `NewsEvent.tags` carries the form and 8-K items. `sec_current_feed.materiality` weighs them by the item's SEC meaning:
   - 5: 1.03 bankruptcy, 3.01 delisting notice, 4.02 non-reliance on past financials.
   - 4: 1.05, 2.01, 2.04, 3.02, 5.01.
   - 3: 1.01, 1.02, 2.05, 2.06, 3.03, 4.01, and forms 424B5, S-1 and Schedule 13D.
   - Routine items stay below the line: 2.02 results, 5.02, 7.01, 8.01, 5.07, 9.01, 13D/A and 6-K.
   - An amendment ranks one lower.
   - Adverse (shown as negative): 1.03, 3.01, 4.02 and 3.02. Everything else is undirected; a 424B5 can be a dilutive offering or a debt take-down, so it carries no direction.
   - The company name is never scored.
2. **Delivery outcomes.**
   - Sends go out with `max_attempts=1`: the transport never repeats a send, a 5xx included.
   - A transport loss, a 5xx or an unreadable reply to a 200 is recorded `UNCONFIRMED` and never resent. Telegram may have accepted it.
   - An explicit refusal is recorded `REFUSED_<status>` and is final; 401/403 stop the pass.
   - Only an explicit 429 (Telegram refused before accepting) leaves the item for a later pass.
   - Every request counts against the pass budget, refusals included.
   - State is saved locally after every send. Before, an exception lost the records of messages already sent in the same run, so the next run could repeat them.
3. **Rolling cap.**
   - At most `NEWS_FLASH_MAX_PER_HOUR` (6) sent or unconfirmed per 60 minutes, most material first.
   - Items held back stay eligible while inside the 60-minute window.
   - `capped` is a gauge for one pass: how many eligible items that pass left for a later one. Summing it across passes counts the same item more than once.
4. **Latency fields on every sent record.**
   - `first_seen_at`.
   - `discovery_s`: from SEC acceptance time to first seen.
   - `delivery_s`: from first seen to Telegram's accept.
   - Each pass logs max and median, counts only, in the log and the step summary.
   - `late_first_seen` counts material filings first seen after the window (a coverage gap or a late feed).
     The first pass after deploy counts the backlog once.
5. **Cadence: one scheduler.**
   - `market-orchestrator.yml` dispatches one News Flash run from every pass (about every 5 minutes) when no run is in progress or queued and none was created in the last 4 minutes. An API error dispatches nothing.
   - Each News Flash run makes one scan (SEC fair access allows 10 requests a second; a scan makes 5) and never dispatches anything; it holds `actions: read` only.
   - Around the clock: while `vars.NEWS_FLASH_24X7` is not `false`, the orchestrator keeps its 5-minute passes and its self-chain at night and at weekends.
     - At night (23:00–11:59 UTC) those passes dispatch only News Flash and the owner's Telegram command job.
     - At weekends, two blocks also dispatch, because neither has a weekday check:
       - from 12:00 to 22:59 UTC, the eleven hour-gated engines (SPX heartbeat, Company News, Free Data Health, SEC pulse and others);
       - from 14:00 to 21:59 UTC, Index Research.

       Each runs at most once per its own staleness interval, which is 18 to 360 minutes. These dispatches are not new: before this change, every completed News Flash run woke the orchestrator at weekends (`workflow_run`). What changes is that the chain, not those wake-ups, now sets their cadence, so they can reach their interval limit. A weekday check on those two blocks would stop it. That is a separate scheduling change and is not part of this one.
   - Kill switches: `vars.NEWS_FLASH_24X7=false` returns to weekday 08–23Z passes; `vars.ORCHESTRATOR_SELF_CHAIN=false` stops the chain altogether.
   - The cron stays as a fallback; a successful cron run also wakes the orchestrator (`workflow_run`).
6. **No pass from a guessed registry (fail closed).**
   - The run scans only after it restored the registry from bot-state, or bot-state confirmed there is none (`git cat-file -e`). A fetch or read failure skips the scan and the push.
   - An existing registry that is empty or not valid JSON stops the pass (`StateUnreadable`); it is never replaced by an empty one.
   - `scripts/news_flash_guard.py` holds the scan while any earlier run that ended in the last 65 minutes scanned but did not push its state (its persist step did not succeed).
     - The 65 minutes count from the run's last update (`updated_at`), which is never before its scan, so a run that queued for a long time is not released early.
     - A step that started but never concluded (the runner was lost) counts as having run.
     - Items older than the 60-minute window are never sent, so those sends cannot repeat.
     - A run history error also holds the scan.
   - The bot-state fetches force-update the remote-tracking ref (`+bot-state:`), so another writer's commits between restore and push cannot make the fetch fail.
   - The news registry keeps a single writer: this workflow, through `scripts/persist_news_flash_state.sh`.

## Checked locally

- Unit tests: SEC weights, one send across passes, `UNCONFIRMED` (timeout and unreadable reply) never resent, 429 retried later, 401 stops the pass, refusals bounded by the budget, the hourly cap, late first-seen counted once, unreadable registry never overwritten, guard decisions, workflow wiring.
- The restore step as written in the workflow, against a throwaway bot-state remote and a fake `gh`: clear, held after an unconfirmed push, history unavailable, bot-state unreachable, registry absent (empty start), and the persist after two other writers advanced bot-state.

## Not changed / limits

- The press wires stay gated. SEC filings are the only automated news source; they are official, but a form number does not say whether the content moves the price.
- Item weights are a reading of the SEC item definitions. They are not validated against price reaction.
- The cadence is about 5 minutes plus a run's start-up (about a minute), not real time.
- If the orchestrator chain breaks (a failed dispatch, a cancelled run), coverage resumes at the next delivered cron of either workflow.
- **Owner decision on GitHub's terms.** GitHub's Actions terms limit use to activity related to the repository's software project. An around-the-clock orchestrator keeps one runner busy most of the day, every day. The repository is public, so standard runner minutes are not billed, but the terms question is the owner's: `vars.NEWS_FLASH_24X7=false` turns the night and weekend passes off.
- To be measured after merge, from the Actions API and the pass logs (counts only):
  - runs per hour and the longest gap between scans;
  - sends per day;
  - `discovery_s` and `delivery_s` distributions;
  - cap hits.
