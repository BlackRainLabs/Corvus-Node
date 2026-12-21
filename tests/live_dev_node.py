"""Bring up the separate live-test Node when smoke runs as root.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

import os
import pwd
import subprocess
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def checkout_home() -> Path:
    owner = REPO.stat().st_uid
    return Path(pwd.getpwuid(owner).pw_dir)


def dev_prefix() -> Path:
    override = os.environ.get("CORVUS_NODE_DEV_PREFIX", "").strip()
    if override:
        return Path(override)
    return checkout_home() / "Corvus-Node-dev"


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ[key] = value


def bring_up_dev_node() -> Path:
    """Refresh this checkout into the live-test Node. Caller must be root."""
    if os.geteuid() != 0:
        raise RuntimeError("live-test Node bring-up requires root")
    home = checkout_home()
    prefix = dev_prefix()
    env = os.environ.copy()
    for key in (
        "CORVUS_NODE_PREFIX",
        "CORVUS_NODE_KERNEL",
        "CORVUS_NODE_ROOTFS",
        "CORVUS_NODE_FIRECRACKER",
        "CORVUS_NODE_JAILER",
        "CORVUS_NODE_RUNTIME_DIR",
        "CORVUS_NODE_JAIL_DIR",
        "CORVUS_NODE_ENV_FILE",
        "CORVUS_NODE_VSOCK_PORT",
        "CORVUS_NODE_GUEST_CID",
    ):
        env.pop(key, None)
    env["HOME"] = str(home)
    env["SUDO_USER"] = pwd.getpwuid(REPO.stat().st_uid).pw_name
    env["CORVUS_NODE_REFRESH_PAYLOAD"] = "1"
    subprocess.run(["bash", str(REPO / "guest" / "bake.sh")], check=True, env=env, cwd=REPO)
    env["CORVUS_NODE_DEV"] = "1"
    env["CORVUS_NODE_PREFIX"] = str(prefix)
    env["CORVUS_NODE_CACHE"] = str(REPO / ".cache" / "corvus-node")
    env["CORVUS_NODE_PIP_SRC"] = str(REPO)
    subprocess.run(["bash", str(REPO / "packaging" / "install.sh")], check=True, env=env, cwd=REPO)
    load_env_file(prefix / "env")
    os.environ["HOME"] = str(home)
    os.environ["CORVUS_NODE_SMOKE_TARGET"] = "dev"
    os.environ["CORVUS_NODE_PREFIX"] = str(prefix)
    os.environ["CORVUS_NODE_RUNTIME_DIR"] = str(prefix / "run")
    sock = prefix / "run" / "control.sock"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if sock.exists():
            return prefix
        time.sleep(0.1)
    raise RuntimeError(f"live-test Node socket did not appear: {sock}")
