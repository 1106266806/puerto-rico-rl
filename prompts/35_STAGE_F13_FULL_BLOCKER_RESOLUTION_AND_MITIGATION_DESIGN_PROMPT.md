# 35_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_PROMPT.md

# Stage F.13 — Full Blocker Resolution + Gradient Conflict Mitigation Design
## Long-form night run
## Bucket Provenance → Weight Reconstruction → Robust Frozen Projection → Full F14 Contract
## NO PPO TRAINING / NO OPTIMIZER STEP / NO NEW TRAINED CHECKPOINT

## 0. Mission

执行：

`Stage F13 — FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN`

当前 blocker：

`F13A_BLOCKED_BUCKET_MAPPING`

来源：

`reports/37_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_REPORT.md`

F13A 已证明这不是 projection failure，而是 provenance / contract blocker。

本 Prompt 必须连续完成：

1. 解决缺失 design-file 依赖；
2. 建立 sampling-time bucket provenance；
3. 审计真实 PPO sample weighting；
4. 证明 provenance decomposition 可精确重构 vanilla gradient；
5. 重新执行 A2–A7；
6. 做多 seed、多 milestone robust projection diagnostics；
7. 做完整 performance / determinism / no-update 验证；
8. 完成未来 F14 controlled PPO execution contract；
9. 最终只输出 `F13_FULL_DESIGN_READY` 或 `F13_FULL_DESIGN_BLOCKED`。

本 Prompt 不执行正式 PPO。

---

## 1. Missing Design File Resolution

旧 F13A 要求：

`prompts/34_STAGE_F13_GRADIENT_CONFLICT_MITIGATION_DESIGN_PROMPT.md`

该文件不存在。

从现在起：

`DO NOT REQUIRE THAT FILE`

本文件：

`prompts/35_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_PROMPT.md`

就是唯一 authoritative mitigation design contract。

禁止再因旧文件缺失停止。

---

## 2. Hard Scope

本阶段：

- PPO training = NO
- PPO smoke = NO
- optimizer.step = NO
- parameter update = NO
- new trained checkpoint = NO
- promotion = NO

禁止修改：

- Basic Game rules
- reward
- network architecture
- C11 observation/PCA basis
- curriculum target mix
- curriculum floors
- opponent registry
- PPO hyperparameters
- training budget

允许：

- provenance metadata plumbing
- frozen scheduler/collector runs
- frozen rollouts
- backward-only gradient diagnostics
- gradient decomposition/reconstruction
- virtual projection
- performance profiling
- deterministic replay
- full future execution-contract design
- tests / report

---

## 3. Authoritative Inputs

必须读取：

- `AGENTS.md`
- `reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md`
- `reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md`
- `reports/37_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_REPORT.md`
- `prompts/32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md`
- `prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md`
- `prompts/34_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_PROMPT.md`

并审计实际代码：

- F4/F10 curriculum scheduler
- native buckets
- composition registry
- rollout collector
- sample metadata
- PPO loss reduction/weighting
- advantage normalization
- gradient clipping
- Adam integration
- C11 observation contract
- checkpoint/recovery contract

---

## 4. Formal Status

整个 F13：

- Official Champion = D0
- Formal Observation Baseline = V2
- C11 = primary research candidate
- C9 = diagnostic reference only

不得改变。

---

# PHASE 1 — PROVENANCE CONTRACT

## 5. Core Attribution Rule

正式采用：

`SOURCE_BUCKET_PROVENANCE`

一个 sample 属于哪个 F13 set，由 scheduler 在 sampling-time 实际选择的 native bucket 决定。

禁止按 composition 名称反推。

---

## 6. Three-Set Mapping

锁定：

`CONTROL_RETENTION_SET = {ANCHOR_HISTORICAL, STRATEGIC_DUAL, EXPERT_CONTROL}`

`MIXED_SET = {MIXED_STRATEGIC_EXPERT}`

