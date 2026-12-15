# 29_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_PROMPT.md

# Stage F.8.3 — Compact Relational Frozen Probe
## Rank-Preserving Compression × Semantic Compactness × Signal-Retention Audit
## NO PPO TRAINING / NO OPTIMIZER UPDATE / NO CHECKPOINT / NO PROMOTION

---

## 0. Mission

执行：

```text
Stage F.8.3 — S2_COMPACT_RELATIONAL_FROZEN_PROBE
```

这是 F8.2 明确选择的唯一下一实验。

当前正式状态：

```text
Official Champion = D0 @ global 1.3M
Formal PPO Observation Baseline = V2
Rejected research artifact = V3 @ global 1.4M
F7 Outcome = D
```

F8.2 结果：

```text
Overall = SCALING_PARTIAL
No SCALING_STRONG_POSITIVE
No PPO authorization
```

关键证据：

```text
V3_COMPACT_15
- preserves all observed rank-15 relational information
- reconstruction RMSE ≈ 8.20e-9
- policy gate PASS
- activation similarity improves
- critic gate FAIL

V3_COMPACT_8
- ≈93.6036% variance retained
- policy gate PASS
- critic gate FAIL
- measurable information loss

NORMALIZE_R4_ONLY
- critic gate PASS
- policy gate FAIL

ordinary global/group z-score
- does not solve the problem
```

因此核心问题是：

> COMPACT_15 为什么在 frozen policy 上明显靠近 V2？是因为真正消除了冗余/病态坐标，还是因为无补偿输入变换只是削弱了 relational pathway 的有效幅度？

必须把这两个解释拆开。

---

## 1. Hard Scope Boundary

本阶段：

```text
PPO training = NO
PPO smoke = NO
optimizer update = NO
new checkpoint = NO
promotion = NO

reward change = NO
network width change = NO
curriculum change = NO
opponent change = NO
production schema change = NO

formal V2 change = NO
formal V3 change = NO
```

所有 compact representation 只能：

```text
frozen diagnostic
```

不得进入正式 trainer。

---

## 2. Authoritative Inputs

必须读取：

```text
AGENTS.md

prompts/27_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_PROMPT.md
prompts/28_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_PROMPT.md

reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md
reports/30_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md
reports/31_STAGE_F8_2_SCALING_NORMALIZATION_FROZEN_PROBE_REPORT.md
```

以及：

```text
runs/strategy_diagnostics/stage_f8/
runs/strategy_diagnostics/stage_f8_1/
runs/strategy_diagnostics/stage_f8_2/
runs/ppo_baseline/stage_f7_v2_v3_ablation/
```

优先复用：

```text
6,763 frozen relational rows
658 analysis states
100 critic states
75 high-signal states
500 mixed frozen states
F8.1 persisted rollout rows
```

不要重复生成已有材料。

---

## 3. Protected Models

只读验证：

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

全部 READ-ONLY。

---

## 4. Git

从当前 F8.2 安全分支创建：

```text
analysis/stage-f8-3-compact-relational-frozen-probe
```

开始前：

```bash
git status
git branch --show-current
git log -12 --oneline --decorate
```

确认：

```text
main untouched
Report 31 present
tracked/staged changes absent
historical untracked prompts preserved
```

禁止：

```text
merge
tag
force push
reset/rebase
提交 runs/
提交 checkpoints
删除历史 prompts
```

---

# Part A — Baseline Reproduction

## 5. Reproduce F8.2 Key Results

首先复验：

```text
V3_RAW
V3_COMPACT_15
V3_COMPACT_8
NORMALIZE_R4_ONLY
```

必须匹配 Report 31 的：

```text
critic MAE/RMSE
policy KL→V2
action mismatch
entropy
activation similarity
reconstruction loss
```

若明显不一致：

```text
STOP
REPRODUCTION_FAIL
```

---

# Part B — Compact Representation Families

## 6. Required Frozen Variants

至少定义：

