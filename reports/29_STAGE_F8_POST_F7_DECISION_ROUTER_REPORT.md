# Stage F.8 — Post-F7 Decision Router and Next-Experiment Report

Date: 2026-09-03

Executed Prompt: `prompts/26_STAGE_F8_POST_F7_DECISION_ROUTER_AND_NEXT_EXPERIMENT_PROMPT.md`

F7 source report: `reports/28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md`

This stage is a read-only decision and diagnostic stage. No PPO update, new
training budget, new checkpoint, model promotion, or curriculum change was
performed.

## Executive Decision

F7 routes unambiguously to **Outcome D**: V3 is worse than the matched V2
control and was not supported by either the representation gate or the
absolute-strength gate. The only selected next experiment is:

```text
D_V3_INTERFERENCE_DIAGNOSTIC
```

The current policy recommendation is **return to V2 for PPO use**, retain all
V3/F6/F7 artifacts for research diagnosis, and keep D0 as the official
champion. F8 does not authorize PPO training.

The primary diagnostic classification is **REDUNDANCY_INTERFERENCE** with
medium-low confidence. The classification is a measured hypothesis, not a
causal claim: the frozen relational inputs contain near-perfect R2
redundancy and one constant R3 dimension, while V3 also shows worse fixed
public-state value calibration and large policy divergence on high-signal
states.

## F7 Completion Gate

The required final report was found at:

```text
reports/28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md
```

F7 is complete for its authorized scope:

- Both V2 and V3 completed the authorized 1.3M → 1.4M continuation.
- M1–M13 were evaluated at 1.325M, 1.350M, 1.375M, and 1.400M.
- Training health, sample accounting, recovery, determinism, and public-information checks passed.
- F7.1 performance readiness passed before the continuation.
- Formal H1–H13 holdout and battle-report generation were correctly skipped after candidate selection returned `NO_V3_CANDIDATE`; this is not treated as an incomplete arm.

The F8 input gate therefore passes: the final report exists, the two arms
reached the authorized budget, and the candidate-selection artifact is
consistent with the report.

## F7 Final Outcome

| Field | F7 result |
|---|---|
| Outcome | `D` — V3 worse than matched V2 |
| Representation decision | `REJECTED` (source status: `NOT_SUPPORTED_BY_REPRESENTATION_GATE`) |
| Representation Gate | `FAIL` |
| Absolute Strength Gate | `FAIL` |
| Promotion | `NO` |
| Candidate-selection status | `NO_V3_CANDIDATE` |
| Eligible V3 milestones | None |
| Official champion | Fresh D0 at global step 1.3M |

The candidate-selection reason is: no milestone passed the representation core
/ control-ecology gate and the absolute-strength gate simultaneously.

## Representation Result

V3’s R2/R3/R4 pathways are active, so the result is not explained by a simple
`FEATURE_UNUSED` finding:

- R2, R3, and R4 were `ACTIVE` at all four F7 checkpoints.
- F7 mixed-table practical improvement count was 0/6 at every milestone.
- V3 was below V2 in all six M7–M12 cells at the final checkpoint, and the
  matched deficit was already present at the first measured 1.325M point.
- One R3 input dimension is constant in the frozen 17-dimensional probe.
- R2 contains two nearly identical dimensions and a third highly correlated
  control-risk dimension; see the covariance audit below.

Therefore, the relational summaries were readable by the network but did not
transfer into a better PPO policy under the controlled F7 protocol.

## Promotion Result

`NO PROMOTION`.

V3 remains a rejected research artifact, not a PPO candidate. No V3 formal
holdout was run after the `NO_V3_CANDIDATE` decision. No F6 or F7 evidence was
deleted or overwritten.

## Official Champion

| Label | Checkpoint | SHA-256 |
|---|---|---|
| D0 fresh champion, global 1.3M | `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt` | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| Matched V2 control, global 1.4M | `runs/ppo_baseline/stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt` | `353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475` |
| V3 best/final, global 1.4M | `runs/ppo_baseline/stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001400000.pt` | `A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6` |

D0 remains the official champion. V2 remains the formal observation baseline
for subsequent PPO use. The V3 checkpoint is retained for diagnosis only.

## Learning Curves

