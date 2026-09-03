# Stage F8.1 V3 Interference Diagnostic Report

Date: 2026-09-03
Executed Prompt: `prompts/27_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_PROMPT.md`
Prior router report: `reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md`

## Executive Decision

Stage F8.1 was completed as a read-only diagnostic. No PPO training, optimizer
update, new checkpoint, promotion, reward change, curriculum change, V2 change,
or formal V3 redesign was performed.

The F8 decision remains in force:

- Official Champion: D0 at global step 1.3M.
- Formal PPO Observation Baseline: V2 at global step 1.4M.
- Rejected candidate: V3 at global step 1.4M.
- F8.1 diagnostic next experiment: `N5_SCALING_NORMALIZATION_PROBE`.

The new evidence is mixed and is not a causal proof. R2 redundancy and the
constant R3 coordinate are real structural properties, R3 creates the largest
frozen group-level policy distortion, R2 removal provides the largest critic
MAE recovery, and R4 has the largest `std * first-layer-weight` influence
proxy. These observations justify a frozen scaling probe before any PPO
intervention; they do not justify continuing V3 training.

## F8 Evidence Carried Forward

The input gate used the archived F7/F8 artifacts rather than regenerating
training data:

- `reports/28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md` records
  Outcome D: V3 below matched V2, with no practical improvement in the six
  mixed cells at the measured milestones.
- `reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md` routes to
  `D_V3_INTERFERENCE_DIAGNOSTIC` and records the initial hypothesis
  `REDUNDANCY_INTERFERENCE` at medium-low confidence.
- F8 training health, recovery, replay, public-information, and checkpoint
  gates were carried forward as PASS. F8 advantage arrays were
  `NOT_AVAILABLE`, so this stage added a frozen-policy advantage diagnostic
  without updating a policy.

## Protected Models

