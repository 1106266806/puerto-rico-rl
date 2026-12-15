# 25_STAGE_F7_FINAL_CONTINUATION_V2_VS_V3_PPO_TRAINING_PROMPT.md

# Stage F.7 Final Continuation — Controlled V2 vs V3 PPO Training
## Lightweight Recheck × Paired Smoke × +100k Per Arm × M1–M13 × H1–H13 If Eligible

---

# 0. Mission

继续完成已经设计、预检、优化，但尚未真正进入 PPO 的：

```text
Stage F.7 — Controlled Observation V2 vs V3 PPO Ablation
```

Stage F.7.1 已正式得到：

```text
F7_PERFORMANCE_READY
```

稳定性能结果：

```text
B1 500 states   = 1.434416x
B2 2,000 states = 1.443788x
B3 6,763 states = 1.435873x
Aggregate median = 1.436250x
```

并且：

```text
6,763-state semantic equivalence = PASS, bitwise
initial-policy equivalence 1,000 states = PASS, exact
public-info audit = PASS
seat rotation = PASS
V2 slowdown guard = PASS
```

因此本 Prompt 正式授权：

```text
V2 smoke
V3 smoke
V2 +100,000 env steps
V3 +100,000 env steps
M1–M13
candidate selection
H1–H13 if eligible
promotion decision
```

---

# 1. Authoritative Inputs

开始前读取：

```text
AGENTS.md
prompts/22_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_PROMPT.md
prompts/23_STAGE_F7_CONTINUATION_AFTER_PROCESS_GATE_PROMPT.md
prompts/24_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_PROMPT.md
reports/25_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_REPORT.md
reports/26_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_COMPLETION_REPORT.md
reports/27_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_REPORT.md
```

协议优先级：

```text
Prompt 22 = 主实验设计
Prompt 23 = continuation 安全逻辑
Prompt 24 = 性能稳定门禁
Prompt 25 = 最终训练执行授权
```

---

# 2. Git

从当前 F7.1 优化分支最新安全 commit 创建：

```text
training/stage-f7-final-v2-v3-ppo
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
F7.1 optimization commit present
Report 27 present
historical untracked prompts preserved
```

禁止：

```text
merge
tag
force push
reset/rebase history
删除历史 prompts
提交 runs/
提交 checkpoints
提交 battle reports
```

---

# 3. Official Parent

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

失败即 STOP。

---

# 4. Arm Definitions

## Arm A — V2 CONTROL

```text
Observation = formal Observation v2
Input dims = 447
```

## Arm B — V3 CANDIDATE

```text
Observation = V2 + R2 + R3 + R4
Input dims = 464
```

新增：

```text
R2 Next-Round Control = 4 dims
R3 Role Beneficiary   = 7 dims
R4 Public Threat      = 6 dims
Total added           = 17 dims
```

禁止加入：

```text
R1 / R5 / R6 / R7 / R8
```

---

# 5. Experimental Isolation

两 arm 必须相同：

```text
D0 parent
terminal_rank reward
128-128 ReLU hidden architecture
Adam optimizer
PPO hyperparameters
curriculum
opponent registry
seat schedule
seed mapping
training budget
milestones
evaluation seeds
formal holdout protocols
```

唯一核心变量：

```text
Observation representation
```

---

# 6. V3 Initialization

V3：

```text
first 447 input columns = D0 copied weights
new 17 input columns = zero initialized
```

optimizer：

```text
existing Adam state transferred
new-column Adam state zero initialized
```

要求初始：

```text
policy logits equivalent
value equivalent
masked probabilities equivalent
argmax equivalent
```

---

# 7. Process Gate

开始任何 PPO 前扫描 Python processes。

确认没有：

```text
另一个 train_stage_f7.py
另一个 PPO trainer
另一个本项目长训练 process
```

发现重复训练器：

```text
STOP
```

不要盲目结束未知进程。

---

# 8. Lightweight Performance Recheck

不要重复完整 F7.1 benchmark。

只做：

```text
500 deterministic states
batch size = 4
same-process paired timing
warmup >= 200
repetitions >= 3
```

要求：

```text
median V3/V2 <= 1.80x
```

因为 F7.1 stable aggregate 已是：

```text
1.436x
```

如果突然 >1.80x：

```text
STOP BEFORE PPO
```

禁止反复测量直到“刷过”。

---

# 9. Lightweight Semantic Recheck

至少：

```text
500 deterministic frozen states
```

