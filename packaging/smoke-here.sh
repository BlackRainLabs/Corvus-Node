#!/bin/bash
# Live smoke from this checkout. Uses the machine's passwordless wrapper when present.
# Organization: Black Rain Labs — Research & Development Division
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WRAPPER="/usr/local/sbin/corvus-node-kvm-smoke"

if [[ "$(id -u)" -eq 0 ]]; then
  export CORVUS_NODE_SMOKE=1
  cd "$ROOT"
  exec "$ROOT/.venv/bin/pytest" tests/test_kvm_smoke.py -q "$@"
fi

if [[ -x "$WRAPPER" ]]; then
  exec sudo -n "$WRAPPER" "$@"
fi

echo "corvus: live smoke from this session needs the passwordless wrapper" >&2
echo "corvus: $WRAPPER" >&2
echo "corvus: or run make dev-live in a terminal that can answer sudo." >&2
exit 2
