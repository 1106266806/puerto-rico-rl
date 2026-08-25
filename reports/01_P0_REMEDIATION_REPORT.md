# Puerto Rico P0 Remediation Report

## Verdict

**P0 REMEDIATION: PASS**

本报告只确认原验收报告中列出的四个 P0 缺陷已经修复；这不是整个项目的
最终 Acceptance Verdict，也不替代下一次独立全量验收。

## Baseline

- Source report: `reports/VALIDATION_REPORT.md`
- Original verdict: `FINAL VERDICT: FAIL`
- Original RL readiness: `NOT READY`
- Original score: `52 / 100`
- Rules source: [Rio Grande Games Puerto Rico Basic Game Rules](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf)
- Git before: `46f89bbe641625e7e1cba7e83edf2ccf36f5b0ab` (`fix/acceptance-p0`, dirty tree with pre-existing archive changes)
- Git after: `58e289f8e593628f1b74fcea2e7709a56fb124f8` (`fix/acceptance-p0`)
- Fix commit: `58e289f fix: remediate P0 rules and replay leaks`
- Remote: `origin/fix/acceptance-p0` was not pushed in this session; it remains one commit behind.
- Existing user changes preserved: root historical prompt/report deletions, `AGENTS.md` archive-rule edits, and pre-existing `prompts/` / `reports/` files were not staged.

## P0-1 Mayor Privilege

### Original bug

`_compute_mayor_receipts()` treated the Mayor privilege as a second receipt from
the colonist ship. With four ship colonists, the old result was two for the
Mayor, one each for two following players, and none for the fourth player; the
general supply was not reduced.

### Official rule

The Mayor first takes one additional colonist from the general supply, not from
the colonist ship. The ship is then distributed one colonist at a time starting
with the Mayor and continuing clockwise. If the supply is empty, the privilege
is unavailable.

### Root cause

The privilege and normal ship distribution were combined in one counter, with
the Mayor receiving two ship iterations before the remaining players.

### Fix

`core/engine.py` now consumes one colonist from `state.colonist_supply` when
available, then clears and distributes the complete existing ship from the
Mayor's seat. A supply-empty boundary leaves the ship distribution unchanged
and grants no privilege.

### Tests added

- `test_mayor_privilege_comes_from_general_supply`
- `test_mayor_privilege_does_not_reduce_colonist_ship`
- `test_mayor_distribution_starts_with_mayor_after_privilege`
- `test_mayor_colonist_conservation`
- `test_mayor_supply_boundary_skips_privilege_without_taking_from_ship`
- Acceptance probe: `Mayor privilege and ship receipt accounting`

### Result

PASS. The real `ChooseRole(Role.MAYOR)` entry produces supply `74`, ship `0`,
and receipts `{0: 2, 1: 1, 2: 1, 3: 1}` for the standard setup. The acceptance
probe passed.

## P0-2 Settler Market Cleanup

### Original bug

Settler completion advanced directly to the next role selection. Untaken
face-up plantation tiles were neither discarded nor replaced, so four PASS
actions preserved the old market.

### Official rule

At the end of the Settler phase, all untaken face-up plantation tiles go to the
discard stack and `player_count + 1` new face-up tiles are drawn. If the draw
stack is insufficient, the discard stack is shuffled and used; the market may
remain short only after all available tiles are exhausted.

### Root cause

There was no Settler-specific phase-finalization step. In addition, plantation
choices were immediately replaced during the phase, which did not match the
official end-of-phase refill timing.

### Fix

`core/engine.py` now:

1. removes a selected plantation from the visible market without immediate replacement;
2. at Settler phase completion, moves all remaining face-up tiles to discard;
3. refills the market through the existing draw/reshuffle helper to the target
   size of five in a four-player game.

### Tests added

- `test_settler_discards_all_unselected_face_up_tiles_at_phase_end`
- `test_settler_pass_does_not_preserve_market_for_next_round`
- `test_settler_does_not_replace_market_until_phase_end`
- `test_settler_market_cleanup_preserves_tile_conservation`
- `test_settler_reshuffles_discard_when_draw_pile_is_insufficient`
- `test_settler_hacienda_path_still_cleans_market`
- Acceptance probe: `Settler end-of-phase market discard/refill`

### Result

PASS. Tile values and counts are conserved, PASS no longer preserves the old
market, the normal four-player refill produces five tiles, and the short-deck
case reshuffles discard correctly. The acceptance probe passed.