The complete local diagnostic is in
`runs/strategy_diagnostics/stage_f8/learning_curves/summary.json`. All
reported deltas below use `V3 - comparator`; positive rank improvement means
better rank performance.

### Training health: early / mid / late

Early = 1.325M, mid = 1.375M, late = 1.400M. `explained_variance` was not
persisted in the F7 aggregate metrics.

| Arm / point | Policy loss | Value loss | Entropy | Approx. KL | Clip fraction | Grad norm |
|---|---:|---:|---:|---:|---:|---:|
| V2 early | -0.000949 | 0.004240 | 0.114737 | -0.000052 | 0.000000 | 0.182287 |
| V2 mid | -0.001830 | 0.004404 | 0.179777 | 0.000026 | 0.000590 | 0.220383 |
| V2 late | -0.000399 | 0.014091 | 0.131453 | 0.000247 | 0.000000 | 0.236349 |
| V3 early | -0.001591 | 0.009291 | 0.124752 | 0.000324 | 0.004127 | 0.169753 |
| V3 mid | -0.000276 | 0.009011 | 0.127770 | 0.000098 | 0.000000 | 0.231639 |
| V3 late | -0.000927 | 0.012914 | 0.179948 | -0.000008 | 0.000000 | 0.135266 |

Both arms had finite aggregate metrics and zero NaN, Inf, illegal-action, and
empty-mask failures at all four milestones. V3’s raw return/entropy values
fluctuate, so the overall raw curve is classified as `MIXED`; this does not
justify calling the run overtrained or undertrained.

### Matched M7–M12 curve

| Global step | Avg. rank Δ | Avg. score-margin Δ | Avg. score Δ | Shipping VP Δ | Trading income Δ | Practical improvement |
|---:|---:|---:|---:|---:|---:|---:|
| 1,325,000 | -0.4444 | -2.6701 | -4.8125 | -1.5208 | -1.3090 | 0 / 6 |
| 1,350,000 | -0.3785 | -3.6354 | -3.7014 | -3.7326 | +0.0139 | 0 / 6 |
| 1,375,000 | -0.5069 | -4.9306 | -7.0069 | -3.5938 | -1.4097 | 0 / 6 |
| 1,400,000 | -0.6493 | -5.6493 | -9.5590 | -5.6076 | -1.6910 | 0 / 6 |

V2/V3 first separate at the first available matched point, 1.325M. The
M7–M12 deficit stays negative through 1.4M; there is no late reversal. This
rules out blind budget extension as the next action.

## V2 vs V3 Ecology Breakdown

Final 1.4M milestone; every delta is `V3 - V2`.

| Protocol | Avg. rank Δ | First-place Δ | Score-margin Δ | Shipping VP Δ | Trading income Δ |
|---|---:|---:|---:|---:|---:|
| M1 RRR | -0.1250 | -0.1250 | 0.0000 | -5.6250 | +1.2500 |
| M2 SSS | -1.1250 | -0.2500 | -15.3750 | -6.6250 | -8.1250 |
| M3 D0 triple | +0.2500 | +0.2500 | +0.5000 | 0.0000 | 0.0000 |
| M4 ABC | -0.0833 | -0.0833 | -0.2083 | +0.1667 | -0.1042 |
| M7 OLD+SLD+QB | -0.3542 | -0.0625 | -3.1667 | -4.3750 | -0.6458 |
| M8 NEW+SLD+QB | -0.6250 | -0.1458 | -5.2500 | -6.0833 | -1.9583 |
| M9 OLD+QB+HHE | -0.6875 | -0.1875 | -3.6042 | -4.7917 | -2.5417 |
| M10 NEW+QB+HHE | -0.7292 | -0.2500 | -5.2500 | -5.6667 | -3.0417 |
| M11 OLD+SLD+HHE | -0.7500 | -0.1250 | -9.8125 | -6.8542 | -1.1042 |
| M12 NEW+SLD+HHE | -0.7500 | -0.0833 | -6.8125 | -5.8750 | -0.8542 |
| M13 expert triple | -0.7708 | -0.2292 | -7.7292 | -2.9583 | -1.4375 |

The dominant policy deficit is broad mixed-table degradation, with a severe
SSS control loss and a large expert-triple loss. The shipping and trading
columns are outcome diagnostics, not proof that one single economic action
caused the policy regression.

