#!/bin/bash
# Refresh this checkout into the separate live-test Node. Leaves $HOME/Corvus-Node alone.
# Organization: Black Rain Labs — Research & Development Division
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ACTION="${1:-up}"

operator_home() {
  if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    getent passwd "$SUDO_USER" | cut -d: -f6
    return
  fi
  echo "${HOME}"
}

PREFIX="${CORVUS_NODE_DEV_PREFIX:-$(operator_home)/Corvus-Node-dev}"
UNIT="corvus-node-dev.service"

drop_operator_env() {
  unset CORVUS_NODE_PREFIX CORVUS_NODE_KERNEL CORVUS_NODE_ROOTFS
  unset CORVUS_NODE_FIRECRACKER CORVUS_NODE_JAILER CORVUS_NODE_RUNTIME_DIR
  unset CORVUS_NODE_JAIL_DIR CORVUS_NODE_ENV_FILE CORVUS_NODE_VSOCK_PORT
  unset CORVUS_NODE_GUEST_CID
}

need_sudo() {
  if [[ "$(id -u)" -eq 0 ]]; then
    return 0
  fi
  if sudo -n true 2>/dev/null; then
    return 0
  fi
  echo "corvus: live-test Node needs root for jailer. Enter the sudo password when asked." >&2
  echo "corvus: the password is not stored." >&2
  if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v zenity >/dev/null; then
    local askpass
    askpass="$(mktemp)"
    cat >"$askpass" <<'EOF'
#!/bin/sh
exec zenity --password --title="Corvus-Node live-test" --text="Sudo password for the live-test Node. It is not stored."
EOF
    chmod 700 "$askpass"
    SUDO_ASKPASS="$askpass" sudo -A -v
    rm -f "$askpass"
    return
  fi
  if command -v pkexec >/dev/null; then
    echo "corvus: opening the desktop password prompt" >&2
    pkexec /usr/bin/true
    if sudo -n true 2>/dev/null; then
      return 0
    fi
  fi
  echo "corvus: this shell has no password prompt. In a terminal run: sudo -v" >&2
  echo "corvus: then run make dev-live again." >&2
  sudo -v
}

case "$ACTION" in
  up | refresh)
    drop_operator_env
    echo "corvus: refreshing the guest payload from this checkout"
    CORVUS_NODE_REFRESH_PAYLOAD=1 bash "$ROOT/guest/bake.sh"
    need_sudo
    echo "corvus: installing the live-test Node into $PREFIX"
    sudo env \
      CORVUS_NODE_DEV=1 \
      CORVUS_NODE_PREFIX="$PREFIX" \
      CORVUS_NODE_CACHE="$ROOT/.cache/corvus-node" \
      CORVUS_NODE_PIP_SRC="$ROOT" \
      bash "$ROOT/packaging/install.sh"
    echo "corvus: live-test Node is $PREFIX ($UNIT)"
    echo "corvus: next: make smoke-dev"
    ;;
  down)
    need_sudo
    if command -v systemctl >/dev/null; then
      sudo systemctl stop "$UNIT" || true
    fi
    echo "corvus: live-test Node stopped. Operator Corvus-Node is unchanged."
    ;;
  status)
    if [[ -x "$PREFIX/venv/bin/python" ]]; then
      "$PREFIX/venv/bin/python" -c "import corvus_node; print('dev', corvus_node.__version__)"
    else
      echo "dev: not installed"
    fi
    if command -v systemctl >/dev/null; then
      systemctl is-active "$UNIT" || true
    fi
    ;;
  *)
    echo "usage: packaging/dev-live.sh up|down|status" >&2
    exit 2
    ;;
esac
