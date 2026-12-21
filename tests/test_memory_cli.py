"""Operator memory CLI and Node RPCs (no VM).

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

import asyncio
import os
import threading
from collections.abc import Iterator

import pytest

from corvus_node.cli import main
from corvus_node.memory.service import MemoryService
from corvus_node.node.control import (
    ControlClient,
    ControlError,
    control_socket_path,
    pid_file_path,
    prepare_runtime_dir,
)
from corvus_node.node.daemon import ServeState, _handle_control
from corvus_node.node.session import LaunchConfig
from corvus_node.node.settings import load_launch


class _MemoryNode:
    """Real Node memory RPCs on a temp control socket. Not the installed service."""

    def __init__(self) -> None:
        self.thread: threading.Thread | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self._halt: asyncio.Event | None = None

    def start(self) -> None:
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        if not self._ready.wait(timeout=5):
            raise RuntimeError(f"test Node failed: {self._error}")

    def _run(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._serve())
        except Exception as exc:
            self._error = exc
            self._ready.set()
        finally:
            self.loop.close()

    async def _serve(self) -> None:
        prepare_runtime_dir()
        path = control_socket_path()
        path.unlink(missing_ok=True)
        pid_file_path().write_text(f"{os.getpid()}\n", encoding="utf-8")
        state = ServeState(config=LaunchConfig())
        self._halt = asyncio.Event()

        async def on_conn(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            await _handle_control(reader, writer, state)

        server = await asyncio.start_unix_server(on_conn, path=str(path))
        self._ready.set()
        try:
            await self._halt.wait()
        finally:
            server.close()
            await server.wait_closed()
            path.unlink(missing_ok=True)
            pid_file_path().unlink(missing_ok=True)

    def stop(self) -> None:
        if self.loop is not None and self._halt is not None:
            self.loop.call_soon_threadsafe(self._halt.set)
        if self.thread is not None:
            self.thread.join(timeout=5)


@pytest.fixture
def memory_node() -> Iterator[None]:
    node = _MemoryNode()
    node.start()
    try:
        yield
    finally:
        node.stop()


def test_memory_cli_fails_closed_without_node(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CORVUS_NODE_RUNTIME_DIR", str(control_socket_path().parent / "missing-run"))
    assert main(["memory", "list"]) == 2
    err = capsys.readouterr().err
    assert "not running" in err


def test_memory_cli_set_list_search_show_forget_purge(
    memory_node: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["memory", "list"]) == 0
    assert "No saved notes." in capsys.readouterr().out
    assert main(["memory", "set", "rule", "be brief"]) == 0
    assert "saved rule" in capsys.readouterr().out
    assert main(["memory", "list"]) == 0
    listed = capsys.readouterr().out
    assert "operator" in listed
    assert "rule" in listed
    assert main(["memory", "search", "brief"]) == 0
    assert "rule" in capsys.readouterr().out
    assert main(["memory", "show", "rule"]) == 0
    shown = capsys.readouterr().out
    assert "be brief" in shown
    assert "revisions" in shown
    assert main(["memory", "forget", "rule"]) == 0
    capsys.readouterr()
    assert main(["memory", "list"]) == 0
    assert "No saved notes." in capsys.readouterr().out
    assert MemoryService().query("rule") is None
    assert main(["memory", "set", "rule", "be brief"]) == 0
    capsys.readouterr()
    assert main(["memory", "purge", "rule"]) == 0
    capsys.readouterr()
    shown_note = MemoryService().show("rule")
    assert shown_note is not None
    assert shown_note["text"] == ""
    assert shown_note["status"] == "forgotten"


def test_memory_rpc_roundtrip(memory_node: None) -> None:
    with ControlClient() as client:
        saved = client.rpc("memory_set", {"key": "color", "text": "blue"})
        assert saved["type"] == "memory_ok"
        listed = client.rpc("memory_list")
        assert listed["payload"]["notes"][0]["key"] == "color"
        found = client.rpc("memory_search", {"query": "blu"})
        assert found["payload"]["notes"][0]["text"] == "blue"
        shown = client.rpc("memory_show", {"note": "color"})
        assert shown["payload"]["note"]["kind"] == "operator"
        forgotten = client.rpc("memory_forget", {"note": "color"})
        assert forgotten["payload"]["note"]["status"] == "forgotten"
    with ControlClient() as client:
        with pytest.raises(ControlError, match="missing"):
            client.rpc("memory_show", {"note": "no-such-note"})


def test_memory_cli_on_off_and_agent_notes(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["memory", "off"]) == 0
    capsys.readouterr()
    assert load_launch().memory is False
    assert main(["settings"]) == 0
    assert "memory: off" in capsys.readouterr().out
    assert main(["memory", "on"]) == 0
    capsys.readouterr()
    assert load_launch().memory is True
    assert main(["memory", "agent-notes", "off"]) == 0
    capsys.readouterr()
    assert load_launch().agent_notes is False
    assert main(["settings", "set", "agent-notes", "on"]) == 0
    capsys.readouterr()
    assert load_launch().agent_notes is True
