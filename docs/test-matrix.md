# Test matrix

## Round 2 remediation evidence

| Contract / rule | Evidence | Status |
|---|---|---|
| Exact tie groups and competition ranks | `tests/rules/test_ranking.py` | PASS |
| GameEnded, terminal view, replay and reward tie propagation | `tests/rules/test_ranking.py`, `tests/unit/test_replay.py` | PASS |
| Random and explicit Governor same-process replay | `tests/unit/test_replay.py` | PASS |
| Random and explicit Governor cross-process replay | `scripts/validate_cross_process_replay.py`, `validation/acceptance_audit.py` | PASS |
| Canonical seat rotation for all viewers | `tests/integration/test_rl_interface.py`, `validation/acceptance_audit.py` | PASS |
| Seat permutation equivalence and structured absolute-seat metadata | `tests/integration/test_rl_interface.py` | PASS |
| Fixed NumPy observation shapes/dtypes and reset metadata | `tests/integration/test_rl_interface.py` | PASS |
| Step metadata and hidden-information policy regression | `tests/integration/test_rl_interface.py` | PASS |
| Complete, bounded Mayor allocation micro space | `tests/integration/test_rl_interface.py` | PASS |
| Complete, bounded Captain storage micro space | `tests/integration/test_rl_interface.py` | PASS |
| Vite `/api` proxy and frontend smoke test | `web/vite.config.ts`, `web/src/App.test.tsx` | PASS |
| HTTP path 5173 -> proxy -> 8000 | remediation report HTTP smoke command | PASS |
| All 12 small and 5 large violet buildings | `tests/rules/test_violet_matrix.py` | PASS |
| Explicit quarry board columns | `tests/unit/test_catalog.py` | PASS |
| Office/Factory quarry column regression | `tests/rules/test_builder.py::test_office_and_factory_use_their_printed_quarry_discount_columns` | PASS |
| Mayor shortage, twelfth city space, VP exhaustion replays | `tests/integration/test_end_condition_replays.py` | PASS |

The complete status of the commands and the remaining independent Acceptance
Round 3 requirement is recorded in `reports/03_ROUND2_REMEDIATION_REPORT.md`.

| 规则 / 契约 | 测试 | 阶段 |
|---|---|---|
| 四人玩家数、初始金钱、角色、资源 | `tests/unit/test_setup.py` | PASS |
| 49 栋建筑的类别、数量、成本与 VP | `tests/unit/test_catalog.py` | PASS |
| 普通视图过滤对手 VP 与 hidden deck | `tests/unit/test_visibility.py` | PASS |
| semantic action 是 typed object | `tests/unit/test_types.py` | PASS |
| role selection 顺序与角色奖金 | `tests/unit/test_engine.py` | PASS |
| Settler / Hacienda / Construction Hut / Hospice | `tests/unit/test_engine.py`, `tests/integration/test_random_rollout.py`, `tests/rules/test_p0_remediation.py` | PASS / rollout |
| Settler market discard/refill、PASS、deck reshuffle | `tests/rules/test_p0_remediation.py` | PASS |
| Mayor privilege、ship distribution、supply boundary | `tests/rules/test_mayor.py`, `tests/rules/test_p0_remediation.py` | PASS |
| Mayor allocation、refill、终局时点 | `tests/rules/test_mayor.py` | PASS / partial golden |
| Quarry、Builder、University、12 格 | `tests/rules/test_builder.py` | PASS |
| 生产、scarcity、Factory | `tests/integration/test_random_rollout.py` | rollout |
| Trader、Office、Markets | `tests/integration/test_random_rollout.py` | rollout |
| Captain、cargo、Harbor、Wharf、Warehouse | `tests/golden/test_captain.py`, `tests/rules/test_p0_remediation.py` | PASS |
| 五栋大型建筑与 tie-break | `tests/rules/test_scoring.py` | PASS |
| 资源容量与状态不变量 | `tests/integration/test_random_rollout.py` | 1,000 / 3,000 games PASS |
| seed + semantic actions replay 一致、RNG checkpoint digest | `tests/unit/test_replay.py`, `scripts/validate_replays.py` | PASS |
| 跨进程 semantic replay digest | `scripts/validate_cross_process_replay.py` | PASS (运行数量见报告) |
| RandomBot 完整 rollout | `tests/integration/test_random_rollout.py` | PASS |
| stable action codec 唯一性 | `tests/unit/test_action_codec.py` | PASS |
| RL codec / observation / terminal | `tests/integration/test_rl_interface.py` | PASS |

