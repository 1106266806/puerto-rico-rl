# Stage F.11 - Compact Relational Controlled PPO Ablation Execution Report

Date: 2026-09-04
Prompt: `prompts/32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md`
Branch: `train/stage-f11-compact-relational-controlled-ppo`
Run root: `runs/ppo_baseline/stage_f11_compact_ablation/`

## Executive Decision

Stage F.11 was executed under the locked F.10 contract.

- PPO training: **YES**.
- Optimizer updates: **YES**.
- New checkpoints: **YES**.
- All three arms completed exactly 100,000 additional environment steps, from
  global step 1,300,000 to 1,400,000.
- All 16 requested milestone pair evaluations completed.
- Arm B (C11) and Arm C (C9) both failed the complete representation gate at
  every approved milestone. Neither arm has an eligible checkpoint.
- Formal H1-H13 holdout and absolute-strength evaluation were correctly
  skipped because the representation gate did not pass.
- Official Champion decision: **KEEP D0**.
- Formal observation baseline decision: **KEEP V2**.
- No promotion, merge to `main`, tag, budget extension, new compact variant,
  reward change, network change, or curriculum change was made.

The final result is `COMPACT_PPO_TRANSFER_FAIL`: the F8.3 frozen strong
positive did not transfer to a trained PPO policy under the paired F11
protocol. This is not evidence that the F8.3 frozen diagnostic was invalid;
it distinguishes a frozen functional diagnostic from a trained-policy causal
result.

## Rule Gate Carry-Forward

The F9 and F10 gates were re-read and passed in each arm preflight:

| Gate | Result |
|---|---|
| `RULES_INTEGRITY_PASS` | PASS |
| `NO_RULE_DEFECT_FOUND` | PASS |
| `TRAINING_IMPACT_NONE` | PASS |
| Replay compatibility | PASS |
| `PPO_RULE_GATE = CLEARED` | PASS |
| `F10_DESIGN_READY` | PASS |
| F9-to-F11 tracked diff under `src/puerto_rico/core/` | none |

The F11 changes are limited to RL execution/evaluation adapters, scripts,
tests, and this report. The Basic Game rules engine was not changed.

## Protected Parent

The protected inputs were verified before training and again while producing
the final artifacts.

| Artifact | Role | SHA-256 |
|---|---|---|
| `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt` | D0 official Champion / F11 parent | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| `runs/ppo_baseline/stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt` | Formal V2 reference | `353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475` |
| `runs/ppo_baseline/stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001400000.pt` | Rejected V3 reference | `A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6` |

All protected inputs remained read-only. The frozen expert registry hash also
matched the F10 contract:
`86561195CE2930C106A65F5AD80D4FB108CF0D7000E8C5A98C39F6B25CE437118`.

## Arm Definitions

| Arm | Representation | Candidate ID | Relational width | Total input width |
|---|---|---|---:|---:|
| A | Formal V2 | n/a | 0 | 447 |
| B | C11 groupwise full-rank compact | `observation-v3c11-groupwise-fullrank-v1` | 15 | 462 |
| C | C9 R3-PCA compact | `observation-v3c9-r3-fullrank-pca-v1` | 16 | 463 |

All arms used the shared 128-128 ReLU actor-critic, the same PPO
hyperparameters, `terminal_rank` reward, public legal-action masking, frozen
opponents, and the F10 `deficit_based_sample_weighted` curriculum. C11 and C9
used the frozen F10 transforms; there was no online PCA refit or adaptive
basis.

## Smoke Results

Smoke runs were started from fresh protected D0 state in A -> B -> C order.
The formal checkpoints did not inherit smoke weights.

| Arm | Start | End | Added steps | PPO updates | Samples | Health |
|---|---:|---:|---:|---:|---:|---|
| A / V2 | 1,300,000 | 1,304,096 | 4,096 | 2 | 4,096 | PASS; NaN=0, Inf=0, illegal=0, empty-mask=0 |
| B / C11 | 1,300,000 | 1,304,096 | 4,096 | 2 | 4,096 | PASS; NaN=0, Inf=0, illegal=0, empty-mask=0 |
| C / C9 | 1,300,000 | 1,304,096 | 4,096 | 2 | 4,096 | PASS; NaN=0, Inf=0, illegal=0, empty-mask=0 |