`OTHER_SET = {CONVERSION_CHALLENGE}`

这是新的 F13 experiment contract，不是历史 F4/F10 的重新解释。

---

## 7. Overlap Rule

F13A 已证明 native bucket composition 有 overlap。

唯一规则：

`sampling provenance wins`

禁止：

- MIXED precedence
- CONVERSION precedence
- first-match precedence
- double counting
- multi-label one sample

每 sample 必须 exactly one：

- `source_bucket_id`
- `source_composition_id`
- F13 set

---

## 8. Metadata Plumbing

若 collector 已有 provenance 字段，复用。

若没有，允许增加：

- `source_bucket_id`
- `source_composition_id`

必须证明加入 metadata 不改变：

- bucket selection
- composition selection
- seed
- opponents
- seat
- trajectory
- reward
- loss
- model outputs

---

## 9. Sampling-Time Capture

必须在：

bucket selected
→ composition selected
→ rollout/sample generated

时记录 provenance。

禁止事后 reverse inference。

---

## 10. Provenance Determinism

至少两次完整重复：

same seed + same scheduler state

要求：

- bucket sequence identical
- composition sequence identical
- row counts identical
- deterministic digest identical

---

# PHASE 2 — PPO WEIGHT SEMANTICS

## 11. Vanilla Weight Audit

明确实际 trainer：

- uniform sample mean？
- explicit per-sample weights？
- masked reduction？
- advantage normalization发生在哪里？
- minibatch loss如何聚合？

不得猜测。

---

## 12. Weight Contract

若 uniform mean：

`weight_i = 1`

bucket contribution 只来自真实 sample count。

不得额外乘 curriculum target ratio。

若存在 explicit weights：

原样保存、原样参与 decomposition。

---

## 13. Vanilla Gradient Reconstruction

对 provenance-tagged frozen update batch：

直接计算：

`g_full_vanilla`

再分别计算：

- `g_c`
- `g_m`
- `g_o`

按真实 sample counts / weights 合成：

`g_reconstructed`

必须验证：

- relative L2 delta <= 1e-6
- cosine >= 0.999999

并报告：

- max abs delta
- L2 delta
- relative L2
- cosine

如果 float32 路径需要其他 tolerance，必须运行前固定。

失败立即：

`F13_FULL_DESIGN_BLOCKED: WEIGHT_RECONSTRUCTION`

---

# PHASE 3 — FRESH PROVENANCE DATASET

## 14. Do Not Guess F12 Provenance

旧 F12 rows 没有 training-time bucket provenance。

禁止 relabel。

旧数据仅用于 descriptive comparison。

---

## 15. Fresh Frozen Collection

使用：

- frozen C11
- unchanged F4/F10 scheduler
- unchanged curriculum
- unchanged opponent registry
- fixed seeds
- NO optimizer

保存至少：

- source_bucket_id
- source_composition_id
- episode id
- learner seat
- public observation digest
- model input
- action mask
- action
- old logprob
- value
- return
- GAE
- sample weight if applicable

---

## 16. Long-Run Coverage

这次没有 1h 限制。

目标：

- CONTROL >= 2048 rows
- MIXED >= 2048 rows
- OTHER >= 512 rows
- total preferably >= 6144 rows

保持 native scheduler distribution。

禁止人为平衡 CONTROL/MIXED/OTHER。

---

## 17. Multi-Seed Coverage

至少 8 independent scheduler seeds。

优选 16。

报告每 seed：

- bucket shares
- F13-set shares
- episode count
- row count
- digest

并报告 mean/std/min/max。

---

# PHASE 4 — PARAMETER PARTITION

## 18. Trainable Partition

自动验证：

- shared trunk params
- policy head params
- value head params

要求：

- mutually exclusive
- complete trainable coverage
- PCA constants excluded
- optimizer buffers excluded

失败：

`F13_FULL_DESIGN_BLOCKED: PARAMETER_PARTITION`

