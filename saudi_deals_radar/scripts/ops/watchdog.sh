#!/usr/bin/env bash
# Watchdog for the radar's hourly chain (radar -> cadence -> radar ...).
# Woken by workflow_run events (delivered reliably here, unlike schedules):
#  - the cadence finished without success (e.g. 2026-12-02 "hosted runner lost communication") -> re-arm now;
#  - any other completion (radar or a passive heartbeat workflow) -> re-arm only if the chain is visibly
#    dead: no radar or cadence run active and the last radar run is older than STALE_MIN.
# It only ever dispatches saudi-deals-radar-cadence.yml, which itself never overlaps a radar run.
gh() { timeout 90 command gh "$@"; }  # a hung API call must never eat the job time budget
set -euo pipefail
RADAR_WF="saudi-deals-radar.yml"
CADENCE_WF="saudi-deals-radar-cadence.yml"
STALE_MIN="${RADAR_STALE_MIN:-75}"
TRIGGER="${TRIGGER_NAME:-manual}"
CONCLUSION="${TRIGGER_CONCLUSION:-}"

active() { # $1 = workflow file
  gh run list -R "$REPO" -w "$1" --branch main -L 10 --json status \
    --jq '[.[] | select(.status != "completed")] | length'
}

ra=$(active "$RADAR_WF"); ca=$(active "$CADENCE_WF")
last=$(gh run list -R "$REPO" -w "$RADAR_WF" --branch main -L 1 --json createdAt --jq '.[0].createdAt // empty')
age_min=99999
if [ -n "$last" ]; then age_min=$(( ( $(date -u +%s) - $(date -u -d "$last" +%s) ) / 60 )); fi
echo "trigger=$TRIGGER conclusion=${CONCLUSION:-n/a} radar_active=$ra cadence_active=$ca last_radar=${last:-none} (${age_min} min)"

reason=""
if [ "$TRIGGER" = "Radar Deals Saudi Cadence" ] && [ "$CONCLUSION" != "success" ]; then
  # Any non-success end. "cancelled" is NOT proof of supersession: on 2026-12-09 cadence 48331795054 hit its
  # job time limit (GitHub reports that as cancelled) and the chain stayed down 6.6 h. A real supersession
  # leaves the newer cadence active (ca > 0), so this re-arms only when nothing else is running.
  [ "$ra" -eq 0 ] && [ "$ca" -eq 0 ] && reason="cadence ended with '$CONCLUSION' and no radar/cadence run is active"
elif [ "$ra" -eq 0 ] && [ "$ca" -eq 0 ] && [ "$age_min" -ge "$STALE_MIN" ]; then
  reason="no radar/cadence run active and last radar run is ${age_min} min old"
fi

if [ -z "$reason" ]; then echo "chain healthy - nothing to do"; exit 0; fi
echo "::warning title=Radar chain re-armed::$reason"
for i in 1 2 3; do
  if gh workflow run "$CADENCE_WF" -R "$REPO" --ref main; then echo "cadence dispatched"; exit 0; fi
  sleep $(( i * 20 ))
done
echo "::error::could not dispatch the cadence after 3 attempts"
exit 1
