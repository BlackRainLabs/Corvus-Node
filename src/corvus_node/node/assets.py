"""Operator isolation assets: kernel, Firecracker, jailer, rootfs.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from corvus_node.node.control import product_prefix
from corvus_node.node.update import GITHUB_REPO
from corvus_node.vm.checksums import (
    FIRECRACKER_BIN_SHA256,
    JAILER_BIN_SHA256,
    KERNEL_SHA256,
    sha256_file,
)

ASSET_REFRESH_HINT = "unpack the GitHub install bundle and run ./install.sh"
DEV_PREFIX_NAME = "Corvus-Node-dev"
ASSET_NAMES = ("vmlinux", "firecracker", "jailer", "rootfs.ext4")


def github_install_tarball_ref(tag: str) -> str:
    """Install snapshot on the GitHub Release for this tag (includes guest/bake.sh)."""
    ver = tag.lstrip("vV")
    return f"https://github.com/{GITHUB_REPO}/releases/download/v{ver}/corvus-node-install.tar.gz"


def live_test_prefix() -> Path:
    return Path.home() / DEV_PREFIX_NAME


def is_live_test_prefix(prefix: Path | None = None) -> bool:
    path = (prefix or product_prefix()).resolve()
    try:
        return path == live_test_prefix().resolve()
    except OSError:
        return path.name == DEV_PREFIX_NAME


def _arch() -> str | None:
    machine = platform.machine()
    if machine in {"x86_64", "amd64"}:
        return "x86_64"
    if machine in {"aarch64", "arm64"}:
        return "aarch64"
    return None


def isolation_asset_paths(prefix: Path | None = None) -> dict[str, Path]:
    root = prefix or product_prefix()
    assets = root / "assets"
    kernel = os.environ.get("CORVUS_NODE_KERNEL", "").strip()
    rootfs = os.environ.get("CORVUS_NODE_ROOTFS", "").strip()
    firecracker = os.environ.get("CORVUS_NODE_FIRECRACKER", "").strip()
    jailer = os.environ.get("CORVUS_NODE_JAILER", "").strip()
    return {
        "vmlinux": Path(kernel) if kernel else assets / "vmlinux",
        "rootfs.ext4": Path(rootfs) if rootfs else assets / "rootfs.ext4",
        "firecracker": Path(firecracker) if firecracker else assets / "firecracker",
        "jailer": Path(jailer) if jailer else assets / "jailer",
    }


def _file_matches(path: Path, digest: str | None) -> bool:
    if not path.is_file():
        return False
    if digest is None:
        side = Path(str(path) + ".sha256")
        if not side.is_file():
            return False
        want = side.read_text(encoding="utf-8").strip().split()[0]
        return sha256_file(path) == want
    return sha256_file(path) == digest


def assets_match_pins(prefix: Path | None = None) -> bool:
    """True when installed kernel/VMM/jailer/rootfs match this package's pins."""
    arch = _arch()
    if arch is None or arch not in KERNEL_SHA256:
        return False
    paths = isolation_asset_paths(prefix)
    if not _file_matches(paths["rootfs.ext4"], None):
        return False
    checks = (
        (paths["vmlinux"], KERNEL_SHA256[arch]),
        (paths["firecracker"], FIRECRACKER_BIN_SHA256[arch]),
        (paths["jailer"], JAILER_BIN_SHA256[arch]),
    )
    return all(_file_matches(path, digest) for path, digest in checks)


def installed_assets_match_pins(prefix: Path | None = None) -> bool:
    """Ask the installed venv, so a just-upgraded wheel's pins are used."""
    root = prefix or product_prefix()
    py = root / "venv" / "bin" / "python"
    if not py.is_file():
        return assets_match_pins(root)
    script = (
        "from corvus_node.node.assets import assets_match_pins; "
        "import sys; "
        "sys.exit(0 if assets_match_pins() else 1)"
    )
    env = os.environ.copy()
    env["CORVUS_NODE_PREFIX"] = str(root)
    try:
        proc = subprocess.run(
            [str(py), "-c", script],
            check=False,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def _download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "corvus"})
    with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as handle:
        shutil.copyfileobj(resp, handle)


