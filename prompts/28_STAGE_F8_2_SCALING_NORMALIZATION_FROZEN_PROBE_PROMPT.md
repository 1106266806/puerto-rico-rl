# Prompt 28 — Stage F.8.2 Scaling / Normalization Frozen Probe

## Mission

执行：

```text
Stage F.8.2 — N5_SCALING_NORMALIZATION_PROBE
```

本阶段承接 `reports/30_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md`。

当前正式状态：

```text
Official Champion = D0 @ global 1.3M
Formal PPO Observation Baseline = V2
Rejected research artifact = V3 @ global 1.4M
F7 Outcome = D
```

F8.1 当前证据：

```text
SCALING_INTERFERENCE       = HIGH diagnostic signal
CRITIC_INTERFERENCE        = MEDIUM
OPTIMIZATION_INTERFERENCE  = MEDIUM
OVERFIT_TO_RELATIONAL_PROXIES = MEDIUM
REDUNDANCY_INTERFERENCE    = MEDIUM
```

已知结构：

```text
R2: 4 dims, effective rank ≈1.5011, 极强冗余
R3: 7 dims, 1 constant dim, frozen policy distortion 最大
R4: 6 dims, std × first-layer-weight influence proxy 最大
combined relational rank = 15 / nominal 17
effective rank ≈7.8692
```

核心问题：

> 在尽量保持 relational 信息内容不变时，改变 scaling / conditioning / coordinate balance，能否显著减少 V3 相对 V2 的 policy、critic 与 shared-trunk distortion？

---

## 1. Hard Scope

本阶段：

```text
PPO training = NO
PPO smoke = NO
optimizer update = NO
new checkpoint = NO
promotion = NO

reward change = NO
network change = NO
curriculum change = NO
opponent change = NO

formal V2 change = NO
formal V3/schema change = NO
```

所有变体只能存在于 frozen diagnostic adapter。

任何 probe PASS 都不得自动恢复 V3 或启动 PPO。

---

## 2. Required Inputs

读取：

```text
AGENTS.md

prompts/26_STAGE_F8_POST_F7_DECISION_ROUTER_AND_NEXT_EXPERIMENT_PROMPT.md
prompts/27_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_PROMPT.md

reports/28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md
reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md
reports/30_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md

runs/strategy_diagnostics/stage_f8/
runs/strategy_diagnostics/stage_f8_1/
runs/ppo_baseline/stage_f7_v2_v3_ablation/
```

优先复用现有 frozen states、critic states、high-signal states 和 rollout advantage 数据。

---

## 3. Protected Models

必须验证并只读使用：

```text
D0 @ 1.3M
SHA:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90

V2 @ 1.4M
SHA:
353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475

V3 @ 1.4M
SHA:
A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6
```

本阶段始终：

```text
Champion = D0
PPO observation baseline = V2
V3 = diagnostic only
```

---

## 4. Git

从 F8.1 最新安全 commit 创建：

```text
analysis/stage-f8-2-scaling-normalization-probe
```

开始前检查：

```bash
git status
git branch --show-current
git log -12 --oneline --decorate
```

禁止：

```text
merge
tag
force push
reset/rebase
提交 runs/
提交 checkpoints
删除历史未跟踪 Prompt
```

---

# Part A — Pre-Registered Frozen Variants

至少比较：

```text
V3_RAW
V3_ZSCORE_GLOBAL
V3_GROUP_STANDARDIZED
V3_VARIANCE_BALANCED
V3_WHITENED_RELATIONAL
V3_COMPACT_15
V3_COMPACT_8

NORMALIZE_R2_ONLY
NORMALIZE_R3_ONLY
NORMALIZE_R4_ONLY
```

这些全部只是诊断名，不是正式 Observation version。

### V3_RAW

当前 V3：

```text
V2 447 + raw R2/R3/R4 17 dims
```

### V3_ZSCORE_GLOBAL

对每个 relational dim：

```text
x' = (x - mean) / std
```

