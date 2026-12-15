# 31_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_PROMPT.md

# Stage F.10 — Compact Relational Controlled PPO Ablation Design
## C11 Groupwise Full-Rank × C9 R3-PCA × V2 Baseline
## DESIGN / PREFLIGHT ONLY — NO PPO TRAINING YET

---

# 0. Mission

执行：

```text
Stage F.10 — COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN
```

这是 Stage F9 `RULES_INTEGRITY_PASS` 后的正式下一路线。

当前状态：

```text
RULES_INTEGRITY_PASS
NO_RULE_DEFECT_FOUND
TRAINING_IMPACT_NONE
PPO_RULE_GATE = CLEARED
```

因此：

```text
过去 D0/V2/F7/F8/F9 结论无需因规则问题重分类
```

但本 Prompt 仍然：

```text
不执行 PPO
不更新 optimizer
不创建 checkpoint
不做 promotion
```

本阶段唯一目标：

> **把未来 C11/C9 vs V2 的 controlled PPO ablation 设计到可直接执行、可复现、可公平比较、可明确决策的程度。**

---

# 1. Authoritative Inputs

必须读取：

```text
AGENTS.md

prompts/29_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_PROMPT.md
prompts/30_STAGE_F9_RULES_INTEGRITY_AUDIT_PROMPT.md

reports/32_STAGE_F8_3_COMPACT_RELATIONAL_FROZEN_PROBE_REPORT.md
reports/33_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md
```

并复用：

```text
runs/strategy_diagnostics/stage_f8_3/
runs/ppo_baseline/stage_f7_v2_v3_ablation/
```

不得重新推翻已经通过的规则结论。

---

# 2. Protected Baselines

## Official Champion

```text
D0 @ global 1.3M

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

## Formal Observation Baseline

```text
V2 @ global 1.4M

SHA-256:
353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475
```

## Rejected V3 Reference

```text
V3 @ global 1.4M

SHA-256:
A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6
```

本阶段：

```text
Champion remains D0
Formal baseline remains V2
```

---

# 3. Frozen Strong-Positive Candidates

F8.3 strong-positive candidates：

```text
C11_GROUPWISE_COMPACT_FULL_RANK
C9_R3_PCA_COMPACT
```

必须按 F8.3 的确切定义复现。

---

# 4. Candidate Definitions

## C11 — Groupwise Compact Full-Rank

F8.3 定义：

```text
R2 -> all nonzero local PCA directions
R3 -> all nonzero local PCA directions
R4 -> all nonzero local PCA directions
```

总 relational width：

```text
15
```

性质：

```text
lossless on frozen reference
group identity preserved
policy gate PASS
critic gate PASS
activation similarity improves
information recovery non-regression PASS
```

---

## C9 — R3 PCA Compact

F8.3 定义：

```text
R2 raw
R3 -> local full-rank PCA coordinates
R4 raw
```

relational width：

```text
16
```

性质：

```text
lossless on frozen reference
policy gate PASS
critic gate PASS
information recovery PASS
```

---

# 5. Key Experimental Question

未来实验必须回答：

> **在完全相同 PPO 训练条件下，C11 或 C9 是否比 V2 更容易学习出更强的 mixed-table policy？**

不是：

```text
compact frozen probe 看起来更接近 V2
```

而是：

```text
compact observation 是否真正提升 PPO learning outcome
```

---

# 6. Experimental Arms

预注册三臂：

```text
Arm A = V2 baseline
Arm B = C11_GROUPWISE_COMPACT_FULL_RANK
Arm C = C9_R3_PCA_COMPACT
```

不得中途增加第四臂。

---

# 7. Common Parent

三臂必须从同一个 protected parent 开始。

优先：

```text
D0 @ global 1.3M
```

理由：

```text
已知稳定 champion
避免以失败 V3 作为 parent
```

如果技术上必须使用 V2 1.4M parent：

```text
必须在报告中明确说明
并重新论证公平性
```

默认禁止未经说明改变 parent。

---

# 8. Input Initialization

若从 D0 开始：

```text
Arm A:
D0 -> V2 input

