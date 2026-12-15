# 16_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_PROMPT.md

## Mission

执行下一阶段：

```text
Stage F.1 — Cross-Round Planning & Production Timing
+
Sample-Weighted Curriculum Repair
```

本阶段**不进行新的长时间 PPO 主训练**。

目标分成两条严格隔离的工作线：

```text
Track A — Strategic / Expert Strategy Upgrade
把“只看当前回合收益”的 heuristic 层升级为：
相对优势 + 下一轮顺位 + 留一轮 + 跨轮布局 + 生产时机引擎。

Track B — Stage F Curriculum Repair
修复 Prompt 15 中：
HISTORICAL env-sample share = 18.6245% < 20% floor
的问题。

只做 scheduler / protocol / guard dry-run，
不启动新的正式长跑 PPO。
```

本阶段完成后，下一 Prompt 才允许：

```text
从 D0 1.3M
重新启动新的 Stage F.2 / Stage G 正式训练
```

---

# 1. Authoritative Inputs

开始前必须读取：

```text
AGENTS.md

reports/16_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_REPORT.md
reports/17_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_REPORT.md
reports/18_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_REPORT.md

prompts/14_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_PROMPT.md
prompts/15_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_PROMPT.md

docs/architecture.md
docs/action-model.md
docs/rl-interface.md
```

不得覆盖、重编号或修改历史 Prompt / Report。

---

# 2. Current Official Champion

正式 champion 继续保持：

```text
D0
global step = 1,300,000

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

Prompt 15 的：

```text
StageF_best
step = 1,450,000
SHA-256:
562768521E25516FF5E038B6A60AB620C97E706C4A40A99DCBF4C72E302C4AE4
```

只允许用于诊断。

本阶段不得 promotion。

---

# 3. Prompt / Report Archive

本 Prompt：

```text
prompts/16_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_PROMPT.md
```

默认报告：

```text
reports/19_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_REPORT.md
```

正式归档前检查实际 max+1。

---

# 4. Git Branch

建议新分支：

```text
feature/stage-f1-cross-round-production-curriculum-repair
```

从 Prompt 15 最新安全 commit，或仓库当前最新等价安全 commit 创建。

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
```

用户已有未跟踪 Prompt 文件继续保留，不擅自提交。

---

# 5. No Long PPO Training

本阶段禁止：

```text
正式 PPO 长跑
resume StageF_best training
resume 1.5M latest
resume failed E/E.1
promotion
league/self-play
```

允许：

```text
scenario tests
heuristic evaluation
Expert/Strategic benchmark
fixed replay analysis
scheduler simulation
protocol dry-run
guard validation
small smoke rollout
```

---

# TRACK A — CROSS-ROUND STRATEGY UPGRADE

# 6. Core Design Goal

当前 Strategic / Expert heuristic 的主要短板之一是：

```text
过度偏向“这一回合当前动作值多少”
```

本阶段加入：

```text
Cross-Round Planning Layer
```

推荐结构：

```text
Generic Strong-Play Base
↓
Cross-Round Planning Layer
↓
Production Timing Engine
↓
Shared Tactical Layer
↓
Bot-Specific Strategy Layer
```

不得把它实现成完整搜索树或 MCTS。

第一版只做：

```text
当前动作
+
本回合可预期响应
+
下一轮 Governor / 顺位
+
下一轮第一角色窗口
```

即轻量 1–1.5 round lookahead。

---

# 7. P01 — RELATIVE_ADVANTAGE

中文：

```text
相对优势
```

核心：

```text
不是“我赚多少”
而是：
这个角色发动后，
我相对桌上其他玩家获得多少优势？
```

对所有角色可计算：

```text
PRODUCTION_ADVANTAGE
TRADE_ADVANTAGE
CAPTAIN_ADVANTAGE
MAYOR_ADVANTAGE
BUILDER_ADVANTAGE
SETTLER_ADVANTAGE
```

必须使用 public / rules-visible information。

---

# 8. Production Advantage Must Be Structural

生产优势不能只看 goods 数量。

至少拆分：

```text
Quantity Advantage
Value Advantage
Variety Advantage
Temporary Monopoly Advantage
Timing Advantage
Protection Advantage
Supply-Adjusted Advantage
```

例如：

```text
我能生产 1 Coffee + 1 Corn
对手能生产 3 Corn
```

数量可能劣势，
但 Coffee 独占 + 可交易 + Corn 可作为航运缓冲，
可能仍是结构优势。

---