统计量只来自全部 6,763 frozen reference states。

若 `std=0`：

```text
output = 0
```

### V3_GROUP_STANDARDIZED

R2/R3/R4 分组进行 dimension-wise 标准化。

### V3_VARIANCE_BALANCED

预注册公式，使三个 group 的 aggregate RMS / variance 尽量同量级。

例如：

```text
scale_g = target_group_rms / observed_group_rms
```

禁止根据结果手调 scale。

### V3_WHITENED_RELATIONAL

对 17 dims：

```text
center
SVD/PCA whitening
retain nonzero-rank directions
```

只做 frozen coordinate probe。

### V3_COMPACT_15

保留全部 rank-15 信息，检查 exact/near-exact coordinate reparameterization。

### V3_COMPACT_8

保留前 8 principal directions。

已知参考：

```text
≈93.6036% variance explained
```

必须重新计算实际值并报告 reconstruction loss。

---

# Part B — Functional-Equivalent vs Behavior-Changing

必须明确分开两类实验。

## Functional-equivalent transform

如果：

```text
x' = A x + b
```

且 transform 在 retained subspace 可逆，可以解析调整 first layer：

```text
W', b'
```

使网络函数保持等价。

用途：

```text
检查 conditioning / numerical representation
```

必须验证：

```text
logits delta
value delta
masked probability delta
argmax mismatch
```

## Behavior-changing frozen normalization

输入 transform 后不训练网络，也不完整补偿权重。

用途：

```text
检查 trained V3 对 scale 的脆弱性
```

这类结果是 sensitivity diagnostic，不能被解释为训练后的新模型。

---

# Part C — State Sets

必须覆盖：

```text
A. all 6,763 relational frozen states
B. 100 F8/F8.1 critic states
C. 75 high-signal states
D. >=500 deterministic mixed frozen states
E. F8.1 rollout states / advantage strata
```

所有 subset 必须 deterministic。

---

# Part D — Conditioning Audit

对每个 variant 报告：

```text
per-dim mean/std/min/max
group RMS
matrix rank
effective rank
condition number
off-diagonal covariance norm
```

比较 raw 与 transformed。

重点回答：

```text
condition number 改善多少？
R2 的极端共线性是否被 conditioning 消除？
R3 constant coordinate 如何处理？
```

---

# Part E — Influence Balance

对 R2/R3/R4 计算：

```text
feature std
first-layer column norm
std × weight norm
selected-logit input sensitivity
value input sensitivity
```

构造诊断指标：

```text
group influence
max(nonzero group influence) / min(nonzero group influence)
coefficient of variation across groups
```

目标不是让指标越小越强，而是判断是否存在明显失衡。

---

# Part F — Critic Calibration

复用 100 fixed public critic states。

reference target 仍是：

```text
F5 D0_action counterfactual continuation mean terminal_rank
```

必须明确：

```text
off-policy diagnostic reference
NOT ground-truth value target
```

比较：

```text
D0
V2
V3_RAW
all scaling variants
```

报告：

```text
bias
MAE
RMSE
Pearson
Spearman
calibration bins
```

至少记录：

```text
ΔMAE vs V3_RAW
ΔRMSE vs V3_RAW
remaining gap vs V2
```

---

# Part G — Policy Stabilization

在：

```text
75 high-signal states
>=100 mixed states
```

比较：

```text
action mismatch vs V2
KL(variant || V2)
KL(variant || D0)
entropy
top-1 probability
top-2 gap
```

单独报告：

```text
HIGH_R2
HIGH_R3
HIGH_R4
```

重点：

> normalization 是否减少高信号状态的 distributional displacement / excessive confidence？

---

# Part H — Hidden Activation

对 V2 与各 frozen V3 variant 比较：

```text
first hidden post-ReLU
second hidden activation
policy logits
```

指标：

```text
cosine similarity
linear CKA if cheap
activation norm ratio
zero fraction
```

按：

```text
ALL
HIGH_R2
HIGH_R3
HIGH_R4
MIXED
```