Candidate smoke recovery passed for B and C, which satisfies the F11 smoke
recovery requirement. The A smoke did not need a separate candidate recovery
probe. The smoke scheduler determinism artifact is `PASS`.

The initial all-arm smoke command reached the command timeout while the child
workflow was still progressing. C was then rerun independently from fresh D0;
the per-arm summaries above are the authoritative smoke records. No smoke
checkpoint was used for formal training.

## Training Health

Formal training completed in the locked order A -> B -> C. The three-arm
formal command took approximately 3,439.7 seconds (57.3 minutes).

| Arm | Start | End | Added steps | PPO updates in F11 | Total update count | Training status | Health | Formal recovery |
|---|---:|---:|---:|---:|---:|---|---|---|
| A / V2 | 1,300,000 | 1,400,000 | 100,000 | 52 | 693 | COMPLETE | PASS; all counters 0 | PASS |
| B / C11 | 1,300,000 | 1,400,000 | 100,000 | 52 | 693 | COMPLETE | PASS; all counters 0 | PASS |
| C / C9 | 1,300,000 | 1,400,000 | 100,000 | 52 | 693 | COMPLETE | PASS; all counters 0 | PASS |

Health counters were `nan_count=0`, `inf_count=0`, `illegal_actions=0`, and
`empty_mask_failures=0` for every formal arm. The checkpoint envelope retained
the F11 arm identity, schema/representation identity, optimizer state, global
step, RNG and scheduler/collector state.

## Sample Accounting

The locked target mix and floors were:

| Bucket | Target | Floor |
|---|---:|---:|
| `ANCHOR_HISTORICAL` | 0.25 | 0.20 |
| `STRATEGIC_DUAL` | 0.20 | 0.15 |
| `MIXED_STRATEGIC_EXPERT` | 0.35 | 0.30 |
| `EXPERT_CONTROL` | 0.10 | 0.05 |
| `CONVERSION_CHALLENGE` | 0.10 | 0.05 |

All arms collected exactly 100,000 training samples and cleared their bucket
floors.

| Bucket | A samples / share | B samples / share | C samples / share |
|---|---:|---:|---:|
| `ANCHOR_HISTORICAL` | 23,959 / 0.23959 | 24,102 / 0.24102 | 24,346 / 0.24346 |
| `STRATEGIC_DUAL` | 20,735 / 0.20735 | 21,044 / 0.21044 | 20,446 / 0.20446 |
| `MIXED_STRATEGIC_EXPERT` | 33,978 / 0.33978 | 35,231 / 0.35231 | 34,714 / 0.34714 |
| `EXPERT_CONTROL` | 10,638 / 0.10638 | 9,879 / 0.09879 | 10,471 / 0.10471 |
| `CONVERSION_CHALLENGE` | 10,690 / 0.10690 | 9,744 / 0.09744 | 10,023 / 0.10023 |
| **Total** | **100,000 / 1.00000** | **100,000 / 1.00000** | **100,000 / 1.00000** |

Learner seats used the locked `episode_id % 4` formula. Aggregate seat counts
were A `152/152/151/151`, B `155/155/154/156`, and C `149/150/149/149`
for seats 0/1/2/3. This is the expected near-balanced result for a fixed
environment-step budget with arm-dependent episode lengths. The manifests
recorded `paired_schedule=true`, the same F10 training namespace
`F10_TRAIN_PAIRED`, the same seed base and stride, and the same curriculum and
opponent registry. Therefore paired exposure is **PASS** at the locked
schedule/contract level.

The locked F4 rollout adapter does not separately expose role-count and
end-reason counters. The artifacts record this limitation explicitly as
`role_and_end_reason: not separately exposed by the locked F4 rollout adapter`;
no invented role or end-reason values are reported here.

## Arm A Training

Arm A is the formal V2 control, input width 447. It was initialized from the
protected D0 checkpoint, trained for exactly 100,000 additional steps, and
ended at 1,400,000. Its formal training status, health, recovery, and sample
accounting all passed.

## Arm B Training

Arm B is C11 groupwise full-rank compact, input width 462 with 15 relational
coordinates. It was initialized from D0 with zero-padded new first-layer
columns and transferred Adam state, then trained for exactly 100,000 additional
steps. Its formal training status, health, recovery, and sample accounting all
passed.

## Arm C Training