# 9. P02 — NEXT_ROUND_INITIATIVE

中文：

```text
轮次 / 下一轮先手权
```

必须知道：

```text
下一轮 Governor 是谁
我下一轮第几位
其他玩家下一轮第几位
```

至少支持：

```text
1st / 2nd / 3rd / 4th
```

并估计：

```text
在轮到我之前，
Trader / Captain / Mayor / Builder 等关键角色
被别人选走的风险。
```

---

# 10. P03 — GOVERNOR_RESERVE

中文：

```text
留一轮
```

定义：

```text
当我下一轮是 Governor 时，
某些当前可以做的动作，
可以选择留到下一轮第一手做。
```

核心：

```text
preserve future opportunity
```

必须比较：

```text
当前立即收益
vs
下轮可保证/高概率收益
vs
机会被别人破坏的风险
```

---

# 11. P04 — CROSS_ROUND_SETUP

中文：

```text
跨轮布局
```

定义：

```text
本轮主动做一个即时收益不高甚至为 0 的动作，
通过其他玩家基于其自身利益的合理响应，
改变公共状态，
为下一轮自己的先手制造高价值窗口。
```

核心：

```text
create future opportunity
```

而 P03 是：

```text
preserve future opportunity
```

两者必须区分。

---

# 12. Standard Scenario — MARKET_RESET_SETUP

必须加入 scenario test。

当前 Trading House：

```text
1 Indigo
1 Sugar
1 Coffee
1 empty slot
```

玩家关系：

```text
我：
有 Coffee 存货
当前不能/不适合卖 Coffee（市场已有 Coffee）

我的下家：
有 Corn + Sugar
Corn 当前可合法出售
假设有 Small Market 等，使卖 Corn 对他自己是合理高价值行动

另外两个玩家：
也各有 Coffee 存货

下一轮：
我是 Governor
```

当前我选择 Trader：

```text
我本轮即时销售收益 = 0
```

但预期：

```text
下家基于自己利益卖 Corn
→ Trading House 填满
→ phase 后 Trading House 清空

下一轮我 Governor
→ 第一手 Trader
→ 先卖 Coffee
→ 其他 Coffee 玩家被挡
→ 我获得高价值销售 + denial
```

正确策略层必须能识别：

```text
Trader 当前即时价值低
但 Cross-Round Setup Value 很高
```

如果 heuristic 因为“我当前不能卖”直接把 Trader 判极低，
scenario FAIL。

---

# 13. Induced Response / Incentive Alignment

P04 不得假设对手会“帮助我”。

只允许预测：

```text
对方基于自己的利益，
是否有较高概率采取某动作。
```

新增内部概念：

```text
INDUCED_RESPONSE
INCENTIVE_ALIGNMENT
```

至少考虑：

```text
对手立即经济收益
Market bonus
当前 money marginal value
是否有更好可保留 goods
阻止我的收益
游戏阶段
```

输出：

```text
response_likelihood:
LOW / MEDIUM / HIGH
```

第一版不要求精确概率模型。

---

# 14. P05 — PRODUCTION_HANDOFF_RISK

中文：

```text
生产交棒风险
```

Craftsman 是特殊角色。

当：

```text
我主动选择生产
+
本轮接近结束
+
下一轮我不是 Governor / 顺位靠后
```

意味着：

```text
我给全桌生产资源
+
把生产后的第一次兑现控制权
交给后面的玩家
```

风险包括：

```text
Opponent Trader Opportunity
Opponent Captain Opportunity
Opponent Market/Harbor/Factory follow-up
Loss of Follow-up Control
```

但：

```text
后手生产风险高
≠
后手就禁止生产
```

---

# 15. Follow-Up Control

新增：

```text
FOLLOW_UP_CONTROL
```

生产后，谁最有能力控制：

```text
Trader
Captain
下一次 Mayor
下一次 Builder
```

必须结合下一轮顺位计算。

Craftsman 价值必须根据：

```text
生产优势
×
后续控制权
```

动态调整。

---

# 16. P06 — PRODUCTION_WINDOW_CONTROL

中文：

```text
生产窗口控制
```

核心问题：

```text
如果我现在不生产，
下一次 Craftsman 时
我还能不能拥有同样的生产优势？
```

必须识别：

```text
TEMPORARY_PRODUCTION_MONOPOLY
临时生产垄断

ONE_PRODUCTION_CYCLE_LEAD
领先一个生产周期

MISSED_PRODUCTION_CYCLE
错失生产周期
```

---