```text
C0 V3_RAW

C1 PCA_COMPACT_15
C2 PCA_COMPACT_8

C3 SEMANTIC_DROP_CONSTANT
C4 SEMANTIC_COMPACT_R2
C5 SEMANTIC_COMPACT_R2_PLUS_DROP_CONSTANT_R3
C6 SEMANTIC_COMPACT_R2_R3_KEEP_R4
C7 SEMANTIC_MINIMAL_RELATIONAL

C8 R2_PCA_COMPACT
C9 R3_PCA_COMPACT
C10 R4_PCA_COMPACT

C11 GROUPWISE_COMPACT_FULL_RANK
C12 GROUPWISE_COMPACT_LOW_RANK
```

这些全部是 frozen diagnostic labels。

不得注册正式 observation version。

---

# Part C — Semantic Compactness

## 7. R3 Constant Coordinate

验证：

```text
R3 local dim6 == 0
for all 6,763 states
```

若成立：

```text
SEMANTIC_DROP_CONSTANT
```

记录：

```text
information loss = zero
rank loss = zero
reconstruction loss = zero
```

---

## 8. R2 Redundancy Structure

已知：

```text
R2 dim0 ~ dim1
|corr| ≈ 1.0

R2 dim0/dim3
|corr| ≈ 0.981

R2 effective rank ≈ 1.5011
```

必须进一步检查：

```text
exact algebraic relation?
near-linear relation?
scale/offset relation?
sign flip?
```

至少拟合：

```text
dim1 = a * dim0 + b
dim3 = c * dim0 + d
```

报告：

```text
R²
max absolute residual
RMSE residual
```

---

# Part D — Semantic Compact R2

## 9. Candidate R2 Representations

至少比较：

```text
R2_KEEP_DIM0_DIM2
R2_KEEP_DIM1_DIM2
R2_KEEP_DIM0_DIM2_DIM3
R2_PCA2
R2_PCA3
```

禁止只依据 correlation 随意删维度。

---

## 10. R2 Reconstruction

每个 compact R2：

```text
reconstruct original 4-d R2
```

报告：

```text
RMSE
max absolute error
variance retained
rank retained
```

分类：

```text
LOSSLESS
NEAR_LOSSLESS
LOSSY
```

---

# Part E — Groupwise Compactness

## 11. Group Effective Rank

重新报告：

```text
R2 nominal / rank / effective rank
R3 nominal / rank / effective rank
R4 nominal / rank / effective rank
```

定义：

```text
GROUPWISE_FULL_RANK
```

根据实际 rank 建立最小满秩坐标。

不要预先写死最终宽度。

---

## 12. Conservative Low-Rank Candidate

另定义一个 low-rank variant。

Admission：

```text
relational variance retained >= 97.5%
```

如果无法在明显更少维数达到：

```text
LOW_RANK_NOT_ADMITTED
```

不要直接采用 8-PC 的 93.6%。

---

# Part F — Signal Attenuation Audit

## 13. First-Layer Contribution

对：

```text
V3_RAW
PCA_COMPACT_15
best semantic compact variants
```

计算：

```text
base contribution = W_base * x_base
relational contribution = W_rel * x_rel
```

报告：

```text
L2 norm
RMS
relational/base ratio
cosine with total preactivation
```

---

## 14. Attenuation Test

定义：

```text
relational_contribution_ratio =
||relational contribution|| /
||base contribution||
```

如果 COMPACT_15 的 policy stabilization 同时伴随 relational contribution 大幅下降：

```text
ATTENUATION_EXPLANATION_SUPPORTED
```

否则：

```text
ATTENUATION_EXPLANATION_NOT_SUFFICIENT
```

---

# Part G — Raw Relational Amplitude Sweep

## 15. Alpha Sweep

对 raw 17-d relational vector 做：

```text
alpha * relational
```

固定：

```text
alpha = 0.00
0.25
0.50
0.75
1.00
1.25
```

网络权重不变。

NO TRAINING。

---

## 16. Alpha Metrics

每个 alpha：

```text
policy KL→V2
action mismatch
entropy
critic MAE/RMSE
activation cosine
saved-rollout value error
```

