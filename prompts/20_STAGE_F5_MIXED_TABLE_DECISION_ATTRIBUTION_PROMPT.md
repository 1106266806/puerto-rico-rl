# 20_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_PROMPT.md

# Stage F.5 — Mixed-Table Decision Attribution
## Fixed-State Divergence × Counterfactual Rollout × Error Taxonomy × Representation Diagnosis
## NO PPO TRAINING

---

# 0. Mission

本阶段明确：

```text
PPO training = NO
PPO update = NO
New checkpoint = NO
Promotion = NO
```

Stage F.4 已经给出了很强的停止信号：

```text
1.325M:
Layer 1 PASS
Mixed practical improvement = 0/6

1.350M:
进一步退化

1.375M:
继续退化

1.400M:
M7–M12 全部：
rank ↓
margin ↓
production ↓
selling ↓
shipping ↓
trading income ↓
```

因此本阶段不再继续调 curriculum 或增加训练步数，而是回答：

> **D0、StageF2、StageF4 在同一个 public state 下，到底从哪些决策节点开始分叉？哪些分叉真正带来了后续 outcome 损失？**

目标是把：

```text
“mixed table 打不好”
```

拆成具体 decision-attribution categories。

---

# 1. Core Research Questions

至少回答：

```text
Q1:
D0 与 StageF2 / StageF4 的动作差异集中在哪些角色和游戏阶段？

Q2:
哪些 action divergence 对最终 rank / score margin 有稳定负面影响？

Q3:
主要问题更像：
- Role Beneficiary
- Threat Target
- Production Timing
- Trade Timing
- Captain Conversion
- Mayor Activation
- Endgame Acceleration
- Endgame Delay
- Next-Round Control
- Economic Conversion
- Overbuild / Understaff

Q4:
这些问题所需的 public information，Observation v2 是否已经包含？

Q5:
如果信息存在但需要复杂跨玩家关系推导，
是否应设计 Observation v3 relational features？

Q6:
如果 Observation v2 已经很充分，
问题是否更像 model capacity / representation learning？

Q7:
如果主要错误具有很长 credit delay，
是否值得下一阶段测试 auxiliary objective？

Q8:
是否已经有足够证据支持 dense reward 实验？
```

---

# 2. Authoritative Inputs

开始前读取：

```text
AGENTS.md

reports/20_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md
reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md
reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md

prompts/18_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_PROMPT.md
prompts/19_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_PROMPT.md
```

并读取：

```text
D0
StageF2_best
StageF4 1.325M checkpoint
StageF4 1.400M checkpoint

Stage F.3 fixed-prefix library
Stage F.4 mixed-table diagnostics
current Observation v2 encoder
current policy network
current PPO interface
```

---

# 3. Protected Checkpoints

Official Champion：

```text
D0
step = 1,300,000

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

StageF2 diagnostic：

```text
StageF2_best
step = 1,500,000

SHA-256:
41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872
```

StageF4 final diagnostic：

```text
step = 1,400,000

SHA-256:
7F4B21CF0EA712BE85704D3114F85C2EDCF476B9732D2F24BB1FD92739A5F166
```

StageF4 1.325M checkpoint：

```text
从实际 run manifest / checkpoint directory 读取真实 path + SHA
```

以上全部：

```text
READ-ONLY
```

---

# 4. Git

从 Stage F.4 最新安全 commit 创建：

```text
analysis/stage-f5-mixed-table-decision-attribution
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
无 PPO training process
用户原有 untracked prompts 保留
```

禁止：

```text
修改 main
merge
tag
force push
提交 runs/
提交 checkpoints
提交 battle reports
提交 large diagnostic artifacts
删除用户未跟踪 Prompt
```

---

# 5. Hard Constraint — No Training / No Schema Change

本阶段禁止：

```text
PPO training
reward shaping
auxiliary loss
behavior cloning
Observation schema change
network architecture change
```

这些只能作为最终 recommendation。

本阶段只做：

```text
diagnosis
counterfactual evaluation
representation audit
credit-assignment audit
```

---

# 6. Main Ecologies

优先诊断：

```text
E1 = S_OLD + SLD + QB
E2 = S_NEW + SLD + QB

E3 = S_OLD + QB + HHE
E4 = S_NEW + QB + HHE

