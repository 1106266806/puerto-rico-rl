# 27_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_PROMPT.md

# Stage F.8.1 — V3 Interference Diagnostic
## Redundancy × Critic × Optimization × Scaling
## NO PPO TRAINING / NO CHECKPOINT / NO PROMOTION

---

## 0. Mission

执行：

```text
Stage F.8.1 — D_V3_INTERFERENCE_DIAGNOSTIC
```

F8 已正式给出：

```text
Outcome = D
V3 < matched V2
V3 = rejected for PPO
V2 = formal observation baseline
Official Champion = D0 @ 1.3M
唯一下一实验 = D_V3_INTERFERENCE_DIAGNOSTIC
```

F8 当前 root-cause ranking：

```text
1. REDUNDANCY_INTERFERENCE
2. CRITIC_INTERFERENCE
3. OPTIMIZATION_INTERFERENCE
4. SCALING_INTERFERENCE
5. OVERFIT_TO_RELATIONAL_PROXIES
```

并且：

```text
R2 = ACTIVE
R3 = ACTIVE
R4 = ACTIVE
```

因此本阶段不再问“V3 有没有用到 relational features”，而要回答：

> active relational pathways 为什么会让 PPO 比 matched V2 更差？

本阶段明确：

```text
PPO training = NO
PPO smoke = NO
optimizer update = NO
new checkpoint = NO
promotion = NO
reward change = NO
network change = NO
curriculum change = NO
V2 modification = NO
formal V3 redesign = NO
```

---

## 1. Authoritative Inputs

必须读取：

```text
AGENTS.md

prompts/25_STAGE_F7_FINAL_CONTINUATION_V2_VS_V3_PPO_TRAINING_PROMPT.md
prompts/26_STAGE_F8_POST_F7_DECISION_ROUTER_AND_NEXT_EXPERIMENT_PROMPT.md

reports/27_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_REPORT.md
reports/28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md
reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md
```

以及：

```text
runs/ppo_baseline/stage_f7_v2_v3_ablation/
runs/strategy_diagnostics/stage_f8/
```

优先复用已有数据，不重复生成已有诊断。

---

## 2. Protected Models

### D0 Champion

```text
global step = 1,300,000
SHA-256 =
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

### Matched V2

```text
global step = 1,400,000
SHA-256 =
353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475
```

### Rejected V3

```text
global step = 1,400,000
SHA-256 =
A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6
```

全部 READ-ONLY。

---

## 3. Formal Baseline

```text
Formal PPO Observation Baseline = V2
Official Champion = D0
V3 = research artifact only
```

本 Prompt 不得把 V3 恢复为训练候选。

---

## 4. Git

从 F8 最新安全 commit 创建：

```text
analysis/stage-f8-1-v3-interference-diagnostic
```

开始前：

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
删除历史 Prompt
```

---

## 5. Core Questions

必须回答：

```text
Q1. R2/R3/R4 的冗余是否足以造成输入或 shared trunk interference？
Q2. V3 critic 是否发生系统性 calibration drift？
Q3. relational pathways 是否造成 policy/value shared-trunk sensitivity 冲突？
Q4. 是否存在 feature scale / influence imbalance？
Q5. 下一步最值得验证的最小 intervention 是什么？
```

---

# Part A — Input Redundancy

## 6. Full 6,763-State Covariance Audit

对全部 6,763 frozen states 计算 17 dims：

```text
R2 = 4
R3 = 7
R4 = 6
```

报告：

```text
variance
std
min/max
unique count
Pearson correlation
Spearman if cheap
matrix rank
SVD singular values
effective rank
condition number
```

必须复验 F8 观察：

```text
R2 dim0 vs dim1 |corr| ≈ 1.0
R2 dim0 vs dim3 |corr| ≈ 0.981
R3 has one constant dimension
```

如果不一致，报告 mismatch，不得静默修正。

---

## 7. Dimension Classification