## P0-3 Captain Maximum-load Tie

### Original bug

`_physical_ship_options()` retained only ships with the greatest capacity. It
did not compare the amount that the player could actually load.

### Official rule

For a goods type, the player must choose a ship on which they can load the most
barrels. If several legal empty ships allow the same maximum actual load, each
of those ships remains a legal choice.

### Root cause

The candidate filter compared `ship.capacity` instead of
`min(player_goods_count, ship_remaining_capacity)`.

### Fix

The engine now computes actual loadability for every otherwise legal candidate
and preserves all candidates tied at the maximum. Existing-good ship
restrictions and the no-splitting rule remain unchanged. Since API and RL masks
already derive from core `legal_actions()`, the corrected set flows through the
ActionCodec, HTTP API, and Web action list without a second implementation.

### Tests added/updated

- `test_captain_allows_all_ships_tied_for_max_load`
- `test_captain_does_not_equate_max_load_with_max_ship_capacity`
- `test_captain_requires_unique_max_load_ship`
- `test_captain_partial_ship_max_load_rule`
- `test_captain_ship_choice_engine_mask_equivalence`
- Updated `test_empty_ship_selection_keeps_all_ships_tied_for_maximum_load`
- `test_captain_tied_ship_choices_are_exposed_over_http`
- Acceptance Captain adversarial suite: 10/10 cases passed

### Result

PASS. Covered cases include 2 goods on empty 5/6/7 ships (all three legal), 6
goods where only the 7-space ship can take the maximum in the controlled
5/7 case, 8 goods (only 7-space ship), and a partially filled matching ship.

## P0-4 Public Replay Seed Leak

### Original bug

The normal `/api/games/{game_id}/replay` route returned the complete internal
replay envelope, including `seed`. A player could use that seed and the action
log to reconstruct hidden plantation draw order.

### Official information boundary

Internal/debug replay may retain deterministic reproduction metadata. A normal
player replay must not expose seed, RNG state, hidden deck order, debug state, or
opponent secret VP. This implementation chooses never to expose seed through
the public replay, including after terminal state.

### Root cause

The server had one serialization path and called `Replay.to_dict()` directly;
there was no public/internal replay projection.

### Fix

- Added `Replay.to_public_dict()`, which removes seed and does not add hidden
  deck/RNG fields.
- Normal `/replay` uses the public projection.
- Explicit `/replay?debug=true` retains the internal seed for controlled
  debugging and reproduction.
- Normal snapshots already omit seed/deck/RNG and now have explicit regression
  assertions.
- `state_hash()` now includes the canonical serialized RNG checkpoint so an
  internal random-state mutation changes the digest.
- Replay validation rejects ruleset, engine, action-schema, and
  observation-schema mismatches instead of silently accepting them.

### Tests added

- `test_public_replay_redacts_seed_but_internal_replay_retains_it`
- `test_state_hash_includes_rng_checkpoint`
- `test_normal_view_filters_hidden_deck_and_opponent_vp` now checks seed/RNG
- `test_authoritative_api_create_action_and_replay` checks public and debug
  replay forms
- Acceptance probes: replay tamper/version detection and authoritative API
  information boundary

### Result

PASS. Public API replay has no `seed`, `plantation_deck`, or `rng_state`; debug
replay retains seed; normal view still hides hidden deck, RNG state, and
opponent exact VP. The acceptance API probe passed.

## Adjacent Issues Found

The following directly adjacent replay/rule issues were fixed in the same
logical change:

- Settler immediate market replacement was removed because it contradicted the
  same end-of-phase rule and added unnecessary draws.
- State digest now includes RNG checkpoint state.
- `scripts/validate_replays.py` now requires and validates internal replay
  schema metadata, including `initial_governor`.

The two unrelated P1 findings from the source report remain intentionally out
of scope: RL canonical seat rotation and RL reset schema metadata. The new
independent Acceptance session must re-audit them.

## Hidden-information Audit

| Surface | Result |
|---|---|
| Normal `GET /api/games/{id}` snapshot | PASS: no seed/deck/RNG; opponent exact VP hidden |
| Normal `GET /api/games/{id}/replay` | PASS: public redaction |
| Explicit debug snapshot/replay | PASS: separated and labeled/parameterized |
| Events/legal actions | PASS: derived from public events and core legal actions; no hidden deck/RNG field |
| RL observation | PASS for seed/deck/opponent exact VP boundary; existing canonical-seat P1 remains |
| Web source action list | PASS at build/source level: list is driven by API legal actions |
| Browser E2E | NOT VERIFIED: no browser instance was available (`agent.browsers.list() = []`) |

