#!/bin/bash
# Live KVM smoke against the separate dev Node. Does not talk to $HOME/Corvus-Node.
# Organization: Black Rain Labs — Research & Development Division
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

operator_home() {
  echo "${HOME}"
}

PREFIX="${CORVUS_NODE_DEV_PREFIX:-$(operator_home)/Corvus-Node-dev}"
ENVF="$PREFIX/env"
if [[ ! -r "$ENVF" ]]; then
  echo "corvus: live-test Node is not installed; run make dev-live" >&2
  exit 2
fi
set -a
# shellcheck disable=SC1090
. "$ENVF"
set +a
export CORVUS_NODE_SMOKE=1
export CORVUS_NODE_SMOKE_TARGET=dev
cd "$ROOT"
exec "$ROOT/.venv/bin/pytest" tests/test_kvm_smoke.py -q
