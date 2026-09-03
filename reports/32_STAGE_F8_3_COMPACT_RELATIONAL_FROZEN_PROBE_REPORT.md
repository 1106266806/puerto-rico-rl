# Stage F8.3 Compact Relational Frozen Probe Report

Date: 2026-09-04
Prompt: `prompts/29_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_PROMPT.md`
Prior reports: `reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md`, `reports/30_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md`, `reports/31_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_REPORT.md`
Branch: `analysis/stage-f8-3-compact-relational-frozen-probe`

## Executive Decision

Stage F8.3 completed as a read-only frozen diagnostic. No PPO training, optimizer
update, checkpoint write, promotion, reward change, curriculum change, model
schema change, or production-source-code change was performed.

The frozen compact gate is:

```text
COMPACT_FROZEN_STRONG_POSITIVE
```

The strong-positive candidates are `C11_GROUPWISE_COMPACT_FULL_RANK` and
`C9_R3_PCA_COMPACT`. `C1_PCA_COMPACT_15` is the policy-only winner, but it does
not pass the fixed off-policy critic gate. The next routed experiment is:

```text
C1_RULES_INTEGRITY_AUDIT
```

This is evidence for a compact-coordinate frozen probe, not causal evidence
that a future PPO run will improve. Future PPO remains blocked until the
rules-integrity checks in this report are completed.

## F8.2 Evidence Carried Forward

The probe reused the F8.2 frozen protocol and reproduced its anchors before
evaluating the new variants:

| Item | Frozen value |
|---|---:|
| Full relational reference rows | 6,763 |
| Unique analysis states | 658 |
| Critic states | 100 |
| High-signal states | 25 each for R2, R3, R4; 75 total |
| Mixed policy states | 500 |
| Persisted V2 rollout rows | 1,984 |
| Persisted V3 rollout rows | 1,975 |
| F8.2 V3 raw critic MAE / RMSE | 0.498023 / 0.617941 |
| F8.2 V3 raw policy KL to V2 | 0.413684 |
| F8.2 V3 raw policy mismatch to V2 | 54.60% |
| F8.2 compact-15 policy KL to V2 | 0.191493 |
| F8.2 compact-8 policy KL to V2 | 0.192970 |

The F6 record index was used for the relation-recovery probe. Its public
features are grouped as R2 next-round control, R3 role-beneficiary gaps, and
R4 public-threat signals. No hidden VP, hidden deck order, or other private
state was used.

## Protected Models

