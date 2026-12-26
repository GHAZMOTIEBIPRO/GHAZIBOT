#!/usr/bin/env bash
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ -z "${GHAZI_MASTER_RESULTS:-}" && -d /omega/results ]]; then
  export GHAZI_MASTER_RESULTS=/omega/results
fi
export GHAZI_MASTER_RESULTS="${GHAZI_MASTER_RESULTS:-${HOME:?}/.local/state/ghazi-master}"
exec "${GHAZI_PYTHON:-python3}" -m ghazi_omega_core.radar_v8.master "$@"