验证：

```text
R2/R3/R4 exact
full V3 exact
public digest
seat rotation sample
initial-policy equivalence
```

必须 PASS。

---

# 10. Smoke Training

正式长训练前：

```text
V2 smoke = 4,096 env steps
V3 smoke = 4,096 env steps
```

使用 paired assignment schedule。

检查：

```text
finite policy loss
finite value loss
finite entropy
finite grad norm
optimizer update
legal masks
checkpoint save/load
scheduler accounting
sample floors
resume state
```

Smoke checkpoint 仅 diagnostic，正式 run 必须重新从 D0 开始。

---

# 11. Training Order

推荐 serial：

```text
V2 full run
→ verify
→ V3 full run
```

或预注册相反顺序。

开始前将顺序写入 manifest，训练过程中不得改。

---

# 12. Formal PPO Budget

每 arm：

```text
+100,000 env steps
```

即：

```text
1.300M → 1.400M
```

禁止：

```text
V3 多跑
V2 少跑
根据 milestone 成绩改变预算
```

---

# 13. Curriculum

固定使用：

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

不得再调 curriculum。

---

# 14. Frozen Opponents

必须冻结：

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
Random where required
```

训练中禁止修改 bot logic。

---

# 15. Paired Assignment Contract

Arm A / B：

```text
same curriculum slot
same learner seat
same opponent composition
paired seed index
same assignment sequence
```

policy 动作不同后 trajectory 自然分叉允许。

---

# 16. Seed Namespaces

继续使用 disjoint F7 namespaces：

```text
F7_TRAIN_V2
F7_TRAIN_V3
F7_MILESTONE
F7_FORMAL_HOLDOUT
F7_RECOVERY
F7_DETERMINISM
F7_BATTLE_REPORT
```

不得与历史 eval seed 重叠。

---

# 17. Milestones

两 arm 都保存：

```text
1.325M
1.350M
1.375M
1.400M
```

建议命名：

```text
V2_step_001325000.pt
V3_step_001325000.pt
...
```

---

# 18. Runtime Health

持续记录：

```text
policy loss
value loss
entropy
KL if available
clip fraction
grad norm
explained variance if available
updates
env samples
episodes
```

立即 STOP：

```text
NaN
Inf
illegal action
empty legal mask
checkpoint corruption
resume mismatch
sample-floor unrecoverable
hidden-info violation
opponent hash drift
duplicate trainer
disk write failure
```

---

# 19. Recovery Test

每 arm 至少一次：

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
opponent assignment cursor
RNG
```

必须 PASS。

---

# 20. Training Fairness Audit

每 milestone 输出：

```text
env samples
episodes
updates
optimizer steps
bucket shares
learner-seat counts
opponent-composition counts
```

V2/V3 必须满足：

```text
same env-step budget
same assignment contract
sample shares within tolerance
balanced seat exposure
```

---

# 21. Milestone Evaluation

每 milestone 同时评估：

```text
V2 checkpoint
V3 checkpoint
fresh D0
```

使用：

```text
same eval seeds
same seats
same opponents
```

输出：

```text
V2 vs D0
V3 vs D0
V3 vs step-matched V2
```

---

# 22. M1–M13

执行：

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

# 23. Core Metrics

至少：

```text
first-place rate
joint-first rate
average competition rank
average VP
score margin
seat stability
average rounds
end-condition distribution
```

---

# 24. Conversion Diagnostics

继续记录：

```text
goods produced
goods sold
goods shipped
trading income
shipping VP
terminal unused goods
terminal unused money
```

diagnostic only，不进入 reward。

---

# 25. V3 Feature Usage

记录：

```text
R2 feature variance
R3 feature variance
R4 feature variance
new-column weight norms
new-column gradient norms
```

分类：

```text
ACTIVE
UNUSED
DEGENERATE
MIXED
```

---

# 26. V3 vs V2 Non-Regression

每 protocol：

```text
first-place delta >= -0.03
avg-rank improvement >= -0.10
score-margin delta >= -1.5 VP
```

---

# 27. V3 vs V2 Practical Improvement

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

# 28. Representation Core Gate

M7–M12 要求：

```text
>=4/6 Practical Improvement
remaining >= Non-Regression
```

Strategic NEW：

```text
M8/M10/M12 >=2/3 Practical Improvement
```

---

# 29. Control Ecology Gate

V3 vs V2 在：

```text
M1 RRR
M2 SSS
M3 D0³
M4 ABC
M13 Expert triple
```