# 17. Standard Scenario — COFFEE WINDOW

必须加入 scenario。

当前：

```text
我：
Coffee plantation + Coffee production building 已占工
只有我当前可以生产 Coffee

我还有 1–2 种低价值杂货
用于 Captain 时优先处理，保护 Coffee 的交易价值

对手：
有 Coffee plantation + Coffee building
但缺 worker

下一轮：
我不是 Governor
```

如果本轮我不 Craftsman：

```text
对手下一轮可能 Mayor
→ 补齐 Coffee 产线
→ 我的临时 Coffee 生产垄断消失
```

如果本轮我 Craftsman：

```text
我先得到 Coffee inventory

即使对手下轮 Mayor 激活产线，
他仍然要等下一次 Craftsman
才真正获得 Coffee 商品

因此我仍可能拥有一个领先生产周期，
并在下一交易窗口先兑现。
```

在：

```text
Luxury Protection 足够
+
Temporary Monopoly 即将消失
+
Missed Production Cycle 风险高
```

时：

```text
即使下一轮我后手，
Craftsman 仍应 HIGH / VERY HIGH
```

如果 heuristic 因“下轮后手”机械放弃生产，
scenario FAIL。

---

# 18. Production Role Scarcity

新增：

```text
PRODUCTION_ROLE_SCARCITY
```

判断：

```text
如果我不选 Craftsman，
这轮还有多大概率别人会替我选？
```

如果：

```text
别人当前生产收益低
```

则：

```text
其他玩家主动选 Craftsman 的概率下降
```

此时：

```text
我不生产
≈
这一整个生产周期可能直接空过
```

---

# 19. P07 — GOODS_SUPPLY_PRESSURE

中文：

```text
商品供应压力
```

基础版 goods tokens 有限。

必须使用 simulator 中真实公共 goods supply。

后期热门商品可能出现：

```text
前位玩家先生产
→ 公共 goods token 被拿空
→ 后位玩家无法完整生产
```

新增：

```text
PRODUCTION_ORDER_ADVANTAGE
GOODS_TOKEN_DENIAL
SUPPLY_ADJUSTED_PRODUCTION
```

---

# 20. Supply-Adjusted Production

理论生产能力：

```text
Theoretical Production
```

必须经过：

```text
current goods supply
+
production order
```

得到：

```text
Expected Actual Production
```

相对优势必须基于：

```text
Supply-Adjusted Production
```

而不是只看版图理论产能。

---

# 21. Goods Token Denial

例如：

```text
Coffee supply = 3

我可生产 3 Coffee
对手可生产 2 Coffee
我为 Craftsman / 生产顺位最先
```

可能出现：

```text
我拿完 3 Coffee
→ 对手本轮 Coffee = 0
```

这是：

```text
OWN PRODUCTION
+
TOKEN DENIAL
```

但必须继续检查 goods 是否能安全兑现。

---

# 22. GOODS_EXIT_SAFETY

新增：

```text
GOODS_EXIT_SAFETY
```

生产大量热门商品前，至少检查：

```text
Trading House
cargo ships
Warehouse
Wharf/private ship if applicable
下一轮顺位
谁可能 Captain
谁可能 Trader
是否有低价值杂货作为航运缓冲
```

---

# 23. Warehouse / Wharf Semantics

必须按当前正式规则/模拟器契约正确理解：

```text
Warehouse
≠
拒绝合法强制装船
```

Warehouse 用于 Captain phase 后的剩余 goods 保存。

Wharf/private ship：

```text
提供额外航运出口
```

不得把 Wharf 当成“把 Coffee 留着不运”的保护。

如 simulator 与正式规则不一致：
优先修 core rule 并新增 regression test。

---

# 24. LUXURY_PROTECTION

新增：

```text
LUXURY_PROTECTION
```

评估高级货能否在 Captain 风险下保留到 Trader。

至少考虑：

```text
低价值 goods 数量/种类
公共船结构
Warehouse
Wharf
预计 Captain timing
强制航运风险
```

---

# 25. Production Timing Engine

Craftsman 不再只使用普通 role score。

必须实现：

```text
PRODUCTION_TIMING_ENGINE
```

至少综合：

