---
name: kids-operations
description: "Build a reliable low-cost persistent media production scheduler and failure-safe job ledger."
disable-model-invocation: true
---

# kids-operations

## Procedure
- Design phases DISCOVER → SCRIPT → STORYBOARD → ASSETS → RENDER → QA → SAFETY/RIGHTS → REVIEW → UPLOAD → VERIFY → ANALYZE. Use SQLite/Postgres transaction state and immutable artifact hashes. No job may skip gates.
- Run local worker or approved host with queue and scheduler. Use official n8n skills if selected; start with simple Python worker if it avoids complexity. Keep dashboard separate from heavy rendering. Never imply Claude chat alone runs 24/7.
- Implement retry limits, exponential backoff, locks, recovery from crash, stale job reconciliation, audit log, health check, pause/kill switch, dry run, approved release. Secrets in protected environment/secret manager.
- Apply rate and quota caps, safe concurrency, backups, test restore, and idempotency. Store no personal data about children.
## Acceptance
Simulate timeout, interrupted render, duplicate enqueue, missing license, failed safety gate, expired OAuth, and failed upload; each must hold safely. Produce test logs and actual deployment state; never claim background execution without running service.
