# Puerto Rico AI Acceptance Report — Round 3

## Acceptance conclusion

**FINAL VERDICT:** CONDITIONAL PASS

**RL READINESS:** READY AFTER MINOR FIXES

**Score:** 89 / 100

The headless Basic Game core, replay contract, information boundary, fixed RL
action/observation contracts, and 4-player rule evidence passed this independent
Round 3 audit. The result is conditional because the Web client is still a
minimal action surface rather than the complete tabletop product specified by
the project, browser click-through evidence was unavailable in this execution
environment, and the HeuristicBot 1,000-game population run did not complete
within the allotted time.

No P0 or P1 correctness/security/RL contract defect was found. The remaining
items are P2/P3 product and validation-environment gaps; they should be fixed
before calling the whole product formally accepted or claiming a strong human
playability result.

---

## Acceptance subject

- Prompt used: `prompts/ACCEPTANCE_VALIDATION_PROMPT.md` (existing archived
  Prompt; reused without creating a duplicate).
- Branch: `fix/acceptance-p0`
- Commit: `f4bd8c7cca7c8d86cc9adff3fad289c1eb4a4ff5`
- Commit subject: `docs: archive Round 2 remediation report`
- Remote: `origin/fix/acceptance-p0` → `https://github.com/1106266806/puerto-rico-rl.git`
- Date: 2026-08-25 (Asia/Shanghai)
- OS: Windows (`win32`)
- Python: 3.14.2
- Node: v24.12.0
- npm: 11.6.2
- `uv`: unavailable in the environment
- Backend: FastAPI/Uvicorn on `127.0.0.1:8000`
- Frontend: Vite/React on `127.0.0.1:5173`

The worktree was already dirty before Round 3. Existing user/archive changes
were preserved: `AGENTS.md` was modified, historical root Prompt/Report files
were deleted, and their archived copies were untracked under `prompts/` and
`reports/`. Round 3 added only the independent validation script
`validation/round3_adversarial.py` and this report.

---

## Product capability summary

### Verified

- Standard 4-player setup and Governor-relative starting plantations.
- 49-building catalog: 20 production, 24 small violet, 5 large violet.
- All seven role cards, including the Prospector privilege path.
- Existing Captain, Mayor, Builder, scoring, optionality, and replay tests.
- 1,000 complete RandomBot games with invariant checks and same-process replay.
- 100 cross-process replay seeds, each with random and explicit Governor
  configurations: 200 configurations and 53,178 decisions.
- Cross-process fixed action mapping and SHA-256 state digest.
- Fixed action schema v3 and observation schema v2.
- Bounded Mayor and Captain storage micro-action spaces.
- Normal server/API/proxy views hide opponent exact VP, hidden deck, and RNG
  information; explicit debug views are labeled.
- Core dependency boundary and headless execution.

### Partially verified

- The React page can create a game, fetch legal actions, submit semantic API
  actions, restart with a seed, and toggle a debug request. It does not expose
  the full tabletop state, event/replay controls, or terminal ranking UI
  required by the product specification.
- Frontend unit coverage contains one API-driven render test. Production build
  passes, but no browser instance was available for click-through, Network, or
  React-state inspection.
- HeuristicBot is deterministic and mask-driven, but the 1,000-game population
  benchmark is too slow in this environment to complete within 300 seconds.

### Not verified

- Browser full-game click-through with Human + 3 RandomBot.
- Browser inspection of actual Network/WebSocket payloads and React state.
- Browser export/load replay and visual final ranking.
- 1,000-game HeuristicBot-vs-RandomBot statistics.
- RSS metric from `benchmark_env.py` because `psutil` is not installed.
- Reproduction through `uv`, because `uv` is not installed.

---

## P0 findings

### None found

The independent checks did not reproduce a core rules failure, forced-Captain
shipping failure, final-ranking tie break failure, cross-process replay failure,
hidden-information leak in the tested server/RL surfaces, or unstable RL action
mapping.

