#!/bin/bash
# Privileged install into $HOME/Corvus-Node. Jailer chroots stay /var/lib/corvus-node.
# CORVUS_NODE_DEV=1 installs a separate live-test Node and leaves the operator unit alone.
# Organization: Black Rain Labs — Research & Development Division
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON_SYS="${PYTHON:-$(command -v python3)}"
GROUP="${CORVUS_NODE_GROUP:-corvus}"
UNIT_DIR="${UNIT_DIR:-/etc/systemd/system}"
DEV="${CORVUS_NODE_DEV:-0}"
if [[ "$DEV" == "1" ]]; then
  JAIL_DIR="${CORVUS_NODE_JAIL_DIR:-/var/lib/corvus-node-dev}"
  UNIT_NAME="${CORVUS_NODE_UNIT:-corvus-node-dev.service}"
else
  JAIL_DIR="${CORVUS_NODE_JAIL_DIR:-/var/lib/corvus-node}"
  UNIT_NAME="${CORVUS_NODE_UNIT:-corvus-node.service}"
fi

operator_home() {
  if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    getent passwd "$SUDO_USER" | cut -d: -f6
    return
  fi
  echo "${HOME}"
}

if [[ -n "${CORVUS_NODE_PREFIX:-}" ]]; then
  PREFIX="$CORVUS_NODE_PREFIX"
elif [[ "$DEV" == "1" ]]; then
  PREFIX="$(operator_home)/Corvus-Node-dev"
else
  PREFIX="$(operator_home)/Corvus-Node"
fi
VENV="$PREFIX/venv"
BIN_DIR="$PREFIX/bin"
RUNTIME_DIR="${CORVUS_NODE_RUNTIME_DIR:-$PREFIX/run}"
ASSETS="$PREFIX/assets"
ENV_FILE="${CORVUS_NODE_ENV_FILE:-$PREFIX/env}"
CACHE="${CORVUS_NODE_CACHE:-$ROOT/.cache/corvus-node}"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "corvus: privileged install requires root (./install.sh invokes sudo)" >&2
  exit 1
fi

if [[ ! -x "$PYTHON_SYS" ]]; then
  echo "corvus: python not found; set PYTHON=" >&2
  exit 1
fi

if ! getent group "$GROUP" >/dev/null; then
  groupadd --system "$GROUP"
fi
OP_USER="${SUDO_USER:-}"
if [[ -n "$OP_USER" && "$OP_USER" != "root" ]]; then
  usermod -aG "$GROUP" "$OP_USER"
fi

install -d -m 0750 -o root -g "$GROUP" "$PREFIX" "$VENV" "$RUNTIME_DIR" "$ASSETS" "$JAIL_DIR"
install -d -m 0755 -o root -g "$GROUP" "$BIN_DIR"

"$PYTHON_SYS" -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip
PIP_SRC="${CORVUS_NODE_PIP_SRC:-$ROOT}"
"$VENV/bin/python" -m pip install "$PIP_SRC"
if [[ "$DEV" != "1" ]]; then
  if ! "$VENV/bin/python" -m pip install PySide6; then
    echo "corvus: GUI extras skipped (PySide6); CLI is available (corvus gui needs them)" >&2
  fi
fi
chown -R root:"$GROUP" "$VENV"
chmod -R u=rwX,g=rX,o= "$VENV"

copy_asset() {
  local src="$1"
  local name
  name="$(basename "$src")"
  if [[ -f "$src" ]]; then
    cp -a "$src" "$ASSETS/$name"
    if [[ -f "${src}.sha256" ]]; then
      cp -a "${src}.sha256" "$ASSETS/${name}.sha256"
    fi
    echo "$ASSETS/$name"
    return 0
  fi
  echo "$src"
}

KERNEL="${CORVUS_NODE_KERNEL:-}"
ROOTFS="${CORVUS_NODE_ROOTFS:-}"
FIRECRACKER="${CORVUS_NODE_FIRECRACKER:-}"
JAILER="${CORVUS_NODE_JAILER:-}"
if [[ -z "$KERNEL" ]]; then
  KERNEL="$(copy_asset "$CACHE/vmlinux")"
fi
if [[ -z "$ROOTFS" ]]; then
  ROOTFS="$(copy_asset "$CACHE/rootfs.ext4")"