Arm C is C9 R3-PCA compact, input width 463 with 16 relational coordinates. It
was initialized from D0 with zero-padded new first-layer columns and transferred
Adam state, then trained for exactly 100,000 additional steps. Its formal
training status, health, recovery, and sample accounting all passed.

## Milestone Evaluation

All four approved milestones were evaluated:

- 1,325,000;
- 1,350,000;
- 1,375,000;
- 1,400,000.

The evaluator completed all 16 pair records (four pairs per milestone), with
13 protocols and two paired seeds per pair. Each pair contained 504 games per
side. The total milestone evaluator wall time was approximately 6,607.1
seconds (1 hour 50 minutes).

`A_vs_D0` was retained as a diagnostic control. The required primary compact
comparisons were `C11_vs_V2`, `C9_vs_V2`, and `C11_vs_C9`; no D0 comparison was
used as a substitute for matched-V2 representation evidence.

## C11 vs V2

At the final 1.4M milestone, C11 showed strong gains in all six mixed cells,
but failed the M2 control. Values below are candidate-minus-V2 deltas; rank is
reported as average-rank improvement, where positive is better.

| Protocol | First-place delta | Rank improvement | Score-margin delta |
|---|---:|---:|---:|
| M7 | +0.250 | +0.667 | +5.021 |
| M8 | +0.104 | +0.479 | +1.938 |
| M9 | +0.208 | +0.771 | +4.479 |
| M10 | +0.146 | +0.812 | +4.438 |
| M11 | +0.271 | +1.000 | +4.000 |
| M12 | +0.292 | +1.042 | +5.646 |
| M1 control | +0.375 | +0.375 | +1.625 |
| M2 control | -0.125 | -0.500 | -3.750 |
| M3 control | +0.125 | +0.000 | -0.375 |
| M4 control | +0.167 | +0.188 | +1.125 |
| M13 control | +0.250 | +0.812 | +4.208 |

The mixed gate was 6/6 improvements and the NEW gate was 3/3, but M2 was
regressive on the locked control thresholds. Therefore C11 was not eligible.

## C9 vs V2

At the final 1.4M milestone, C9 also cleared the mixed improvement counts but
failed the M2 and M3 controls.

| Protocol | First-place delta | Rank improvement | Score-margin delta |
|---|---:|---:|---:|
| M7 | +0.125 | +0.354 | +3.083 |
| M8 | +0.104 | +0.396 | +1.729 |
| M9 | +0.146 | +0.562 | +2.917 |
| M10 | -0.042 | +0.229 | +1.250 |
| M11 | +0.062 | +0.562 | +1.854 |
| M12 | +0.125 | +0.500 | +2.708 |
| M1 control | +0.125 | +0.000 | +0.375 |
| M2 control | -0.125 | -0.750 | -8.000 |
| M3 control | -0.250 | -0.250 | -1.000 |
| M4 control | +0.042 | +0.062 | +0.417 |
| M13 control | +0.083 | +0.562 | +2.000 |

The mixed gate was 6/6 improvements and the NEW gate was 3/3, but M2 and M3
were not non-regressive. Therefore C9 was not eligible.

## C11 vs C9

The direct final-step C11-vs-C9 comparison was favorable to C11 in the mixed
table, but this comparison cannot replace the matched-V2 representation gate.

| Protocol | C11 first-place delta | C11 rank improvement | C11 score-margin delta |
|---|---:|---:|---:|
| M7 | +0.125 | +0.312 | +1.938 |
| M8 | +0.000 | +0.083 | +0.208 |
| M9 | +0.062 | +0.208 | +1.562 |
| M10 | +0.188 | +0.583 | +3.188 |
| M11 | +0.208 | +0.438 | +2.146 |
| M12 | +0.167 | +0.542 | +2.938 |

This direct result is diagnostic only. It does not override the failed C11
control gate or create a promotion candidate.

## Representation Gate

The complete milestone gate results were:

| Milestone | C11 status | C11 mixed / NEW | C11 failed controls | C9 status | C9 mixed / NEW | C9 failed controls |
|---:|---|---:|---|---|---:|---|
| 1.325M | `REPRESENTATION_FAIL` | 0/6, 0/3 | M1, M2 | `REPRESENTATION_FAIL` | 3/6, 2/3 | M1, M2 |
| 1.350M | `REPRESENTATION_FAIL` | 0/6, 0/3 | M2, M13 | `REPRESENTATION_FAIL` | 0/6, 0/3 | M1, M2, M13 |
| 1.375M | `REPRESENTATION_FAIL` | 5/6, 2/3 | M2, M13 | `REPRESENTATION_FAIL` | 5/6, 2/3 | M2, M3, M13 |
| 1.400M | `REPRESENTATION_FAIL` | 6/6, 3/3 | M2 | `REPRESENTATION_FAIL` | 6/6, 3/3 | M2, M3 |

