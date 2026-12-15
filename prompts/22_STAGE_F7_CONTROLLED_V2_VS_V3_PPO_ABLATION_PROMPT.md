# 22_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_PROMPT.md

# Stage F.7 — Controlled Observation V2 vs V3 PPO Ablation
## Same D0 Parent × Same Reward × Same Network × Same Seeds × Same Curriculum
## Only Observation Representation May Differ

---

# 0. Mission

执行：

```text
Stage F.7 — Controlled Observation V2 vs V3 PPO Ablation
```

这是一个严格双臂受控实验：

```text
Arm A = V2 CONTROL
Arm B = V3 CANDIDATE
```

必须保持完全相同：

```text
starting checkpoint
reward
network architecture
optimizer
PPO hyperparameters
training seeds
opponent pools
curriculum schedule
learner-seat schedule
training steps
milestone seeds
formal holdout seeds
evaluation protocols
```

唯一核心变量：

```text
Observation Representation
```

Arm A：

```text
formal Observation v2
447 dims
```

Arm B：

```text
Observation v2 + R2 + R3 + R4
464 dims
```

Stage F.6 已确认：

```text
R2 Next-Round Control = ADMITTED
R3 Role Beneficiary   = STRONG
R4 Public Threat      = STRONG
```

F6 中：

```text
R1 / R5 / R6 / R7 / R8 = WEAK
```

所以首次 V3 PPO ablation 禁止把全部 46 个 prototype features 一起加入。

---

# 1. Experimental Question

Stage F.7 只回答：

> 在其他训练条件全部一致的情况下，仅加入 F6 已通过 frozen-probe 的 R2/R3/R4 17 个 relational dimensions，是否能让 PPO 在 mixed-table ecology 中学得更好，同时不破坏 D0 已有能力？

本阶段不回答：

```text
更大网络是否更好
reward shaping 是否更好
curriculum 是否还要调
R1/R5/R6/R7/R8 是否有用
relational architecture 是否更好
```

这些变量全部冻结。

---

# 2. Authoritative Inputs

开始前读取：

```text
AGENTS.md

reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md
reports/23_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_REPORT.md
reports/24_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_REPORT.md

prompts/20_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_PROMPT.md
prompts/21_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_AND_FROZEN_PROBE_PROMPT.md
```

并读取真实实现：

```text
Observation v2 encoder
F6 relational prototype builder
F6 feature registry
F6 public-info manifest
current PPO trainer
sample-weighted scheduler
frozen opponent registries
```

---

# 3. Git

从 Stage F.6 最新安全 commit 创建：

```text
training/stage-f7-controlled-v2-v3-ppo-ablation
```

开始前：

```bash
git status
git branch --show-current
git log -10 --oneline --decorate
```

确认：

```text
main untouched
tracked workspace clean
无 PPO process
用户原有 untracked prompts/07–22 保留
```

禁止：

```text
修改 main
merge
tag
force push
history rewrite
提交 runs/
提交 checkpoints
提交 battle reports
删除用户未跟踪 Prompt
```

如果 F6 远端 push 仍因 GitHub 443 失败：

```text
以本地 F6 commits 为真实基线继续
```

不要 force push。

---

# 4. Official Parent

两 arm 都必须从：

```text
D0
step = 1,300,000
```

checkpoint：

```text
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt
```

SHA-256：

