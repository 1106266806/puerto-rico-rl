# 26_STAGE_F8_POST_F7_DECISION_ROUTER_AND_NEXT_EXPERIMENT_PROMPT.md

# Stage F.8 — Post-F7 Decision Router and Next-Experiment Protocol
## Read F7 Final Evidence First × Outcome A/B/C/D Routing × NO BLIND TRAINING

---

# 0. Mission

执行：

```text
Stage F.8 — Post-F7 Decision Router
```

本 Prompt 不预设 V3 成功，也不预设 V3 失败。

Stage F.7 Final 的核心实验是：

```text
D0 + Observation V2
vs
D0 + Observation V3(R2+R3+R4)
```

且：

```text
same parent
same terminal_rank reward
same 128-128 network
same optimizer
same curriculum
same seeds
same training budget
```

唯一核心变量是 observation representation。

Stage F.8 必须先读取 F7 Final report，根据真实 Outcome A/B/C/D 决定下一条路线。

默认：

```text
PPO training = NO
PPO update = NO
New checkpoint = NO
Promotion action = NO
```

---

# 1. Required Inputs

必须读取：

```text
AGENTS.md

prompts/22_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_PROMPT.md
prompts/23_STAGE_F7_CONTINUATION_AFTER_PROCESS_GATE_PROMPT.md
prompts/24_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_PROMPT.md
prompts/25_STAGE_F7_FINAL_CONTINUATION_V2_VS_V3_PPO_TRAINING_PROMPT.md

reports/27_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_REPORT.md
```

然后寻找：

```text
reports/*STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_FINAL_REPORT.md
```

预期可能为：

```text
reports/28_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_FINAL_REPORT.md
```

但必须按实际 reports max / 文件名确认。

---

# 2. Missing / Incomplete F7 Gate

如果找不到 F7 Final report：

```text
STOP
F8_BLOCKED_MISSING_F7_FINAL_REPORT
```

如果 report 存在但显示：

```text
V2 PPO 未完成
V3 PPO 未完成
任一 arm 未达到授权 budget
M1–M13 未完成
Representation Gate 未真正评估
```

则：

```text
STOP
F8_BLOCKED_F7_INCOMPLETE
```

不得继续 F8。

---

# 3. Extract Required F7 Fields

从 Final Report 明确提取：

```text
Outcome = A / B / C / D

Representation Decision =
SUPPORTED / NOT ESTABLISHED / REJECTED

Representation Gate =
PASS / FAIL

Absolute Strength Gate =
PASS / FAIL / NOT RUN

Promotion =
PROMOTE / DO NOT PROMOTE

Official Champion after F7

V3 best step/path/SHA
Matched V2 step/path/SHA
D0 path/SHA
```

同时读取：

```text
M1–M13
H1–H13 if run
V3-vs-V2 deltas
V3-vs-D0 deltas
V3 feature usage
training health
conversion diagnostics
learning curves
```

---

# 4. Outcome Router

主分支：

```text
A = V3 > V2 and V3 > D0; promotion passed
B = V3 > V2 but V3 did not pass D0 promotion
C = V3 approximately equal to V2
D = V3 worse than V2
```

不得混淆不同分支。

---

# 5. Branch A — V3 Promoted

进入条件：

```text
Outcome = A
Representation Gate = PASS
Absolute Strength Gate = PASS
Promotion = PROMOTE
```

目标：

```text
Post-Promotion Robustness & Champion Qualification
```

不是立即继续训练更多 V3。

冻结并记录新 champion：

```text
checkpoint
step
SHA-256
observation candidate version
input dims
R2/R3/R4 registry hash
128-128 architecture
terminal_rank reward
training lineage
```

建议命名：

```text
V3-C0
```

D0 保留为 historical protected champion。

---

# 6. Branch A — Fresh Robustness Holdout

使用 fresh disjoint seeds，balanced seats。

至少：

```text
RRR
SSS
ABC
D0³
Expert triple

S_OLD + SLD + QB
S_NEW + SLD + QB

S_OLD + QB + HHE
S_NEW + QB + HHE

S_OLD + SLD + HHE
S_NEW + SLD + HHE
```

若 fresh robustness 出现重大 collapse：

```text
PROMOTION_SUSPENDED
```

否则：

```text
V3_CHAMPION_CONFIRMED
```