E5 = S_OLD + SLD + HHE
E6 = S_NEW + SLD + HHE
```

Controls：

```text
C1 = D0³
C2 = SSS
C3 = Expert triple
```

---

# 7. Learners To Compare

至少：

```text
D0
StageF2_best
StageF4_1.325M
StageF4_1.400M
```

StageF4_1.325M 很重要：

```text
Layer 1 PASS
Mixed practical improvement = 0/6
```

StageF4_1.400M 代表：

```text
继续 targeted training 后的进一步退化
```

需要判断：

> 哪类错误是起点就存在，哪类错误随训练被放大？

---

# 8. Divergence-State Library

从 E1–E6 真实 replay 中收集：

```text
D0 vs StageF2
D0 vs StageF4_1.325
D0 vs StageF4_1.400
```

同 public state 的 action disagreement。

目标：

```text
>= 500 unique divergence states
```

若资源允许：

```text
>= 1,000
```

---

# 9. State Source / Safety

优先：

```text
1. real replay
2. deterministic replay prefix
3. legal reachable reconstructed prefix
```

禁止：

```text
illegal synthetic state
hidden plantation deck conditioning
future RNG conditioning
secret VP conditioning
```

每 state：

```text
serializable
replayable
deterministic
public-info safe
```

---

# 10. Game Stage Labels

标注：

```text
EARLY
MID
LATE
ENDGAME
```

ENDGAME 建议：

```text
<=3 rounds expected remaining
或
存在明显 terminal trigger pressure
```

---

# 11. Role-Level Labels

至少：

```text
ROLE_SELECTION
BUILDER_ACTION
SETTLER_ACTION
MAYOR_ACTION
CRAFTSMAN_ACTION
TRADER_ACTION
CAPTAIN_ACTION
OTHER_MICRO_ACTION
```

---

# 12. Error Taxonomy

## D01 — ROLE_BENEFICIARY_ERROR

learner 叫的角色：

```text
strongest opponent effective benefit
>
own effective benefit
```

重点使用：

```text
ROLE_BENEFICIARY_GAP
```

仅 public info。

---

## D02 — THREAT_TARGET_ERROR

public threat proxy 指向 A，
但 learner deny / role effect 主要针对 B。

注意：

```text
threat proxy != ground truth
```

---

## D03 — PRODUCTION_TIMING_ERROR

包括：

```text
不该 Craftsman 时生产
该抓 production window 时跳过
handoff risk 判断不佳
production scarcity 判断不佳
```

---

## D04 — TRADE_TIMING_ERROR

包括：

```text
错过 Trader
过早 Trader
Market Reset setup 失误
luxury trade window 失误
```

---

## D05 — CAPTAIN_CONVERSION_ERROR

包括：

```text
错过安全航运
Captain 主要帮助对手
denial timing 错误
高价值 goods 转化失败
```

---

## D06 — MAYOR_ACTIVATION_ERROR

包括：

```text
Mayor 主要帮对手激活关键 production
自己关键建筑/产线未及时激活
colonist allocation opportunity 错失
```

---

## D07 — ENDGAME_ACCELERATION_ERROR

learner 加速结束游戏：

```text
但当时自己的 rank expectation 不利
```

---

## D08 — ENDGAME_DELAY_ERROR

learner 本可结束：

```text
却延迟结束
给对手额外翻盘轮次
```

---

## D09 — NEXT_ROUND_CONTROL_ERROR

包括：

```text
忽略 next Governor
忽略 role-order control
忽略 Craftsman→Trader
忽略 Craftsman→Captain
忽略 Mayor→Craftsman
```

这不是旧 broad P03 detector。

---

## D10 — ECONOMIC_CONVERSION_ERROR

sequence-level：

```text
production ↓
selling ↓
shipping ↓
trading income ↓
AND
outcome ↓
```

---

## D11 — OVERBUILD / UNDERSTAFF_ERROR

包括：

```text
建筑过多
工人不足
重要 production building 未激活
unused capacity 过高
```

---

## D12 — UNKNOWN / UNATTRIBUTED

如果证据不足：

```text
UNKNOWN
```

禁止硬分类。

---

# 13. Multi-Label Attribution

允许：

```text
primary label
secondary labels
```

例如：

```text
D03 + D09
D01 + D02
```

---

# 14. Attribution Confidence

每个标签：

```text
HIGH
MEDIUM
LOW
```

建议：

```text
HIGH:
paired counterfactual 明确支持

MEDIUM:
public proxy + subsequent sequence 支持

