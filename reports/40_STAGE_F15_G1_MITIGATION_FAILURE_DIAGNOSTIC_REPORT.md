# Stage F15 — G1 Mitigation Failure Diagnostic Report

## Executive Decision

结论：F14 的 G1 数值实现、provenance、head preservation、runtime health、recovery 和 determinism 均得到复现；但 G1 没有获得 policy-level admission。

- Official Champion：`D0`
- Formal Observation Baseline：`V2`
- G1 recommendation：`MORE EVIDENCE`
- Gradient-conflict hypothesis：`WEAKENED`
- Next route：`R3_M3_ROLE_SELECTION_DIAGNOSTIC`
- 本报告是冻结诊断，不是 formal holdout，也没有 promotion。

证据更支持“G1 改变了策略，M3 的策略级机制需要单独诊断”，而不是已经证明某个梯度冲突或 fallback 原因是唯一根因。所有归因均保持 descriptive，不声称 causal proof。

## Scope and Inputs

本阶段严格遵守 read-only scope：没有 PPO training、PPO smoke、`optimizer.step`、parameter update、训练新 checkpoint、curriculum/reward/network/observation/opponent-registry 修改或 promotion。

读取并复用了：

- `AGENTS.md`
- `prompts/35_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_PROMPT.md`
- `prompts/36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md`
- `reports/38_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md`
- `reports/39_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_REPORT.md`
- `runs/ppo_baseline/stage_f14_gradient_mitigation/`
- `runs/strategy_diagnostics/stage_f12/`
- `runs/strategy_diagnostics/stage_f13/`

F15 diagnostic outputs are under `runs/strategy_diagnostics/stage_f15/` and remain local/ignored.

## F14 Reproduction

| Check | Result |
| --- | --- |
| Projection rows | 218 |
| Fallback rows | 352 |
| Head mismatch | 0 |
| Diagnostic rows | 784 |
| Mixed retention mean / minimum | 0.9866 / 0.7132 |
| Gate A | FAIL, M3/D0×3 failed |
| Gate B at 1.4M | PASS |
| Gate C | FAIL |
| F14 reproduction | PASS |

F14 Gate C 的 exact two practical regressions 是：

1. `M9_S_OLD_QB_HHE`
2. `M10_S_NEW_QB_HHE`

## Protected Checkpoints

F15 只加载并校验以下冻结 checkpoint，SHA 全部 unchanged：

