# Puerto Rico Optionality / Pass Strategy-Space Audit

## Verdict

**VERDICT: PASS**

The live engine, API, Web action path, replay envelope, and RL mask now preserve
the audited optional strategy space. The audit found and fixed four material
deviations: Settler had no explicit pass, Craftsman production was automatic,
Hospice was automatic, and pass semantics were not represented as a structured
event. Builder already exposed PASS, but now has explicit regression coverage
when an affordable building exists.

Scope is the standard four-player Basic Game optionality/pass contract. This is
not a claim that every unrelated rule area has received a new full audit.

## Audit metadata

- Prompt audited: POST_DEVELOPMENT_OPTIONALITY_AUDIT_FIX_PROMPT.md
- Rule source: Rio Grande Games Puerto Rico Basic Game rules PDF
- Before commit: unavailable; this directory is not a Git repository.
- After commit: unavailable; git status, rev-parse, and log all report no .git.
- Dirty tree: cannot be reported through Git; filesystem changes are present.
- Python: 3.14.2
- Date: 2026-08-24

## Findings and fixes

### P0 / P1 / P2

- P0: none found.
- P1 fixed: Settler now exposes PASS when a plantation/quarry choice exists.
- P1 fixed: Craftsman production is a ProduceGoods / PASS decision; impossible
  production auto-advances, while the chooser's bonus remains optional.
- P1 fixed: Hospice is now a UseHospice / PASS decision after normal
  plantation or quarry placement. The Hacienda extra tile never receives the
  Hospice colonist.
- P1 fixed: explicit passes emit ACTION_PASSED with the DecisionKind and are
  included in semantic action replay.
- P1 fixed: action schema bumped from 1 to 2; stable existing ids remain
  unchanged, with ProduceGoods=122 and UseHospice=123.
- P2 remaining: WHARF_OPTION and WHARF_SHIPMENT are reserved DecisionKind
  values, not emitted by the live engine. The live design combines physical
  shipment and UseWharf alternatives under CHOOSE_SHIPMENT, which matches the
  rule timing and is covered by Captain/Wharf tests.
- P2 remaining: no browser instance was available for a live click-through E2E
  run. TypeScript production build and HTTP API interaction were verified.

## Decision optionality matrix

| DecisionKind | Rule semantics | Optionality | Explicit PASS | Auto-advance | RL mask / result |
|---|---|---|---|---|---|
| CHOOSE_ROLE | Choose an available role | REQUIRED | No | No | role ids 0-6; PASS rejected |
| HACIENDA_OPTION | Take one extra face-down tile | OPTIONAL | Yes | If no draw | PASS + UseHacienda |
| CHOOSE_PLANTATION_OR_QUARRY | Take visible tile or legal quarry | OPTIONAL | Yes | If no tile | PASS + plantation ids |
| HOSPICE_OPTION | Place one colonist on the newly placed tile | OPTIONAL | Yes | If no colonist | PASS + id 123 |
| COLONIST_ALLOCATION | Complete required Mayor allocation | REQUIRED | No | No | allocation id 121 |
| CHOOSE_BUILDING_OR_PASS | Build at most one building | OPTIONAL | Yes | If no building is affordable | PASS id 112 + building ids |
| UNIVERSITY_OPTION | Place a colonist on the just-built building | OPTIONAL | Yes | If no colonist | PASS + UseUniversity |
| CHOOSE_CRAFTSMAN_PRODUCTION | Produce all currently possible goods | OPTIONAL | Yes | If production is impossible | PASS + ProduceGoods id 122 |
| CHOOSE_CRAFTSMAN_BONUS_GOOD | Take one extra produced good | OPTIONAL | Yes | If no bonus is available | PASS + good ids |
| CHOOSE_GOOD_OR_PASS | Sell one good | OPTIONAL | Yes | If no sale exists | PASS + sell ids |
| CHOOSE_SHIPMENT | Load a cargo ship or use Wharf | REQUIRED_IF_POSSIBLE | No | If no shipment | ship/Wharf ids; PASS false |
| WHARF_OPTION | Reserved split-decision domain | OPTIONAL | N/A in live model | N/A | represented in CHOOSE_SHIPMENT |
| WHARF_SHIPMENT | Reserved split-decision domain | REQUIRED_IF_POSSIBLE | N/A in live model | N/A | represented in CHOOSE_SHIPMENT |
| STORAGE_PLAN | Submit constrained Captain storage plan | REQUIRED | No | If all goods can be kept | storage id 120 |

Mayor was intentionally not given a generic PASS. The engine requires a valid
complete allocation and rejects San Juan overflow while an eligible circle is
empty.

## Builder-specific audit

- Engine: PASS is returned alongside every affordable BuildBuilding action.
  PASS advances the Builder cursor and does not change money, building supply,
  or city state.
- API: the HTTP test selects Builder as the human's role, observes PASS beside
  the legal building actions, submits it, and finds ACTION_PASSED in events.
- Web: the action list is driven by the API's legal-actions response; PASS is
  not filtered, and ProduceGoods / UseHospice labels were added.