---

## P1 findings

### None found

The fixed action mask, bounded composite decisions, schema metadata, headless
path, and normal information boundary passed the independent probes below.

---

## P2 findings

### P2-001 — Web tabletop surface is incomplete

- Evidence: `web/src/App.tsx:6-37,147-189`.
- The UI renders role cards, a plantation placeholder, a subset of resources,
  legal-action buttons, and player summary counts. The client type does not
  include `quarry_supply`, `trading_house`, or `cargo_ships`; it does not render
  each island/building/colonist layout, the event log, replay export/load, or
  terminal ranking details.
- The API/server path is authoritative and passed HTTP smoke; this is a product
  completeness gap, not evidence of a second rules engine.

### P2-002 — HeuristicBot population evidence is too slow

- Evidence: `validation/bot_baseline.py`.
- `python validation/bot_baseline.py 1` passed in about 2 seconds.
- `python validation/bot_baseline.py 10` passed in 21.8 seconds with average
  heuristic score 6.9 and rank distribution `{"3": 1, "4": 9}`.
- The 100-game run timed out at 124 seconds; the 1,000-game run timed out at
  304 seconds. No result was fabricated, and the exact test processes were
  stopped after their output pipes were lost.

### P2-003 — Browser-based evidence is unavailable

- The browser skill bootstrap completed, but browser discovery returned
  `[]` (`agent.browsers.list()`), and selection returned `No browser is
  available`.
- Therefore the report does not claim browser E2E, screenshots, Network
  inspection, or React-state inspection. Live HTTP evidence is reported
  separately below.

### P2-004 — Optional slow validation and RSS remain incomplete

- `python scripts/play_random_games.py --games 10000 --seed 0` exceeded the
  300-second execution limit. The required 1,000-game run passed.
- `benchmark_env.py` reports RSS as unavailable without `psutil`.

---

## P3 findings

### P3-001 — Validation environment tooling

`uv` and `psutil` are absent. This affects reproduction and observability, not
the core engine result. The report records the absence rather than treating it
as a pass.

---

## Rule coverage matrix

| Area | Implementation evidence | Existing tests | Independent Round 3 evidence | Result |
|---|---|---|---|---|
| 4-player setup | `core/engine.py`, `core/catalog.py` | `tests/unit/test_setup.py` | `round3_adversarial.py --probe catalog` | PASS |
| Settler | `core/engine.py` | `test_optionality.py`, `test_p0_remediation.py` | `acceptance_audit.py`, 1,000-game rollout | PASS |
| Mayor | `core/engine.py` | `test_mayor.py`, `test_p0_remediation.py` | bounded micro plans; audit Mayor privilege | PASS |
| Builder | `core/engine.py`, catalog columns | `tests/rules/test_builder.py` | 8,709 cloned legal actions; audit catalog/discounts | PASS |
| Craftsman | `core/engine.py` | optionality and rollout tests | 1,000-game invariant rollout; mask audit | PASS |
| Trader | `core/engine.py` | optionality and violet matrix tests | 1,000-game invariant rollout; mask audit | PASS |
| Captain | `core/engine.py` | `tests/golden/test_captain.py`, P0 tests | 10 Captain adversarial cases; macro false-action rejection | PASS |
| Prospector | `core/engine.py` | role selection/rollout coverage | direct +1 doubloon and phase-advance probe | PASS |
| 12 small violet buildings | `core/catalog.py`, engine branches | `tests/rules/test_violet_matrix.py` | catalog count and existing matrix | PASS, matrix-based |
| 5 large violet buildings | `core/scoring.py` | scoring/violet matrix tests | audit occupied/unoccupied scenarios | PASS, matrix-based |
| End game | end-condition flags and scoring | `test_end_condition_replays.py` | 3 terminal rollouts reject post-game actions | PASS |
| Tie-break | `core/scoring.py` | `tests/rules/test_ranking.py` | exact four-way joint-tie probe | PASS |
| Hidden information | `core/visibility.py`, RL observation | visibility/RL tests | direct HTTP and NumPy sentinel probe | PASS for tested surfaces |
| Replay | `core/replay.py` | replay tests and validator | 100 cross-process seeds/configurations | PASS |
| RL action mask | `rl/action_codec.py`, env | RL interface tests | 111,974 decodable false macro actions rejected | PASS |
| RL observation | `rl/observation.py` | fixed-shape/canonical tests | four-viewer fixed dtype/shape/sentinel probe | PASS |
| Web E2E | server + React client | one Vitest render test | live HTTP only; no browser available | PARTIAL / UNVERIFIED |