## V3 vs D0 Ecology Breakdown

Final 1.4M milestone; every delta is `V3 - D0`.

| Protocol | Avg. rank Δ | First-place Δ | Score-margin Δ | Shipping VP Δ | Trading income Δ |
|---|---:|---:|---:|---:|---:|
| M1 RRR | 0.0000 | 0.0000 | +1.0000 | -2.5000 | -0.1250 |
| M2 SSS | -0.3750 | 0.0000 | -7.6250 | -5.2500 | -4.2500 |
| M3 D0 triple | +1.3750 | +0.6250 | +3.1250 | 0.0000 | 0.0000 |
| M4 ABC | -0.0833 | -0.0833 | -0.2083 | +0.3958 | -0.1042 |
| M7 OLD+SLD+QB | -0.6250 | -0.0833 | -4.3958 | -2.4583 | -4.6250 |
| M8 NEW+SLD+QB | -0.6667 | -0.1042 | -5.9375 | -5.3958 | -6.4167 |
| M9 OLD+QB+HHE | -0.5833 | -0.1042 | -3.5833 | -1.0625 | -4.3125 |
| M10 NEW+QB+HHE | -0.7083 | -0.2083 | -4.2292 | -1.6667 | -5.7083 |
| M11 OLD+SLD+HHE | -0.9583 | -0.2708 | -8.7292 | -5.1458 | -4.3542 |
| M12 NEW+SLD+HHE | -0.9583 | -0.1875 | -7.9583 | -4.7083 | -3.4167 |
| M13 expert triple | -0.0625 | 0.0000 | -1.5000 | -1.0208 | -3.4375 |

V3 is not a replacement for D0. Its positive M3 result does not offset the
mixed and control-ecology deficits.

## V3 Feature Usage

Read-only extraction is in
`runs/strategy_diagnostics/stage_f8/feature_usage/summary.json`; the source
F7 audit is `runs/ppo_baseline/stage_f7_v2_v3_ablation/feature_usage/summary.json`.

| Group | Variance mean | Non-degenerate | First → final weight norm | Final weight norm | Final diagnostic first-layer gradient |
|---|---:|---:|---:|---:|---:|
| R2 NEXT_ROUND_CONTROL | 0.081685 | 4 / 4 | 0.325503 → 0.372224 (+0.046721) | 0.372224 | 1.728126 |
| R3 ROLE_BENEFICIARY | 0.064493 | 6 / 7 | 0.653106 → 0.838024 (+0.184918) | 0.838024 | 0.583031 |
| R4 PUBLIC_THREAT | 0.149083 | 6 / 6 | 0.605064 → 0.619919 (+0.014855) | 0.619919 | 1.285950 |

All three groups are active at every checkpoint. The F7 diagnostic gradient
is the documented mean selected-legal-action-logit plus value probe; it is not
an optimizer gradient from a persisted PPO minibatch.

The frozen 17-dimensional covariance audit found:

- R2 local dimensions 0 and 1: absolute correlation `0.9999999999999992`.
- R2 local dimensions 0 and 3: absolute correlation `0.9812455452`.
- R3 has one constant dimension (global optimized-relational index 10).
- R3’s largest non-constant within-group absolute correlation is about `0.6319`.
- R4’s largest within-group absolute correlation is about `0.6152`.

This is the strongest measured input-level interference signal, but it does
not prove that removing or transforming a feature will improve PPO.

## Critic / Value Audit

The probe uses 100 fixed public F5 replay-prefix states and the mean
`terminal_rank` reward over the F5 `D0_action` counterfactual continuations as
a **reference target**. It is not a ground-truth on-policy return for any of
the three models. Ecology counts are: controls 2, mixed OLD 17, mixed NEW 76,
expert 5.

| Model | Mean prediction | Mean target | Bias (prediction − target) | MAE | RMSE | Pearson |
|---|---:|---:|---:|---:|---:|---:|
| D0 | +0.2149 | +0.1579 | +0.0569 | 0.4799 | 0.5574 | 0.6240 |
| V2 | +0.0883 | +0.1579 | -0.0697 | 0.4638 | 0.5351 | 0.6407 |
| V3 | -0.1347 | +0.1579 | -0.2926 | 0.4980 | 0.6179 | 0.6523 |

