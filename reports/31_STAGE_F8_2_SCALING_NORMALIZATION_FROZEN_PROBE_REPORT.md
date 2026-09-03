# Stage F8.2 Scaling / Normalization Frozen Probe Report

Date: 2026-09-03
Executed Prompt: `prompts/28_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_PROMPT.md`
Prior report: `reports/30_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md`

## Executive Decision

Stage F8.2 was completed as a read-only frozen diagnostic. The result is
`SCALING_PARTIAL`: some compact/conditioned transforms stabilize the policy,
while a group-only R4 z-score improves the off-policy critic reference. No
behavior-changing variant passes both the critic and policy gates, so there is
no `SCALING_STRONG_POSITIVE` and no authorization for PPO training.

- Official Champion: D0 at global step 1.3M.
- Formal PPO observation baseline: V2 at global step 1.4M.
- Rejected diagnostic artifact: V3 at global step 1.4M.
- Next experiment: `S2_COMPACT_RELATIONAL_FROZEN_PROBE` (still diagnostic-only).
- Model, reward, curriculum, formal V2, and formal V3/schema recommendations remain unchanged.

The central result is a coordinate-representation signal, not a causal PPO
result. Exact first-layer reparameterization preserves the V3 function for all
full-rank transforms and rank-15 compact coordinates. The policy changes below
come from feeding the unchanged V3 network behavior-changing coordinates.

## F8.1 Evidence Carried Forward

The F8.1 frozen audit established:

- R2 has near-duplicate dimensions (`|Pearson|` approximately 1.0 and 0.9812).
- R3 has one constant coordinate and produced the largest group-level frozen
  policy distortion when removed.
- R4 had the largest raw `feature std * first-layer weight` influence proxy.
- V3 was worse than V2 on the fixed off-policy critic reference and remained a
  rejected research artifact.
- F8.1 therefore selected `N5_SCALING_NORMALIZATION_PROBE` before any causal
  intervention.

The F8.1 report and artifacts were reused. No F8.1 PPO run, counterfactual
continuation, checkpoint, or optimizer update was repeated.

## Protected Models