预注册：

```text
variance == 0       → CONSTANT
|corr| >= 0.98      → NEAR_REDUNDANT
very low variance   → LOW_VARIANCE
otherwise           → INDEPENDENT / UNRESOLVED
```

对每个 dimension 输出 classification。

---

# Part B — Frozen Leave-One-Group-Out

## 8. Variants

禁止训练，只做 frozen inference：

```text
V3_FULL
V3_MINUS_R2
V3_MINUS_R3
V3_MINUS_R4
```

对应 group 输入设为 neutral 0。

必须确认：

```text
V2 447-dim prefix unchanged
legal mask unchanged
model weights unchanged
```

---

## 9. Required State Sets

至少：

```text
100 critic states from F8
75 high-signal states
>=500 additional mixed frozen states
```

比较：

```text
action agreement
KL divergence
entropy
top-1 probability
top-2 gap
value prediction
```

目标：

> 哪个 group 对 V3 相对 V2/D0 的 policy/value displacement 最大？

---

## 10. Leave-One-Dimension-Out Priority

只对高风险维度：

```text
R2 duplicate dim A
R2 duplicate dim B
R2 high-corr control-risk dim
R3 constant dim
```

测：

```text
policy KL shift
entropy shift
value shift
action change rate
```

不要暴力枚举全部 17 dims。

---

# Part C — Orthogonalized Diagnostic

## 11. R2/R3/R4 Low-Rank Probe

对 frozen features：

```text
center
SVD / PCA
```

只做 diagnostic representation。

回答：

```text
effective independent dimensions
variance explained
原始 17 dims 是否明显 rank-deficient
```

禁止接入 PPO trainer。

---

# Part D — Shared-Trunk Sensitivity

## 12. Hidden Activation Extraction

对相同 frozen states，读取：

```text
D0
V2 1.4M
V3 1.4M
```

实际网络层：

```text
first hidden pre-activation
first hidden post-ReLU
second hidden activation
policy logits
value output
```

报告：

```text
mean/std
zero fraction
L2 norm
cosine similarity
linear CKA if cheap
```

按：

```text
ALL
MIXED_OLD
MIXED_NEW
EXPERT
CONTROL
High |R2|
High |R3|
High |R4|
```

分层。

---

## 13. Input Sensitivity

对 V3 计算 inference sensitivity：

```text
∂selected_logit / ∂input
∂value / ∂input
```

分别汇总：

```text
V2 prefix 447 dims
R2
R3
R4
```

报告：

```text
relational/base gradient norm ratio
```

注意：

```text
这是 inference gradient
不是 PPO optimizer gradient
```

---

# Part E — Critic Interference

## 14. Fixed-Public Critic Probe

复用 F8 的 100 fixed public states 和 reference target。

该 target：

```text
off-policy diagnostic reference
NOT ground truth
```

比较：

```text
D0
V2
V3_FULL
V3_MINUS_R2
V3_MINUS_R3
V3_MINUS_R4
```

报告：

```text
bias
MAE
RMSE
Pearson
Spearman if stable
calibration bins
```

按：

```text
ALL
MIXED_OLD
MIXED_NEW
EXPERT
CONTROL
```

分层。

核心问题：

> Mask 掉哪个 group 后，V3 critic calibration 最明显向 V2/D0 恢复？

---

# Part F — Policy Divergence

## 15. High-Signal + Random Mixed States

至少：

```text
25 high |R2|
25 high |R3|
25 high |R4|
>=100 random mixed states
```

比较：

```text
D0
V2
V3_FULL
V3_MINUS_R2
V3_MINUS_R3
V3_MINUS_R4
```

指标：

```text
action mismatch
KL(V3||V2)
KL(V3||D0)
entropy
top-1 probability
top-2 gap
```

---

# Part G — Early / Mid / Late Drift

## 16. Checkpoints

使用 step-matched：

```text
1.325M
1.350M
1.375M
1.400M
```