```text
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

训练前验证：

```text
same checkpoint bytes
same model state
same optimizer state
same global step
same reset protocol
```

任一失败：

```text
STOP
```

---

# 5. Arm Definitions

## Arm A — V2 CONTROL

```text
Observation = formal v2
Input dims = 447
```

禁止加入任何 relational feature。

## Arm B — V3 CANDIDATE

```text
Observation = V2 + R2 + R3 + R4
Input dims = 464
Added dims = 17
```

正式 candidate version：

```text
observation-v3-candidate-r2r3r4-v1
```

不要提前宣布整个项目正式升级为 observation schema 3。

---

# 6. No Other V3 Groups

本阶段禁止加入：

```text
R1 Relative Advantage
R5 Production Timing
R6 Goods Exit Safety
R7 Endgame Relational
R8 Economic Conversion
```

即使实现方便，也不能临时加入。

---

# 7. Public-Info Safety

V3 candidate 只能使用 F6 已审计公开信息。

禁止：

```text
opponent secret VP
hidden plantation deck order
future RNG
future policy action
future role controller
terminal outcome
final score
rank_by_player
```

继续保持 F6 的 sentinel / forbidden-field checks。

---

# 8. Seat Rotation / Canonicalization

正式 PPO 前重跑：

```text
>=128 replay states
all 4 viewer perspectives
```

检查：

```text
R2
R3
R4
```

全部 canonical / seat-rotation safe。

必须 PASS。

---

# 9. Performance Gate Before PPO

F6 prototype benchmark：

```text
V2 encoding ≈ 46.1 µs/decision
Relational prototype ≈ 2.285 ms/decision
≈49.6× V2 encoding cost
```

这个速度不允许直接进入长 PPO。

因此正式训练前必须：

```text
优化 R2/R3/R4 builder
```

允许：

```text
caching
vectorization
reuse v2 intermediate summaries
precomputed public summaries
avoid repeated catalog scans
avoid repeated aggregation
```

禁止：

```text
改变 feature semantics
删除 R2/R3/R4
使用 hidden info
使用 future info
改变 rules
```

---

# 10. Performance Acceptance

优先目标：

```text
V3 incremental relational overhead <=15% of total V2 observation encoding cost
```

若架构上暂时难达，允许次级标准：

```text
V3 total observation encoding <=2× V2 total observation encoding
```

如果优化后仍：

```text
>2× V2
```

则：

```text
STOP BEFORE PPO
Decision = PERF_BLOCKED
```

绝对禁止带 49.6× prototype overhead 开始正式 PPO。

---

# 11. Semantic Equivalence After Optimization

优化前后 R2/R3/R4：

```text
bitwise equal
或
在预注册浮点 tolerance 内一致
```

至少检查：

```text
>=1,000 representative replay states
```

最好：

```text
all 6,763 F5 states
```

必须 PASS。

---

# 12. Reward

两 arm：

```text
reward = terminal_rank
```

禁止：

```text
reward shaping
production reward
trade reward
shipping reward
threat reward
auxiliary PPO loss
imitation loss
```

---

# 13. Network

两 arm：

```text
128-128 ReLU
```

唯一区别：

```text
input width = 447 vs 464
```

hidden layers、activation、heads 必须完全一致。

---

# 14. V3 Input-Layer Initialization

V3 多 17 个输入权重。

推荐：

```text
复制 D0 前 447 dims 输入层权重
新增 17 dims 权重全部初始化为 0
```

这样：

```text
V3 initial policy == D0 initial policy
```

价值网络若共享输入层，同样处理。

不得用特殊随机初始化让 V3 起点发生行为漂移。

---

# 15. Initial-Policy Equivalence Gate

正式训练前：

```text
>=1,000 public states
```

比较 Arm A vs Arm B：

```text
policy logits
value prediction
legal-mask probabilities
deterministic argmax action
```

要求：

```text
logit difference <= numerical tolerance
value difference <= numerical tolerance
argmax action identical
```

失败：

```text
STOP
```

否则实验会混入初始化效应。

---

# 16. Optimizer Fairness

两 arm 必须完全一致：

```text
optimizer
learning rate
betas
epsilon
weight decay
PPO clip
entropy coeff
value coeff
rollout size
minibatch size
epochs
gradient clipping
scheduler
```

V3 新输入权重的 optimizer state 按新参数标准初始化；其他复制参数的 optimizer state 与 D0 一致。

---

# 17. Curriculum

Stage F.6 决策：

```text
STOP CURRICULUM TUNING FOR NOW
```

所以 F7 不设计新 curriculum。

推荐固定使用 Stage F.4 五桶：

```text
ANCHOR_HISTORICAL         25%
STRATEGIC_DUAL            20%
MIXED_STRATEGIC_EXPERT    35%
EXPERT_CONTROL            10%
CONVERSION_CHALLENGE      10%
```

floors：

```text
20 / 15 / 30 / 5 / 5
```

如果实际工程需要使用另一份最近已验证 deterministic config：

```text
允许
```

但必须说明原因，并确保 V2/V3 完全相同。

---

# 18. Frozen Opponents

两 arm 使用同一 frozen registry：

```text
Strategic OLD
Strategic NEW
SLD_v3
QB_v3
HHE_v3
D0
A
B
C
RandomBot where required
```

训练过程中禁止调整 opponent heuristic。

---

# 19. Paired Training Assignment

两 arm assignment 尽可能一一配对：

```text
same learner seat
same opponent composition
same curriculum slot
same paired seed index
```

policy 动作不同后轨迹自然分叉是允许的。

但 assignment schedule 必须相同。

---

# 20. Seed Isolation

新建 disjoint namespaces：

```text
F7_TRAIN_V2
F7_TRAIN_V3
F7_MILESTONE
F7_FORMAL_HOLDOUT
F7_RECOVERY
F7_DETERMINISM
F7_BATTLE_REPORT
```

不得和历史 evaluation seed ranges 重叠。

---

# 21. Training Budget

每 arm：

```text
+100,000 env steps
```

即：

```text
1.300M → 1.400M
```

两 arm 必须相同。

禁止：

```text
V3 多跑
V2 少跑
按中途结果改变预算
```

---

# 22. Milestones

两 arm：

```text
1.325M
1.350M
1.375M
1.400M
```

每个都保存 checkpoint。

建议命名：

```text
V2_step_001325000.pt
V3_step_001325000.pt
...
```

---

# 23. Smoke

每 arm 正式训练前：

```text
4,096 env-step smoke
```

检查：

```text
loss finite
entropy finite
value loss finite
grad norm finite
optimizer update
legal masks
checkpoint save/load
sample accounting
```

V2/V3 smoke 使用 paired assignment schedule。

---

# 24. Recovery

两 arm 都做：

```text
save
reload
continue
```

验证：

```text
model
optimizer
global step
scheduler
sample counters
seed cursor
seat cursor
composition cursor
RNG states
```

必须 PASS。

---

# 25. Runtime Stop Conditions

立即 STOP：

```text
NaN
Inf
illegal action
empty mask
checkpoint corruption
resume mismatch
sample-floor unrecoverable
opponent hash drift
hidden-info violation
V3 feature NaN/Inf
V3 feature out of [-1,1]
semantic mismatch
duplicate PPO process
disk write failure
```

---

# 26. Paired Milestone Evaluation

每 milestone 同时评估：

```text
V2
V3
fresh D0
```

使用：

```text
same evaluation seeds
same seats
same opponents
```

输出：

```text
V2 vs D0
V3 vs D0
V3 vs V2
```

---

# 27. Milestone Protocols

至少：

```text
M1  RRR
M2  SSS
M3  D0³
M4  ABC