---

# PHASE 5 — G1 MATHEMATICS

## 19. Mitigation

唯一主方法：

`G1_ASYMMETRIC_TRUNK_CONFLICT_PROJECTION`

只作用 shared trunk。

定义：

if dot(g_m, g_c) >= 0:
    g_m_proj = g_m
else:
    g_m_proj = g_m - dot(g_m,g_c)/(||g_c||^2 + 1e-12) * g_c

Policy head = vanilla。
Value head = vanilla。

---

## 20. Weighted Final Gradient

uniform mean 时：

`g_final = (n_c*g_c + n_m*g_m_proj + n_o*g_o) / N`

explicit weighting 时改用真实 weight mass。

禁止 CONTROL/MIXED/OTHER 等权化。

---

## 21. Empty-Set Fallback

若真实 update：

- CONTROL empty
或
- MIXED empty

则：

`fallback to vanilla PPO for that update`

禁止跨 update 缓存梯度。

用 frozen dataset 估计 fallback frequency。

---

## 22. Unit Tests

至少测试：

- conflicting
- aligned
- orthogonal
- near-zero g_c
- zero g_m
- empty CONTROL
- empty MIXED
- weighting preservation
- head preservation
- finite gradients

---

# PHASE 6 — ROBUST C11 MILESTONE PROBE

## 23. Milestones

对 C11：

- 1.325M
- 1.350M
- 1.375M
- 1.400M

全部执行。

---

## 24. Repeated Update-Like Batches

每 milestone：

至少 32 batches。

优选 64。

跨多个 scheduler seeds / trajectory slices。

---

## 25. Per-Batch Metrics

记录：

- n_control
- n_mixed
- n_other
- dot before
- cosine before
- dot after
- cosine after
- ||g_c||
- ||g_m||
- ||g_o||
- ||g_m_proj||
- projection norm
- final-gradient distortion
- mixed retention

---

## 26. Projection Correctness

冲突 batch：

`dot_after ≈ 0`

非冲突 batch：

`g_m_proj == g_m`

固定 numerical tolerance。

---

## 27. Distortion

`distortion = ||g_final_G1 - g_full_vanilla|| / (||g_full_vanilla|| + 1e-12)`

报告：

- mean
- median
- p75
- p90
- p95
- max

若 >25% batches distortion >1.0：

`AGGRESSIVE_INTERVENTION_SIGNAL`

---

## 28. Mixed Retention

`mixed_retention = ||g_m_proj|| / (||g_m|| + 1e-12)`

报告：

- mean
- median
- p10
- p25
- min

若 >25% conflict batches mixed_retention <0.25：

`MIXED_SIGNAL_COLLAPSE_RISK`

---

## 29. Conflict Prevalence

每 milestone：

- conflicting %
- aligned %
- weak/orthogonal %

观察 conflict 是否稳定存在或仅偶发。

---

## 30. No-Conflict Identity

至少 16 non-conflict batches。

要求：

`G1 final trunk gradient == vanilla trunk gradient`

numerical-equivalent。

---

## 31. Head Preservation

所有 sampled batches：

- policy head G1 == vanilla
- value head G1 == vanilla

报告 max abs / relative delta。

---

# PHASE 7 — FIRST-ORDER PROXY

## 32. Frozen First-Order Effect

仅作为 diagnostic proxy。

计算 projected direction 与：

- control gradient
- mixed gradient
- other gradient

的 inner-product。

期望：

- predicted control harm reduced
- mixed descent signal remains meaningful
- other signal not reversed broadly

若 mixed proxy 大量变成 ascent：

`F13_FULL_DESIGN_BLOCKED: MIXED_OBJECTIVE_REVERSAL`

不得称作真实训练效果。

---

# PHASE 8 — PERFORMANCE

## 33. Robust Benchmark

比较：

- vanilla C11 gradient preparation
- G1 provenance split + decomposition + projection