V2 与 V3。

固定 states 上记录：

```text
policy KL
value bias
new-column weight norms
group sensitivity
hidden activation similarity
```

每 group 分类：

```text
EARLY_SPIKE
MONOTONIC_DRIFT
LATE_DRIFT
STABLE
NON_MONOTONIC
```

只能说 divergence/drift，不得直接声称 causal。

---

# Part H — Real Rollout Return / Advantage Diagnostic

## 17. Feasibility

F8 明确：

```text
advantage arrays = NOT_AVAILABLE
```

检查 trainer 是否可在：

```text
NO OPTIMIZER UPDATE
```

条件下运行短 diagnostic rollout 并记录：

```text
reward
return
value target
GAE advantage
```

---

## 18. Diagnostic Rollout

允许：

```text
frozen policy rollout only
```

模型：

```text
V2 1.4M
V3 1.4M
```

可选 D0。

优先 ecologies：

```text
S_NEW + SLD + QB
S_NEW + QB + HHE
S_NEW + SLD + HHE
```

建议：

```text
>=256 games/model
```

最低：

```text
128 games/model
```

balanced seats。

---

## 19. Persisted Fields

至少：

```text
public state digest
chosen action
logprob
value
reward
return
GAE advantage
done
ecology
seat
round
R2/R3/R4 values
```

禁止记录 hidden/private future info。

---

## 20. Advantage Stratification

比较 V2 vs V3：

```text
high |R2|
high |R3|
high |R4|
low relational magnitude
```

指标：

```text
advantage mean/std
positive fraction
p10/p50/p90
value error
extreme tails
```

目标：

> V3 是否在 relational high-signal states 上出现更差的 value/advantage alignment？

---

## 21. No-Update Proof

rollout 前后必须证明：

```text
model parameter SHA/hash unchanged
optimizer step count unchanged
checkpoint directory unchanged
```

输出：

```text
NO_UPDATE_PROOF = PASS
```

---

# Part I — Scaling Audit

## 22. Effective Influence

每个 relational dim 计算：

```text
feature std
input weight norm
feature_std × weight_norm
inference gradient sensitivity
```

构造：

```text
effective influence score
```

说明这是 heuristic diagnostic，不是 causal quantity。

---

## 23. R2 Deep Dive

重点：

```text
R2 dim0
R2 dim1
R2 dim3
```

判断：

```text
是否 near-duplicate
且同时具有较高 weight/sensitivity
```

若是：

```text
REDUNDANT_HIGH_INFLUENCE
```

---

## 24. R3 Deep Dive

检查 constant dim：

```text
constant value
input weight growth
mask 后 policy/value change
```

如果它是非零常数：

```text
可能近似额外 bias path
```

必须单独报告，但不得直接说这是根因。

---

## 25. R4 Deep Dive

R4 没有 near-perfect redundancy。

重点判断：

```text
是否自身高 influence
或只是 shared-trunk interference 的伴随信号
```

---

# Part J — Counterfactual High-Signal Audit

## 26. Reuse F5 Counterfactual States

至少：

```text
>=50 states
```

优先 high R2/R3/R4。

比较：

```text
D0 action
V2 action
V3 action
V3-minus-group action
```

已有 outcomes 就复用。

本 Prompt 不需要新建大规模 counterfactual rollout。

---

# Part K — Evidence Matrix

## 27. Root Causes

对：

```text
REDUNDANCY_INTERFERENCE
CRITIC_INTERFERENCE
OPTIMIZATION_INTERFERENCE
SCALING_INTERFERENCE
OVERFIT_TO_RELATIONAL_PROXIES
```

建立：

| Hypothesis | Evidence For | Evidence Against | Confidence |
|---|---|---|---|

Confidence：

```text
HIGH
MEDIUM
LOW
INSUFFICIENT
```

禁止写：

```text
PROVEN CAUSE
```