核心问题：

> 是否只要削弱 relational signal，就能复制 COMPACT_15 的“更像 V2”效果？

---

# Part H — Matched-Amplitude Compact Test

## 17. Match Raw Relational Contribution

对 compact variant 计算单一 frozen scale：

```text
beta
```

使：

```text
mean relational contribution norm
```

匹配 V3_RAW。

重新评估：

```text
policy
critic
activation
```

---

## 18. Geometry vs Attenuation Verdict

输出：

```text
COMPACT_GEOMETRY_SIGNAL
MOSTLY_ATTENUATION_SIGNAL
COMPACT_PLUS_ATTENUATION
INSUFFICIENT
```

规则：

```text
matched-amplitude 后仍保持明显改善
→ geometry signal

matched-amplitude 后改善大幅消失
→ attenuation signal
```

---

# Part I — Critic Probe

## 19. Fixed Critic States

继续使用：

```text
100 fixed public critic states
```

reference：

```text
off-policy D0_action continuation target
```

比较所有 admitted compact variants。

指标：

```text
bias
MAE
RMSE
Pearson
Spearman
```

Critic gate：

```text
MAE improvement vs V3_RAW >= 0.015
OR
RMSE improvement >= 0.030
```

不得放宽。

---

# Part J — Policy Probe

## 20. High + Mixed

使用：

```text
75 high-signal
>=100 mixed
```

指标：

```text
KL→V2
KL→D0
action mismatch
entropy
top-1
top-2 gap
```

Policy gate：

```text
KL reduction vs V3_RAW >=20%
action mismatch increase <=5pp
```

---

# Part K — Hidden Representation

## 21. Activations

相对 V2 比较：

```text
first hidden
second hidden
policy logits
```

指标：

```text
cosine
linear CKA
activation norm ratio
zero fraction
```

重点比较：

```text
RAW
PCA15
best semantic compact
matched-amplitude compact
```

---

# Part L — Rollout Alignment

## 22. Reuse Persisted Rollouts

使用 F8.1 rollout states。

对 compact variants 重算：

```text
value
selected-action logprob
entropy
```

必须标记：

```text
OFF-POLICY diagnostic
```

指标：

```text
MAE vs persisted return
RMSE
advantage-sign consistency
```

分层：

```text
HIGH_R2
HIGH_R3
HIGH_R4
LOW_RELATIONAL
```

---

# Part M — Information Retention

## 23. Relation-Recovery Probe

沿用 F6 frozen-probe 思路。

每个 compact representation 预测：

```text
next-round control labels
role-beneficiary labels
public-threat labels
```

允许：

```text
linear/logistic model
small fixed diagnostic MLP
```

禁止 PPO。

---

## 24. Recovery Metrics

报告：

```text
balanced accuracy
macro F1
```

比较：

```text
RAW
PCA compact
semantic compact
```

目标：

> policy 更靠近 V2 的同时，是否还保留原本 relational information？

---

# Part N — Interpretability

## 25. Human-Readable Mapping

对于 semantic compact candidate：

必须列出：

```text
output dim
source features
formula
range
meaning
```

标记：

```text
SEMANTIC
```

PCA-only：

```text
LOW_INTERPRETABILITY
```

---

# Part O — Compact Admission Gate

## 26. Strong Positive

只有全部满足：

```text
Policy gate PASS
Critic gate PASS
Activation similarity improves
Information recovery non-regression
Not explained mainly by attenuation
Public-info PASS
Determinism PASS
No-update PASS
```

才：

```text
COMPACT_FROZEN_STRONG_POSITIVE
```

---

## 27. Partial / Negative

如果：

```text
policy PASS but critic FAIL
or critic PASS but policy FAIL
```

则：

```text
COMPACT_PARTIAL
```

如果整体退化：

```text
COMPACT_NEGATIVE
```

---

# Part P — Next Experiment Router

## 28. Select Exactly One

最终只允许：