def _extract_tarball(archive: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tf:
        tf.extractall(dest, filter="data")
    bake = dest / "guest" / "bake.sh"
    if bake.is_file():
        return dest
    matches = list(dest.glob("*/guest/bake.sh"))
    if len(matches) == 1:
        return matches[0].parents[1]
    raise FileNotFoundError("install bundle has no guest/bake.sh")


def _seed_cache(prefix: Path, cache: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    paths = isolation_asset_paths(prefix)
    for name, src in paths.items():
        if not src.is_file():
            continue
        try:
            shutil.copy2(src, cache / name)
        except OSError:
            continue
        side = Path(str(src) + ".sha256")
        if side.is_file():
            try:
                shutil.copy2(side, cache / f"{name}.sha256")
            except OSError:
                pass


def _bake(bundle: Path, cache: Path) -> None:
    env = os.environ.copy()
    env["CORVUS_NODE_CACHE"] = str(cache)
    env["CORVUS_NODE_KERNEL"] = str(cache / "vmlinux")
    env["CORVUS_NODE_ROOTFS"] = str(cache / "rootfs.ext4")
    env["CORVUS_NODE_FIRECRACKER"] = str(cache / "firecracker")
    env["CORVUS_NODE_JAILER"] = str(cache / "jailer")
    env.pop("CORVUS_NODE_DEV", None)
    proc = subprocess.run(
        ["bash", str(bundle / "guest" / "bake.sh")],
        check=False,
        env=env,
        cwd=str(bundle),
    )
    if proc.returncode != 0:
        raise RuntimeError("guest bake failed")


def _privileged(cmd: list[str]) -> int:
    if os.geteuid() != 0:
        cmd = ["sudo", *cmd]
    try:
        return subprocess.run(cmd, check=False).returncode
    except FileNotFoundError:
        return 127


def _install_cache_into_prefix(cache: Path, prefix: Path) -> None:
    assets = prefix / "assets"
    rc = _privileged(["mkdir", "-p", str(assets)])
    if rc != 0:
        raise PermissionError("could not write isolation files")
    for name in ASSET_NAMES:
        src = cache / name
        if not src.is_file():
            raise FileNotFoundError(f"bake did not produce {name}")
        rc = _privileged(["cp", "-a", str(src), str(assets / name)])
        if rc != 0:
            raise PermissionError(f"could not install {name}")
        side = cache / f"{name}.sha256"
        if side.is_file():
            rc = _privileged(["cp", "-a", str(side), str(assets / f"{name}.sha256")])
            if rc != 0:
                raise PermissionError(f"could not install {name} checksum")
    rc = _privileged(["chown", "-R", "root:corvus", str(assets)])
    if rc != 0:
        raise PermissionError("could not set isolation file owners")
    rc = _privileged(["chmod", "-R", "u=rwX,g=rX,o=", str(assets)])
    if rc != 0:
        raise PermissionError("could not set isolation file modes")


def refresh_isolation_assets(version: str, prefix: Path | None = None) -> int:
    """Refresh prefix assets from the release snapshot, or fail closed.

    Returns 0 when assets already match or were refreshed. Returns 2 otherwise.
    Never writes the live-test prefix.
    """
    root = prefix or product_prefix()
    if is_live_test_prefix(root):
        print(
            f"corvus: isolation files were not refreshed ({ASSET_REFRESH_HINT})",
            file=sys.stderr,
        )
        return 2
    if installed_assets_match_pins(root):
        return 0
    print(
        "corvus: isolation files need a refresh for this release",
        file=sys.stderr,
    )
    url = github_install_tarball_ref(version)
    try:
        with tempfile.TemporaryDirectory(prefix="corvus-assets-") as tmp:
            work = Path(tmp)
            archive = work / "corvus-node-install.tar.gz"
            _download(url, archive)
            bundle = _extract_tarball(archive, work / "bundle")
            cache = work / "cache"
            _seed_cache(root, cache)
            _bake(bundle, cache)
            _install_cache_into_prefix(cache, root)
    except (
        OSError,
        RuntimeError,
        PermissionError,
        FileNotFoundError,
        tarfile.TarError,
        urllib.error.URLError,
        TimeoutError,
        ValueError,
    ) as exc:
        print(f"corvus: isolation files were not refreshed ({exc})", file=sys.stderr)
        print(f"corvus: {ASSET_REFRESH_HINT}", file=sys.stderr)
        return 2
    if not installed_assets_match_pins(root):
        print(
            "corvus: isolation files still do not match this release",
            file=sys.stderr,
        )
        print(f"corvus: {ASSET_REFRESH_HINT}", file=sys.stderr)
        return 2
    print("corvus: isolation files refreshed", file=sys.stderr)
    return 0