Relative to V2, V3 has +0.0343 MAE, +0.0828 RMSE, and a -0.2230 shift in
prediction bias. The small Pearson increase does not compensate for the
larger calibration error.

| Ecology group | n | V2 MAE / RMSE | V3 MAE / RMSE |
|---|---:|---:|---:|
| CONTROL | 2 | 0.5854 / 0.6446 | 0.4705 / 0.4717 |
| MIXED_OLD | 17 | 0.3435 / 0.4271 | 0.4077 / 0.5101 |
| MIXED_NEW | 76 | 0.4710 / 0.5338 | 0.4968 / 0.6234 |
| EXPERT | 5 | 0.7147 / 0.7813 | 0.8340 / 0.8697 |

The control sample is too small for a reliable ecology conclusion. The
direction of V3 degradation is consistent in the mixed-OLD, mixed-NEW, and
expert groups. F7’s final aggregate value losses alone do not establish value
health; the fixed public calibration probe is a separate diagnostic view.

Full state-level predictions and calibration bins are in
`runs/strategy_diagnostics/stage_f8/critic/summary.json`.

## Advantage Diagnostics

Status: `NOT_AVAILABLE`.

F7 persisted aggregate metrics, health, scheduler/sample accounting,
evaluation outputs, and checkpoints, but no per-sample rollout buffer,
GAE-return, or advantage array exists under the F7 run root. Consequently the
following were not fabricated:

```text
advantage mean
advantage std
positive fraction
extreme tails
high-|R2| / high-|R3| / high-|R4| advantage strata
```

The availability result is recorded in
`runs/strategy_diagnostics/stage_f8/advantage/summary.json`.

## High-Signal R2/R3/R4 States

The probe selected the top 25 frozen F6 rows per relational group by maximum
absolute group feature value. It reconstructed each state from its semantic
public prefix, verified the public observation digest, and compared D0, V2,
and V3 inference. Exact per-state actions, legal probabilities, entropy, and
value predictions are in
`runs/strategy_diagnostics/stage_f8/high_signal_states/summary.json`.

| Group | n | V3/V2 action mismatch | V3/D0 action mismatch | KL(V3‖V2) | KL(V3‖D0) | Mean entropy D0 / V2 / V3 | Mean value D0 / V2 / V3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| High |R2| | 25 | 0.64 | 0.96 | 0.3956 | 0.8720 | 1.3168 / 1.4264 / 1.1920 | 0.2553 / 0.2290 / -0.0128 |
| High |R3| | 25 | 0.48 | 0.88 | 0.8830 | 1.4572 | 1.1445 / 1.1463 / 0.6865 | 0.0393 / -0.2166 / -0.3181 |
| High |R4| | 25 | 0.60 | 0.84 | 0.3797 | 0.6929 | 1.3379 / 1.2813 / 0.9662 | 0.3257 / 0.2700 / 0.0287 |

V3 changes behavior most sharply on high-|R3| states by KL and entropy, and
it changes actions frequently in all three groups. These are paired policy
signals; without a new outcome rollout they are not an optimal-action oracle.

## Branch A/B/C/D Analysis

| Branch | Applicability | Decision |
|---|---|---|
| A — V3 promoted | Not applicable: representation and absolute gates failed. | No robustness holdout; no promotion. |
| B — V3 supported but not champion | Not applicable: V3 did not beat matched V2. | No V3 budget extension, capacity diagnostic, or overtraining claim. |
| C — frozen probe gain did not transfer | Not the formal route: F7 outcome is D, not C. | Its critic/feature observations are retained as supporting evidence only. |
| D — V3 worse than V2 | Applicable: Outcome D plus rejected representation. | D0 champion, V2 formal baseline, V3 rejected for PPO; diagnose interference. |

## Root-Cause Ranking

These are ranked hypotheses for the next diagnostic, not claims that a single
mechanism has been proven.

### 1. REDUNDANCY_INTERFERENCE

- **Evidence:** R2 feature correlations are approximately 1.0000 and 0.9812 in
  magnitude; one R3 dimension is constant. All groups are active, so the issue
  is not unused input, but potentially overlapping/degenerate input pathways.
- **Confidence:** Medium-low; the input anomaly is direct, causal impact is not.
- **Affected ecologies:** Broadly mixed OLD/NEW and control states, especially
  high-|R2| states; the data audit covers all 6,763 frozen records.
