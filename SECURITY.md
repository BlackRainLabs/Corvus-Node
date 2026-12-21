# Security Policy

**Organization:** Black Rain Labs
**Division:** Research & Development Division
**Last Updated:** 2026-12-20

## Threat model (v0.2.1)

- **Guest is hostile.** Tool code, a compromised model client, and the rest of the microVM are untrusted. Node is the policy point. Engines have no NIC.
- **Operator is trusted** to write launch rules (CLI). Those rules still go through the filter.
- **Host root is out of scope.** If this Linux box is owned, they dump RAM. SEV-SNP/TDX is a different product.

## Isolation shape

Launch is jailer-only. The guest has no NIC and no TAP. Virtio uses MMIO (`pci=off`). The VM config has no snapshot restore, balloon, or virtio-mem. Guest traffic leaves only over vsock to Node. Kernel, Firecracker, jailer, and rootfs are SHA-256 checked on every run. Jail dirs are `0700`.

v0.2.1 pins Firecracker and jailer **v1.19.0** and a Firecracker CI guest kernel **Linux 6.18.65**. Firecracker 1.16 left support on 2026-12-03. Guest kernel 6.1 left Firecracker support on 2026-09-02.

## CVE checkup (v0.2.1)

| ID | What it is | This product |
| --- | --- | --- |
| CVE-2026-1386 | Jailer symlink overwrite of host files | Already fixed before the old 1.16.1 pin. Jail dirs stay `0700`. |
| CVE-2026-5747 | virtio-pci queue OOB write | PCI transport only. This tree stays on MMIO and `pci=off`. Do not pass `--enable-pci`. |
| CVE-2026-122192 | Guest read/write of Firecracker memory after a failed discard | Affects 1.16.1 when a VM is restored from a File snapshot with balloon or virtio-mem. This product does not restore snapshots and does not attach those devices. v0.2.1 still leaves 1.16 and pins 1.19.0. |
| CVE-2025-39718 | vsock RX length overflow in the guest kernel | The old guest 6.1.141 was in range. Guest 6.18.65 is past that fix. |
| CVE-2026-23086 | vsock TX credit can grow host sk_buff memory | The old guest 6.1.141 was behind the 6.1.162 fix. Jailer `memory.max` already bounds the VM. Guest 6.18.65 is past 6.18.8. |
| CVE-2026-99999 | IPv4 checksum metadata can corrupt the header | Needs a virtio-net/TAP path into the host IP stack. This guest has no NIC, so the published escape path is not reachable here. Guest 6.18.65 is still past the 6.18.57 fix. |

Host kernel: Firecracker validates 5.10, 6.1, and 6.18. Other host kernels, including 7.0, may run and are outside that validated set. The product cannot pin the operator's host kernel. Keep the host kernel patched.

## What v0.2.1 claims

- No TCP product mode. Launch is jailer-only. Assets are SHA-256 checked on every run.
- The guest image does not contain host Node, policy, LLM, audit, or launcher.
- Hop HMAC stops mid-path alteration on vsock after `session_init`. It does **not** authenticate a pwned guest's `source_engine` claim.
- Audit is hash-chained JSONL on the host. Session keys are not persisted.
- `tool_result` must match an approved `tool_call`.
- `--workspace` is a live host directory Node may read and write after RBAC. The operator CLI creates a default directory and leaves it disabled until `settings set workspace default` or a custom path is set. File-tool paths stay under `/workspace`; Node flags `path_escape` and refuses symlinks. `file_list` lists one directory level and does not follow symlinks. `file_search` returns a capped hit list. `file_delete` removes one file. The guest does not mount the host tree.
- Memory lives on the host. Node injects a capped core block into the model call. Engine 3 never opens the store. The local operator has memory on unless turned off. Channel principals are denied. A guest write cannot change an operator note. Agent notes are labeled as agent notes. The CLI and a later GUI reach memory only through Node.
- CLI/GUI talk to Node on a host AF_UNIX control socket (`0660`, group `corvus`). That protocol is not guest envelopes and not vsock. Sudo is for `./install.sh` (systemd Node, root-owned `$HOME/Corvus-Node` venv). The operator CLI does not run as root. `corvus` on PATH uses group `corvus` automatically (no `newgrp`).
- `corvus vm start` holds one jailed VM until `vm stop` (`session_end`). `corvus start` brings Node up and asks before the guest (Enter skips the VM; `--yes` starts it). `chat` is a live session until `/exit`; that detaches without tearing the VM down. `corvus vm stop` shuts down the guest only (confirmation; Node stays idle). `corvus stop` shuts down the guest then the Node systemd unit (confirmation; sudo for `systemctl stop`). `status` reports Node and VM separately.
- `corvus update` installs a newer GitHub **release wheel** into `$HOME/Corvus-Node` (the installed CLI; GUI extras if they install). It asks to upgrade or keep the current version. If Node is running it then confirms, shuts down the guest and Node, then pip-installs, then refreshes the isolation files when the kernel or VMM pins changed, then starts Node again. If those files cannot be refreshed, update fail-closes and tells the operator to unpack the GitHub install bundle and run `./install.sh`. It refuses when the local tree is unreleased (dirty, ahead of origin, or version newer than GitHub), so internal pre-PR runs do not downgrade from GitHub. It does not `git pull` a checkout. `./install.sh` from a git tree installs that checkout and tries host Qt libraries; missing GUI deps do not abort the CLI/Node install. A version bump merged to `main` publishes a GitHub Release (one version string, one wheel). Later merges at the same version do not replace it. The splash (`corvus gui`) is a local display; it does not talk to Node and does not write launch rules.

## What v0.2.1 does not claim

- Four isolated engine processes inside the guest
- Confidential computing against the host
- A networked GUI (the splash is local Qt only)
- Provider API keys in the guest (keys stay on Node when they land)
- A virtio-fs / bind-mount of the host tree into the guest, or more than one `--workspace` path
- That an unvalidated host kernel is inside Firecracker's tested set

## Reporting

Email **ops@blackrainlabs.com**. Do not file public issues for unreleased isolation bugs.

**Black Rain Labs - Research & Development Division**
