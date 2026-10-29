# Local battle v2: H2 reliability and H3 desktop

> Historical first-release specification for the separate original worktree on
> port 8765. This branch's updated launcher defaults to 8766 and new games;
> follow [local-battle-ux.md](local-battle-ux.md) here. Do not apply this branch's
> source or build output to the running original service.

This local, four-player table supports `H1_A3` (one human, three AI) and
`H3_A1` (three humans, one AI). Players score individually. Use one computer;
there are no accounts, LAN multiplayer or cloud services. `/battle` and
`/human-v2` open the new desktop. `/human` retains the original v1 behavior.

## Start the verified local build

From this development worktree, use:

```powershell
python -B scripts/serve_local_battle.py
```

Open `http://127.0.0.1:8765/battle`. The server binds loopback only and uses one
worker. Stop it with Ctrl+C; its restricted policy job is closed as well.
If port 8765 is occupied, use `--port 8766`; do not stop an unrelated process.
The already-built `web/dist` and provisioned inference package must be present.
The source-only setup steps for a new checkout are:

```powershell
cd web
npm ci
npm run build
cd ..
$env:PYTHONPATH = 'src'
python -B scripts/prepare_battle_runtime.py --package runs/battle_inference/package --checkpoint '<verified F21 checkpoint path>' --config '<verified original config path>'
python -B scripts/provision_battle_lpac.py
python -B scripts/validate_battle_lpac.py
python -B scripts/serve_local_battle.py
```

Runtime preparation copies installed CPU dependencies; it does not install or
upgrade the training Python. Dependencies include Python, NumPy, PyTorch CPU,
FastAPI and Uvicorn. Preparation refuses an existing package or provenance file.
Retain the package outside temporary cleanup; after relocating it, provision a
new matching registration/profile and rerun isolation admission.
`--registry <path>` selects a server-owned model registry; see
[model-isolation.md](model-isolation.md) for its exact format and version rules.
`--test-records` is for UI verification only: it writes to the separate
`runs/local_battle_ui_validation` directory and labels all games TEST.

## Isolation from experiments

Develop, install dependencies and run the table from its own worktree, not a
running experiment checkout. New records live under `runs/local_battle_v2/`;
the isolated model package is under `runs/battle_inference/package/`. Neither
is tracked by Git. Never point either directory at an experiment output path.
Do not change the experiment branch, code, runtime, configs, weights or process.

Hardware is shared when both run on one PC. Tests run serially, inference uses
one CPU thread and a below-normal-priority restricted process, and no GPU or
training job is started. Stop platform verification if it contends with training.
This is not a claim of physically independent computing resources.

## Information and model contract

`OPEN_VP` is a local display choice: everyone sees chip VP, money, goods and
all revealed board contents. Building base VP is displayed separately; final
scores are confirmed at game end. There is no seat-handoff curtain. This choice
does not modify the core rules or the original F21 policy observation schema.

The default is frozen F21 r0A, source checkpoint SHA256
`580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`, source config SHA256
`A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437`.
Source config bytes matter: Windows checkout line-ending conversion can change
its hash. Do not weaken the identity check; use the verified original bytes.

Each new game freezes its registered model identity (weights/config origin,
architecture, observation/action schema, deterministic inference contract).
Changing the registry default does not migrate existing games. Model or identity
failure stops inference instead of falling back to another policy.

The inference packet is a fixed allowlist of numeric policy observations and
legal actions. It contains no game seed, RNG state, hidden plantation sequence,
state object, debug data, internal fingerprint or storage paths. The independent
inference runtime is granted only its dedicated package, never the repository,
game saves or experiment files; it has no network capabilities. Runtime admission
checks the native restricted token and real denied file/network operations.
Failure is closed: an ordinary subprocess is not an acceptable fallback.

`scripts/prepare_battle_runtime.py` copies an independent Python/CPU dependency
package and derives model-only tensors from the hash-verified F21 source. It
does not train, install into the source Python, modify original assets or grant
permissions. The separate package sealing/LPAC setup step is mandatory before
production inference. See the execution report for the actually tested setup.

## H2: state, receipts and recovery

- The authoritative server owns actor, branch, revision and decision sequence.
  Reads never dispatch AI. `/advance` computes at most one policy decision.
