# 32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md

# Stage F.11 — Compact Relational Controlled PPO Ablation Execution
## A = V2 × B = C11 Groupwise Full-Rank × C = C9 R3-PCA
## THIS STAGE AUTHORIZES CONTROLLED PPO TRAINING UNDER THE LOCKED F10 CONTRACT

---

## 0. Mission

执行：

```text
Stage F.11 — COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION
```

这是 F10 `F10_DESIGN_READY` 后唯一允许的正式执行实验。

本阶段第一次正式授权：

```text
PPO training = YES
optimizer update = YES
checkpoint creation = YES
```

但仅限：

```text
Arm A = V2 control
Arm B = C11_GROUPWISE_COMPACT_FULL_RANK
Arm C = C9_R3_PCA_COMPACT
```

并严格受 F10 已锁定 contract 限制。

本阶段绝不授权：

```text
reward redesign
network redesign
curriculum retune
opponent update
PCA refit
new relational variants
budget extension
mid-run experiment redesign
```

---

## 1. Authoritative Inputs

开始前必须读取：

```text
AGENTS.md

prompts/30_STAGE_F9_RULES_INTEGRITY_AUDIT_PROMPT.md
prompts/31_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_PROMPT.md

reports/33_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md
reports/34_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_REPORT.md
```

并确认：

```text
F9:
RULES_INTEGRITY_PASS
TRAINING_IMPACT_NONE
PPO_RULE_GATE = CLEARED

F10:
F10_DESIGN_READY
```

若任一不成立：

```text
STOP
F11_NOT_AUTHORIZED
```

---

## 2. Protected Parent / References

### Official Champion / Parent

```text
D0 @ global step 1,300,000

checkpoint:
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

### Formal V2 Reference

```text
V2 @ global step 1,400,000

SHA-256:
353EA9DA22A49DC4122456579ADF9525E15EF66848A8427193CBCE1DA20B9475
```

### Rejected V3 Reference

```text
V3 @ global step 1,400,000

SHA-256:
A07FE19EA33CFFA025030425BDE82CB808B4A8EF28EC8EB21561DB17761017B6
```

D0/V2/V3 protected artifacts：

```text
READ-ONLY
```

不得覆盖。

---

## 3. Arms

锁定三臂：

```text
Arm A:
formal V2
input width = 447

Arm B:
observation-v3c11-groupwise-fullrank-v1
input width = 462
relational width = 15

Arm C:
observation-v3c9-r3-fullrank-pca-v1
input width = 463
relational width = 16
```

不得增加 Arm D。

---

## 4. Candidate Transform Contract

必须复用：

```text
src/puerto_rico/rl/compact_observation_contract.py
```

C11/C9 PCA：

```text
means = frozen
bases = frozen
online refit = forbidden
adaptive PCA = forbidden
checkpoint-dependent basis = forbidden
```

来源：

```text
6,763 F6/F8.3 frozen public rows
```

---

## 5. Architecture

三臂完全一致：

```text
shared actor-critic
128-128 ReLU
same policy head
same value head
same PPO hyperparameters
same optimizer configuration
```

只允许输入维度不同。

---

## 6. Reward

全部：

```text
terminal_rank
```

禁止：

```text
dense reward
score shaping
shipping reward
trading reward
auxiliary objective
```

---

## 7. Curriculum

从 F10 读取并冻结实际配置。

预期：

```text
scheduler:
deficit_based_sample_weighted

target mix:
Anchor Historical       0.25
Strategic Dual          0.20
Mixed Strategic Expert 0.35
Expert Control          0.10
Conversion Challenge   0.10