本分支默认 NO NEW PPO。

---

# 7. Branch B — Representation Supported, Not Champion

进入条件：

```text
Outcome = B
Representation Decision = SUPPORTED
Promotion = DO NOT PROMOTE
```

正确解释：

```text
V3 > matched V2
```

说明 R2/R3/R4 frozen-probe advantage 已经转移到 PPO learning。

但：

```text
V3 尚未超过 D0 promotion gates
```

因此保留：

```text
V3 as supported research representation
D0 as official champion
```

---

# 8. Branch B — Diagnose Remaining Deficits

按 ecology 找出 V3 vs D0 的 Top 5 remaining deficits：

```text
Random
Strategic OLD
Strategic NEW
Mixed Strategic+Expert
Expert-only
Historical anchors
Endgame/conversion
```

排序依据：

```text
first-place effect
avg-rank effect
score-margin effect
bootstrap confidence
```

---

# 9. Branch B — Training Curve Classification

读取：

```text
1.325M
1.350M
1.375M
1.400M
```

分类：

```text
UNDERTRAINED
PLATEAUED
OVERTRAINING_DRIFT
MIXED
INSUFFICIENT
```

若一直改善到 1.400M 且 retention 稳定：

```text
可推荐 B1_V3_BUDGET_EXTENSION
```

若 plateau：

```text
不要盲目加 steps
推荐 capacity / credit diagnosis
```

若早期最好、后期变差：

```text
推荐 overtraining / checkpoint-selection diagnosis
```

---

# 10. Branch B — Next Experiment Choice

三选一：

```text
B1_V3_BUDGET_EXTENSION
B2_V3_CAPACITY_DIAGNOSTIC
B3_V3_OVERTRAINING_DIAGNOSTIC
```

本 Prompt 只做选择，不执行新的 PPO extension。

---

# 11. Branch C — Frozen Probe Gain Did Not Transfer

进入条件：

```text
Outcome = C
Representation Decision = NOT ESTABLISHED
```

重点检查：

```text
R2/R3/R4 weight norms
R2/R3/R4 gradient norms
feature variance
critic/value error
policy entropy
KL
clip fraction
advantage mean/std/tails
mixed-table action divergence
```

分类：

```text
FEATURE_UNUSED
FEATURE_USED_NO_OUTCOME_GAIN
VALUE_BOTTLENECK
CREDIT_ASSIGNMENT_BOTTLENECK
CAPACITY_BOTTLENECK
OPTIMIZATION_INTERFERENCE
INSUFFICIENT
```

默认：

```text
NO LONG PPO
```

---

# 12. Branch C — Interpretation

如果：

```text
feature variance 正常
但新权重/梯度长期近零
```

则：

```text
FEATURE_UNUSED
```

优先研究 learning dynamics / scale / optimization。

如果：

```text
features clearly active
但 V3 ≈ V2
```

则：

```text
representation readability 不是主要剩余瓶颈
```

优先研究：

```text
critic
credit assignment
capacity
```

---

# 13. Branch D — V3 Worse Than V2

进入条件：

```text
Outcome = D
Representation Decision = REJECTED
```

处理：

```text
D0 remains champion
V2 remains formal observation baseline
V3 candidate rejected for PPO use
```

保留所有 F6/F7 artifacts，不删除历史证据。

---

# 14. Branch D — Interference Diagnosis

重点检查：

```text
new feature gradient growth
new feature weight growth
feature covariance/redundancy
critic degradation
entropy
KL
clip fraction
early-vs-late drift
```

分类：

```text
REDUNDANCY_INTERFERENCE
SCALING_INTERFERENCE
CRITIC_INTERFERENCE
OPTIMIZATION_INTERFERENCE
OVERFIT_TO_RELATIONAL_PROXIES
INSUFFICIENT
```

禁止：

```text
直接换 seed 重跑
直接加更多 R features
直接扩大 network
```

---

# 15. Common Analysis — Training Health

无论 A/B/C/D，都比较 V2 vs V3：

```text
policy loss
value loss
entropy
KL
clip fraction
grad norm
explained variance if available
```

按：

```text
early
mid
late
```

阶段分析。

---

# 16. Common Analysis — Learning Curves

生成 local diagnostic：

```text
env step
vs
M1–M13 metrics
```

重点看：

```text
M7–M12
```