Arm B:
D0 -> C11 input

Arm C:
D0 -> C9 input
```

对于新增输入列：

```text
copy all existing D0-compatible weights
new observation columns zero-init
```

确保：

```text
initial policy equivalence
```

---

# 9. Initial Policy Equivalence Gate

至少：

```text
>=1000 public frozen states
```

比较三臂初始：

```text
logits
masked probabilities
value
argmax action
```

要求：

```text
max logit delta = 0 or numerical tolerance
max value delta = 0 or tolerance
argmax mismatch = 0
```

若 FAIL：

```text
STOP
INITIAL_EQUIVALENCE_FAIL
```

---

# 10. Optimizer State

若继承 D0 Adam：

```text
existing parameter moments copied
new input columns moments = 0
```

必须验证。

不得：

```text
给不同 arm 不同 optimizer reset policy
```

---

# 11. Network

三臂统一：

```text
128-128 ReLU
same policy/value heads
same optimizer
same PPO hyperparameters
```

禁止：

```text
C11 用更大网络
C9 用更小网络
```

---

# 12. Reward

统一：

```text
terminal_rank
```

禁止：

```text
dense reward
reward shaping
auxiliary objective
```

---

# 13. Curriculum

保持 F7/F8 已冻结 curriculum。

若当前标准仍是：

```text
25 / 20 / 35 / 10 / 10
floors 20 / 15 / 30 / 5 / 5
```

则继续使用。

必须从代码/旧报告复验实际定义，不得凭记忆静默套用。

---

# 14. Opponent Registry

冻结：

```text
Strategic OLD
Strategic NEW
SLD_v3
QB_v3
HHE_v3
D0
A/B/C historical policies
Random when protocol requires
```

不得训练途中更新 expert bots。

---

# 15. Training Budget

建议正式 ablation：

```text
+100k env steps per arm
```

从：

```text
1.3M -> 1.4M
```

若 parent 为 D0。

Milestones：

```text
1.325M
1.350M
1.375M
1.400M
```

三臂完全一致。

---

# 16. Smoke Gate

正式训练前：

```text
4096 steps / arm
```

仅检查：

```text
finite loss
finite value
finite entropy
legal actions
optimizer updates
sample accounting
recovery
```

Smoke：

```text
不计入正式 +100k
正式 run 必须从 parent 重启
```

---

# 17. Training Order

必须预注册。

建议：

```text
A -> B -> C
```

或：

```text
B -> C -> A
```

任选其一，但要在运行前写死。

若串行：

```text
同 machine
同 software state
同 deterministic seed namespace
```

---

# 18. Seed Fairness

三臂必须使用：

```text
paired seed indices
paired opponent assignments
paired seat schedules
paired curriculum schedules
```

不得：

```text
每臂独立随机抽样导致 ecology exposure 不同
```

---

# 19. Process Gate

开始训练前扫描：

```text
duplicate PPO process
orphan python process
GPU/CPU contention
```

不得盲杀进程。

分类：

```text
ACTIVE
STALE
UNKNOWN
```

只有确认无冲突后继续。

---

# 20. Observation Semantics Audit

正式训练前必须重新验证：

```text
C11 public-only
C9 public-only
no hidden VP
no future RNG
no deck order
no secret opponent info
```

---

# 21. Compact Transform Freeze

C11/C9 的 PCA basis / centering statistics：

```text
必须冻结
```

来源：

```text
F8.3 6,763 frozen reference states
```

不得：

```text
训练过程中 online refit PCA
```

---

# 22. Versioned Observation Candidates

建议明确命名：

```text
observation-v3c11-groupwise-fullrank-v1
observation-v3c9-r3-fullrank-pca-v1
```

但：

```text
仅 candidate
不替换正式 V2 schema
```

---

# 23. Performance Gate

训练前 benchmark：

```text
V2
C11
C9
```

建议：

```text
batch=4
warmup>=200
>=7 reps
B1=500
B2=2000
B3=6763
```

门禁：

```text
candidate median <= 2.0x V2
aggregate <= 1.8x preferred
no repeated >2.0x tail failures
```

如果某候选超限：

```text
PERF_BLOCKED(candidate)
```

不得训练该臂。

---

# 24. Training Health Gates

每 milestone：

```text
policy loss finite
value loss finite
entropy finite
KL finite
clip fraction finite
grad norm finite