除非有真正 controlled intervention。

---

# Part L — Future Minimal Variant Ranking

## 28. Rank Without Training

只排序，不训练：

```text
V2 baseline
V2 + R3 + R4
V2 + compact-R2 + R3 + R4
V2 + orthogonalized-R2 + R3 + R4
V2 + R2 only
V2 + R3 only
V2 + R4 only
```

给：

```text
expected diagnostic value
risk
information retained
interference risk
```

---

## 29. Compact-R2 Candidate

如果 redundancy evidence 足够，允许提出：

```text
compact-R2
```

只记录：

```text
retained dims
removed dims
effective-rank rationale
information-loss estimate
```

不得接入 PPO。

---

## 30. Constant-R3 Candidate

如果 constant dimension 明确没有 state information，允许提出：

```text
R3 without constant dim
```

仅作为未来 ablation candidate。

---

# Part M — Recommendations

## 31. Model

只能：

```text
KEEP 128-128
TEST LARGER MLP LATER
TEST RELATIONAL ARCHITECTURE LATER
INSUFFICIENT
```

无直接 capacity 证据时默认 KEEP 128-128。

---

## 32. Reward

默认：

```text
KEEP terminal_rank
```

若真实 rollout advantage 强支持 critic/credit 问题，可推荐：

```text
TEST AUXILIARY OBJECTIVE
```

禁止 dense reward / reward shaping。

---

## 33. Curriculum

默认：

```text
KEEP FIXED / STOP TUNING
```

只有明确 exposure confound 才允许建议 revisit。

---

# Part N — Next Experiment Router

## 34. Select Exactly One

最终只允许：

```text
N1 COMPACT_RELATIONAL_FROZEN_PROBE
N2 COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION
N3 CRITIC_AUXILIARY_DIAGNOSTIC
N4 SHARED_TRUNK_INTERFERENCE_DIAGNOSTIC
N5 SCALING_NORMALIZATION_PROBE
N6 MORE_EVIDENCE
```

Admission：

```text
N1: redundancy strongest but causal effect未验证
N2: compact frozen probe 已明显改善且 audits PASS
N3: real advantage/value error strongly支持 critic issue
N4: shared-trunk interference strongest
N5: scaling imbalance strongest
N6: evidence mixed
```

本阶段不执行任何 N2 PPO。

---

# Part O — Artifacts / Validation / Git

## 35. Local Artifacts

建议：

```text
runs/strategy_diagnostics/stage_f8_1/
├── redundancy/
├── leave_one_group_out/
├── orthogonalized/
├── trunk/
├── critic/
├── policy_divergence/
├── drift/
├── rollout_advantage/
├── scaling/
├── counterfactual/
└── decision_matrix/
```

全部 Git ignored。

---

## 36. Required Tests

至少：

```text
checkpoint SHA
frozen state digest
leave-one-group masking correctness
leave-one-dim correctness
activation extraction
gradient sensitivity determinism
critic metric recomputation
policy KL
rollout no-update proof
advantage persistence
public-info audit
seat rotation
no checkpoint creation
```

---

## 37. Validation