fi
if [[ -z "$FIRECRACKER" ]]; then
  FIRECRACKER="$(copy_asset "$CACHE/firecracker")"
fi
if [[ -z "$JAILER" ]]; then
  JAILER="$(copy_asset "$CACHE/jailer")"
fi
chown -R root:"$GROUP" "$ASSETS"
chmod -R u=rwX,g=rX,o= "$ASSETS"

{
  echo "CORVUS_NODE_PREFIX=$PREFIX"
  echo "CORVUS_NODE_KERNEL=$KERNEL"
  echo "CORVUS_NODE_ROOTFS=$ROOTFS"
  echo "CORVUS_NODE_FIRECRACKER=$FIRECRACKER"
  echo "CORVUS_NODE_JAILER=$JAILER"
  echo "CORVUS_NODE_RUNTIME_DIR=$RUNTIME_DIR"
  echo "CORVUS_NODE_JAIL_DIR=$JAIL_DIR"
  if [[ "$DEV" == "1" ]]; then
    echo "CORVUS_NODE_VSOCK_PORT=${CORVUS_NODE_VSOCK_PORT:-4040}"
    echo "CORVUS_NODE_GUEST_CID=${CORVUS_NODE_GUEST_CID:-4}"
    echo "XDG_STATE_HOME=$PREFIX/state"
    echo "XDG_CONFIG_HOME=$PREFIX/config"
    echo "XDG_DATA_HOME=$PREFIX/data"
  fi
} >"$ENV_FILE"
chmod 0640 "$ENV_FILE"
chown root:"$GROUP" "$ENV_FILE"

cat >"$BIN_DIR/corvus" <<EOF
#!/bin/bash
# Corvus-Node operator CLI. Regain group corvus without newgrp (sg).
set -eu
PREFIX="$PREFIX"
GROUP="$GROUP"
have_group() {
  id -nG 2>/dev/null | tr ' ' '\\n' | grep -qx "\$GROUP"
}
if ! have_group; then
  exec sg "\$GROUP" -c "\$(printf '%q ' "\$0" "\$@")"
fi
ENVF="\$PREFIX/env"
if [ -r "\$ENVF" ]; then
  set -a
  # shellcheck disable=SC1090
  . "\$ENVF"
  set +a
fi
exec "\$PREFIX/venv/bin/python" -m corvus_node "\$@"
EOF
chmod 0755 "$BIN_DIR/corvus"
chown root:"$GROUP" "$BIN_DIR/corvus"
ln -sfn "$BIN_DIR/corvus" "$BIN_DIR/corvus-node"
if [[ "$DEV" != "1" ]]; then
  install -d -m 0755 /usr/local/bin
  install -m 0755 "$BIN_DIR/corvus" /usr/local/bin/corvus
  ln -sfn /usr/local/bin/corvus /usr/local/bin/corvus-node
fi

sed \
  -e "s|PYTHON_PLACEHOLDER|$VENV/bin/python|" \
  -e "s|ENV_FILE_PLACEHOLDER|$ENV_FILE|" \
  -e "s|UNIT_DESC_PLACEHOLDER|$([[ "$DEV" == "1" ]] && echo "Corvus-Node dev live-test daemon" || echo "Corvus-Node privileged Node daemon")|" \
  "$ROOT/packaging/corvus-node.service.in" \
  >"$UNIT_DIR/$UNIT_NAME"
chmod 0644 "$UNIT_DIR/$UNIT_NAME"

if command -v systemctl >/dev/null && [[ -d /run/systemd/system ]]; then
  systemctl daemon-reload
  systemctl enable "$UNIT_NAME"
  if [[ "$DEV" == "1" ]]; then
    systemctl restart "$UNIT_NAME"
  else
    systemctl enable --now "$UNIT_NAME"
  fi
fi

missing=0
for p in "$KERNEL" "$ROOTFS" "$FIRECRACKER" "$JAILER"; do
  if [[ ! -e "$p" ]]; then
    echo "corvus: missing guest asset: $p" >&2
    missing=1
  fi
done

echo "corvus: installed to $PREFIX (command: corvus)."
if [[ "$missing" -ne 0 ]]; then
  echo "corvus: the agent environment is not finished yet."
  echo "corvus: from this checkout: ./install.sh"
fi
