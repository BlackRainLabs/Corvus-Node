**Document:** MEMORY.md
**Status:** Current
**Organization:** Black Rain Labs
**Division:** Research & Development Division
**Last Updated:** 2026-12-20
**Related Documents:** OVERVIEW.md, POLICY.md, AGENT-WORKFLOW.md, AVAILABLE.md, CHANGES.md
**Must Update on Change:** CHANGES.md

# Memory

Node owns the store. Engine 3 never opens it. The local operator has memory on by default. The model sees a capped core block because Node injects it on `llm_request`. Remember, recall, and forget travel as `memory_calls`, then Engine 4 hops to Node.

## Tiers

- **Core.** Active operator notes and agent notes. Node injects a capped block on every model call. Operator notes are labeled `Operator notes:`. Agent notes are labeled `Agent notes (not operator rules):`.
- **Recall.** The live guest keeps its short message window. Node appends a transcript. A new session does not dump that transcript into the prompt. The model recalls a note by key through Engine 4.
- **Archive.** Older notes stay in the store. Search is keyword match on key and text. No embeddings.

## Records

One JSON file per note under the memory directory, plus `manifest.json` with `format_version`. Required fields: `id`, `kind` (`operator` or `agent`), `type` (`user`, `feedback`, `project`, `reference`), `key`, `text`, `status` (`active` or `forgotten`), `created`, `updated`, `provenance`, `revision`. A rewrite keeps fields this version does not know.

Forget sets `status` to `forgotten` and hides the note from the agent and from injection. Purge also clears `text`. Revisions stay in `revisions.jsonl`.

Caps: one note 2000 characters. Core block 200 lines or 25 KB. Keys are simple names.

## Trust

- Operator notes are written by `corvus memory set`. The agent may read them. A guest write cannot change or delete them.
- Agent notes are written when the model asks to remember. The operator can forget or purge them, and can turn agent-note injection and writes off.
- Channel principals are denied.
- `corvus memory off` denies memory hops and skips injection. A running guest keeps the old rule until `vm stop` then `vm start`.

## Operator surface

The CLI and a later GUI call Node. They do not open the memory directory. RPCs: `memory_list`, `memory_search`, `memory_show`, `memory_set`, `memory_forget`, `memory_purge`.

Store path: `$CORVUS_NODE_MEMORY_DIR`, else `$CORVUS_NODE_PREFIX/memory`, else `$XDG_STATE_HOME/corvus-node/memory`. Mode `0700`.

**Black Rain Labs - Research & Development Division**