illegal action = 0
empty mask = 0
NaN = 0
Inf = 0
```

---

# 25. Sample Accounting

每 arm 记录：

```text
env steps
episodes
PPO updates
ecology counts
opponent counts
seat counts
role counts
```

要求 paired exposure 差异在预注册 tolerance 内。

---

# 26. Core Evaluation Protocols

沿用 F7 M1–M13。

必须至少：

```text
M1 RRR
M2 SSS
M3 D0 triple
M4 ABC

M5 OLD + D0 + A
M6 NEW + D0 + A

M7 OLD + SLD + QB
M8 NEW + SLD + QB
M9 OLD + QB + HHE
M10 NEW + QB + HHE
M11 OLD + SLD + HHE
M12 NEW + SLD + HHE

M13 expert triple
```

每个 milestone：

```text
A/B/C all evaluated
```

---

# 27. Primary Comparison

核心比较优先级：

```text
1. C11 vs V2
2. C9 vs V2
3. C11 vs C9
```

不要先比较 compact candidate vs D0。

---

# 28. Metrics

至少：

```text
first-place rate
joint-first rate
average rank
VP
score margin
seat split
rounds
end reason

produced goods
sold goods
shipped goods
trading income
shipping VP
terminal money
terminal goods
```

---

# 29. Practical Non-Regression

沿用：

```text
first-place delta >= -0.03
average-rank improvement >= -0.10
score-margin delta >= -1.5
```

注意 rank 指标方向必须在实现中明确。

---

# 30. Practical Improvement

某 protocol 只有满足 non-regression 后，并且至少：

```text
first-place >= +0.03
OR
avg-rank improvement >= +0.10
OR
score-margin >= +1.5
```

才计：

```text
PRACTICAL_IMPROVEMENT
```

---

# 31. Mixed Representation Gate

对：

```text
M7–M12
```

候选 vs matched V2：

要求：

```text
>=4 / 6 practical improvements
remaining cells non-regressive
```

且 NEW cells：

```text
M8 / M10 / M12
>=2 / 3 practical improvements
```

---

# 32. Control Ecology Gate

必须：

```text
M1
M2
M3
M4
M13
```

全部 non-regressive。

任一明显 regression：

```text
candidate fails representation transfer gate
```

---

# 33. Candidate Selection

每个 candidate：

```text
C11
C9
```

在 4 个 milestones 中选择 best eligible checkpoint。

不能：

```text
挑一个只在某单 cell 好的 checkpoint
```

必须同时通过：

```text
mixed representation gate
control ecology gate
training health
```

---

# 34. Step-Matched V2

候选 checkpoint 在：

```text
step S
```

则对照：

```text
V2 exactly step S
```

不得拿不同 step 的 V2 比。

---

# 35. Candidate Outcomes

分别对 C11、C9：

```text
REPRESENTATION_PASS
REPRESENTATION_PARTIAL
REPRESENTATION_FAIL
```

---

# 36. Formal Holdout Eligibility

只有候选先通过 milestone representation gate，才进入正式 holdout。

否则：

```text
NO_FORMAL_HOLDOUT(candidate)
```

---

# 37. Formal Holdout H1–H13

若有候选：

```text
H1–H13
```

沿用 M1–M13 生态定义。

每候选：

```text
candidate
matched V2
fresh D0
```

总计至少：

```text
>=3000 games per model
```

即每个 eligible candidate：

```text
candidate >=3000
matched V2 >=3000
fresh D0 >=3000
```

平衡 seats。

---

# 38. Statistical Analysis

使用：

```text
500 seed-clustered bootstrap replicates
```

报告：

```text
point estimate
95% CI
```

至少：

```text
first-place delta
rank delta
margin delta
```

---

# 39. Formal Representation Gate

候选 vs matched V2：

```text
H7–H12 >=4/6 practical improvements
remaining non-regressive
NEW H8/H10/H12 >=2/3 improvements
```

Controls：

```text
H1
H2
H4
H13
```

全部 non-regressive。

---

# 40. Absolute Strength Gate

只有：

```text
Formal Representation Gate PASS
```

后才能看 candidate vs fresh D0。

不得反过来。

---

# 41. Promotion Gate

只有候选同时：

```text
Representation Gate PASS
Absolute Strength Gate PASS
Training health PASS
Recovery PASS
Determinism PASS
Public-info PASS
Rule-integrity inherited PASS
```

才：

```text
PROMOTION_ELIGIBLE
```

但实际 promotion 仍需报告明确决定。

---

# 42. Multi-Candidate Selection

如果：

```text
C11 PASS
C9 FAIL
```

选 C11。

如果：

```text
C9 PASS
C11 FAIL
```

选 C9。

如果都 PASS：

优先：

```text
formal mixed-table strength
then control retention
then smaller variance
then simpler semantics/implementation
```

不要只按平均分。

---

# 43. If Both Fail

如果：

```text
C11 FAIL
C9 FAIL
```

则：

```text
compact frozen advantage did not transfer to PPO
```

禁止：

```text
继续加 compact variants
直接延长预算
```

下一步应做：

```text
optimization/credit diagnosis
```

---

# 44. If C11 > C9

若 C11 明显优于 C9：

可能支持：

```text
multi-group compact conditioning matters
```

但不得直接声称 causal mechanism proven。

---

# 45. If C9 > C11

若 C9 明显优于 C11：

可能支持：

```text
R3 is the most useful compact intervention
```

同样仅作实验结果解释。

---

# 46. Recovery / Restart Gate

训练中如果暂停：

```text
resume exact checkpoint
verify optimizer state
verify env step
verify scheduler state
verify RNG state
```

不得：

```text
silent restart with new seed
```

---

# 47. Fixed-Prefix Diagnostics

如果候选产生：

至少：

```text
>=50 fixed-prefix public states
```

比较：

```text
D0
V2
candidate
```

记录：

```text
actions
legal probs
value
C11/C9 coordinates
```

诊断用，不作为 promotion 主证据。

---

# 48. Battle Reports

battle reports：

```text
local / ignored
```

不得提交大型 artifact。

---

# 49. No Mid-Experiment Redesign

训练开始后禁止改变：

```text
reward
network
observation transform
PCA basis
curriculum
opponents
training steps
seed schedule
evaluation protocols
thresholds
```

任何改变：

```text
STOP current experiment
new stage required
```

---

# 50. Design-Only Deliverables

本 Stage F10 本身只产出：

```text
training plan
frozen transform contract
candidate schema definitions
seed schedule plan
evaluation contract
performance preflight
initial-equivalence preflight
stop gates
final decision matrix
```

不能运行正式 PPO。

---

# 51. Required Design Validation

至少：

```text
C11 transform exact reproduction
C9 transform exact reproduction
public-info audit
initial policy equivalence dry run
optimizer-state transfer dry run
performance benchmark
seed schedule generation
paired assignment schedule generation
evaluation protocol validation
no-update proof
```

---

# 52. No-Update Proof

本阶段：

```text
optimizer updates = 0
checkpoint writer = false
new .pt = none
protected hashes unchanged
```

---

# 53. Rule Integrity Carry-Forward

必须记录：

```text
RULES_INTEGRITY_PASS
Training impact = NONE
Replay compatibility = PASS
```

来源：

```text
reports/33_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md
```

无需重新跑全部 F9 micro-tests，但正式训练 Prompt 必须继承该 gate。

---

# 54. Final Design Decision

本阶段最终只能：

```text
F10_DESIGN_READY
F10_DESIGN_BLOCKED
```

若 READY：

下一 Prompt：

```text
COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION
```

若 BLOCKED：

记录阻断原因，不得训练。

---

# 55. Git

创建：

```text
design/stage-f10-compact-relational-ppo-ablation
```

建议 commit：

```text
1. feat: add compact observation candidate contracts
2. test: validate compact PPO preflight contracts
3. docs: record Stage F10 ablation design
```

禁止：

```text
merge main
tag
force push
```

普通 push 一次。

443 失败：

```text
记录
保留 commits
不无限重试
```

---

# 56. Report

创建：

```text
reports/<max+1>_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_REPORT.md
```

预计：

```text
reports/34_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_REPORT.md
```

必须实际扫描 max+1。

---

# 57. Required Report Structure

至少：

```text
Executive Decision

