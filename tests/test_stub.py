"""Deterministic stub LLM (no VM).

Organization: Black Rain Labs
Division: Research & Development Division
"""

from corvus_node.llm.stub import StubLlm

_READ = [{"name": "file_read"}]
_WRITE = [{"name": "file_write"}]
_BOTH = [{"name": "file_read"}, {"name": "file_write"}]
_ECHO = [{"name": "echo"}]
_LIST = [{"name": "file_list"}]
_READ_LIST = [{"name": "file_read"}, {"name": "file_list"}]


def test_chat_without_tools() -> None:
    out = StubLlm().complete([{"role": "user", "content": "hello"}])
    assert out.tool_calls == []
    assert "hello" in out.content


def test_hello_with_echo() -> None:
    out = StubLlm().complete([{"role": "user", "content": "hello"}], tools_schema=_ECHO)
    assert out.tool_calls[0]["name"] == "echo"


def test_hello_with_file_read_defaults_hello_txt() -> None:
    out = StubLlm().complete([{"role": "user", "content": "hello"}], tools_schema=_READ)
    assert out.tool_calls[0]["name"] == "file_read"
    assert out.tool_calls[0]["arguments"]["path"] == "hello.txt"


def test_review_named_file() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "review notes.txt"}],
        tools_schema=_READ,
    )
    assert out.tool_calls[0]["name"] == "file_read"
    assert out.tool_calls[0]["arguments"]["path"] == "notes.txt"


def test_edit_named_file() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "edit notes.txt to 'done'"}],
        tools_schema=_WRITE,
    )
    call = out.tool_calls[0]
    assert call["name"] == "file_write"
    assert call["arguments"]["path"] == "notes.txt"
    assert call["arguments"]["content"] == "done"


def test_edit_prefers_write_when_both_allowed() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "edit notes.txt"}],
        tools_schema=_BOTH,
    )
    assert [c["name"] for c in out.tool_calls] == ["file_write"]


def test_review_prefers_read_when_both_allowed() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "review notes.txt"}],
        tools_schema=_BOTH,
    )
    assert [c["name"] for c in out.tool_calls] == ["file_read"]


def test_after_tools_ignores_prior_turn_tools() -> None:
    out = StubLlm().complete(
        [
            {"role": "user", "content": "edit notes.txt to 'done'"},
            {"role": "tool", "content": "{'ok': True}"},
            {"role": "assistant", "content": "Stub LLM after tools"},
            {"role": "user", "content": "review notes.txt"},
        ],
        tools_schema=_BOTH,
    )
    assert out.tool_calls[0]["name"] == "file_read"
    assert out.tool_calls[0]["arguments"]["path"] == "notes.txt"


def test_list_keyword_picks_file_list() -> None:
    for text in ("list the workspace", "ls", "dir"):
        out = StubLlm().complete([{"role": "user", "content": text}], tools_schema=_LIST)
        assert out.tool_calls[0]["name"] == "file_list"
        assert out.tool_calls[0]["arguments"]["path"] == "/workspace"


def test_list_beats_read_default_when_echo_missing() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "ls"}],
        tools_schema=_READ_LIST,
    )
    assert out.tool_calls[0]["name"] == "file_list"


def test_hello_does_not_list() -> None:
    out = StubLlm().complete([{"role": "user", "content": "hello"}], tools_schema=_LIST)
    assert out.tool_calls == []


def test_remember_is_a_memory_call() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "remember color blue"}],
        memory=True,
    )
    assert out.tool_calls == []
    assert out.memory_calls[0]["op"] == "write"
    assert out.memory_calls[0]["key"] == "color"
    assert out.memory_calls[0]["value"] == "blue"


def test_recall_is_a_memory_query() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "recall color"}],
        memory=True,
    )
    assert out.memory_calls[0]["op"] == "query"
    assert out.memory_calls[0]["key"] == "color"


