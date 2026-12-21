"""Stub memory turns over the test socket.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from corvus_node.identity.principal import Principal, Role, Zone
from corvus_node.memory.service import MemoryService

from .harness import run_paired_chat, run_paired_turn


async def test_remember_then_recall_across_sessions() -> None:
    first, _session = await run_paired_turn("remember color blue")
    assert first == "Stub remembered color."
    assert MemoryService().query("color") == "blue"
    second, _session = await run_paired_turn("recall color")
    assert second == "Stub remembered color: blue"


async def test_natural_stub_phrases_remember_and_recall() -> None:
    first, _session = await run_paired_turn("remember that color is blue")
    assert first == "Stub remembered color."
    second, _session = await run_paired_turn("what is color")
    assert second == "Stub remembered color: blue"


async def test_same_session_remember_recall_and_inject() -> None:
    replies, _session = await run_paired_chat(
        ["remember color blue", "recall color", "what do you know"]
    )
    assert replies[0] == "Stub remembered color."
    assert replies[1] == "Stub remembered color: blue"
    assert "Agent notes (not operator rules):" in replies[2]
    assert "blue" in replies[2]


async def test_injection_on_a_new_session() -> None:
    await run_paired_turn("remember color blue")
    text, _session = await run_paired_turn("what do you remember")
    assert "Stub LLM memory:" in text
    assert "color: blue" in text


async def test_forget_hides_the_note() -> None:
    await run_paired_turn("remember color blue")
    forgotten, _session = await run_paired_turn("forget color")
    assert forgotten == "Stub forgot color."
    recalled, _session = await run_paired_turn("recall color")
    assert recalled == "Stub remembered color: (none)"
    assert MemoryService().query("color") is None
    injected, _session = await run_paired_turn("what do you remember")
    assert "blue" not in injected


async def test_missing_recall_is_none() -> None:
    text, _session = await run_paired_turn("recall color")
    assert text == "Stub remembered color: (none)"


async def test_memory_off_does_not_remember() -> None:
    text, _session = await run_paired_turn("remember color blue", memory=False)
    assert "remember color blue" in text
    assert MemoryService().query("color") is None
    asked, _session = await run_paired_turn("what do you remember", memory=False)
    assert "remember color blue" not in asked
    assert "Stub LLM memory:" not in asked


async def test_channel_cannot_use_memory() -> None:
    user = Principal(issuer="telegram", subject="1", role=Role.USER, zone=Zone.CHANNEL)
    text, _session = await run_paired_turn("remember color blue", principal=user)
    assert MemoryService().query("color") is None
    assert "remember color blue" in text
    MemoryService().write("color", "blue", kind="agent")
    asked, _session = await run_paired_turn("what do you remember", principal=user)
    assert "blue" not in asked
    assert "Stub LLM memory:" not in asked


async def test_agent_cannot_overwrite_operator_note() -> None:
    MemoryService().write("color", "blue", kind="operator", note_type="user")
    text, _session = await run_paired_turn("remember color red")
    assert "operator note" in text
    assert MemoryService().query("color") == "blue"
    recalled, _session = await run_paired_turn("recall color")
    assert recalled == "Stub remembered color: blue"


async def test_agent_cannot_forget_operator_note() -> None:
    MemoryService().write("rule", "be brief", kind="operator", note_type="user")
    text, _session = await run_paired_turn("forget rule")
    assert "missing" in text or "operator" in text
    assert MemoryService().query("rule") == "be brief"


async def test_operator_note_is_injected() -> None:
    MemoryService().write("rule", "be brief", kind="operator", note_type="user")
    text, _session = await run_paired_turn("what do you remember")
    assert "Operator notes:" in text
    assert "be brief" in text


async def test_agent_notes_off_blocks_write_keeps_query() -> None:
    text, _session = await run_paired_turn("remember color blue", agent_notes=False)
    assert "remember color blue" in text
    assert MemoryService().query("color") is None
    MemoryService().write("color", "blue", kind="agent")
    recalled, _session = await run_paired_turn("recall color", agent_notes=False)
    assert recalled == "Stub remembered color: blue"
    injected, _session = await run_paired_turn("what do you remember", agent_notes=False)
    assert "blue" not in injected


async def test_transcript_records_the_turn() -> None:
    await run_paired_turn("remember color blue")
    lines = MemoryService().transcript_path.read_text(encoding="utf-8")
    assert "remember color blue" in lines
    assert "Stub remembered color." in lines
