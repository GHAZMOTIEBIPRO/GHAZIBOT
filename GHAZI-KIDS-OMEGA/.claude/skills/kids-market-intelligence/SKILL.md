---
name: kids-market-intelligence
description: Choosing topics, studying competitors, scoring ideas, or reading our channel's results. Covers: youtube-market-intelligence, youtube-shorts-research, trend-discovery, competitor-analysis, keyword-research, content-gap-analysis, opportunity-scoring, audience-analytics, content-performance-analysis.
---

# kids-market-intelligence

## When to use
Choosing topics, studying competitors, scoring ideas, or reading our channel's results.

## Tools
engines/research/youtube_scan.py (YouTube Data API key), engines/research/opportunity.py, engines/analytics, WebSearch for policy/news

## Steps
1. Set YOUTUBE_API_KEY (public data only) and run `python studio.py research`.
2. Read data/research/scan_*.json: views/day, views-to-subs outliers among channels < 50k subs, made_for_kids flag.
3. Turn findings into idea signals (0..1) with `evidence` links; mark signals_are_estimates.
4. Run `python studio.py rank`; gates first, then the 100-point score.
5. After >= 10 own videos, call update_weights() with real outcomes.

## Inputs / outputs
In: queries per market. Out: scan JSON, idea_ranking.json.

## Success criteria
Declared sample size; every signal traceable to evidence; blocked ideas score 0.

## Failure cases
No key → scan returns ok=false (nothing invented). 403 → stop, never work around. Quota exhausted → resume next day.

## Tests
tests/test_acceptance.py::test_01_*, test_02_*

## Free alternatives
YouTube Data API free quota (10k units/day); Google Trends web UI manually.

## References
- https://developers.google.com/youtube/v3
- https://developers.google.com/youtube/analytics
- https://trends.google.com/

## Safety controls
Public statistics only; no personal data, no data about child viewers; label ACTUAL vs ESTIMATE.
- Pack guidance (skills pack v1): see PACK_GUIDANCE.md in this folder.
