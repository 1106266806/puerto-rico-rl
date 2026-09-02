# Stage F7 Final Controlled V2 vs V3 PPO Ablation Report

Date: 2026-09-02
Prompt: `prompts/25_STAGE_F7_FINAL_CONTINUATION_V2_VS_V3_PPO_TRAINING_PROMPT.md`
Branch: `training/stage-f7-final-v2-v3-ppo`
Protocol: `ppo_stage_f7_controlled_v2_v3_ablation_v1`

## Executive Decision

**Outcome D — V3 is below the step-matched V2 control.**

The formal experiment completed for both arms from the official D0 parent at global step 1,300,000 to global step 1,400,000. Both arms passed health, checkpoint, recovery, scheduler, sample-floor, replay, and information-boundary checks. However, V3 produced zero practical improvements in all six mixed representation cells (M7–M12) at every milestone, and it also failed the control-ecology comparison against the matched V2 arm.

Decision:

- Do not promote the V3 policy.
- Do not promote the V3 representation as a successful F7 policy improvement.
- Keep the fresh D0 checkpoint as the champion baseline for the next experiment.
- Formal H1–H13 holdout, fixed-prefix comparison, candidate materialization, and battle reports were skipped because the Prompt 25 rule requires `NO_V3_CANDIDATE` before those stages.

The machine-readable selection artifact is:

`runs/ppo_baseline/stage_f7_v2_v3_ablation/candidate_selection/candidate_selection.json`

It records `status=NO_V3_CANDIDATE`, `outcome_category=D`, and `model_promotion=NO`.

## F7.1 Performance Readiness Carried Forward

Report 27 established `F7_PERFORMANCE_READY` for the R2/R3/R4 encoder optimization. Its full benchmark was not repeated. The carried-forward results were:

| Benchmark | Ratio / result |
|---|---:|
| B1 | 1.434416x |
| B2 | 1.443788x |
| B3 | 1.435873x |
| Aggregate | 1.436250x |
| Frozen semantic comparison | 6,763 records, PASS |

The carried-forward report is `reports/27_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_REPORT.md`.

## Lightweight Performance Recheck

The Prompt 25 paired check used the same process, batch size 4, 500 deterministic SHA-sorted states, 200 warmups, three alternating V2/V3 repetitions, and median timing. The median V3/V2 batch ratio was **1.496306x**, below the 1.80x stop threshold. The three ratios were 1.496306x, 1.566361x, and 1.485590x. The lightweight performance gate passed.

The final 1,000-state preflight also reported a batch ratio of 1.581858x and passed.

## Process Gate

The pre-training process gate passed before smoke and formal PPO execution:

- no duplicate trainer process;
- no unrelated external Python training process;
- no stale F7 trainer process;
- no PPO execution was started before the gate completed.

The final process check after validation found no residual `python` or `python3` process.

## Experimental Isolation Audit

The two arms were run serially in the locked order `V2_CONTROL` then `V3_CANDIDATE`. The only intended experimental difference was observation representation:

- V2: formal Observation v2, 447 input dimensions;
- V3: V2 plus R2/R3/R4, 464 input dimensions, adding 17 dimensions.

The arms shared the D0 parent, reward (`terminal_rank`), network shape (128-128 ReLU), Adam/PPO settings, curriculum, frozen opponent registry, seat schedule, seed namespaces, and 100,000-step formal budget. No code or UI source file was modified during this task. No new frozen opponent snapshot was created.

Frozen expert registry hash: `86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118`.

The experiment manifest was finalized at:

`runs/ppo_baseline/stage_f7_v2_v3_ablation/experiment_manifest.json`

## D0 Parent

Both arms used the official D0 parent:

`runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt`

| Field | Value |
|---|---|
| ID | D0 |
| Global step | 1,300,000 |
| SHA-256 | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |

## V2/V3 Initialization Equivalence

