# 19_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_PROMPT.md

# Stage F.4 — Targeted Mixed-Table PPO Repair
## Strategic OLD/NEW Dual-Pool × Expert Interaction × Conversion Repair

---

# 0. Mission

执行下一阶段：

```text
Stage F.4 — Targeted Mixed-Table PPO Repair
```

本阶段基于 Stage F.3 的诊断结果，不再进行泛化的“大杂烩”训练，而是专门修复：

```text
StageF2 在纯 Expert triple 中表现较好，
但在 Strategic + Expert + Expert 的 mixed table 中明显退步
```

Stage F.3 已确认/部分确认：

```text
P03 旧 detector 过宽，proxy FPR ≈ 98.7% → REVISE
P08 Dynamic Threat Targeting → INSUFFICIENT EVIDENCE
Strategic NEW → DUAL-POOL
SLD_v3 / QB_v3 / HHE_v3 → KEEP
StageF2 production / selling / shipping / trading conversion 低于 D0
Strategic NEW 对 StageF2 的影响具有明显 ecology dependence
Coffee-specific P06/P07 仍无充分证据
```

因此本阶段只做：

```text
D0 1.300M
↓
Targeted Mixed-Table Curriculum
↓
Strategic OLD + Strategic NEW dual-pool
↓
Frozen Expert v3
↓
Production / Trading / Endgame Conversion Repair
↓
最多 +100k PPO
↓
Fresh-D0 Formal Holdout
↓
PROMOTE / DO NOT PROMOTE
```

---

# 1. Hard Experimental Principle

正式 PPO 必须从：

```text
Official D0 @ 1,300,000
```

重新开始。

禁止从：

```text
StageF_best
StageF2_best
Stage F latest
Stage F2 latest
```

继续训练。

原因：

```text
StageF2_best 已明确存在 mixed-table weakness，
继续从它训练会混淆“修复”和“延续已有偏差”。
```

---

# 2. Authoritative Inputs

开始前读取：

```text
AGENTS.md

reports/19_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_REPORT.md
reports/20_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md
reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md

prompts/17_STAGE_F2_CONTROLLED_PPO_TRAINING_PROMPT.md
prompts/18_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_PROMPT.md
```

并读取真实 registry：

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
RandomBot
```

不得依赖 Prompt 猜测实际 class / label。

---

# 3. Git

创建：

```text
training/stage-f4-targeted-mixed-table-repair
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
无重复 PPO process
用户原有 untracked prompts 保留
```

禁止：

```text
merge
tag
force push
修改 main
提交 runs/
提交 .pt
提交 battle reports
提交 replay logs
```

---

# 4. Official Starting Checkpoint

唯一合法 parent：

```text
D0
global step = 1,300,000

checkpoint:
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

训练前：

```text
重新计算 SHA
验证 model state
验证 optimizer state
验证 global step
验证 recovery
```

失败：

```text
STOP
```

---

# 5. Protected Diagnostic Checkpoints

只读：

```text
StageF_best
step 1,450,000
SHA:
562768521E25516FF5E038B6A60AB620C97E706C4A40A99DCBF4C72E302C4AE4

StageF2_best
step 1,500,000
SHA:
41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872
```

仅允许：

```text
evaluation
diagnostic
comparison
```

---

# 6. Reward / Model / Schema Isolation

保持：

```text
reward = terminal_rank
network = 128-128 ReLU
ruleset = basic-4p-v1
action schema = 3
observation schema = 2
```

禁止修改：

```text
reward
network architecture
ruleset
action schema
observation schema
```

---

# 7. Frozen Opponent Pools

## Strategic

正式使用：

```text
Strategic OLD
Strategic NEW
```

两者都 frozen。

不得让 NEW 完全替代 OLD。

## Expert

继续：

```text
SLD_v3
QB_v3
HHE_v3
```

全部 frozen。

## Historical

```text
D0
A
B
C
```

---

# 8. Expert / Strategic 仍不是 Teacher