## P0 information-boundary coverage

| Contract | Test | Status |
|---|---|---|
| Active public replay hides seed/deck/RNG while debug replay retains seed | `tests/unit/test_replay.py`, `tests/integration/test_server_api.py` | PASS |
| Normal snapshot hides seed and RNG state | `tests/unit/test_visibility.py` | PASS |
| Captain engine/API/mask agree on tied maximum-load ships | `tests/rules/test_p0_remediation.py`, `tests/integration/test_server_api.py` | PASS |

## Optionality audit coverage

| Contract | Test | Status |
|---|---|---|
| Builder PASS remains legal beside affordable buildings | `tests/rules/test_optionality.py` | PASS |
| Trader PASS remains legal beside a legal sale | `tests/rules/test_optionality.py` | PASS |
| Settler, Hacienda, Hospice, University optional decisions | `tests/rules/test_optionality.py` | PASS |
| Craftsman production is Produce/Pass, not automatic | `tests/rules/test_optionality.py` | PASS |
| Captain and role selection reject PASS | `tests/rules/test_optionality.py` | PASS |
| Stable mask has no false positives/negatives on seeded rollouts | `tests/integration/test_rl_interface.py` | PASS |
| Explicit PASS API parser and replay event | `tests/integration/test_server_api.py`, `tests/rules/test_optionality.py` | PASS |

## Stage E.1 retention repair and Expert Bot calibration

| Contract | Evidence | Status |
|---|---|---|
| Frozen D0 start, schema 3/2, terminal-rank reward | `configs/ppo_stage_e1_retention_repair.json`, `scripts/train_stage_e1.py` | PASS |
| 35/35/30 curriculum with historical and strategic-heavy minimums | `src/puerto_rico/rl/stage_e1.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Fresh disjoint quick/formal/holdout/recovery/calibration seed namespaces | `src/puerto_rico/rl/stage_e1.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Two-consecutive-milestone strategic early-stop guard | `src/puerto_rico/rl/stage_e1.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Non-latest retention-safe checkpoint selection | `scripts/select_stage_e1_best.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Optimizer/counter/byte-identical recovery validation | `scripts/validate_stage_e1_recovery.py` | PASS (smoke) |
| Deterministic repeated E1 evaluation artifact comparison | `scripts/validate_stage_e1_determinism.py` | PASS |
| Expert Bot isolation from PPO training and promotion | `scripts/train_stage_e1.py`, `docs/architecture.md` | PASS |
| SLD/QB rules-visible deterministic action selection | `src/puerto_rico/bots/expert_bots.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| T01/T02/T03 conditional tactical scoring | `src/puerto_rico/bots/expert_tactics.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Required SLD/QB calibration suites and five local battle reports | `scripts/evaluate_expert_bots.py`, `scripts/export_expert_battles.py` | PASS |

## Stage E.2 behavior diagnosis and Expert Bot pool v2

| Contract | Evidence | Status |
|---|---|---|
| Frozen P0/D0, failed P1, and E.1 P2 identities with SHA-256 binding | `configs/ppo_stage_e2_behavior_diagnosis.json`, `src/puerto_rico/rl/stage_e2.py` | PASS |
| Disjoint diagnostic/calibration/report seed namespaces and balanced ecologies | `tests/training/test_stage_e2_behavior_expertbots.py` | PASS |
| Same-protocol outcome, role, economy, production, trading, Captain, and pace metrics | `src/puerto_rico/rl/stage_e2.py`, `scripts/evaluate_stage_e2.py` | PASS (816 games, 15 learner/ecology groups) |
| Fixed-prefix P0/P1/P2 action divergence with legal actions and top-k probabilities | `src/puerto_rico/rl/stage_e2.py` | PASS (24 cases; deterministic rerun) |
| Hacienda extra tile does not trigger Hospice; normal Settler tile may | `src/puerto_rico/core/engine.py`, `tests/rules/test_optionality.py` | PASS |
| HHE quarry/combo/production/Mayor/market/large-building deterministic behavior | `src/puerto_rico/bots/expert_bots.py`, `tests/training/test_stage_e2_behavior_expertbots.py` | PASS |
| HHE hidden-information audit and Track A isolation | `tests/training/test_stage_e2_behavior_expertbots.py` | PASS |
| HHE v2 calibration and local battle reports | `scripts/evaluate_expert_bots_v2.py`, `scripts/export_stage_e2_reports.py` | PASS (400 calibration games; 5 local reports) |

## Stage F18 — frozen plantation position and value diagnostics

