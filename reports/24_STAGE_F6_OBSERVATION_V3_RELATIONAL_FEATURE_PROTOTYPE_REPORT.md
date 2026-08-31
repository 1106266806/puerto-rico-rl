# Stage F6 Observation v3 Relational Feature Prototype Report

## Executive Decision

Decision: **GO for a separately authorized, controlled Observation v3 PPO ablation; no PPO training or checkpoint operation was started in Stage F6.**

The prototype is `observation-v3-prototype-1`. It produces 46 bounded relational dimensions, below the hard 64-dimension ceiling. The greedy redundancy review yields a 39-dimensional candidate (rank 38), which is inside the preferred 16–40 range. The frozen-data evidence admits:

- `R2_NEXT_ROUND_CONTROL`: **ADMITTED**;
- `R3_ROLE_BENEFICIARY`: **STRONG**;
- `R4_PUBLIC_THREAT`: **STRONG**;
- `R1`, `R5`, `R6`, `R7`, `R8`: **WEAK** under the preregistered practical-improvement rule.

This is a readiness decision for a controlled ablation, not a production observation-schema promotion. The current Observation v2, PPO encoder, reward, curriculum, checkpoints, and policy-update path were not modified.

## Scope and Execution Boundary

This report executes the next-work item from `reports/23_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_REPORT.md` using:

`prompts/21_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_AND_FROZEN_PROBE_PROMPT.md`

The work was performed on the development branch `feature/stage-f6-observation-v3-relational-prototype`.

Explicitly not performed:

- no PPO training, gradient update, reward change, or checkpoint creation;
- no policy promotion, curriculum tuning, or model replacement;
- no modification to `observation.py`, `ppo.py`, `env.py`, the core engine, or the formal Observation v2 schema;
- no use of hidden plantation-deck order, RNG state, opponent secret VP, terminal scores, or future policy actions as feature inputs.

## F5 Evidence Used

The F5 archive contained 6,763 unique divergence states: 5,890 mixed-table states and 873 controls, from 352 real replay games and 18,328 focal decisions. The F5 counterfactual archive contained 100 selected states and 10,880 continuation rows. F6 used 7,680 aligned candidate-vs-D0 counterfactual rows and 14,413 F5 attribution rows after joining them to reconstructed public states.

The F5 decision was to build a public relational prototype before any V3 PPO ablation. F6 follows that boundary and treats F5 attribution categories and counterfactual labels as diagnostic proxies, not human-labelled optimal-action ground truth.

## Prototype Registry

The complete 46-scalar registry, source fields, public-information proof, rule assumptions, per-feature status, and stable feature IDs are in:

`runs/strategy_diagnostics/stage_f6/feature_registry.json`

| Group | Dimensions | Status | Interpretation |
|---|---:|---|---|
| R1 Relative Advantage | 9 | WEAK | Relative production, trade, shipping, and supply headroom |
| R2 Next-Round Control | 4 | ADMITTED | Next-round position, initiative, role availability, control risk |
| R3 Role Beneficiary | 7 | STRONG | Public role-benefit gaps for all seven roles |
| R4 Public Threat | 6 | STRONG | Public threat rank, strongest-opponent indicators, and gaps |
| R5 Production Timing | 3 | WEAK | Handoff, window urgency, and production-role scarcity |
| R6 Goods Exit Safety | 7 | WEAK | Per-good and aggregate public exit/storage protection |
| R7 Endgame Relational | 5 | WEAK | Public leader, city, colonist, VP-supply, and role pressure |
| R8 Economic Conversion | 5 | WEAK | Production-to-trade/shipping, build, staffing, and combined conversion |
| **Total** | **46** |  | All values are finite `float32` in `[-1, 1]`. |

## Public-Information Audit

The feature builder accepts only the formal v2-shaped policy observation and uses the public fields required by the registry: `global_features`, `players`, `player_goods`, `island`, `buildings`, `roles`, `ships`, and `trading_house`.

`final_scores` and `rank_by_player` remain formal v2 fields but must be all `-1`; non-sentinel terminal outcomes are rejected. Secret VP, VP-chip aliases, hidden plantation/deck fields, RNG fields, future-action fields, and future-controller fields are rejected. No `GameState` is accepted by the prototype API, and no future policy or terminal result is consulted.

The persisted audit is:

`runs/strategy_diagnostics/stage_f6/public_info_manifest.json`

Status: **PASS**. Formal Observation v2 and PPO encoder modification flags are both false.

## Frozen Dataset and Split Protocol