floors:
0.20 / 0.15 / 0.30 / 0.05 / 0.05
```

必须以 F10 实际 contract 为准。

禁止训练中修改。

---

## 8. Opponent Registry

复用 F10 frozen registry：

```text
Strategic OLD
Strategic NEW
SLD_v3
QB_v3
HHE_v3
D0
historical A/B/C where protocol requires
Random control
```

registry hash 必须匹配：

```text
86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118
```

不匹配：

```text
STOP
OPPONENT_REGISTRY_DRIFT
```

---

## 9. Git Branch

从 F10 最新安全 commit 创建：

```text
train/stage-f11-compact-relational-controlled-ppo
```

开始前：

```bash
git status
git branch --show-current
git log -15 --oneline --decorate
```

确认：

```text
main untouched
F10 report present
tracked workspace clean
historical untracked prompts preserved
```

禁止：

```text
merge
tag
force push
reset
rebase
删除历史 prompts
```

---

## 10. Process Gate

训练前检查：

```text
python
ppo
torchrun
training worker
```

分类：

```text
ACTIVE_EXPECTED
STALE
CONFLICTING
UNKNOWN
```

若发现疑似冲突：

```text
不要盲杀
先识别 PID / command / owner / working directory
```

存在 conflicting trainer：

```text
STOP
PROCESS_GATE_FAIL
```

---

## 11. Protected Hash Gate

正式训练前重新验证：

```text
D0 SHA
V2 SHA
V3 SHA
```

任一 mismatch：

```text
STOP
PROTECTED_HASH_FAIL
```

---

## 12. Rule Gate Carry-Forward

必须重新确认 F9 report：

```text
RULES_INTEGRITY_PASS
NO_RULE_DEFECT_FOUND
TRAINING_IMPACT_NONE
Replay compatibility PASS
PPO_RULE_GATE CLEARED
```

无需重新执行完整 F9 audit。

但若规则代码自 F9 后发生 tracked modification：

```text
STOP
RULE_GATE_STALE
```

---

## 13. Public-Info Gate

C11/C9 输入必须再次验证：

```text
public only
```

禁止：

```text
secret VP
hidden plantation order
future RNG
future role/action
terminal outcome leakage
```

任一泄漏：

```text
STOP
PUBLIC_INFO_FAIL
```

---

# Part A — Smoke

## 14. Smoke Purpose

正式训练前执行：

```text
4096 env steps / arm
```

Arm 顺序：

```text
A -> B -> C
```

Smoke 不计入正式 +100k。

---

## 15. Smoke Initialization

每个 smoke：

```text
fresh load D0
fresh matching optimizer state
fresh candidate expansion
same smoke seed pairing
```

不得从上一个 smoke 继续。

---

## 16. Smoke Gates

每臂至少检查：

```text
policy loss finite
value loss finite
entropy finite
approx KL finite
clip fraction finite
grad norm finite

illegal action = 0
empty legal mask = 0
NaN = 0
Inf = 0

optimizer update count > 0
env step count exactly expected
sample accounting correct
```

---

## 17. Smoke Recovery Test

至少一个 candidate smoke：

```text
save temporary smoke recovery state
reload
continue a short deterministic segment
```

验证：

```text
model parameters
optimizer
global step
RNG
scheduler/curriculum state
```

一致。

Smoke artifacts：

```text
not formal checkpoints
ignored/local
```

---

## 18. Smoke Decision

只有：

```text
A smoke PASS
B smoke PASS
C smoke PASS
```

才允许正式训练。

否则：

```text
STOP
F11_SMOKE_FAIL
```

---

# Part B — Formal Training

## 19. Formal Restart

Smoke 全部 PASS 后：

```text
discard smoke models
```

正式三臂全部：

```text
reload protected D0 @1.3M
```

不得从 smoke 权重继续。

---

## 20. Training Order

严格：

```text
A V2
then
B C11
then
C C9
```

除非机器中断导致 resume。

不得为了看结果改变顺序。

---

## 21. Budget

每臂：

```text
+100,000 environment steps
```

从：

```text
1,300,000
to
1,400,000
```

不得延长。

---

## 22. Milestones

保存正式 checkpoint：

```text
1,325,000
1,350,000
1,375,000
1,400,000
```

每臂共 4 个 milestone。

---

## 23. Checkpoint Naming

建议：

```text
runs/ppo_baseline/stage_f11_compact_ablation/
├── arm_a_v2/
│   └── checkpoints/
├── arm_b_c11/
│   └── checkpoints/
└── arm_c_c9/
    └── checkpoints/