禁止：

```text
behavior cloning
imitation loss
expert-action bonus
hard expert target
Strategic-action target
```

它们只提供：

```text
opponent ecology
```

---

# 9. P03 Policy

Stage F.3 已证明：

```text
旧 broad P03 detector 不可继续正式使用
```

本阶段禁止再用：

```text
P03_GOVERNOR_RESERVE > 0
```

作为通用 opportunity 标签。

只允许：

```text
NARROW_P03_DIAGNOSTIC
```

至少满足：

```text
next-round Governor / strong initiative 明确
future role 仍有实际可用可能
当前存在真实 immediate conversion alternative
public-info safe
```

仍然：

```text
diagnostic only
```

---

# 10. P08 Policy

Stage F.3：

```text
P08 = INSUFFICIENT EVIDENCE
```

所以：

```text
NO formal P08
NO P08 reward
NO P08 hard gate
```

继续保留：

```text
THREAT_TARGET_MISMATCH
ROLE_BENEFICIARY_GAP
ROLE_ENABLING_EFFECT
```

只做 diagnostics。

---

# 11. Coffee Coverage

Stage F.3：

```text
P06 Coffee states = 0
P07 Coffee states = 0
```

训练前尽量补充：

```text
>=50 legal Coffee P06 states
>=50 legal Coffee P07 states
```

来源：

```text
real replay
replay prefix
constructed reachable scenario
```

要求：

```text
legal
replayable
public-info safe
```

如果达不到：

```text
不要阻塞 PPO
```

但报告必须：

```text
Coffee-specific evidence = NOT ESTABLISHED
```

---

# 12. Targeted Curriculum

Stage F.4 改成五桶：

```text
ANCHOR_HISTORICAL
STRATEGIC_DUAL
MIXED_STRATEGIC_EXPERT
EXPERT_CONTROL
CONVERSION_CHALLENGE
```

目标 env-sample share：

```text
ANCHOR_HISTORICAL         25%
STRATEGIC_DUAL            20%
MIXED_STRATEGIC_EXPERT    35%
EXPERT_CONTROL            10%
CONVERSION_CHALLENGE      10%
```

---

# 13. Hard Floors

```text
ANCHOR_HISTORICAL         >=20%
STRATEGIC_DUAL            >=15%
MIXED_STRATEGIC_EXPERT    >=30%
EXPERT_CONTROL            >=5%
CONVERSION_CHALLENGE      >=5%
```

全部按：

```text
env samples
```

不是 episode share。

---

# 14. ANCHOR_HISTORICAL

至少：

```text
D0+A+B
D0+A+C
D0+B+C
A+B+C
D0+D0+A
D0+D0+B
D0+D0+C
```

---

# 15. STRATEGIC_DUAL

至少：

```text
S_OLD + S_OLD + S_OLD
S_NEW + S_NEW + S_NEW
S_OLD + S_NEW + D0
S_OLD + S_NEW + A
S_OLD + S_NEW + B
S_OLD + S_NEW + C
```

OLD / NEW 必须 balance。

---

# 16. MIXED_STRATEGIC_EXPERT — Core Bucket

至少：

```text
S_OLD + SLD_v3 + QB_v3
S_NEW + SLD_v3 + QB_v3

S_OLD + QB_v3 + HHE_v3
S_NEW + QB_v3 + HHE_v3

S_OLD + SLD_v3 + HHE_v3
S_NEW + SLD_v3 + HHE_v3
```

必须 balance：

```text
OLD / NEW
Expert pair
learner seat
```

---

# 17. EXPERT_CONTROL

至少：

```text
SLD_v3 + QB_v3 + HHE_v3
SLD_v3 + QB_v3 + D0
SLD_v3 + HHE_v3 + D0
QB_v3 + HHE_v3 + D0
```

目的：

```text
防止修 mixed table 时丢掉纯 Expert 能力
```

---

# 18. CONVERSION_CHALLENGE

目标：

