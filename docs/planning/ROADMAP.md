**Document:** ROADMAP.md
**Status:** Current
**Organization:** Black Rain Labs
**Division:** Research & Development Division
**Last Updated:** 2026-12-20
**Related Documents:** CHANGES.md, OPERATIONS.md, OVERVIEW.md, POLICY.md, SECURITY.md
**Must Update on Change:** CHANGES.md

# Roadmap

## Now (v0.2.1 — security checkup)

- `./install.sh` into `$HOME/Corvus-Node` (idempotent; sudo only when needed; `corvus` on PATH uses group `corvus` automatically)
- First-install bake works on Ubuntu/Kubuntu (`mktemp` unpack, Debian archive keyring, payload copy without host pydantic)
- Operator CLI command is `corvus` (`start`, `vm start|stop|status`, `chat`, `gui`, `status`, `settings`, `settings set workspace default`, `settings set tools`, `run --once`, `update`)
- `corvus start` brings Node up and asks before the guest (Enter skips the VM). `corvus vm stop` shuts down the guest only (confirmation; Node stays up). `corvus stop` shuts down the guest then Node (confirmation; sudo for systemd). After `corvus stop`, start again with `corvus start` (not `./install.sh`)
- `corvus gui` splash (PySide6). Fail-closes if Qt/PySide is missing. Does not talk to Node. Does not write launch rules
- Firecracker / jailer **v1.19.0** and guest kernel **Linux 6.18.65**, SHA-256 pinned. `./install.sh` rebakes when those hashes change. `corvus update` refreshes the operator isolation files or fail-closes with `./install.sh`
- Installer tries PySide6 (optional extra) and host xcb/EGL/fontconfig libs; a miss does not abort (CLI stays). `corvus update` upgrades the wheel, then tries GUI extras
- Releases ship `gui/corvus_gui/` only (not REQUESTS.md or GUI workflow docs)
- GUI/core contract: `docs/gui/AVAILABLE.md` (core) and `gui/REQUESTS.md` (GUI team)
- Host AF_UNIX control socket (group `corvus`); guest stays AF_VSOCK
- Firecracker jail dirs stay `/var/lib/corvus-node` (vsock path limit)
- Version check vs GitHub **releases** (wheel); unreleased local trees do not update from GitHub
- `./install.sh` from a git checkout (or unpacked snapshot with `src/`) uses this tree; `--release` / `corvus update` use the GitHub release wheel (upgrade or keep)
- Each version ships `--help` / `status` that name this build; unimplemented verbs fail closed
- Each new version is a GitHub Release (wheel + install tarball) via `.github/workflows/release.yml` on merge to `main` or a `v*` tag. Bump only when operators should get a batch; later merges on the same version do not replace the wheel.
- Live host workspace, jailer, hop MAC, RBAC, stub chat
- Default workspace `$XDG_DATA_HOME/corvus-node/workspace` (or `~/.local/share/corvus-node/workspace`), mode `0700`, created by the operator CLI. Disabled until `settings set workspace default`. `settings unset workspace` leaves the directory in place
- `file_list` lists one directory level on an allowed workspace (stub-first)
- `file_mkdir`, `file_delete`, and `file_search` on an allowed workspace (stub-first)
- Saved memory on the host. On by default for the local operator. The model can remember, recall, and forget. `corvus memory` lists, searches, edits, forgets, and purges. A later GUI uses the same Node RPCs
- Unit tests without a VM (`make test`); operator KVM smoke (`make smoke`); checkout live-test Node (`make dev-live`, `make smoke-dev`)

## Next

A live model behind Node, using the same `memory_calls` path. Stub stays the CI stand-in.

## Later

- Skills in-guest after host allow
- Finish RBAC (elevation UX, remaining firewall gaps)
- Split E1 vs E3 as separate guest processes
- Polkit later. This version: `corvus` on PATH uses group `corvus` via `sg` (no `newgrp`)
- Full operator window (Qt) on the same Node control socket (after AVAILABLE + requests)
- Social gateways (Telegram, WhatsApp) binding principals on Node
- Hypervisor as fleet dash for many Corvus-Node instances

**Black Rain Labs - Research & Development Division**
