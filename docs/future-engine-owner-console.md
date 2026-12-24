# Future Engine owner console

A separate local-only consumer of the Future Bridge's fixed research labels.
The production bot, public website, orchestration and state branches are not
changed. The public Git repository must never receive actual report data.

Run from the same directory as `future_engine_bridge.py` on the owner's phone:

```sh
python future_engine_owner_console.py --self-test
python future_engine_owner_console.py
python future_engine_owner_console.py --dashboard
python future_engine_owner_console.py --test-bot
```

The default invocation is an Arabic console preview. `--dashboard` opens a
5-minute, randomly scoped loopback-only HTTP view at 127.0.0.1. It reads fresh
local context on request, disallows external content and script execution,
does not cache or write reports, and expires. This is not a hosted website.

`--test-bot` is an explicit manual connectivity probe, not an automatic
research alert. It uses the owner's existing `TELEGRAM_BOT_TOKEN`,
`TELEGRAM_OWNER_CHAT_ID`, `TELEGRAM_EXPECTED_BOT_USERNAME` and optionally
`TELEGRAM_OWNER_USERNAME` from the local environment, or prompts locally
(hidden token entry; do not paste tokens into chat, shell history or git).
The bot username, positive numeric owner chat ID and private chat type must
match Telegram's API, and the owner must type `SEND`. No webhook or polling
settings are changed. No report is read by this mode. The only payload is a
constant diagnostic message with no market information; a positive message ID
and matching private receipt are required for `TEST_MESSAGE_DELIVERED`.
There are no retries. If a send outcome is unconfirmed, inspect the actual
chat before considering another manual test; do not blindly repeat it.

Real private research alerts remain deliberately disabled until separate
source permission, attestation, destination and alert/dedupe gates have been
verified. The existence of a credential is not permission to distribute data.
The current view never upgrades indicative options into actionable prices.

The synthetic self-tests exercise private chat verification, message receipt,
consent, refusal, no retries and rendering allowlisting. They do not establish
actual bot delivery or real-market performance. Device acceptance is separate.