## Action Mask Equivalence

- Seeded acceptance states: 20 random rollouts plus dedicated Captain tie cases.
- Acceptance legal mask entries decoded and accepted by engine: `14,246`.
- False positives: `0`.
- False negatives: `0`.
- Captain tied-ship mismatch: `0`.
- Dedicated regression mask equivalence: PASS.

## Replay Determinism

### Same process

- `python scripts/play_random_games.py --games 1000 --seed 0`
- `269,513` semantic decisions; terminal/replay checks PASS.
- `state_hash()` remains canonical JSON + SHA-256 and now includes RNG state.

### Cross process

- `python scripts/validate_cross_process_replay.py --games 20 --seed 0`
- `20` games, `5,156` decisions; two independent child processes produced the
  same digest as the generating process for every game.

### Digest

No Python `hash(...)` is used. Cross-process digest is SHA-256 over canonical
JSON, including hidden internal state and the RNG checkpoint. The public replay
does not serialize those hidden fields.

## Regression Results

| Command | Result |
|---|---|
| `python -m pytest -q` | PASS — 69 passed in 1.31s |
| `ruff check src tests scripts` | PASS |
| `ruff check validation` | PASS |
| `mypy src` | PASS — 27 source files |
| `mypy validation` | PASS — 2 source files |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python scripts/play_random_games.py --games 1000 --seed 0` | PASS — 269,513 decisions |
| `python scripts/validate_cross_process_replay.py --games 20 --seed 0` | PASS — 5,156 decisions |
| `npm.cmd run build` in `web/` | PASS — Vite production build |
| `python validation/acceptance_audit.py` | P0 probes PASS; two pre-existing P1 findings remain |

### Benchmark

Representative final run:

- Command: `python scripts/benchmark_env.py --games 1000`
- games/s: `87.41`
- decisions/s: `23,558.60`
- mean decisions/game: `269.51`
- p50: `0.010972s`
- p95: `0.016976s`
- RSS: unavailable because `psutil` is not installed

Repeat runs ranged from `85.50` to `91.27` games/s. The historical baseline
in `VALIDATION_REPORT.md` was approximately `113.29` games/s and `30,553.89`
decisions/s. The correct Settler end-of-phase draw and actual-load Captain
candidate comparison add unavoidable work; the corrected decision count is
nevertheless essentially unchanged from the prior `269.69` mean. The current
benchmark also shows run-to-run CPU variation, and profiling still identifies
pre-existing Builder legality/cost calculation as the dominant hot path. No
HTTP, JSON round-trip, or full-state deepcopy was added to the RL/core path.

## Schema Compatibility

- `action_schema_version`: unchanged at `2`.
- `observation_schema_version`: unchanged at `1`.
- Action id meanings and action space size (`128`): unchanged.
- Internal replay envelope fields: retained; validator now rejects metadata
  mismatches instead of silently replaying under the wrong schema.
- Public replay: intentionally uses an explicit redacted projection and never
  exposes seed; this is documented in `docs/action-model.md`,
  `docs/rl-interface.md`, and ADR-006.

## Modified Files

- Core: `src/puerto_rico/core/engine.py`, `src/puerto_rico/core/replay.py`
- Server: `src/puerto_rico/server/app.py`
- Validation: `scripts/validate_replays.py`,
  `scripts/validate_cross_process_replay.py`
- Tests: `tests/rules/test_p0_remediation.py`,
  `tests/golden/test_captain.py`, `tests/integration/test_server_api.py`,
  `tests/unit/test_replay.py`, `tests/unit/test_visibility.py`
- Docs: `docs/rules-reference.md`, `docs/action-model.md`,
  `docs/rl-interface.md`, `docs/test-matrix.md`, `docs/decisions.md`

## Remaining Risks

- A new independent Acceptance session must verify the entire project and
  separately address the existing RL canonical-seat and reset-metadata P1
  findings.
- Browser E2E was not verified because no in-app Browser instance was
  available; API automation and Vite build were completed.
- RSS benchmark measurement was unavailable without `psutil`.
- The fix commit has not been pushed or merged. `main` and its baseline tag
  were not modified.

## Recommendation

Are the four original P0s fixed?

**YES.**

Should the project now be sent to a NEW independent Acceptance session?

**YES.**