分层。

---

# Part I — Rollout Return / Value Alignment

复用 F8.1 已保存：

```text
V2 frozen rollout = 128 games
V3 frozen rollout = 128 games
```

不要重新训练。

允许在同一 public states 上重新评估 frozen variants 的：

```text
value
selected-action logprob
entropy
```

比较 persisted：

```text
return
GAE
```

但必须明确：

```text
behavior-changing variant evaluation is OFF-POLICY
```

不得称其为 variant on-policy advantage。

报告：

```text
value error
advantage-sign consistency diagnostic
HIGH_R2
HIGH_R3
HIGH_R4
low-relational
```

---

# Part J — Group-Specific Probes

## R2

至少：

```text
raw R2
z-scored R2
whitened R2
compact-conditioned R2
```

报告：

```text
condition number
effective rank
critic effect
policy effect
influence effect
```

## R3

至少：

```text
raw
constant-dim-neutralized
nonconstant z-score
group-standardized
```

注意：

F8.1 已发现 constant dim 在 frozen data 中为 0，若再次确认，应报告为：

```text
structural redundancy but no current frozen policy effect
```

## R4

至少：

```text
raw
z-score
variance-balanced
```

因为 F8.1 中 R4 的 `std × weight` proxy 最大。

---

# Part K — Success Gates

一个 behavior-changing frozen variant 只有满足以下条件才能记为：

```text
SCALING_PROBE_POSITIVE
```

### Critic

至少：

```text
MAE improvement vs V3_RAW >= 0.015
OR
RMSE improvement vs V3_RAW >= 0.030
```

### Policy

在 high-signal + mixed aggregate：

```text
KL to V2 reduction >= 20%
```

且：

```text
action mismatch increase <= 5 percentage points
```

### Confidence

不得出现：

```text
entropy collapse
near-deterministic pathological spike
NaN/Inf
```

### Contracts

```text
public-info PASS
determinism PASS
no-update PASS
```

---

## Strong Positive

```text
SCALING_STRONG_POSITIVE
```

要求：

```text
critic PASS
policy PASS
activation similarity improves
influence balance improves
no major regression
```

## Partial

```text
SCALING_PARTIAL
```

如果只改善 critic 或 policy 其中之一。

## Negative

```text
SCALING_NEGATIVE
```

如果整体更差或产生 pathological behavior。

---

# Part L — Variant Ranking

最终对所有 variant 排序，至少包含：

```text
V2 baseline
best frozen scaling variant
second-best variant
V3_RAW
compact/whitened variants
```

依据：

```text
critic calibration
policy stabilization
activation similarity
influence balance
information loss
complexity
```

V2 baseline 不参与“V3 scaling 成功”判断，但必须作为 rollback/reference。

---

# Part M — Next Experiment Router

最终只允许选择一个：

```text
S1 SCALING_NORMALIZATION_CONTROLLED_PPO_ABLATION
S2 COMPACT_RELATIONAL_FROZEN_PROBE
S3 SHARED_TRUNK_INTERFERENCE_DIAGNOSTIC
S4 CRITIC_AUXILIARY_DIAGNOSTIC
S5 MORE_EVIDENCE
S6 ABANDON_RELATIONAL_V3_FOR_NOW
```

Admission：

```text
S1:
至少一个 SCALING_STRONG_POSITIVE

S2:
compact/conditioned frozen variant 明显优于 raw normalization

S3:
scaling 无法解释，但 trunk interference 最强

S4:
critic/value alignment 仍是主要问题，且 scaling 无法修复

S5:
证据混杂

S6:
reasonable frozen transforms 普遍无法改善 V3
```

本 Prompt 即使选择 S1：

```text
也不得启动 PPO
```

---

# Part N — Mandatory Rule-Integrity Gate Before Any Future PPO

此前用户特别提出规则完整性风险。

无论 F8.2 结果多好：

```text
ANY FUTURE PPO = BLOCKED
UNTIL RULES_INTEGRITY_AUDIT PASSES
```

