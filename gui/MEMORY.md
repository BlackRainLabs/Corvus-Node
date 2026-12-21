**Document:** MEMORY.md
**Status:** Later
**Organization:** Black Rain Labs
**Division:** Research & Development Division
**Last Updated:** 2026-12-20
**Related Documents:** REQUESTS.md, docs/gui/AVAILABLE.md, docs/architecture/MEMORY.md

# Memory window (later)

The operator window is not in this build. When it is built, it manages memory only through Node.

- Call the control-socket RPCs in `docs/gui/AVAILABLE.md`: `memory_list`, `memory_search`, `memory_show`, `memory_set`, `memory_forget`, `memory_purge`.
- Do not open the memory directory. Node is the only reader and writer.
- Search uses the note records Node returns: id, kind, type, key, text, status, timestamps, provenance.
- Edit an operator note with `memory_set`. Hide a note with `memory_forget`. Erase text with `memory_purge`.
- Show operator notes and agent notes as different kinds. Agent notes are not operator rules.
- If a record has a field this window does not know, keep it when sending an edit back. Node preserves unknown fields.
- A later index or add-on may appear beside the records. The note record stays the source of truth.
- The splash still does not talk to Node.

**Black Rain Labs - Research & Development Division**
