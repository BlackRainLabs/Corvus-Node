**Document:** OVERVIEW.md
**Status:** Current
**Organization:** Black Rain Labs
**Division:** Research & Development Division
**Last Updated:** 2026-12-20
**Related Documents:** AGENT-WORKFLOW.md, POLICY.md, OPERATIONS.md, CHANGES.md, SECURITY.md, AVAILABLE.md
**Must Update on Change:** CHANGES.md
**AI Instruction:** When revising this document, review Core Principles & Invariants here, update CHANGES.md, and do not contradict core fundamentals. Architecture graph: CLI/GUI → host AF_UNIX → Node → allowed workspaces; Node → AF_VSOCK → Firecracker VM (E1–E4). No supervisor box.

# Corvus-Node Architecture Overview

**Status:** Current — v0.2.1 security checkup
**Organization:** Black Rain Labs
**Division:** Research & Development Division

## v0.2.1 graph (authoritative)

```
         CLI / GUI
              |
     host AF_UNIX (0660, group corvus)
              |
            Node  --------  Allowed workspaces / directories
              |
           AF_VSOCK
              |
    +---- Firecracker VM ----+
    | E1 tools  E2 channels  |
    | E3 LLM    E4 memory    |
    +------------------------+
```

**Node** is Corvus-Node on the **host**. The four engines live **only** inside the microVM. There is no supervisor component in this product. CLI is the firewall console: it writes rules; every hop is still filtered and MAC-checked. Launch is **jailer-only** (fail closed). The guest payload is not the host TCB.

## Core Principles & Invariants (Authoritative)

These principles must be respected across all documents and code:

1. **Everything crosses Node** — CLI/GUI never talks to engines or Firecracker except through Node. Node mediates RBAC, audit, LLM credentials, memory, and workspace file I/O.
2. **Strict star topology** — Engines have no direct external or inter-engine communication. Their only path off the guest is **AF_VSOCK to Node**.
3. **No direct LLM-to-tool execution** — Engine 3 cannot call tools or access memory. Tool and memory hops go to Node for validation.
4. **Deterministic validation only** — Node performs **no LLM-based semantic inspection**. Validation uses structured metadata, correlation ids, capability tags, and allowlists.
5. **Launch-time immutability** — Tools and the workspace allowlist are selected at launch. Changing them requires a new microVM.
6. **Host-owned memory** — Persistent memory lives on the host (Node). Three tiers: core notes injected on `llm_request`, recall by key through Engine 4, and an archive searched by keyword. The local operator has memory on unless it is turned off. Engine 4 is the guest client. Engine 3 never opens the store.
7. **Full auditability of every hop** — Every message is logged with correlation ids. Audit is durable on the host (hash-chained JSONL), not in the guest and not in the jail instance dir.
8. **4-engine model** — The Firecracker VM contains exactly four engines (tools, channels, LLM, memory). v0.2.1 still runs them in one guest process. `source_engine` is a claim; hop MAC does not authenticate a pwned guest.
9. **Default deny, chat implicit** — RBAC is baked into Node. Basic LLM chat is allowed. For the local operator, memory is on unless turned off. Anything else is an added rule or elevation. CLI writes rules; it does not skip the filter.
10. **Hop integrity** — Host mints the hop key (`session_init`). Later vsock envelopes carry seq + HMAC bound to `vm_instance_id`. Mid-path alteration is dropped and flagged. HMAC does not prove user intent.
11. **Jailer is the VMM path** — The Node **service** (`corvus serve`, systemd) requires root, jailer, KVM, and hashed kernel/rootfs/Firecracker/jailer. Install is `./install.sh` (sudo when needed) into `$HOME/Corvus-Node`; a git checkout installs that tree, `corvus update` is the GitHub release wheel. Jail chroots stay `/var/lib/corvus-node`. The operator CLI (`start` / `vm start` / `chat` / `vm stop`) talks to Node over host AF_UNIX and does not use sudo. `corvus start` brings Node up and asks before starting the guest (Enter skips the VM). `vm start` starts the guest with no extra prompt. `vm stop` shuts down the guest only (confirmation; Node stays up). `corvus stop` shuts down the guest then the Node systemd unit (confirmation; sudo for `systemctl stop`). After `corvus stop`, start again with `corvus start` — not `./install.sh`. No raw Firecracker. No TCP product mode.
12. **Slim guest** — The image contains protocol, runtime, tools, and the guest entry. Host Node, policy, LLM keys, audit, and launcher are not copied into the VM.

## Product

Corvus-Node is a **single-agent** harness. v0.2.1 ships a guided installer (`./install.sh` from a checkout installs that tree; `corvus update` is the GitHub release wheel, CLI always, GUI extras if they install, isolation files when the kernel or VMM pins change) and the **operator CLI** (`start` / `vm start` / `chat` / `gui` / `vm stop` / `status` / `settings` / `run --once` / `update`). `corvus gui` is a PySide6 splash on the same layer as the CLI: a thin client of Node. The splash does not talk to Node in this version. Node owns jailer, vsock, RBAC, and the control socket. The GUI team owns `gui/`; core publishes the socket contract in `docs/gui/AVAILABLE.md`. Social gateways (Telegram, WhatsApp) identify principals on Node later. A fleet control plane is Corvus Hypervisor — later, not a box in this graph. Host-root / SEV-SNP is out of scope: if the box is owned, RAM dumps win.

Allowed workspaces are attached to **Node**. `--workspace /path` is a live host directory Node may read and write after RBAC. The operator CLI also creates a default directory (`$XDG_DATA_HOME/corvus-node/workspace`, or `~/.local/share/corvus-node/workspace`, mode `0700`). That directory is not on the allowlist until `settings set workspace default` or a custom path is set. File tools use `/workspace` paths that Node maps onto the allowed tree. `file_list` lists one directory level. The rest of the host is invisible. The guest does not mount the host folder.

## Transport

Node ↔ guest is **AF_VSOCK** only. CLI/GUI ↔ Node is **host AF_UNIX** (control socket, `0660`, group `corvus`). The Node service without KVM/vsock/jailer/root fails closed. There is no TCP product mode. Envelope version **1.1** (seq, payload hash, MAC). Session key is host-minted on `session_init`, never on the kernel cmdline.

## Major components

- **CLI / GUI** — operator surface for this one agent (CLI writes rules; `corvus gui` is the splash in this preview; later windows use the same AF_UNIX socket)
- **Node (host)** — Corvus-Node: firewall policy, principals, hop MAC, durable audit, LLM gateway, memory store, workspace allowlist, jailer launch, vsock, operator control socket, channel adapters
- **Allowed workspaces** — host directories Node may read and write after RBAC; not a free view of the machine
- **Firecracker VM** — isolation boundary, started only via jailer
- **Engines (guest)** — E1 tools, E2 channels, E3 LLM client, E4 memory client (non-root after mounts)

Policy details: [POLICY.md](POLICY.md). Threat model: [SECURITY.md](../../SECURITY.md).

**Black Rain Labs - Research & Development Division**