| Model | Checkpoint | SHA-256 | Result |
|---|---|---|---|
| D0 | `stage_d_curriculum/.../step_001300000.pt` | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` | PASS |
| V2 | `stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt` | `353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475` | PASS |
| V3 | `stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001400000.pt` | `A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6` | PASS |

The before/after parameter digests were unchanged:

- D0: `F9DB13EE2233A08D63F4C0D023E8EB2CA4E2977414787401BFD13A2FDD437598`
- V2: `3E9FCA7F6F49D572695AC32766AF5FDAF603C35CF68DEF9D0304DBDD2B6CCEB0`
- V3: `0C4B75CE217CFDFE5904230D726F213B3B9244B791BB91BAE93F0A97E102212B`

## State Sets and Method

The diagnostic used 6,763 F6 relational reference rows, 658 unique public
analysis states, 100 fixed critic states, 25 high-R2 states, 25 high-R3
states, 25 high-R4 states, and 500 additional deterministic mixed states.

For the saved F8.1 rollouts, 500 rows per each of HIGH_R2, HIGH_R3, HIGH_R4,
and LOW_RELATIONAL were selected deterministically from each persisted V2/V3
JSONL file. This yielded 1,984 V2 rows and 1,975 V3 rows after overlap
deduplication. The rows were replayed with the F8.1 fixed seeds and saved
actions to reconstruct the missing prefix and legal mask. All selected public
digests, relation features, actors, and legal actions matched.

Behavior-changing variants use the unchanged V3 network and no first-layer
compensation. Functional-equivalent checks use a virtual analytically
reparameterized first layer only; no weights are trained or saved.

## Variant Definitions

All fit statistics use the 6,763 frozen reference states and dimension-wise
sample standard deviation (`ddof=1`). A zero-variance dimension maps to zero.

| Variant | Frozen transform |
|---|---|
| `V3_RAW` | Raw 17-dimensional R2/R3/R4 input; reference only. |
| `V3_ZSCORE_GLOBAL` | `(x - mean) / std` for every relational dimension. |
| `V3_GROUP_STANDARDIZED` | Dimension-wise z-score within R2/R3/R4 groups; numerically identical to global dimension-wise z-score here. |
| `V3_VARIANCE_BALANCED` | Group scaling to a common target RMS; target is the arithmetic mean of the three observed group RMS values. |
| `V3_WHITENED_RELATIONAL` | Centered SVD whitening, retaining the 15 nonzero-rank directions and padding two coordinates with zero. |
| `V3_COMPACT_15` | Centered PCA scores for all 15 nonzero-rank directions, padded to 17 coordinates. |
| `V3_COMPACT_8` | First eight centered PCA directions, padded to 17 coordinates. |
| `NORMALIZE_R2_ONLY` | R2 z-score; R3/R4 remain raw. |
| `NORMALIZE_R3_ONLY` | R3 z-score; R2/R4 remain raw. |
| `NORMALIZE_R4_ONLY` | R4 z-score; R2/R3 remain raw. |

These names are diagnostic labels, not new observation versions.

## Conditioning Statistics

| Variant | Rank | Effective rank | Nonzero condition number | Off-diagonal covariance norm | Group RMS R2 / R3 / R4 |
|---|---:|---:|---:|---:|---:|
| `V3_RAW` | 15 | 7.8692 | 1.3296e8 | 0.436092 | 0.664145 / 0.294250 / 0.527584 |
| `V3_ZSCORE_GLOBAL` | 15 | 9.7111 | 1.4011e8 | 4.089937 | 0.999926 / 0.925752 / 0.999926 |
| `V3_GROUP_STANDARDIZED` | 15 | 9.7111 | 1.4011e8 | 4.089937 | 0.999926 / 0.925752 / 0.999926 |
| `V3_VARIANCE_BALANCED` | 15 | 8.0031 | 2.3886e8 | 0.558209 | 0.495327 / 0.495327 / 0.495327 |
| `V3_WHITENED_RELATIONAL` | 15 | 15.0000 | 1.000001 | 0.000002 | 0.999926 / 0.999926 / 0.816436 |
| `V3_COMPACT_15` | 15 | 7.8692 | 1.3296e8 | 0.000000 | 0.561436 / 0.238801 / 0.045956 |
| `V3_COMPACT_8` | 8 | 6.4130 | 2.7030 | 0.000000 | 0.561436 / 0.208690 / 0.000000 |
| `NORMALIZE_R2_ONLY` | 15 | 4.2932 | 1.2533e8 | 2.466010 | 0.999926 / 0.294250 / 0.527584 |
| `NORMALIZE_R3_ONLY` | 15 | 7.6734 | 3.3162e8 | 1.628096 | 0.664145 / 0.925752 / 0.527584 |
| `NORMALIZE_R4_ONLY` | 15 | 5.7972 | 3.3145e8 | 2.011684 | 0.664145 / 0.294250 / 0.999926 |

The complete per-dimension mean/std/min/max table for every variant is in
`runs/strategy_diagnostics/stage_f8_2/conditioning/summary.json`.

Raw reference details include R2 local dimensions 0/1/3 with standard
deviations 0.389311/0.291983/0.216777, and the R3 local dimension 6 is exactly
constant at zero. Whitening reduces the nonzero-rank condition number to
approximately one, but this alone does not make the unchanged V3 network
compatible with the new coordinates.

## Influence Balance

The first-layer columns are unchanged for behavior-changing variants. The
following proxy is `std * first-layer-column norm`; direct sensitivities are
inference derivatives, not PPO update gradients.

| Variant | R2 / R3 / R4 `std*weight` L2 | Max/min ratio | CV | Balance vs raw |
|---|---:|---:|---:|---|
| `V3_RAW` | 0.109809 / 0.224721 / 0.249700 | 2.273954 | 0.312809 | reference |
| `V3_ZSCORE_GLOBAL` | 0.372224 / 0.838024 / 0.619919 | 2.251398 | 0.311922 | yes |
| `V3_GROUP_STANDARDIZED` | 0.372224 / 0.838024 / 0.619919 | 2.251398 | 0.311922 | yes |
| `V3_VARIANCE_BALANCED` | 0.081896 / 0.378284 / 0.234432 | 4.619061 | 0.522667 | no |
| `V3_WHITENED_RELATIONAL` | 0.372224 / 0.838024 / 0.510078 | 2.251398 | 0.340696 | no |
| `V3_COMPACT_15` | 0.210632 / 0.226136 / 0.018262 | 12.383042 | 0.623370 | no |
| `V3_COMPACT_8` | 0.210632 / 0.215897 / 0.000000 | 1.024997 | 0.012344 | yes |
| `NORMALIZE_R2_ONLY` | 0.372224 / 0.224721 / 0.249700 | 1.656383 | 0.228400 | yes |
| `NORMALIZE_R3_ONLY` | 0.109809 / 0.838024 / 0.249700 | 7.631685 | 0.790433 | no |
| `NORMALIZE_R4_ONLY` | 0.109809 / 0.224721 / 0.249700 | 5.645458 | 0.686719 | no |

For raw V3 on the 658-state analysis bundle, selected-logit gradient norms
were R2/R3/R4 = 0.223353/0.604138/0.421733 and value-gradient norms were
0.041915/0.170475/0.056753. R3 remains the largest direct sensitivity while
R4 remains the largest raw std-weight proxy.

## Critic Calibration

The target is the fixed F5 D0-action counterfactual continuation mean
terminal-rank reward. It is explicitly an off-policy diagnostic reference,
not a ground-truth value label.

The critic gate is MAE improvement versus `V3_RAW >= 0.015` OR RMSE
improvement versus `V3_RAW >= 0.030`.

| Variant / control | MAE | RMSE | MAE improvement vs raw | RMSE improvement vs raw | Gate |
|---|---:|---:|---:|---:|---|
| D0 | 0.479856 | 0.557433 | +0.018168 | +0.060508 | control |
| V2 | 0.463761 | 0.535144 | +0.034263 | +0.082797 | control |
| `V3_RAW` | 0.498023 | 0.617941 | +0.000000 | +0.000000 | reference |
| `V3_ZSCORE_GLOBAL` | 0.514621 | 0.620736 | -0.016598 | -0.002795 | FAIL |
| `V3_GROUP_STANDARDIZED` | 0.514621 | 0.620736 | -0.016598 | -0.002795 | FAIL |
| `V3_VARIANCE_BALANCED` | 0.498683 | 0.610870 | -0.000659 | +0.007071 | FAIL |
| `V3_WHITENED_RELATIONAL` | 0.582788 | 0.722066 | -0.084765 | -0.104125 | FAIL |
| `V3_COMPACT_15` | 0.499072 | 0.615259 | -0.001049 | +0.002682 | FAIL |
| `V3_COMPACT_8` | 0.498902 | 0.613470 | -0.000879 | +0.004471 | FAIL |
| `NORMALIZE_R2_ONLY` | 0.488280 | 0.597132 | +0.009743 | +0.020809 | FAIL |
| `NORMALIZE_R3_ONLY` | 0.547786 | 0.671594 | -0.049763 | -0.053652 | FAIL |
| `NORMALIZE_R4_ONLY` | 0.476193 | 0.579341 | +0.021830 | +0.038600 | PASS |

`NORMALIZE_R4_ONLY` is therefore a critic-only partial signal; it does not
pass the policy gate.

## Policy Stabilization

The policy gate uses HIGH_PLUS_MIXED (163 states): KL reduction versus the
raw V3 reference must be at least 20% while action-mismatch increase is at
most 5 percentage points. KL is `KL(variant || V2)`; KL to D0 is also shown.

| Variant | KL to V2 | KL to D0 | KL reduction vs raw | Mismatch | Delta mismatch pp | Entropy | Top-1 | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `V3_RAW` | 0.413684 | 0.859165 | 0.00% | 54.60% | +0.00 | 0.9545 | 0.6071 | reference |
| `V3_ZSCORE_GLOBAL` | 0.534897 | 0.864177 | -29.30% | 62.58% | +7.98 | 0.9572 | 0.6046 | FAIL |
| `V3_GROUP_STANDARDIZED` | 0.534897 | 0.864177 | -29.30% | 62.58% | +7.98 | 0.9572 | 0.6046 | FAIL |
| `V3_VARIANCE_BALANCED` | 0.482037 | 0.940383 | -16.52% | 54.60% | +0.00 | 0.9131 | 0.6277 | FAIL |
| `V3_WHITENED_RELATIONAL` | 0.328970 | 0.481528 | +20.48% | 58.90% | +4.29 | 1.0778 | 0.5417 | PASS |
| `V3_COMPACT_15` | 0.191493 | 0.467173 | +53.71% | 50.92% | -3.68 | 1.1679 | 0.4923 | PASS |
| `V3_COMPACT_8` | 0.192970 | 0.472662 | +53.35% | 50.92% | -3.68 | 1.1657 | 0.4950 | PASS |
| `NORMALIZE_R2_ONLY` | 0.370681 | 0.764848 | +10.40% | 53.37% | -1.23 | 1.0289 | 0.5654 | FAIL |
| `NORMALIZE_R3_ONLY` | 0.526946 | 0.946279 | -27.38% | 58.28% | +3.68 | 0.8876 | 0.6418 | FAIL |
| `NORMALIZE_R4_ONLY` | 0.437205 | 0.847391 | -5.69% | 58.28% | +3.68 | 0.9745 | 0.5952 | FAIL |

No variant showed entropy collapse, near-deterministic pathology, NaN, or Inf.

### High-R2

| Variant | Action mismatch vs V2 | KL vs V2 | Entropy | Top-1 |
|---|---:|---:|---:|---:|
| `V3_RAW` | 64.00% | 0.395631 | 1.1920 | 0.4910 |
| `V3_COMPACT_15` | 56.00% | 0.194161 | 1.3295 | 0.4255 |
| `V3_COMPACT_8` | 56.00% | 0.196222 | 1.3282 | 0.4261 |
| `V3_WHITENED_RELATIONAL` | 76.00% | 0.413600 | 1.2009 | 0.4906 |

### High-R3

| Variant | Action mismatch vs V2 | KL vs V2 | Entropy | Top-1 |
|---|---:|---:|---:|---:|
| `V3_RAW` | 48.00% | 0.883024 | 0.6865 | 0.7345 |
| `V3_COMPACT_15` | 48.00% | 0.320730 | 1.1559 | 0.4805 |
| `V3_COMPACT_8` | 48.00% | 0.328586 | 1.1416 | 0.4955 |
| `V3_WHITENED_RELATIONAL` | 64.00% | 0.518383 | 1.0707 | 0.5366 |

### High-R4

| Variant | Action mismatch vs V2 | KL vs V2 | Entropy | Top-1 |
|---|---:|---:|---:|---:|
| `V3_RAW` | 60.00% | 0.379693 | 0.9662 | 0.6080 |
| `V3_COMPACT_15` | 52.00% | 0.205711 | 1.1478 | 0.5083 |
| `V3_COMPACT_8` | 60.00% | 0.207198 | 1.1481 | 0.5074 |
| `V3_WHITENED_RELATIONAL` | 72.00% | 0.375181 | 1.0433 | 0.5490 |

Full per-variant policy tables, including KL to D0 and MIXED_500, are in
`runs/strategy_diagnostics/stage_f8_2/policy/summary.json`.

## Hidden Activation

Cosine/CKA compare V2 activations with each unchanged-V3 behavior variant on
HIGH_PLUS_MIXED. The candidate activation norm ratio is relative to V2.

| Variant | First hidden cosine | Second hidden cosine | Logit cosine | Second hidden CKA | Logit norm ratio |
|---|---:|---:|---:|---:|---:|
| `V3_RAW` | 0.953886 | 0.954160 | 0.929875 | 0.649933 | 1.1572 |
| `V3_ZSCORE_GLOBAL` | 0.927362 | 0.936929 | 0.922232 | 0.286241 | 1.1554 |
| `V3_VARIANCE_BALANCED` | 0.948515 | 0.949241 | 0.927293 | 0.593449 | 1.1508 |
| `V3_WHITENED_RELATIONAL` | 0.954850 | 0.958938 | 0.932673 | 0.538072 | 1.1524 |
| `V3_COMPACT_15` | 0.976095 | 0.970788 | 0.937769 | 0.782589 | 1.1413 |
| `V3_COMPACT_8` | 0.976195 | 0.970823 | 0.937783 | 0.785914 | 1.1414 |
| `NORMALIZE_R2_ONLY` | 0.957836 | 0.956862 | 0.931014 | 0.600106 | 1.1418 |
| `NORMALIZE_R3_ONLY` | 0.932274 | 0.940103 | 0.923556 | 0.374660 | 1.1731 |
| `NORMALIZE_R4_ONLY` | 0.947772 | 0.949791 | 0.928032 | 0.490628 | 1.1507 |

Compact variants improve activation similarity relative to raw V3, but
activation similarity alone does not satisfy the critic gate or authorize
training.

## Rollout Return / Value Alignment

The persisted return and GAE are reused from F8.1. For every behavior-changing
variant, these are off-policy references. Value error is measured against the
persisted return; advantage-sign consistency compares `sign(return - value)`
with the persisted GAE sign.

| Persisted behavior source | Re-evaluated model | Sample rows | Value MAE | Value RMSE | Advantage-sign consistency |
|---|---|---:|---:|---:|---:|
| V2 | V2 | 1,984 | 0.114088 | 0.212295 | 1.0000 |
| V2 | `V3_RAW` | 1,984 | 0.173547 | 0.223088 | 0.4728 |
| V2 | `V3_COMPACT_15` | 1,984 | 0.148221 | 0.223376 | 0.6220 |
| V2 | `V3_COMPACT_8` | 1,984 | 0.148611 | 0.223200 | 0.6215 |
| V2 | `V3_WHITENED_RELATIONAL` | 1,984 | 0.210056 | 0.303570 | 0.6416 |
| V3 | V3 raw | 1,975 | 0.103623 | 0.200727 | 1.0000 |
| V3 | `NORMALIZE_R4_ONLY` | 1,975 | 0.102532 | 0.189492 | 0.8420 |
| V3 | `V3_COMPACT_15` | 1,975 | 0.177218 | 0.268720 | 0.7114 |
| V3 | `V3_COMPACT_8` | 1,975 | 0.176616 | 0.267598 | 0.7139 |
| V3 | `V3_WHITENED_RELATIONAL` | 1,975 | 0.259677 | 0.358269 | 0.6977 |

The full HIGH_R2/HIGH_R3/HIGH_R4/LOW_RELATIONAL strata for every variant are
in `runs/strategy_diagnostics/stage_f8_2/rollout_alignment/summary.json`.
The saved-behavior rechecks passed: V2 max value delta `5.66e-7`, max selected
log-prob delta `9.52e-7`; V3 max value delta `6.26e-7`, max selected log-prob
delta `2.36e-6`. Entropy was recomputed because F8.1 JSONL did not persist it.

## R2-Specific Probe

The R2-local probe evaluates raw, z-scored, local whitened, and
compact-conditioned coordinates. Policy values below are HIGH_PLUS_MIXED
against V2; critic deltas are raw-minus-variant.

| Probe | Rank / effective rank | Condition | Critic MAE delta | Policy KL | Policy mismatch | Influence proxy | Logit grad norm | Value grad norm |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| R2 raw | 4 / 1.5011 | 1.1538e8 | +0.000000 | 0.413684 | 54.60% | 0.109809 | 0.223353 | 0.041915 |
| R2 z-score | 4 / 1.7904 | 1.2371e8 | +0.009743 | 0.370681 | 53.37% | 0.372224 | 0.214768 | 0.043460 |
| R2 whitened | 4 / 4.0000 | 1.000001 | +0.000549 | 0.353714 | 56.44% | 0.372224 | 0.214259 | 0.043231 |
| R2 compact-conditioned | 4 / 1.5011 | 1.1538e8 | +0.012616 | 0.355541 | 56.44% | 0.115693 | 0.214540 | 0.043174 |

R2 compact conditioning improves neither registered gate: its critic MAE
improvement remains below 0.015 and its policy KL reduction is below 20%.

## R3-Specific Probe

R3 local dimension 6 is constant and zero. Neutralizing it produces exactly
the raw result, which is structural redundancy with no current frozen policy
effect. Z-scoring only the nonconstant R3 dimensions is equivalent to the
R3 group-standardized probe here and worsens both critic and policy alignment.

| Probe | Rank / effective rank | Condition | Critic MAE delta | Policy KL | Policy mismatch | Influence proxy | Logit grad norm | Value grad norm |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| R3 raw | 6 / 4.0158 | 16.2693 | +0.000000 | 0.413684 | 54.60% | 0.224721 | 0.604138 | 0.170475 |
| R3 constant-dim-neutralized | 6 / 4.0158 | 16.2693 | +0.000000 | 0.413684 | 54.60% | 0.224721 | 0.604138 | 0.170475 |
| R3 nonconstant z-score | 6 / 5.0940 | 2.6449 | -0.049763 | 0.526946 | 58.28% | 0.838024 | 0.542203 | 0.168433 |
| R3 group-standardized | 6 / 5.0940 | 2.6449 | -0.049763 | 0.526946 | 58.28% | 0.838024 | 0.542203 | 0.168433 |

## R4-Specific Probe

R4 z-score passes the critic gate (+0.021830 MAE, +0.038600 RMSE) but fails
policy stabilization. R4 variance balancing has only a negligible critic
effect and does not pass a policy gate.

| Probe | Rank / effective rank | Condition | Critic MAE delta | Policy KL | Policy mismatch | Influence proxy | Logit grad norm | Value grad norm |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| R4 raw | 5 / 3.5793 | 3.6388 | +0.000000 | 0.413684 | 54.60% | 0.249700 | 0.421733 | 0.056753 |
| R4 z-score | 5 / 4.1920 | 2.4583 | +0.021830 | 0.437205 | 58.28% | 0.619919 | 0.390278 | 0.057926 |
| R4 variance-balanced | 5 / 3.5793 | 3.6388 | +0.000107 | 0.409083 | 54.60% | 0.234432 | 0.420315 | 0.056757 |

## Exact Whitening Equivalence

The virtual first-layer compensation check was performed without training:

- Global z-score and group-standardized virtual models reproduced V3 logits,
  values, and masked probabilities within approximately `4e-7`, with zero
  action mismatch.
- Variance-balanced virtual reparameterization reproduced outputs within
  approximately `2e-7`, with zero action mismatch.
- Full rank-15 compact and whitened virtual coordinates reproduced outputs
  within approximately `4e-7`, with zero action mismatch.
- This proves functional equivalence of the coordinate mapping on the frozen
  subspace; it does not prove that the unadjusted V3 network can use those
  coordinates.

## Compact Reconstruction

`V3_COMPACT_15` has reconstruction RMSE `8.20e-9`, rank 15, and preserves all
observed independent relational information. `V3_COMPACT_8` has reconstruction
RMSE `0.084405`, retains `93.6036%` of the reference variance, and changes
the behavior even under the virtual compensated model (max value delta
`0.067705`, max probability delta `0.063372`, action mismatch `1.3678%`).

The behavior-changing compact-15 and compact-8 variants both pass the policy
gate, but neither passes the critic gate. Compact-8 also carries measurable
information loss.

## Variant Ranking

The machine-readable ranking is in
`runs/strategy_diagnostics/stage_f8_2/ranking/summary.json`. The decision
ordering is:

1. V2 baseline — formal rollback/reference; not counted as a V3 scaling success.
2. `V3_COMPACT_15` — best candidate for the next frozen compact probe: full
   rank retained, policy gate passed, and exact compensated equivalence passed.
3. `V3_COMPACT_8` — nearly identical policy stabilization, but with
   `0.084405` reconstruction RMSE and information loss.
4. V3 raw — diagnostic reference, not a candidate improvement.
5. `V3_WHITENED_RELATIONAL` — policy gate passed, but critic calibration
   worsened substantially.

Axis-specific result: `NORMALIZE_R4_ONLY` is best on the critic metric alone;
the compact variants are best on policy displacement; no variant is jointly
positive.

## Scaling Gate

| Gate component | Result |
|---|---|
| Critic gate | `NORMALIZE_R4_ONLY` only among behavior-changing variants |
| Policy gate | `V3_WHITENED_RELATIONAL`, `V3_COMPACT_15`, `V3_COMPACT_8` |
| Confidence / finite / entropy guard | PASS; no NaN/Inf, collapse, or pathological spike |
| Public-info contract | PASS |
| Determinism / reproducibility | PASS; digest `7C80A1426426024CE99463AD195B9325451D078D13737A24B4F3A88C07E0F475` |
| No-update proof | PASS; optimizer updates 0, checkpoint directories unchanged, no `.pt` output |
| Overall | `SCALING_PARTIAL` |

## Rule-Integrity Future PPO Blocker

Regardless of this frozen result, any future PPO is blocked until a
`RULES_INTEGRITY_AUDIT` passes. The next training gate must precisely verify:

- staffed Hospice and University timing, occupancy, supply fallback, and
  Hacienda interaction;
- Captain multiple empty ships: with six corn and empty 5/6/7 ships, legal
  choices are `{6, 7}`; with six goods and empty 5/7, only 7 is legal; with
  four goods and empty 5/7, both are legal;
- Craftsman privilege timing: all normal production completes first, then the
  privilege selects one remaining producible good if supply remains.

F8.2 did not modify these rules.

## Model Recommendation

`KEEP 128-128`. No width change, trunk change, V2 change, or formal V3/schema
change is authorized by this diagnostic.

## Reward Recommendation

`KEEP terminal_rank`. No reward or shaping change is supported by this
off-policy frozen probe.

## Curriculum Recommendation

`KEEP FIXED / STOP TUNING`. No curriculum or opponent change is authorized.

## Next Experiment

Select exactly:

```text
S2_COMPACT_RELATIONAL_FROZEN_PROBE
```

This is a follow-up frozen diagnostic for compact/conditioned coordinates. It
does not authorize PPO. If a later prompt proposes PPO, the rule-integrity
blocker above remains in force.

## Validation

| Check | Result |
|---|---|
| F8.2 frozen probe and artifact validation | PASS |
| Protected checkpoint hashes | PASS; all three matched expected SHA-256 |
| Normalization statistics / constant dimension / zero variance | PASS |
| Whitening correctness | PASS; rank 15 and unit covariance within tolerance |
| Exact reparameterization equivalence | PASS |
| Compact reconstruction | PASS; rank-15 and rank-8 losses recorded |
| Policy KL / finite probabilities | PASS |
| Critic metric recomputation | PASS; 100 states |
| Activation extraction | PASS |
| Public-information audit | PASS; public digests and safe records validated |
| Seat rotation | PASS; seats 0/1/2/3 represented in both saved rollout sources |
| Saved-rollout fixed-seed/action replay | PASS; all sampled digests/features/actors/actions matched |
| Diagnostic reproducibility | PASS; repeated digest matched reference |
| `NO_UPDATE_PROOF` | PASS |
| `python -m pytest -q` | PASS — 226 passed in 61.69s |
| `ruff check src tests scripts validation` | PASS |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python -m mypy src\puerto_rico\rl` | PASS — no issues in 35 source files |
| `python scripts\validate_replays.py` | PASS — replay schema fields |
| `python scripts\validate_cross_process_replay.py --games 1 --seed 0` | PASS — 2 configurations, 536 decisions |

## Artifacts and Archive Paths

- Prompt used: `prompts/28_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_PROMPT.md`;
  it was already archived at its correct Prompt sequence number and was not
  duplicated.
- New report: `reports/31_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_REPORT.md`.
- Full ignored diagnostic artifacts: `runs/strategy_diagnostics/stage_f8_2/`.
- The ignored adapter and JSON artifacts were intentionally not staged.

## Git Handoff

- Branch: `analysis/stage-f8-2-scaling-normalization-probe`.
- Main was not modified, merged, tagged, rebased, reset, or force-pushed.
- Only this report is in scope for the F8.2 documentation commit; the commit
  hash and push result are recorded in the final agent handoff after staging
  and review.