LOW:
只有相关性
```

---

# 15. Counterfactual Rollouts

从 divergence library 选择：

```text
>= 100 high-value states
```

优先：

```text
D01
D03
D04
D05
D06
D07
D08
D09
D10
```

比较：

```text
D0 action
StageF2 action
StageF4 action
```

动作重复时只比较 unique actions。

---

# 16. Counterfactual Budget

每 action：

```text
>= 32 paired continuation seeds
```

若资源允许：

```text
64
```

保持：

```text
same state
same opponents
same continuation seed
```

---

# 17. Counterfactual Metrics

至少：

```text
final rank
first-place
VP
score margin
rounds remaining
final money
final goods
shipping VP
trading income
```

中间：

```text
next Trader controller
next Captain controller
next Mayor
next Craftsman
next Governor first role
```

---

# 18. Evidence Language

统一使用：

```text
counterfactual evidence
paired continuation evidence
```

不要写成：

```text
严格因果证明
```

---

# 19. Error Impact

每类统计：

```text
frequency
mean paired rank effect
mean paired margin effect
95% bootstrap CI
```

构建诊断用：

```text
ERROR_IMPACT_SCORE
≈ frequency × expected outcome loss
```

仅用于排序。

---

# 20. Top Failure Categories

分别输出：

```text
StageF2 Top 5
StageF4_1.325 Top 5
StageF4_1.400 Top 5
```

---

# 21. Training Drift Attribution

比较：

```text
StageF4_1.325
vs
StageF4_1.400
```

回答：

> 后 75k targeted training 放大了哪些错误？

至少报告：

```text
error frequency delta
error impact delta
role-frequency delta
conversion delta
```

---

# 22. Observation v2 Audit

对高影响 D01–D11 检查：

> 正确判断所需 public information 是否已经在 Observation v2？

分类：

```text
OBS_SUFFICIENT_EXPLICIT
OBS_SUFFICIENT_BUT_RELATIONAL
OBS_MISSING_SIGNAL
OBS_AMBIGUOUS
```

---

# 23. Observation Sufficiency Matrix

至少：

| Error | Required public information | Obs v2 fields | Sufficiency | Notes |
|---|---|---|---|---|

覆盖：

```text
D01–D11
```

---

# 24. OBS_SUFFICIENT_EXPLICIT

正确判断信息已经直接存在，例如：

```text
money
goods
role availability
seat
```

---

# 25. OBS_SUFFICIENT_BUT_RELATIONAL

原始信息都存在，
但模型必须自己做复杂关系推导。

例如：

```text
strongest threat
who benefits most from Craftsman
who can Trader first next round
relative production advantage
role beneficiary gap
```

这是 Observation v3 relational feature 的重点候选。

---

# 26. OBS_MISSING_SIGNAL

如果 Observation v2 根本没有某个合法 public signal：

```text
明确列出缺失信息
```

不要笼统写“信息不足”。

---

# 27. Representation Difficulty

对 relational feature：

```text
LOW
MEDIUM
HIGH
```

考虑：

```text
跨玩家比较
排序
max/min
跨轮 sequence
多字段条件
```

---

# 28. Candidate Observation v3 Features

仅设计，不正式实现 schema。

候选：

```text
RELATIVE_PRODUCTION_ADVANTAGE
RELATIVE_TRADE_ADVANTAGE
RELATIVE_SHIPPING_ADVANTAGE

NEXT_ROUND_POSITION
NEXT_ROUND_ROLE_CONTROL_RISK

ROLE_BENEFICIARY_GAP

PUBLIC_THREAT_RANK
PUBLIC_THREAT_GAP

PRODUCTION_HANDOFF_RISK
PRODUCTION_WINDOW_URGENCY

GOODS_EXIT_SAFETY