| Model | Checkpoint | SHA-256 | Result |
|---|---|---|---|
| D0 | `stage_d_curriculum/.../step_001300000.pt` | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` | PASS |
| V2 | `stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt` | `353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475` | PASS |
| V3 | `stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001400000.pt` | `A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6` | PASS |

All three protected files existed and matched the expected hashes before and
after the diagnostic.

## Input Redundancy

The Part A audit used all 6,763 rows from
`runs/strategy_diagnostics/stage_f6/frozen_dataset/relational_v3.npy`, with
the R2/R3/R4 slices concatenated into the required 17-dimensional vector.

| Group | Dimensions | Matrix rank | Effective rank | Nonzero condition number | Largest within-group Pearson |
|---|---:|---:|---:|---:|---:|
| R2 | 4 | 4 | 1.5011 | 1.1538e8 | dim0/dim1 = 0.9999999999999992 |
| R3 | 7 | 6 | 4.0158 | 16.2693 | 0.631907 |
| R4 | 6 | 5 | 3.5793 | 3.6388 | 0.615217 |

R2 dim0/dim3 is `-0.9812455452` and R2 dim1/dim3 is
`-0.9812455463`, both crossing the `|corr| >= 0.98` near-redundancy rule.
R3 local dim6 is constant. The correlation result is therefore sufficient to
classify R2 dim0/dim1 and the R2-vs-dim3 pair as near-redundant, while the
within-group R3/R4 correlations do not meet that threshold.

## Effective Rank

The combined centered SVD over all 6,763 states has rank `15`, entropy-based
effective rank `7.8692`, and a nonzero singular-value condition number of
`1.3296e8`. The first eight components explain `93.6036%` of variance. The
large gap between effective rank and nominal width is evidence for concentrated
relational variation, not permission to silently change the production
observation schema.

## Leave-One-Group-Out

Each V3 variant kept the checkpoint weights fixed and zeroed one relational
group to neutral `0.0` at inference. The legal mask came from the same frozen
state and was unchanged for every variant; the V2 447-dimension prefix was
also re-encoded and produced identical logits, probabilities, values, entropy,
and actions.

| Set | Removed group | Action mismatch vs V3 full | KL(V3 full || ablated) | Value delta | Entropy delta |
|---|---|---:|---:|---:|---:|
| All 658 unique analysis states | R2 | 7.90% | 0.014583 | -0.05005 | -0.05409 |
| All 658 unique analysis states | R3 | 11.85% | 0.024879 | +0.01122 | -0.06422 |
| All 658 unique analysis states | R4 | 6.53% | 0.009121 | -0.01845 | -0.05178 |
| CRITIC_100 | R2 | 7.00% | 0.025244 | -0.06501 | -0.09741 |
| CRITIC_100 | R3 | 15.00% | 0.022612 | +0.01825 | -0.05326 |
| CRITIC_100 | R4 | 2.00% | 0.008453 | -0.01241 | -0.05670 |
| MIXED_500 | R2 | 7.60% | 0.012420 | -0.04703 | -0.04429 |
| MIXED_500 | R3 | 11.00% | 0.022200 | +0.00862 | -0.06383 |
| MIXED_500 | R4 | 7.00% | 0.008569 | -0.01891 | -0.04808 |

The largest group-level frozen distortion is R3 by mean KL and action
mismatch. This is an association in the trained V3 input/output map, not a
causal PPO effect.

## Leave-One-Dimension-Out

The required risk dimensions were tested individually on the same frozen
bundle. R2 dim0 had the largest mean KL (`0.001659`) and a 2.13% action
mismatch; R2 dim1 had KL `0.001525` and 2.28% mismatch; R2 dim3 had KL
`0.000423` and 2.28% mismatch. Zeroing R3 local dim6 produced exactly zero
policy and value change because that feature is constant at zero in the
frozen data. The constant-coordinate result is a diagnostic fact, not proof
that R3 as a group is unimportant.

Artifact: `runs/strategy_diagnostics/stage_f8_1/leave_one_dimension_out/summary.json`.

## Orthogonalized Probe

A centered PCA/SVD basis was fitted on all 6,763 states, then applied to the
658-state analysis bundle through a virtual first-layer reparameterization.
No parameters were trained.

| Retained components | Variance explained | Reconstruction RMSE on analysis bundle | Action mismatch vs V3 full | Mean KL |
|---:|---:|---:|---:|---:|
| 1 | 24.5376% | 0.281359 | 8.05% | 0.012628 |
| 8 | 93.6036% | 0.084405 | 1.37% | 0.000487 |
| 15 | 100.0000% | 4.53e-16 | 0.00% | ~0 |
| 17 | 100.0000% | 4.54e-16 | 0.00% | ~0 |

The 15-component rank-preserving representation reproduces V3, while the
8-component probe shows a potentially useful compact diagnostic point with
nonzero information loss. It is not a PPO candidate until a separate
versioned observation/action contract and controlled training gate are
authorized.

## Shared-Trunk Sensitivity

On the 658-state public analysis bundle, V2/V3 activation cosine similarities
were:

| Region | First hidden post-ReLU | Second hidden activation | Policy logits | Second hidden linear CKA |
|---|---:|---:|---:|---:|
| ALL | 0.960742 | 0.961175 | 0.933487 | 0.707786 |
| HIGH_R2 | 0.958570 | 0.957569 | 0.931733 | 0.697635 |
| HIGH_R3 | 0.932726 | 0.932567 | 0.918925 | 0.824095 |
| HIGH_R4 | 0.955005 | 0.956088 | 0.931077 | 0.689555 |

The high-R3 first/second hidden and logit cosine values are the lowest among
the high-signal slices, consistent with R3 being the most distinctive
shared-trunk routing region in this frozen comparison. CKA and cosine are
descriptive similarity measures and do not isolate a shared-trunk cause.

## Input Sensitivity

The gradient is the inference derivative of the selected top legal action
logit or scalar value with respect to the input. It is not a PPO minibatch
gradient.

| V3 input block | Selected-logit gradient L2 | Value gradient L2 | Selected-logit absolute sensitivity |
|---|---:|---:|---:|
| V2 prefix, 447 dims | 12.3222 | 5.9836 | 0.409983 |
| R2, 4 dims | 0.2234 | 0.0419 | 0.093749 |
| R3, 7 dims | 0.6041 | 0.1705 | 0.187775 |
| R4, 6 dims | 0.4217 | 0.0568 | 0.124490 |

The per-group norm is not directly comparable to the 447-d prefix without
dimension normalization. Within the relational pathway, R3 has the largest
selected-logit and value sensitivity; R4 has the largest `std * weight`
scaling proxy below.

## Critic Calibration

The target is the mean terminal-rank reward from F5 `D0_action` counterfactual
continuations. It is explicitly an off-policy public reference, not ground
truth for D0, V2, or V3.

| Model | Bias | MAE | RMSE | Pearson | Spearman |
|---|---:|---:|---:|---:|---:|
| D0 | +0.056937 | 0.479856 | 0.557433 | 0.624007 | 0.621781 |
| V2 | -0.069662 | 0.463761 | 0.535144 | 0.640702 | 0.679405 |
| V3 full | -0.292649 | 0.498023 | 0.617941 | 0.652259 | 0.671297 |
| V3 minus R2 | -0.227638 | 0.486007 | 0.589806 | 0.651854 | 0.672973 |
| V3 minus R3 | -0.310897 | 0.495613 | 0.619825 | 0.666245 | 0.673167 |
| V3 minus R4 | -0.280236 | 0.497464 | 0.614018 | 0.650098 | 0.665894 |

V3 full is worse than V2 on MAE by `0.034263` and RMSE by `0.082797`.
Removing R2 produces the largest MAE recovery (`0.012017`) but remains worse
than V2. By ecology, V3/V2 MAE is `0.470458/0.585369` in the tiny CONTROL
sample (`n=2`), `0.407732/0.343499` in MIXED_OLD (`n=17`),
`0.496838/0.470954` in MIXED_NEW (`n=76`), and `0.834044/0.714657` in EXPERT
(`n=5`). Calibration bins for every model and ecology are in the critic
artifact.

## Policy Divergence

| Frozen set | V3/V2 action mismatch | KL(V3 || V2) | V3/V2 top-1 probability | V3/V2 top-2 gap |
|---|---:|---:|---:|---:|
| HIGH_R2 (25) | 64.00% | 0.395631 | 0.4910 / 0.4046 | 0.2319 / 0.1542 |
| HIGH_R3 (25) | 48.00% | 0.883024 | 0.7345 / 0.5202 | 0.5512 / 0.2852 |
| HIGH_R4 (25) | 60.00% | 0.379693 | 0.6080 / 0.4329 | 0.3867 / 0.1363 |
| HIGH_ALL (63 unique) | 57.14% | 0.584661 | — | — |
| MIXED_100 | 53.00% | 0.305968 | 0.5929 / 0.4619 | 0.3546 / 0.1875 |

V3/D0 mismatch on HIGH_R2/HIGH_R3/HIGH_R4 was 96%/88%/84%, with KL
0.871960/1.457206/0.692883. High-R3 has the largest distributional KL even
though its hard action mismatch is lower than HIGH_R2. This is a strong
diagnostic divergence signal but not a strategy-strength result.

## Early/Mid/Late Drift

Step-matched frozen inference on the same 175-state drift set produced:

| Step | V3/V2 mismatch | KL(V3 || V2) | Value delta V3-V2 | Second-hidden cosine | V3 R2/R3/R4 first-layer weight norms |
|---:|---:|---:|---:|---:|---|
| 1.325M | 72.15% | 0.466455 | +0.009110 | 0.975429 | 0.3255 / 0.6531 / 0.6051 |
| 1.350M | 56.33% | 0.262615 | -0.141008 | 0.975701 | 0.3633 / 0.7602 / 0.6179 |
| 1.375M | 60.76% | 0.351797 | +0.120017 | 0.974506 | 0.3483 / 0.7946 / 0.6289 |
| 1.400M | 53.80% | 0.473899 | -0.206744 | 0.955432 | 0.3722 / 0.8380 / 0.6199 |

The policy-KL, mismatch, and value-delta series are classified as
`EARLY_SPIKE` by the diagnostic rule: the largest separation appears at the
first measured milestone, followed by non-monotonic fluctuations. F7's
outcome deficit was already present at 1.325M, so this does not support a
simple late-overtraining claim. Temporal association is not causality.

## Rollout Advantage Diagnostic

Frozen stochastic rollouts were run for 128 games per model, with all four
seats using that same frozen model. This is intentionally a value/GAE
mechanics diagnostic, not a mixed-opponent strength benchmark.

| Model | Games | Persisted decisions | Mean abs advantage | High-R2 | High-R3 | High-R4 | Low-relational |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| V2 | 128 | 80,177 | 0.100387 | 0.091151 | 0.193464 | 0.100344 | 55,261 |
| V3 | 128 | 83,275 | 0.083741 | 0.075985 | 0.146267 | 0.083532 | 59,920 |

Each persisted JSONL row contains public observation digest, action id,
log-probability, value, reward, return, GAE, done, ecology label, seat, round,
and R2/R3/R4 features. Intermediate rewards are zero and terminal
`terminal_rank` is assigned to each seat's last available decision. The q75
threshold tie rule is deterministic so binary R4 features do not erase the
low stratum.

`NO_UPDATE_PROOF: PASS`: V2/V3 parameter digests were unchanged, optimizer
updates were zero, protected checkpoint directories were unchanged, and no
checkpoint writer was called. Persisted rollout files are ignored artifacts,
not commits.

## Scaling Audit

Using all 6,763 F6 states for feature standard deviations and the V3 final
checkpoint's first-layer column norms:

| Group | First-layer weight norm | `std * weight` L2 | Selected-logit sensitivity mean | Value sensitivity mean |
|---|---:|---:|---:|---:|
| R2 | 0.372224 | 0.109809 | 0.093749 | 0.020034 |
| R3 | 0.838024 | 0.224721 | 0.187775 | 0.042043 |
| R4 | 0.619919 | 0.249700 | 0.124490 | 0.019580 |

R4 is the largest `std * weight` influence proxy; R3 has the largest direct
relational input gradient and the largest group-level leave-out distortion.
The two measures disagree on the dominant group, so the result supports a
scaling-normalization probe rather than a claim of a proven root cause.

## R2 Deep Dive

R2 dim0/dim1 are effectively duplicate (`|Pearson|=1.0`), and R2 dim3 is
near-duplicate with both at approximately `-0.98125`. R2 has group effective
rank `1.5011` despite nominal width four and condition number `1.1538e8`.
Among single-dimension frozen probes, dim0 has the largest KL, while removing
the whole group gives the largest critic calibration recovery. A future compact
R2 representation must preserve the independent information and be checked
for reconstruction loss before training.

## R3 Deep Dive

R3 has rank six of seven because local dim6 is constant. Zeroing that constant
dimension changes neither V3 policy nor value. The remaining R3 pathway has
the largest relational selected-logit gradient norm (`0.6041`), largest value
gradient norm (`0.1705`), largest group-level policy KL (`0.024879`), and the
lowest high-signal V2/V3 hidden cosine. These are convergent diagnostic signals
for R3 sensitivity, but the target and probe are still frozen/off-policy.

## R4 Deep Dive

R4 has rank five of six, effective rank `3.5793`, and no constant coordinate.
Its `std * weight` influence proxy is largest (`0.249700`), although its
direct input-gradient norm (`0.4217`) and leave-group KL (`0.009121`) are below
R3. R4 remains active and should not be removed without a separate ablation.

## Counterfactual High-Signal Audit

The first 50 F5 critic states were reused; no new counterfactual continuation
was generated. Existing branch outcomes were matched only when a frozen model
selected an action already present in F5. Existing-branch match rates were:

| Model | Match rate | Rows with known outcome |
|---|---:|---:|
| D0 | 100.00% | 50 |
| V2 | 96.00% | 93 branch matches |
| V3 full | 64.00% | 42 branch matches |
| V3 minus R2 | 64.00% | 42 branch matches |
| V3 minus R3 | 68.00% | 47 branch matches |
| V3 minus R4 | 64.00% | 42 branch matches |

Unseen actions were reported as outcome unavailable, never imputed. The low
V3 match rate is evidence of action-distribution displacement, not evidence
that unseen actions are bad.

## Interference Evidence Matrix

| Hypothesis | Evidence for | Evidence against / limitation | Confidence |
|---|---|---|---|
| SCALING_INTERFERENCE | R4 has the largest `std*weight` proxy; R3 has the largest direct gradient and group distortion | Influence proxies do not isolate shared-trunk causal effects | HIGH diagnostic signal |
| CRITIC_INTERFERENCE | V3 critic MAE/RMSE exceed V2; R2 removal improves MAE most | Target is an off-policy reference, not ground-truth return | MEDIUM |
| OPTIMIZATION_INTERFERENCE | Earliest drift is largest and later series is non-monotonic | F7 deficit exists at first milestone; no update was run in F8.1 | MEDIUM |
| OVERFIT_TO_RELATIONAL_PROXIES | High-signal mismatch/KL is large; V3 has lower entropy and different confident choices | No controlled generalization intervention was trained | MEDIUM |
| REDUNDANCY_INTERFERENCE | R2 has exact/near duplicates, low effective rank, and extreme condition number | R2 group leave-out effect is smaller than R3 and no compact PPO intervention exists | MEDIUM |

No row is labeled `PROVEN CAUSE`.

## Root-Cause Ranking

For this stage's intervention-oriented frozen evidence matrix:

1. `SCALING_INTERFERENCE` — HIGH diagnostic signal, not causal proof.
2. `CRITIC_INTERFERENCE` — MEDIUM.
3. `OPTIMIZATION_INTERFERENCE` — MEDIUM.
4. `OVERFIT_TO_RELATIONAL_PROXIES` — MEDIUM.
5. `REDUNDANCY_INTERFERENCE` — MEDIUM.

This ranking refines, but does not erase, F8's initial
`REDUNDANCY_INTERFERENCE` router label. The disagreement between scaling,
group-leaveout, and critic signals is why the next action is a frozen probe.

## Minimal Future Variant Ranking

No variant below was trained in F8.1. The safe diagnostic order is:

1. `V2_BASELINE` — formal control and rollback baseline; retains all V2 features.
2. `V2_PLUS_R3_R4` — directly tests the cost of retaining raw R2; removes R2.
3. `V2_PLUS_COMPACT_R2_R3_R4` — retains independent R2 information with fewer coordinates; must pass reconstruction/information-loss checks.
4. `V2_PLUS_ORTHOGONALIZED_R2_R3_R4` — tests coordinate conditioning without raw duplicate columns; requires a versioned encoder.
5. `V2_PLUS_R2_ONLY` — isolates R2, but drops R3/R4 context.
6. `V2_PLUS_R3_ONLY` — isolates role-beneficiary features, but drops R2/R4 context.
7. `V2_PLUS_R4_ONLY` — isolates public-threat features, but drops R2/R3 context.

The compact R2 candidate is not defined as a silent production change. The
current frozen PCA evidence retains 15 rank directions exactly and 8
components at 93.6036% variance; the retained/removed coordinates must be
chosen by a subsequent explicit probe.

## Model Recommendation

`KEEP 128-128`. The current evidence does not establish insufficient capacity;
the first change should target representation conditioning/interference, not
network width.

## Reward Recommendation

`KEEP terminal_rank`. The rollout advantage diagnostic does not provide a
validated reason to change reward, and no auxiliary objective is authorized.

## Curriculum Recommendation

`KEEP FIXED / STOP TUNING`. F8.1 did not change sample mix, curriculum, or
opponent composition.

## Next Experiment

`N5_SCALING_NORMALIZATION_PROBE` — frozen inference only. Normalize or
reparameterize the relational input for diagnostic comparison, preserve V2,
terminal-rank reward, 128-128 width, and all legal/public-information
contracts. Do not proceed to `N2` PPO ablation until the frozen probe improves
the relevant policy/value audits and passes the admission gates.

## Validation

| Check | Result |
|---|---|
| `python -m pytest -q` | PASS — 226 passed in 56.67s |
| `ruff check src tests scripts validation` | PASS |
| `python -m compileall -q src scripts tests validation` | PASS |
| Targeted mypy on 9 F7/F6/encoder/benchmark/performance files | PASS — no issues in 9 files |
| Checkpoint SHA | PASS — all three protected hashes match |
| Frozen state digest / public-information audit | PASS — 100 critic + 75 high-signal + 500 additional mixed; 658 unique states; all public digests verified |
| Leave-one-group masking correctness | PASS |
| Leave-one-dimension correctness | PASS |
| Activation extraction / cosine / CKA | PASS |
| Gradient sensitivity determinism | PASS |
| Critic metric recomputation | PASS — 100 states |
| Policy KL finite | PASS |
| Rollout advantage persistence | PASS — V2 80,177 rows; V3 83,275 rows |
| Rollout `NO_UPDATE_PROOF` | PASS — parameter hashes and checkpoint directories unchanged; optimizer updates 0 |
| Public replay / information boundary | PASS — existing F6/F7 public replay and full integration replay/API tests; no source/runtime changes in F8.1 |
| Cross-process replay | PASS — 5 games, 10 configurations, 2,703 decisions, SHA-256 digest |
| Random rollout | PASS — 1,000 games, 269,603 decisions |
| Diagnostic reproducibility | PASS — second run matched digest `43CA1C0A4604EE480D97C4AE4B39C07594BADADFAAD7AE272773A532E0BB5220` |
| No checkpoint creation | PASS — no `.pt` output and protected directories unchanged |

The diagnostic validation artifact is
`runs/strategy_diagnostics/stage_f8_1/decision_matrix/validation.json`.

## Git Handoff

- Branch: `analysis/stage-f8-1-v3-interference-diagnostic`.
- The executed Prompt was already archived at
  `prompts/27_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_PROMPT.md`; it was not
  duplicated or renumbered.
- New report: `reports/30_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md`.
- The ignored diagnostic runner and outputs remain under
  `runs/strategy_diagnostics/stage_f8_1/`; no source code, tests, UI, reward,
  curriculum, or checkpoint files were changed.
- `main` was not modified, merged, rebased, tagged, or force-pushed.
- The only intended tracked change for this stage is this report.
- Push was attempted once after the report commit; if the network rejects the
  normal push, the local commit is retained and no force push is used.