V2 was initialized as the control from D0. V3 copied the first 447 D0 input columns, initialized the additional 17 columns to zero, and transferred the optimizer state with zero-padded moments for the new columns.

The 1,000-state final preflight passed all initialization checks:

- V2 dimensions: 447;
- V3 dimensions: 464;
- logits maximum absolute delta: 0.0;
- value maximum absolute delta: 0.0;
- masked-probability maximum absolute delta: 0.0;
- deterministic argmax mismatches: 0;
- initial-equivalence status: PASS.

## Smoke V2

V2 completed the required 4,096 environment-step smoke run from 1,300,000 to 1,304,096, with 643 PPO updates. Losses, entropy, gradient norm, masks, and checkpoints were finite; NaN, Inf, illegal-action, and empty-mask counters were all zero.

Smoke checkpoint SHA-256:

`runs/ppo_baseline/stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001304096.pt`
`31660B3EBC45D98D96355D952E77853F7089133FC1CA82176B798EDD4A3621CA`

## Smoke V3

V3 completed the required 4,096 environment-step smoke run from 1,300,000 to 1,304,096, with 643 PPO updates. The V3 candidate identifier was `observation-v3-candidate-r2r3r4-v1`. Losses, entropy, gradient norm, masks, and checkpoints were finite; NaN, Inf, illegal-action, and empty-mask counters were all zero.

Smoke checkpoint SHA-256:

`runs/ppo_baseline/stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001304096.pt`
`B004CB710A1510D6613E14605C04D9D0255968316B432709318F6014893A99BA`

## Training Order

The formal runs were serial and completed in the required order:

1. V2 control: 100,000 additional environment steps, 1,300,000 → 1,400,000.
2. V3 candidate: 100,000 additional environment steps, 1,300,000 → 1,400,000.

Each arm reached update 693 at global step 1,400,000. Recovery continuations of 15,000 steps also passed for both arms, reaching global step 1,319,096 with update 651.

Recovery summaries:

- `runs/ppo_baseline/stage_f7_v2_v3_ablation/recovery/v2/v2/summary.json`
- `runs/ppo_baseline/stage_f7_v2_v3_ablation/recovery/v3/v3/summary.json`

## Training Fairness

The formal comparison kept fixed:

- D0 parent checkpoint and parent hash;
- reward and policy architecture;
- optimizer and PPO hyperparameters;
- 25/20/35/10/10 target mix and 20/15/30/5/5 minimum floors in the protocol's Anchor / Strategic / Mixed / Expert / Conversion order;
- opponent registry and frozen checkpoint hashes;
- seed namespaces, learner-seat rotation, and milestone schedule;
- 100,000 formal environment steps per arm.

Only the 447-dimensional versus 464-dimensional observation representation changed.

## V2 Training Health

V2 completed with `training_status=COMPLETE`, final global step 1,400,000, update 693, and checkpoint SHA-256:

`353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475`

All formal health counters were zero. The final sample shares were:

| Bucket | Final share | Target | Floor |
|---|---:|---:|---:|
| Anchor historical | 0.23902 | 0.25 | 0.20 |
| Conversion challenge | 0.10065 | 0.10 | 0.05 |
| Expert control | 0.09647 | 0.10 | 0.05 |
| Mixed strategic expert | 0.35458 | 0.35 | 0.30 |
| Strategic dual | 0.20928 | 0.20 | 0.15 |

The V2 sample-floor and scheduler/resume determinism checks passed.

## V3 Training Health

V3 completed with `training_status=COMPLETE`, final global step 1,400,000, update 693, candidate identifier `observation-v3-candidate-r2r3r4-v1`, and checkpoint SHA-256:

`A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6`

All formal health counters were zero. The final sample shares were:

| Bucket | Final share | Target | Floor |
|---|---:|---:|---:|
| Anchor historical | 0.23857 | 0.25 | 0.20 |
| Conversion challenge | 0.10039 | 0.10 | 0.05 |
| Expert control | 0.10521 | 0.10 | 0.05 |
| Mixed strategic expert | 0.34892 | 0.35 | 0.30 |
| Strategic dual | 0.20691 | 0.20 | 0.15 |

The V3 sample-floor and scheduler/resume determinism checks passed.

## V2 Milestones

The V2 formal metrics remained finite and all health counters stayed at zero:

| Global step | PPO update | Return | Mean episode length | Entropy | Approx. KL | Grad norm | Sample shares A/C/E/M/S |
|---:|---:|---:|---:|---:|---:|---:|---|
| 1,325,000 | 654 | -0.3333 | 261.5 | 0.1147 | -0.000052 | 0.1823 | 0.25236 / 0.15292 / 0.08572 / 0.33676 / 0.17224 |
| 1,350,000 | 667 | 0.0833 | 296.5 | 0.1501 | -0.000260 | 0.2259 | 0.24556 / 0.11542 / 0.08992 / 0.33364 / 0.21546 |
| 1,375,000 | 680 | -0.1667 | 242.5 | 0.1798 | 0.000026 | 0.2204 | 0.24297 / 0.10519 / 0.09569 / 0.36177 / 0.19437 |
| 1,400,000 | 693 | 0.3333 | 283.0 | 0.1315 | 0.000247 | 0.2363 | 0.23902 / 0.10065 / 0.09647 / 0.35458 / 0.20928 |

The share order in this table is Anchor / Conversion / Expert / Mixed / Strategic.

## V3 Milestones

The V3 formal metrics remained finite and all health counters stayed at zero:

| Global step | PPO update | Return | Mean episode length | Entropy | Approx. KL | Grad norm | Sample shares A/C/E/M/S |
|---:|---:|---:|---:|---:|---:|---:|---|
| 1,325,000 | 654 | -0.3333 | 252.0 | 0.1248 | 0.000324 | 0.1698 | 0.24108 / 0.08392 / 0.08148 / 0.35272 / 0.24080 |
| 1,350,000 | 667 | -0.3333 | 233.0 | 0.1654 | -0.000015 | 0.2760 | 0.23182 / 0.12110 / 0.09276 / 0.34994 / 0.20438 |
| 1,375,000 | 680 | 0.3333 | 261.0 | 0.1278 | 0.000098 | 0.2316 | 0.23212 / 0.10632 / 0.11423 / 0.35492 / 0.19241 |
| 1,400,000 | 693 | -0.1111 | 301.7 | 0.1799 | -0.000008 | 0.1353 | 0.23857 / 0.10039 / 0.10521 / 0.34892 / 0.20691 |

## M1–M13

Each milestone evaluated all thirteen protocols with seeds `111000000` and `111000001`, 100 seed-clustered bootstrap replicates, and 48 games per protocol record. The protocol definitions were:

| Protocols | Composition |
|---|---|
| M1 RRR | RRR retention control |
| M2 SSS | SSS retention control |
| M3 D0^3 | Three D0 opponents |
| M4 ABC | A/B/C historical control |
| M5 | S_OLD + D0 + A |
| M6 | S_NEW + D0 + A |
| M7 | S_OLD + SLD_v3 + QB_v3 |
| M8 | S_NEW + SLD_v3 + QB_v3 |
| M9 | S_OLD + QB_v3 + HHE_v3 |
| M10 | S_NEW + QB_v3 + HHE_v3 |
| M11 | S_OLD + SLD_v3 + HHE_v3 |
| M12 | S_NEW + SLD_v3 + HHE_v3 |
| M13 | SLD_v3 + QB_v3 + HHE_v3 |

Gate summary across all four milestones:

