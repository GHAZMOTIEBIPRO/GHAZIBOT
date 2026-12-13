#!/usr/bin/env bash
# Operational health of the Saudi Deals Radar -> one GitHub issue that the owner is notified about.
# Opens (or refreshes) the issue when the radar cannot heal itself; comments and closes it on recovery.
# Reads only run metadata and the public deals.json timestamp. Never fails the job on API hiccups.
gh() { timeout 90 command gh "$@"; }  # a hung API call must never eat the job time budget
set -uo pipefail
WF="saudi-deals-radar.yml"
TITLE="تنبيه تشغيلي: رادار الخصومات السعودية"
MAX_AGE_H="${RADAR_MAX_DATA_AGE_H:-6}"
problems=()

concl=$(gh run list -R "$REPO" -w "$WF" --branch main -L 3 --json status,conclusion \
  --jq '[.[] | select(.status == "completed") | .conclusion] | join(",")' 2>/dev/null || echo "")
if [ -n "$concl" ] && ! grep -q success <<<"$concl" && [ "$(tr ',' '\n' <<<"$concl" | wc -l)" -ge 3 ]; then
  problems+=("آخر 3 دورات إنتاجية لم تنجح: ${concl}")
fi

as_of=$(gh api "repos/$REPO/contents/deals.json?ref=deals-radar-data" -H "Accept: application/vnd.github.raw" 2>/dev/null \
  | jq -r '.dataAsOf // empty' 2>/dev/null || echo "")
if [ -z "$as_of" ]; then
  problems+=("تعذر قراءة deals.json من فرع deals-radar-data")
else
  age_h=$(( ( $(date -u +%s) - $(date -u -d "$as_of" +%s) ) / 3600 ))
  echo "data as of $as_of (${age_h}h old); last conclusions: ${concl:-none}"
  if [ "$age_h" -ge "$MAX_AGE_H" ]; then problems+=("آخر تحديث ناجح للبيانات قبل ${age_h} ساعة (${as_of})"); fi
fi

issue=$(gh issue list -R "$REPO" --state open -L 100 --json number,title \
  --jq ".[] | select(.title == \"$TITLE\") | .number" 2>/dev/null | head -1)
runs_url="https://github.com/$REPO/actions/workflows/$WF"

if [ "${#problems[@]}" -gt 0 ]; then
  body="المحرك لم يستطع معالجة المشكلة آليًا حتى الآن:"$'\n'
  for p in "${problems[@]}"; do body+="- $p"$'\n'; done
  body+=$'\n'"آخر فحص: $(TZ=Asia/Riyadh date '+%F %H:%M') بتوقيت الرياض."$'\n'"سجلات التشغيل: $runs_url"$'\n'
  body+="الموقع يستمر في عرض آخر بيانات صحيحة مع وقت آخر تحديث ناجح، والتاريخ السعري محفوظ."$'\n'
  body+="إيقاف التشغيل الآلي مؤقتًا: متغير المستودع RADAR_AUTOCHAIN = false."
  if [ -z "$issue" ]; then
    gh issue create -R "$REPO" --title "$TITLE" --body "$body" || echo "::warning::could not open alert issue"
  else
    gh issue edit "$issue" -R "$REPO" --body "$body" || echo "::warning::could not refresh alert issue"
  fi
  echo "::warning title=Radar health::${problems[*]}"
elif [ -n "$issue" ]; then
  gh issue close "$issue" -R "$REPO" --comment "تعافى المحرك آليًا: آخر تحديث ناجح ${as_of}. $(TZ=Asia/Riyadh date '+%F %H:%M') بتوقيت الرياض." \
    || echo "::warning::could not close alert issue"
fi
exit 0