```text
P01 RELATIVE_ADVANTAGE
P02 NEXT_ROUND_INITIATIVE
P03 GOVERNOR_RESERVE
P04 CROSS_ROUND_SETUP
P05 PRODUCTION_HANDOFF_RISK
P06 PRODUCTION_WINDOW_CONTROL
P07 GOODS_SUPPLY_PRESSURE

TEMPORARY_PRODUCTION_MONOPOLY
MISSED_PRODUCTION_CYCLE
PRODUCTION_ROLE_SCARCITY
LUXURY_PROTECTION
GOODS_EXIT_SAFETY
OPPONENT_ACTIVATION_THREAT
FOLLOW_UP_CONTROL
```

---

# 26. Conceptual Craftsman Value

概念上：

```text
CRAFTSMAN_VALUE
=
Own Production Value
+ Relative Production Advantage
+ Temporary Monopoly Value
+ Production Window Urgency
+ Missed Production Cycle Risk
+ Supply Token Denial Value
+ Luxury Protection
+ Follow-Up Control
+ Cross-Round Setup Value
- Opponent Production Benefit
- Production Handoff Risk
- Opponent Trader/Captain Opportunity
- Opportunity Cost
```

不要实现成僵硬、不可解释的固定常数表。

---

# 27. StrategicHeuristicBot Upgrade

优先把：

```text
P01–P07
Production Timing Engine
```

加入 StrategicHeuristicBot / 共享策略层。

保持：

```text
deterministic
public-information-only
rules-visible
```

---

# 28. Expert Bots Versioning

SLD_v2 / QB_v2 / HHE_v2 可以复用新共享层，
但不得失去流派人格。

如果行为/hash 改变，必须新版本化：

```text
SLD_v3
QB_v3
HHE_v3
```

不得覆盖 v2 frozen registry。

---

# 29. Expert-Specific Production Tendencies

## SLD

重点：

```text
temporary luxury monopoly
Coffee/Tobacco production window
luxury protection
Craftsman → next-round Trader setup
```

## QB

仍以建筑为主，
但在明显：

```text
Supply Token Denial
production→VP conversion
```

高价值时不得机械忽略生产。

## HHE

重点：

```text
大量 plantation production advantage
goods supply pressure
production order
Captain exit safety
```

---

# 30. Scenario Matrix

至少新增：

```text
S01 production advantage + next-round governor → Craftsman high
S02 production advantage + next-round 4th → risk increases
S03 opponent production advantage + opponent next governor → Craftsman lower
S04 opponent Coffee + Large Market + next governor → handoff risk high
S05 my Coffee + next governor → Craftsman→Trader sequence high

S06 temporary Coffee monopoly + opponent about to Mayor → Craftsman high despite back seat
S07 same as S06 but no luxury protection / Captain disaster → Craftsman lower

S08 market-reset cross-round setup → Trader high despite current own sale = 0
S09 same setup but downstream player has no rational incentive to fill market → setup low

S10 goods supply scarce + I produce first → token denial high
S11 goods supply scarce + I produce last → theoretical output corrected downward
S12 token denial high but exit safety terrible → Craftsman reduced
S13 token denial high + Warehouse/Wharf/low-good buffer → value increased

S14 I skip Craftsman and nobody else wants production → missed production cycle penalty
S15 I skip Craftsman but another player likely to choose it → scarcity penalty low
```

---

# 31. Paired Benchmark

本阶段不要求重复 Prompt 15 全部正式大样本 benchmark。

但必须做 paired comparison：

```text
Strategic old vs Strategic new
SLD_v2 vs SLD_v3
QB_v2 vs QB_v3
HHE_v2 vs HHE_v3
```

重点生态：

```text
vs RRR
vs SSS
vs D0³
mixed Strategic
expert mixed tables
```

要求：

```text
same seeds
same seats
paired comparison
```

建议核心 protocol 至少 >=192 games；
时间允许可 384。

---

# 32. Behavior Acceptance

不能只看胜率。

必须确认：

```text
正确识别跨轮布局
正确识别生产交棒风险
不会机械拒绝后手生产
能抢临时生产窗口
识别 goods token scarcity
考虑生产顺位
检查 goods exit safety
```

每个概念至少输出代表 scenario evidence。

---

# 33. Hidden Information Audit

只能使用：

```text
公开 Governor / seat order
公开 inventory
公开 buildings / workers
公开 goods supply
公开 Trading House
公开 ships
公开 plantations/quarries
公开 role availability
```

禁止：

```text
hidden plantation deck
future RNG
opponent secret VP
未来随机结果
```

---

# TRACK B — SAMPLE-WEIGHTED CURRICULUM REPAIR

# 34. Prompt 15 Failure To Fix

Prompt 15：

```text
HISTORICAL target = 25%
floor >= 20%
```

实际：

