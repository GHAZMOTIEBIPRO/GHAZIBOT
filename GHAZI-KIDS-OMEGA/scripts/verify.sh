#!/bin/bash
# Full local verification: scheduler tick, unit/acceptance tests, lint, docker availability.
cd "$(dirname "$0")/.."
echo "== scheduler --once"; python3 scripts/scheduler.py --once 2>&1 | tail -3
echo "== pytest"; python3 -m pytest -q tests 2>&1 | tail -3
echo "== ruff"; ruff check . | tail -1
echo "== docker"; if docker info > /dev/null 2>&1; then echo docker-ok; else echo docker-daemon-unavailable; fi
