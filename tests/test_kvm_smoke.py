"""KVM smoke against the installed Node. Opt-in; skipped by `make test`.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pytest

from corvus_node.cli import main
from corvus_node.node.control import ControlError, node_pid
from corvus_node.node.daemon import rpc_status

from .live_dev_node import bring_up_dev_node, checkout_home, dev_prefix

_SKIP_NO_SMOKE = "set CORVUS_NODE_SMOKE=1 after ./install.sh or make smoke-here"
_SKIP_NO_NODE = "Node service is not running; make smoke-here, or make dev-live then make smoke-dev"
_SKIP_VM_BUSY = "guest VM is already running; corvus vm stop first"


def _installed_smoke_ready() -> tuple[bool, str]:
    if os.environ.get("CORVUS_NODE_SMOKE", "").strip() != "1":
        return False, _SKIP_NO_SMOKE
    if os.geteuid() == 0:
        return True, ""
    if node_pid() is None:
        return False, _SKIP_NO_NODE
    try:
        snap = rpc_status()
    except ControlError as exc:
        return False, f"Node control failed: {exc}"
    if snap.get("state") == "running":
        return False, _SKIP_VM_BUSY
    return True, ""


_READY, _SKIP_REASON = _installed_smoke_ready()

pytestmark = pytest.mark.skipif(not _READY, reason=_SKIP_REASON)


@pytest.fixture(scope="session", autouse=True)
def root_live_test_node() -> None:
    """Passwordless smoke on this machine runs as root and starts the dev Node."""
    if os.environ.get("CORVUS_NODE_SMOKE", "").strip() != "1":
        return
    if os.geteuid() != 0:
        return
    bring_up_dev_node()
    if node_pid() is None:
        raise RuntimeError("live-test Node did not come up")
    snap = rpc_status()
    if snap.get("state") == "running":
        main(["vm", "stop", "--yes"])


@pytest.fixture(autouse=True)
def use_installed_runtime(isolate_host_state: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep XDG isolation; talk to the operator Node or the separate dev Node."""
    target = os.environ.get("CORVUS_NODE_SMOKE_TARGET", "").strip()
    if target == "dev" or os.geteuid() == 0:
        prefix = dev_prefix()
        monkeypatch.setenv("HOME", str(checkout_home()))
        monkeypatch.setenv("CORVUS_NODE_PREFIX", str(prefix))
        monkeypatch.setenv("CORVUS_NODE_RUNTIME_DIR", str(prefix / "run"))
        return
    monkeypatch.delenv("CORVUS_NODE_RUNTIME_DIR", raising=False)


@pytest.fixture(autouse=True)
def _reap_guest_vm(use_installed_runtime: None) -> None:
    yield
    if os.environ.get("CORVUS_NODE_SMOKE", "").strip() != "1":
        return
    main(["vm", "stop", "--yes"])


def test_run_once_stub_turn(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["run", "--once", "hello"])
    assert code == 0
    assert "Stub LLM response" in capsys.readouterr().out


def test_run_once_echo_after_allow(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["run", "--once", "--tools", "echo", "hello"])
    assert code == 0
    out = capsys.readouterr().out
    assert "Stub LLM after tools" in out
    assert "Hello from echo" in out


def test_run_once_file_write(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("old\n", encoding="utf-8")
    code = main(
        [
            "run",
            "--once",
            "--tools",
            "file_write",
            "--workspace",
            str(tmp_path),
            "edit notes.txt to 'reviewed'",
        ]
    )
    assert code == 0
    assert "Stub LLM after tools" in capsys.readouterr().out
    assert notes.read_text(encoding="utf-8") == "reviewed"


def test_run_once_file_read(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "hello.txt").write_text("workspace hello\n", encoding="utf-8")
    code = main(
        [
            "run",
            "--once",
            "--tools",
            "file_read",
            "--workspace",
            str(tmp_path),
            "hello",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "Stub LLM after tools" in out
    assert "workspace hello" in out


def test_run_once_reviews_live_host_edit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("first draft\n", encoding="utf-8")
    code = main(
        [
            "run",
            "--once",
            "--tools",
            "file_read",
            "--workspace",
            str(tmp_path),
            "review notes.txt",
        ]
    )
    assert code == 0
    assert "first draft" in capsys.readouterr().out
    notes.write_text("user edited\n", encoding="utf-8")
    code = main(
        [
            "run",
            "--once",
            "--tools",
            "file_read",
            "--workspace",
            str(tmp_path),
            "review notes.txt",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "user edited" in out
    assert "first draft" not in out


def test_vm_start_status_chat_stop(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["vm", "start"])
    assert code == 0
    code = main(["vm", "status"])
    assert code == 0
    status = capsys.readouterr().out
    assert "VM: running" in status
    monkeypatch.setattr(sys, "stdin", io.StringIO("hello\nhello again\n/exit\n"))
    code = main(["chat"])
    assert code == 0
    out = capsys.readouterr().out
    assert "hello" in out
    assert "hello again" in out
    code = main(["status"])
    assert code == 0
    full = capsys.readouterr().out
    assert "Node: up" in full
    assert "VM: running" in full
    code = main(["vm", "stop", "--yes"])
    assert code == 0
    code = main(["vm", "status"])
    assert code == 0
    assert "VM: idle" in capsys.readouterr().out


def test_memory_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    key = "smoke-rule"
    try:
        code = main(["memory", "set", key, "be brief"])
        assert code == 0
        assert f"saved {key}" in capsys.readouterr().out
        code = main(["memory", "list"])
        assert code == 0
        listed = capsys.readouterr().out
        assert key in listed
        code = main(["memory", "search", "brief"])
        assert code == 0
        assert key in capsys.readouterr().out
        code = main(["memory", "show", key])
        assert code == 0
        assert "be brief" in capsys.readouterr().out
    finally:
        main(["memory", "purge", key])


def test_run_once_remember_then_recall(capsys: pytest.CaptureFixture[str]) -> None:
    key = "smoke-color"
    try:
        code = main(["run", "--once", f"remember {key} blue"])
        assert code == 0
        assert f"Stub remembered {key}." in capsys.readouterr().out
        code = main(["run", "--once", f"recall {key}"])
        assert code == 0
        assert "blue" in capsys.readouterr().out
        code = main(["run", "--once", "what do you remember"])
        assert code == 0
        remembered = capsys.readouterr().out
        assert key in remembered
        assert "blue" in remembered
    finally:
        main(["memory", "purge", key])