- The browser stores and reads back a pending request before transmission. A
  retry uses the same identifier and body. Missing receipts are uncertainty,
  not permission to discard the request. A committed receipt or durable final
  rejection resolves it. Stale page responses cannot roll back the UI cursor.
- Each branch has a stable server lock, durable intent/commit chain and frozen
  manifest. Pause/continue change its revision. AI computes outside the branch
  lock; pause invalidates the old revision before that result can commit.
- Saving failures block further mutation. Recovery validates the chain and
  replays saved actions; it never asks the model to choose historical actions.
  A final intent without its commit is reconstructed exactly once.
- Old v1 manifests are not rewritten. V2 uses a different protocol, API and
  storage directory, including explicit corrected-branch reconstruction.

## H3: local desktop and referee flow

Choose mode, names, human seats and model when creating a game. The table shows
public resources, seven roles, plantation market, ships, building supply, all
four boards and a highlighted current actor. Only legal actions are offered.
Mayor allocation and storage use bounded micro-decisions with remaining amounts
and a final confirmation. Same-computer entry records action seat and declared
submitter separately; it does not authenticate who physically clicked.

The three-human mode exposes referee correction:

1. Request pause and wait for the server's confirmation.
2. Select a historical checkpoint; partial allocation/storage rewinds to the
   start of that complete decision.
3. Either rewind without edits, or edit the public board at a role-selection
   checkpoint. Other phase checkpoints deliberately permit rewind only, since
   cached production/distribution context cannot safely be guessed.
4. Preview changes and validation, supply a reason, then create a child branch.
5. Inspect the new paused branch and explicitly continue.

Editable fields are player money, physical/overflow VP, goods, revealed island
tiles, buildings, colonist placement, public supplies, trading house and cargo
ships. Resource pieces must balance, buildings must be unique per player and
ship capacities/commodity restrictions must hold. Only already-public plantation
tiles can be redistributed. Changes cannot synthesize or erase end triggers;
rewind to the causal action instead. RNG/deck/seed/phase internals are never editable.

The original history is preserved. A corrected branch records parent identity,
checkpoint, original evidence, reason and edits. Reconstruction replays the
parent prefix, applies the validated correction transaction, then replays child
actions. An ordinary seed/action-only replay is insufficient for corrected games.
Corrected descendants remain marked as such: neither human memory of later
plantations nor its effect on a resumed game can be undone.

## Records and API

The base is `/api/v2/human-games`; model choices come from `/api/v2/models`.
Create specifies mode, four names, human seats and registered model ID. Mutations
carry a unique request ID plus branch ID, revision and decision sequence.

| Operation | Method and suffix |
| --- | --- |
| Create / read | `POST` base / `GET /{id}` |
| Human action / one AI decision | `POST /{id}/actions`, `POST /{id}/advance` |
| Receipt | `GET /{id}/requests/{request_id}` |
| Pause / continue | `POST /{id}/pause`, `POST /{id}/resume` |
| History / editable checkpoint | `GET /{id}/history`, `GET /{id}/correction-board` |
| Preview / corrected branch | `POST /{id}/corrections/preview`, `POST /{id}/fork` |
| Annotation | `POST /{id}/annotations` |
| Public export | `GET /{id}/replay` |
| JSONL export | `GET /{id}/replay.jsonl` |
| Incremental public events | `GET /{id}/events?after_seq=-1&limit=500` |

Durable records retain actor, declared submitter, model identity, policy-visible
observation, legal actions, chosen action, semantic action, public events and
terminal scores. Test origin and corrections are explicit data-quality labels.
No record is automatically consumed for training or admitted to official evals.

Public exports never contain seeds, including terminal corrected branches:
another branch from the same seed might still be active. Exact reconstruction
material remains in the server-owned session directory, outside AI access.
Back up that directory and the model package separately; a Git commit does not
back up ignored model weights, runtime binaries or game records.

## Validation gates

Acceptance covers both modes and every seat, complete games with test policies,
F21 isolated inference, request duplication/lost responses, reload/restart,
save-failure recovery, stale responses, pause during inference, correction and
branch reconstruction, model identity mismatch, export continuity and v1 regressions.
Paired states with identical public information but different hidden seed/RNG/deck
must have identical policy packets, masks and deterministic F21 choices.
The execution report distinguishes unit tests, real OS isolation probes and
actual gameplay checks; one does not substitute for the others.