ENDGAME_LEADER_GAP
ENDGAME_TRIGGER_CONTROL
```

---

# 29. Observation v3 Admission Rule

新 feature 必须：

```text
public-info safe
deterministic
rule-consistent
明显降低 relational inference burden
关联高-impact error category
```

才：

```text
V3_CANDIDATE
```

否则：

```text
DO NOT ADD
```

---

# 30. No Hidden Features

绝不能加入：

```text
hidden plantation order
future RNG
opponent secret VP
```

---

# 31. Model Capacity Audit

当前：

```text
128-128 ReLU
```

本阶段不改模型。

只判断：

```text
MODEL_CAPACITY_LIKELY_SUFFICIENT
MODEL_CAPACITY_QUESTIONABLE
INSUFFICIENT EVIDENCE
```

依据：

```text
input dimensionality
relation burden
error structure
optional probe evidence
```

---

# 32. Optional Simple Probes

若成本低，可用 frozen data 训练 diagnostic-only：

```text
linear/logistic probe
small MLP probe
```

预测：

```text
public strongest threat
role-beneficiary winner
next-round role-control risk
```

输入：

```text
Observation v2
```

这些 probes：

```text
绝不能进入 PPO
```

---

# 33. Optional Hidden Representation Probe

若无需大改代码：

```text
读取 D0 / StageF2 / StageF4 hidden activations
```

测试：

```text
threat ranking
next-round position
role beneficiary
```

是否可分离。

如果实现代价高：

```text
跳过，不阻塞 Stage F.5
```

---

# 34. Credit Assignment Audit

每个高 impact divergence 记录：

```text
decision round
first measurable consequence round
major outcome consequence round
```

定义：

```text
CREDIT_DELAY
```

---

# 35. Credit Delay Distribution

统计：

```text
1 round
2 rounds
3–4 rounds
5+ rounds
terminal-only
```

分别对主要 error category。

如果大量高-impact errors：

```text
5+ rounds / terminal-only
```

则：

```text
long-horizon credit assignment
```

可能是关键瓶颈。

---

# 36. Reward / Auxiliary Recommendation

本阶段禁止实现 reward 改动。

最终只能建议：

```text
KEEP terminal_rank only
TEST auxiliary objective
TEST representation features first
TEST dense reward experiment
INSUFFICIENT EVIDENCE
```

其中：

```text
TEST dense reward experiment
```

门槛最高。

---

# 37. Dense Reward Admission Rule

只有：

```text
高频 + 高 impact error
AND
Observation 信息充分
AND
主要瓶颈明显是 long credit delay
```

才允许建议：

```text
考虑 dense / auxiliary credit experiment
```

禁止因为：

```text
production ↓
```

就直接提出：

```text
reward production
```

---

# 38. Role-Transition Attribution

重点：

```text
Mayor → Craftsman
Craftsman → Trader
Craftsman → Captain
Trader → Builder
Captain → Builder
current round → next Governor first role
```

比较：

```text
D0
StageF2
StageF4
```

---

# 39. Production → Conversion Sequence

构建：

```text
production event
→ goods created
→ Trader opportunity
→ Captain opportunity
→ actual conversion
→ leftovers
```

比较 learner。

---

# 40. Mayor Activation Attribution

记录：

```text
Mayor caller
own colonists gained
opponent colonists gained
who activates luxury production
who activates Factory
who activates important buildings
```

判断：

> StageF2/F4 是否更常通过 Mayor 帮助对手激活关键引擎？

---

# 41. Builder Attribution

记录：

```text
own useful affordable build
strongest opponent useful affordable build
quarry discount
city-space pressure
endgame trigger
```

---

# 42. Trader Attribution

记录：

```text
Trading House state
own legal sale
opponent legal sales
luxury monopoly
Office / market effects
market reset potential
```

---

# 43. Captain Attribution

记录：

```text
legal shipments
ship capacity
goods exclusivity
Wharf
Warehouse
shipping VP
opponent denial
```

---

# 44. Endgame Attribution

最后 3 rounds：

```text
CORRECT_ACCELERATION
WRONG_ACCELERATION
CORRECT_DELAY
WRONG_DELAY
AMBIGUOUS
```

尽量用 paired continuation 支持。

---

# 45. Ecology-Specific Error Lift

计算：

```text
mixed-table error frequency
-
control ecology error frequency
```

Controls：

```text
D0³
SSS
Expert triple
```

输出：

```text
ERROR_LIFT
```

---

# 46. Learner-Specific Error Lift

计算：

```text
StageF2 - D0
StageF4_1.325 - D0
StageF4_1.400 - D0
```

找：

```text
learner-specific failure patterns
```

---

# 47. High-Confidence Root Cause

只有同时满足：

```text
1. frequency elevated
2. paired outcome effect negative
3. CI / repeated evidence supports direction
4. ecology-specific or learner-specific pattern
```

才标：

```text
HIGH-CONFIDENCE ROOT CAUSE
```

否则：

```text
PARTIAL
NOT ESTABLISHED
```

---

# 48. Root Cause Ranking

最终输出：

```text
ROOT_CAUSE_1
ROOT_CAUSE_2
ROOT_CAUSE_3
...
```

每项：

```text
frequency
impact
confidence
observation sufficiency
credit delay
recommended intervention
```

---

# 49. Intervention Matrix

可选 intervention：

```text
CURRICULUM
OBSERVATION_V3
MODEL_ARCHITECTURE
AUXILIARY_OBJECTIVE
REWARD_EXPERIMENT
HEURISTIC_DIAGNOSTIC_ONLY
NO_ACTION
```

本阶段只推荐，不执行。

---

# 50. Observation v3 Decision

最终三选一：

```text
BUILD OBSERVATION V3 PROTOTYPE
DO NOT BUILD OBSERVATION V3
INSUFFICIENT EVIDENCE
```

如果 BUILD：

必须给：

```text
exact candidate features
public-info proof
targeted error categories
future ablation plan
```

---

# 51. Model Decision

最终：

```text
KEEP 128-128 MLP
TEST LARGER MLP
TEST RELATIONAL ARCHITECTURE
INSUFFICIENT EVIDENCE
```

不要因为失败就自动加网络。

---

# 52. Reward / Auxiliary Decision

最终：

```text
KEEP terminal_rank only
TEST AUXILIARY OBJECTIVE
TEST DENSE REWARD EXPERIMENT
INSUFFICIENT EVIDENCE
```

---

# 53. Curriculum Decision

最终：

```text
KEEP CURRENT CURRICULUM
REVISE CURRICULUM
STOP CURRICULUM TUNING FOR NOW
```

Stage F.4 targeted curriculum 已失败，
所以如果证据指向 representation / credit assignment：

```text
优先 STOP CURRICULUM TUNING FOR NOW
```

---

# 54. No Automatic Next Training

即使结论非常清楚：

```text
不要自动启动 F.6
```

只输出：

```text
NEXT EXPERIMENT RECOMMENDATION
```

---

# 55. Statistical Requirements

至少：

```text
500 bootstrap replicates
95% CI
```

用于：

```text
error impact
counterfactual comparison
ecology error lift
learner error lift
```

样本不足：

```text
NOT ESTABLISHED
```

---

# 56. Battle Reports

全部：

```text
LOCAL ONLY
GIT IGNORED
```

目录：

```text
runs/game_reports/stage_f5/
```

重点：

```text
Top D01 case
Top D03 case
Top D04 case
Top D06 case
Top D09 case
Top endgame case
```

---

# 57. Diagnostic Artifacts

建议：

```text
runs/strategy_diagnostics/stage_f5/
├── divergence_library/
├── counterfactual_rollouts/
├── error_taxonomy/
├── observation_audit/
├── credit_assignment/
├── role_transitions/
├── ecology_comparison/
├── probes/
└── report_inputs/
```

全部 Git ignored。

---

# 58. Determinism

Fixed state：

```text
same serialized state
same policy
same seed
→ same action
```

Counterfactual：

```text
same state
same forced action
same continuation seed
→ same continuation
```

---

# 59. Public-Info Audit

所有 diagnostics：

```text
public / rules-visible only
```

禁止：

```text
secret VP
hidden plantation order
future RNG
```

---

# 60. Required Tests

至少：

```text
D0 load
StageF2 load
StageF4 1.325 load
StageF4 1.400 load