使用接近真实 PPO update 的 batch。

至少：

- warmup >= 20
- reps >= 20

报告：

- median
- p90
- min
- max

---

## 34. Performance Gate

要求：

- median <= 2.0x vanilla
- p90 <= 2.5x vanilla

优选 median <=1.6x。

失败：

`F13_FULL_DESIGN_BLOCKED: PERFORMANCE`

---

# PHASE 9 — OPTIMIZER INTEGRATION DESIGN

## 35. Adam

未来保持：

- same optimizer
- same lr
- same betas
- same eps
- same weight decay
- same D0 optimizer state transfer

G1 只改变 optimizer.step 前的 shared-trunk gradients。

---

## 36. Gradient Clipping Order

检查现有 trainer 后锁定：

backward/decomposition
→ projection
→ existing grad clipping
→ optimizer.step

不增加第二套 clipping。

---

## 37. AMP

若当前无 AMP：继续无 AMP。

若有 AMP：

unscale
→ projection
→ clipping
→ step

禁止对 scaled gradients projection。

---

## 38. Optimizer Dry Contract

允许复制 optimizer state 做只读结构验证。

禁止 step。

必须证明 source optimizer state digest unchanged。

---

# PHASE 10 — FUTURE F14 ARMS

## 39. Trainable Arms

未来 F14：

Arm A:
`C11_VANILLA`

Arm B:
`C11_G1_TRUNK_PROJECTION`

两者唯一差异：

shared-trunk gradient projection。

---

## 40. Parent

两臂都从：

`D0 @1.3M`

禁止从 F11 C11 1.4M 继续。

---

## 41. V2 Control Decision

F13 必须明确：

`REUSE_F11_V2`

或

`RERUN_V2`

默认倾向 `RERUN_V2`，除非能完整证明 reuse 在 seed、software state、pairing、protocol 上公平。

---

## 42. Future Budget

trainable arms：

+100k env steps

1.3M → 1.4M

milestones：

- 1.325M
- 1.350M
- 1.375M
- 1.400M

不得延长。

---

## 43. Smoke

未来每 trainable arm：

4096 steps。

Smoke 权重丢弃，正式 run 重新从 D0。

---

## 44. F14 Seed Namespaces

创建与 F10/F11/F12 不重叠的新 namespace：

- F14_TRAIN
- F14_MILESTONE
- F14_HOLDOUT
- F14_RECOVERY
- F14_DETERMINISM
- F14_BOOTSTRAP
- F14_FIXED_PREFIX

paired across arms。

---

# PHASE 11 — EVALUATION CONTRACT

## 45. Comparison Order

首先：

`G1 vs C11 vanilla`

其次：

`G1 vs V2`

最后：

`G1 vs D0`

不得跳过 mitigation causal comparison。

---

## 46. M1–M13

完整复用 F10/F11 M1–M13。

不得删减。

---

## 47. Practical Thresholds

继续：

- first-place non-regression >= -0.03
- rank non-regression >= -0.10
- margin non-regression >= -1.5

practical improvement：

- first-place >= +0.03
或
- rank improvement >= +0.10
或
- margin >= +1.5

---

## 48. Control Retention Gate

vs matched V2：

M1/M2/M3/M4/M13 全部 non-regressive。

单独重点报告：

M2 / M3 / M13。

---

## 49. Mixed Preservation Gate

M7–M12：

>=4/6 improvement，剩余 non-regressive。

NEW：

M8/M10/M12 >=2/3。

---

## 50. Mitigation vs Vanilla Gate

G1 vs C11 vanilla：

- control aggregate 不得更差
- no more than 1 mixed cell practical regression
- aggregate mixed mean-rank regression <=0.10

否则 mitigation 不成立。

---

## 51. Milestone Admission

只有：

- control gate PASS
- mixed gate PASS
- mitigation-vs-vanilla PASS
- health/recovery/determinism/public-info PASS