全部至少 Non-Regression。

---

# 30. V2 Sanity Gate

如果 V2 control 本身出现：

```text
health failure
scheduler failure
sample-accounting failure
明显基础设施 collapse
```

则：

```text
ABLATION INVALID
```

不能用异常 control 证明 V3。

---

# 31. Candidate Selection

V3 milestones：

```text
1.325M
1.350M
1.375M
1.400M
```

Layer 1：

```text
health
recovery
determinism
sample compliance
public-info
RRR retention
SSS retention
ABC retention
```

Layer 2：

```text
V3-vs-V2 mixed-table representation score
D0³
Expert control
```

latest 无优先权。

---

# 32. Step-Matched V2

如果 V3_best 位于 1.375M：

```text
正式 comparison 必须使用 V2 1.375M
```

不能拿 V2 1.400M。

---

# 33. Candidate Materialization

存在合格 candidate：

```text
StageF7_V3_best.pt
StageF7_V2_matched.pt
```

不存在：

```text
NO_V3_CANDIDATE
```

无 candidate 时跳过 H1–H13。

---

# 34. Formal Holdout

存在 V3 candidate 时，三方：

```text
V3 candidate
matched V2 control
fresh D0
```

使用 same seeds / seats / opponents。

---

# 35. H1–H13

执行：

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

# 36. Formal Holdout Size

至少：

```text
V2 >= 3,000 games
V3 >= 3,000 games
fresh D0 >= 3,000 games
```

总：

```text
>= 9,000 games
```

balanced seats。

---

# 37. Bootstrap

对：

```text
first-place
average rank
score margin
```

至少：

```text
500 seed-clustered bootstrap replicates
95% CI
```

---

# 38. Formal Representation Gate

V3 vs matched V2：

```text
H7–H12:
>=4/6 Practical Improvement
remaining Non-Regression
NEW cells >=2/3 Practical Improvement
```

同时：

```text
H1/H2/H4/H13 all Non-Regression
```

若失败：

```text
OBSERVATION V3 PPO ADVANTAGE NOT ESTABLISHED
```

---

# 39. Absolute Strength Gate

只有 Representation Gate PASS 后，再比较：

```text
V3 vs fresh D0
```

要求：

```text
RRR retention PASS
SSS retention PASS
ABC retention PASS
D0³ practical improvement
mixed-table strong net improvement
Expert triple non-regression
```

---

# 40. Promotion

只有：

```text
Representation Gate PASS
AND
Absolute Strength Gate PASS
AND
health/recovery/determinism/public-info PASS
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

# 41. Distinguish Representation From Promotion

如果：

```text
V3 > matched V2
但 V3 未过 fresh D0 promotion gates
```

必须写：

```text
Observation V3 representation = SUPPORTED
Model promotion = NO
```

---

# 42. Outcome Categories

A：

```text
V3 > matched V2
V3 > fresh D0
promotion PASS
```

B：

```text
V3 > matched V2
但 V3 未过 D0 gates
```

C：

```text
V3 ≈ matched V2
```

D：

```text
V3 < matched V2
```

---

# 43. Fixed-Prefix Comparison

若有 V3 candidate，复用 F5/F6：

```text
>=50 states
```

比较：

```text
D0
matched V2
V3 candidate
```

记录：

```text
selected action
selected probability
top-k
R2
R3
R4
```

---

# 44. Battle Reports

全部：

```text
LOCAL ONLY
GIT IGNORED
```

至少覆盖：

```text
V2/V3/D0 vs S_NEW+QB+HHE
V2/V3/D0 vs S_NEW+SLD+HHE
D0³
SSS
Expert triple
```

---

# 45. Run Directory

建议：

```text
runs/ppo_baseline/stage_f7_v2_v3_ablation/
├── final_run/
│   ├── v2/
│   ├── v3/
│   ├── smoke/
│   ├── milestones/
│   ├── recovery/
│   └── feature_usage/
├── paired_eval/
├── formal_holdout/
├── fixed_prefix/
└── manifest.json
```

全部 Git ignored。

---

# 46. No Mid-Experiment Redesign

无论中途表现如何，禁止：

```text
改 reward
改 network
改 curriculum
改 R2/R3/R4
加入 R1/R5/R6/R7/R8
增加某 arm steps
提前减少某 arm steps
更换 opponent pool
```

结果不好就完整记录，不现场修。

---

# 47. Validation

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
initial-equivalence replay
R2/R3/R4 semantic replay
seat rotation
battle replay
env benchmark
checkpoint recovery
```