Health, sample accounting, recovery and determinism checks were true in all
candidate gate records. The failures are therefore performance/control-gate
failures, not numerical or checkpoint-integrity failures.

## Candidate Selection

The locked selection artifact reports:

| Candidate | Selection |
|---|---|
| C11 | `NO_ELIGIBLE_MILESTONE` |
| C9 | `NO_ELIGIBLE_MILESTONE` |

No checkpoint was selected by cherry-picking an individual ecology or metric
cell. The latest 1.4M checkpoints are retained as local diagnostics only.

## Formal Holdout

The formal holdout trigger was not met:

| Candidate | H1-H13 status | Reason |
|---|---|---|
| C11 | `SKIPPED` | No milestone satisfied the complete representation gate |
| C9 | `SKIPPED` | No milestone satisfied the complete representation gate |

The formal holdout artifact is
`runs/ppo_baseline/stage_f11_compact_ablation/evaluations/formal_holdout/summary.json`.
No candidate received the required 3,000-game holdout against matched V2 and
fresh D0.

## Bootstrap Confidence Intervals

The required 500 seed-clustered bootstrap replicates belong to the formal
holdout and were not run because no candidate passed the representation gate.
Consequently, there are no formal H1-H13 point estimates or 95% confidence
intervals to report. The milestone JSON records retain their protocol-level
summary fields, but they must not be mislabeled as the skipped formal holdout.

## Formal Representation Gate

| Candidate | Result |
|---|---|
| C11 | `SKIPPED` - no representation-pass milestone |
| C9 | `SKIPPED` - no representation-pass milestone |

## Absolute Strength vs D0

The absolute-strength gate is downstream of formal representation PASS and was
not run for either compact candidate.

| Candidate | Result |
|---|---|
| C11 | `SKIPPED` |
| C9 | `SKIPPED` |

The milestone `A_vs_D0` records are diagnostic only and do not substitute for
the required candidate-vs-fresh-D0 formal holdout.

## Promotion Eligibility

Neither candidate is promotion eligible. Both fail the required representation
gate, and therefore did not reach formal holdout or absolute strength.

| Candidate | Promotion |
|---|---|
| C11 | `NOT ELIGIBLE` |
| C9 | `NOT ELIGIBLE` |

## Fixed-Prefix Diagnostics

The fixed-prefix diagnostic was run at final step 1,400,000 for both compact
arms using seed 135,000,000. Each comparison included D0, the step-matched V2
control, and the candidate over 50 public states.

| Candidate | States | Required models | Forbidden public fields | Status |
|---|---:|---|---|---|
| C11 | 50 | D0, V2, CANDIDATE | none | PASS |
| C9 | 50 | D0, V2, CANDIDATE | none | PASS |

This is a public-information and policy-coordinate diagnostic, not a
performance or promotion result.

## Recovery

Controlled formal save/reload validation passed for A, B and C. Candidate smoke
recovery passed for B and C. The checks covered model parameters, Adam
optimizer state, global environment step, RNG, F4 collector/scheduler state,
sample accounting, arm identity, and checkpoint envelope protocol.

## Determinism

Both the smoke and formal scheduler determinism artifacts report `PASS`:

- `formal_determinism.json`: `resume_continuity=true`, `determinism=true`;
- `smoke_determinism.json`: `resume_continuity=true`, `determinism=true`.

The recorded formal scheduler digests were stable (`full_digest` and restored
continuation digest), and the independent same-process and cross-process replay
checks below also passed.

## Public Information Audit

The F11 preflight passed the action/observation schema and frozen public
opponent checks. The fixed-prefix artifacts contained no forbidden observation
fields: no secret VP, VP-chip total, hidden plantation order, future RNG state,
hidden deck, future role/action, or terminal-outcome leakage.

The visibility and candidate observation tests passed. The normal observation
path remains based on the rules-visible observation boundary; omniscient/debug
state is not used by the candidate encoders.

