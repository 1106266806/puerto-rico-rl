# Puerto Rico Acceptance Round 2 Remediation Report

## Verdict

**ROUND 2 REMEDIATION: PASS**

This report confirms the remediation evidence for the two Round 2 P0 findings
and five Round 2 P1 findings. It is not a final Acceptance Verdict. A new,
independent Codex session must run the complete Acceptance Round 3 audit.

## Baseline

- Source Acceptance report: `reports/02_ACCEPTANCE_REPORT_ROUND2.md`
- Latest preceding P0 report: `reports/01_P0_REMEDIATION_REPORT.md`
- Original Acceptance result: `FINAL VERDICT: FAIL`, score `56 / 100`
- Original P0: `P0-001` exact tie; `P0-002` random-Governor replay
- Original P1: canonical seats, observation contract, composite RL actions,
  Vite/API integration, and independent rule evidence
- Branch: `fix/acceptance-p0`
- Before remediation: `12047ba docs: archive acceptance validation report`,
  with pre-existing dirty archive changes
- Remediation commits:
  - `acea2b2 fix: complete Round 2 acceptance remediation`
  - `6bd1850 test: strengthen Round 2 RL contract coverage`
- Prompt used: `prompts/ROUND2_REMEDIATION_PROMPT.md` (already present in the
  archive; no duplicate copy was created)
- Report archive: `reports/03_ROUND2_REMEDIATION_REPORT.md`

## P0-001 Exact Tie

### Original issue

Players with equal final VP and equal `doubloons + goods` were separated by
absolute seat order.

### Fix

`ranking_groups()` now groups equal results without using seat as a semantic
tie-break. `rank_by_player()` exposes competition ranks such as `1, 1, 3, 4`.
The engine, `GameEnded`, terminal state, replay envelope, visibility, RL
environment, and terminal rewards preserve the explicit groups. The flat
`ranking` list remains only as a deterministic compatibility projection.

### Tests and result

`tests/rules/test_ranking.py` covers unequal scores, resource tie-breaking,
exact ties, `GameEnded`, environment ranking, `winner_only`, and
`terminal_rank`. Result: **PASS**.

## P0-002 Random Governor Replay

### Original issue

`new_game(seed=S, governor=None)` consumed RNG to resolve the Governor, while
replay reconstruction used only the resolved seat and therefore consumed a
different random stream.

### Fix

`GameState` and `Replay` retain both `requested_governor` and resolved
`initial_governor`. Replay schema 2 reconstructs with the original request, so
random and explicit Governor creation remain distinguishable. Cross-process
validation now includes both `governor=None` and explicit Governor cases.

### Tests and result

`tests/unit/test_replay.py` covers random same-process replay, explicit replay,
initial market preservation, and request/resolution distinction.
`validation/acceptance_audit.py` and
`scripts/validate_cross_process_replay.py` cover cross-process random and
explicit configurations. Result: **PASS**.

## P1-001 Canonical Seat Rotation

The structured observation orders players as
`[viewer, clockwise next, opposite, clockwise previous]`, adds
`absolute_seat` and `relative_seat`, and exposes relative Governor/current-actor
metadata. Fixed policy tensors use the same order with the viewer at row 0.

Evidence includes all four viewers, structured absolute-seat metadata, and
absolute-seat permutation equivalence in
`tests/integration/test_rl_interface.py`. Result: **PASS**.

## P1-002 Observation Contract

Observation schema is version `2` and exposes the fixed `POLICY_OBSERVATION_SPEC`
NumPy contract: fixed field order, shapes, and dtypes for global features,
players, goods, island, buildings, roles, ships, visible plantations, Trading
House, terminal scores/ranks, action mask, and schema version. Hidden deck/RNG
state and opponent exact VP are not encoded; opponent VP uses a hidden sentinel.

`PuertoRicoEnv` exposes action, observation, and ruleset versions. Both reset
and step metadata include `replay_id`, `action_schema_version`,
`observation_schema_version`, and `ruleset_version`. Result: **PASS**.

## P1-003 Mayor / Storage RL Strategy Space

Action schema is version `3`. Legacy macro ids remain stable for compatibility,
while the environment uses bounded canonical micro-actions for composite
decisions. Mayor allocation sets each target amount in canonical target order
and confirms; Captain storage sets each goods amount in catalog order and
confirms. Intermediate masks are prefix-feasible, have finite bounds, and the
resulting typed semantic action is submitted to and revalidated by the core.

- Mayor bound: at most 25 target assignments plus confirmation.
- Storage bound: five goods assignments plus confirmation.
- Soundness: mask-true actions decode and are accepted by the engine.
- Completeness: tests enumerate multiple valid Mayor allocations and every
  core-valid storage vector exposed by the fixture.
- No unbounded loop or default-plan substitution remains.

Evidence: `tests/integration/test_rl_interface.py`,
`validation/acceptance_audit.py`, and `docs/action-model.md`.
Result: **PASS**.

## P1-004 Web API Integration

