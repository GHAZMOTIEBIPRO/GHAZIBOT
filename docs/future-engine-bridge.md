# Future Engine: read-only owner-local adapter

`scripts/future_engine_bridge.py` consumes the paired locally generated
`~/.ghazi-sync/latest.json` and `~/.ghazi-fusion/latest.json` reports in memory.
It is intentionally separate from existing production state writers and
workflows. No provider request, public export, persistent copy, Telegram
send, broker action, or model promotion is performed. Do not run on Actions.

## Owner's Termux installation

Copy the script into the existing local Future Engine directory, then run:

```sh
python future_engine_bridge.py --self-test
python future_engine_bridge.py
```

The second command expects the existing market sync and fusion reports to be
recent (within 15 minutes) and paired, successful authentication. Older input
reports fail closed; the capture time is not a quote timestamp. A closed
options capture cannot admit a phase for review. Indicative options remain
context only. The six configured symbols match the initial local watchlist.

## Interface for a future private consumer

`bridge(sync, fusion, clock)` returns the versioned `ghazi.future-bridge.v1`
research context with fixed labels, the configured symbols and individual
phase, historical range, option, news and filing paths. `local_context()`
reads the owner's local reports only outside CI. `render()` is a local
preview. No production bot or website consumes this interface yet. Do not
persist the output, add it to a public payload, or attach it to an Actions
artifact. A future private Telegram consumer must separately pass the
existing `output_policy.py` source and verified private-destination checks.
The public website cannot receive the protected market-derived fields.

## Tests and limitations

Run the embedded synthetic tests with `--self-test`; the pytest wrapper also
exposes these tests to the normal repository CI. They prove input acceptance,
refusal and output allowlisting, not predictive performance, live market
freshness, license permission, or production deployment. No new state writer
or workflow was introduced.