M5  S_OLD + D0 + A
M6  S_NEW + D0 + A

M7  S_OLD + SLD + QB
M8  S_NEW + SLD + QB

M9  S_OLD + QB + HHE
M10 S_NEW + QB + HHE

M11 S_OLD + SLD + HHE
M12 S_NEW + SLD + HHE

M13 Expert triple
```

---

# 28. Core Metrics

至少：

```text
first-place
joint-first
average competition rank
average VP
score margin
seat stability
average rounds
end-condition distribution
```

---

# 29. Conversion Diagnostics

继续记录：

```text
goods produced
goods sold
goods shipped
trading income
shipping VP
terminal goods
terminal money
```

只做 diagnostic，不进入 reward。

---

# 30. V3 Feature Usage Diagnostics

V3 训练期间记录：

```text
R2/R3/R4 feature distributions
new-input weight norms
new-input gradient norms
```

目的：

```text
确认 PPO 是否真的使用新 features
```

状态：

```text
ACTIVE
UNUSED
DEGENERATE
MIXED
```

这不是 promotion hard gate，但必须报告。

---

# 31. Training Fairness Audit

每 milestone 输出：

```text
env samples
episodes
PPO updates
optimizer steps
bucket shares
learner-seat counts
opponent-composition counts
```

V2/V3 必须在预注册 tolerance 内匹配。

---

# 32. Main Representation Question

Stage F.7 的首要判断：

> V3 是否稳定优于 step-matched V2 control？

不是先问：

```text
V3 是否直接取代 D0
```

---

# 33. V3 vs V2 Non-Regression

每 protocol：

```text
first-place delta >= -0.03
avg-rank improvement >= -0.10
score-margin delta >= -1.5 VP
```

才算：

```text
NON-REGRESSION
```

---

# 34. V3 vs V2 Practical Improvement

在 Non-Regression 基础上，至少：

```text
first-place delta >= +0.03
OR
avg-rank improvement >= +0.10
OR
score-margin delta >= +1.5 VP
```

则：

```text
PRACTICAL IMPROVEMENT
```

---

# 35. Representation Core Gate

重点：

```text
M7–M12 mixed Strategic + Expert
```

要求：

```text
>=4/6 Practical Improvement
remaining >= Non-Regression
```

且 Strategic NEW cells：

```text
M8/M10/M12 >=2/3 Practical Improvement
```

---

# 36. Control Ecology Gate

以下 V3 vs V2 全部至少 Non-Regression：

```text
M1 RRR
M2 SSS
M3 D0³
M4 ABC
M13 Expert triple
```

---

# 37. V2 Sanity Gate

Arm A V2 control 必须：

```text
health正常
scheduler正常
训练轨迹合理
```

若 V2 control 本身出现基础设施异常或严重不可解释偏离：

```text
整个 ablation = INVALID
```

不能用一个坏掉的 control 证明 V3 成功。

---

# 38. V3 Candidate Selection

V3 milestones：

```text
1.325
1.350
1.375
1.400
```

Layer 1：

```text
health
determinism
recovery
sample compliance
initial equivalence
public-info safety
RRR/SSS/ABC retention
```

Layer 2：

```text
V3-vs-V2 mixed representation score
D0³
Expert control
```

latest：

```text
no bonus
no penalty
```

---

# 39. Step-Matched V2

如果 V3_best 在：

```text
1.350M
```

必须拿：

```text
V2 1.350M
```

做正式 representation comparison。

不得拿 V2 latest。

---

# 40. Candidate Materialization

如果有合格 V3：

```text
StageF7_V3_best.pt
```

同时记录：

```text
StageF7_V2_matched.pt
```

如果无合格 V3：

```text
NO_V3_CANDIDATE
```

Formal holdout 跳过。

---

# 41. Formal Holdout

存在 V3 candidate 时，三方：

```text
V3 candidate
step-matched V2
fresh D0
```

同 seeds / seats / opponents。

---

# 42. Formal H1–H13

```text
H1  RRR
H2  SSS
H3  D0³
H4  ABC