---

## Static rules data audit

`validation/acceptance_audit.py` independently verified:

- 49 total buildings.
- 20 production buildings.
- 24 small violet buildings.
- 5 large violet buildings.
- Production costs, VP, quantity, colonist slots, and production capacity.
- Goods supply total and four-player setup anchors.
- Explicit quarry columns for all 23 building kinds through the existing catalog
  test and Round 2 evidence.

The source-of-truth documentation is `docs/rules-reference.md`; the report
does not copy the protected rulebook text.

---

## Captain special audit

The existing independent audit reported **10/10 Captain adversarial cases**:

1. Shipping is forced when a physical shipment exists.
2. All tied empty ships remain legal for a small load.
3. A larger actual load excludes ships that cannot maximize it.
4. A good already on a physical ship can reuse that ship only.
5. The same good cannot occupy two physical ships.
6. Wharf remains available when physical ships are blocked.
7. Harbor scores per shipment action.
8. Wharf can be used only once per Captain phase.
9. A full physical ship clears at phase storage.
10. A partial physical ship persists.

The Round 3 macro probe additionally checked the engine rejection boundary for
111,974 decodable false macro actions. The existing Captain golden tests cover
warehouse storage, forced shipping, tied ships, and Wharf behavior.

---

## Mayor special audit

- Existing tests cover privilege ordering, supply boundary, ship distribution,
  conservation, market refill, and no-illegal-San-Juan allocation.
- `round3_adversarial.py --probe mayor` represented two different valid
  allocations using the same final typed core action contract.
- The Mayor micro state has a finite maximum of five steps in the independent
  fixture and is bounded by the schema at 25 target slots.
- No pass/loop path was exposed for Mayor allocation.

---

## End game and scoring audit

- Existing integration golden replays cover Mayor colonist shortage, Builder
  twelfth city space, and Captain VP supply exhaustion.
- `tests/rules/test_violet_matrix.py` covers occupied/unoccupied behavior and
  all five large-building scoring branches.
- `validation/acceptance_audit.py` passed large-building scoring scenarios.
- Round 3 terminal probes completed three random terminal games, rejected a
  normal action after terminal state, and confirmed the state hash did not
  change after rejection.
- Round 3 exact-tie probe returned one joint group for four equal players and
  competition rank 1 for all four; no seat tie-break was introduced.

---

## Hidden-information audit

### Human/API surface

The corrected live HTTP matrix used real JSON responses, not only DOM text:

- Backend health/create/get/decision/legal-actions/events/replay: 200.
- Normal viewer 0 and viewer 1 views: 200.
- Each viewer saw its own VP and received `null` for opponent exact VP.
- Normal responses contained no `plantation_deck` and no RNG text.
- Debug view: 200, label `DEBUG / OMNISCIENT`, deck present.
- Public replay: 200, seed/deck/RNG absent.
- Debug replay: 200, seed present.
- Unknown game: 404.
- Malformed action: 400.
- Accepted first role action: 200.
- Replayed stale role action: 400.

### Frontend proxy

The live Vite proxy returned 200 for create/get. The proxied create response
contained no deck/RNG and kept opponent VP `null` with `secret_vp_hidden=true`.

### RL observation

