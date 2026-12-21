"""Guided ./install.sh (no sudo, no KVM required).

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packaging" / "operator-install.sh"
WRAPPER = ROOT / "install.sh"


def _run(args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    merged["CORVUS_NODE_SKIP_UPDATE_CHECK"] = "1"
    return subprocess.run(
        args,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=merged,
    )


def test_privileged_install_puts_corvus_on_usr_local_bin() -> None:
    text = (ROOT / "packaging" / "install.sh").read_text()
    assert "/usr/local/bin/corvus" in text
    assert "exec sg" in text
    assert "GUI extras skipped" in text
    assert "CLI is available" in text
    assert WRAPPER.is_file()
    assert SCRIPT.is_file()
    mode = WRAPPER.stat().st_mode
    assert mode & stat.S_IXUSR


def test_dev_live_install_stays_off_the_operator_unit() -> None:
    text = (ROOT / "packaging" / "install.sh").read_text()
    helper = (ROOT / "packaging" / "dev-live.sh").read_text()
    assert "CORVUS_NODE_DEV" in text
    assert "corvus-node-dev.service" in text
    assert "Corvus-Node-dev" in text
    assert "/var/lib/corvus-node-dev" in text
    assert "CORVUS_NODE_VSOCK_PORT=${CORVUS_NODE_VSOCK_PORT:-4040}" in text
    assert "CORVUS_NODE_GUEST_CID=${CORVUS_NODE_GUEST_CID:-4}" in text
    assert "the password is not stored" in helper
    assert (ROOT / "packaging" / "dev-smoke.sh").is_file()
    assert (ROOT / "packaging" / "smoke-here.sh").is_file()


def test_help_mentions_brand_and_password_story() -> None:
    result = _run(["bash", str(SCRIPT), "--help"])
    assert result.returncode == 0
    out = result.stdout
    assert "BlackRainLabs.com" in out
    assert "corvus" in out
    assert "chat is not root" in out.lower()
    assert "password" in out.lower()
    assert "isolation" in out.lower()
    assert "gui" in out.lower()
    assert "cli still works" in out.lower() or "cli is available" in out.lower()
    assert "--release" in out
    assert "git checkout" in out.lower() or "this checkout" in out.lower()


def test_dry_run_does_not_invoke_apt_get(tmp_path: Path) -> None:
    sentinel = tmp_path / "apt-ran"
    fake = tmp_path / "bin"
    fake.mkdir()
    apt = fake / "apt-get"
    apt.write_text(f"#!/bin/sh\necho ran > {sentinel}\nexit 0\n")
    apt.chmod(0o755)
    sudo = fake / "sudo"
    sudo.write_text('#!/bin/sh\nexec "$@"\n')
    sudo.chmod(0o755)
    env = {
        "PATH": f"{fake}{os.pathsep}{os.environ.get('PATH', '')}",
        "CORVUS_NODE_INSTALL_DRY": "1",
        "CORVUS_NODE_INSTALL_YES": "1",
        "NO_COLOR": "1",
    }
    result = _run(["bash", str(SCRIPT), "--yes"], env=env)
    assert not sentinel.exists()
    combined = result.stdout + result.stderr
    assert "apt-get" not in combined or "dry" in combined
    assert result.returncode in {0, 1}


def test_uid_zero_rejected_in_dry_run() -> None:
    result = _run(
        ["bash", str(SCRIPT), "--yes"],
        env={
            "CORVUS_NODE_INSTALL_DRY": "1",
            "CORVUS_NODE_INSTALL_YES": "1",
            "CORVUS_NODE_INSTALL_FAKE_UID": "0",
            "NO_COLOR": "1",
        },
    )
    assert result.returncode == 1
    assert "not root" in (result.stdout + result.stderr).lower()


def test_dry_run_reports_python_already_current() -> None:
    result = _run(
        ["bash", str(SCRIPT), "--yes"],
        env={
            "CORVUS_NODE_INSTALL_DRY": "1",
            "CORVUS_NODE_INSTALL_YES": "1",
            "NO_COLOR": "1",
        },
    )
    out = result.stdout
    assert "already up to date" in out or "python3" in out


def test_installer_script_stops_a_running_node() -> None:
    text = SCRIPT.read_text()
    assert "Corvus-Node is already running" in text
    assert "Stop Corvus-Node, then continue install?" in text
    assert "Upgrade the install?" in text
    assert "this git checkout" in text
    assert "--release" in text
    assert "CORVUS_NODE_PIP_SRC" in text
    assert "systemctl stop corvus-node.service" in text
    assert "source_newer_than_install" in text
    assert "wait_corvus_up" in text
    assert "status --brief" in text
    assert 'echo "${C_BOLD}Status${C_RST}"' in text
    assert "asks before the VM" in text
    assert "corvus gui" in text
    assert "libxcb-cursor0" in text
    assert "mesa-libGL" in text
    assert "missing_qt_pkgs" in text
    assert "CLI is available" in text
    assert "optional for corvus gui" in text
    assert "debian-archive-keyring" in text


def test_release_and_local_flags_conflict() -> None:
    result = _run(["bash", str(SCRIPT), "--release", "--local"])
    assert result.returncode == 2
    assert "not both" in (result.stdout + result.stderr).lower()