| Contract | Evidence | Result |
|---|---|---|
| Stable slot IDs, duplicate crops, short markets and optional actions | `tests/training/test_stage_f18_diagnostics.py` | PASS |
| Identity/inverse permutations and frozen-model encoding | same test module; batched identity checks in runner | PASS |
| Actual Factory occupancy, production, trade and shipping deltas | artificial rule states exercised through the RL environment | PASS |
| Round boundaries, terminal timing and immutable immediate snapshots | six boundary cases and real continuation replay | PASS |
| Seed-cluster inference, tied best actions and stratified sample determinism | targeted statistical tests | PASS |
| Resume input binding, dispatch deadline and frozen opponent assignments | shard/assignment tests | PASS |
| Detailed building/plantation staffing strata | supplementary aggregation regression; 19 targeted F18 tests | PASS |
| Full regression including F18 supplementary aggregation | pytest, 315 passed | PASS |

No core rules or formal observation/action schema changed. The F18 run and its
coverage-dependent conclusion are archived in Report 43; numerical execution
artifacts remain local and ignored under `runs/strategy_diagnostics/stage_f18/`.

## Stage F19 — natural-chain tracing and continuation sensitivity

| Contract | Evidence | Result |
|---|---|---|
| Outcome-independent C selection, same-crop retention and C/T task union | `tests/training/test_stage_f19_diagnostics.py` | PASS |
| Trace on/off equality of actions, RNG, terminal result and windows; one policy call per decision | instrument tests and 40-case frozen pilot | PASS |
| Public capacity, staffing, depleted supply, Corn and hidden-information isolation | synthetic instrument states | PASS |
| Focal/opponent opportunity ownership and ordered production/conversion events | instrument tests | PASS |
| Stage coverage versus positive yield, same-seed paired coverage and missing windows | instrument tests | PASS |
| Original-seed clusters, same-action zero gain and continuation interaction sign | deterministic statistical fixtures | PASS |
| Partial shard/input/source rejection, dispatch deadline and incomplete status | instrument tests | PASS |
| Historic output directory protection and runtime/checkpoint persistence | instrument tests | PASS |
| Full regression including all 15 F19 instrument tests | final G4 pytest, 330 passed in 72.41 seconds | PASS |
| Random whole-game smoke and cross-process replay | 10 games / 2570 decisions; 2 seeds / 4 configurations / 1095 decisions | PASS |

No F16–F18 code, core rules or formal action/observation schema changed. Instrument
verification is distinct from statistical evidence sufficiency. The frozen run
completed all 540 units / 23,392 unique trajectories in 6,183.02 seconds. Final
artifact audit verified 6,448 repeated F18 rows exactly and all protected hashes.
Report 44 records COMPLETE execution with INSUFFICIENT evidence; no training.


## F36–F38 acceptance additions

| Contract | Evidence | Acceptance source |
|---|---|---|
| Default F21, selectable H, unknown model/path rejection, persisted identity | test_h_frozen_selection.py and existing human-session tests | Full G1/G5 receipts |
| Real H full game, semantic replay, fresh-process recovery, loopback HTTP | test_h_frozen_selection.py | Full G1/G5 receipts |
| Dual H/P nomination, absent N, C/B eligibility, shared-seed confirmation | test_stage_f36_f38.py | Full G1/G5 receipts |
| Actual B sample counting, complete Adam/RNG/collector resume, U equivalence | validate_stage_f38.py real instrument | Full G1/G5 receipts |
| Native self deadline, owner-crash Job reclamation, actual writer exit | native tests and instrument postcheck | Full G1/G5 receipts |
| Human UI H selection, default/recovered identity, unchanged pending-action semantics | HumanPlay.test.tsx, npm test/build | Full G1/G5 receipts |

Engineering/synthetic results are separate from production learning evidence.


## F39–F41
Coverage includes old-U numeric equivalence, doubled nonzero anchor loss/gradient, six-route and cross-process recovery, micro/semantic replay, fixed visible sampling, independent crossed statistics, immutable inputs and native terminal shutdown.


## F42 regression coverage

See docs/stage-f42-offline-retention-audit.md. F42 binds an explicit execution context,
keeps historical inputs read-only, and validates legal-only diagnostic argmax plus
independent seed-cluster/probability reductions and native process identity/Job exits.
No game rule, reward or policy schema changes.