```text
HISTORICAL = 18.6245% env samples
```

原因：

```text
scheduler 按 episode / fixed slot 比例
不同 ecology episode length 不同
导致 env-sample share 漂移
```

本阶段必须修复。

---

# 35. Scheduler Objective

未来正式 PPO 应控制：

```text
environment samples / decisions / rollout contribution
```

而不是只控制 episode counts。

实现：

```text
SAMPLE_WEIGHTED_CURRICULUM
```

至少跟踪：

```text
bucket env steps
bucket decisions
bucket episodes
target sample share
actual sample share
rolling sample share
```

---

# 36. Sample-Weighted Scheduler

允许：

```text
deficit-based sampler
adaptive quota sampler
weighted debt scheduler
```

推荐：

```text
target_samples(bucket)
-
actual_samples(bucket)
=
sample_deficit
```

下一 episode/rollout 优先补 deficit 大的 bucket。

必须 deterministic under same seed/state。

---

# 37. Floors

沿用 Stage F：

```text
HISTORICAL          target 25%, floor 20%
STRATEGIC_HEAVY     target 30%, floor 25%
HUMAN_EXPERT_STYLES target 25%, floor 20%
MIXED_ANCHORS       target 20%, floor 15%
```

正式 dry-run 必须按 env samples 检查 floor。

---

# 38. Scheduler Dry-Run

使用 Prompt 15 已观测 episode-length 分布，
或小样本模拟估计。

至少 dry-run：

```text
>= equivalent 200k env steps
```

不进行 PPO update。

要求最终：

```text
所有 sample floors PASS
absolute target deviation <= 3 percentage points
```

如做不到：

```text
Protocol = NEEDS REVISION
```

---

# 39. Resume State

未来 scheduler state 必须 checkpoint：

```text
bucket sample counters
bucket episode counters
sample deficit/debt
curriculum cursor
seed cursor
```

resume 后：

```text
same state + same future seeds
→ same bucket sequence / sample accounting
```

---

# 40. Preserve Stage F Guards

不得删除或降低：

```text
SSS retention
conversion guard
role guard
colonist/capacity guard
game-pace guard
RRR retention
ABC retention
Expert-style guard
mixed Strategic guard
two-layer checkpoint selection
latest != best
```

不得为了让 StageF_best 通过而修改 gate。

---

# 41. Cross-Round PPO Diagnostics

P01–P07 在未来 PPO 中第一阶段只作为：

```text
diagnostic metrics
```

不得作为 imitation objective。

可统计：

```text
Craftsman chosen while production advantage positive/negative
Craftsman chosen with next-round position 1/2/3/4
Production handoff risk cases
Temporary monopoly windows captured/missed
Missed production cycle opportunities
Goods token denial opportunities captured/missed
Market reset setup opportunities
Governor reserve opportunities
```

---

# 42. Future Stage F.2 Config

本阶段最后生成：

```text
Stage F.2 training-ready config
```

但不执行正式训练。

未来起点仍只能：

```text
D0 1.3M
```

不是 StageF_best。

未来 frozen opponents 只能使用通过本阶段 freeze 的版本。

---

# 43. Freeze Decision

分别输出：

```text
Strategic Cross-Round version:
FROZEN / NEEDS REVISION

SLD_v3:
FROZEN / NEEDS REVISION

QB_v3:
FROZEN / NEEDS REVISION

HHE_v3:
FROZEN / NEEDS REVISION
```

不要为了全 READY 强行冻结。

---

# 44. Required Tests

至少：

```text
relative advantage
next-round seat calculation
Governor reserve
cross-round setup
induced response
market-reset scenario

production handoff risk
follow-up control
production window control
temporary monopoly
missed production cycle
production role scarcity

goods supply pressure
production order advantage
supply-adjusted production
goods token denial
goods exit safety
luxury protection
Warehouse/Wharf semantics

hidden-info audit
determinism

sample-weighted scheduler
sample floors
target convergence
scheduler resume
scheduler determinism
historical 18.6245% regression case
```

---

# 45. Full Validation

