#!/usr/bin/env bash
# Push the 24x7 news-flash registry to bot-state when it differs from the last pushed copy.
# Single writer: only news-flash-24x7.yml runs this, one job at a time (its concurrency group).
# Usage: persist_news_flash_state.sh <current state json> <last pushed copy>
set -euo pipefail

current="$(realpath -m "${1:-data/live/news_flash_24x7.json}")"
previous="$(realpath -m "${2:-.news-flash-before/news_flash_24x7.json}")"
worktree="${RUNNER_TEMP:-/tmp}/ghazi-news-bot-state"

if [[ ! -s "$current" ]]; then
  echo "No flash state to persist"
  exit 0
fi
if [[ -s "$previous" ]] && cmp -s "$previous" "$current"; then
  echo "News flash state unchanged; no bot-state commit"
  exit 0
fi

git fetch origin +bot-state:refs/remotes/origin/bot-state --depth=20
git worktree remove --force "$worktree" >/dev/null 2>&1 || true
rm -rf "$worktree"
git worktree prune
git worktree add --detach "$worktree" origin/bot-state
mkdir -p "$worktree/state/news"
cp "$current" "$worktree/state/news/news_flash_24x7.json"
cd "$worktree"
git config user.name "BLACK BOX Omega State Vault"
git config user.email "actions@users.noreply.github.com"
git add state/news/news_flash_24x7.json
if git diff --cached --quiet; then
  echo "News flash state already current"
  mkdir -p "$(dirname "$previous")"
  cp "$current" "$previous"
  exit 0
fi
git commit -q -m "state: update 24x7 news flash [skip ci]"

for attempt in 1 2 3; do
  git fetch origin +bot-state:refs/remotes/origin/bot-state --depth=20
  if git rebase -q origin/bot-state; then
    if git push -q origin HEAD:bot-state; then
      echo "News flash state persisted"
      mkdir -p "$(dirname "$previous")"
      cp "$current" "$previous"
      exit 0
    fi
  else
    git rebase --abort || true
  fi
  sleep $((attempt * 2))
done
echo "Could not persist news flash state after retries" >&2
exit 1