H5  S_OLD + D0 + A
H6  S_NEW + D0 + A

H7  S_OLD + SLD + QB
H8  S_NEW + SLD + QB

H9  S_OLD + QB + HHE
H10 S_NEW + QB + HHE

H11 S_OLD + SLD + HHE
H12 S_NEW + SLD + HHE

H13 Expert triple
```

---

# 43. Formal Holdout Size

至少：

```text
V2 >= 3,000 games
V3 >= 3,000 games
fresh D0 >= 3,000 games
```

总：

```text
>=9,000 games
```

seats balanced。

---

# 44. Bootstrap

核心：

```text
first
avg rank
score margin
```

至少：

```text
500 seed-clustered bootstrap replicates
95% CI
```

---

# 45. Formal Representation Gate

V3 vs matched V2：

```text
H7–H12:
>=4/6 Practical Improvement
remaining Non-Regression
NEW cells >=2/3 Practical Improvement
```

同时：

```text
H1/H2/H4/H13 全部 Non-Regression
```

失败：

```text
OBSERVATION V3 PPO ADVANTAGE NOT ESTABLISHED
```

---

# 46. Absolute Strength Gate

只有 Representation Gate PASS 后再看：

```text
V3 vs fresh D0
```

要求：

```text
RRR retention PASS
SSS retention PASS
ABC retention PASS
D0³ practical improvement
mixed-table strong improvement
Expert triple non-regression
```

具体 practical thresholds沿用前述 first/rank/margin标准。

---

# 47. Promotion Rule

只有：

```text
Representation Gate PASS
AND
Absolute Strength Gate PASS
AND
health/determinism/recovery/public-info PASS
```

才：

```text
PROMOTE V3
```

否则：

```text
DO NOT PROMOTE
D0 remains champion
```

---

# 48. Distinguish Representation Success From Promotion

如果：

```text
V3 > matched V2
但
V3 未超过 fresh D0 promotion gate
```

必须写：

```text
Observation V3 representation = SUPPORTED
Model promotion = NO
```

不要把两者混为一谈。

---

# 49. Outcome Categories

## A

```text
V3 > V2
V3 > D0
Promotion gates PASS
```

结论：

```text
V3 supported
PROMOTE
```

## B

```text
V3 > V2
但 V3 未过 D0 gates
```

结论：

```text
V3 representation supported
DO NOT PROMOTE
```

## C

```text
V3 ≈ V2
```

结论：

```text
Frozen probe gains did not transfer clearly to PPO
V3 practical value NOT ESTABLISHED
```

## D

```text
V3 < V2
```

结论：

```text
V3 candidate REJECTED / redesign needed
```

---

# 50. No Architecture / Reward Changes

F7 内禁止：

```text
larger MLP
relational architecture
dense reward
auxiliary objective
new curriculum
```

如果需要，留到下一独立实验。

---

# 51. Battle Reports

全部：

```text
LOCAL ONLY
GIT IGNORED
```

建议：

```text
runs/game_reports/stage_f7/
```

至少覆盖：

```text
V2/V3/D0 vs S_NEW+QB+HHE
V2/V3/D0 vs S_NEW+SLD+HHE
V2/V3/D0 in D0³
V2/V3/D0 in SSS
V2/V3/D0 in Expert triple
```

V3 battle report 可额外记录：

```text
R2
R3 per-role gaps
R4 public threat
selected probability
top-k
```

只能使用 public state。

---

# 52. Fixed-Prefix Comparison

复用 F5/F6 states：

```text
>=50 states
```

比较：

```text
step-matched V2
step-matched V3
D0
```

记录：

```text
action
probability
R2/R3/R4 values
```

---

# 53. Run Directory

建议：

```text
runs/ppo_baseline/stage_f7_v2_v3_ablation/
├── v2/
├── v3/
├── paired_eval/
├── formal_holdout/
├── fixed_prefix/
├── determinism/
└── manifest.json
```

全部 Git ignored。

---

# 54. Required Tests

至少：

```text
D0 SHA
same parent V2/V3