| Milestone | V2 vs D0 mixed/new practical | V3 vs D0 mixed/new practical | V3 vs matched V2 mixed/new practical |
|---:|---:|---:|---:|
| 1,325,000 | 1/0 | 0/0 | 0/0 |
| 1,350,000 | 0/0 | 0/0 | 0/0 |
| 1,375,000 | 1/0 | 0/0 | 0/0 |
| 1,400,000 | 3/2 | 0/0 | 0/0 |

All three comparison families had `layer1_pass=false`, `strength_pass=false`, and `hard_pass=false` at every recorded milestone. Operational health, recovery, determinism, public-information, and sample-floor guards remained passing.

## V3 vs V2

At the final matched milestone (1,400,000), the V3 minus V2 deltas were:

| Protocol | First-place delta | Average-rank improvement | Score-margin delta |
|---|---:|---:|---:|
| M1 RRR | -0.1250 | -0.1250 | 0.0000 |
| M2 SSS | -0.2500 | -1.1250 | -15.3750 |
| M3 D0^3 | +0.2500 | +0.2500 | +0.5000 |
| M4 ABC | -0.0833 | -0.0833 | -0.2083 |
| M5 | +0.0417 | -0.2708 | +0.4375 |
| M6 | +0.0208 | -0.3125 | +2.6667 |
| M7 | -0.0625 | -0.3542 | -3.1667 |
| M8 | -0.1458 | -0.6250 | -5.2500 |
| M9 | -0.1875 | -0.6875 | -3.6042 |
| M10 | -0.2500 | -0.7292 | -5.2500 |
| M11 | -0.1250 | -0.7500 | -9.8125 |
| M12 | -0.0833 | -0.7500 | -6.8125 |
| M13 | -0.2292 | -0.7708 | -7.7292 |

The six mixed representation cells M7–M12 had zero practical improvements at all four milestones. At 1,400,000, M3 was positive, but M1, M2, M4, and M13 failed the required control ecology checks, so this isolated positive cell cannot qualify V3.

Full raw and summarized records are under:

`runs/ppo_baseline/stage_f7_v2_v3_ablation/v3/milestone_eval/final_v3_vs_v2/`

## V2 vs D0

V2 was a valid control arm and completed training without health or integrity failures. At 1,400,000, selected V2 minus D0 deltas were:

| Protocol | First-place delta | Average-rank improvement | Score-margin delta |
|---|---:|---:|---:|
| M1 RRR | +0.1250 | +0.1250 | +1.0000 |
| M2 SSS | +0.2500 | +0.7500 | +7.7500 |
| M3 D0^3 | +0.3750 | +1.1250 | +2.6250 |
| M4 ABC | 0.0000 | 0.0000 | 0.0000 |
| M13 | +0.2292 | +0.7083 | +6.2292 |

V2 reached 3/6 practical mixed cells and 2/3 practical new mixed cells at the final milestone, but the overall prescribed M1–M13 gate still failed because the role/SSS/strategic conditions were not all satisfied. This control result is used as context, not as a reason to relax the V3 promotion gate.

Full records are under:

`runs/ppo_baseline/stage_f7_v2_v3_ablation/v2/milestone_eval/final_v2_vs_d0/`

## V3 vs D0

At 1,400,000, selected V3 minus D0 deltas were:

| Protocol | First-place delta | Average-rank improvement | Score-margin delta |
|---|---:|---:|---:|
| M1 RRR | 0.0000 | 0.0000 | +1.0000 |
| M2 SSS | 0.0000 | -0.3750 | -7.6250 |
| M3 D0^3 | +0.6250 | +1.3750 | +3.1250 |
| M4 ABC | -0.0833 | -0.0833 | -0.2083 |
| M7 | -0.0833 | -0.6250 | -4.3958 |
| M8 | -0.1042 | -0.6667 | -5.9375 |
| M9 | -0.1042 | -0.5833 | -3.5833 |
| M10 | -0.2083 | -0.7083 | -4.2292 |
| M11 | -0.2708 | -0.9583 | -8.7292 |
| M12 | -0.1875 | -0.9583 | -7.9583 |
| M13 | 0.0000 | -0.0625 | -1.5000 |