The independent NumPy probe set opponent VP values to distinct sentinel values
and verified that each viewer's policy observation contained only its own exact
VP; opponent rows used `-1` plus the hidden flag. Fixed shapes and dtypes matched
`POLICY_OBSERVATION_SPEC` for all four viewers.

### Bot interface

`bots/base.py`, `random_bot.py`, and `heuristic_bot.py` receive observation,
decision, and legal mask only. They do not receive `GameState` or hidden fields.

**Conclusion:** `NO LEAK FOUND` in tested server, proxy, structured-observation,
fixed-observation, and bot interfaces. Frontend browser payload inspection is
unverified because no browser was available.

---

## RL interface audit

### Action space

- Fixed action space: `ActionCodec.action_space_size = 3393`.
- Action schema: 3.
- Old macro IDs remain stable; composite IDs are separate bounded domains.
- Cross-process action mapping probe: PASS.
- No mapping uses a dynamic `legal_actions()` list index as a long-term ID.

### Legal mask

- Existing audit decoded and accepted 14,246 true mask entries across seeded
  states.
- Round 3 independently enumerated all decodable false macro IDs in six random
  games: 111,974 were rejected by the engine.
- Existing RL tests and the Round 3 cloned-action probe confirmed true semantic
  actions execute.

### Composite actions

- Mayor: two distinct valid plans, finite 5-step fixture, schema bound 25 target
  slots.
- Captain storage: all three core-valid vectors in the fixture, finite 6-step
  fixture, five goods in canonical order.
- Confirmation emits the complete typed semantic action and core validation is
  still authoritative.

### Observation

- Observation schema: 2.
- Fixed NumPy shape/dtype contract: PASS.
- Viewer-relative canonical seat order and rotation equivalence: existing tests
  PASS.
- Reset/step metadata includes action schema, observation schema, ruleset, and
  replay ID: existing tests and acceptance audit PASS.

### Rewards

`core` has no reward shaping. Existing ranking tests cover `winner_only` and
`terminal_rank`; reward wrappers consume explicit joint ranking groups.

---

## Determinism / replay

- Same-process random rollout/replay: PASS for 1,000 games.
- Cross-process replay: PASS for 100 seeds × random/explicit Governor, 200
  configurations, 53,178 decisions.
- Cross-process action mapping: PASS.
- Digest method: canonical JSON plus SHA-256, including RNG checkpoint.
- Replay tamper tests: seed change, action deletion, action replacement, and
  schema-version change all rejected by `scripts/validate_replays.py`.
- Public replay redaction: seed is omitted; internal/debug replay retains seed.

---

## Random rollout / fuzz

- Required command: `python scripts/play_random_games.py --games 1000 --seed 0`
- Result: PASS; 1,000 completed games, 269,603 decisions, no deadlock or
  invariant failure.
- Same script verifies per-transition state invariants and deterministic
  replay.
- Optional 10,000-game run: timed out at 300 seconds; no failure output was
  produced and no result is claimed.
- Independent cloned legal-action probe: 8 random games, 8,709 semantic legal
  actions, all executable on cloned states.

---

## Bot baseline

### RandomBot

The required 1,000 RandomBot rollout passed. RandomBot chooses only true mask
entries and raises on an empty mask; no omniscient state is passed.

### HeuristicBot vs RandomBot

The 10-game baseline passed but was slow and weak (`average score=6.9`, no
first-place result in the sample). The 100- and 1,000-game commands timed out,
so no population win rate is reported. This is a P2 baseline/performance gap,
not a rules acceptance failure.

---

## Web E2E

### Live HTTP evidence

- FastAPI `/health`: 200.
- Backend `POST /api/games`: 200.
- Backend get/decision/legal-actions/events/replay: 200.
- Backend malformed/stale/unknown requests: 400/400/404 as expected.
- Vite `GET /`: 200.
- Vite proxy `POST /api/games` and subsequent `GET`: 200.
- Vite proxy normal response retained hidden opponent VP and did not contain
  deck/RNG.
