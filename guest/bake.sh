#!/usr/bin/env bash
# Fetch a pinned Firecracker kernel and bake a slim Debian guest rootfs.
# Organization: Black Rain Labs — Research & Development Division

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CACHE="${CORVUS_NODE_CACHE:-$REPO_ROOT/.cache/corvus-node}"
KERNEL_OUT="${CORVUS_NODE_KERNEL:-$CACHE/vmlinux}"
ROOTFS_OUT="${CORVUS_NODE_ROOTFS:-$CACHE/rootfs.ext4}"
ARCH="$(uname -m)"
IMAGE_MIB="${CORVUS_NODE_ROOTFS_MIB:-768}"

# Debian archive keys so Ubuntu/Kubuntu can verify bookworm (host apt is Ubuntu).
DEB_KEYRING_DEB_URL="https://deb.debian.org/debian/pool/main/d/debian-archive-keyring/debian-archive-keyring_2025.1_all.deb"
DEB_KEYRING_DEB_SHA256="9ea7778e443144ca490668737a8ab22dd3e748bb99e805e22ec055abeb3c7fac"

KERNEL_BASE="https://s3.amazonaws.com/spec.ccfc.min/firecracker-ci/20261216-389b9d58e0cc-0"
FC_VERSION="v1.19.0"
FC_OUT="${CORVUS_NODE_FIRECRACKER:-$CACHE/firecracker}"
JAILER_OUT="${CORVUS_NODE_JAILER:-$CACHE/jailer}"

case "$ARCH" in
  x86_64)
    KERNEL_URL="${KERNEL_BASE}/x86_64/vmlinux-6.18.65"
    KERNEL_SHA256="7f8ba4d0787cdd4167530c686a041943b999afc1157eaf558240541a679f1030"
    PIP_PLATFORM="manylinux_2_17_x86_64"
    FC_TGZ_URL="https://github.com/firecracker-microvm/firecracker/releases/download/${FC_VERSION}/firecracker-${FC_VERSION}-x86_64.tgz"
    FC_TGZ_SHA256="400ed33374acad0ab938d0462bfcc4b86a972ea0ae36c8caaab2cf9dc9df5d4a"
    FC_BIN_NAME="firecracker-${FC_VERSION}-x86_64"
    JAILER_BIN_NAME="jailer-${FC_VERSION}-x86_64"
    FC_BIN_SHA256="2f356bb4eeb6b2a2d7985825f68d88025a15d61b3018143c641c692de9da7c7a"
    JAILER_BIN_SHA256="774afbfb220a3eceadaf33175076ae7cfcfb00ddef9d862091b0f56ab1eb51d6"
    ;;
  aarch64)
    KERNEL_URL="${KERNEL_BASE}/aarch64/vmlinux-6.18.65"
    KERNEL_SHA256="201156855399a4e339555d70bbd2811130f6dcd2906fede7bc63feaf4eaea5ed"
    PIP_PLATFORM="manylinux_2_17_aarch64"
    FC_TGZ_URL="https://github.com/firecracker-microvm/firecracker/releases/download/${FC_VERSION}/firecracker-${FC_VERSION}-aarch64.tgz"
    FC_TGZ_SHA256="73ff6d342a3a318c8c233325dbcbc422ee40713ea174d53c190bf76cd2f6d19d"
    FC_BIN_NAME="firecracker-${FC_VERSION}-aarch64"
    JAILER_BIN_NAME="jailer-${FC_VERSION}-aarch64"
    FC_BIN_SHA256="ac5ea76a9751955a0c181c0fb4574426ff948c10d332eca6fc8a2e01539aa574"
    JAILER_BIN_SHA256="f007d50446d859ca27482328fe67ade42818a4ba18f931de6091cff844cfce50"
    ;;
  *)
    echo "guest/bake.sh: unsupported architecture $ARCH" >&2
    exit 1
    ;;
esac

echo "corvus: downloading Firecracker, a guest kernel, and baking a disk image."
echo "corvus: the first run often takes several minutes (Debian rootfs)."

mkdir -p "$(dirname "$KERNEL_OUT")" "$(dirname "$ROOTFS_OUT")" "$CACHE"

WORK=""
CID=""
cleanup() {
  if [[ -n "${CID:-}" ]]; then
    docker rm -f "$CID" >/dev/null 2>&1 || true
  fi
  if [[ -n "${WORK:-}" ]]; then
    rm -rf "$WORK"
  fi
}
trap cleanup EXIT