divergence collection
public-state equality
action disagreement

D01–D12 taxonomy
multi-label attribution
confidence labeling

forced-action counterfactual rollout
paired seeds
bootstrap

Observation v2 audit
public-info proof
representation difficulty

credit delay extraction
role transition extraction
production→conversion sequence
Mayor attribution
Builder attribution
Trader attribution
Captain attribution
endgame attribution

ecology-specific error lift
learner-specific error lift
root-cause ranking

hidden-info audit
determinism
replay
Git ignore
```

---

# 61. Full Validation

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
representative divergence replay
counterfactual replay
env benchmark
```

本阶段：

```text
NO NEW PPO CHECKPOINT
```

---

# 62. Final Report

默认：

```text
reports/23_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_REPORT.md
```

创建前：

```text
检查 reports max + 1
```

不得覆盖旧报告。

---

# 63. Required Report Structure

至少：

```text
Executive Summary
Divergence Library
Error Taxonomy D01–D12
Counterfactual Rollouts
StageF4 Training Drift
Observation v2 Sufficiency Matrix
Observation v3 Candidate Features
Model Capacity Audit
Credit Assignment Audit
Role Transition Findings
Production / Trading Conversion
Threat / Beneficiary Findings
Endgame Attribution
Ecology-Specific Error Lift
Learner-Specific Error Lift
Root Cause Ranking
Intervention Matrix
Final Decisions
Validation
Git Handoff
```

---

# 64. Required Final Decisions