V3 reached 0/6 practical mixed cells and 0/3 practical new mixed cells at every milestone. It therefore failed the absolute-strength comparison against fresh D0.

Full records are under:

`runs/ppo_baseline/stage_f7_v2_v3_ablation/v3/milestone_eval/final_v3_vs_d0/`

## Conversion Diagnostics

At the final matched milestone, V3 showed a higher conversion-rate delta in M1 RRR (+0.0812) and M2 SSS (+0.0268), but this did not translate into the required outcome improvements. In the mixed representation cells, conversion deltas were negative: M7 -0.0034, M8 -0.0399, M9 -0.0036, M10 -0.0271, M11 -0.0180, and M12 -0.0244.

The mixed-cell outcome declines were accompanied by lower shipping conversion, including shipping-VP deltas of -4.3750 (M7), -6.0833 (M8), -4.7917 (M9), -5.6667 (M10), -6.8542 (M11), and -5.8750 (M12). These are descriptive diagnostics from the frozen evaluation tables, not causal claims.

The V3-vs-V2 role-distribution L1 diagnostics were computed and retained in the raw JSON. They were not converted into an additional promotion criterion beyond the Prompt 25 gate.

## V3 Feature Usage

The feature-usage audit used all 6,763 frozen public F5 records and encoded a `[6763, 464]` V3 matrix. All three feature groups were active at every formal V3 checkpoint:

| Group | Dimensions | Non-degenerate dimensions | Variance mean | Final first-layer weight norm | Final diagnostic gradient norm |
|---|---:|---:|---:|---:|---:|
| R2 next-round control | 4 | 4 | 0.081685 | 0.372224 | 1.728126 |
| R3 role beneficiary | 7 | 6 | 0.064493 | 0.838024 | 0.583031 |
| R4 public threat | 6 | 6 | 0.149083 | 0.619919 | 1.285950 |

R3 contains one zero-variance dimension, but the group-level audit remains active (6/7 non-degenerate dimensions, non-zero weights and probe gradients). The gradient values are a declared diagnostic probe—mean selected legal-action logit plus mean value over 500 frozen public states—not persisted PPO per-update gradients and not an independent promotion gate.

Artifact:

`runs/ppo_baseline/stage_f7_v2_v3_ablation/feature_usage/summary.json`

## Candidate Selection

Candidate selection used all four formal milestones without preferring the latest step. No milestone simultaneously passed the representation gate and absolute-strength gate:

| Global step | Representation gate | Mixed practical | New practical | Absolute-strength gate | Eligible |
|---:|---|---:|---:|---|---|
| 1,325,000 | FAIL | 0/6 | 0/3 | FAIL | NO |
| 1,350,000 | FAIL | 0/6 | 0/3 | FAIL | NO |
| 1,375,000 | FAIL | 0/6 | 0/3 | FAIL | NO |
| 1,400,000 | FAIL | 0/6 | 0/3 | FAIL | NO |

The selected champion is fresh D0 at global step 1,300,000. No candidate checkpoint was materialized.

## Fixed-Prefix Comparison

**SKIPPED — `NO_V3_CANDIDATE`.**

The fixed-prefix comparison is only run after a V3 checkpoint is eligible. Running it would not change the failed candidate decision and would violate the Prompt 25 conditional execution rule.

## Formal H1–H13

**SKIPPED — `NO_V3_CANDIDATE`.**

The formal holdout budget was not consumed because no V3 milestone passed the representation and absolute-strength gates. Consequently, no H1–H13 holdout result or battle report is claimed.

## Representation Gate

**FAIL.** V3 did not demonstrate the required matched-V2 representation improvement. The six mixed cells M7–M12 had 0/6 practical improvements at every milestone, the M8/M10/M12 new-cell requirement was not met, and the control ecology requirement failed.

