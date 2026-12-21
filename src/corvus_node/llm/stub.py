"""Deterministic stub LLM for CI. Not a provider.

New tools and LLM-facing features must land here first so `make test` can
exercise the path. See AGENTS.md (stub first) and tests/test_stub.py.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

_PATH = re.compile(r"([\w./-]+\.\w+)")
_LIST = re.compile(r"\b(list|ls|dir)\b", re.IGNORECASE)
_WRITE = ("edit", "write", "fix", "change", "update", "create", "replace")
_READ = ("read", "review", "open", "show", "cat", "look")
_REMEMBER = re.compile(
    r"\bremember(?:\s+that)?\s+([a-z0-9][a-z0-9._-]{0,63})\s+(?:is\s+)?(.+)$",
    re.IGNORECASE,
)
_RECALL = re.compile(
    r"\b(?:recall|what is)\s+([a-z0-9][a-z0-9._-]{0,63})\b",
    re.IGNORECASE,
)
_FORGET = re.compile(r"\bforget\s+([a-z0-9][a-z0-9._-]{0,63})\b", re.IGNORECASE)
_REMEMBERED = re.compile(r"\bwhat do you (?:remember|know)\b", re.IGNORECASE)
_MKDIR = re.compile(r"\b(?:mkdir|make folder|create folder)\s+(\S+)", re.IGNORECASE)
_DELETE = re.compile(r"\b(?:delete|remove)\s+(\S+)", re.IGNORECASE)
_SEARCH = re.compile(r"\b(?:search|find|grep)\s+(.+)$", re.IGNORECASE)


@dataclass(frozen=True)
class StubCompletion:
    content: str
    tool_calls: list[dict[str, Any]]
    finish_reason: str
    memory_calls: list[dict[str, Any]] = field(default_factory=list)


def _memory_after_last_user(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    trailing: list[dict[str, Any]] = []
    for message in reversed(messages):
        role = str(message.get("role"))
        if role == "user":
            break
        if role == "memory":
            trailing.append(message)
    trailing.reverse()
    return trailing


def _tools_after_last_user(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    trailing: list[dict[str, Any]] = []
    for message in reversed(messages):
        role = str(message.get("role"))
        if role == "user":
            break
        if role == "tool":
            trailing.append(message)
    trailing.reverse()
    return trailing


def _last_user(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if str(message.get("role")) == "user":
            return str(message.get("content", ""))
    return ""


def _schema_names(tools_schema: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for entry in tools_schema:
        name = str(entry.get("name") or (entry.get("function") or {}).get("name") or "")
        if name:
            names.append(name)
    return names


def _path(text: str) -> str:
    match = _PATH.search(text)
    return match.group(1) if match else "hello.txt"


def _write_content(text: str) -> str:
    quoted = re.search(r"""to\s+["'](.+)["']""", text)
    if quoted:
        return quoted.group(1)
    say = re.search(r"\bsay\s+(.+)$", text, re.IGNORECASE)
    if say:
        return say.group(1).strip()
    return "hello from file_write"


def _pick_memory(text: str, *, memory: bool, agent_notes: bool) -> list[dict[str, Any]]:
    if not memory:
        return []
    remembered = _REMEMBER.search(text.strip())
    if remembered and agent_notes:
        return [
            {
                "id": "mem_stub_1",
                "op": "write",
                "key": remembered.group(1).lower(),
                "value": remembered.group(2).strip(),
            }
        ]
    recalled = _RECALL.search(text)
    if recalled:
        return [{"id": "mem_stub_1", "op": "query", "key": recalled.group(1).lower()}]
    forgotten = _FORGET.search(text)
    if forgotten and agent_notes:
        return [{"id": "mem_stub_1", "op": "forget", "key": forgotten.group(1).lower()}]
    return []


def _pick_calls(text: str, names: list[str]) -> list[tuple[str, dict[str, str]]]:
    """Pick one tool from the allowlist using the user text. Not a model."""
    available = set(names)
    lower = text.lower()
    path = _path(text)
    write = any(word in lower for word in _WRITE)
    read = any(word in lower for word in _READ)
    listing = _LIST.search(text) is not None
    mkdir = _MKDIR.search(text)
    if mkdir and "file_mkdir" in available:
        return [("file_mkdir", {"path": mkdir.group(1)})]
    deleted = _DELETE.search(text)
    if deleted and "file_delete" in available:
        return [("file_delete", {"path": deleted.group(1)})]
    searched = _SEARCH.search(text)
    if searched and "file_search" in available:
        return [("file_search", {"path": "/workspace", "query": searched.group(1).strip()})]
    if write and "file_write" in available:
        return [("file_write", {"path": path, "content": _write_content(text)})]
    if "file_list" in available and listing and not read:
        return [("file_list", {"path": "/workspace"})]
    if "file_read" in available and (read or "echo" not in available):
        return [("file_read", {"path": path})]
    if "echo" in available:
        return [("echo", {"text": "Hello from echo"})]
    if "file_write" in available:
        return [("file_write", {"path": path, "content": _write_content(text)})]
    return []


class StubLlm:
    def complete(
        self,
        messages: list[dict[str, Any]],
        tools_schema: list[dict[str, Any]] | None = None,
        *,
        memory: bool = False,
        agent_notes: bool = True,
    ) -> StubCompletion:
        tool_messages = _tools_after_last_user(messages)
        memory_messages = _memory_after_last_user(messages)
        if tool_messages or memory_messages:
            if memory_messages and not tool_messages:
                return StubCompletion(
                    content=_after_memory(memory_messages),
                    tool_calls=[],
                    finish_reason="stop",
                    memory_calls=[],
                )
            parts = [str(m.get("content", "")) for m in memory_messages + tool_messages]
            combined = "; ".join(parts)
            return StubCompletion(
                content=f"Stub LLM after tools: {combined}",
                tool_calls=[],
                finish_reason="stop",
                memory_calls=[],
            )
        last_user = _last_user(messages)
        memory_calls = _pick_memory(last_user, memory=memory, agent_notes=agent_notes)
        if memory_calls:
            return StubCompletion(
                content="",
                tool_calls=[],
                finish_reason="tool_calls",
                memory_calls=memory_calls,
            )
        if tools_schema:
            calls = []
            picked = _pick_calls(last_user, _schema_names(tools_schema))
            for index, (name, args) in enumerate(picked):
                calls.append(
                    {
                        "id": f"call_stub_{index + 1}",
                        "name": name,
                        "arguments": args,
                    }
                )
            if calls:
                return StubCompletion(
                    content="",
                    tool_calls=calls,
                    finish_reason="tool_calls",
                    memory_calls=[],
                )
        text = f"Stub LLM response: {last_user}" if last_user else "Stub LLM response for turn."
        injected = ""
        for message in messages:
            content = str(message.get("content", ""))
            if str(message.get("role")) == "system" and "Operator notes:" in content:
                injected = str(message.get("content", ""))
                break
        if injected and _REMEMBERED.search(last_user):
            text = f"Stub LLM memory: {injected}"
        return StubCompletion(content=text, tool_calls=[], finish_reason="stop", memory_calls=[])


def _after_memory(messages: list[dict[str, Any]]) -> str:
    """Turn an Engine 4 result into a short stub reply. Not a model."""
    raw = str(messages[-1].get("content", ""))
    if "forgotten" in raw and "True" in raw:
        key = _field(raw, "key") or "note"
        return f"Stub forgot {key}."
    if "'ok': True" in raw or '"ok": true' in raw:
        key = _field(raw, "key") or "note"
        return f"Stub remembered {key}."
    if "error" in raw:
        return f"Stub LLM after memory: {raw}"
    key = _field(raw, "key") or "note"
    value = _field(raw, "value")
    if value in {None, "", "None"}:
        return f"Stub remembered {key}: (none)"
    return f"Stub remembered {key}: {value}"


def _field(raw: str, name: str) -> str | None:
    match = re.search(rf"['\"]{name}['\"]:\s*['\"]([^'\"]*)['\"]", raw)
    if match:
        return match.group(1)
    match = re.search(rf"['\"]{name}['\"]:\s*([^,}}]+)", raw)
    if not match:
        return None
    return match.group(1).strip().strip("'\"")


def dump_tool_arguments(arguments: dict[str, Any]) -> str:
    return json.dumps(arguments)