## Checkpoint Hashes

All approved F11 milestone checkpoints were created and hashed after training.

| Arm | 1.325M | 1.350M | 1.375M | 1.400M |
|---|---|---|---|---|
| A / V2 | `2014D5D00A0449CD8D3A7BDEAE776AC3A25395E7D4C11952EDF02D21CFB5419F` | `ED7BD4E73F0CB31597F00836ACD629990D4B74BA8291FCB6AC6EA600B33DBBF1` | `F03120D53F6DD2BA2492C13689229D02EEEB3EB22A74963279CAD5E3DDFC36A1` | `75C1CC5B65131BF99E110A052864C856A682CA44722DE9C752265A55E70091EB` |
| B / C11 | `E2885B2406DE7CE7F936E2982366C701592BFCF0E2089C0C548BC65DC18FAED3` | `B7BBA1EDFC94FB143D57C40176D5B267926B9C06DF9A7475C76C48788E6E7A02` | `39CEAFA15F4D1E73B5DC5080174992C17ADD62079372F5E1E0CB58BB0B035675` | `AB47F4F128E3A493F6391515AF11122887F9CA3847B149C18779E4D4A26B0CA3` |
| C / C9 | `8EB4303A38E989A24633BC874A5E6936BE1B477BCCDB8980C94C7FE2C593F137` | `EBE6D464BAC6DFAEAD3E69751D5600E5878266608BA67253F3BE5BED3E542F1E` | `1A1452DA7A2CA5FB4D8587C7ABB8496BC11FEE765FA42EE17BB3839C97387151` | `BF562290DB816851C68F03E99ADF3717579EF7984544E74C397942AFA211F5D2` |

The formal final-checkpoint hashes are also present in each arm summary and
were independently recomputed with SHA-256.

## Final Champion Decision

```text
CHAMPION: KEEP D0
FORMAL OBSERVATION BASELINE: KEEP V2
PROMOTION: NONE
```

No compact checkpoint is recommended for promotion. `main` was not modified,
no release tag was created, and no protected reference was overwritten.

## Next Experiment

Because both compact arms failed the complete representation gate:

```text
OPTIMIZATION_CREDIT_DIAGNOSTIC
```

The compact line should stop under the current authorization. The next
experiment must be separately authorized and should diagnose optimization or
credit-assignment behavior. It must not extend the F11 budget, add another
compact variant, enlarge the network, change the reward, retune the curriculum,
or change the opponent registry without a new contract.

## Validation

| Command / check | Result |
|---|---|
| `python -m pytest -q` | PASS - 261 passed |
| Targeted visibility/F6/F11 tests | PASS - 9 passed |
| `ruff check src tests scripts validation` | PASS |
| `ruff format --check` on five F11 files | PASS - all formatted |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python -m mypy src` | PASS - no issues in 64 source files |
| `python scripts/play_random_games.py --games 10 --seed 0` | PASS - 2,570 decisions and same-process replay |
| `python scripts/validate_cross_process_replay.py --games 2 --seed 0` | PASS - 4 configurations, 1,095 decisions |
| F11 contract/preflight for A/B/C | PASS |
| D0/V2/V3 protected hashes | PASS |
| Frozen expert registry hash | PASS |
| 16 milestone pair evaluations | PASS - all completed |
| Formal holdout trigger | PASS - correctly skipped with no eligible candidate |
| Fixed-prefix public diagnostics | PASS - 50 states per candidate, no forbidden fields |

No production rule code changed, so a new 1,000-game rule rollout was not
required; the F9 1,000-game rule and replay evidence remains the carried-forward
rule gate. The 10-game F11 smoke and both replay validations passed.

## Git Handoff

Implementation commits:

- `35592af5a4e7044c6d9596f6423afe61f8df4ce1` - `feat: add Stage F11 compact PPO execution workflow`
- `dfb896e69895992963a8007151fe04a85e8fbd13` - `fix: complete Stage F11 post-evaluation diagnostics`
- the report commit is created after this final report and validation review.

The large local `runs/` training/evaluation artifacts remain ignored and were
not staged. Historical prompt files under `prompts/07` through `prompts/32`
were preserved and were not staged or deleted. Prompt 32 is already at its
required archive path:
`prompts/32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md`.

Prompt archive used:
`prompts/32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md`

Report archive:
`reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md`