```text
增加 production / Trader / Captain / Mayor / endgame conversion 状态曝光
```

但：

```text
不修改 reward
不手工奖励某角色
不改变 rules
```

只通过：

```text
opponent composition
seed slicing
legal scenario/evaluation coverage
```

增加相关生态。

---

# 19. Scheduler Preflight

继续 sample-weighted scheduler。

正式 PPO 前：

```text
>=50k equivalent env-step dry-run
```

要求：

```text
all floors PASS
target deviation <= 3 pp
resume PASS
determinism PASS
```

否则：

```text
STOP
```

---

# 20. Runtime Sample Protection

建议：

```text
warmup = 10k F.4 env steps
recovery window = 15k env steps
```

训练前写进 manifest。

warmup 后若 bucket 低于 floor：

```text
scheduler 在 recovery window 内纠正
```

失败：

```text
STOP
```

---

# 21. Training Budget

最大：

```text
+100,000 env steps
```

即：

```text
1.300M → max 1.400M
```

Milestones：

```text
1.325M
1.350M
1.375M
1.400M
```

如果 100k 没修好：

```text
不要自动延长
```

---

# 22. Smoke

正式训练前：

```text
2k–5k env-step smoke
```

验证：

```text
loss finite
entropy finite
optimizer update
checkpoint save/load
scheduler continuity
sample accounting
replay
```

smoke checkpoint：

```text
diagnostic only
```

---

# 23. No New Self-Play Snapshots

本阶段：

```text
max_new_historical_snapshots = 0
```

中间 learner checkpoint：

```text
不得加入 opponent pool
```

---

# 24. Resume Safety

checkpoint 至少保存：

```text
model
optimizer
global step
update count
curriculum state
sample counters
sample debt
seed cursor
episode cursor
learner seat cursor
opponent composition cursor
opponent registry hashes
RNG states
```

如果 terminal / wrapper timeout：

```text
先检查 child process
不要重复启动第二份训练
```

---

# 25. Milestone Evaluation

每个 milestone：

```text
candidate
vs
fresh D0
```

same seeds / seats / opponents。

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

# 26. Core Metrics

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

# 27. Conversion Metrics

重点：

```text
goods produced
goods sold
goods shipped
trading income
shipping VP
terminal unused goods
terminal unused money
```

Stage F.3 descriptive reference：

```text
D0:
Produced 28.90
Sold 3.14
Shipped 16.87
Trading income 7.76

StageF2:
Produced 27.44
Sold 2.60
Shipped 16.10
Trading income 6.43
```

不要硬模仿绝对数字。

只检查：

```text
是否出现 outcome 变差 + conversion 同时下降
```

---

# 28. Mixed Non-Regression

M7–M12 每项同时满足：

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

# 29. Mixed Practical Improvement

在 Non-Regression 基础上至少一项：

```text
first-place delta >= +0.03
avg-rank improvement >= +0.10
score-margin delta >= +1.5 VP
```

则：

```text
PRACTICAL IMPROVEMENT
```

---

# 30. Mixed Core Gate

M7–M12：

```text
至少 4/6 Practical Improvement
其余至少 Non-Regression
```

同时 Strategic NEW cells：

```text
M8 / M10 / M12
至少 2/3 Practical Improvement
```

---

# 31. Strategic Dual Gate

M5/M6：

```text
至少一个 Practical Improvement
另一个至少 Non-Regression
```

防止 learner 只适应 Strategic OLD 或 NEW。

---

# 32. Expert Control Gate

M13：

```text
至少 Non-Regression
```

不要求复制 StageF2 在 F9 的极大提升。

---

# 33. D0³ Gate

M3：

以下三项至少 2/3：

```text
first-place delta >= +0.03
avg-rank improvement >= +0.10
score-margin delta >= +1.0
```

---

# 34. Retention

## RRR

```text
first-place decline <= 5 pp
avg-rank regression <= 0.15
```

## ABC

```text
first-place decline <= 5 pp
avg-rank regression <= 0.10
```

