---
name: kids-market-intelligence
description: "Research current public YouTube demand for original age-appropriate Shorts using verifiable aggregate metrics."
disable-model-invocation: true
---

# kids-market-intelligence

## Inputs
Target age band (default test 4–6 or 7–9 separately), languages, candidate topics, region, budget.
## Procedure
- Use official YouTube Data API public search/list, Google Trends and permitted aggregate sources; record date/time, query, source URL, video ID and public stats. Fetch public samples only; cache responses and obey quotas.
- Compare views per day (views / max(age_days,1)), channel baseline using comparable recent videos if available, topic demand proxies, and production feasibility. Distinguish search interest from views, estimates from observations; public data cannot prove competitor revenue or retention.
- Filter out copied characters, unsafe stunts, misleading education, content farms and child-targeted manipulation. Do not collect children's comments, profiles, identifiers or behavioral profiles.
- Rank 0–100: demand 20, growth 15, competition opportunity 15, brand fit 15, educational/entertainment value 15, economics 10, feasibility 10. Use transparent normalization within sample; mark unavailable inputs, never invent values; treat scores as experimental.
## Output
research.json with sources, sample size, missing fields, timestamps and 5 candidate concepts. Each concept must have an original creative angle, age fit, estimated render cost, and evidence level. No claim of virality guaranteed.