- **V2/V3 pattern:** V3 is worse than V2 in all measured M7–M12 cells and has
  48–64% action mismatch versus V2 on high-signal states.
- **Recommended intervention:** In the selected interference diagnostic,
  measure orthogonalized/leave-one-group-out pathway behavior and shared-trunk
  sensitivity before any training authorization.
- **What not to conclude:** Do not delete or rewrite R2/R3/R4 solely from this
  correlation result.

### 2. CRITIC_INTERFERENCE

- **Evidence:** On the fixed public counterfactual reference, V3 MAE/RMSE are
  0.4980/0.6179 versus V2 0.4638/0.5351, with V3 bias -0.2926 versus V2
  -0.0697.
- **Confidence:** Medium-low; the target is off-policy and not ground truth.
- **Affected ecologies:** Mixed OLD, mixed NEW, and expert groups; n=17, 76,
  and 5 respectively.
- **V2/V3 pattern:** V3 value predictions drift downward while mixed-table
  policy outcomes also regress.
- **Recommended intervention:** Persist and stratify real rollout returns,
  value errors, and advantages in the next authorized diagnostic.
- **What not to conclude:** Do not change reward shaping or declare the value
  head the sole cause from this proxy.

### 3. OPTIMIZATION_INTERFERENCE

- **Evidence:** New pathways are active and V3 policy behavior diverges from
  V2/D0, while the matched mixed outcome deficit persists from 1.325M to 1.4M.
- **Confidence:** Low-to-medium; F7 does not persist PPO minibatch gradients or
  advantages needed for a direct optimization diagnosis.
- **Affected ecologies:** All mixed cells, with the largest final rank losses
  in M10–M12 and M13.
- **V2/V3 pattern:** V3 late entropy is higher than V2, but KL and clip fraction
  remain small; this is a drift signal, not an optimizer failure proof.
- **Recommended intervention:** Compare shared-trunk gradient/update
  interference using a dedicated read-only diagnostic protocol.
- **What not to conclude:** Do not rerun the same seeds or extend PPO simply
  because the curve is noisy.

### 4. SCALING_INTERFERENCE

- **Evidence:** R3 input weight norm grows from 0.6531 to 0.8380; high-signal
  V3 entropy is below V2 in every group. No exploding norm or large clip/KL
  failure was observed.
- **Confidence:** Low.
- **Affected ecologies:** Most visible in high-|R3| states; mixed/ecology impact
  remains unresolved.
- **V2/V3 pattern:** Large behavior change without a corresponding F7 gate pass.
- **Recommended intervention:** Measure feature scale and shared versus
  group-specific pathway sensitivity before considering architecture changes.
- **What not to conclude:** Do not test a larger MLP next just because V3 is
  worse; F7 has no capacity evidence.

### 5. OVERFIT_TO_RELATIONAL_PROXIES

- **Evidence:** V3 changes actions substantially on high-signal relational
  states and loses mixed-table rank/margin, while formal H1–H13 holdout was not
  run after candidate rejection.
- **Confidence:** Low; the evidence is compatible with interference and no
  generalization failure has been isolated.
- **Affected ecologies:** Mixed NEW/OLD and expert tables; M8/M10/M11/M12/M13.
- **V2/V3 pattern:** V3 does not convert relational activity into matched
  outcome gain.
- **Recommended intervention:** Use frozen public-state and fresh disjoint
  diagnostic splits in the selected interference protocol.
- **What not to conclude:** Do not call the relational features an optimal
  strategy oracle or infer human-strategy error.

`FEATURE_UNUSED` is explicitly not selected because all three groups were
active. `INSUFFICIENT` is not selected because the input-level redundancy and
the relative value/policy diagnostics provide enough evidence to choose the
required D route, while confidence remains appropriately low.

## Reward Recommendation

**KEEP `terminal_rank`.**

F8 found no validated evidence that the terminal reward is the bottleneck.
The critic probe is off-policy and advantage arrays are unavailable, so no
auxiliary or dense reward is authorized or implemented.

## Model Recommendation

**KEEP 128-128.**

F7 provides no direct capacity evidence. The observed issue is more consistent
with interference among active inputs and shared pathways than with a proven
need for a wider network. No larger MLP or relational architecture was tested.