下一次训练前至少精确验证以下规则。

## 1. Hospice / University

检查：

```text
Hospice 必须已 staffed 才触发
Hospice 对正常 plantation/quarry 生效
Hacienda extra facedown plantation 不触发 Hospice colonist
Hospice colonist placement / supply fallback 正确

University 必须已 staffed 才触发
建成建筑后最多放 1 colonist
即使建筑多个 occupation circles 也只给 1
University 不能用刚建出的未 staffed 自己立即触发自己
supply / colonist ship fallback 正确
```

## 2. Captain — Multiple Empty Ships

必须加入 micro-tests：

```text
empty ships = 5 / 6 / 7
player has 6 corn

legal = {6, 7}
illegal = {5}
```

以及：

```text
6 goods, empty ships 5/7
→ only 7 legal

4 goods, empty ships 5/7
→ both 5 and 7 legal
```

实现规则：

```text
legal ships are those maximizing actual shipped quantity
not simply "always choose largest empty ship"
```

## 3. Craftsman Privilege Timing

检查：

```text
all players complete normal production first
THEN Craftsman receives one optional extra producible good
extra good only if that good remains in supply
```

如果 audit 尚未完成：

```text
FUTURE_PPO_BLOCKED
```

F8.2 本身不修改这些规则。

---

# Part O — Model / Reward / Curriculum

默认保持：

```text
Model = KEEP 128-128
Reward = KEEP terminal_rank
Curriculum = KEEP FIXED / STOP TUNING
```

除非本阶段出现直接新证据，否则不得更改 recommendation。

---

# Part P — Artifacts

建议：

```text
runs/strategy_diagnostics/stage_f8_2/
├── stats/
├── variants/
├── conditioning/
├── influence/
├── critic/
├── policy/
├── activations/
├── rollout_alignment/
├── group_specific/
├── ranking/
└── decision_matrix/
```

全部 Git ignored。

---

# Part Q — Tests / No-Update Proof

至少验证：

```text
checkpoint SHA
normalization statistics reproducibility
constant-dim handling
zero-variance handling
whitening transform correctness
exact reparameterization equivalence
compact reconstruction
policy KL correctness
critic metric recomputation
activation extraction
public-info audit
seat rotation
diagnostic reproducibility
```

必须证明：

```text
protected model hashes before == after
optimizer steps unchanged
checkpoint directories unchanged
no .pt created
```

输出：

```text
NO_UPDATE_PROOF = PASS
```

---

# Part R — Validation

至少：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

targeted mypy：

```text
PASS
```

以及：

```text
public replay PASS
cross-process replay PASS
diagnostic reproducibility PASS
NO_UPDATE_PROOF PASS
```

---

# Part S — Report

创建：

```text
reports/<max+1>_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_REPORT.md
```

预计：

```text
reports/31_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_REPORT.md
```

必须实际扫描 max+1，不得覆盖旧报告。

报告至少包含：

```text
Executive Decision
F8.1 Evidence Carried Forward
Protected Models
Variant Definitions
Conditioning Statistics
Effective Rank / Condition Number
Influence Balance
Critic Calibration
Policy Stabilization
High-R2
High-R3
High-R4
Hidden Activation
Rollout Return / Value Alignment
R2-Specific Probe
R3-Specific Probe
R4-Specific Probe
Exact Whitening Equivalence
Compact Reconstruction
Variant Ranking
Scaling Gate
Rule-Integrity Future PPO Blocker
Model Recommendation
Reward Recommendation
Curriculum Recommendation
Next Experiment
Validation
Git Handoff
```

---

# Part T — Git Commit Strategy

建议：

```text
1. feat: add Stage F8.2 scaling normalization frozen probes
2. test: validate transforms and no-update contract
3. docs: record Stage F8.2 scaling probe report
```

普通 push：

```text
origin/analysis/stage-f8-2-scaling-normalization-probe
```

GitHub 443 失败：