def test_remember_ignored_when_memory_off() -> None:
    out = StubLlm().complete([{"role": "user", "content": "remember color blue"}])
    assert out.memory_calls == []
    assert "remember color blue" in out.content


def test_remember_that_and_what_is() -> None:
    saved = StubLlm().complete(
        [{"role": "user", "content": "remember that color is blue"}],
        memory=True,
    )
    assert saved.memory_calls[0]["op"] == "write"
    assert saved.memory_calls[0]["key"] == "color"
    assert saved.memory_calls[0]["value"] == "blue"
    asked = StubLlm().complete(
        [{"role": "user", "content": "what is color"}],
        memory=True,
    )
    assert asked.memory_calls[0]["op"] == "query"
    assert asked.memory_calls[0]["key"] == "color"


def test_forget_is_a_memory_call() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "forget color"}],
        memory=True,
    )
    assert out.memory_calls[0]["op"] == "forget"
    assert out.memory_calls[0]["key"] == "color"


def test_remember_skipped_when_agent_notes_off() -> None:
    out = StubLlm().complete(
        [{"role": "user", "content": "remember color blue"}],
        memory=True,
        agent_notes=False,
    )
    assert out.memory_calls == []
    asked = StubLlm().complete(
        [{"role": "user", "content": "recall color"}],
        memory=True,
        agent_notes=False,
    )
    assert asked.memory_calls[0]["op"] == "query"


def test_after_memory_replies() -> None:
    wrote = StubLlm().complete(
        [
            {"role": "user", "content": "remember color blue"},
            {"role": "memory", "content": "{'ok': True, 'key': 'color'}"},
        ]
    )
    assert wrote.content == "Stub remembered color."
    recalled = StubLlm().complete(
        [
            {"role": "user", "content": "recall color"},
            {"role": "memory", "content": "{'key': 'color', 'value': 'blue'}"},
        ]
    )
    assert recalled.content == "Stub remembered color: blue"
    missing = StubLlm().complete(
        [
            {"role": "user", "content": "recall color"},
            {"role": "memory", "content": "{'key': 'color', 'value': None}"},
        ]
    )
    assert missing.content == "Stub remembered color: (none)"
    forgot = StubLlm().complete(
        [
            {"role": "user", "content": "forget color"},
            {"role": "memory", "content": "{'ok': True, 'key': 'color', 'forgotten': True}"},
        ]
    )
    assert forgot.content == "Stub forgot color."


def test_what_do_you_know_echoes_injected_notes() -> None:
    out = StubLlm().complete(
        [
            {
                "role": "system",
                "content": (
                    "Operator notes:\n- rule: be brief\n"
                    "Agent notes (not operator rules):\n- color: blue"
                ),
            },
            {"role": "user", "content": "what do you know"},
        ]
    )
    assert "be brief" in out.content
    assert "blue" in out.content


def test_mkdir_delete_search_keywords() -> None:
    mkdir = StubLlm().complete(
        [{"role": "user", "content": "mkdir notes"}],
        tools_schema=[{"name": "file_mkdir"}],
    )
    assert mkdir.tool_calls[0]["name"] == "file_mkdir"
    deleted = StubLlm().complete(
        [{"role": "user", "content": "delete notes.txt"}],
        tools_schema=[{"name": "file_delete"}],
    )
    assert deleted.tool_calls[0]["name"] == "file_delete"
    found = StubLlm().complete(
        [{"role": "user", "content": "search hello"}],
        tools_schema=[{"name": "file_search"}],
    )
    assert found.tool_calls[0]["name"] == "file_search"
    assert found.tool_calls[0]["arguments"]["query"] == "hello"


def test_after_tools_stops() -> None:
    out = StubLlm().complete(
        [
            {"role": "user", "content": "review notes.txt"},
            {"role": "tool", "content": "{'content': 'hi'}"},
        ],
        tools_schema=_READ,
    )
    assert out.tool_calls == []
    assert "after tools" in out.content