## F43 fixed-endpoint fresh-seed replication
Explicit F43 context reuses frozen deterministic policies and rule/RL replay adapters. 512 four-seat tasks/2048 games, full task identity and first4/last4 visible samples, no training. Two-stage content verification then native writer/Job exit proof prevents self-certification. Regression adds missing/duplicate/identity refusal, shared64-seed statistics and actual terminal-child/stray-worker/timeout tests.

## F44 restart

Isolated F44 context and 64-seed replication preserve the frozen policy evaluation design. Regression seed fixtures use an explicit SHA-bound manifest and actual G1/G5 namespace; tests cover missing/tampered bindings and the original recording/replay assertions. See the F44 protocol document.


## F45 regression and unattended execution

- Exact-zero historical last-place D01-X01 regression, negative zero, leave-one zero, integer signs, independent weighted bootstrap, and full error paths: `tests/training/test_f45.py`.
- Complete CAL/DEV cross-product, fixed trace subset, duplicate/missing/foreign model/seed/source/window/seat rejection: `tests/training/test_f45.py`.
- Numeric failure with independent history evidence and fatal identity failure: `tests/training/test_f45.py`.
- Real private-Job writer/descendant exit, native deadline, timeout failure, stray-worker refusal, PID reuse and lock isolation: `tests/training/test_f45_native.py`.
- True six-route original-updater comparison, same/cross-process recovery, full Adam/RNG/active-game equivalence, and 224-game dual-path adapter comparison: `scripts/f45_validation_instrument.py`, independently in G1 and G5.


F46 frozen-policy role intervention: see `stage-f46-bidirectional-role-swap.md`. CHOOSE_ROLE-only routing, identity combinations, exact paired statistics, independent multiplicity audit, real recovery and native exit tests are in `tests/training/test_f46.py` and the F46 validation instrument.


## F48 storage regressions

`tests/integration/test_session_paths.py` covers 259/260/262/deep temporary paths, Chinese/relative/UNC conversion and idempotence; H/F21 full-game save, restore, fresh-process recovery and semantic replay; conflicting/concurrent publication and write/readback/fsync/link/cleanup faults; private exception-chain logging and unchanged HTTP errors. Preserve 1303 original tests and add regressions in R1/R2, once each on frozen source. Real UNC-share IO remains unverified without a test share.

## Storage fault injection and acceptance evidence

`tests/integration/test_session_fault_evidence.py` runs the four journal fault cases,
both cleanup cases, and competing publication in fresh pytest processes, in forward
and reverse order, with the actual `tests.training.f41_restart_evidence` plugin and
`F41_PYTEST_EVIDENCE`. It requires exit 0 and exactly one successful setup/call/teardown
record per case. Shared `os`/`Path` patches in storage tests use `monkeypatch.context()`
and restore before reporting, including on exceptions. Keep the evidence plugin's
flush/fsync and error propagation intact. Targeted qualification must use the same
reporting plugins and evidence environment as the full gate; call-only events are
not complete passes. This regression does not rerun or supersede failed F48 R1.

### F53 READY and actual-body preflight
Preserve every F21 training/evaluation READY, dispatch, exactly-once and termination assertion. Add real spawn permutations 0/1/2/3, 3/2/1/0 and 2/0/3/1 with one or eight tasks. Entire collected-suite preflight exercises all historical multiprocessing bodies, including pause/ACK races, competing publication, F20 raw identity, H/F21 long-path recovery and native exit checks. Require complete setup/call/teardown and mapped legacy nodes before freezing. Scientific CAL640/DEV6400 stay sealed.


### F54 audit qualification

Q1/Q2 map every F53 1694-node identity plus F54 budget/seed/source/input-corruption/independent-statistics regressions. Development and both full qualifications use the same plugin and three-phase evidence environment. Missing, wrong-SHA, duplicate seat, invalid seed/model/boolean records reject admission. Full gate failure is terminal for this window; formal data are never regenerated to repair gaps.


### F55 role replay qualification

Preserve all 1755 F54 collected nodes. New regressions exercise uniform table/game/state sampling, private RNG exact restore, independent KL gradients, unchanged U model/Adam/metrics, actual H-visible observation/mask/log-probability encoding, a real collector and generation-store update/restore for both arms, and exact fresh-process optimizer/replay continuation. Recovery compares all decoded environment values rather than pickle memo bytes. Separate tests exercise integer/Fraction bootstrap equivalence and fixed interpretation gates, real Job kills around native registry publication, corrupt identity refusal, peer-abort cleanup, and non-extending native deadlines. Admission doubles and repeated role arrays in the small runtime fixture are explicitly engineering-only; full source/body/spawn checks, Q1/Q2 and the real 512-game H bank remain separate required gates.