## SSS

```text
avg-rank regression <= 0.25
score-margin regression <= 3 VP
conversion guard PASS
```

---

# 35. Conversion Repair Gate

如果：

```text
mixed-table rank/margin 改善
```

允许 conversion pattern 和 D0 不同。

但如果：

```text
rank/margin 无改善
AND
production/selling/shipping/trading 全面低于 D0
```

则：

```text
FAIL
```

---

# 36. Role Mix Diagnostic

监控：

```text
Builder
Mayor
Craftsman
Trader
Captain
```

按：

```text
early
mid
late
endgame
```

Stage F.3 已发现 StageF2：

```text
Mayor/Builder 偏高
Trader 偏低
```

但本阶段：

```text
不要求模仿 D0
```

只有 role drift + outcome/conversion deterioration 才 hard fail。

---

# 37. Endgame Rank Conversion

记录最后：

```text
3 rounds
2 rounds
1 round
```

中的：

```text
role choices
money
goods
VP
shipping position
Governor order
city capacity
end-condition threat
```

如果：

```text
VP/margin ↑
但 rank 明显 ↓
```

标记：

```text
RANK-CONVERSION FAILURE
```

不得自动判提升。

---

# 38. Threat Diagnostics

继续：

```text
THREAT_TARGET_MISMATCH
ROLE_BENEFICIARY_GAP
ROLE_ENABLING_EFFECT
```

重点看：

```text
M7–M12
```

仍然：

```text
diagnostic only
```

P08 不正式加入。

---

# 39. Narrow P03

只记录：

```text
valid reserve opportunities
reserve selected
immediate conversion selected
next-round conversion
outcome
```

旧 P03 detector：

```text
RETIRED FROM FORMAL USE
```

---

# 40. Early Stop

连续两个 milestone：

```text
Mixed Core practical improvements <=1/6
AND
SSS retention FAIL
AND
conversion repair FAIL
```

则：

```text
EARLY STOP
```

以下立即 STOP：

```text
NaN
Inf
illegal action
empty mask
checkpoint corruption
resume mismatch
sample-floor unrecoverable
opponent hash drift
determinism failure
hidden-info violation
disk write failure
```

---

# 41. Candidate Selection

候选：

```text
1.325M
1.350M
1.375M
1.400M
```

全部平等进入 selection。

```text
latest 无 bonus
latest 无 penalty
```

---

# 42. Layer 1

必须：

```text
health PASS
recovery PASS
determinism PASS
sample floors PASS
RRR PASS
ABC PASS
SSS PASS
conversion repair PASS
endgame rank-conversion guard PASS
```

---

# 43. Layer 2

优先比较：

```text
M7–M12 Mixed Strategic Expert
M5/M6 Strategic Dual
M3 D0³
M13 Expert Control
```

输出：

```text
StageF4_best
```

若无人通过：

```text
NO_PROMOTION_CANDIDATE
```

禁止自动加训练量。

---

# 44. Formal Holdout

存在 StageF4_best 才运行。

至少：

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

fresh D0：

```text
same seeds
same seats
same frozen policies
```

---

# 45. Formal Holdout Size

至少：

```text
candidate >= 3,000 games
fresh D0 >= 3,000 games
total >= 6,000 games
```

balanced seats。

---

# 46. Bootstrap

核心指标：

```text
first
avg rank
score margin
```

至少：

```text
500 bootstrap replicates
95% CI
```

---

# 47. Formal Gates G1–G11

```text
G1  H1–H13 complete
G2  health
G3  determinism
G4  recovery
G5  five-bucket sample compliance
G6  Random retention
G7  SSS + Historical retention
G8  D0³ improvement
G9  Strategic Dual
G10 Mixed Strategic Expert
G11 Expert Control + Conversion + Endgame
```

G10：

```text
H7–H12:
>=4/6 Practical Improvement
其余 Non-Regression
NEW cells >=2/3 Practical Improvement
```

只有 G1–G11 全部 PASS：

