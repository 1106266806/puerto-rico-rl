# Local battle: isolated frozen-model inference

The v2 battle server does not load PyTorch or pass a `GameState` into a model.
`ModelRegistry.resolve(model_id, frozen_identity)` returns a provider whose only
inference input is the schema-2 rules-visible observation plus the schema-3 legal
mask. `OPEN_VP` is a separate human-table display setting. Opponent VP remains
`-1` with its hidden flag in F21's observation. Unexpected keys, wrong dtypes,
mask disagreements and exposed opponent VP are rejected before IPC.

## Frozen identities and model changes

A registration binds model ID, original checkpoint SHA, original configuration
SHA, exported model-state SHA, architecture, hidden widths, ruleset, schema versions
and deterministic inference contract. The F21 export is pinned to
`32A4F59E1D1C8A3B4F0D6C0EDD00D13CAA3F350EBB77654B04B5D3900BC19976`.
A package manifest re-signed around a different weights file cannot impersonate
that registration. The preparation receipt outside the package records original
checkpoint/config verification and the state-only export. Training seeds,
optimizer state and original checkpoint/config are not copied into the readable
inference package.

`ModelRegistry.from_file(path)` accepts exactly `{"models": [...]}`. Each entry
requires `model_id`, `checkpoint_sha256`, `config_sha256`, `weights_sha256`,
`hidden_dims` and `package`. Package paths are server-admin configuration, never
HTTP action inputs; relative paths resolve against the registry file. The final
entry for each model ID is the new-game default. Retain earlier entries to restore
old games by their complete identity. Unknown identities fail; there is no random
or newer-model fallback. Only the current observation/action/architecture contract
is supported; a new schema requires an explicit adapter implementation.

## Native Windows boundary

`windows_lpac.py` starts a suspended native LPAC using `CreateProcessW` extended
security attributes. Before resuming it verifies AppContainer membership, the
kernel `WIN://NOALLAPPPKG` marker, the dedicated SID and the exact capability list.
The only capability is `registryRead`, required by this Python/CRT runtime; no
network or broad file capability is granted. This Windows build rejects the newer
TokenInformationClass 46 query, so the kernel security-attribute marker is used.
The process runs detached, below-normal priority, in a one-process kill-on-close
job, restricted to one CPU. Only its three standard-pipe handles are inherited;
child creation is blocked. Read and write IPC share a bounded timeout.

Provisioning grants the dedicated per-package SID read/execute access only to
independently copied runtime/model files. The package's `tmp` directory alone
receives write access and a low-integrity label. Original Python, experiment assets,
system ACLs and firewall policy are not modified. Provisioning refuses symlinks,
junction ancestors and hardlinks, and restricts its targets to dedicated package
directories under this worktree's `runs/battle_inference`.

Admission hashes the complete package, checks its reviewed worker and frozen
weights, then runs a separate LPAC probe. Existing synthetic files outside the
package and under `runs/local_battle_v2` must produce access-denied, weights must
be read-only, and package scratch must be writable. Loopback and Internet socket
attempts must fail with Windows error 10013. Missing files, connection refusal or
timeout do not count as denied-access evidence. Model loading occurs only after
these checks. The inference worker never receives the probe paths.

This is an OS boundary, not a Python audit hook. It protects against access by the
inference process; it does not treat the privileged game server or local account
owner as hostile. The server remains responsible for constructing the observation.
The runtime manifest SHA, preparation receipt and admission evidence are recorded
separately. Replacing runtime/dependencies requires new admission and equivalence
validation; an old receipt must not be reused for changed bytes.

## Synchronous runtime dependency

Python 3.14's `asyncio.windows_events` imports `_overlapped`, which creates a socket
at module import. PyTorch indirectly imports asyncio through debugging/mock
helpers even for a synchronous MLP. The copied runtime therefore replaces only
that module with reviewed `isolated_windows_events.py`: every event-loop
construction raises an explicit error. Ordinary asyncio definitions remain; no
PPO calculation changes. The system/experiment Python is untouched. This trimming
is not claimed as isolation: native LPAC still independently denies network access.

## Provisioning and checks

Prepare independent assets with `scripts/prepare_battle_runtime.py`, then run
`scripts/provision_battle_lpac.py`. Optional `--registry`, `--model-id` and
`--provenance` select a registered package and its external preparation receipt.
No ACL grant is made to ALL APPLICATION PACKAGES. AppContainer profiles persist
for reuse; source assets and saved games are never deleted by these commands.

`scripts/validate_battle_lpac.py` is a small, single-CPU, below-normal-priority
admission check, not training or evaluation. It compares isolated F21 actions with
the original `PPOModelPolicy` using only the exported model-state file, exercises
Mayor micro decisions, and changes hidden RNG/seed/deck state in paired copies.
Its output goes to `runs/battle_inference/lpac-inference-validation.json` and is
not a scientific performance result. Unit tests cover registry freezing, strict
inputs, hidden-state invariance, illegal outputs and a blocked IPC writer.
Runtime packages and receipts are ignored artifacts; a Git commit does not back
up model assets.

References: [Microsoft LPAC launch guidance](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer),
[AppContainer isolation](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation),
[token information classes](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ne-winnt-token_information_class).

## Community Evolver 1.52

The optional native Evolver uses the complete Python port of the original VBA
release and draws from the original 2,000 DNA entries for each seat. Each match
freezes the asset bundle and execution sources. The seat-policy random stream
is derived from a separately generated root game UUID, independent of the game
seed. Child branches inherit it. After a restart or fork, the server replays
filtered observations to reconstruct policy state and verifies the actions
against the journal before allowing a new decision.

A separate read-only Windows LPAC package runs the native strategy. The server
projects each decision to permitted public board fields, public VP events,
decision context and legal action IDs. The worker never receives the engine
seed, future plantations, raw save records or file paths. A separate probe
process must prove read denial outside the package, write denial for assets and
network denial before the service enables the option. Only the probe sees the
synthetic paths. The F21 model package and frozen source identity stay separate.
