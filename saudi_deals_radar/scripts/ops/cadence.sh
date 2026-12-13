#!/usr/bin/env bash
# Hourly cadence for the Saudi Deals Radar (GitHub schedules are best-effort and are skipped for hours here).
# Chain: radar run ends -> dispatches this workflow -> sleep until (last radar run + interval) -> dispatch radar.
# Never starts a radar run while one is queued or running; the radar's own concurrency group serialises too.
gh() { timeout 90 command gh "$@"; }  # a hung API call must never eat the job time budget
set -euo pipefail
WF="saudi-deals-radar.yml"
INTERVAL_MIN="${RADAR_INTERVAL_MIN:-60}"
MAX_SLEEP=3420   # job timeout is 62 min

active_runs() {
  gh run list -R "$REPO" -w "$WF" --branch main -L 10 --json status \
    --jq '[.[] | select(.status != "completed")] | length'
}

last=$(gh run list -R "$REPO" -w "$WF" --branch main -L 1 --json createdAt --jq '.[0].createdAt // empty')
now=$(date -u +%s)
if [ -n "$last" ]; then due=$(( $(date -u -d "$last" +%s) + INTERVAL_MIN * 60 )); else due=$now; fi
wait=$(( due - now ))
[ "$wait" -lt 0 ] && wait=0
[ "$wait" -gt "$MAX_SLEEP" ] && wait=$MAX_SLEEP
echo "last radar run: ${last:-none}; next due: $(date -u -d "@$due" +%FT%TZ); sleeping ${wait}s"
sleep "$wait"

# The run that dispatched this one is finished by now; anything still active is a real overlap.
n=$(active_runs)
if [ "$n" -gt 0 ]; then
  echo "a radar run is queued or running ($n); it re-arms the cadence when it ends"
  exit 0
fi
for i in 1 2 3; do
  if gh workflow run "$WF" -R "$REPO" --ref main; then echo "radar run dispatched at $(date -u +%FT%TZ)"; exit 0; fi
  sleep $(( i * 20 ))
done
echo "::error::could not dispatch the radar after 3 attempts (the watchdog re-arms on this failure)"
exit 1