```text
PROMOTE
```

否则：

```text
DO NOT PROMOTE
D0 remains champion
```

---

# 48. StageF4 vs StageF2 Diagnostic Comparison

Promotion baseline 始终：

```text
fresh D0
```

但报告必须额外比较：

```text
StageF4_best
vs
StageF2_best
```

重点：

```text
H7–H12 mixed tables
conversion
endgame rank conversion
```

回答：

> targeted repair 是否真的修复了 StageF2 的已知弱点？

---

# 49. Representative Battle Reports

全部：

```text
LOCAL ONLY
GIT IGNORED
```

目录：

```text
runs/game_reports/stage_f4/
```

至少：

```text
D0 vs S_NEW+QB+HHE
StageF2 vs S_NEW+QB+HHE
StageF4 vs S_NEW+QB+HHE

D0 vs S_NEW+SLD+HHE
StageF2 vs ...
StageF4 vs ...

D0 vs S_OLD+Expert pair
StageF4 vs S_OLD+Expert pair

Expert triple
SSS
D0³
```

---

# 50. Fixed-Prefix Repair Cases

复用 Stage F.3 divergence library。

至少：

```text
20 mixed-table states
```

比较：

```text
D0
StageF2_best
StageF4_best
```

记录：

```text
action
probability/logit if cheap
conversion consequence
threat diagnostics
endgame consequence
```

---

# 51. Hidden Information

禁止 policy / diagnostics 使用：

```text
hidden plantation deck
future RNG
opponent secret VP
```

---

# 52. Seed Isolation

新建 disjoint：

```text
TRAIN_SEEDS
MILESTONE_SEEDS
FORMAL_HOLDOUT_SEEDS
FIXED_PREFIX_SEEDS
RECOVERY_SEEDS
DETERMINISM_SEEDS
COFFEE_CHALLENGE_SEEDS
```

扫描历史 manifests，禁止重叠。

---

# 53. Run Directory

建议：

```text
runs/ppo_baseline/stage_f4_targeted_mixed_table/
├── checkpoints/
├── smoke/
├── curriculum_dry_run/
├── sample_accounting/
├── milestones/
├── guards/
├── conversion/
├── endgame/
├── threat_diagnostics/
├── coffee_challenges/
├── fixed_prefix/
├── formal_holdout/
├── recovery/
├── determinism/
└── manifest.json
```

全部 Git ignored。

---

# 54. Required Tests

至少：