`web/vite.config.ts` contains the `/api` proxy to
`http://127.0.0.1:8000`. The `dev` script explicitly loads that config so the
documented `npm.cmd run dev` command is reliable in this environment.

The live smoke used an actual FastAPI process and the standard Vite command:

```text
frontend_status=200
proxy_create_status=200
proxy_get_status=200
proxy_legal_status=200
proxy_action_status=200
```

Vitest infrastructure is present with one React/API-path test, and the
production build passes. Result: **PASS for the Round 2 Web P1**.

## P1-005 Independent Rules Matrix

The remediation adds independent evidence for:

- all 12 small violet buildings in `tests/rules/test_violet_matrix.py`;
- all 5 large violet buildings and their occupied/unoccupied scoring;
- five large-building scoring scenarios;
- three end-condition golden replay fixtures: Mayor shortage, Builder 12th
  city space, and Captain VP exhaustion;
- three ranking scenarios: unequal score, resource tie-break, and exact tie;
- explicit quarry columns for all 23 building kinds.

`docs/rules-reference.md` and `docs/test-matrix.md` map these facts to
implementation and tests. Result: **PASS for the Round 2 evidence P1**.

## Quarry Discount Audit

`BuildingSpec.building_column` is now explicit catalog data; the limit is no
longer inferred from cost or printed VP. Office is column 2 and Factory is
column 3. The catalog-wide mapping is tested in
`tests/unit/test_catalog.py`, and the direct Builder prices are regression
tested in `tests/rules/test_builder.py` with three occupied quarries and the
Builder privilege. The rules reference and catalog comments document the
source of truth. Result: **PASS**.

## Schema Versions

| Schema | Before Round 2 | After Round 2 | Breaking? |
|---|---:|---:|---|
| Action | 2 | 3 | Yes; composite micro domains added, legacy ids retained |
| Observation | 1 | 2 | Yes; fixed NumPy/canonical contract added |
| Replay | implicit / no version field | 2 | Yes; Governor request/resolution and metadata are explicit |

No trained checkpoint migration is required. The version values are checked in
code, environment metadata, replay metadata, validation, and documentation.

## Replay and Information Boundary

- Random Governor same-process: PASS.
- Random and explicit Governor cross-process: PASS; acceptance audit checked
  20 seeds × 2 configurations and the continuation run reported 40
  configurations / 10,618 decisions.
- Explicit Governor replay: PASS.
- Seed/action/schema tamper rejection: PASS.
- Public replay and normal views continue to hide seed, RNG state, hidden deck
  order, and opponent exact secret VP; debug access remains explicit.

## Rule Coverage Matrix

| Evidence | Result |
|---|---|
| 12 small violet buildings | PASS |
| 5 large violet buildings | PASS |
| 5 large-building scoring scenarios | PASS |
| 3 end-condition replays | PASS |
| 3 tie scenarios | PASS |
| Full 23-kind quarry-column mapping | PASS |

## Regression and Validation

| Command / evidence | Result |
|---|---|
| `python -m pytest` | **100 passed** |
| targeted Round 2 tests | **25 passed** before final contract additions; final full suite 100 passed |
| `ruff check src tests scripts validation` | PASS |
| `mypy src validation` | PASS, 29 source files |
| `python -m compileall -q src tests scripts validation` | PASS |
| `python validation/acceptance_audit.py` | **18 PASS, 0 FINDING, 0 FAIL** |
| `python scripts/play_random_games.py --games 1000 --seed 0` | PASS, 269,603 decisions (continuation evidence) |
| `python scripts/validate_cross_process_replay.py --games 20 --seed 0` | PASS, 40 configurations / 10,618 decisions (continuation evidence) |
| `python scripts/benchmark_env.py --games 1000` | 106.07 games/s; 28,597.02 decisions/s |
| `npm.cmd run test -- --reporter=dot` | PASS, 1 file / 1 test |
| `npm.cmd run build` | PASS |
| live Vite-to-FastAPI HTTP smoke | PASS, create/get/legal/action all 200 |

Benchmark RSS was unavailable because `psutil` is not installed. Browser
click-through E2E was not claimed because no browser instance was available.

## Remaining P2/P3

- P2 frontend scope remains: the full tabletop surface, event/replay UI and
  complete in-browser game flow still require a future product pass; Browser
  E2E remains unverified.
- P2 HeuristicBot strength/performance remains weak and is not a Round 2
  blocker.
- P2 benchmark RSS remains unavailable without `psutil`.
- `uv` is unavailable in the current environment; the existing Python/npm
  checks were run with installed dependencies.
- No separate P3 finding was carried forward.
- Pre-existing archive maintenance remains outside the remediation commits:
  modified `AGENTS.md`, root historical Prompt/Report deletions, and older
  untracked files under `prompts/` and `reports/` were preserved and not
  overwritten.

## Recommendation

Are all Round 2 P0 findings fixed? **YES**

Are all Round 2 P1 findings fixed? **YES**

Should a new independent Codex session run Acceptance Round 3? **YES**

Do not start PPO/MAPPO, self-play, merge to `main`, tag a release, or call this
final acceptance based on this remediation report alone.