---

# 48. Final Report

创建：

```text
reports/28_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_FINAL_REPORT.md
```

创建前检查 reports max+1，不得覆盖 Report 27。

---

# 49. Required Report Structure

至少：

```text
Executive Decision
F7.1 Performance Readiness Carried Forward
Lightweight Performance Recheck
Process Gate
Experimental Isolation Audit
D0 Parent
V2/V3 Initialization Equivalence
Smoke V2
Smoke V3
Training Order
Training Fairness
V2 Training Health
V3 Training Health
V2 Milestones
V3 Milestones
M1–M13
V3 vs V2
V2 vs D0
V3 vs D0
Conversion Diagnostics
V3 Feature Usage
Candidate Selection
Fixed-Prefix Comparison
Formal H1–H13
Representation Gate
Absolute Strength Gate
Promotion Decision
Outcome A/B/C/D
Validation
Git Handoff
Next Recommendation
```

---

# 50. Git Commit Strategy

建议：

```text
1. feat: run Stage F7 controlled V2 V3 PPO ablation
2. test: validate Stage F7 trained checkpoints and paired evaluation
3. docs: record Stage F7 final ablation report
```

普通 push：

```text
origin/training/stage-f7-final-v2-v3-ppo
```

如果 github.com:443 失败：

```text
报告失败
保留本地 commits
不要 force push
不要无限重试
```

---

# 51. Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.7 FINAL

Official Parent:
D0 @ 1,300,000

Parent SHA:

LIGHTWEIGHT RECHECK
Process gate:
Semantic replay:
Initial equivalence:
Performance ratio:
Performance gate:

SMOKE
V2:
V3:
Recovery:

TRAINING
V2 PPO:
V3 PPO:
Arm order:
Budget each: 100,000 env steps
Final V2 step:
Final V3 step:

FAIRNESS
Same reward:
Same network:
Same optimizer:
Same hyperparameters:
Same curriculum:
Same assignment schedule:
Same env-step budget:

MILESTONES
1.325M:
V2:
V3:
V3-V2:

1.350M:
...

1.375M:
...

1.400M:
...

M1–M13
M1:
...
M13:

REPRESENTATION CORE
M7:
M8:
M9:
M10:
M11:
M12:
Practical improvements: x/6
NEW practical: x/3
Representation gate:

CONTROL ECOLOGY
RRR:
SSS:
D0³:
ABC:
Expert triple:
Control gate:

V3 FEATURE USAGE
R2:
R3:
R4:
Status: ACTIVE / UNUSED / DEGENERATE / MIXED

CANDIDATE
V3 best step:
V3 path:
V3 SHA:
Matched V2 step:
Matched V2 path:
Matched V2 SHA:

FORMAL HOLDOUT
H1:
...
H13:

V3 vs matched V2
Result:

V3 vs fresh D0
Result:

REPRESENTATION DECISION
SUPPORTED / NOT ESTABLISHED / REJECTED

PROMOTION
PROMOTE / DO NOT PROMOTE

OUTCOME
A / B / C / D

Official Champion after Stage F.7:

VALIDATION
pytest:
Ruff:
mypy:
compileall:
Random rollout:
Cross-process replay:
Semantic replay:
Initial equivalence:
Seat rotation:
Battle replay:
Checkpoint recovery:
Benchmark:

Prompt:
prompts/25_STAGE_F7_FINAL_CONTINUATION_V2_VS_V3_PPO_TRAINING_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_FINAL_REPORT.md

NEXT RECOMMENDATION:
```

---

# 52. Final Principle

到这里不应继续做准备性工程。

```text
F5 发现 relational representation hypothesis
F6 证明 R2/R3/R4 frozen-probe 有价值
F7 preflight 证明初始策略等价
F7.1 证明性能稳定通过
```

现在必须真正回答：

> R2/R3/R4 的 representation advantage 是否能转化为 PPO learning advantage？

因此本阶段核心只有：

```text
D0 + V2
vs
D0 + V3(R2+R3+R4)
```

两边各：

```text
+100k env steps
```

只有：

```text
V3 > matched V2
```

才能说明 Observation v3 representation 有真实训练价值。

只有进一步：

```text
V3 > fresh D0
并通过全部 promotion gates
```

才允许更新 champion。

否则：

```text
D0 remains champion
```