才：

`MITIGATION_REPRESENTATION_PASS`

---

# PHASE 12 — FORMAL HOLDOUT CONTRACT

## 52. Trigger

只有 representation PASS 才进入。

---

## 53. Models

Formal holdout：

- G1
- C11 vanilla
- matched V2
- fresh D0

---

## 54. Games

本 F13 锁定：

`4000 games/model`

balanced seats。

不在 F14 中动态改变。

---

## 55. Bootstrap

锁定：

`1000 seed-clustered bootstrap replicates`

报告 point estimate + 95% CI。

---

## 56. Formal Order

先：

G1 vs V2

再：

G1 vs C11 vanilla

最后：

G1 vs D0

---

## 57. Promotion

只有：

- formal representation PASS
- mitigation comparison PASS
- absolute strength PASS
- health PASS
- recovery PASS
- determinism PASS
- public-info PASS
- rule gate PASS

才：

`PROMOTION_ELIGIBLE`

不自动 merge/tag。

---

# PHASE 13 — REJECTED ALTERNATIVES

## 58. Not Authorized in F14

禁止同时尝试：

- symmetric PCGrad
- CAGrad
- GradNorm
- separate trunks
- larger MLP
- reward shaping
- curriculum rebalance
- control oversampling
- M2/M3 oversampling
- LR retune
- entropy retune
- PPO clip retune
- control KL regularization
- behavior cloning

这些必须未来独立实验。

---

# PHASE 14 — LONG VALIDATION

## 59. Full Validation

必须：

`python -m pytest -q`

`ruff check src tests scripts validation`

`python -m compileall -q src scripts tests validation`

`python -m mypy src`

---

## 60. Replay / Determinism

必须：

- same-process replay PASS
- cross-process replay PASS
- provenance determinism PASS
- projection determinism PASS

---

## 61. Full Diagnostic Repetition

完整 F13 diagnostic summary 至少跑两次。

除 timing 字段外：

`summary digest identical`

---

## 62. No-Update Proof

必须证明：

- optimizer.step calls = 0
- parameter updates = 0
- new trained checkpoints = 0
- protected checkpoint hashes unchanged

---

# PHASE 15 — REPORT / GIT

## 63. Report

创建：

`reports/<max+1>_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md`

预计：

`reports/38_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md`

必须实际扫描 max+1。

---

## 64. Report Structure

至少：

- Executive Decision
- F13A Blocker
- Missing Design File Resolution
- Protected Models
- Provenance Contract
- Bucket Mapping
- Composition Overlap Resolution
- Metadata Audit
- PPO Weight Audit
- Vanilla Gradient Reconstruction
- Fresh Frozen Dataset
- Multi-Seed Provenance Stability
- Parameter Partition
- G1 Math Contract
- Projection Tests
- Milestone Repeated Probe
- Conflict Prevalence
- Distortion
- Mixed Retention
- No-Conflict Identity
- Head Preservation
- First-Order Proxy
- Performance
- Adam Integration
- Clipping/AMP Contract
- F14 Arms
- V2 Reuse/Rerun
- F14 Seeds
- Training Budget
- M1–M13 Gates
- Formal Holdout
- Promotion Gate
- Rejected Alternatives
- No-Update Proof
- Validation
- Final Router
- Git Handoff

---

## 65. Branch

从 F13A blocked branch 最新安全 commit 创建：

`design/stage-f13-full-mitigation-design`

---

## 66. Commits

建议：

1. `feat: add provenance-aware F13 mitigation contract`
2. `test: validate vanilla gradient reconstruction`
3. `test: validate G1 projection invariants`
4. `perf: validate G1 frozen overhead`
5. `docs: record Stage F13 full mitigation design`

---

## 67. Push

普通 push 一次。

网络失败：

- 记录
- 保留本地 commits
- no force
- no endless retry

---

# FINAL DECISION

最终只能：

`F13_FULL_DESIGN_READY`

