"""Host memory store (no VM).

Organization: Black Rain Labs
Division: Research & Development Division
"""

import json
from pathlib import Path

import pytest

from corvus_node.memory.service import MemoryError, MemoryService


def test_note_survives_new_service(tmp_path: Path) -> None:
    first = MemoryService(tmp_path / "memory")
    saved = first.write("color", "blue", kind="agent")
    second = MemoryService(tmp_path / "memory")
    assert second.query("color") == "blue"
    assert saved["id"]


def test_update_keeps_revision_and_unknown_field(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    saved = store.write("color", "blue", kind="agent")
    path = store.notes_dir / f"{saved['id']}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["addon"] = "keep-me"
    path.write_text(json.dumps(raw), encoding="utf-8")
    updated = store.write("color", "green", kind="agent")
    assert updated["text"] == "green"
    assert updated["revision"] == 2
    assert updated["addon"] == "keep-me"
    shown = store.show(saved["id"])
    assert shown is not None
    assert len(shown["revisions"]) == 2


def test_search_and_forget_and_purge(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    saved = store.write("color", "blue", kind="agent")
    assert store.search("blu")[0]["key"] == "color"
    store.forget(saved["id"])
    assert store.query("color") is None
    assert store.search("blue") == []
    store.purge(saved["id"])
    shown = store.show(saved["id"])
    assert shown is not None
    assert shown["text"] == ""


def test_agent_cannot_overwrite_operator_note(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    store.write("color", "blue", kind="operator", note_type="user")
    with pytest.raises(MemoryError, match="operator note"):
        store.write("color", "red", kind="agent")
    assert store.query("color") == "blue"


def test_note_cap(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    with pytest.raises(MemoryError, match="cap"):
        store.write("color", "x" * 2001, kind="agent")


def test_core_block_labels_agent_notes(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    store.write("rule", "be brief", kind="operator", note_type="user")
    store.write("color", "blue", kind="agent")
    block, ids = store.core_block(agent_notes=True)
    assert "Operator notes:" in block
    assert "Agent notes (not operator rules):" in block
    assert "be brief" in block
    assert "blue" in block
    assert len(ids) == 2
    quiet, _ = store.core_block(agent_notes=False)
    assert "blue" not in quiet
    assert "be brief" in quiet


def test_query_prefers_operator_note(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    store.write("color", "red", kind="agent")
    store.write("color", "blue", kind="operator", note_type="user")
    assert store.query("color") == "blue"


def test_invalid_key_and_empty_core(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    with pytest.raises(MemoryError, match="not usable"):
        store.write("Bad Key", "blue", kind="agent")
    assert store.query("Bad Key") is None
    block, ids = store.core_block(agent_notes=True)
    assert block == ""
    assert ids == []


def test_forget_hides_from_list_and_injection(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    saved = store.write("color", "blue", kind="agent")
    store.forget(saved["id"])
    assert store.list_notes() == []
    hidden = store.list_notes(include_forgotten=True)
    assert hidden[0]["status"] == "forgotten"
    block, ids = store.core_block(agent_notes=True)
    assert block == ""
    assert ids == []
    rewritten = store.write("color", "green", kind="agent")
    assert rewritten["id"] == saved["id"]
    assert store.query("color") == "green"


def test_store_mode_and_transcript(tmp_path: Path) -> None:
    root = tmp_path / "memory"
    store = MemoryService(root)
    store.write("color", "blue", kind="agent")
    store.append_transcript("user", "remember color blue")
    assert (root.stat().st_mode & 0o777) == 0o700
    assert (store.notes_dir.stat().st_mode & 0o777) == 0o700
    lines = store.transcript_path.read_text(encoding="utf-8").splitlines()
    assert "remember color blue" in lines[0]


def test_core_block_caps_lines(tmp_path: Path) -> None:
    store = MemoryService(tmp_path / "memory")
    for index in range(210):
        store.write(f"k{index}", "v", kind="operator", note_type="user")
    block, ids = store.core_block(agent_notes=True)
    assert block
    assert len(block.splitlines()) <= 200
    assert ids