必须明确：

## Observation

```text
BUILD OBSERVATION V3 PROTOTYPE
DO NOT BUILD OBSERVATION V3
INSUFFICIENT EVIDENCE
```

## Model

```text
KEEP 128-128 MLP
TEST LARGER MLP
TEST RELATIONAL ARCHITECTURE
INSUFFICIENT EVIDENCE
```

## Reward / Auxiliary

```text
KEEP terminal_rank only
TEST AUXILIARY OBJECTIVE
TEST DENSE REWARD EXPERIMENT
INSUFFICIENT EVIDENCE
```

## Curriculum

```text
KEEP CURRENT CURRICULUM
REVISE CURRICULUM
STOP CURRICULUM TUNING FOR NOW
```

---

# 65. Git Commit Strategy

建议：

```text
1. feat: add Stage F5 decision-attribution pipeline
2. feat: add observation and credit-assignment diagnostics
3. test: validate Stage F5 counterfactual replay
4. docs: record Stage F5 attribution report
```

普通 push：

```text
origin/analysis/stage-f5-mixed-table-decision-attribution
```

禁止：

```text
merge
tag
force push
```

---

# 66. Final Response Format

```text
Branch:

Commits:

Push status:


STAGE F.5

PPO training:
NO

Official Champion:
D0


DIVERGENCE LIBRARY

Total states:

Mixed-table states:

Control states:

D0 vs StageF2 disagreements:

D0 vs StageF4_1.325 disagreements:

D0 vs StageF4_1.400 disagreements:


TOP ERROR CATEGORIES

D01 Role Beneficiary:
frequency / impact / confidence

D02 Threat Target:
...

D03 Production Timing:
...

D04 Trade Timing:
...

D05 Captain Conversion:
...

D06 Mayor Activation:
...

D07 Endgame Acceleration:
...

D08 Endgame Delay:
...

D09 Next-Round Control:
...

D10 Economic Conversion:
...

D11 Overbuild/Understaff:
...

D12 Unknown:
...


COUNTERFACTUAL

States:

Rollouts:

Mean rank effect:

Mean margin effect:

95% CI:


STAGE F4 TRAINING DRIFT

1.325M vs 1.400M:

Errors amplified:

Errors reduced:


OBSERVATION V2 AUDIT

Explicitly sufficient:

Relationally sufficient:

Missing signals:

Ambiguous:


OBSERVATION V3 DECISION

BUILD / DO NOT BUILD / INSUFFICIENT EVIDENCE

Candidate features:
...


MODEL DECISION

KEEP 128-128 MLP
/
TEST LARGER MLP
/
TEST RELATIONAL ARCHITECTURE
/
INSUFFICIENT EVIDENCE


CREDIT ASSIGNMENT

1-round:

2-round:

3–4 rounds:

5+ rounds:

terminal-only:

Conclusion:


REWARD / AUXILIARY DECISION

KEEP terminal_rank only
/
TEST AUXILIARY OBJECTIVE
/
TEST DENSE REWARD EXPERIMENT
/
INSUFFICIENT EVIDENCE


CURRICULUM DECISION

KEEP CURRENT CURRICULUM
/
REVISE CURRICULUM
/
STOP CURRICULUM TUNING FOR NOW


ROOT CAUSE RANKING

#1:
...

#2:
...

#3:
...


NEXT EXPERIMENT RECOMMENDATION:


VALIDATION

pytest:

Ruff:

mypy:

compileall:

Random rollout:

Replay:

Counterfactual replay:

Benchmark:


Battle reports:
LOCAL ONLY / GIT IGNORED

Prompt:
prompts/20_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_REPORT.md

Official Champion:
D0
```

---

# 67. Final Principle

Stage F.5 不再问：

```text
“要不要再多训练一点？”
```

而是问：

```text
在哪个 public state
D0 做了什么
StageF2/F4 做了什么

不同动作之后
结果差多少

错误属于：
角色收益
威胁目标
生产
交易
航运
Mayor
next-round control
endgame
还是其他
```

只有知道：

```text
错误发生在哪里
Observation 是否已经包含必要信息
错误后果需要几轮才显现
```

才能决定下一步是：

```text
Observation v3
更强/更关系化的模型
Auxiliary objective
Reward experiment
还是继续 curriculum
```

在 Stage F.5 结束前：

```text
不要加 PPO steps
不要再调 curriculum 试试看
不要为了产生新 champion 训练
```

Official Champion 始终：

```text
D0
```