- Frontend build: PASS.

### Browser evidence

Not obtained. Browser runtime reported no available browser and the browser
list was empty. Consequently the following remain unverified: click-through
role selection, all seven roles in a browser, full game completion in the UI,
visual final ranking, replay export/load, debug spectator label, and browser
Network payloads.

### Source-level product gap

The current `App.tsx` is a useful API-driven shell, but it is not yet the full
tabletop surface described in `docs/product-spec.md` and `AGENTS.md`. This is
why Web receives partial credit rather than a PASS claim.

---

## Performance

Command: `python scripts/benchmark_env.py --games 1000`

- CPU: AMD Ryzen 9 8945HX with Radeon Graphics
- games/s: 90.48
- decisions/s: 24,392.68
- mean decisions/game: 269.60
- p50 simulation time/game: 0.010283s
- p95 simulation time/game: 0.016534s
- RSS: unavailable (`psutil` not installed)
- RL path: direct headless core, no HTTP or JSON round trip

**Single-machine RL prototype suitability:** BORDERLINE

The raw headless engine is fast enough for a prototype, and the RL contract is
stable. The slow observation-driven HeuristicBot population run and missing RSS
measurement should be addressed before serious throughput comparisons.

---

## Engineering quality

- Formatter/linter: `ruff check src tests scripts validation` — PASS.
- Typecheck: `mypy src validation` — PASS, 30 source files.
- Compile: `python -m compileall -q src scripts tests validation` — PASS.
- Backend tests: `python -m pytest` — PASS, 100 tests.
- Frontend tests: `npm.cmd test -- --run` — PASS, 1 file / 1 test.
- Frontend build: `npm.cmd run build` — PASS.
- Core boundary: no FastAPI/React/PyTorch/PettingZoo/Gymnasium/HTTP imports in
  `src/puerto_rico/core`.
- Independent validation: `validation/round3_adversarial.py` — all selected
  probes PASS; final macro probe checked 111,974 false actions.
- No product implementation was changed during acceptance; the added script is
  validation-only.

---

## Actual commands and results

```text
git rev-parse HEAD                                      PASS f4bd8c7...
git branch --show-current                               PASS fix/acceptance-p0
git remote -v                                           PASS origin configured
python -m pytest                                        PASS 100 passed
python validation/acceptance_audit.py                   PASS 18 PASS / 0 FINDING / 0 FAIL
python validation/round3_adversarial.py --probe catalog PASS
python validation/round3_adversarial.py --probe legal   PASS 8,709 cloned actions
python validation/round3_adversarial.py --probe mayor   PASS bounded 5-step fixture
python validation/round3_adversarial.py --probe prospector PASS +1 doubloon/advance
python validation/round3_adversarial.py --probe storage PASS 3 valid vectors / 6 steps
python validation/round3_adversarial.py --probe terminal PASS 3 terminal rollouts/tie
python validation/round3_adversarial.py --probe information PASS 4-viewer sentinel audit
python validation/round3_adversarial.py --probe macro  PASS 111,974 false actions rejected
ruff check src tests scripts validation                   PASS
mypy src validation                                      PASS 30 source files
python -m compileall -q src scripts tests validation     PASS
python scripts/play_random_games.py --games 1000 --seed 0 PASS 269,603 decisions
python scripts/validate_cross_process_replay.py --games 20 --seed 0 PASS
python scripts/validate_cross_process_replay.py --games 100 --seed 0 PASS 200 configurations
python scripts/benchmark_env.py --games 1000          PASS, RSS unavailable
python validation/bot_baseline.py 1                   PASS
python validation/bot_baseline.py 10                  PASS
python validation/bot_baseline.py 100                 TIMEOUT at 124s
python validation/bot_baseline.py 1000                TIMEOUT at 304s
npm.cmd test -- --run (cwd=web)                       PASS 1 test
npm.cmd run build (cwd=web)                            PASS
live FastAPI/Vite HTTP matrix                             PASS statuses/redaction above
browser bootstrap / agent.browsers.list()              UNAVAILABLE / []
python scripts/play_random_games.py --games 10000      TIMEOUT at 304s
```