require_hash() {
  local path="$1"
  local want="$2"
  local label="$3"
  local actual
  actual="$(sha256sum "$path" | awk '{print $1}')"
  if [[ "$actual" != "$want" ]]; then
    echo "$label sha256 mismatch (got $actual, want $want)" >&2
    return 1
  fi
}

fetch_kernel() {
  if [[ -f "$KERNEL_OUT" ]] && require_hash "$KERNEL_OUT" "$KERNEL_SHA256" "kernel"; then
    echo "kernel already present: $KERNEL_OUT"
    return 0
  fi
  local tmp
  tmp="$(mktemp "$CACHE/vmlinux.XXXXXX")"
  echo "fetching kernel: $KERNEL_URL"
  curl -fL --retry 3 --retry-delay 2 -o "$tmp" "$KERNEL_URL"
  if ! require_hash "$tmp" "$KERNEL_SHA256" "kernel"; then
    rm -f "$tmp"
    exit 1
  fi
  mv "$tmp" "$KERNEL_OUT"
  chmod 644 "$KERNEL_OUT"
}

fetch_firecracker() {
  if [[ -x "$FC_OUT" && -x "$JAILER_OUT" ]] \
    && require_hash "$FC_OUT" "$FC_BIN_SHA256" "firecracker" \
    && require_hash "$JAILER_OUT" "$JAILER_BIN_SHA256" "jailer"; then
    echo "firecracker already present: $FC_OUT"
    echo "jailer already present: $JAILER_OUT"
    return 0
  fi
  local tgz extract bin jailer actual
  tgz="$(mktemp "$CACHE/firecracker.tgz.XXXXXX")"
  extract="$(mktemp -d "$CACHE/fc-extract.XXXXXX")"
  echo "fetching firecracker: $FC_TGZ_URL"
  curl -fL --retry 3 --retry-delay 2 -o "$tgz" "$FC_TGZ_URL"
  actual="$(sha256sum "$tgz" | awk '{print $1}')"
  if [[ "$actual" != "$FC_TGZ_SHA256" ]]; then
    echo "firecracker tarball sha256 mismatch (got $actual, want $FC_TGZ_SHA256)" >&2
    rm -f "$tgz"
    rm -rf "$extract"
    exit 1
  fi
  tar -xzf "$tgz" -C "$extract"
  bin="$(find "$extract" -type f -name "$FC_BIN_NAME" -print -quit)"
  jailer="$(find "$extract" -type f -name "$JAILER_BIN_NAME" -print -quit)"
  if [[ -z "$bin" || -z "$jailer" ]]; then
    echo "guest/bake.sh: firecracker or jailer not found in tarball" >&2
    rm -f "$tgz"
    rm -rf "$extract"
    exit 1
  fi
  mkdir -p "$(dirname "$FC_OUT")" "$(dirname "$JAILER_OUT")"
  cp "$bin" "$FC_OUT"
  cp "$jailer" "$JAILER_OUT"
  chmod 755 "$FC_OUT" "$JAILER_OUT"
  require_hash "$FC_OUT" "$FC_BIN_SHA256" "firecracker"
  require_hash "$JAILER_OUT" "$JAILER_BIN_SHA256" "jailer"
  rm -f "$tgz"
  rm -rf "$extract"
}

install_payload() {
  local tree="$1"
  mkdir -p "$tree/opt/corvus/src" "$tree/opt/corvus/guest" "$tree/opt/corvus/vendor"
  mkdir -p "$tree/dev" "$tree/proc" "$tree/sys" "$tree/tmp" "$tree/run" "$tree/var/tmp"
  # Load guest_payload by file. Importing corvus_node.vm pulls launcher/pydantic.
  python3 - "$tree" "$REPO_ROOT" "$REPO_ROOT/src/corvus_node/vm/guest_payload.py" <<'PY'
import importlib.util
import sys
from pathlib import Path

tree = Path(sys.argv[1])
repo = Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("guest_payload", sys.argv[3])
mod = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(mod)
mod.install_into(tree, repo)
PY
}

install_pydantic() {
  local tree="$1"
  if [[ -d "$tree/opt/corvus/vendor/pydantic" ]]; then
    echo "pydantic already present in rootfs tree"
    return 0
  fi
  python3 -m pip install --disable-pip-version-check --target "$tree/opt/corvus/vendor" \
    --python-version 3.11 --only-binary=:all: --implementation cp --abi cp311 \
    --platform "$PIP_PLATFORM" "pydantic>=2.9.0"
}

