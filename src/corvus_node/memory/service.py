"""Host-owned private memory for one identity.

Organization: Black Rain Labs
Division: Research & Development Division
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

FORMAT_VERSION = 1
NOTE_MAX = 2000
CORE_LINES = 200
CORE_BYTES = 25_000
SEARCH_MAX = 32
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
NOTE_TYPES = frozenset({"user", "feedback", "project", "reference"})
KNOWN_FIELDS = frozenset(
    {
        "id",
        "kind",
        "type",
        "key",
        "text",
        "status",
        "created",
        "updated",
        "provenance",
        "revision",
    }
)


class MemoryError(ValueError):
    """Memory key, text, or record is not usable."""


def memory_dir() -> Path:
    """Node-owned store. Prefix install keeps it with the product, not /root."""
    override = os.environ.get("CORVUS_NODE_MEMORY_DIR", "").strip()
    if override:
        return Path(override)
    prefix = os.environ.get("CORVUS_NODE_PREFIX", "").strip()
    if prefix:
        return Path(prefix) / "memory"
    state = os.environ.get("XDG_STATE_HOME", "").strip()
    if state:
        return Path(state) / "corvus-node" / "memory"
    return Path.home() / ".local" / "state" / "corvus-node" / "memory"


def normalize_key(raw: str) -> str:
    key = raw.strip().lower()
    if not KEY_RE.fullmatch(key):
        raise MemoryError(f"memory key is not usable: {raw!r}")
    return key


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class MemoryService:
    """Versioned note records. Node is the only reader and writer."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or memory_dir()
        self.notes_dir = self.root / "notes"
        self.manifest_path = self.root / "manifest.json"
        self.revisions_path = self.root / "revisions.jsonl"
        self.transcript_path = self.root / "recall.jsonl"

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.root, 0o700)
            os.chmod(self.notes_dir, 0o700)
        except OSError:
            pass
        if not self.manifest_path.is_file():
            self._write_json(
                self.manifest_path,
                {"format_version": FORMAT_VERSION, "notes": "notes"},
            )

    def write(
        self,
        key: str,
        value: str,
        *,
        kind: str = "agent",
        note_type: str = "project",
        provenance: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create or replace the current text. Unknown fields on the old record stay."""
        self.ensure()
        if kind not in {"operator", "agent"}:
            raise MemoryError(f"memory kind is not usable: {kind!r}")
        if note_type not in NOTE_TYPES:
            raise MemoryError(f"memory type is not usable: {note_type!r}")
        clean_key = normalize_key(key)
        text = value if isinstance(value, str) else str(value)
        if len(text) > NOTE_MAX:
            raise MemoryError("memory note exceeds cap")
        existing = self._find(clean_key, kind=kind, include_forgotten=True)
        if kind == "agent":
            operator = self._find(clean_key, kind="operator", include_forgotten=False)
            if operator is not None:
                raise MemoryError("agent cannot change an operator note")
        now = _now()
        if existing is None:
            record: dict[str, Any] = {
                "id": uuid4().hex,
                "kind": kind,
                "type": note_type,
                "key": clean_key,
                "text": text,
                "status": "active",
                "created": now,
                "updated": now,
                "provenance": provenance or {},
                "revision": 1,
            }
        else:
            record = dict(existing)
            record["text"] = text
            record["status"] = "active"
            record["type"] = note_type
            record["updated"] = now
            record["provenance"] = provenance or record.get("provenance") or {}
            record["revision"] = int(record.get("revision") or 1) + 1
        self._save(record)
        self._append_revision(record)
        return self._public(record)

    def query(self, key: str) -> str | None:
        self.ensure()
        try:
            clean = normalize_key(key)
        except MemoryError:
            return None
        for kind in ("operator", "agent"):
            record = self._find(clean, kind=kind, include_forgotten=False)
            if record is not None:
                return str(record.get("text", ""))
        return None

    def search(
        self,
        query: str,
        *,
        kind: str | None = None,
        note_type: str | None = None,
        status: str | None = "active",
    ) -> list[dict[str, Any]]:
        self.ensure()
        needle = query.strip().lower()
        hits: list[dict[str, Any]] = []
        for record in self._load_all():
            if kind and record.get("kind") != kind:
                continue
            if note_type and record.get("type") != note_type:
                continue
            if status and record.get("status") != status:
                continue
            blob = f"{record.get('key', '')} {record.get('text', '')}".lower()
            if needle and needle not in blob:
                continue
            hits.append(self._public(record))
            if len(hits) >= SEARCH_MAX:
                break
        return hits

    def list_notes(self, *, include_forgotten: bool = False) -> list[dict[str, Any]]:
        self.ensure()
        notes = []
        for record in self._load_all():
            if not include_forgotten and record.get("status") != "active":
                continue
            notes.append(self._public(record))
        notes.sort(key=lambda item: (str(item.get("kind")), str(item.get("key"))))
        return notes

    def show(self, note_id: str) -> dict[str, Any] | None:
        self.ensure()
        record = self._by_id(note_id)
        if record is None:
            try:
                key = normalize_key(note_id)
            except MemoryError:
                return None
            for kind in ("operator", "agent"):
                record = self._find(key, kind=kind, include_forgotten=True)
                if record is not None:
                    break
        if record is None:
            return None
        public = self._public(record)
        public["revisions"] = self._revisions_for(str(record.get("id", "")))
        return public

    def forget(self, note_id: str, *, kind: str | None = None) -> dict[str, Any]:
        record = self._require(note_id, kind=kind)
        if kind == "agent" and record.get("kind") != "agent":
            raise MemoryError("agent cannot change an operator note")
        record["status"] = "forgotten"
        record["updated"] = _now()
        record["revision"] = int(record.get("revision") or 1) + 1
        self._save(record)
        self._append_revision(record)
        return self._public(record)

    def purge(self, note_id: str) -> dict[str, Any]:
        record = self._require(note_id, kind=None)
        record["text"] = ""
        record["status"] = "forgotten"
        record["updated"] = _now()
        record["revision"] = int(record.get("revision") or 1) + 1
        self._save(record)
        self._append_revision(record)
        return self._public(record)

    def core_block(self, *, agent_notes: bool) -> tuple[str, list[str]]:
        """Capped notes for the model. Returns the block and the note ids used."""
        self.ensure()
        lines = ["Operator notes:"]
        ids: list[str] = []
        for record in self.list_notes():
            if record.get("kind") == "operator":
                lines.append(f"- {record['key']}: {record['text']}")
                ids.append(str(record["id"]))
        if agent_notes:
            lines.append("Agent notes (not operator rules):")
            for record in self.list_notes():
                if record.get("kind") == "agent":
                    lines.append(f"- {record['key']}: {record['text']}")
                    ids.append(str(record["id"]))
        if len(lines) == 1 or (not agent_notes and len(lines) == 1):
            return "", []
        if lines == ["Operator notes:"] or (
            agent_notes and lines == ["Operator notes:", "Agent notes (not operator rules):"]
        ):
            return "", []
        text = "\n".join(lines)
        encoded = text.encode("utf-8")
        if len(lines) > CORE_LINES or len(encoded) > CORE_BYTES:
            kept: list[str] = []
            size = 0
            for line in lines:
                piece = (line + "\n").encode("utf-8")
                if len(kept) >= CORE_LINES or size + len(piece) > CORE_BYTES:
                    break
                kept.append(line)
                size += len(piece)
            text = "\n".join(kept)
        empty = {
            "Operator notes:",
            "Operator notes:\nAgent notes (not operator rules):",
        }
        if text.strip() in empty:
            return "", []
        return text, ids

    def append_transcript(self, role: str, text: str) -> None:
        self.ensure()
        line = json.dumps({"role": role, "text": text, "time": _now()}, ensure_ascii=False)
        with self.transcript_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        try:
            os.chmod(self.transcript_path, 0o600)
        except OSError:
            pass

    def _require(self, note_id: str, *, kind: str | None) -> dict[str, Any]:
        self.ensure()
        record = self._by_id(note_id)
        if record is None:
            try:
                key = normalize_key(note_id)
            except MemoryError as exc:
                raise MemoryError(f"memory note missing: {note_id}") from exc
            kinds = (kind,) if kind else ("operator", "agent")
            for item in kinds:
                record = self._find(key, kind=item, include_forgotten=True)
                if record is not None:
                    break
        if record is None:
            raise MemoryError(f"memory note missing: {note_id}")
        return dict(record)

    def _find(self, key: str, *, kind: str, include_forgotten: bool) -> dict[str, Any] | None:
        for record in self._load_all():
            if record.get("key") != key or record.get("kind") != kind:
                continue
            if not include_forgotten and record.get("status") != "active":
                continue
            return record
        return None

    def _by_id(self, note_id: str) -> dict[str, Any] | None:
        path = self.notes_dir / f"{note_id}.json"
        if not path.is_file() or path.is_symlink():
            return None
        return self._read_record(path)

    def _load_all(self) -> list[dict[str, Any]]:
        if not self.notes_dir.is_dir():
            return []
        records: list[dict[str, Any]] = []
        for path in sorted(self.notes_dir.glob("*.json")):
            if path.is_symlink() or not path.is_file():
                continue
            record = self._read_record(path)
            if record is not None:
                records.append(record)
        return records

    def _read_record(self, path: Path) -> dict[str, Any] | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict) or "id" not in data:
            return None
        return data

    def _save(self, record: dict[str, Any]) -> None:
        note_id = str(record["id"])
        if not re.fullmatch(r"[0-9a-f]{32}", note_id):
            raise MemoryError("memory id is not usable")
        path = self.notes_dir / f"{note_id}.json"
        self._write_json(path, record)

    def _public(self, record: dict[str, Any]) -> dict[str, Any]:
        out = dict(record)
        return out

    def _append_revision(self, record: dict[str, Any]) -> None:
        line = json.dumps(
            {
                "id": record.get("id"),
                "revision": record.get("revision"),
                "text": record.get("text"),
                "status": record.get("status"),
                "updated": record.get("updated"),
            },
            ensure_ascii=False,
        )
        with self.revisions_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        try:
            os.chmod(self.revisions_path, 0o600)
        except OSError:
            pass

    def _revisions_for(self, note_id: str) -> list[dict[str, Any]]:
        if not self.revisions_path.is_file():
            return []
        found: list[dict[str, Any]] = []
        for line in self.revisions_path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict) and item.get("id") == note_id:
                found.append(item)
        return found

    def _write_json(self, path: Path, data: dict[str, Any]) -> None:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