| Model | SHA-256 | Representation |
| --- | --- | --- |
| D0 | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` | formal-v2 |
| V2 | `16E32C12FBED9FB32051D526676EB60BB8C475E2A541B5C36E32C2CE3682F63F` | formal-v2 |
| C11 vanilla | `878B9E15C9ED427770F252F304A019E7FCCB5C124664CB84FCF5A2EF6FDF7EB8` | compact-c11 |
| C11 G1 | `D4C0B35A061236CAC61F49C2FCE8FA4F50FD0862788D23801FA088BECA4CF3EF` | compact-c11 |

## Fallback Attribution

Fallback taxonomy counts：

| Reason | Count |
| --- | ---: |
| `FALLBACK_CONTROL_EMPTY` | 84 |
| `FALLBACK_MIXED_EMPTY` | 268 |
| `FALLBACK_BOTH_EMPTY` | 0 |
| `FALLBACK_OTHER` | 0 |
| `PROJECTED_CONFLICT` | 218 |
| `ALIGNED_NO_PROJECTION` | 214 |

因此：fallback fraction = `352/784 = 0.4490`；projection fraction over all rows = `218/784 = 0.2781`；projection density over eligible opportunities = `218/(218+214) = 0.5046`，分类为 `INTERVENTION_DENSITY_HIGH`。剩余 16 行缺少 learner-seat/native-bucket provenance。

### Fallback Timing

| Window | Rows | Control empty | Mixed empty | Fallback fraction | Projected | Aligned | Eligible projection density |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.300–1.325M | 196 | 16 | 68 | 0.4286 | 48 | 64 | 0.4286 |
| 1.325–1.350M | 196 | 16 | 68 | 0.4286 | 68 | 44 | 0.6071 |
| 1.350–1.375M | 196 | 20 | 64 | 0.4286 | 54 | 58 | 0.4821 |
| 1.375–1.400M | 196 | 32 | 68 | 0.5102 | 48 | 48 | 0.5000 |

`FALLBACK_MIXED_EMPTY` 是主要 fallback reason；最后一个窗口的 control-empty 和 fallback fraction 较高，但没有足够时间分辨率把它连接到某个 policy 结果。

### Native-bucket Provenance

下表是按 PPO update sample mass 的 weighted association，不是把 composition 猜成 bucket，也不是把单个 runtime row 进行唯一因果标注。

| Runtime class | Anchor | Conversion | Expert | Mixed strategic | Strategic dual |
| --- | ---: | ---: | ---: | ---: | ---: |
| `FALLBACK_CONTROL_EMPTY` | 3.141 | 43.672 | 0.000 | 16.791 | 4.396 |
| `FALLBACK_MIXED_EMPTY` | 74.477 | 26.949 | 27.397 | 34.797 | 104.380 |
| `PROJECTED_CONFLICT` | 55.862 | 4.055 | 30.554 | 102.863 | 24.666 |
| `ALIGNED_NO_PROJECTION` | 56.583 | 6.570 | 23.407 | 108.247 | 19.194 |

learner-seat association 也没有明显单 seat 独占：`FALLBACK_CONTROL_EMPTY` 约 16.7–17.3%，`FALLBACK_MIXED_EMPTY` 约 66.1–68.3%，`PROJECTED_CONFLICT` 约 54.0–55.1%，其余为 aligned。F14 runtime log 没有 phase、role、round 字段，因此这些维度标记为 unavailable。

## M3 Expanded Diagnostic

这是 `EXPANDED M3 DIAGNOSTIC — NOT FORMAL HOLDOUT`。每个 model 2,000 games，balanced seats，1,000 seed-clustered bootstrap replicates。

| Candidate | First place (95% CI) | Mean rank (95% CI) | Score margin (95% CI) | VP (95% CI) |
| --- | --- | --- | --- | --- |
| D0 | 0.2720 [0.2655, 0.2785] | 2.4205 [2.4085, 2.4325] | -2.1265 [-2.2235, -2.0325] | 8.4075 [8.3499, 8.4675] |
| V2 | 0.4315 [0.4100, 0.4540] | 2.0120 [1.9705, 2.0520] | -1.3255 [-1.3925, -1.2645] | 8.4585 [8.3855, 8.5330] |
| C11 vanilla | 0.2095 [0.1945, 0.2245] | 2.7195 [2.6705, 2.7675] | -2.8790 [-2.9930, -2.7630] | 6.5320 [6.4585, 6.6031] |
| C11 G1 | 0.6070 [0.5855, 0.6290] | 1.5870 [1.5505, 1.6230] | -0.7835 [-0.8385, -0.7300] | 9.4225 [9.3510, 9.4875] |

Paired M3 deltas：

| Comparison | First-place delta (95% CI) | Rank improvement (95% CI) | Margin delta (95% CI) | VP delta (95% CI) |
| --- | --- | --- | --- | --- |
| G1 vs V2 | +0.1755 [0.1465, 0.2050] | +0.4250 [0.3730, 0.4780] | +0.5420 [0.4610, 0.6210] | +0.9640 [0.8605, 1.0640] |
| G1 vs vanilla | +0.3975 [0.3705, 0.4240] | +1.1325 [1.0710, 1.1890] | +2.0955 [1.9700, 2.2245] | +2.8905 [2.7910, 2.9825] |
| vanilla vs V2 | -0.2220 [-0.2465, -0.1970] | -0.7075 [-0.7675, -0.6490] | -1.5535 [-1.6820, -1.4270] | -1.9265 [-2.0240, -1.8280] |

### M3 Policy Divergence

| Pair | Symmetric KL mean / p90 | Top-1 mismatch | Top-probability delta | Top-2-gap delta | Value delta |
| --- | ---: | ---: | ---: | ---: | ---: |
| G1 vs V2 | 0.1949 / 0.4669 | 0.2020 | -0.0062 | -0.0033 | +0.0816 |
| G1 vs vanilla | 1.0945 / 2.5412 | 0.5340 | +0.0456 | +0.0597 | +0.0894 |
| vanilla vs V2 | 0.8082 / 2.1650 | 0.4070 | -0.0518 | -0.0630 | -0.0078 |

Entropy was computed from the frozen public-state probability vectors: G1 mean entropy is 0.6338, versus V2 0.6111 and vanilla 0.7231; entropy deltas are G1−V2 `+0.0228` and G1−vanilla `-0.0893`. This indicates a real policy-distribution change, not merely a checkpoint-label difference.

### M3 Action Taxonomy

Non-zero top-10 divergence categories in the 1,000-state public bundle were concentrated in three categories:

- G1 vs vanilla: `settler` 268 / 50.19%, `role_selection` 210 / 39.33%, `builder` 56 / 10.49%.
- G1 vs V2: `settler` 84 / 41.58%, `role_selection` 74 / 36.63%, `builder` 44 / 21.78%.
- vanilla vs V2: `settler` 184 / 45.21%, `role_selection` 162 / 39.80%, `builder` 61 / 14.99%.

The bundle had no non-zero categories beyond these three; it does not support claims about production, trading, shipping, endgame, threat targeting, or colonist allocation mechanisms.

### M3 Role-Choice Audit

On 431 public role-choice states, top-role counts were:

| Model | Builder | Mayor | Prospector | Settler | Trader |
| --- | ---: | ---: | ---: | ---: | ---: |
| D0 | 52 | 91 | 99 | 108 | 81 |
| V2 | 281 | 101 | 40 | 9 | 0 |
| C11 vanilla | 159 | 249 | 0 | 12 | 11 |
| C11 G1 | 320 | 45 | 48 | 9 | 9 |

The 2,000-game role-frequency audit shows the same concentration: G1 selected Builder 18,089 times, while vanilla selected Mayor 15,940 times. This is descriptive evidence for the next role-selection diagnostic, not a causal conclusion.

### M3 Counterfactuals

100 divergent public states were selected; each branch used 32 continuation seeds and four forced first-action branches (`D0_action`, `V2_action`, `VANILLA_action`, `G1_action`), for 12,800 continuation rows. Determinism passed.

| Forced branch vs D0 action | First place delta (95% CI) | Rank delta (95% CI) | Score-margin delta (95% CI) | Score delta (95% CI) | Rounds delta (95% CI) |
| --- | --- | --- | --- | --- | --- |
| V2 action | +0.3172 [0.2216, 0.4069] | -0.6138 [-0.8866, -0.3500] | +1.1522 [0.6203, 1.6959] | +0.7066 [0.2603, 1.1431] | +0.1669 [-0.0478, 0.3578] |
| Vanilla action | +0.2144 [0.1178, 0.3156] | -0.2691 [-0.4775, -0.0766] | +0.5878 [0.1169, 1.0384] | -0.6963 [-1.0375, -0.3622] | -0.7475 [-0.8653, -0.6319] |
| G1 action | +0.3403 [0.2569, 0.4231] | -0.8431 [-1.0234, -0.6669] | +1.6597 [1.3144, 2.0397] | +1.3894 [1.0644, 1.7069] | +0.1881 [0.0253, 0.3509] |

The current terminal-result schema emitted rank, score, score margin, rounds, and end conditions; it did not emit trading-income or shipping-VP fields, so those two requested counters are not asserted here. These are one-step forced-action continuation effects, not formal causal proof and not evidence that the G1 policy should be promoted.

## Projected vs Fallback Drift

The available F14 artifact supports update-level runtime rows and four milestone windows, but not a frozen policy/value snapshot at every window. It also lacks phase/role/round fields in the runtime log. Therefore the required projected-heavy versus fallback-heavy comparison of fixed-state M3 KL, fixed-state mixed KL, value drift, entropy drift, and role-choice drift is:

`INSUFFICIENT_TEMPORAL_RESOLUTION`

The global frozen M3 divergence above is valid, but it cannot be assigned to `PROJECTED_CONFLICT` versus `FALLBACK_*` windows. No intermediate checkpoint was fabricated. Consequently, this report does not claim that projection-heavy windows protect M3 or cause Gate-C mixed harm. The available gradient association is limited to the F14 diagnostics: projection norm mean `0.00763`, final-gradient-distortion mean `0.0562`, mixed-retention mean `0.9866`, minimum `0.7132`, cosine-before mean `-0.00524` (minimum `-0.7010`), cosine-after mean `0.06359`, and zero rows over the configured high-distortion/low-retention gates. A separately named “mean negative cosine corrected” field was not present in the artifact; the cosine summaries above are the supported proxies.

## Gate C Robustness

The F14 failed cells were re-evaluated together with all M7–M12 cells. Each cell used 2,016 games/model (84 paired seeds × 24 assignments), exceeding the 2,000 target, with 1,000 seed-clustered bootstrap replicates.

| Cell | First-place delta (95% CI) | Mean-rank improvement (95% CI) | Score-margin delta (95% CI) | Classification |
| --- | --- | --- | --- | --- |
| M7 `S_OLD_SLD_QB` | +0.0060 [-0.0179, +0.0317] | +0.3755 [+0.2902, +0.4608] | +2.2778 [+1.5313, +3.0377] | NO_REGRESSION |
| M8 `S_NEW_SLD_QB` | +0.0149 [-0.0064, +0.0362] | +0.3715 [+0.2902, +0.4563] | +1.7718 [+0.9266, +2.6513] | NO_REGRESSION |
| M9 `S_OLD_QB_HHE` | -0.0858 [-0.1195, -0.0536] | +0.0813 [-0.0233, +0.1820] | -0.0089 [-0.6900, +0.7044] | LIKELY_REGRESSION |
| M10 `S_NEW_QB_HHE` | -0.0992 [-0.1305, -0.0685] | +0.1667 [+0.0680, +0.2644] | -0.7287 [-1.4727, +0.0278] | LIKELY_REGRESSION |
| M11 `S_OLD_SLD_HHE` | -0.0332 [-0.0551, -0.0134] | +0.2207 [+0.1488, +0.2956] | +0.7619 [+0.1567, +1.4524] | LIKELY_REGRESSION |
| M12 `S_NEW_SLD_HHE` | -0.0015 [-0.0198, +0.0179] | +0.3304 [+0.2624, +0.3998] | +2.2594 [+1.5957, +2.9936] | NO_REGRESSION |

F15 therefore confirms the original M9/M10 practical regressions as likely regressions and identifies M11 as an additional point-estimate practical regression under the expanded sample. No cell was classified `ROBUST_REGRESSION`; the aggregate Gate-C result remains FAIL because the practical-regression count is 3, while the protocol limit is 1. This is not evidence that the F14 failures were merely milestone sampling noise.

Full mixed pattern: M7/M8/M12 pass the expanded non-regression classification; M9/M10/M11 remain likely regressions. All six cells improved mean rank versus vanilla, so mean-rank improvement alone is insufficient to admit G1.

## Critic / Value Calibration

### M3

| Model | Bias | MAE | RMSE | Pearson | Spearman |
| --- | ---: | ---: | ---: | ---: | ---: |
| D0 | +0.2684 | 0.6975 | 0.8095 | 0.2230 | 0.2072 |
| V2 | +0.2331 | 0.6818 | 0.7956 | 0.1927 | 0.1583 |
| C11 vanilla | +0.2253 | 0.6839 | 0.7985 | 0.1546 | 0.1284 |
| C11 G1 | +0.3147 | 0.7051 | 0.8297 | 0.1511 | 0.1227 |

G1 M3 MAE is only 3.09% above vanilla (`0.7051/0.6839`); this is not a strong critic-only explanation for the large policy divergence.

### Failed Mixed Cells

| Cell / Model | Bias | MAE | RMSE | Pearson | Spearman |
| --- | ---: | ---: | ---: | ---: | ---: |
| M9 / G1 | -0.0706 | 0.4646 | 0.5526 | 0.3886 | 0.3665 |
| M9 / vanilla | +0.1086 | 0.5675 | 0.6528 | 0.5301 | 0.4963 |
| M10 / G1 | -0.1104 | 0.4361 | 0.5258 | 0.3802 | 0.3758 |
| M10 / vanilla | +0.1144 | 0.5192 | 0.6104 | 0.5243 | 0.4903 |

Interpretation: `POLICY_DOMINANT`. This does not prove the critic is irrelevant; it means current evidence is more consistent with policy/action divergence than with critic degradation as the primary M3 explanation.

## Intervention Density and Magnitude

- Projection density: `0.5046` of eligible opportunities, classified `INTERVENTION_DENSITY_HIGH`.
- Projection fraction over all runtime rows: `0.2781`.
- Fallback fraction: `0.4490`.
- Mean projection norm: `0.00763`.
- Mean final-gradient distortion: `0.0562`.
- Mean mixed retention / minimum: `0.9866 / 0.7132`.
- High-distortion rows under configured gate: `0`.
- Low-retention rows under configured gate: `0`.

This weakens “intervention density too low” as a standalone explanation. It does not establish that the intervention is beneficial; M3 and Gate-C still show policy-level trade-offs.

## Hypothesis Matrix

| Hypothesis | Evidence for | Evidence against | Confidence |
| --- | --- | --- | --- |
| H1 G1 intervention density too low | fallback fraction 0.4490 | eligible density 0.5046, classified moderate/high | LOW |
| H2 fallback pattern biases control retention | mixed-empty dominates fallback; bucket association is non-uniform | no unique bucket label for an individual runtime row | LOW |
| H3 M3 failure is not gradient-conflict driven | G1/vanilla M3 top-1 mismatch 0.5340; M3 remains Gate-A failure | projection is numerically active in 218 eligible rows | MEDIUM |
| H4 G1 protects control but costs mixed | F14 Gate A M3 failed and Gate C had two regressions | expanded robustness is not uniformly harmful | MEDIUM |
| H5 G1 has no meaningful policy-level effect | none strong | counterfactual G1 margin CI is positive; M3 divergence is large | LOW |
| H6 Gate-C failure is sampling noise | no `ROBUST_REGRESSION` label | M9/M10 remain likely regressions and M11 also crosses point threshold | MEDIUM |
| H7 role-selection drift drives M3 | role-conditioned divergence and strong role concentration | concentration alone is not a mechanism | LOW |
| H8 critic drift drives M3 | G1 M3 MAE ratio vs vanilla is 1.0309 | policy divergence is large and mixed-cell G1 MAE is lower | LOW |

## Root-Cause Ranking

1. **M3 policy-level mechanism** — confidence `MEDIUM`. Supported by G1/vanilla top-1 mismatch 53.4%, KL 1.0945, role-selection concentration, and positive forced-action continuation effects. Counterevidence: the intervention/runtime path is not temporally linked to the policy states.
2. **Fallback/intervention attribution** — confidence `LOW`. Fallback is common and mixed-empty dominates, but current logs cannot identify a unique causal bucket/window mechanism.
3. **Gate-C mixed-cell robustness** — confidence `MEDIUM`. Expanded evaluation leaves three likely regressions, but their rank and margin intervals are mixed and none is classified robust.

## Router and Defaults

Next route: `R3_M3_ROLE_SELECTION_DIAGNOSTIC`.

Keep the following unchanged until the next diagnostic provides stronger evidence:

- Champion: D0
- Formal observation baseline: V2
- Network: 128–128
- Reward: `terminal_rank`
- Curriculum: fixed
- Opponent registry: fixed
- No G1 promotion and no formal holdout claim

## No-Update Proof

`NO_UPDATE_PROOF = PASS`

- optimizer.step calls: `0`
- parameter updates: `0`
- new trained checkpoint: `0`
- protected hashes unchanged: `true`
- no PPO training or PPO smoke run

## Validation

| Check | Result |
| --- | --- |
| `python -m pytest -q` | PASS — 288 passed |
| F15 diagnostic unit tests | PASS — 7 passed |
| `ruff check src tests scripts validation` | PASS |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python -m mypy src` | PASS — 67 files |
| Random rollout/replay (`--games 10`) | PASS — 2,570 decisions |
| Cross-process replay (`--games 5`) | PASS — 10 configurations, 2,834 decisions |
| F14 reproduction | PASS |
| Expanded M3 determinism | PASS — fixed seed schedule and paired bootstrap |
| Gate-C key/paired-seed integrity | PASS — 2,016 rows/model/cell; 1,000 bootstrap replicates |
| Counterfactual determinism | PASS — repeated 4-row continuation probe |
| Public-info check | PASS — forbidden fields empty |
| Protected SHA check | PASS |
| Same-process replay | PASS via pytest/random rollout |
| Cross-process replay | PASS |

Gate-C was not duplicated as a second 12,096-game rollout; its determinism result is the protocol’s fixed seed schedule, balanced pairing, key-completeness checks, and deterministic bootstrap validation. The report does not overstate this as an independent full rerun.

## Artifacts and Git Handoff

Prompt archive used:

`prompts/37_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_PROMPT.md`

Report archive:

`reports/40_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_REPORT.md`

Implementation/diagnostic commits on the dedicated branch:

- `a96e299 feat: add Stage F15 G1 failure diagnostics`
- `4fbc972 test: validate fallback M3 and Gate-C diagnostics`
- `632fd82 fix: persist Stage F15 Gate-C diagnostics safely`
- `3d23585 fix: align Stage F15 counterfactual metrics`

No historical prompt was deleted or renumbered. The existing untracked historical prompt files under `prompts/` are user-provided archive work and were intentionally not staged by this task.