---

## Score details

| Category | Score | Max | Evidence |
|---|---:|---:|---|
| Rules correctness | 27 | 30 | 100 tests, 18-probe audit, 8,709 cloned semantic actions, Captain/Mayor/terminal probes |
| Rules coverage completeness | 13 | 15 | 49 catalog, all roles, violet matrix, three end replays; not every product interaction has a new independent golden |
| Hidden information / fairness | 9 | 10 | HTTP/proxy/RL redaction PASS; browser Network inspection unavailable |
| Determinism / replay | 10 | 10 | 1,000 same-process games; 100 cross-process seeds × 2 configurations; tamper rejection |
| RL action / mask | 10 | 10 | fixed v3 domain, cross-process mapping, bounded micro actions, 111,974 false-action rejection |
| RL observation | 10 | 10 | fixed v2 NumPy contract, canonical seats, sentinel hidden VP, metadata |
| Architecture boundary | 5 | 5 | core dependency scan and direct headless path |
| Web playability | 2 | 5 | live API/proxy/build PASS; full tabletop UI and browser E2E unavailable/incomplete |
| Tests / fuzz | 2 | 3 | 1,000 rollout and 100 replay seeds PASS; 10,000 rollout and 1,000 bot baseline timed out |
| Engineering quality / docs | 1 | 2 | Python/frontend checks and docs exist; `uv`, RSS, and full Web scope remain |
| **Total** | **89** | **100** | **CONDITIONAL PASS** |

---

## Permission to enter the next stage

### Start PPO / MAPPO prototype

**YES, headless prototype only.** The fixed action/observation schemas, masks,
replay, and normal information boundary are sufficiently evidenced for a small
prototype. Keep fixed opponent evaluation and do not equate early training
win-rate with rule correctness.

### Start serious self-play training

**NO, not yet.** First complete the Web/product acceptance gaps, improve the
throughput/HeuristicBot baseline measurement, install or replace missing
observability tooling, and run the full fixed-opponent evaluation matrix.

### Test against real human friends

**NO, not yet.** The live API is usable, but browser full-game click-through and
the complete tabletop presentation were not verified in this environment.

---

## Repair priority

1. Complete the Web tabletop view: all public resources, actual island/building
   occupancy, cargo ships, Trading House, event log, replay export/load, final
   ranking, and visible DEBUG label; add browser E2E coverage when a browser is
   available.
2. Optimize or instrument the observation-driven HeuristicBot path so a
   reproducible 1,000-game seat-rotated baseline completes and reports rank,
   score, and seat-conditioned results.
3. Add `psutil`/`uv` or document an equivalent locked environment, then rerun
   RSS and optional 10,000-game slow checks.
4. Expand independent per-building interaction fixtures if formal rule
   acceptance requires evidence beyond the existing violet matrix.

---

## Final recommendation

> Is this repository already a trustworthy Puerto Rico 4-player RL training
> foundation?

**YES for the headless core/RL foundation, with the stated P2 conditions. NO as
the fully accepted Web product.** The next safe step is a constrained PPO/MAPPO
prototype against fixed heuristic/random opponents; serious self-play and human
acceptance should wait for the repair priorities above.

---

## Archive check

- Prompt archive used: `prompts/ACCEPTANCE_VALIDATION_PROMPT.md` (reused; no
  duplicate created).
- New report archive: `reports/04_ACCEPTANCE_REPORT_ROUND3.md`.
- New validation artifact: `validation/round3_adversarial.py`.
- No root `VALIDATION_REPORT.md` copy was created; the repository archive rules
  require the numbered report under `reports/` and the pre-existing unnumbered
  historical report remains untouched.
- No file under `main` was modified, merged, tagged, force-pushed, or pushed by
  this task.
