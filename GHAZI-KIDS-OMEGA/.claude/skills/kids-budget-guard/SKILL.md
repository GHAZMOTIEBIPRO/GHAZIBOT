---
name: kids-budget-guard
description: "Enforce zero paid service spend unless separately approved and measure actual production economics."
disable-model-invocation: true
---

# kids-budget-guard

## Procedure
- Default paid service budget SAR 0. Deny paid API, subscriptions, cloud GPUs and chargeable operations until exact provider/cap approved. Do not use free tiers if commercial terms or billing risk are unclear.
- Record hardware, electricity, disk, render minutes, labor and API costs separately; local/free software does not mean total production is free.
- Use cache, reusable original rigs, proxy preview, incremental render, short benchmark and selective skill invocation. Avoid unneeded model downloads or duplicate frameworks. Compare quality per render minute rather than number of clips alone.
- Limit tokens by loading only required skill files, summarizing command output, persisting state in files and avoiding repeated whole-project scans. Do not lower child safety or review quality to save tokens.
## Output
budget.json, cost ledger per asset/video, decision for next render. If cost cannot be calculated, mark unknown and block paid spend.
