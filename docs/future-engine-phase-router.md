# Owner-local Future Engine phase router

The default command is a local, in-memory preview of independent PRE,
DURING and CONFIRMED research rule matches. The underlying must have a
validated fresh delayed bar from the paired report; the independently
captured options context must indicate an open session and be recent. A
conflict, closed capture, unverified or stale report is excluded. The direction
is a rule match, not an execution signal, calibrated probability or advice.

## Termux

Keep the router next to `future_engine_bridge.py` and
`future_engine_owner_console.py`. For the synthetic tests and the gated private
sender, use the exact central `options_radar/output_policy.py` from the
reviewed revision (download as `future_engine_output_policy.py` outside the
repository). Do not copy or publish runtime reports.

```sh
python future_engine_phase_router.py --self-test
python future_engine_phase_router.py
```

`NO_ELIGIBLE_RESEARCH_PHASES` is the expected result on a fresh closed-market
capture. Stale reports are rejected. No token entry or network access is needed
for the preview. The no-op does not prove that future signals will be profitable.

## Explicit private delivery (disabled by default)

Alpaca's public support guidance prohibits redistribution of its API data;
the applicable account/provider terms determine allowed personal use. See
<https://alpaca.markets/support/redistribute-alpaca-api> and the governing
account data agreements. **Do not set authorization variables just because
the credentials work.** If and only if the owner has verified permission for
private self-only derived notifications, the existing policy requires
`ALPACA_INTERNAL_DATA_USE_AUTHORIZED=true`,
`ALPACA_PRIVATE_ALERTS_AUTHORIZED=true`, and this router additionally requires
`GHAZI_PRIVATE_DERIVED_DELIVERY_VERIFIED=true` as the owner's explicit record.
No variable is created or enabled by this code. These records are not a license.

`--send` additionally requires verified bot username, actual private chat ID,
optional owner username, and explicit SEND consent. It rechecks the paired
reports and destination after consent, and delivers only the reviewed phase
labels, symbol and direction. There are no raw prices, headlines, option IDs,
AI recommendations or order endpoints. No scheduler or production bot/site
changes. No public delivery or third-party recipients.

The dedupe ledger resides in a private owner-only directory outside the repo,
containing only keyed opaque event markers, a random salt and attempt times.
Each session/symbol/phase/side is reserved in one SQLite transaction before
POST; duplicate, failed and ambiguous attempts do not automatically resend.
It is not a historical market store. Do not copy it to git, artifacts or logs.

Synthetic tests do not validate live phase quality or actual delivery; device
acceptance and provider terms verification are separate.