Rule Integrity Carry-Forward

Protected Models

C11 Contract

C9 Contract

Observation Widths

PCA Basis Freeze

Public Information Audit

Initial Policy Equivalence

Optimizer Transfer

Performance Preflight

Training Budget

Curriculum Freeze

Opponent Registry

Seed Pairing

Seat Pairing

Smoke Protocol

Milestone Protocol

M1–M13 Contract

Practical Thresholds

Representation Gate

Formal Holdout Gate

H1–H13 Contract

Absolute Strength Gate

Promotion Gate

Multi-Candidate Router

Stop Conditions

No-Update Proof

Validation

Next Experiment

Git Handoff
```

---

# Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.10

Mode:
DESIGN ONLY

PPO training:
NO

Optimizer update:
NO

New checkpoint:
NO

Champion:
D0

Formal Observation Baseline:
V2


RULE GATE

RULES_INTEGRITY:
PASS

Training impact:
NONE

Replay compatibility:
PASS


ARMS

A:
V2

B:
C11_GROUPWISE_COMPACT_FULL_RANK

C:
C9_R3_PCA_COMPACT


PARENT

Checkpoint:

SHA:

Parent policy:
PASS / FAIL


OBSERVATION

V2 width:

C11 width:

C9 width:

C11 basis frozen:
YES / NO

C9 basis frozen:
YES / NO


PUBLIC INFO

C11:
PASS / FAIL

C9:
PASS / FAIL


INITIAL EQUIVALENCE

States:

A/B max logit delta:

A/C max logit delta:

Value delta:

Argmax mismatch:

Gate:
PASS / FAIL


OPTIMIZER TRANSFER

Existing moments:
PASS / FAIL

New-column moments:
ZERO / FAIL


PERFORMANCE

V2:

C11 ratio:

C9 ratio:

Gate:
PASS / FAIL


TRAINING PLAN

Budget:

Milestones:

Smoke:

Training order:

Seed pairing:
PASS / FAIL

Seat pairing:
PASS / FAIL


EVALUATION

M1–M13:
READY / FAIL

H1–H13:
READY / FAIL

Bootstrap:
READY / FAIL


REPRESENTATION GATE

Definition:
LOCKED / NOT LOCKED


ABSOLUTE STRENGTH GATE

Definition:
LOCKED / NOT LOCKED


PROMOTION GATE

Definition:
LOCKED / NOT LOCKED


NO-UPDATE PROOF

PASS / FAIL


FINAL DESIGN DECISION

F10_DESIGN_READY
/
F10_DESIGN_BLOCKED


NEXT EXPERIMENT

If READY:
COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION

If BLOCKED:
REPORT BLOCKER ONLY


Prompt:
prompts/31_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_REPORT.md
```

---

# Final Principle

F8.3 已经证明：

```text
C11 / C9 在 frozen diagnostics 中
不是单纯“看起来更整齐”，
而是同时通过 policy / critic / activation / information gates。
```

F9 又证明：

```text
规则实现正确
Training impact = NONE
PPO rule gate = CLEARED
```

所以现在终于可以准备真正的 PPO 因果实验。

但仍然不要直接开跑。

先把：

```text
三臂
parent
初始化
optimizer state
budget
seeds
ecology exposure
M/H gates
promotion rules
```

全部锁死。

只有：

```text
F10_DESIGN_READY
```

之后，下一 Prompt 才允许真正开始 PPO。