回答：

```text
V2/V3 从什么时候开始分离？
分离是否稳定？
是否后期反转？
```

---

# 17. Common Analysis — V3 Feature Usage

读取或 read-only 提取：

```text
R2 feature variance
R3 feature variance
R4 feature variance

new-column weight norms
new-column gradient norms
```

不得训练。

---

# 18. Common Analysis — Critic / Value Audit

对：

```text
D0
matched V2
V3 best
```

在固定 public replay states 上比较：

```text
value prediction
terminal-rank target
value error
calibration
```

按 ecology：

```text
controls
mixed OLD
mixed NEW
expert
```

---

# 19. Common Analysis — Advantage Diagnostics

若 rollout artifacts 存在，比较：

```text
advantage mean
advantage std
positive fraction
extreme tails
```

特别 stratify：

```text
high-|R2|
high-|R3|
high-|R4|
```

状态。

---

# 20. High-Signal Relational States

从 F6/F7 states 选择：

```text
high |R2|
high |R3|
high |R4|
```

比较：

```text
D0 action
matched V2 action
V3 action
probabilities
paired outcome evidence if available
```

目标：

```text
确认 V3 的变化是否发生在真正 relationally important states
```

---

# 21. No Human Strategy As Ground Truth

R2/R3/R4 是：

```text
public relational summaries
```

不是：

```text
optimal-action oracle
human truth
reward target
```

主要证据仍以：

```text
formal holdout
paired comparison
rank
margin
first-place
```

为准。

---

# 22. Reward Policy

默认：

```text
KEEP terminal_rank
```

只有 Branch B/C 诊断明确支持：

```text
representation active
但 critic/advantage/long-horizon credit 显著受限
```

才允许建议：

```text
TEST AUXILIARY OBJECTIVE NEXT
```

本 Prompt 不实现 auxiliary 或 dense reward。

---

# 23. Network Policy

默认：

```text
KEEP 128-128
```

只有有明确 capacity evidence 才建议：

```text
TEST LARGER MLP NEXT
```

或：

```text
TEST RELATIONAL ARCHITECTURE NEXT
```

不能只因为结果不好就扩大网络。

---

# 24. Curriculum Policy

继续：

```text
STOP CURRICULUM TUNING FOR NOW
```

除非 F7 明确出现 sample-accounting failure，否则不要重新调 opponent share。

---

# 25. Required Root-Cause Ranking

给出：

```text
Top 5 next bottlenecks
```

每项包含：

```text
Evidence
Confidence
Affected ecologies
V2/V3 pattern
Recommended intervention
What NOT to conclude
```

---

# 26. Select Exactly One Next Experiment

必须从下面选择一个：

```text
A_ROBUSTNESS
B1_V3_BUDGET_EXTENSION
B2_V3_CAPACITY_DIAGNOSTIC
B3_V3_OVERTRAINING_DIAGNOSTIC
C_VALUE_CREDIT_DIAGNOSTIC
C_FEATURE_OPTIMIZATION_DIAGNOSTIC
D_V3_INTERFERENCE_DIAGNOSTIC
INSUFFICIENT
```

不得同时授权多个长训练实验。

---

# 27. Training Boundary

Stage F.8 默认：

```text
NO PPO TRAINING
```

即使选择：

```text
B1_V3_BUDGET_EXTENSION
```

也只做：

```text
DESIGN / AUTHORIZATION DECISION
```

真正 extension 留给 Prompt 27。

---

# 28. Artifacts

建议：

```text
runs/strategy_diagnostics/stage_f8/
├── f7_summary/
├── learning_curves/
├── feature_usage/
├── critic/
├── advantage/
├── high_signal_states/
├── ecology_deltas/
└── decision_matrix/
```

全部 Git ignored。

---

# 29. Tests

若新增分析代码，至少：

```text
F7 report parser
Outcome A/B/C/D parser
missing-report gate
incomplete-F7 gate
checkpoint SHA validation
feature-usage extraction
critic metrics
learning-curve extraction
high-signal-state stratification
decision-router logic
```

---

# 30. Validation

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

如果未修改 observation/core/runtime：

```text
RandomBot 1000 可以继承最近 PASS
```

若动过 runtime：

```text
必须重跑
```

---

# 31. Git

建议 branch：

```text
analysis/stage-f8-post-f7-decision-router
```

