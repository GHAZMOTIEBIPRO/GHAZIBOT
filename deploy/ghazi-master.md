# Private Linux monitor

This optional user service runs the existing private master on one Linux host.
It does not replace the GitHub market orchestrator or send Telegram messages.
Do not run a second scanner on the same credentials and state.

Use a private checkout at ~/GHAZIBOT and a Python 3.12 virtual environment
with requirements-omega-research.txt. The user service reads a mode 0600
~/.config/ghazi-master.env outside Git. Use absolute values for GHAZI_PYTHON
and GHAZI_MASTER_RESULTS. Use a dedicated private results directory and
retain the old directory for journal continuity. Never select a public export
directory. Set ALPACA_API_KEY and ALPACA_SECRET_KEY through the host's
secret management. The account owner must independently establish
ALPACA_INTERNAL_DATA_USE_AUTHORIZED=true and include alpaca in
DATA_TERMS_CONFIRMED only when internal use is permitted.

Install deploy/ghazi-master.service under ~/.config/systemd/user on an
always-on host with a persistent user manager. Validate with bash ghazi_master.sh
--test before enabling the user unit. Check master_health.json after startup.
Access denied exits with 77 and requires operator action. A blocked cycle
retains historical master_latest.json. RUNNING, missing, old or UNAVAILABLE
health cannot prove service availability. A research report may have partial
coverage. Check the individual provider timestamps and session before use.
Retain data only as permitted, monitor disk capacity and rotate private
master_YYYYMMDD_* snapshots according to the account retention policy.

## Independent history and access checks

* Run `bash ghazi_master.sh --check-sources` for the Alpaca status report.
  Read the fixed labels even if the command exits normally. A refusal by
  the API (401) calls for checking the paired data credentials in the host
  secret store. A 403 is an entitlement problem. Do not rotate or replace
  credentials just to address missing consent. Never send secrets in chat.
* The private-market-scan workflow runs an independent history job on the
  existing cadence only when explicitly enabled. For manual use, install
  the repository runtime requirements and use
  `bash ghazi_master.sh --alternative-history`. The job uses a separate
  MASSIVE_API_KEY secret and requires documented non-display permission
  before setting MASSIVE_NONDISPLAY_LICENSE_CONFIRMED=true. Limit the
  comma-separated MASSIVE_INTRADAY_AUTHORIZED_TICKERS variable to licensed
  instruments drawn from I:NDX, I:SPX, QQQ and SPY. Neither an individual
  account nor EOD access alone is evidence of those rights.
* The historical job reads the previous four exchange sessions. It runs the
  existing price-only technical calculations in memory for complete 5m
  and 15m frames. No price, signal or technical value leaves the process.
  The exchange calendar handles early closes. The optional job consumes at
  most four requests per run. It is never an OPRA or intraday live feed.
  ACCESS_DENIED never causes an index to be filled with an ETF price.
* Per-fold oos_diagnostics is retrospective. A positive Brier gain means a
  lower error than the referenced constant forecast. A threshold crossing is
  counted before overlap and risk controls. It is not a fill or a return.