mmdebstrap_tmpdir() {
  # unshare cannot use a 0700 TMPDIR (mktemp, pam_tmpdir). /tmp is 1777.
  if [[ -d /tmp && -w /tmp ]]; then
    printf '/tmp'
    return 0
  fi
  if [[ -d /dev/shm && -w /dev/shm ]]; then
    printf '/dev/shm'
    return 0
  fi
  printf '/tmp'
}

extract_deb() {
  local deb="$1"
  local dest="$2"
  mkdir -p "$dest"
  if command -v dpkg-deb >/dev/null 2>&1; then
    dpkg-deb -x "$deb" "$dest"
    return 0
  fi
  python3 - "$deb" "$dest" <<'PY'
import io
import sys
import tarfile
from pathlib import Path

raw = Path(sys.argv[1]).read_bytes()
dest = Path(sys.argv[2])
if raw[:8] != b"!<arch>\n":
    raise SystemExit("not a .deb")
off = 8
blob = None
name = ""
while off + 60 <= len(raw):
    hdr = raw[off : off + 60]
    off += 60
    fname = hdr[0:16].decode("ascii", "replace").strip().rstrip("/")
    size_s = hdr[48:58].decode("ascii").strip()
    if not size_s:
        break
    size = int(size_s)
    data = raw[off : off + size]
    off += size + (size % 2)
    if fname.startswith("data.tar"):
        blob = data
        name = fname
        break
if blob is None:
    raise SystemExit("no data.tar in .deb")
if name.endswith("xz"):
    mode = "r:xz"
elif "gz" in name:
    mode = "r:gz"
else:
    mode = "r:*"
with tarfile.open(fileobj=io.BytesIO(blob), mode=mode) as tf:
    tf.extractall(dest)
PY
}

debian_keyring_for_unshare() {
  # Ubuntu apt keys do not sign Debian bookworm. Pin Debian's keyring and
  # copy it to a world-readable TMPDIR so mmdebstrap unshare can open it.
  local deb="$CACHE/debian-archive-keyring_2025.1_all.deb"
  local cached="$CACHE/debian-archive-keyring.pgp"
  local extract tmp src pub
  if [[ ! -f "$deb" ]] || ! require_hash "$deb" "$DEB_KEYRING_DEB_SHA256" "debian-archive-keyring"; then
    tmp="$(mktemp "$CACHE/debian-archive-keyring.XXXXXX")"
    echo "fetching Debian archive keyring (Ubuntu/Kubuntu cannot verify bookworm without it)" >&2
    curl -fL --retry 3 --retry-delay 2 -o "$tmp" "$DEB_KEYRING_DEB_URL"
    if ! require_hash "$tmp" "$DEB_KEYRING_DEB_SHA256" "debian-archive-keyring"; then
      rm -f "$tmp"
      exit 1
    fi
    mv "$tmp" "$deb"
    rm -f "$cached"
  fi
  if [[ ! -f "$cached" ]]; then
    extract="$(mktemp -d "$CACHE/keyring-extract.XXXXXX")"
    extract_deb "$deb" "$extract"
    src="$extract/usr/share/keyrings/debian-archive-keyring.pgp"
    if [[ ! -f "$src" ]]; then
      src="$extract/usr/share/keyrings/debian-archive-keyring.gpg"
    fi
    if [[ ! -e "$src" ]]; then
      echo "guest/bake.sh: debian-archive-keyring.gpg missing from Debian package" >&2
      rm -rf "$extract"
      exit 1
    fi
    cp -L "$src" "$cached"
    chmod 644 "$cached"
    rm -rf "$extract"
  fi
  pub="$(mmdebstrap_tmpdir)/corvus-debian-archive-keyring.gpg"
  cp "$cached" "$pub"
  chmod 644 "$pub"
  printf '%s' "$pub"
}