```text
C1 RULES_INTEGRITY_AUDIT
C2 COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION
C3 ATTENUATION_SCALING_FROZEN_PROBE
C4 SHARED_TRUNK_INTERFERENCE_DIAGNOSTIC
C5 CRITIC_AUXILIARY_DIAGNOSTIC
C6 ABANDON_RELATIONAL_V3_FOR_NOW
C7 MORE_EVIDENCE
```

---

## 29. C2 Admission

只有：

```text
COMPACT_FROZEN_STRONG_POSITIVE
```

才允许未来考虑 C2。

但即使如此：

```text
RULES_INTEGRITY_AUDIT 未 PASS
→ PPO BLOCKED
```

---

## 30. Rules Audit Priority

如果本阶段结束后下一逻辑步骤会进入任何 PPO，而：

```text
RULES_INTEGRITY_AUDIT = PENDING
```

则强制下一实验：

```text
C1 RULES_INTEGRITY_AUDIT
```

优先于训练。

---

# Part Q — Mandatory Future PPO Rule Gate

任何 PPO 前必须验证：

## Hospice / University

```text
Hospice 必须 staffed
正常 plantation/quarry 可触发
Hacienda extra facedown plantation 不触发 Hospice colonist
colonist fallback 正确

University 必须 staffed
新建 building 最多直接放 1 colonist
multi-circle building 仍只给 1
新建 University 不能自触发
colonist fallback 正确
```

## Captain

```text
empty ships = 5 / 6 / 7
6 corn
legal = {6, 7}
illegal = {5}

6 goods + empty 5 / 7
legal = {7}

4 goods + empty 5 / 7
legal = {5, 7}
```

规则：

```text
maximize actual shipped quantity
not "always choose largest empty ship"
```

## Craftsman

```text
all players normal production first
then Craftsman optional extra good
only if supply remains
```

未完成：

```text
FUTURE_PPO_BLOCKED
```

---

# Part R — Model / Reward / Curriculum

默认：

```text
Model = KEEP 128-128
Reward = KEEP terminal_rank
Curriculum = KEEP FIXED / STOP TUNING
```

---

# Part S — Local Artifacts

建议：

```text
runs/strategy_diagnostics/stage_f8_3/
├── reproduction/
├── compact_variants/
├── r2_relations/
├── reconstruction/
├── attenuation/
├── amplitude_sweep/
├── matched_amplitude/
├── critic/
├── policy/
├── activation/
├── rollout_alignment/
├── information_recovery/
├── ranking/
└── decision_matrix/
```

全部 Git ignored。

---

# Part T — Required Tests

至少：

```text
checkpoint SHA
F8.2 reproduction
R2 algebraic relation fit
R3 constant-zero proof
compact reconstruction
rank/effective-rank computation
amplitude sweep determinism
matched-amplitude calculation
critic recomputation
policy KL correctness
activation extraction
information-recovery split integrity
public-info audit
seat rotation
no-update proof
no checkpoint creation
```

---

# Part U — Validation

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

并且：

```text
public replay PASS
cross-process replay PASS
diagnostic reproducibility PASS
NO_UPDATE_PROOF PASS
```

---

# Part V — Final Report

创建：

```text
reports/<max+1>_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_REPORT.md
```

预计：

```text
reports/32_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_REPORT.md
```

必须实际检查 max+1。

报告至少包含：

```text
Executive Decision
F8.2 Evidence Carried Forward
Protected Models
Reproduction Gate
R2 Algebraic Redundancy
R3 Constant Coordinate
Group Effective Ranks
Compact Variant Definitions
Semantic Compact R2
Groupwise Compact Full-Rank
Groupwise Compact Low-Rank
Reconstruction Audit
Signal Attenuation Audit
Amplitude Sweep
Matched-Amplitude Compact Test
Critic Calibration
Policy Stabilization
Hidden Activation
Rollout Value Alignment
Information-Recovery Probe
Semantic Interpretability
Candidate Ranking
Compact Admission Gate
Rule-Integrity PPO Blocker
Model Recommendation
Reward Recommendation
Curriculum Recommendation
Next Experiment
Validation
Git Handoff
```

