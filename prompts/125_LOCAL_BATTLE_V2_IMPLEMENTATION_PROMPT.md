# Local battle platform V1 implementation

Authorized 2026-10-29; target delivery 2026-10-30 08:00 Asia/Shanghai.
This is the implementation task following the user's approved plan in this chat.
Number 124 is reserved by the pre-existing, untracked F21 continuation prompt in
the original experiment checkout; do not overwrite or stage that user's work.

## Deliverables

- Local four-player, individually scored 1 human + 3 AI and 3 humans + 1 AI modes.
  Choose human/AI seats and names. Same-computer entry and referee recording.
- Default frozen F21 r0A; configurable, immutable per-game model identities.
- H2: durable idempotent actions/receipts, stale cursor rejection, read/advance
  separation, one AI decision per request, durable pause and crash recovery.
- H3: compact public desktop, all four boards, current actor, resource/role/ship
  display, bounded allocation/storage controls and useful failure states.
- User explicitly chooses public VP without handoff curtains. Do not change
  F21's original observation schema or the engine's historical rules.
- Three-human referee mode: pause, rewind, validated public-board corrections,
  immutable child branch, reasons, actor/submitter attribution and deterministic
  reconstruction. Preserve the original and mark corrected descendants as
  excluded from training/evaluation by default.
- Versioned /api/v2/human-games interfaces and local JSON/JSONL event exports;
  preserve v1 behavior/storage. Do not automatically consume data for training.
- Strict AI boundary: no game seed, RNG, hidden/future plantation order, raw
  game state, recovery archive, filesystem or network backdoor. Verify real OS
  restrictions, not merely a same-user subprocess. Test equivalent visible
  states with different hidden states. Fail closed when isolation fails.

## Implementation safety

- Use independent worktree and codex/local-battle-v2. Never modify or switch
  the original experiment checkout, running jobs, weights, configurations,
  dependencies or untracked F21 continuation work.
- Shared hardware is not absolute isolation. Use serial, low-priority CPU
  checks and one inference thread, no GPU, training or batch evaluation.
  Training takes priority; pause platform checks on contention.
- Astra handles isolation/security and critical review; Sol 6.1 xhigh handles
  backend and frontend in separate ownership areas; main agent integrates.
- Reserve the final two hours for validation. Do not mislabel incomplete
  acceptance as complete or relax information/security requirements.
- No merge to main, release tag, force-push or history rewrite. Review changes,
  run relevant checks, commit the development branch and back it up normally.
- Archive execution report, startup instructions, specifications, test results
  and remaining limits. Model/runtime artifacts remain ignored local assets.

## Correction implementation boundary

The engine caches phase-specific allocations and production. V1 therefore
allows pure rewind at complete decision boundaries, and nonempty board edits
at role-selection checkpoints. Edits must conserve physical pieces, never
alter hidden plantation inventory, and cannot synthesize/erase end triggers.
Show this limitation in the UI and report; do not silently reinterpret phases.