```

文件必须包含：

```text
arm
schema id
global step
parent SHA
training seed namespace
```

---

## 24. Seed Namespace

使用 F10 已锁定：

```text
F10_TRAIN_PAIRED             130,000,000
F10_MILESTONE_PAIRED         131,000,000
F10_FORMAL_HOLDOUT_PAIRED    132,000,000
F10_RECOVERY                 133,000,000
F10_DETERMINISM              134,000,000
F10_FIXED_PREFIX             135,000,000
F10_BOOTSTRAP                136,000,000
```

seed stride：

```text
1,000,003
```

不得重新分配。

---

## 25. Paired Exposure

三臂必须共享：

```text
same seed index
same curriculum bucket assignment
same opponent assignment
same learner seat schedule
same opponent seat permutation
```

记录 schedule digest。

---

## 26. Seat Schedule

learner seat：

```text
index % 4
```

长期应近似：

```text
25% / 25% / 25% / 25%
```

任何 arm 偏差超过预注册 tolerance：

```text
SAMPLE_ACCOUNTING_FAIL
```

---

## 27. Training Health Logging

至少每固定 interval 记录：

```text
global step
episode count
policy loss
value loss
entropy
approx KL
clip fraction
grad norm
learning rate
explained variance if available
illegal action count
empty mask count
```

---

## 28. Sample Accounting

每臂最终必须输出：

```text
env steps
episodes
PPO updates

curriculum bucket counts
opponent counts
seat counts
role counts
end reason counts
```

A/B/C exposure 做 paired comparison。

---

# Part C — Milestone Evaluation

## 29. Evaluation Timing

每臂到：

```text
1.325M
1.350M
1.375M
1.400M
```

后，对三臂 step-matched checkpoint 执行 M1–M13。

若 A 已训练完而 B/C 尚未到对应 milestone：

```text
可以延后评估
但必须最终 step-matched
```

---

## 30. M1–M13

严格复用 F10 contract：

```text
M1_RRR
M2_SSS
M3_D0_3
M4_ABC

M5_S_OLD_D0_A
M6_S_NEW_D0_A

M7_S_OLD_SLD_QB
M8_S_NEW_SLD_QB
M9_S_OLD_QB_HHE
M10_S_NEW_QB_HHE
M11_S_OLD_SLD_HHE
M12_S_NEW_SLD_HHE

M13_EXPERT_TRIPLE
```

不得改 protocol composition。

---

## 31. Primary Comparisons

必须按顺序解释：

```text
B C11 vs A V2
C C9  vs A V2
B C11 vs C C9
```

不要先使用：

```text
candidate vs D0
```

替代 matched V2 comparison。

---

## 32. Evaluation Metrics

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

## 33. Practical Non-Regression

candidate vs matched V2：

```text
first-place delta >= -0.03
average-rank delta/improvement threshold >= -0.10
score-margin delta >= -1.5
```

实现中明确 rank 正负方向。

---

## 34. Practical Improvement

满足 non-regression 后，至少：

```text
first-place delta >= +0.03
OR
avg-rank improvement >= +0.10
OR
score-margin delta >= +1.5
```

则：

```text
PRACTICAL_IMPROVEMENT
```

---

## 35. Mixed Representation Gate

M7–M12：

```text
>=4 / 6 practical improvements
all remaining cells non-regressive
```

NEW：

```text
M8/M10/M12
>=2 / 3 practical improvements
```

---

## 36. Control Gate

必须全部 non-regressive：

```text
M1
M2
M3
M4
M13
```

---

## 37. Milestone Candidate State

每 candidate × milestone 分类：

```text
ELIGIBLE
PARTIAL
FAIL
```

只有同时：

```text
mixed gate PASS
control gate PASS
health PASS
sample accounting PASS
recovery PASS
determinism PASS
```

才：

```text
ELIGIBLE
```

---

## 38. Candidate Checkpoint Selection

对 C11/C9 各自：

从四个 milestone 中最多选择一个：

```text
best eligible checkpoint
```

禁止：

```text
按单一 cell cherry-pick
选非 milestone step
```

如果没有 eligible：

```text
REPRESENTATION_FAIL(candidate)
```

---

## 39. Representation Outcomes

每候选最终：

```text
REPRESENTATION_PASS
REPRESENTATION_PARTIAL
REPRESENTATION_FAIL
```

只有 PASS 进入 formal holdout。

---

# Part D — Formal Holdout

## 40. Holdout Trigger

如果：

```text
C11 PASS
and/or
C9 PASS
```

才运行 H1–H13。

没有候选 PASS：

```text
SKIP_FORMAL_HOLDOUT
```

---

## 41. H1–H13

与 M1–M13 对应：

```text
H1–H13
```

protocol composition 不变。

---

## 42. Models in Holdout

对每个 eligible candidate：

```text
candidate selected checkpoint
matched V2 checkpoint at same step
fresh D0
```

---

## 43. Holdout Budget

至少：

```text
3,000 games / model
```

每 candidate：

```text
candidate >= 3000
matched V2 >= 3000
fresh D0 >= 3000
```

balanced learner seats：

```text
750 / seat
```

若两个 candidate 都进入 holdout：

尽可能复用：

```text
same matched V2
same D0
same paired seed set
```

避免重复计算，但必须保持统计定义一致。

---

## 44. Bootstrap

使用：

```text
500 seed-clustered bootstrap replicates
```

namespace：

```text
F10_BOOTSTRAP
```

报告：

```text
point estimate
95% CI
```

至少：

```text
first-place delta
average-rank delta
score-margin delta
```

---

## 45. Formal Representation Gate

candidate vs matched V2：

```text
H7–H12 >=4/6 improvements
remaining non-regressive