---

# Part W — Git

建议：

```text
1. feat: add Stage F8.3 compact relational frozen diagnostics
2. test: validate compact reconstruction and attenuation controls
3. docs: record Stage F8.3 compact relational report
```

普通 push：

```text
origin/analysis/stage-f8-3-compact-relational-frozen-probe
```

若 GitHub 443 失败：

```text
记录失败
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

STAGE F.8.3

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


REPRODUCTION

F8.2 reproduction:
PASS / FAIL


R2 REDUNDANCY

dim0→dim1 relation:
R²:
max residual:

dim0→dim3 relation:
R²:
max residual:

R2 compact dims admitted:


R3 CONSTANT

constant dim:
YES / NO

value:

information loss if removed:
ZERO / NONZERO


GROUP RANKS

R2:
R3:
R4:
Combined:


COMPACT VARIANTS

PCA15:
PCA8:
Semantic compact R2:
Semantic compact R2+R3:
Groupwise full rank:
Groupwise low rank:


RECONSTRUCTION

Best lossless compact:
Width:
RMSE:
Max error:


ATTENUATION

Raw relational/base ratio:
PCA15 ratio:
Best semantic compact ratio:

Verdict:
SUPPORTED / NOT_SUPPORTED / MIXED


AMPLITUDE SWEEP

alpha=0:
alpha=.25:
alpha=.50:
alpha=.75:
alpha=1.00:
alpha=1.25:

Best alpha:


MATCHED AMPLITUDE

Best compact:
Matched scale:
Policy KL:
Critic MAE/RMSE:

Geometry signal:
YES / NO / MIXED


CRITIC

V2:
V3_RAW:
Best compact:

Critic gate:
PASS / FAIL


POLICY

V3_RAW KL→V2:
Best compact KL→V2:
KL reduction:
Action mismatch:

Policy gate:
PASS / FAIL


ACTIVATION

Raw similarity:
Best compact similarity:


ROLLOUT ALIGNMENT

Raw value error:
Best compact value error:
Advantage-sign consistency:


INFORMATION RECOVERY

R2:
R3:
R4:

Non-regression:
PASS / FAIL


INTERPRETABILITY

Best compact:
SEMANTIC / PCA / MIXED


COMPACT GATE

COMPACT_FROZEN_STRONG_POSITIVE
/
COMPACT_PARTIAL
/
COMPACT_NEGATIVE


RULE-INTEGRITY FUTURE PPO GATE

Hospice / University:
PENDING / PASS / FAIL

Captain 5/6/7 + 6 corn:
PENDING / PASS / FAIL

Craftsman timing:
PENDING / PASS / FAIL

Future PPO:
BLOCKED / CLEARED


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

C1 RULES_INTEGRITY_AUDIT
/
C2 COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION
/
C3 ATTENUATION_SCALING_FROZEN_PROBE
/
C4 SHARED_TRUNK_INTERFERENCE_DIAGNOSTIC
/
C5 CRITIC_AUXILIARY_DIAGNOSTIC
/
C6 ABANDON_RELATIONAL_V3_FOR_NOW
/
C7 MORE_EVIDENCE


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
prompts/29_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_REPORT.md
```

---

# Final Principle

F8.2 的结果不是：

```text
“normalize V3 就好了”
```

真正的信号是：

```text
compact coordinates 能让 frozen policy 更接近 V2，
但 critic 尚未同步改善。
```

F8.3 必须区分：

```text
A. 去冗余 / 更好 geometry 真有帮助
vs
B. 只是 relational signal 被削弱，导致 policy 回到更像 V2
```

只有排除 B，并同时得到：

```text
policy improvement
critic improvement
information retention
activation improvement
```

才有资格把 compact representation 送进未来 controlled PPO ablation。

任何未来 PPO 仍必须先完成：

```text
RULES_INTEGRITY_AUDIT
```

本阶段始终：

```text
Official Champion = D0
Formal PPO Observation Baseline = V2
```
