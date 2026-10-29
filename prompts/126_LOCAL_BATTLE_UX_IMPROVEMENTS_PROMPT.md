# Local battle interaction improvements — executed prompt

Authorized 2026-10-29. Delivery deadline: 2026-10-30 08:00 Asia/Shanghai;
from 06:00 only validation and repairs, no additional features.

## Isolation and ownership

Create an independent worktree/branch `codex/local-battle-ux` from delivered
`3da999947eb9c0e8cbf1509ac3ff6722b5c5c7c7`. The existing local-battle-v2 worktree,
its server on 8765, runtime/model package and all real games remain untouched.
New games use the new build on 8766 with independent records; old games remain
on the old version. The user explicitly chose no old-game migration.
Do not alter training, models, core rules, RL observations or action schemas.
Serial low-priority CPU verification only, one compute thread, no GPU or training.

Astra coordinates technical review and acceptance. Sol 6.1 xhigh agents implement
backend and frontend separately. The primary agent integrates, provisions the
separate runtime, verifies, documents and commits. No merge to main or tags.

## Approved interaction scope

1. AI: default two-second interval per completed semantic action, choices
   1/2/3/5 seconds, pause automatic playback and next-complete-action controls.
   Group Mayor/storage micro decisions; no speculative future advancement.
   Keep each player's last confirmed action visible with role/round/result.
   Cancel dispatch on pause, hidden page, refresh or switching existing games.
   Verify in-flight receipts without claiming committed actions were cancelled.
   New-game creation starts automatic playback; restoring existing games starts
   paused. Local playback pause and durable referee pause are distinct.
2. Mayor: show all building/island work positions, stable IDs, capacities,
   number inputs and +/- controls. Preserve current placements; count newly
   received and waiting colonists. Show totals, assigned, remaining and required
   waiting area. Permit repeated local edits and reset-to-board. Restore only
   an identity-matching local draft. Send a single complete allocation request.
3. Trading house: fixed four slots including empties, persistent occupied/free
   counts, names plus colours, a matching view near Trader actions, sale income
   and sell/full/phase-end-clear summaries even when clearing occurs in the
   same transition. Always show the real final board, not an invented live state.

## Backend contract and reliability

Retain /api/v2/human-games on the new server and add
POST /{id}/colonist-allocation. Freeze its contract with the UI before integration.
Accept semantic placements and existing actor/submitter/idempotency cursor.
Compile existing codec micro actions plus confirm on the server and fully
validate a candidate environment before changing the authoritative session.
Persist one ALLOCATION intent/commit and increment decision_seq once; save the
full semantic plan plus deterministic internal trace. Reject partial human Mayor
requests at the old /actions route. AI still uses its original micro interface.

Cover replay, interrupted intent recovery, receipt lookup, history, checkpoints,
fork origin reconstruction, annotation targets and JSON/JSONL export. Use a new
persistent format/execution identity; never weaken identity checks for old saves.
Generate last actions and trading display effects solely from confirmed public
data. No seeds, RNG state, hidden deck, raw state or storage paths enter model input.

## Acceptance and delivery

Test timing/step/pause/cancellation races and refresh summaries; whole Mayor
allocation defaults, edits, new colonists, illegal plans with zero mutation,
duplicate/lost responses, interrupted saves and exact replay; trading 0–4 slots,
Office duplicates, sale income and simultaneous sale/clear. Complete both modes
with isolated F21 in separate TEST data and validate exports/recovery. Verify old
service, source/runtime identities and existing records remain unaffected.
Archive report and startup/API notes; inspect, commit and normally push the
development branch. Model/runtime/game artifacts remain separate local assets.