完成前：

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
battle-report replay validation
benchmark
```

---

# 46. Local Reports

保存：

```text
runs/game_reports/stage_f1_cross_round/
runs/game_reports/expert_bots_v4/
```

全部：

```text
LOCAL ONLY
GIT IGNORED
```

重点导出：

```text
market reset setup
coffee monopoly window
dangerous back-seat production
goods token denial
goods exit safety
```

代表局。

---

# 47. Run Paths

Track A：

```text
runs/strategy_cross_round/stage_f1/
├── scenarios/
├── paired_benchmark/
├── behavior_metrics/
├── freeze/
└── determinism/
```

Track B：

```text
runs/ppo_baseline/stage_f1_curriculum_repair/
├── scheduler_dry_run/
├── sample_accounting/
├── resume_validation/
├── guard_validation/
└── future_stage_f2_config/
```

全部 Git ignored。

---

# 48. Final Report

默认：

```text
reports/19_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_REPORT.md
```

必须包含：

## Track A

```text
P01 RELATIVE_ADVANTAGE
P02 NEXT_ROUND_INITIATIVE
P03 GOVERNOR_RESERVE
P04 CROSS_ROUND_SETUP
P05 PRODUCTION_HANDOFF_RISK
P06 PRODUCTION_WINDOW_CONTROL
P07 GOODS_SUPPLY_PRESSURE

Production Timing Engine
Market Reset scenario
Coffee Monopoly scenario
Token Denial scenario
Goods Exit Safety
Warehouse/Wharf semantics
Strategic/Expert paired benchmark
freeze decisions
```

## Track B

```text
Prompt 15 18.6245% failure reproduction
sample-weighted scheduler
dry-run sample shares
floor validation
resume/determinism
Stage F.2 ready config
```

---

# 49. Git

建议 commits：

```text
1. add cross-round planning primitives
2. add production timing engine and scenarios
3. upgrade/re-freeze Strategic + Expert strategies
4. add sample-weighted curriculum scheduler
5. dry-run/tests/report
```

禁止提交：

```text
runs/
checkpoints
battle reports
replay logs
large benchmark artifacts
```

普通 push 当前 branch。
不 merge，不 tag。

---

# 50. Final Response Format

任务结束输出：

```text
Branch:
Commits:
Push status:

TRACK A — CROSS-ROUND STRATEGY

P01 Relative Advantage:
PASS / FAIL

P02 Next-Round Initiative:
PASS / FAIL

P03 Governor Reserve:
PASS / FAIL

P04 Cross-Round Setup:
PASS / FAIL

P05 Production Handoff Risk:
PASS / FAIL

P06 Production Window Control:
PASS / FAIL

P07 Goods Supply Pressure:
PASS / FAIL

Market Reset scenario:
PASS / FAIL

Coffee monopoly window:
PASS / FAIL

Goods token denial:
PASS / FAIL

Goods exit safety:
PASS / FAIL

Strategic new version:
FROZEN / NEEDS REVISION

SLD_v3:
FROZEN / NEEDS REVISION

QB_v3:
FROZEN / NEEDS REVISION

HHE_v3:
FROZEN / NEEDS REVISION

Paired strength change:
...

TRACK B — SAMPLE-WEIGHTED CURRICULUM

Prompt 15 historical sample share reproduced:
YES / NO

Old share:
18.6245%

New sample-weighted dry-run:

HISTORICAL:
STRATEGIC_HEAVY:
HUMAN_EXPERT_STYLES:
MIXED_ANCHORS:

All floors:
PASS / FAIL

Scheduler determinism:
PASS / FAIL

Scheduler resume:
PASS / FAIL

Stage F.2 config:
READY / NEEDS REVISION

Long PPO training performed:
NO

Champion promotion:
NO

Official champion:
D0

Tests:
Benchmark:

Battle reports:
LOCAL ONLY / GIT IGNORED

Prompt:
prompts/16_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_REPORT.md

NEXT READINESS:
NEXT RECOMMENDATION:
```

---

# Final Goal

本阶段不是继续堆：

```text
Trader +5
Captain +4
Craftsman +3
```

这种当前回合 heuristic。

目标是让策略层开始理解：

```text
我现在做这个动作，相对别人获得什么优势？

下一轮谁先手？

这个机会应该现在兑现，还是留一轮？

能不能通过别人基于自己利益的合理响应，为下一轮布局？

现在生产以后，谁控制第一步兑现？

如果我不生产，独占生产窗口会不会消失？

后期 goods token 是否会被前位玩家拿空？

即使抢到生产，这些 goods 有没有安全出口？
```

同时修复 Stage F 的 sample-weighted curriculum bug。

只有：

```text
Cross-Round Strategy PASS
+
Production Timing Engine PASS
+
Strategic/Expert freeze PASS
+
Sample-Weighted Curriculum PASS
```

后，
下一 Prompt 才正式重新从 D0 1.3M 开始 PPO repair training。