```text
D0-only parent
D0 SHA
StageF/StageF2 parent rejection

Strategic OLD/NEW dual-pool
Expert v3 frozen registry
opponent hash validation

five-bucket scheduler
sample floors
resume
determinism

mixed-table compositions
OLD/NEW balance
expert-pair balance
seat balance

conversion metrics
endgame rank conversion

NARROW_P03
old P03 not used formally

Coffee P06/P07 challenge validation

RRR
SSS
ABC
D0³
Strategic Dual
Mixed Core
Expert Control

Layer 1
Layer 2
latest no privilege
no-candidate path

checkpoint recovery
battle replay
cross-process replay
hidden-info audit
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

targeted mypy：

```text
PASS
```

继续：

```text
1000 RandomBot rollout
cross-process replay
representative battle replay
env benchmark
```

---

# 56. Final Report

默认：

```text
reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md
```

创建前检查：

```text
reports max + 1
```

---

# 57. Required Report Sections

必须包括：

```text
Executive Decision
D0 identity
Targeted five-bucket curriculum
Actual env-sample shares
Strategic OLD/NEW balance
Milestones 1.325–1.400M
Candidate table
Conversion repair
Endgame rank conversion
Threat diagnostics
NARROW_P03
Coffee P06/P07 coverage
Formal H1–H13
StageF4 vs StageF2
Formal G1–G11
Promotion decision
Validation
Git handoff
```

---

# 58. Git Commit Strategy

建议：

```text
1. feat: add Stage F4 targeted mixed-table curriculum
2. feat: add conversion and dual-strategic diagnostics
3. test: validate Stage F4 recovery and mixed-table gates
4. docs: record Stage F4 report
```

普通 push：

```text
origin/training/stage-f4-targeted-mixed-table-repair
```

禁止：

```text
merge
tag
force push
```

---

# 59. Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.4

Starting checkpoint:
D0 @ 1,300,000

Starting SHA:

Long PPO training:
YES / NO

Steps completed:

Final global step:

Duplicate training:
NO

Early stop:
YES / NO


TARGETED CURRICULUM

ANCHOR_HISTORICAL:
target / floor / actual

STRATEGIC_DUAL:
target / floor / actual

MIXED_STRATEGIC_EXPERT:
target / floor / actual

EXPERT_CONTROL:
target / floor / actual

CONVERSION_CHALLENGE:
target / floor / actual

All sample floors:
PASS / FAIL


STRATEGIC DUAL BALANCE

OLD:
NEW:
Balanced:
PASS / FAIL


MILESTONES

1.325M:
1.350M:
1.375M:
1.400M:


BEST CHECKPOINT

StageF4_best:
path / step / SHA

Latest:
path / step / SHA

Best == latest:
YES / NO


RETENTION

RRR:
PASS / FAIL

SSS:
PASS / FAIL

ABC:
PASS / FAIL

D0³:
PASS / FAIL


MIXED STRATEGIC EXPERT

M7:
M8:
M9:
M10:
M11:
M12:

Mixed Core Gate:
PASS / FAIL


EXPERT CONTROL

M13:
PASS / FAIL


CONVERSION REPAIR

Production:
Selling:
Shipping:
Trading income:
Terminal leftovers:

Conversion gate:
PASS / FAIL


ENDGAME

Rank conversion:
PASS / FAIL

Main finding:


THREAT DIAGNOSTICS

Threat mismatch:
Role beneficiary:
Role enabling:

P08:
NOT FORMALIZED


P03

Old detector:
RETIRED FROM FORMAL USE

Narrow detector:
...

P03:
DIAGNOSTIC ONLY


COFFEE P06/P07

P06 states:
P07 states:

Conclusion:
SUPPORTED / MIXED / NOT ESTABLISHED


FORMAL HOLDOUT

H1:
H2:
H3:
H4:
H5:
H6:
H7:
H8:
H9:
H10:
H11:
H12:
H13:


FORMAL GATES

G1:
G2:
G3:
G4:
G5:
G6:
G7:
G8:
G9:
G10:
G11:


STAGEF4 vs STAGEF2

Mixed-table result:
Conversion result:
Endgame result:


PROMOTION

Decision:
PROMOTE / DO NOT PROMOTE

Official Champion after Stage F.4:


VALIDATION

Recovery:
PASS / FAIL

Determinism:
PASS / FAIL

Replay:
PASS / FAIL

pytest:
Ruff:
mypy:
compileall:
Random rollout:
Benchmark:


Battle reports:
LOCAL ONLY / GIT IGNORED

Prompt:
prompts/19_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md

NEXT READINESS:
NEXT RECOMMENDATION:
```

---

# 60. Final Principle

Stage F.4 不再试图：

```text
一次解决所有 Puerto Rico 战略问题
```

只验证：

```text
D0
+
Strategic OLD/NEW dual-pool
+
Mixed Strategic×Expert targeted exposure
+
Production/Trading conversion repair
+
Endgame rank-conversion diagnosis
```

能不能修复 StageF2 的核心弱点：

```text
纯 Expert 会打，
但 Strategic + Expert 不会打。
```

如果 100k targeted repair 后：

```text
Mixed Core 仍没有改善
```

不要自动继续增加训练步数。

这将说明下一瓶颈更可能位于：

```text
state representation
planning abstraction
dynamic threat retargeting
role-beneficiary reasoning
或其他多人博弈机制
```

此时：

```text
D0 remains champion
```

并重新进入 diagnosis。
