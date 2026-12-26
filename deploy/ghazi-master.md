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