The source states were reconstructed from F5 `seed + semantic prefix_actions`, then the public Observation v2 and F6 vector were rebuilt. No reconstructed `GameState` was persisted as an artifact.

Splitting was performed at the whole `source / ecology / seed / permutation` replay cluster level. A deterministic SHA-256 ordering assigned 517 clusters to 60/20/20 buckets:

| Split | Clusters | Decision rows |
|---|---:|---:|
| Train | 310 | 4,066 |
| Validation | 103 | 1,372 |
| Held-out test | 104 | 1,325 |
| **Total** | **517** | **6,763** |

No cluster or replay-prefix leakage was detected. The split contract is recorded in `runs/strategy_diagnostics/stage_f6/splits/`.

The frozen arrays are diagnostic artifacts only:

- `runs/strategy_diagnostics/stage_f6/frozen_dataset/base_v2.npy` — 447-dimensional current encoder input;
- `runs/strategy_diagnostics/stage_f6/frozen_dataset/relational_v3.npy` — 46-dimensional prototype vector;
- `runs/strategy_diagnostics/stage_f6/frozen_dataset/record_index.json` — public row metadata and split assignment.

## Probe Method

Each probe compares the fixed v2 input against `v2 + one group` and `v2 + all groups`. The required ablation set was run for every P1–P4 family:

`V2`, `V2+R1`, `V2+R2`, `V2+R3`, `V2+R4`, `V2+R5`, `V2+R6`, `V2+R7`, `V2+R8`, `V2+ALL`.

Two deterministic probe families were used with the same capacity inside each family:

- multinomial/binary linear logistic probe;
- one-hidden-layer MLP with a fixed 32-unit ReLU layer.

Reported metrics are accuracy, balanced accuracy, macro F1, and AUROC for binary probes. P1–P3 are multiclass relation/proxy tasks, so AUROC is not applicable there. Validation and held-out test results are persisted under `runs/strategy_diagnostics/stage_f6/probes/`.

## P1 — Relation Recovery

Targets are public descriptive labels: strongest opponent relative seat, public role-beneficiary winner, next-round position, and a preregistered low/medium/high next-round control-risk bucket. They are not terminal outcomes.

The table reports balanced accuracy as `validation / held-out test` for `V2 -> V2+ALL`.

| Target | Linear V2 | Linear V2+ALL | MLP V2 | MLP V2+ALL |
|---|---:|---:|---:|---:|
| Strongest threat | 0.755 / 0.749 | 0.999 / 0.999 | 0.593 / 0.605 | 0.839 / 0.834 |
| Role beneficiary | 0.530 / 0.506 | 0.671 / 0.637 | 0.254 / 0.255 | 0.384 / 0.391 |
| Next-round position | 0.999 / 1.000 | 0.999 / 1.000 | 0.846 / 0.832 | 0.872 / 0.875 |
| Next-round control risk | 0.863 / 0.879 | 0.886 / 0.901 | 0.650 / 0.666 | 0.799 / 0.793 |

R3 and R4 meet the preregistered held-out practical threshold in at least two directly related model/probe comparisons. R2 meets it in the control-risk/next-round-control comparisons. The exact test accuracy, macro F1, and applicable metrics are in `P1_relation_recovery.json`.

## P2 — D0 Action Agreement

The target is the observed D0 action ID on the F5 divergence states. This is a readability/representation proxy, not an optimal-action label. It should not be interpreted as policy quality.

| Model | V2 validation BA | V2 test BA | V2+ALL validation BA | V2+ALL test BA | V2+ALL test macro F1 |
|---|---:|---:|---:|---:|---:|
| Linear | 0.477 | 0.403 | 0.437 | 0.455 | 0.325 |
| MLP | 0.132 | 0.126 | 0.160 | 0.161 | 0.087 |

The all-group addition modestly improves held-out action readability for the linear probe but does not provide a basis for claiming better play.

## P3 — Better Branch

The 100 F5 counterfactual states were joined by continuation seed. A candidate branch was labeled `CANDIDATE_BRANCH_BETTER` only when it improved a preregistered practical threshold: at least one rank place, first-place indicator, or two score-margin points. The symmetric D0 threshold was applied to `D0_BRANCH_BETTER`; conflicting or below-threshold comparisons were labeled `UNRESOLVED`.

The resulting 7,680 rows were:

- `CANDIDATE_BRANCH_BETTER`: 2,552;
- `D0_BRANCH_BETTER`: 2,014;
- `UNRESOLVED`: 3,114.