| Model | Checkpoint | SHA-256 | Parameter digest |
|---|---|---|---|
| D0 | `stage_d_curriculum/.../step_001300000.pt` | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` | `F9DB13EE2233A08D63F4C0D023E8EB2CA4E2977414787401BFD13A2FDD437598` |
| V2 | `stage_f7_v2_v3_ablation/v2/checkpoints/V2_step_001400000.pt` | `353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475` | `3E9FCA7F6F49D572695AC32766AF5FDAF603C35CF68DEF9D0304DBDD2B6CCEB0` |
| V3 | `stage_f7_v2_v3_ablation/v3/checkpoints/V3_step_001400000.pt` | `A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6` | `0C4B75CE217CFDFE5904230D726F213B3B9244B791BB91BAE93F0A97E102212B` |

Official Champion remains D0 at global 1.3M. Formal PPO observation baseline
remains V2 at global 1.4M. V3 at global 1.4M remains a rejected research
artifact/reference, not the formal baseline.

## Reproduction Gate

The F8.2 reproduction gate passed. Recomputed V3 raw critic and policy anchors
matched the saved F8.2 values, including raw policy KL `0.4136839807`, raw
action mismatch `0.5460122699`, critic MAE `0.4980232690`, and critic RMSE
`0.6179412042`.

Persisted behavior was independently rechecked from the saved F8.1 action
traces:

| Source behavior | Rows | Max value delta | Max selected-log-prob delta | Result |
|---|---:|---:|---:|---|
| V2 | 1,984 | 5.66e-7 | 9.52e-7 | PASS |
| V3 raw | 1,975 | 6.26e-7 | 2.36e-6 | PASS |

The full diagnostic was run twice. Both runs produced digest
`C5E0C13DCB20077D438CF0032B8A9190C11906B621509D17A80583294F7324FE`; the
second run reported reproducibility `PASS`.

## R2 Algebraic Redundancy

On all 6,763 rows, the fitted relations were:

| Relation | Slope | Intercept | R2 | Max residual | Residual RMSE |
|---|---:|---:|---:|---:|---:|
| dim1 from dim0 | 0.750000 | 0.250000 | 1.000000 | 9.80e-9 | 6.26e-9 |
| dim3 from dim0 | -0.546380 | 0.685892 | 0.962843 | 0.129226 | 0.041783 |

Dim1 is effectively an affine duplicate of dim0. Dim3 is strongly related but
not losslessly determined by dim0. The conservative R2 admission is therefore
three coordinates, not two.

| R2 candidate | Width | Reconstruction RMSE | Max error | Variance retained | Quality |
|---|---:|---:|---:|---:|---|
| Keep dim0 + dim2 | 2 | 0.013010 | 0.094259 | 0.997928 | LOSSY |
| Keep dim1 + dim2 | 2 | 0.013010 | 0.094259 | 0.997928 | LOSSY |
| Keep dim0 + dim2 + dim3 | 3 | 2.88e-9 | 1.40e-8 | 1.000000 | NEAR_LOSSLESS |
| Local PCA2 | 2 | 0.011774 | 0.077008 | 0.998303 | LOSSY |
| Local PCA3 | 3 | 2.30e-9 | 8.94e-9 | 1.000000 | LOSSLESS |

## R3 Constant Coordinate

Global relational index 10, local R3 dimension 6, was exactly zero on all
6,763 rows. Its unique value was `0.0`; maximum absolute value was `0.0`.
Removing it has zero reconstruction loss and zero rank loss. `C3` therefore
confirms a valid semantic deletion, but it is behaviorally identical to the
raw V3 input and does not stabilize policy outputs by itself.

## Group Effective Ranks

| Group | Nominal dimensions | Numerical rank | Effective rank | Nonzero condition number | Low-rank width | Variance retained |
|---|---:|---:|---:|---:|---:|---:|
| R2 | 4 | 4 | 1.5011 | 1.154e8 | 2 | 0.998303 |
| R3 | 7 | 6 | 4.0158 | 16.2693 | 5 | 0.998308 |
| R4 | 6 | 5 | 3.5793 | 3.6388 | 5 | 1.000000 |
| Combined | 17 | 15 | 7.8692 | 1.330e8 | — | — |

The low-rank rule was at least 97.5% retained variance per group. This admits
widths 2/5/5 for C12, but the relation-recovery gate shows that variance
retention alone is not sufficient for policy-relevant information retention.

## Compact Variant Definitions

| Variant | Width | Definition |
|---|---:|---|
| C0 V3 raw | 17 | Unchanged raw relational vector; frozen reference |
| C1 PCA compact-15 | 15 | Global centered PCA, first 15 scores |
| C2 PCA compact-8 | 8 | Global centered PCA, first 8 scores |
| C3 semantic drop constant | 16 | Remove R3 local dim6; canonical zero padding |
| C4 semantic compact R2 | 15 | Keep R2 dim0/dim2; R3/R4 raw |
| C5 semantic compact R2 + drop constant R3 | 14 | R2 dim0/dim2; R3 nonconstant raw dimensions; R4 raw |
| C6 semantic compact R2/R3 keep R4 | 14 | Local PCA2 in R2; local PCA6 in R3; R4 raw |
| C7 semantic minimal relational | 13 | Local PCA2 in R2; local PCA6 in R3; local PCA5 in R4 |
| C8 R2 PCA compact | 15 | Local PCA2 in R2; R3/R4 raw |
| C9 R3 PCA compact | 16 | Local PCA6 in R3; R2/R4 raw |
| C10 R4 PCA compact | 16 | Local PCA5 in R4; R2/R3 raw |
| C11 groupwise full-rank | 15 | All nonzero local PCA directions in each group |
| C12 groupwise low-rank | 12 | Smallest local PCA widths meeting 97.5% group variance |

All behavior-changing candidates were fed to the unchanged V3 network through
the frozen 17-coordinate padded interface. No production observation schema was
changed.

## Semantic Compact R2

C4 and C5 preserve feature-level labels and remove the affine duplicate and,
for C5, the R3 constant. Their reconstruction is highly accurate but lossy in
R2 (`RMSE 0.002924`, variance retained `0.999913`). Both fail the policy gate
because their KL reduction is only `8.27%`, and both fail the strict
information non-regression rule.

## Groupwise Compact Full-Rank

C11 has width 15 and lossless reconstruction (`RMSE 8.37e-16`, max error
`4.44e-15`). It passes the policy gate with KL `0.214290` versus V2, a `48.20%`
reduction versus raw, and mismatch `52.15%` versus raw `54.60%`. It passes the
critic gate with MAE/RMSE improvements of `0.031304`/`0.055149`, improves hidden
activation similarity, and retains relation-recovery performance within the
non-regression tolerance. It is one of the two strong-positive candidates.

## Groupwise Compact Low-Rank

C12 has width 12 and satisfies the group variance rule (`0.999479` combined
variance retained), but its reconstruction is lossy (`RMSE 0.007157`, max error
`0.270924`). It passes the policy and critic gates, but fails strict relation
recovery: R2 balanced accuracy/F1 fall by `0.09719`/`0.16278` versus raw. It is
therefore partial evidence, not a strong-positive candidate.

## Reconstruction Audit

| Variant | Width | RMSE | Max error | Variance retained | Quality |
|---|---:|---:|---:|---:|---|
| C0 raw | 17 | 2.99e-15 | 1.25e-14 | 1.000000 | LOSSLESS |
| C1 PCA15 | 15 | 9.36e-16 | 5.05e-15 | 1.000000 | LOSSLESS |
| C2 PCA8 | 8 | 0.079333 | 0.821589 | 0.936036 | LOSSY |
| C3 drop constant | 16 | 2.88e-15 | 1.11e-14 | 1.000000 | LOSSLESS |
| C4 semantic R2 | 15 | 0.002924 | 0.055417 | 0.999913 | LOSSY |
| C5 semantic R2+R3 | 14 | 0.002924 | 0.055417 | 0.999913 | LOSSY |
| C6 semantic R2/R3 | 14 | 0.002655 | 0.045745 | 0.999928 | LOSSY |
| C7 semantic minimal | 13 | 0.002655 | 0.045745 | 0.999928 | LOSSY |
| C8 R2 PCA | 15 | 0.002655 | 0.045745 | 0.999928 | LOSSY |
| C9 R3 PCA | 16 | 1.70e-15 | 9.84e-15 | 1.000000 | LOSSLESS |
| C10 R4 PCA | 16 | 2.30e-15 | 1.03e-14 | 1.000000 | LOSSLESS |
| C11 groupwise full-rank | 15 | 8.37e-16 | 4.44e-15 | 1.000000 | LOSSLESS |
| C12 groupwise low-rank | 12 | 0.007157 | 0.270924 | 0.999479 | LOSSY |

The best width among lossless compact representations is 15, shared by C1 and
C11. C11 is preferred for the evidence router because it preserves group
structure and passes the critic/information gates; C1 has the best policy-only
KL but fails the critic gate.

## Signal Attenuation Audit

The V3 first-layer weights were unchanged. Mean relational contribution and its
mean ratio to the base contribution were:

| Variant | Relational contribution L2 mean | Relational/base ratio |
|---|---:|---:|
| C0 raw | 0.705602 | 0.155293 |
| C1 PCA15 | 0.289678 | 0.063441 |
| C7 semantic minimal | 0.363220 | 0.079160 |
| C9 R3 PCA | 0.663016 | 0.146772 |
| C11 groupwise full-rank | 0.363806 | 0.079289 |
| C12 groupwise low-rank | 0.363026 | 0.079108 |

The policy gains are therefore explained by both coordinate geometry and a
substantial reduction in relational signal amplitude. The matched-amplitude
test below retains policy-gate passes for several candidates but degrades their
KL relative to unscaled coordinates. Verdict:

```text
COMPACT_PLUS_ATTENUATION
```

This is a frozen diagnostic attribution, not a causal decomposition.

## Amplitude Sweep

The raw V3 relational vector was multiplied by alpha without changing network
weights.

| Alpha | Policy KL to V2 | KL reduction vs raw | Mismatch delta | Policy gate | Critic MAE / RMSE | Rollout MAE / RMSE |
|---:|---:|---:|---:|---|---:|---:|
| 0.00 | 0.199083 | 51.88% | -3.68 pp | PASS | 0.481960 / 0.586195 | 0.138695 / 0.218105 |
| 0.25 | 0.238767 | 42.28% | -1.23 pp | PASS | 0.484965 / 0.593604 | 0.135819 / 0.214373 |
| 0.50 | 0.289880 | 29.93% | -0.61 pp | PASS | 0.488292 / 0.601503 | 0.134718 / 0.212161 |
| 0.75 | 0.349097 | 15.61% | -1.23 pp | FAIL | 0.492445 / 0.609625 | 0.135565 / 0.211457 |
| 1.00 | 0.413684 | 0.00% | 0.00 pp | FAIL | 0.498023 / 0.617941 | 0.138664 / 0.212228 |
| 1.25 | 0.481184 | -16.32% | +1.23 pp | FAIL | 0.504309 / 0.626492 | 0.144121 / 0.214401 |

The best policy KL in this sweep is alpha `0.00`, which is strong evidence that
attenuation matters. It does not authorize deleting relational information or
training a new policy.

## Matched-Amplitude Compact Test

Each compact representation was rescaled to match the raw mean first-layer
relational contribution norm `0.705602`.

| Variant | Matched scale beta | Policy KL | KL reduction | Mismatch delta | Policy gate | Critic MAE / RMSE |
|---|---:|---:|---:|---:|---|---:|
| C1 PCA15 | 2.4358 | 0.239230 | 42.17% | +0.61 pp | PASS | 0.542511 / 0.672556 |
| C2 PCA8 | 2.5054 | 0.236017 | 42.95% | -0.61 pp | PASS | 0.542772 / 0.669268 |
| C6 semantic R2/R3 | 1.6887 | 0.309116 | 25.28% | 0.00 pp | PASS | 0.461688 / 0.559944 |
| C7 semantic minimal | 1.9426 | 0.263899 | 36.21% | +4.91 pp | PASS | 0.462329 / 0.557199 |
| C9 R3 PCA | 1.0642 | 0.323362 | 21.83% | -1.84 pp | PASS | 0.479185 / 0.594703 |
| C11 groupwise full-rank | 1.9395 | 0.264260 | 36.12% | +4.91 pp | PASS | 0.462416 / 0.557248 |
| C12 groupwise low-rank | 1.9437 | 0.265203 | 35.89% | +4.91 pp | PASS | 0.462759 / 0.557446 |

The matched-amplitude policy winner is C2, but its matched critic calibration is
poor. Geometry is not disproven, because compact candidates retain policy gains
after matching; attenuation is also supported because matching materially
reduces the unscaled policy advantage. Overall geometry signal: `MIXED`.

## Critic Calibration

The target is the fixed F5 D0-action counterfactual continuation mean terminal
rank. It is an off-policy diagnostic reference, not a ground-truth value label.

| Model/variant | MAE | RMSE | Gate |
|---|---:|---:|---|
| V2 control | 0.463761 | 0.535144 | PASS/control |
| C0 V3 raw | 0.498023 | 0.617941 | reference |
| C1 PCA15 | 0.499072 | 0.615259 | FAIL |
| C2 PCA8 | 0.498902 | 0.613470 | FAIL |
| C6 semantic R2/R3 | 0.466694 | 0.565276 | PASS |
| C7 semantic minimal | 0.466571 | 0.562652 | PASS |
| C9 R3 PCA | 0.478728 | 0.593858 | PASS |
| C11 groupwise full-rank | 0.466719 | 0.562793 | PASS |
| C12 groupwise low-rank | 0.466725 | 0.562737 | PASS |

The fixed gate is MAE improvement at least `0.015` OR RMSE improvement at least
`0.030` versus C0 raw. The strongest compact candidates meeting this gate are
C11, C7, C6, C12, C9, and C8. C1 is not admitted as a strong positive because
its critic improvement is insufficient.

## Policy Stabilization

The aggregate policy set is 75 high-signal states plus 500 mixed states. The
policy gate requires at least 20% KL reduction versus C0 raw, mismatch increase
at most 5 percentage points, and no entropy/top-1 pathology.

| Variant | KL to V2 | KL reduction vs raw | Mismatch vs V2 | Delta vs raw | Gate |
|---|---:|---:|---:|---:|---|
| C0 raw | 0.413684 | 0.00% | 54.60% | 0.00 pp | reference |
| C1 PCA15 | 0.191493 | 53.71% | 50.92% | -3.68 pp | PASS |
| C2 PCA8 | 0.192970 | 53.35% | 50.92% | -3.68 pp | PASS |
| C3 drop constant | 0.413684 | 0.00% | 54.60% | 0.00 pp | FAIL |
| C4 semantic R2 | 0.379490 | 8.27% | 53.99% | -0.61 pp | FAIL |
| C5 semantic R2+R3 | 0.379490 | 8.27% | 53.99% | -0.61 pp | FAIL |
| C6 semantic R2/R3 | 0.255395 | 38.26% | 52.76% | -1.84 pp | PASS |
| C7 semantic minimal | 0.214275 | 48.20% | 51.53% | -3.07 pp | PASS |
| C8 R2 PCA | 0.355827 | 13.99% | 56.44% | +1.84 pp | FAIL |
| C9 R3 PCA | 0.313927 | 24.11% | 52.15% | -2.45 pp | PASS |
| C10 R4 PCA | 0.335303 | 18.95% | 53.37% | -1.23 pp | FAIL |
| C11 groupwise full-rank | 0.214290 | 48.20% | 52.15% | -2.45 pp | PASS |
| C12 groupwise low-rank | 0.215138 | 47.99% | 52.15% | -2.45 pp | PASS |

The policy-only winner is C1 PCA15. The evidence router uses the stricter
multi-gate result, which selects C11/C9 as strong-positive candidates.

## Hidden Activation

Compared with V2 on HIGH_PLUS_MIXED, C0 raw second-hidden cosine was `0.954160`.
Key compact values were:

| Variant | Second-hidden cosine | Policy-logit cosine | Activation result |
|---|---:|---:|---|
| C1 PCA15 | 0.970788 | 0.937769 | improves |
| C2 PCA8 | 0.970823 | 0.937783 | improves |
| C7 semantic minimal | 0.969150 | 0.937166 | improves |
| C9 R3 PCA | 0.961246 | 0.933575 | improves |
| C11 groupwise full-rank | 0.969144 | 0.937163 | improves |
| C12 groupwise low-rank | 0.969118 | 0.937149 | improves |

C2 is the activation-similarity winner, while C11 is the strongest candidate
under the combined policy, critic, information, and activation criteria.

## Rollout Value Alignment

The rollout probe replayed persisted F8.1 traces only. The 3,959-row combined
sample consists of the 1,984 V2-source rows and 1,975 V3-source rows. Behavior
changing candidates are off-policy; persisted GAE is retained as a reference,
not treated as on-policy GAE for each compact candidate.

| Variant | Combined value MAE | Combined value RMSE | Interpretation |
|---|---:|---:|---|
| C0 raw | 0.138664 | 0.212228 | frozen reference |
| C1 PCA15 | 0.162686 | 0.247039 | worse value alignment |
| C2 PCA8 | 0.162582 | 0.246351 | worse value alignment |
| C7 semantic minimal | 0.141672 | 0.215732 | near raw, not better |
| C9 R3 PCA | 0.138823 | 0.208393 | similar MAE, lower RMSE |
| C11 groupwise full-rank | 0.141595 | 0.215700 | near raw, not better |
| C12 groupwise low-rank | 0.141969 | 0.216147 | near raw, not better |

This does not establish a rollout return improvement. It does establish that the
saved traces can be deterministically replayed and evaluated under the frozen
candidate transformations.

## Information-Recovery Probe

The probe fit a closed-form ridge linear classifier on the F6 train split and
reported test balanced accuracy / macro F1. Split counts were train 4,066,
validation 1,372, and test 1,325.

| Variant | Width | R2 BA / F1 | R3 BA / F1 | R4 BA / F1 | Strict non-regression |
|---|---:|---:|---:|---:|---|
| C0 raw | 17 | 0.7254 / 0.7555 | 0.4007 / 0.3935 | 1.0000 / 1.0000 | PASS |
| C1 PCA15 | 15 | 0.7335 / 0.7624 | 0.3927 / 0.3817 | 1.0000 / 1.0000 | PASS |
| C2 PCA8 | 8 | 0.6099 / 0.5757 | 0.3906 / 0.3745 | 1.0000 / 1.0000 | FAIL |
| C7 semantic minimal | 13 | 0.6313 / 0.5983 | 0.3899 / 0.3796 | 1.0000 / 1.0000 | FAIL |
| C9 R3 PCA | 16 | 0.7254 / 0.7555 | 0.4007 / 0.3935 | 1.0000 / 1.0000 | PASS |
| C11 groupwise full-rank | 15 | 0.7335 / 0.7624 | 0.3927 / 0.3817 | 1.0000 / 1.0000 | PASS |
| C12 groupwise low-rank | 12 | 0.6283 / 0.5927 | 0.3880 / 0.3734 | 1.0000 / 1.0000 | FAIL |

The strict tolerance was 0.02 per metric and label group. C11 and C9 pass this
information non-regression check; C1 also passes it, but remains critic-gate
negative.

## Semantic Interpretability

The source semantics remain explicit and public:

- R2: `NEXT_ROUND_POSITION`, `NEXT_ROUND_INITIATIVE`,
  `NEXT_ROUND_ROLE_AVAILABILITY`, and `NEXT_ROUND_ROLE_CONTROL_RISK`.
- R3: role-beneficiary gaps for Settler, Mayor, Builder, Craftsman, Trader,
  Captain, and Prospector.
- R4: public-threat rank, public opponent-relative threat values, and public
  gaps to the strongest and second opponent.

C3/C4/C5 retain raw semantic labels and are the easiest to inspect. C1/C2 use
global PCA and are low interpretability. C9/C10/C11/C12 use group-local PCA
coordinates and therefore have mixed interpretability: the group identity is
semantic, while each coordinate is a local geometry component. C7 is grouped
semantically but its retained coordinates are also local PCA components, not
one-to-one raw feature labels.

## Candidate Ranking

The router ranking, after policy gate, critic gate, information non-regression,
policy KL, and critic MAE tie-breaking, was:

```text
C11_GROUPWISE_COMPACT_FULL_RANK
C9_R3_PCA_COMPACT
C7_SEMANTIC_MINIMAL_RELATIONAL
C12_GROUPWISE_COMPACT_LOW_RANK
C6_SEMANTIC_COMPACT_R2_R3_KEEP_R4
C1_PCA_COMPACT_15
C2_PCA_COMPACT_8
C8_R2_PCA_COMPACT
C10_R4_PCA_COMPACT
C3_SEMANTIC_DROP_CONSTANT
C4_SEMANTIC_COMPACT_R2
C5_SEMANTIC_COMPACT_R2_PLUS_DROP_CONSTANT_R3
```

Strong-positive set: `C11_GROUPWISE_COMPACT_FULL_RANK`,
`C9_R3_PCA_COMPACT`. Partial set: C11, C9, C7, C12, C6, C1, C2, and C8 in
the router's partial-evidence classification. The router's policy-only best
compact is C1; its semantic policy-only best is C7.

## Compact Admission Gate

The compact frozen admission gate is `COMPACT_FROZEN_STRONG_POSITIVE` because
C11 and C9 jointly satisfy policy, critic, hidden activation, and strict
information non-regression checks, while not being classified as attenuation
only. This admits them as candidates for a future controlled ablation design,
not as an authorization to run that ablation now.

## Rule-Integrity PPO Blocker

The mandatory future-PPO rule gate remains pending:

| Check | Status |
|---|---|
| Hospice / University staffed behavior | PENDING |
| Captain 5/6/7 cargo constraints plus 6-corn case | PENDING |
| Craftsman timing and production semantics | PENDING |

Therefore:

```text
Future PPO: BLOCKED
PPO authorized: NO
```

## Model Recommendation

```text
KEEP 128-128
```

F8.3 does not justify changing the shared MLP width or hidden architecture.

## Reward Recommendation

```text
KEEP terminal_rank
```

No reward shaping change is supported or authorized by this frozen probe.

## Curriculum Recommendation

```text
KEEP FIXED / STOP
```

No curriculum or opponent-mixture change is supported or authorized by this
stage.

## Next Experiment

```text
C1_RULES_INTEGRITY_AUDIT
```

After the audit passes, a future controlled compact PPO ablation may be designed
against V2. Until then, no PPO smoke, optimizer update, checkpoint, or promotion
is permitted by this result.

## Validation

| Check | Result |
|---|---|
| `python -m pytest -q` | PASS — 226 passed in 49.50s |
| `ruff check src tests scripts validation` | PASS |
| `python -m mypy src\\puerto_rico\\rl` | PASS — 35 source files |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python scripts\\validate_replays.py` | PASS — schema check, no file supplied |
| `python scripts\\validate_cross_process_replay.py --games 1 --seed 0` | PASS — 2 configurations, 536 decisions |
| F8.3 probe `python runs\\strategy_diagnostics\\stage_f8_3\\probe.py` | PASS; run twice |
| F8.3 diagnostic reproducibility | PASS; digest repeated exactly |
| F8.3 validation JSON | PASS; no failed checks |
| Optimizer updates | 0 |
| Checkpoint writer called | false |
| Protected parameter hashes | unchanged |
| Protected checkpoint SHA | unchanged; see Protected Models |
| Public replay / saved rollout replay | PASS |
| Cross-process replay | PASS |

## Git Handoff

- Prompt archive used: `prompts/29_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_PROMPT.md`.
- New report archive: `reports/32_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_REPORT.md`.
- The generated diagnostic implementation and JSON outputs are under the
  ignored path `runs/strategy_diagnostics/stage_f8_3/`; they are not staged.
- No files under `src/`, `tests/`, `scripts/`, or `validation/` were modified.
- Existing untracked historical prompt files `prompts/07` through `prompts/29`
  were preserved and are not part of this report commit.
- `main` was not modified. No tag was created or changed. Merge remains a user
  decision.
- The report is the only new tracked artifact for this stage and is intended to
  be saved in one documentation commit on the current development branch.