## Curriculum Recommendation

**STOP CURRICULUM TUNING FOR NOW.**

F7 sample accounting and floors passed for both arms. The mixed regression is
not evidence of a curriculum-accounting failure; opponent-share retuning is
not selected.

## Selected Next Experiment

Exactly one next experiment is selected:

```text
D_V3_INTERFERENCE_DIAGNOSTIC
```

Scope for the next explicitly authorized protocol:

- Compare V2 and rejected V3 on frozen public states.
- Quantify feature covariance, degenerate dimensions, feature/weight scale,
  shared-trunk sensitivity, critic calibration, policy entropy/KL, and early /
  mid / late drift.
- Persist per-sample rollout returns, advantages, and value targets if they are
  needed to resolve the critic/optimization hypotheses.
- Preserve D0 and V2 as references and retain all V3 artifacts.
- Require a separate authorization before any new PPO budget or checkpoint.

F8 itself performed no PPO training, no optimizer update, no new checkpoint,
and no promotion.

## What Not To Conclude

- The feature usage audit does not prove that R2/R3/R4 are beneficial or
  harmful; it only proves that their pathways were active.
- The covariance result does not by itself justify deleting, adding, or
  rewriting relational features.
- The fixed-public critic target is not an on-policy return or optimal-value
  oracle.
- The high-signal action changes are not evidence of human-strategy error or
  an optimal action label.
- Four milestones do not establish overtraining, undertraining, or capacity
  insufficiency.
- V3’s positive M3 result does not offset its mixed-table and expert losses.
- No reward change, curriculum retune, larger network, direct seed rerun, or
  more R-feature experiment is authorized by this report.

## Validation

| Check | Result |
|---|---|
| `python runs/strategy_diagnostics/stage_f8/diagnose_f8.py` | PASS — F8 self-validation, route D, all checkpoint hashes, 100 critic states, and 25 high-signal states per group |
| `python -m pytest -q` | PASS — 226 passed in 40.60s |
| `ruff check src tests scripts validation` | PASS |
| `python -m compileall -q src scripts tests validation` | PASS |
| Targeted strict mypy over 9 F7/F6/encoder/benchmark/performance files | PASS — no issues in 9 source files |
| F7 random rollout / replay / benchmark checks | Inherited PASS from Report 28; no core, observation, runtime, or UI code changed in F8 |
| Advantage availability | Explicit `NOT_AVAILABLE`; no advantage statistics fabricated |
| F8 public-state digest checks | PASS for all 100 critic states and all 75 high-signal selections |

## Git Handoff

- Current branch: `analysis/stage-f8-post-f7-decision-router`.
- New tracked report: `reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md`.
- F8 diagnostic script and JSON outputs are under the Git-ignored
  `runs/strategy_diagnostics/stage_f8/` directory.
- No source code, tests, UI, observation schema, runtime, or checkpoint was
  modified by F8.
- `main` was not modified, merged, rebased, tagged, or force-pushed.
- Existing untracked historical prompts `prompts/07` through `prompts/26` were
  preserved and will not be staged as part of this report commit.
- The F7/F6 runs and checkpoints remain in place and were not deleted.
- A normal push may be attempted only for this analysis branch after the report
  commit; no force push is permitted.

## Archive Paths

The executed Prompt was already archived and was not duplicated:

```text
prompts/26_STAGE_F8_POST_F7_DECISION_ROUTER_AND_NEXT_EXPERIMENT_PROMPT.md
```

F8 diagnostic artifacts:

```text
runs/strategy_diagnostics/stage_f8/f7_summary/summary.json
runs/strategy_diagnostics/stage_f8/learning_curves/summary.json
runs/strategy_diagnostics/stage_f8/feature_usage/summary.json
runs/strategy_diagnostics/stage_f8/critic/summary.json
runs/strategy_diagnostics/stage_f8/advantage/summary.json
runs/strategy_diagnostics/stage_f8/high_signal_states/summary.json
runs/strategy_diagnostics/stage_f8/ecology_deltas/covariance_audit.json
runs/strategy_diagnostics/stage_f8/decision_matrix/decision_router.json
runs/strategy_diagnostics/stage_f8/decision_matrix/validation.json
```

No root-level duplicate Prompt or Report was created.