populate_debian_tree() {
  local tree="$1"
  mkdir -p "$tree"
  if command -v mmdebstrap >/dev/null 2>&1; then
    echo "baking rootfs with mmdebstrap"
    local keyring tarout
    keyring="$(debian_keyring_for_unshare)"
    tarout="$(mktemp "$CACHE/rootfs.tar.XXXXXX")"
    # Directory targets under a 0700 unpack (mktemp -d) are invisible to
    # mmdebstrap unshare. Write a tarball, then extract as the operator.
    # Do not put signed-by in the mirror line: mmdebstrap would copy it
    # into sources.list and apt rejects a malformed [option].
    TMPDIR="$(mmdebstrap_tmpdir)" mmdebstrap --variant=minbase --include=python3 \
      --keyring="$keyring" \
      --setup-hook='mkdir -p "$1/etc/apt/trusted.gpg.d"' \
      --setup-hook="copy-in ${keyring} /etc/apt/trusted.gpg.d" \
      --format=tar bookworm "$tarout" http://deb.debian.org/debian
    tar -C "$tree" --exclude=./dev --exclude=./proc --exclude=./sys -xf "$tarout"
    rm -f "$tarout"
    mkdir -p "$tree/dev" "$tree/proc" "$tree/sys"
    return 0
  fi
  if command -v debootstrap >/dev/null 2>&1; then
    echo "baking rootfs with debootstrap"
    debootstrap --variant=minbase --include=python3 \
      --keyring="$(debian_keyring_for_unshare)" \
      bookworm "$tree" http://deb.debian.org/debian
    return 0
  fi
  if command -v docker >/dev/null 2>&1; then
    echo "baking rootfs with docker (debian:bookworm-slim)"
    docker pull debian:bookworm-slim
    CID="$(docker create debian:bookworm-slim sleep 3600)"
    docker start "$CID" >/dev/null
    docker exec -e DEBIAN_FRONTEND=noninteractive "$CID" bash -c \
      "apt-get update && apt-get install -y --no-install-recommends python3"
    docker stop "$CID" >/dev/null
    docker export "$CID" | tar -C "$tree" --exclude=./dev --exclude=./proc --exclude=./sys -xf -
    docker rm -f "$CID" >/dev/null
    CID=""
    mkdir -p "$tree/dev" "$tree/proc" "$tree/sys"
    return 0
  fi
  echo "guest/bake.sh: need mmdebstrap, debootstrap, or docker to build the rootfs" >&2
  exit 1
}

pack_ext4() {
  local tree="$1"
  local tmp
  tmp="$(mktemp "$CACHE/rootfs.XXXXXX")"
  rm -rf "$tree/dev" "$tree/proc" "$tree/sys"
  mkdir -p "$tree/dev" "$tree/proc" "$tree/sys" "$tree/tmp" "$tree/run"
  truncate -s "${IMAGE_MIB}M" "$tmp"
  mkfs.ext4 -F -L corvus-guest -d "$tree" "$tmp"
  mv "$tmp" "$ROOTFS_OUT"
  chmod 644 "$ROOTFS_OUT"
  sha256sum "$ROOTFS_OUT" | awk '{print $1}' > "${ROOTFS_OUT}.sha256"
  echo "rootfs sha256: $(cat "${ROOTFS_OUT}.sha256")"
}

fetch_kernel
fetch_firecracker

if [[ -f "$ROOTFS_OUT" && "${CORVUS_NODE_FORCE_ROOTFS:-0}" != "1" && "${CORVUS_NODE_REFRESH_PAYLOAD:-0}" == "1" ]]; then
  if ! command -v debugfs >/dev/null 2>&1; then
    echo "guest/bake.sh: CORVUS_NODE_REFRESH_PAYLOAD=1 needs debugfs (e2fsprogs)" >&2
    exit 1
  fi
  WORK="$(mktemp -d "$CACHE/bake.XXXXXX")"
  TREE="$WORK/root"
  mkdir -p "$TREE"
  echo "refreshing guest payload in $ROOTFS_OUT"
  debugfs -R "rdump / $TREE" "$ROOTFS_OUT" >/dev/null
  install_payload "$TREE"
  install_pydantic "$TREE"
  pack_ext4 "$TREE"
elif [[ -f "$ROOTFS_OUT" && "${CORVUS_NODE_FORCE_ROOTFS:-0}" != "1" ]]; then
  echo "rootfs already present: $ROOTFS_OUT"
  if [[ ! -f "${ROOTFS_OUT}.sha256" ]]; then
    sha256sum "$ROOTFS_OUT" | awk '{print $1}' > "${ROOTFS_OUT}.sha256"
  fi
else
  WORK="$(mktemp -d "$CACHE/bake.XXXXXX")"
  TREE="$WORK/root"
  populate_debian_tree "$TREE"
  install_payload "$TREE"
  install_pydantic "$TREE"
  pack_ext4 "$TREE"
fi

echo "kernel: $KERNEL_OUT"
echo "rootfs: $ROOTFS_OUT"
echo "firecracker: $FC_OUT"
echo "jailer: $JAILER_OUT"
echo "Next: ./install.sh   (or: sudo make install; then corvus status; corvus vm start; corvus chat)"
