---
name: cost-optimization
description: Before adding any service or scaling production. Covers: cost-optimization.
---

# cost-optimization

## When to use
Before adding any service or scaling production.

## Tools
engines/control.py spend()/BudgetExceeded, configs/budget.json, caches (lru_cache sprites/backgrounds, TTS content-hash cache, stage skip)

## Steps
1. Every paid call goes through spend(); budget 0 → refused.
2. Reuse sprites/backgrounds; incremental render (stages skip when done).
3. Track infra cost separately (reports/COST_REPORT.md).

## Inputs / outputs
In: planned spend. Out: allowed/refused + ledger row.

## Success criteria
Paid spend = 0 without written approval.

## Failure cases
BudgetExceeded → ask the owner.

## Tests
test_19_cost_guard_blocks_paid_spend

## Free alternatives
Everything in the current engine.

## References
- reports/COST_REPORT.md

## Safety controls
Never purchase or subscribe without the owner's approval.