H8/H10/H12 >=2/3 improvements

controls H1/H2/H4/H13 all non-regressive
```

未通过：

```text
FORMAL_REPRESENTATION_FAIL
```

---

# Part E — Absolute Strength

## 46. Gate Order

只有：

```text
FORMAL_REPRESENTATION_PASS
```

后才正式评价 candidate vs fresh D0。

不得提前以 D0 对局替代 representation evidence。

---

## 47. Absolute Strength Metrics

至少：

```text
first-place
joint-first
average rank
score margin
VP
seat split
```

并给 bootstrap CI。

---

## 48. Absolute Strength Decision

定义：

```text
ABSOLUTE_STRENGTH_PASS
ABSOLUTE_STRENGTH_PARTIAL
ABSOLUTE_STRENGTH_FAIL
```

具体阈值使用项目既有 promotion contract。

若 F10 未锁死某一绝对阈值：

```text
不得现场发明
必须使用最近正式 promotion gate
并在报告明确来源
```

---

# Part F — Promotion Router

## 49. Promotion Eligibility

只有同时：

```text
Representation PASS
Formal holdout PASS
Absolute strength PASS
Training health PASS
Recovery PASS
Determinism PASS
Public-info PASS
Rule gate PASS
```

才：

```text
PROMOTION_ELIGIBLE
```

---

## 50. Multi-Candidate Router

### Only C11 eligible

```text
selected candidate = C11
```

### Only C9 eligible

```text
selected candidate = C9
```

### Both eligible

优先：

```text
1. formal mixed-table strength
2. control retention
3. lower variance / tighter CI
4. simpler stable implementation
```

禁止：

```text
mix C11/C9 weights
ensemble
post-hoc observation hybrid
```

---

## 51. Champion Promotion

即使 candidate `PROMOTION_ELIGIBLE`：

不要自动：

```text
merge main
tag release
delete D0
overwrite champion
```

在报告中给：

```text
PROMOTION_RECOMMENDED
```

正式 champion 切换必须单独明确执行。

---

## 52. If Both Compact Arms Fail

如果：

```text
C11 REPRESENTATION_FAIL
C9 REPRESENTATION_FAIL
```

则：

```text
COMPACT_PPO_TRANSFER_FAIL
```

停止：

```text
no budget extension
no new compact arm
no reward change
no network enlargement
```

下一实验推荐：

```text
optimization / credit assignment diagnosis
```

---

## 53. If Frozen Positive Does Not Transfer

报告必须明确：

```text
F8.3 frozen strong-positive
did not transfer to PPO learning
```

这不是 F8.3 错误，而是：

```text
frozen functional diagnostic ≠ trained policy causal result
```

---

## 54. If One Candidate Improves Early Then Regresses

不要延长训练。

记录：

```text
EARLY_PEAK
```

从 approved milestone 中选择 best eligible。

不得新增：

```text
1.425M
1.450M
```

---

# Part G — Recovery / Determinism

## 55. Resume Protocol

如果训练意外中断：

必须恢复：

```text
model
optimizer
global step
RNG
curriculum scheduler
sample accounting
```

从最新正式 checkpoint 恢复。

禁止：

```text
silent new seed restart
```

---

## 56. Recovery Test

至少每 arm：

```text
one controlled save/reload validation
```

可在 milestone checkpoint 上执行。

---

## 57. Determinism

对 selected checkpoints：

```text
same-process replay
cross-process replay
fixed seed evaluation reproducibility
```

必须 PASS。

---

# Part H — Fixed-Prefix Diagnostics

## 58. Public Fixed Prefix

对每个 candidate 至少：

```text
>=50 fixed public states
```

比较：

```text
D0
step-matched V2
candidate
```

记录：

```text
legal action set
policy probabilities
top action
value
compact coordinates
```

仅诊断。

---

# Part I — Training Artifacts

## 59. Local Runs

建议：

```text
runs/ppo_baseline/stage_f11_compact_ablation/
```

大型：

```text
.pt
battle reports
replays
JSONL
rollout buffers
```

保持 ignored/local。

---

## 60. Reports

最终报告：

```text
reports/<max+1>_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md
```

预计：

```text
reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md
```

必须实际扫描 max+1。

---

## 61. Required Report Structure

至少：

```text
Executive Decision
Rule Gate Carry-Forward
Protected Parent
Arm Definitions
Smoke Results
Training Health
Sample Accounting
Arm A Training
Arm B Training
Arm C Training
Milestone Evaluation
C11 vs V2
C9 vs V2
C11 vs C9
Representation Gate
Candidate Selection
Formal Holdout
Bootstrap Confidence Intervals
Formal Representation Gate
Absolute Strength vs D0
Promotion Eligibility
Fixed-Prefix Diagnostics
Recovery
Determinism
Public Information Audit
Checkpoint Hashes
Final Champion Decision
Next Experiment
Validation
Git Handoff
```

---

# Part J — Git

## 62. Commit Policy

不要提交：

```text
checkpoints
runs
battle reports
large diagnostics
```

只提交：

```text
needed code/tests
prompt archive if required by repo policy
final report
```

建议：

```text
1. feat: add Stage F11 compact PPO execution workflow
2. test: validate Stage F11 paired training and evaluation gates
3. docs: record Stage F11 execution report
```

---

## 63. Push

普通 push：

```text
origin/train/stage-f11-compact-relational-controlled-ppo
```

若 GitHub 443：

```text
尝试一次
记录失败
保留 commits
不要 force push
不要无限重试
```

---

# Part K — Validation

## 64. Required Validation

至少：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
python -m mypy src
```