或：

`F13_FULL_DESIGN_BLOCKED`

READY 必须同时：

- missing-file blocker resolved
- provenance PASS
- vanilla gradient reconstruction PASS
- parameter partition PASS
- projection PASS
- mixed signal preservation acceptable
- first-order proxy acceptable
- performance PASS
- optimizer integration LOCKED
- F14 arms LOCKED
- V2 decision LOCKED
- seed namespaces LOCKED
- M/H gates LOCKED
- formal holdout LOCKED
- no-update PASS
- validation PASS

如果 READY：

下一 Prompt：

`36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md`

该 Prompt 才真正允许 PPO。

如果 BLOCKED：

只报告唯一 blocker，不自动换算法。

---

# Final Response Format

```text
STAGE F13 FULL

Mode:
BLOCKER RESOLUTION + ROBUST FROZEN PREFLIGHT + FULL DESIGN

PPO training:
NO
Optimizer step:
NO
New trained checkpoint:
NO

Champion:
D0
Formal Observation Baseline:
V2

MISSING DESIGN FILE:
RESOLVED / FAIL

PROVENANCE:
PASS / FAIL

CONTROL:
ANCHOR_HISTORICAL + STRATEGIC_DUAL + EXPERT_CONTROL

MIXED:
MIXED_STRATEGIC_EXPERT

OTHER:
CONVERSION_CHALLENGE

Overlap handling:
SOURCE_BUCKET_PROVENANCE

WEIGHT RECONSTRUCTION:
relative L2:
cosine:
PASS / FAIL

FROZEN DATASET:
seeds:
rows:
CONTROL:
MIXED:
OTHER:
determinism:

PARAMETER PARTITION:
PASS / FAIL

PROJECTION:
conflict prevalence:
cos before:
cos after:
orthogonalization:
PASS / FAIL

DISTORTION:
mean:
median:
p90:
p95:
max:

MIXED RETENTION:
mean:
median:
p10:
min:
collapse risk:

NO-CONFLICT IDENTITY:
PASS / FAIL

HEAD PRESERVATION:
PASS / FAIL

FIRST-ORDER PROXY:
control:
mixed:
other:
PASS / FAIL

PERFORMANCE:
vanilla median:
G1 median:
ratio:
p90 ratio:
PASS / FAIL

OPTIMIZER INTEGRATION:
LOCKED / FAIL

V2:
REUSE_F11_V2 / RERUN_V2

F14 ARMS:
A = C11 vanilla
B = C11 G1
C = V2 only if rerun

F14 BUDGET:
D0 1.3M -> 1.4M
+100k
milestones 1.325/1.350/1.375/1.400M

CONTROL GATE:
LOCKED / FAIL

MIXED GATE:
LOCKED / FAIL

MITIGATION-VS-VANILLA:
LOCKED / FAIL

FORMAL HOLDOUT:
4000 games/model
1000 bootstrap
LOCKED / FAIL

NO_UPDATE_PROOF:
PASS / FAIL

VALIDATION:
pytest:
Ruff:
mypy:
compileall:
same-process replay:
cross-process replay:
provenance determinism:
projection determinism:
summary digest:
protected SHA:

FINAL DECISION:
F13_FULL_DESIGN_READY
/
F13_FULL_DESIGN_BLOCKED

NEXT:
If READY:
F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION

Prompt:
prompts/35_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md
```

---

# Final Principle

F13A 的失败不是 mitigation method 失败。

缺的是：

`sampling provenance + weight-preserving gradient decomposition`

所以本 Prompt 先证明：

`provenance split -> reconstructed gradient == vanilla gradient`

再验证 G1。

即使这是一个长夜运行：

- 不允许跳过 gate
- 不允许自动训练
- 不允许修改实验变量
- 不允许因为耗时长就扩大 PPO budget

Official Champion 始终 D0。
Formal Observation Baseline 始终 V2。