- RL: PASS has stable id 112 and is true whenever the live Builder decision is
  optional.
- Replay: semantic action log, event log, and state hash are deterministic.

## Trader, Settler, and Captain

- Trader exposes SellGood and PASS together when a sale is legal. PASS leaves
  goods, doubloons, and Trading House unchanged.
- Settler exposes plantation/quarry choices and PASS. PASS does not draw or
  remove a market tile.
- Captain has no PASS while ShipGoods or UseWharf is legal. If no shipment is
  possible, the engine auto-advances instead of creating a forced-pass step.
- Wharf is a legal alternative at the point the Captain must ship. It can be
  chosen instead of a physical cargo ship, is limited to once per Captain
  phase, and does not create a separate premature forced decision.

## Purple buildings

| Building | Optionality result | Coverage |
|---|---|---|
| Hacienda | Use/Pass before normal Settler choice; hidden draw is not forced | option + deck tests |
| Hospice | Use/Pass after normal placement; supply/ship source handled; no Hacienda-extra colonist | use, decline, combination tests |
| University | Use/Pass after a building is built | Builder/University tests |
| Wharf | Physical ship and UseWharf are alternatives in CHOOSE_SHIPMENT; no Captain PASS | Captain golden test |
| Construction Hut / Office / Markets / Warehouses / Factory / Harbor | Passive modifiers or rule-constrained choices; no strategy action is silently auto-selected | rollout and existing rule tests |

## Strategy-automation audit

Core searches found no engine or RL-adapter logic that selects a best/cheapest
building, sale, shipment, or optional ability in place of the player. The
following are intentional and not strategy-space loss:

- Captain's largest-empty-ship rule is a rule constraint, not a policy choice.
- Storage candidate generation enumerates valid macro-actions; it does not pick
  one for the player.
- GameStore random choice and HeuristicBot first-legal choice belong to bot
  policy/orchestration, not the authoritative core.
- Reward max operations are terminal scoring comparisons.

## Action-mask equivalence

- Seeded states checked: 20 complete random games, including every live
  decision family reached by the rollout.
- Comparison: encoded semantic legal-action ids vs all true mask ids.
- Decode round-trip: every true id decoded and re-encoded to the same id.
- False positives: 0.
- False negatives: 0.
- PASS mismatches: 0.
- The dedicated optionality fixture suite also checks Builder, Settler, Trader,
  Captain, Hacienda, Hospice, University, Craftsman, role selection, and Mayor.

## Replay regression

- Explicit Builder PASS replay: PASS.
- Explicit pass event serialization: PASS.
- 1000 seeded random games replayed from the semantic action list: PASS.
- State digest includes event history as well as rule state and event sequence.
- Independent cross-process replay was not run; the current script validates
  deterministic replay within one Python process.

## Random rollout

- Command: python scripts/play_random_games.py --games 1000 --seed 0
- Completed games: 1000
- Decisions: 269687
- Deadlocks: 0
- Invariant failures: 0
- Replay mismatches: 0
- Status: PASS

## Performance

- Command: python scripts/benchmark_env.py --games 1000
- Games/s: 116.33
- Decisions/s: 31374.00
- Mean decisions/game: 269.69
- p50 simulation time/game: 0.008488s
- p95 simulation time/game: 0.010794s
- RSS: unavailable because psutil is not installed.

## Tests and commands

| Command | Result |
|---|---|
| python -m compileall -q src tests | PASS |
| pytest -q | 50 passed |
| ruff check src tests scripts | PASS |
| mypy src | PASS: 27 source files |
| npm.cmd run build (web/) | PASS |
| python scripts/play_random_games.py --games 1000 --seed 0 | PASS |
| python scripts/benchmark_env.py --games 1000 | PASS |
| git status / rev-parse / log | unavailable: no Git repository |

## Modified files in this audit

- Core: src/puerto_rico/core/enums.py, actions.py, decisions.py, events.py,
  model.py, engine.py, replay.py
- RL: src/puerto_rico/rl/action_codec.py
- API: src/puerto_rico/server/app.py
- Web: web/src/App.tsx
- Tests: tests/rules/test_optionality.py, tests/unit/test_action_codec.py,
  tests/unit/test_replay.py, tests/golden/test_captain.py,
  tests/integration/test_rl_interface.py, tests/integration/test_server_api.py
- Docs: docs/action-model.md, docs/rl-interface.md, docs/test-matrix.md,
  docs/decisions.md
- Report: OPTIONALITY_AUDIT_REPORT.md

## RL readiness

**PPO / MAPPO prototype: YES.** The core exposes stable semantic actions, a
fixed 128-id action space, versioned masks, observations, deterministic replay,
and no known optionality mask mismatch in this audit scope.

**Self-play: YES at the environment/interface level.** Random and heuristic
policies can drive the same authoritative core; no trained-policy strength
claim is made.

Before production training, add a browser E2E harness when a browser runtime is
available, run cross-process replay validation, and continue the broader
non-optionality rules audit.

## Source

Official rules source: https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf
