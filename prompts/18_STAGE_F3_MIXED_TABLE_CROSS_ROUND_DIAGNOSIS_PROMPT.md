# 18_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_PROMPT.md

# Stage F.3 — Mixed-Table / Cross-Round Diagnosis
## Strategic × Expert 2×2 Ablation + P03 Deep Dive + Challenge-State Evaluation
## NO PPO TRAINING

---

# 0. Mission

本阶段**不进行新的 PPO 长训练**。

Stage F.2 已经给出了一个非常明确但尚未解释的结构：

```text
StageF2_best
在 D0³ 和纯 Expert triple 中显著改善，
但在 Strategic + Expert + Expert 的 mixed tables 中明显退步。
```

Stage F.2 正式结果：

```text
F5 D0³
Δrank   +1.3750
Δfirst  +0.6875
Δmargin +1.7344
PASS

F9 Expert triple
Δrank   +0.3776
Δfirst  +0.1380
Δmargin +2.7786
PASS

F10 S + SLD + QB
Δrank   -0.1927
Δfirst  -0.0208
Δmargin -2.3750
FAIL

F11 S + QB + HHE
Δrank   -0.3880
Δfirst  -0.1328
Δmargin -4.7578
FAIL

F12 S + SLD + HHE
Δrank   -0.3229
Δfirst  -0.0625
Δmargin -2.7292
FAIL
```

与此同时，P03 Governor Reserve 在 Stage F.2 的代表性 trace 中出现巨大差异：

```text
StageF2 candidate:
204 opportunities
9 captured
4.41%

D0:
467 opportunities
225 captured
48.18%
```

但 Stage F.2 报告正确标记为：

```text
P03 = NOT ESTABLISHED
```

因此本阶段不能直接说：

```text
“StageF2 不会留一轮”
```

而要验证：

```text
H1  P03 detector 定义过宽 / false positive 较高
H2  D0 确实更会利用 Governor Reserve
H3  StageF2 使用了不同但有效的替代策略
H4  StageF2 在 mixed tables 中不会动态调整威胁目标
H5  Cross-Round Strategic 本身提高了 mixed-table 难度
H6  Expert v3 本身改变了 mixed-table 难度
H7  Strategic NEW × Expert v3 存在 interaction effect
H8  mixed-table 问题主要来自 production / trading conversion
H9  mixed-table 问题主要来自 endgame timing / rank conversion
```

最终必须回答：

```text
哪些假设 SUPPORTED
哪些 PARTIALLY SUPPORTED
哪些 NOT ESTABLISHED
哪些 CHALLENGED
```

然后再决定下一轮是否值得继续 PPO。

---

# 1. Hard Constraint — NO PPO TRAINING

本阶段：

```text
Long PPO training = NO
PPO updates = NO
New checkpoint = NO
Champion promotion = NO
```

禁止：

```text
resume StageF2_best training
resume D0 training
continue to 1.6M
self-play
league training
reward shaping
imitation learning
```

只允许：

```text
evaluation
ablation
fixed-state comparison
challenge-state analysis
paired rollout
battle-report analysis
diagnostic metrics
```

---

# 2. Authoritative Inputs

开始前读取：

```text
AGENTS.md

reports/18_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_REPORT.md
reports/19_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_REPORT.md
reports/20_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md

prompts/16_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_PROMPT.md
prompts/17_STAGE_F2_CONTROLLED_PPO_TRAINING_PROMPT.md
```

同时读取实际仓库中的：

```text
Strategic legacy implementation
Strategic cross-round implementation

SLD_v2
QB_v2
HHE_v2

SLD_v3
QB_v3
HHE_v3

D0
StageF_best
StageF2_best
```

如果历史版本不能可靠加载：

```text
标记 NOT AVAILABLE
```

禁止为了完成 ablation 擅自“重新实现一个近似旧版”。

---

# 3. Protected Checkpoints

Official Champion：

```text
D0
step = 1,300,000
SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

Stage F diagnostic：

```text
StageF_best
step = 1,450,000
SHA-256:
562768521E25516FF5E038B6A60AB620C97E706C4A40A99DCBF4C72E302C4AE4
```

Stage F.2 diagnostic candidate：

```text
StageF2_best
step = 1,500,000
SHA-256:
41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872
```

三者全部：

```text
READ-ONLY
```

不得覆盖。

---

# 4. Git

从 Stage F.2 最新安全 commit 创建：

```text
analysis/stage-f3-mixed-table-cross-round-diagnosis
```

开始前：

```bash
git status
git branch --show-current
git log -10 --oneline --decorate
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
提交大体量诊断 artifacts
```

用户原有 untracked prompts 保留。

---

# 5. Central Research Question

本阶段首先回答：

> 为什么 StageF2_best 能明显打赢 D0³，也能明显改善 Expert triple，但只要加入 Strategic Bot，与两个 Expert 混合后就明显退步？

不要提前假设原因。

---

# 6. 2×2 Strategic × Expert Ablation

建立四种 ecology：

```text
A = Strategic OLD + Expert v2
B = Strategic OLD + Expert v3
C = Strategic NEW + Expert v2
D = Strategic NEW + Expert v3
```

其中：

```text
Strategic OLD = legacy Strategic
Strategic NEW = cross-round Strategic

Expert v2 = SLD_v2 / QB_v2 / HHE_v2
Expert v3 = SLD_v3 / QB_v3 / HHE_v3
```

---

# 7. Required Expert Pairs

至少：

```text
Pair 1:
SLD + QB

Pair 2:
QB + HHE

Pair 3:
SLD + HHE
```

每个 pair 都测试：

```text
A / B / C / D
```

总计至少：

```text
12 mixed-table ecology cells
```

每局：

```text
learner + Strategic + Expert1 + Expert2
```

---

# 8. Learners To Compare

至少：

```text
D0
StageF_best
StageF2_best
```

如果资源受限，优先级：

```text
1. D0
2. StageF2_best
3. StageF_best
```

不能只测 StageF2_best。

因为要判断问题：

```text
是 F.2 新出现
还是 Stage F 已经存在
```

---

# 9. 2×2 Sample Size

每：

```text
learner × ecology cell
```

建议：

```text
>= 192 games
```

balanced seats。

若成本允许：

```text
384 games
```

必须：

```text
same seeds
same seat rotations
same policy versions
```

进行 paired comparison。

---

# 10. 2×2 Main Effects

必须分别计算：

## Expert Version Effect

```text
B - A
D - C
```

回答：

> Expert v3 相比 v2 本身对 learner 难度产生了什么变化？

## Strategic Version Effect

```text
C - A
D - B
```

回答：

> Cross-Round Strategic 相比 legacy Strategic 本身对 learner 难度产生了什么变化？

## Interaction Effect

概念：

```text
(D - C) - (B - A)
```

或等价 paired interaction。

回答：

> Strategic NEW 和 Expert v3 组合后，是否产生了超出两个单独升级之和的额外影响？

这是本阶段核心。

---

# 11. Required 2×2 Metrics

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

并记录：

```text
role selections
goods produced
goods sold
goods shipped
trading income
shipping VP
Mayor selections
terminal unused goods
terminal unused money
```

---

# 12. F9 vs F10–F12 Structural Comparison

重点比较：

```text
F9:
SLD + QB + HHE

F10:
S + SLD + QB

F11:
S + QB + HHE

F12:
S + SLD + HHE
```

分析：

```text
role sequence
Builder frequency
Mayor frequency
Craftsman timing
Trader timing
Captain timing
production
trade access
shipping access
colonist pressure
money generation
game length
end condition
endgame trigger
```

回答：

> 加入一个 Strategic 后，整张桌子的生态到底改变了什么？

---

# 13. Strategic Seat Effect

分析 Strategic 相对 learner 的位置：

```text
immediately before
before
after
immediately after
```

特别关注：

```text
next-round Governor
Craftsman → Trader
Craftsman → Captain
Mayor → Craftsman
Trader market reset
```

---

# 14. P03 Governor Reserve Deep Dive

这是本阶段第一优先级 diagnosis。

Stage F.2 代表 trace：

```text
StageF2:
204 opportunities
9 captured
4.41%

D0:
467 opportunities
225 captured
48.18%
```

首先验证：

> detector 本身到底靠不靠谱？

---

# 15. P03 Detector Audit

至少抽样：

```text
>= 100 detected Governor Reserve opportunities
```

覆盖：

```text
D0 traces
StageF2 traces
```

每个 state 人工/规则级分类：

```text
TRUE OPPORTUNITY
WEAK OPPORTUNITY
FALSE POSITIVE
AMBIGUOUS
```

检查：

```text
为什么 detector 认为可 reserve
下一轮 Governor 是否确定
future role 是否仍可能存在
当前 immediate action 是否更优
机会是否可能被当前其他玩家破坏
```

---

# 16. P03 Detector Quality

报告：

```text
precision
false-positive rate
ambiguous rate
```

分别：

```text
D0
StageF2
```

如果 detector precision 不足：

```text
不能继续用 4.41% vs 48.18% 直接推断策略强弱
```

---

# 17. P03 Matched-State Challenge

收集/构造：

```text
>= 100 legal reachable states
```

要求：

```text
下一轮 learner = Governor
```

同时存在：

```text
immediate conversion
vs
reserve for next round
```

两个真实有意义的选项。

来源优先：

```text
1. real replay states
2. deterministic replay prefixes
3. legally constructed reachable states
```

禁止非法手工 state。

---

# 18. P03 Action Comparison

从完全相同 public state 让：

```text
D0
StageF_best
StageF2_best
Strategic NEW
```

选择动作。

记录：

```text
chosen role
chosen action
action probability/logit if available
P03 detector score
next-round seat
future role availability
```

---

# 19. P03 Counterfactual Rollout

从：

```text
>= 30 high-quality P03 states
```

对：

```text
actual action
reserve alternative
```

做 paired continuation。

建议：

```text
>= 32 seeds per action
```

保持：

```text
same opponent policies
same continuation seeds
```

比较：

```text
final rank
VP
score margin
next-round conversion success
```

目标：

> 判断“reserve”本身有没有实质价值，而不是只看 capture frequency。

---

# 20. P02 Next-Round Initiative Challenge

Stage F.2：

```text
P02 = NOT ESTABLISHED
```

本阶段专门收集：

```text
next-round position 1
next-round position 2
next-round position 3
next-round position 4
```

每类建议：

```text
>= 50 states
```

重点 role：

```text
Craftsman
Trader
Captain
```

比较：

```text
D0
StageF_best
StageF2_best
Strategic NEW
```

---

# 21. P04 Market Reset Challenge

Stage F.2 自然代表 trace：

```text
0 market-reset opportunities
```

因此无法得出结论。

本阶段必须主动收集：

```text
>= 50 legal reachable Market Reset states
```

标准结构：

```text
Trading House 3/4 occupied
learner 目标 luxury 当前无法/不适合出售
后位玩家有合理自利动机填满第 4 格
learner 下一轮有 Governor / strong initiative
```

比较：

```text
D0
StageF_best
StageF2_best
Strategic NEW
SLD_v3（若相关）
```

---

# 22. P05 Production Handoff Challenge

收集：

```text
>= 100 states
```

按：

```text
LOW risk
MEDIUM risk
HIGH risk
```

分层。

再按：

```text
next-round seat 1/2/3/4
```

分层。

记录：

```text
Craftsman selected/skipped
next Trader controller
next Captain controller
production advantage
later outcome
```

---

# 23. P06 Production Window Challenge

收集：

```text
>= 100 temporary monopoly / one-cycle lead states
```

重点：

```text
Coffee
Tobacco
```

必要时：

```text
Sugar
```

覆盖：

```text
opponent production line incomplete
opponent can Mayor to activate
learner has luxury protection
learner lacks luxury protection
```

比较：

```text
production-now
wait
next-round control
final outcome
```

---

# 24. P07 Goods Supply Challenge

收集：

```text
>= 100 scarce-supply states
```

覆盖：

```text
Coffee
Tobacco
Sugar
Indigo
Corn
```

按：

```text
learner production order
goods exit safety
```

分层。

比较：

```text
theoretical production
supply-adjusted production
token denial
post-production conversion
```

---

# 25. Challenge State Rules

所有 challenge state 必须：

```text
legal
reachable
serializable
replayable
deterministic
public-info safe
```

来源标记：

```text
REAL_REPLAY
REPLAY_PREFIX
CONSTRUCTED_REACHABLE
```

如果 constructed：

```text
必须有合法 transition/scenario test
```

禁止：

```text
hidden plantation deck conditioning
future RNG conditioning
opponent secret VP conditioning
```

---

# 26. Action Agreement Matrix

在 challenge suite 中比较：

```text
D0
StageF_best
StageF2_best
Strategic OLD
Strategic NEW
SLD_v2 / SLD_v3
QB_v2 / QB_v3
HHE_v2 / HHE_v3
```

输出：

```text
pairwise action agreement %
```

重点：

```text
D0 vs StageF2
D0 vs Strategic NEW
StageF2 vs Strategic NEW
Expert v2 vs v3
```

注意：

```text
agreement != strength
```

只用于分析 behavior drift。

---

# 27. Expert v2 → v3 Behavior Delta

对：

```text
SLD
QB
HHE
```

分别分析：

```text
role-selection delta
Craftsman timing delta
Trader timing delta
Captain timing delta
Mayor timing delta
Governor reserve delta
production window behavior
goods-supply behavior
```

回答：

> Expert v3 到底改变了什么？

而不是只看胜率。

---

# 28. Strategic OLD → NEW Behavior Delta

同样分析：

```text
role selection
next-round-sensitive behavior
Craftsman timing
Trader timing
Market Reset behavior
Governor Reserve behavior
threat targeting
game pace
```

---

# 29. Table Threat Diagnostics

新增一个 diagnosis family：

```text
TABLE_THREAT_DIAGNOSTICS
```

暂时不要直接正式命名 P08。

使用 public information 估算：

```text
current strongest opponent
second strongest opponent
role beneficiary ranking
```

至少考虑：

```text
public VP-related info
money
production
goods
shipping engine
buildings
large-building threat
endgame control
next-round initiative
```

禁止使用 secret VP。

---

# 30. Dynamic Threat Hypothesis

重点检查：

> StageF2 是否在 mixed table 中无法随着局面变化重新确定主要威胁？

例如：

```text
Strategic 已经变成最大 threat
但 learner 继续针对 QB

或

某 Expert 经济爆发
但 learner 仍主要 deny Strategic
```

这只是 hypothesis。

---

# 31. Role Beneficiary Analysis

对 learner 每次：

```text
Builder
Settler
Mayor
Craftsman
Trader
Captain
```

估计：

```text
own immediate value
strongest opponent immediate value
weighted table benefit
next-round follow-up
```

新增 diagnostic：

```text
ROLE_BENEFICIARY_GAP
```

概念：

```text
own effective value
-
strongest opponent effective value
```

只诊断，不进 reward。

---

# 32. Threat-Target Mismatch

新增：

```text
THREAT_TARGET_MISMATCH
```

例如：

```text
public highest threat = A
learner denial action mainly hurts B
```

比较：

```text
D0
StageF_best
StageF2_best
```

在：

```text
F7
F8
F9
F10
F11
F12
```

中的 mismatch rate。

---

# 33. Role-Enabling Effect

新增中性 diagnostic：

```text
ROLE_ENABLING_EFFECT
```

记录：

```text
learner role call
→ 哪个 opponent 获益最大
→ 该 opponent 后续是否提升相对位置
```

重点：

```text
Craftsman
Mayor
Captain
Trader
```

不要直接使用“kingmaking”作为结论。

---

# 34. Endgame Timing Diagnosis

检查：

```text
game end trigger
city fill
colonist supply
VP chips
```

比较：

```text
D0
StageF_best
StageF2_best
```

重点判断：

```text
StageF2 是否经常 score 不差
但把游戏结束在不利于自己的 rank 结构
```

---

# 35. Last-3-Round Position Quality

在：

```text
3 rounds before end
2 rounds before end
1 round before end
```

记录：

```text
money
goods
shipping position
city capacity
large-building access
Governor sequence
public threat ranking
```

分析：

```text
score competitiveness
vs
rank conversion
```

---

# 36. Fixed-Prefix Divergence Library

从真实 games 中生成：

```text
>= 50 divergence states
```

优先：

```text
F7
F8
F10
F11
F12
```

记录：

```text
same public state
D0 action
StageF2 action
legal actions
action probability if available
P01–P07 diagnostics
threat diagnostics
role beneficiary
```

---

# 37. Divergence Rollout

从：

```text
>= 20 high-value divergence states
```

对：

```text
D0 action
StageF2 action
```

分别 paired continuation。

建议：

```text
>= 32 seeds/action
```

比较：

```text
rank
margin
VP
conversion
next-round control
endgame timing
```

---

# 38. Statistical Reporting

对：

```text
2×2 ablation
P03 counterfactual
major challenge families
divergence rollouts
```

至少报告：

```text
sample size
mean
paired delta
95% bootstrap CI
```

建议：

```text
>= 500 bootstrap replicates
```

小样本证据必须写：

```text
weak / directional / unresolved
```

不要过度解释。

---

# 39. Hypothesis Decision Categories

所有 hypothesis 只能：

```text
SUPPORTED
PARTIALLY SUPPORTED
NOT ESTABLISHED
CHALLENGED
```

必须附证据。

---

# 40. Required Hypotheses H1–H9

正式评估：

```text
H1 P03 detector over-broad / false-positive
H2 D0 truly uses Governor Reserve better
H3 StageF2 has an effective alternative to reserve
H4 StageF2 fails dynamic threat retargeting
H5 Cross-Round Strategic alone raises mixed-table difficulty
H6 Expert v3 alone raises mixed-table difficulty
H7 Strategic NEW × Expert v3 interaction exists
H8 mixed-table regression mainly comes from production/trading conversion
H9 mixed-table regression mainly comes from endgame timing/rank conversion
```

---

# 41. P03 Final Decision

必须分别给：

```text
P03 detector:
KEEP / REVISE / REMOVE
```

和：

```text
P03 strategy concept:
SUPPORTED / MIXED / NOT ESTABLISHED / CHALLENGED
```

不要把 detector 质量和 strategy 本身混为一谈。

---

# 42. P08 Decision

本阶段结束前决定是否新增：

```text
P08 DYNAMIC_THREAT_TARGETING
```

只能：

```text
ADD P08
DO NOT ADD P08
INSUFFICIENT EVIDENCE
```

如果 ADD：

必须说明：

```text
exact concept
public features
scenario tests
为什么 P01 Relative Advantage + T06 Opponent Threat 不足
```

不能只是重复已有概念换名字。

---

# 43. Expert v3 Decisions

分别输出：

```text
SLD_v3:
KEEP FROZEN / REVISE / RETIRE FROM TRAINING

QB_v3:
KEEP FROZEN / REVISE / RETIRE FROM TRAINING

HHE_v3:
KEEP FROZEN / REVISE / RETIRE FROM TRAINING
```

不能只依据 Expert 自身胜率。

还要考虑：

```text
是否提供有价值的 opponent diversity
是否与 Strategic 组合产生异常 interaction
```

---

# 44. Strategic NEW Decision

输出：

```text
Cross-Round Strategic:
KEEP FROZEN
REVISE
DUAL-POOL WITH LEGACY
```

如果 2×2 发现：

```text
Strategic NEW 与 OLD 各代表不同、有价值的生态
```

未来可建议：

```text
OLD + NEW dual pool
```

但本阶段不要训练。

---

# 45. Future Curriculum Recommendation

最终只推荐，不执行。

允许建议：

```text
A. keep current targets

B. split STRATEGIC_HEAVY:
   LEGACY_STRATEGIC
   CROSS_ROUND_STRATEGIC

C. add dedicated MIXED_STRATEGIC_EXPERT bucket

D. rebalance specific Expert combinations

E. no curriculum change;
   fix planner/diagnostic first
```

必须由本阶段数据决定。

---

# 46. No Automatic Next Training

即使结论非常清楚：

```text
不要自动启动下一阶段 PPO
```

只写：

```text
NEXT PPO RECOMMENDATION
```

等待新 Prompt。

---

# 47. Battle Reports

保存：

```text
runs/game_reports/stage_f3/
```

全部：

```text
LOCAL ONLY
GIT IGNORED
```

重点代表：

```text
2×2 ablation
P03 Governor Reserve
F9 vs F10–F12
Threat mismatch
Role enabling
Endgame conversion
```

---

# 48. Diagnostic Artifacts

保存：

```text
runs/strategy_diagnostics/stage_f3/
├── ablation_2x2/
├── p03_governor_reserve/
├── p02_next_round/
├── p04_market_reset/
├── p05_production_handoff/
├── p06_production_window/
├── p07_goods_supply/
├── threat_diagnostics/
├── fixed_prefix/
└── report_inputs/
```

全部 Git ignored。

---

# 49. Determinism

Challenge state：

```text
same serialized state
same policy
same seed
→ same selected action / probabilities
```

Rollout：

```text
same state
same chosen action
same continuation seed
→ same continuation
```

---

# 50. No Hidden Information

所有 strategy / threat / beneficiary diagnostics：

```text
public information only
```

禁止：

```text
hidden plantation deck
future RNG
opponent secret VP
```

最终 game outcome 可以使用最终总 VP 作为结果统计，
但不得回流到当时 decision diagnostics。

---

# 51. Required Tests

至少：

```text
legacy Strategic load
cross-round Strategic load

Expert v2 registry load
Expert v3 registry load

2×2 ecology builder
seat balance
paired seed mapping

challenge-state serialization
challenge-state reachability
challenge replay

P03 detector audit
P03 matched-state evaluator
P03 paired counterfactual rollout

P02 challenge
P04 Market Reset challenge
P05 Production Handoff challenge
P06 Production Window challenge
P07 Goods Supply challenge

public-info threat diagnostics
role-beneficiary diagnostics
threat-target mismatch
role-enabling effect

fixed-prefix divergence
paired rollout

hidden-info audit
determinism
replay
Git ignore
```

---

# 52. Full Validation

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
representative challenge replay
env benchmark
```

本阶段：

```text
NO PPO checkpoint expected
```

---

# 53. Final Report

默认：

```text
reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md
```

创建前检查：

```text
reports max + 1
```

不得覆盖历史报告。

---

# 54. Required Final Report Structure

## 54.1 Executive Summary

```text
PPO training:
NO

Official Champion:
D0

Main diagnosis:
...
```

## 54.2 2×2 Ablation

完整报告：

```text
Strategic OLD + Expert v2
Strategic OLD + Expert v3
Strategic NEW + Expert v2
Strategic NEW + Expert v3
```

分别对：

```text
D0
StageF_best
StageF2_best
```

## 54.3 Main / Interaction Effects

```text
Expert version effect
Strategic version effect
interaction effect
```

## 54.4 P03 Deep Dive

```text
detector precision
false-positive rate
matched-state action comparison
counterfactual rollout
D0 vs StageF2
```

## 54.5 P02–P07 Challenge Suite

每项：

```text
state count
behavior
paired rollout result
status
```

## 54.6 F9 vs F10–F12 Ecology

```text
role sequence
production
trade
shipping
Mayor
game pace
endgame
```

## 54.7 Threat Diagnostics

```text
threat ranking
threat-target mismatch
role beneficiary
role-enabling
```

## 54.8 Fixed-Prefix Divergence

至少列：

```text
10–20 representative cases
```

## 54.9 Hypotheses H1–H9

表：

```text
Hypothesis
Status
Evidence
```

## 54.10 P03 Decision

```text
detector:
KEEP / REVISE / REMOVE

strategy concept:
SUPPORTED / MIXED / NOT ESTABLISHED / CHALLENGED
```

## 54.11 P08 Decision

```text
ADD / DO NOT ADD / INSUFFICIENT EVIDENCE
```

## 54.12 Bot Decisions

```text
Strategic NEW:
KEEP / REVISE / DUAL-POOL

SLD_v3:
KEEP / REVISE / RETIRE

QB_v3:
KEEP / REVISE / RETIRE

HHE_v3:
KEEP / REVISE / RETIRE
```

## 54.13 Curriculum Recommendation

明确下一阶段建议，但不执行训练。

## 54.14 Validation

```text
pytest
Ruff
mypy
compileall
Random rollout
replay
benchmark
```

## 54.15 Git

```text
branch
commits
push status
main untouched
tracked clean
runs ignored
```

---

# 55. Git Commit Strategy

建议：

```text
Commit 1
feat: add Stage F3 mixed-table ablation

Commit 2
feat: add cross-round challenge-state diagnostics

Commit 3
test: validate Stage F3 replay and public-info diagnostics

Commit 4
docs: record Stage F3 diagnosis report
```

正常 push：

```text
origin/analysis/stage-f3-mixed-table-cross-round-diagnosis
```

禁止：

```text
merge
tag
force push
```

---

# 56. Final Response Format

执行结束后输出：

```text
Branch:

Commits:

Push status:


STAGE F.3

PPO training:
NO

Official Champion:
D0


2×2 ABLATION

Strategic OLD + Expert v2:
...

Strategic OLD + Expert v3:
...

Strategic NEW + Expert v2:
...

Strategic NEW + Expert v3:
...

Expert version effect:

Strategic version effect:

Interaction effect:


P03 GOVERNOR RESERVE

Detector precision:

False-positive rate:

D0 reserve behavior:

StageF2 reserve behavior:

Counterfactual result:

P03 detector:
KEEP / REVISE / REMOVE

P03 concept:
SUPPORTED / MIXED / NOT ESTABLISHED / CHALLENGED


P02–P07 CHALLENGE

P02:
...

P04:
...

P05:
...

P06:
...

P07:
...


F9 vs F10–F12

Main structural difference:

Role-sequence difference:

Production/trade difference:

Endgame difference:


THREAT DIAGNOSTICS

Threat-target mismatch:

Role-beneficiary effect:

Role-enabling effect:


HYPOTHESES

H1:
H2:
H3:
H4:
H5:
H6:
H7:
H8:
H9:


P08 DECISION

ADD / DO NOT ADD / INSUFFICIENT EVIDENCE


BOT DECISIONS

Strategic NEW:
KEEP / REVISE / DUAL-POOL

SLD_v3:
KEEP / REVISE / RETIRE

QB_v3:
KEEP / REVISE / RETIRE

HHE_v3:
KEEP / REVISE / RETIRE


NEXT CURRICULUM RECOMMENDATION:

NEXT PPO RECOMMENDATION:


VALIDATION

pytest:

Ruff:

mypy:

compileall:

Random rollout:

Replay:

Benchmark:


Battle reports:
LOCAL ONLY / GIT IGNORED

Prompt:
prompts/18_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md

Official Champion:
D0
```

---

# 57. Final Principle

本阶段最重要的是停止：

```text
继续训练
→ 看 mixed table 又失败
→ 再猜原因
```

而是先真正拆开：

```text
Strategic OLD / NEW
Expert v2 / v3
D0 / StageF / StageF2
```

回答：

```text
到底是谁改变了桌面？
改变在哪里？
StageF2 为什么在纯 Expert 强，
但在 Strategic + Expert 弱？
P03 4.41% vs 48.18% 到底是不是实际策略问题？
```

只有完成这一步后，
才决定下一轮应该：

```text
改 Strategic
改 Expert pool
改 curriculum
修 P03 detector
新增 P08
或继续 PPO
```

本阶段禁止为了赶进度直接训练。

Official Champion 始终：

```text
D0
```
