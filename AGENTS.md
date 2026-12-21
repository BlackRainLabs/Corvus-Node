# AGENTS.md — Instructions for AI Coding Agents

**Project:** Corvus-Node  
**Purpose:** Single-agent harness. **Node** on the host (CLI/GUI, workspaces, RBAC, vsock). Four engines inside one Firecracker VM.

The product name is **Corvus-Node**. `corvus` is only the operator CLI command. Never call this product Corvus (a different creator's project). Paths `$HOME/Corvus-Node`, group `corvus`, unit `corvus-node.service`, and package `corvus_node` stay. Corvus Hypervisor is the later fleet control plane — do not add a supervisor box to this architecture.

## Critical Rules

1. **Start with these documents**:
   - `docs/architecture/OVERVIEW.md` (Core Principles & Invariants — authoritative)
   - `docs/architecture/POLICY.md` (firewall RBAC)
   - Root `SECURITY.md` (threat model)
   - Root `CHANGES.md` (latest changes)
   - `docs/architecture/AGENT-WORKFLOW.md` (guest engine behavior)
   - `docs/planning/OPERATIONS.md` (this-tree vs GitHub release, before-merge loop, bake, smoke)
   - Root `README.md` (operator: GitHub Release tarball, not a git clone)
   - `docs/gui/AVAILABLE.md` (control-socket RPCs the GUI may use)

2. **Implementation code** lives under `src/corvus_node/` (`protocol`, `node` including control/settings/daemon, `runtime`, `policy`, `identity`, `gateway`, `audit`, `llm`, `memory`, `tools`, `vm`). Guest entry is `guest/`. GUI runtime is `gui/corvus_gui/` (Qt). Core owns `docs/gui/AVAILABLE.md`. The GUI team owns `gui/` (including `gui/REQUESTS.md`) and must not edit Node, guest, jailer, or packaging.

3. **Changelog is Mandatory**:
   - Every change must be recorded in root `CHANGES.md` with proper format and today's date.

4. **Per-version runnable CLI**:
   - Each version ships a working operator CLI. `--help` and `status` describe **this build** (what runs, what is not in this version).
   - A verb that is not implemented fails closed with the version id. Never a fake success.
   - `corvus status` runs without KVM and reports isolation gaps plus a GitHub version check.
   - `./install.sh` once (`$HOME/Corvus-Node` venv + group + systemd Node; `corvus` on PATH uses group `corvus` via `sg`). Operator `vm` / `chat` / `run` do not use sudo. `sudo make install` is the inner privileged step.
   - `corvus vm start|stop|status` is the Firecracker guest. `corvus start` brings Node up and asks before starting the guest (Enter skips the VM; `--yes` starts it). `vm start` starts the guest with no extra prompt. `vm stop` shuts down the guest only (confirmation; Node stays up). `corvus stop` shuts down the guest then the Node systemd unit (confirmation; sudo for `systemctl stop`). After `corvus stop`, start again with `corvus start` — not `./install.sh`.
   - `corvus settings` shows the folder and tools. `settings set workspace default` allows the default directory. `settings set workspace /path` allows another folder. `settings unset workspace` turns it off and leaves the files. `settings set tools echo,file_read,file_write,file_list,file_mkdir,file_delete,file_search` remembers tools. Memory is on for the local operator. `corvus memory` lists notes. `corvus memory off` turns memory off. Allowing a folder does not turn tools on. A running guest keeps the old rules until `vm stop` then `vm start`.
   - `corvus update` is for the **installed** app vs GitHub **releases** (wheel into `$HOME/Corvus-Node/venv`, not a git clone). It upgrades the CLI and then tries GUI extras (PySide6 is optional). Missing GUI deps do not abort the update. After the wheel it refreshes kernel, Firecracker, jailer, and rootfs when those hashes no longer match, or fail-closes with an instruction to unpack the GitHub install bundle and run `./install.sh`. It does not touch `$HOME/Corvus-Node-dev`. It asks to upgrade or keep the current version. If Node is running it then confirms, shuts down the guest and Node, then installs, then starts Node again. `--yes` skips the prompts. It must **not** overwrite a local unreleased tree (dirty, ahead of origin, or version newer than GitHub — the pre-PR internal test case, e.g. local `0.1.9` while GitHub is still `0.1.8`).
   - `corvus gui` launches the splash (this preview). It checks PySide/Qt first and fail-closes with the version id if missing. `./install.sh` tries those deps (pip PySide6 plus host xcb/EGL libs) and continues if they are not available so the CLI still works. If splash fail-closes on missing OS libs, re-run `./install.sh`. The splash does not talk to Node and does not write launch rules.
   - `./install.sh` from a git checkout (or an unpacked snapshot with `src/`) installs **this tree** into the operator prefix `$HOME/Corvus-Node`. `--release`, or no local source, uses the GitHub release wheel. The installer does not announce a newer GitHub version; `corvus status` / `corvus update` do. Checkout live tests use `make smoke-here` against `$HOME/Corvus-Node-dev`. That path does not replace the operator Node. `make test` stays VM-free.
   - **GitHub Release is a batch, not a per-PR tax.** Bump `pyproject.toml`, `src/corvus_node/__init__.py`, and README only when operators should get new files. Merge other work at the current version. `.github/workflows/release.yml` publishes `vX.Y.Z` if that version has no Release yet; later merges on the same version skip (one version string, one wheel). Do not ship a version string without that Release. Contributors use `./install.sh` from the clone for unreleased `main`. Operators use `corvus update` when the version on GitHub is newer.
   - **Real timestamps.** Never `export GIT_AUTHOR_DATE` or `GIT_COMMITTER_DATE` (including when rewriting a commit). Unset them if they are already in the environment. GitHub lists files by author date. Commits, `CHANGES.md`, docs **Last Updated**, and GitHub Releases use the wall clock. `make test` refuses those variables.
   - **Branding.** The product is **Corvus-Node**. `corvus` is only the operator CLI. Never call this product Corvus (a different creator's project). Commits, docs, and CLI copy are **Black Rain Labs - Research & Development Division**. Never add Cursor as an author. Strip `Co-authored-by: Cursor`, Made by, Created by, Generated by, and similar AI trailers (`packaging/strip-ai-trailers.sh`, `.githooks/commit-msg`). Human GitHub Contributors and human `Co-authored-by` lines are allowed.

5. **Runtime Agent Workflow**:
   - `AGENT-WORKFLOW.md` is binding for guest behavior.
   - Respect the 4-Engine Model strictly.
   - Engine 3 (LLM) must never directly call tools or memory.
   - Guest-side tools (`echo`) run in the guest after Node RBAC allow. Node never executes arbitrary agent tool code.
   - File I/O on an allowed workspace is Node-owned host bytes (like memory). The default directory is created disabled until the operator allows it. Engine 3 still never opens files.
   - **Stub first:** a new tool or guest-visible LLM behavior is not done until `StubLlm` can exercise it and `make test` covers it. The stub is deterministic (keywords + allowlist), not a provider. Add a case in `tests/test_stub.py`. Live KVM smoke is `make smoke` against the installed Node (`CORVUS_NODE_SMOKE=1`, no sudo).

6. **Documentation Standards**:
   - Update "Last Updated" to today's date.
   - Maintain Related Documents and "Must Update on Change: CHANGES.md".
   - Avoid `---` YAML frontmatter separators on docs.

7. **Isolation**:
   - Production path is Firecracker + vsock. No TCP product mode.
   - CLI/GUI talk to Node on host AF_UNIX (`0660`, group `corvus`). The Node **service** needs jailer/KVM/root. The operator CLI does not. `vm` / `chat` fail closed if Node is not running (`corvus start` after an install; `./install.sh` if Corvus-Node was never set up).
   - Workspace host paths are an allowlist on **Node**. Node reads and writes those files after RBAC. The guest does not mount the host folder.

8. **Do not copy Corvus Hypervisor.** Use it as a principles spec. Do not paste `src/corvus/`, the Operator Console, catalogs, or grants.

9. **GUI vs core.** GUI agents edit only `gui/`. They read AVAILABLE; they file requests in `gui/REQUESTS.md`. Core implements Node RPCs and updates AVAILABLE. Releases ship `gui/corvus_gui/` only (not REQUESTS, not this README, not Cursor rules).

See the full workflow rules in `docs/architecture/AGENT-WORKFLOW.md`.

**Black Rain Labs - Research & Development Division**