V2 encoder unchanged
V3 = V2 + R2/R3/R4 only
dims 447 vs 464

zero-init new weights
initial-policy equivalence
value equivalence

public-info audit
hidden-info rejection
seat rotation
feature bounds
feature determinism
optimized-vs-prototype equivalence

performance gate

paired assignment
paired seats
paired compositions
paired seeds

same PPO config
same reward
same hidden architecture
same optimizer

smoke V2/V3
recovery V2/V3

M1–M13
representation gates
matched-step selection

formal H1–H13
bootstrap

cross-process replay
battle replay
Git ignore
```

---

# 55. Full Validation

最终：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

targeted mypy PASS。

继续：

```text
1000 RandomBot rollout
cross-process replay
V2/V3 initial equivalence
V3 feature replay
seat-rotation audit
battle replay
env benchmark
```

---

# 56. Final Report

默认：

```text
reports/25_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_REPORT.md
```

创建前检查：

```text
reports max + 1
```

不得覆盖旧报告。

---

# 57. Required Report Structure

至少：

```text
Executive Decision
Experimental Isolation Audit
D0 Parent Identity
V2/V3 Encoder Definitions
R2/R3/R4 Registry
Performance Optimization
Initial-Policy Equivalence
Training Fairness
Curriculum/Sample Accounting
V2 Milestones
V3 Milestones
V3 vs V2
V2 vs D0
V3 vs D0
Conversion Diagnostics
R2/R3/R4 Usage
Fixed-Prefix Comparison
Formal H1–H13
Representation Gate
Absolute Strength Gate
Promotion Decision
Outcome A/B/C/D
Validation
Git Handoff
```

---

# 58. Git Commit Strategy

建议：

```text
1. feat: add optimized R2 R3 R4 observation candidate
2. feat: add controlled V2 V3 PPO ablation runner
3. test: validate Stage F7 paired training and observation isolation
4. docs: record Stage F7 controlled ablation report
```

普通 push：

```text
origin/training/stage-f7-controlled-v2-v3-ppo-ablation
```

如果 GitHub 443 仍失败：

```text
保留本地 commits
报告 push failure
不要 force push
不要无限重试
```

---

# 59. Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.7

Experiment:
CONTROLLED V2 vs V3 PPO ABLATION

Official parent:
D0 @ 1,300,000

Parent SHA:

PPO TRAINING
V2:
YES / NO
V3:
YES / NO

Budget per arm:
Final step V2:
Final step V3:

OBSERVATION
V2 dims: 447
V3 dims: 464
V3 groups: R2 + R3 + R4
Other groups included: NO

INITIAL EQUIVALENCE
Logits: PASS / FAIL
Value: PASS / FAIL
Deterministic actions: PASS / FAIL

PERFORMANCE
Prototype relational cost:
Optimized relational cost:
V2 observation cost:
V3 observation cost:
Relative overhead:
Performance gate: PASS / FAIL

TRAINING FAIRNESS
Same reward:
Same network:
Same optimizer:
Same PPO hyperparameters:
Same assignment schedule:
Same seat exposure:
Same curriculum:
Same env-step budget:

MILESTONES
1.325M:
V2 ...
V3 ...
V3-V2 ...

1.350M:
...

1.375M:
...

1.400M:
...

MIXED-TABLE REPRESENTATION GATE
M7:
M8:
M9:
M10:
M11:
M12:

Practical improvements:
x/6

NEW cells:
x/3

Representation Gate:
PASS / FAIL

CONTROL ECOLOGY
RRR:
SSS:
D0³:
ABC:
Expert triple:

Control Gate:
PASS / FAIL

V3 FEATURE USAGE
R2:
R3:
R4:
Feature usage:
ACTIVE / UNUSED / DEGENERATE / MIXED

V3 BEST
Candidate step:
V3 path:
V3 SHA:
Matched V2 step:
Matched V2 path:
Matched V2 SHA:

FORMAL HOLDOUT
H1:
...
H13:

V3 vs V2:
...

V3 vs D0:
...

REPRESENTATION DECISION
SUPPORTED / NOT ESTABLISHED / REJECTED

MODEL PROMOTION
PROMOTE / DO NOT PROMOTE

OUTCOME
A / B / C / D

Official Champion after Stage F.7:

REWARD
terminal_rank unchanged:
YES

NETWORK
128-128 unchanged:
YES

CURRICULUM
unchanged between arms:
YES

VALIDATION
pytest:
Ruff:
mypy:
compileall:
Random rollout:
Replay:
Initial equivalence:
Feature replay:
Seat rotation:
Battle replay:
Benchmark:

Prompt:
prompts/22_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_REPORT.md

NEXT RECOMMENDATION:
```

---

# 60. Final Principle

F6 只证明：

```text
R2/R3/R4 让部分关系更容易从 frozen data 中被读出。
```

F7 要回答：

> 这些 relational features 能不能真正让 PPO 学得更好？

因此必须保持：

```text
V2 CONTROL
vs
V3 CANDIDATE
```

为真正单变量实验。

不能出现：

```text
V3 + 新 reward
V3 + 新 curriculum
V3 + 更大网络
V3 + 更多 steps
V3 + 不同 evaluation protocol
```

只有：

```text
V3 > matched V2
```

才能说明 frozen-probe representation advantage 成功转移到 PPO。

只有进一步：

```text
V3 > fresh D0
并通过 promotion gates
```

才允许替换 champion。

否则：

```text
D0 remains champion
```