The feature-usage audit proves that R2/R3/R4 were encoded and reached the network; it does not override the policy-performance gate.

## Absolute Strength Gate

**FAIL.** V3 did not retain the required RRR/SSS/ABC controls and did not produce practical improvement over fresh D0 in the mixed cells. V3's D0 comparison had 0/6 mixed practical cells and 0/3 new mixed practical cells at every milestone.

## Promotion Decision

**NO PROMOTION.**

The V3 representation and policy are not promoted. The fresh D0 checkpoint remains the champion for the next controlled experiment.

## Outcome A/B/C/D

The experiment is classified as **Outcome D**:

> V3 is below the matched V2 control.

This is stronger than a simple D0-strength failure: the candidate also failed the primary representation comparison. There is therefore no basis to retain V3 as a promoted policy or as a qualified representation candidate.

## Validation

The required engineering and protocol checks completed as follows:

| Command / check | Result |
|---|---|
| `python -m pytest -q` | PASS — 226 passed in 54.63s |
| `ruff check src tests scripts validation` | PASS |
| `python -m compileall -q src scripts tests validation` | PASS |
| Targeted strict mypy over 9 F7/F6/encoder/benchmark/performance files | PASS — no issues in 9 source files |
| `python scripts/play_random_games.py --games 1000 --seed 0` | PASS — 269,603 decisions |
| `python scripts/validate_cross_process_replay.py --games 5 --seed 7000` | PASS — 10 configurations, 2,703 decisions, SHA-256 digest |
| `python scripts/validate_stage_f7_preflight.py --limit 1000 ...` | PASS — semantic, public digest, initial equivalence, seat rotation, contract, and frozen-opponent checks |
| 1,000-state preflight details | 997 unique state hashes; 1,000 semantic checks; 64 states × 4 viewers seat rotation |
| V2/V3 checkpoint save-load and 15,000-step recovery | PASS |
| Scheduler sample floors and resume determinism | PASS for V2 and V3 |
| `python scripts/benchmark_env.py --games 100` | PASS — 126.30 games/s, 33,110.86 decisions/s, mean 262.15 decisions/game, p50 0.007680s, p95 0.010297s |
| Benchmark RSS | Not available because `psutil` is not installed; no benchmark correctness failure |
| Battle replay | Not run; correctly skipped with formal H1–H13 because `NO_V3_CANDIDATE` |

The preflight and replay checks found no hidden-information exposure, empty legal mask, illegal action, NaN/Inf, replay divergence, or seat-rotation failure.

## Git Handoff

- Current branch: `training/stage-f7-final-v2-v3-ppo`.
- `main` was not modified, merged, rebased, pushed, or tagged.
- No source code, tests, or UI files were modified in this continuation.
- The only tracked change for this handoff is this Report 28 archive file.
- The ignored PPO runs, checkpoints, evaluator outputs, feature audit, candidate-selection artifact, and final manifest remain available locally and were not added to Git.
- Existing untracked historical prompt files `prompts/07` through `prompts/25` were preserved and intentionally not staged or deleted.
- A normal push to `origin/training/stage-f7-final-v2-v3-ppo` was attempted once but failed to connect to GitHub on port 443; no force push or retry was performed.
- The final commit is created only after the report diff and staged diff are inspected.

## Next Recommendation

Keep D0 as the champion and start any next representation experiment from the D0 parent with a new explicitly isolated hypothesis. The current evidence points to a mixed-ecology performance regression despite active R2/R3/R4 feature pathways; further training of this exact V3 candidate should not be treated as a promotion path without a new diagnosis and a new gate definition approved by the user.

## Archive Paths

- Executed Prompt: `prompts/25_STAGE_F7_FINAL_CONTINUATION_V2_VS_V3_PPO_TRAINING_PROMPT.md` (already archived; not duplicated).
- New Report: `reports/28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md`.