建议 commits：

```text
1. feat: add Stage F8 post-F7 diagnostic router
2. feat: add F7 learning and feature-usage analysis
3. test: validate Stage F8 outcome routing
4. docs: record Stage F8 decision report
```

普通 push。

禁止：

```text
merge
tag
force push
```

---

# 32. Report

默认：

```text
reports/29_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md
```

创建前：

```text
检查 reports max + 1
```

不得覆盖历史 report。

---

# 33. Required Report Structure

至少：

```text
Executive Decision
F7 Completion Gate
F7 Final Outcome
Representation Result
Promotion Result
Official Champion
Learning Curves
V2 vs V3 Ecology Breakdown
V3 vs D0 Ecology Breakdown
V3 Feature Usage
Critic / Value Audit
Advantage Diagnostics
High-Signal R2/R3/R4 States
Branch A/B/C/D Analysis
Root-Cause Ranking
Reward Recommendation
Model Recommendation
Curriculum Recommendation
Selected Next Experiment
What Not To Conclude
Validation
Git Handoff
```

---

# 34. Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.8

F7 final report found:
YES / NO

F7 complete:
YES / NO

If NO:
STOP REASON:


F7 OUTCOME

Outcome:
A / B / C / D

Representation decision:

Representation Gate:

Absolute Strength Gate:

Promotion:

Official Champion:


CHECKPOINTS

D0:

Matched V2:

V3 best:

V3 SHA:


LEARNING CURVE

V2 trend:

V3 trend:

V3 classification:
UNDERTRAINED
/
PLATEAUED
/
OVERTRAINING_DRIFT
/
MIXED
/
INSUFFICIENT


V3 FEATURE USAGE

R2:

R3:

R4:

Overall:
ACTIVE
/
UNUSED
/
DEGENERATE
/
MIXED


VALUE / CRITIC

V2:

V3:

Main finding:


ADVANTAGE

V2:

V3:

Main finding:


TOP REMAINING DEFICITS

1.
2.
3.
4.
5.


BRANCH

A / B / C / D


ROOT-CAUSE RANKING

1.
2.
3.
4.
5.


OBSERVATION RECOMMENDATION

KEEP V3
/
KEEP V3 AS RESEARCH ONLY
/
RETURN TO V2
/
INSUFFICIENT


MODEL RECOMMENDATION

KEEP 128-128
/
TEST LARGER MLP NEXT
/
TEST RELATIONAL ARCHITECTURE NEXT
/
INSUFFICIENT


REWARD RECOMMENDATION

KEEP terminal_rank
/
TEST AUXILIARY OBJECTIVE NEXT
/
INSUFFICIENT


CURRICULUM RECOMMENDATION

STOP CURRICULUM TUNING
/
OTHER:


SELECTED NEXT EXPERIMENT

A_ROBUSTNESS
/
B1_V3_BUDGET_EXTENSION
/
B2_V3_CAPACITY_DIAGNOSTIC
/
B3_V3_OVERTRAINING_DIAGNOSTIC
/
C_VALUE_CREDIT_DIAGNOSTIC
/
C_FEATURE_OPTIMIZATION_DIAGNOSTIC
/
D_V3_INTERFERENCE_DIAGNOSTIC
/
INSUFFICIENT


PPO TRAINING IN F8

NO


VALIDATION

pytest:
Ruff:
mypy:
compileall:
Other:


Prompt:
prompts/26_STAGE_F8_POST_F7_DECISION_ROUTER_AND_NEXT_EXPERIMENT_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F8_POST_F7_DECISION_ROUTER_REPORT.md

NEXT PROMPT RECOMMENDATION:
```

---

# 35. Final Principle

Stage F.8 的任务不是：

```text
继续机械地加 PPO steps
```

而是：

> 根据真正的 F7 Outcome A/B/C/D，选择下一条有证据支持的研究路线。

如果 A：

```text
先确认新 champion robustness
```

如果 B：

```text
V3 representation 已被支持
诊断为什么仍没超过 D0
```

如果 C：

```text
frozen-probe readability 没转成 policy gain
优先检查 critic / credit / optimization
```

如果 D：

```text
当前 V3 PPO candidate 应拒绝
优先诊断 feature interference
```

无论哪一种：

```text
Stage F.8 不盲目训练。
```