| Model | V2 validation BA | V2 test BA | V2 test macro F1 | V2+ALL validation BA | V2+ALL test BA | V2+ALL test macro F1 |
|---|---:|---:|---:|---:|---:|---:|
| Linear | 0.374 | 0.528 | 0.502 | 0.381 | 0.556 | 0.529 |
| MLP | 0.446 | 0.401 | 0.389 | 0.345 | 0.262 | 0.175 |

This remains a counterfactual diagnostic proxy. It is not an optimality benchmark and does not independently admit a group.

## P4 — Error Prediction

P4 predicts the selected F5 attribution categories from the public state plus public candidate/D0 action context. The table reports `balanced accuracy` as `validation / held-out test` and test AUROC in parentheses for the linear probe; MLP values are shown separately in the artifact.

| Category | Linear V2 BA | Linear V2+ALL BA | Linear V2+ALL AUROC | MLP V2 BA | MLP V2+ALL BA |
|---|---:|---:|---:|---:|---:|
| D01 Role beneficiary | 0.842 / 0.840 | 0.845 / 0.835 | 0.915 | 0.788 / 0.788 |
| D02 Threat target | 0.917 / 0.926 | 0.914 / 0.930 | 0.967 | 0.856 / 0.841 |
| D08 Endgame delay | 0.980 / 0.975 | 0.978 / 0.977 | 0.995 | 0.899 / 0.917 |
| D09 Next-round control | 0.959 / 0.973 | 0.965 / 0.974 | 1.000 | 0.900 / 0.892 |
| D10 Economic conversion | 0.932 / 0.940 | 0.958 / 0.956 | 0.997 | 0.852 / 0.896 |
| D11 Overbuild/understaff | 0.986 / 0.982 | 0.986 / 0.982 | 0.998 | 0.966 / 0.960 |

P4 confirms that several F5 categories are recoverable from public state structure, but it does not turn the F5 labels into ground truth. D10 improves with all relational features, but not by the preregistered +0.05 threshold for the R8 group alone, so R8 remains WEAK.

## D10 Economic Conversion Deep Dive

The D10 probe was separately run with trade conversion, shipping conversion, build conversion, staffed-capacity conversion, and all conversion features. The rows below show linear and MLP held-out test results as `balanced accuracy / macro F1 / AUROC`.

| Conversion input | Linear | MLP |
|---|---:|---:|
| Trade conversion | 0.944 / 0.913 / 0.994 | 0.878 / 0.849 / 0.956 |
| Shipping conversion | 0.953 / 0.926 / 0.996 | 0.885 / 0.857 / 0.940 |
| Build conversion | 0.941 / 0.907 / 0.994 | 0.878 / 0.850 / 0.952 |
| Staffed-capacity conversion | 0.938 / 0.904 / 0.994 | 0.870 / 0.844 / 0.944 |
| All conversion | 0.955 / 0.930 / 0.997 | 0.879 / 0.853 / 0.954 |

For a future trade-focused probe, the preregistered priority is: relative trade, production-to-trade, Trader role gap, Craftsman role gap, then next-round control risk. This is a probe prioritization, not reward shaping.

## Admission, Ranking, and Redundancy

Admission used held-out practical improvement of at least +0.05 balanced accuracy or macro F1 on a directly related probe, plus public-information, deterministic-replay, and feature-replay PASS. Two or more related practical improvements yield STRONG; one yields ADMITTED; otherwise WEAK.

| Rank | Group | Status | Best held-out test delta | Practical improvements |
|---:|---|---|---:|---:|
| 1 | R4 Public Threat | STRONG | +0.250 | 2 |
| 2 | R2 Next-Round Control | ADMITTED | +0.128 | 1 |
| 3 | R3 Role Beneficiary | STRONG | +0.100 | 2 |
| 4 | R7 Endgame Relational | WEAK | +0.046 | 0 |
| 5 | R1 Relative Advantage | WEAK | +0.045 | 0 |
| 6 | R5 Production Timing | WEAK | +0.041 | 0 |
| 7 | R6 Goods Exit Safety | WEAK | +0.032 | 0 |
| 8 | R8 Economic Conversion | WEAK | +0.011 | 0 |

The full ablation matrix and all model/split metrics are in `runs/strategy_diagnostics/stage_f6/ablations/ablation_results.json`.

The 46-dimensional registry audit found:

- two constant features: `ROLE_BENEFICIARY_GAP_PROSPECTOR` and `GOODS_EXIT_SAFETY_COFFEE`;
- two corresponding low-variance features;
- five pairwise correlation pairs at or above 0.95, including exact/near-exact next-round position/initiative and endgame/threat-gap relations;
- a greedy non-constant set of 39 dimensions with matrix rank 38.

The recommended first ablation should therefore use only admitted groups (`V2+R2+R3+R4`, 464 input dimensions) and retain a later compact-registry experiment. The registry should not silently drop dimensions before the ablation; any compact selection needs its own recorded schema/version decision.

## Seat-Rotation Audit

For 128 replay states, all four viewer perspectives were rebuilt. The audit checked:

- strongest-opponent indicator is always one of relative seats 1/2/3;
- threat-rank/gap vector remains canonical and bounded;
- next-round position agrees with the public seat-rotation helper;
- the seven-role beneficiary vector retains its stable shape and finite values;
- no feature is bound to an absolute seat number.

Status: **PASS** (`128/128` states, all four viewers per state). The artifact is `runs/strategy_diagnostics/stage_f6/seat_rotation/seat_rotation_audit.json`.

## Determinism, Replay, and Performance

Validation results:

- public Observation v2 digest matched F5 for all 6,763 reconstructed records;
- feature replay consistency: **PASS**, repeated vectors were identical for all records;
- same-process and cross-process state-hash replay: **PASS** on 12 deterministic sample records;
- probe rerun with identical seed/configuration: **PASS**;
- 1,000 RandomBot games, 269,603 decisions, invariant checks and deterministic replay: **PASS**;
- hidden-deck absence in normal visibility: **PASS**.

The diagnostic benchmark on 500 decisions measured approximately 46.1 microseconds per current v2 encoding and 2.285 milliseconds per relational feature build, an observed relational-build overhead of about 49.6x. This is acceptable for a frozen diagnostic probe but is not a production RL performance claim. The prototype should be optimized or precomputed before being placed in a high-throughput environment loop.

Artifacts:

- `runs/strategy_diagnostics/stage_f6/report_inputs/replay_validation.json`;
- `runs/strategy_diagnostics/stage_f6/report_inputs/determinism.json`;
- `runs/strategy_diagnostics/stage_f6/report_inputs/stage_f6_summary.json`.

## Recommendation for the Next Authorized Experiment

1. **Model:** KEEP the current 128–128 MLP for the first V3 PPO ablation. TEST a larger MLP later only if the controlled V3 comparison shows capacity limitation. TEST a relational architecture later; F6 does not provide evidence to justify it now.
2. **Observation:** use an explicitly versioned candidate `V2+R2+R3+R4` first; keep R1/R5/R6/R7/R8 out of the first admitted comparison unless a later preregistered hypothesis requires them.
3. **Reward:** KEEP `terminal_rank` only. Do not add relational-feature shaping.
4. **Curriculum:** STOP CURRICULUM TUNING FOR NOW.
5. **Training boundary:** F6 output is `OBSERVATION_V3_READY_FOR_PPO_ABLATION`; it is not a training invocation, checkpoint promotion, or main-branch release.
6. **Validation:** require the same fixed opponents, seeds, observation/action schema versions, replay checks, and held-out diagnostics before any V3 checkpoint is considered.

## Validation Commands

The following commands were run for this report:

```text
ruff check src/puerto_rico/rl/stage_f6.py src/puerto_rico/rl/observation_v3_prototype.py scripts/run_stage_f6_probes.py scripts/validate_stage_f6.py tests/training/test_stage_f6_observation_v3.py
mypy src/puerto_rico/rl/observation_v3_prototype.py src/puerto_rico/rl/stage_f6.py scripts/run_stage_f6_probes.py scripts/validate_stage_f6.py
pytest -q tests/training/test_stage_f6_observation_v3.py
python scripts/run_stage_f6_probes.py --random-games 1000
python scripts/validate_stage_f6.py
```

Results: targeted Ruff, targeted mypy, five F6 tests, full frozen probes, artifact contract validation, replay, seat rotation, and 1,000-game rollout all **PASS**. No new checkpoint was created.

## Git Handoff

The implementation is intended to be saved as four logical development commits on the F6 branch:

1. `feat: add Observation v3 relational prototype`;
2. `feat: add frozen-data probes and group ablation`;
3. `test: validate Stage F6 public relational features`;
4. `docs: record Stage F6 observation prototype report`.

No merge into `main`, formal tag, force push, or main-branch modification is part of this task. The final commit hashes, push status, and working-tree status are reported separately after the Git checks and commits complete.
