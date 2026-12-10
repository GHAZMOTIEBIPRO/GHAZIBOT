# 24x7 News Flash: why it sent nothing, and the loop that replaces the cron (2026-12-10)

Owner decision 2 (2026-12-09): run news through the central orchestrator, measure discovery and delivery
speed, prevent duplicates, cover the whole day.

## What was measured before the change

| Check | Result |
|---|---|
| Live sources in run 48303157423 (12-09 12:35Z) | SEC EDGAR latest filings only. GlobeNewswire, Business Wire and PR Newswire: `SOURCE_TERMS_BLOCKED`. Alpha Vantage and Finnhub: no key. |
| That run | discovered=200, fresh_material=0, sent=0 |
| News-flash state commits on bot-state, 2026-11-10 to 12-09 | 2 (one send on 12-07, one prune) |
| The one send | `8-K … Acquisition Corp II: أحداث أخرى` scored 4 on the word "acquisition" in the company name; the filing itself was an "other events" 8-K |
| Every SEC label (12 items, 6 forms) through `classify_materiality` | 0 of 18 reach the send line (≥ 2) |
| Cron deliveries of `2,7,…,57 * * * *` on 12-09 | 2 of 288 |

Cause: an SEC event's headline is an Arabic label plus the company name, while materiality was read from
English keywords. A label never matched; only a company name could, and then wrongly.

## Changes

1. **Weight from the filing itself.** `NewsEvent.tags` carries the form and 8-K items. `sec_current_feed.materiality` weighs them by the item's SEC meaning:
   - 5: 1.03 bankruptcy, 3.01 delisting notice, 4.02 non-reliance on past financials.
   - 4: 1.05, 2.01, 2.04, 3.02, 5.01, and form 424B5.
   - 3: 1.01, 1.02, 2.05, 2.06, 3.03, 4.01, and forms S-1 and Schedule 13D.
   - Routine items stay below the line: 2.02 results, 5.02, 7.01, 8.01, 5.07, 9.01, 13D/A and 6-K.
   - An amendment ranks one lower.
   - Adverse (shown as negative): 1.03, 3.01, 4.02, 3.02 and 424B5. Everything else is undirected.
   - The company name is never scored.
2. **Delivery outcomes.**
   - A transport loss or a 5xx is recorded `UNCONFIRMED` and never resent. Telegram may have accepted it.
   - An explicit refusal is recorded `REFUSED_<status>` and is final; 401/403 stop the pass.
   - Only an explicit 429, after the transport's own bounded backoff, leaves the item for a later pass.
   - State is saved after every send. Before, an exception lost the records of messages already sent in the same run, so the next run could repeat them.
3. **Rolling cap.**
   - At most `NEWS_FLASH_MAX_PER_HOUR` (6) sent or unconfirmed per 60 minutes, most material first.
   - Items held back stay eligible while inside the 60-minute window.
4. **Latency fields on every sent record.**
   - `first_seen_at`.
   - `discovery_s`: from SEC acceptance time to first seen.
   - `delivery_s`: from first seen to Telegram's accept.
   - Each pass logs max and median.
   - `late_first_seen` counts material filings first seen after the window (a coverage gap or a late feed).
     The first pass after deploy counts the backlog once.
5. **Cadence.**
   - Each run scans every 120 s for about 50 minutes, then dispatches its successor; the concurrency group keeps one running and one pending.
   - SEC fair access allows 10 requests a second; a pass makes 5.
   - Kill switch: `vars.NEWS_FLASH_SELF_CHAIN=false`.
   - After 3 consecutive failed passes the run ends without a successor.
   - Every orchestrator pass restarts the chain if no news run is active or queued and none was created in the last 10 minutes. An API error dispatches nothing.
   - The cron stays as a fallback.
   - The news registry keeps a single writer: this workflow, through `scripts/persist_news_flash_state.sh`.

## Not changed / limits

- The press wires stay gated. SEC filings are the only automated news source; they are official, but a form number does not say whether the content moves the price.
- Item weights are a reading of the SEC item definitions. They are not validated against price reaction.
- Off orchestrator hours (weekday nights, weekends) the chain depends on its own hand-over plus the cron. If a hand-over fails on a weekend, coverage resumes at the next cron delivery or Monday 08:00Z.
- To be measured after merge, from the Actions API and the pass logs (counts only):
  - runs per hour and the longest gap between scans;
  - sends per day;
  - `discovery_s` and `delivery_s` distributions;
  - cap hits.