```text
记录一次
保留本地 commits
不要 force push
不要无限重试
```

---

# Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.8.2

PPO training:
NO

Optimizer update:
NO

New checkpoint:
NO

Official Champion:
D0

Formal PPO Observation Baseline:
V2


PROTECTED MODELS

D0 SHA:
PASS / FAIL

V2 SHA:
PASS / FAIL

V3 SHA:
PASS / FAIL


CONDITIONING

Raw condition number:

Best condition number:

Raw effective rank:

Best effective rank:


VARIANT RESULTS

V3_RAW:
...

ZSCORE:
...

GROUP_STANDARDIZED:
...

VARIANCE_BALANCED:
...

WHITENED:
...

COMPACT_15:
...

COMPACT_8:
...


INFLUENCE BALANCE

Raw R2/R3/R4:

Best R2/R3/R4:

Raw balance ratio:

Best balance ratio:


CRITIC

V2 MAE/RMSE:

V3 raw MAE/RMSE:

Best variant MAE/RMSE:

Improvement vs raw:

Remaining gap vs V2:


POLICY

Raw KL→V2:

Best KL→V2:

KL reduction:

Raw action mismatch:

Best action mismatch:

Raw entropy:

Best entropy:


HIGH SIGNAL

R2:
...

R3:
...

R4:
...


ACTIVATION

Raw similarity:

Best similarity:


ROLLOUT ALIGNMENT

Available:
YES / NO

Raw value error:

Best variant value error:

Off-policy caveat:
RECORDED


GROUP-SPECIFIC

Normalize R2 only:

Normalize R3 only:

Normalize R4 only:

Largest scaling contributor:


SCALING GATE

Best variant:

SCALING_STRONG_POSITIVE
/
SCALING_PROBE_POSITIVE
/
SCALING_PARTIAL
/
SCALING_NEGATIVE


RULE-INTEGRITY FUTURE PPO GATE

Hospice / University:
PENDING / PASS / FAIL

Captain 5/6/7 + 6 corn:
PENDING / PASS / FAIL

Craftsman timing:
PENDING / PASS / FAIL

Future PPO:
BLOCKED UNTIL RULE AUDIT
/
RULE GATE CLEARED


MODEL

KEEP 128-128
/
CHANGE RECOMMENDATION


REWARD

KEEP terminal_rank
/
CHANGE RECOMMENDATION


CURRICULUM

KEEP FIXED
/
CHANGE RECOMMENDATION


NEXT EXPERIMENT

S1 SCALING_NORMALIZATION_CONTROLLED_PPO_ABLATION
/
S2 COMPACT_RELATIONAL_FROZEN_PROBE
/
S3 SHARED_TRUNK_INTERFERENCE_DIAGNOSTIC
/
S4 CRITIC_AUXILIARY_DIAGNOSTIC
/
S5 MORE_EVIDENCE
/
S6 ABANDON_RELATIONAL_V3_FOR_NOW


VALIDATION

pytest:
Ruff:
mypy:
compileall:
Checkpoint SHA:
Public replay:
Cross-process replay:
Diagnostic reproducibility:
No-update proof:


Prompt:
prompts/28_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_REPORT.md
```

---

# Final Principle

F8.1 已经证明：

```text
V3 的 relational pathways 是 active 的，
但 dominant interference signal 在 R2/R3/R4 之间并不一致。
```

所以现在不能直接：

```text
删 R2
删 R3
缩 R4
继续训练 V3
改 reward
扩大网络
```

本阶段只回答：

> V3 的失败有多少来自 relational information 本身，有多少来自 scale / conditioning / coordinate geometry 与当前 shared MLP 不匹配？

只有 frozen scaling probe 给出稳定、跨 critic / policy / activation 的改善后，才有资格讨论新的 controlled PPO ablation。

并且任何未来 PPO 都必须先完成独立的 `RULES_INTEGRITY_AUDIT`。

本阶段始终：

```text
Official Champion = D0
Formal PPO Observation Baseline = V2
```