以及：

```text
rule gate carried forward
checkpoint hashes
Random rollout if production code changed
same-process replay
cross-process replay
public-info audit
sample accounting
seat pairing
seed pairing
recovery
determinism
```

---

## 65. Stop Conditions

立即停止并报告：

```text
protected hash mismatch
rule code changed unexpectedly
PCA basis drift
public info leak
initial policy equivalence failure
smoke failure
performance contract drift
illegal action
empty mask
NaN/Inf
sample exposure mismatch
recovery failure
determinism failure
checkpoint corruption
unapproved experiment change
```

不得自动修复后继续训练，除非只是明确无语义影响的运行故障且符合既有 recovery contract。

---

# Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.11

PPO training:
YES / STOPPED_BEFORE_TRAINING

Optimizer updates:
YES / NO

New checkpoints:
YES / NO

Official pre-stage Champion:
D0

Formal pre-stage Observation Baseline:
V2


RULE GATE

RULES_INTEGRITY:
PASS / FAIL


SMOKE

Arm A V2:
PASS / FAIL

Arm B C11:
PASS / FAIL

Arm C C9:
PASS / FAIL

Recovery smoke:
PASS / FAIL


TRAINING

Arm A:
Start:
End:
Steps:
Health:

Arm B:
Start:
End:
Steps:
Health:

Arm C:
Start:
End:
Steps:
Health:


CHECKPOINTS

A 1.325M:
SHA:
A 1.350M:
SHA:
A 1.375M:
SHA:
A 1.400M:
SHA:

B 1.325M:
SHA:
B 1.350M:
SHA:
B 1.375M:
SHA:
B 1.400M:
SHA:

C 1.325M:
SHA:
C 1.350M:
SHA:
C 1.375M:
SHA:
C 1.400M:
SHA:


SAMPLE ACCOUNTING

A:
PASS / FAIL
B:
PASS / FAIL
C:
PASS / FAIL
Paired exposure:
PASS / FAIL


MILESTONE REPRESENTATION

C11:
1.325M:
...
1.350M:
...
1.375M:
...
1.400M:
...
Selected C11 checkpoint:
...
Outcome:
REPRESENTATION_PASS / PARTIAL / FAIL

C9:
1.325M:
...
1.350M:
...
1.375M:
...
1.400M:
...
Selected C9 checkpoint:
...
Outcome:
REPRESENTATION_PASS / PARTIAL / FAIL


FORMAL HOLDOUT

C11:
RUN / SKIPPED
C9:
RUN / SKIPPED
H1–H13:
...
Bootstrap:
...


FORMAL REPRESENTATION

C11:
PASS / FAIL / SKIPPED
C9:
PASS / FAIL / SKIPPED


ABSOLUTE STRENGTH VS D0

C11:
PASS / PARTIAL / FAIL / SKIPPED
C9:
PASS / PARTIAL / FAIL / SKIPPED


PROMOTION ELIGIBILITY

C11:
ELIGIBLE / NOT ELIGIBLE
C9:
ELIGIBLE / NOT ELIGIBLE


SELECTED CANDIDATE

C11
/
C9
/
NONE


CHAMPION DECISION

KEEP D0
/
PROMOTION_RECOMMENDED: C11
/
PROMOTION_RECOMMENDED: C9


FORMAL OBSERVATION DECISION

KEEP V2
/
C11 CANDIDATE RECOMMENDED
/
C9 CANDIDATE RECOMMENDED


VALIDATION

pytest:
Ruff:
mypy:
compileall:
Rule gate:
Checkpoint hashes:
Public-info:
Sample pairing:
Seat pairing:
Recovery:
Same-process replay:
Cross-process replay:
Determinism:


NEXT EXPERIMENT

If promotion recommended:
PROMOTION_RECERTIFICATION_AND_RELEASE_DECISION

If compact improves but no promotion:
COMPACT_FOLLOWUP_DIAGNOSTIC

If both fail:
OPTIMIZATION_CREDIT_DIAGNOSTIC

If execution blocked:
F11_BLOCKER_RESOLUTION


Prompt:
prompts/32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md
```

---

# Final Principle

F11 是这条 compact observation 研究线第一次真正的训练因果实验。

此前：

```text
F8.3:
C11/C9 = frozen strong-positive

F9:
rules = correct

F10:
experiment design = ready
```

现在要回答：

> **在完全公平、step-matched、paired-seed、paired-seat、paired-ecology 的 PPO 条件下，C11 或 C9 是否真的比 V2 学得更好？**

不要因为 frozen probe 好就预设胜者。

不要因为早期 milestone 好就延长预算。

不要因为某个单独 ecology 好就 cherry-pick。

最终只接受：

```text
matched PPO evidence
+
formal holdout
+
absolute strength
+
health/recovery/determinism/public-info gates
```

产生的结论。

本 Stage 开始前 Champion：

```text
D0
```

Formal Observation Baseline：

```text
V2
```

只有正式 gate 全部通过后，才允许推荐改变。