最终至少：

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
checkpoint SHA PASS
public replay PASS
cross-process replay PASS
diagnostic reproducibility PASS
NO_UPDATE_PROOF PASS
```

---

## 38. Report

创建：

```text
reports/<max+1>_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md
```

预计：

```text
reports/30_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md
```

但必须检查实际 max+1。

---

## 39. Required Report Structure

至少：

```text
Executive Decision
F8 Evidence Carried Forward
Protected Models
Input Redundancy
Effective Rank
Leave-One-Group-Out
Leave-One-Dimension-Out
Orthogonalized Probe
Shared-Trunk Sensitivity
Input Sensitivity
Critic Calibration
Policy Divergence
Early/Mid/Late Drift
Rollout Advantage Diagnostic
Scaling Audit
R2 Deep Dive
R3 Deep Dive
R4 Deep Dive
Counterfactual High-Signal Audit
Interference Evidence Matrix
Root-Cause Ranking
Minimal Future Variant Ranking
Model Recommendation
Reward Recommendation
Curriculum Recommendation
Next Experiment
Validation
Git Handoff
```

---

## 40. Git Commit Strategy

建议：

```text
1. feat: add Stage F8.1 V3 interference diagnostics
2. test: validate frozen interference and no-update protocol
3. docs: record Stage F8.1 interference report
```

普通 push：

```text
origin/analysis/stage-f8-1-v3-interference-diagnostic
```

失败：

```text
记录失败
保留本地 commits
不要 force push
```

---

# 41. Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.8.1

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


REDUNDANCY

R2 effective rank:

R3 effective rank:

R4 effective rank:

Combined effective rank:

R2 near-duplicate pairs:

R3 constant dims:

Verdict:
HIGH / MEDIUM / LOW


LEAVE-ONE-GROUP-OUT

-R2:
Policy effect:
Value effect:

-R3:
Policy effect:
Value effect:

-R4:
Policy effect:
Value effect:

Largest distortion contributor:


ORTHOGONALIZED PROBE

Effective dimensions:

Result:


SHARED TRUNK

Layer 1 similarity:

Layer 2 similarity:

High-R2:

High-R3:

High-R4:

Verdict:


INPUT SENSITIVITY

Base gradient norm:

R2:

R3:

R4:


CRITIC

D0 MAE/RMSE:

V2 MAE/RMSE:

V3 FULL MAE/RMSE:

V3-R2:

V3-R3:

V3-R4:

Largest recovery:


POLICY

V3/V2 mismatch:

V3/D0 mismatch:

High-R2 KL:

High-R3 KL:

High-R4 KL:


DRIFT

1.325M:

1.350M:

1.375M:

1.400M:

R2:

R3:

R4:


ROLLOUT ADVANTAGE

Available:
YES / NO

Games:

NO_UPDATE_PROOF:
PASS / FAIL

V2:

V3:

High-R2:

High-R3:

High-R4:


SCALING

R2 influence:

R3 influence:

R4 influence:

Dominant imbalance:


ROOT CAUSES

1.
Confidence:

2.
Confidence:

3.
Confidence:

4.
Confidence:

5.
Confidence:


MINIMAL FUTURE VARIANTS

1.

2.

3.

4.


MODEL

KEEP 128-128
/
TEST LARGER MLP LATER
/
TEST RELATIONAL ARCHITECTURE LATER
/
INSUFFICIENT


REWARD

KEEP terminal_rank
/
TEST AUXILIARY OBJECTIVE
/
INSUFFICIENT


CURRICULUM

KEEP FIXED / STOP TUNING
/
REVISIT


NEXT EXPERIMENT

N1 COMPACT_RELATIONAL_FROZEN_PROBE
/
N2 COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION
/
N3 CRITIC_AUXILIARY_DIAGNOSTIC
/
N4 SHARED_TRUNK_INTERFERENCE_DIAGNOSTIC
/
N5 SCALING_NORMALIZATION_PROBE
/
N6 MORE_EVIDENCE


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
prompts/27_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F8_1_V3_INTERFERENCE_DIAGNOSTIC_REPORT.md
```

---

# 42. Final Principle

F7 已经证明：

```text
R2/R3/R4 pathways ACTIVE
但 V3 PPO performance WORSE
```

因此最危险的下一步是：

```text
继续训练 V3
再加更多 relational features
直接改 reward
直接扩大网络
```

F8.1 必须先回答：

> V3 为什么会比 matched V2 更差？

只有把：

```text
redundancy
critic
optimization
scaling
proxy overfit
```

的证据拆开，才允许下一阶段做真正 controlled intervention。

本阶段始终：

```text
Official Champion = D0
Formal PPO Observation Baseline = V2
```
