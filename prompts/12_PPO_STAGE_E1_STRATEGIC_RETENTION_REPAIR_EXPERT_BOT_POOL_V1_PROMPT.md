# 12_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_PROMPT.md

## Mission

执行：

```text
Stage E.1 — Strategic Retention Repair
+
Human Expert Bot Pool v1 — Implementation & Calibration
```

本任务包含两条严格隔离的工作线：

```text
Track A:
Stage E.1 Strategic Retention Repair
→ 从正式冠军 D0 重新开始训练
→ 修复 Stage E E1 对 StrategicHeuristicBot 的 retention 退化

Track B:
Human Expert Bot Pool v1
→ 实现并校准两个人类专家策略 Bot
→ 只做行为验证 / 战报 / 强度校准 / holdout
→ 本轮绝不进入 Track A 主训练分布
```

核心原则：

> 修复 self-play 泛化问题时，不同时引入新的训练对手变量。
> 新专家 Bot 本轮只验证，不参与 E.1 learner 的训练。

---

# 1. Authoritative Inputs

开始前必须读取：

```text
AGENTS.md
reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md
reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md
prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md
prompts/11_PPO_STAGE_E_LIMITED_SELF_PLAY_PROMPT.md
docs/architecture.md
docs/rl-interface.md
docs/action-model.md
```

不得覆盖、重编号或重写历史 Prompt / Report。

---

# 2. Current Official Champion

当前正式冠军仍然是：

```text
Policy ID: D0

Checkpoint:
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt

Global step:
1,300,000

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90

Reward:
terminal_rank

Ruleset:
basic-4p-v1

Action schema:
3

Observation schema:
2
```

D0 必须保持冻结，不得覆盖。

---

# 3. Failed Stage E E1 Checkpoint

上一轮未晋级 checkpoint：

```text
Policy ID:
E1_failed_1550k

Global step:
1,550,000

SHA-256:
B6E19883D48A0D13EE98F64B1FCE6CDEB2A12A82C9F8FCAEC7790104D646993C
```

该 checkpoint：

```text
可用于诊断
可用于离线比较
不得成为正式历史池成员
不得作为本轮主训练起点
不得被称为 champion
```

上一轮核心结果：

```text
E + S + S + S:
first-place delta vs D0 = -0.109375
average-rank improvement vs D0 = -0.359375

E + D0 + D0 + D0:
明显优于 D0 baseline
```

因此：

```text
self-play learning signal = PASS
strategic retention/generalization = FAIL
```

---

# 4. D0³ Notation

本文：

```text
D0³
```

表示：

```text
D0 + D0 + D0
```

即三个冻结的 D0 opponent。

因此：

```text
E + D0³
```

表示一名 learner E 对战三名 frozen D0。

不是数学立方。

---

# 5. Git

建议新分支：

```text
feature/ppo-stage-e1-retention-expertbots
```

以 Stage E 已验证通过的 limited-self-play / battle-report 基础设施为代码起点，但训练 checkpoint 起点必须仍是 D0。

开始前：

```bash
git status
git branch --show-current
git log -8 --oneline --decorate
```

禁止：

```text
merge main
merge to main
tag
force push
history rewrite
```

保留用户已有未跟踪 Prompt 文件，不擅自提交。

---

# 6. Archive Naming

本 Prompt：

```text
prompts/12_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_PROMPT.md
```

默认最终报告：

```text
reports/15_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md
```

正式归档前检查实际 max 编号，使用实际 `max + 1`。

Prompt / Report 编号独立。

---

# 7. Experimental Isolation

本轮：

```text
Track A = training experiment
Track B = expert bot implementation/calibration
```

严格隔离。

Track B Expert Bots：

```text
不得进入 Track A training opponent pool
不得改变 Track A curriculum sampling
不得影响 Track A promotion gate
不得用于 Track A checkpoint selection
```

Track A 全部完成后可做 exploratory evaluation，但必须标：

```text
EXPLORATORY ONLY
NOT USED FOR PROMOTION
```

---

# TRACK A — STAGE E.1 STRATEGIC RETENTION REPAIR

# 8. Starting State

Track A 必须重新从：

```text
D0 1.3M
```

完整 resume：

```text
policy weights
value weights
optimizer state
global step
update count
episode cursor
reward config
schema metadata
```

不得从失败的 1.55M E1 checkpoint 继续训练。

---

# 9. Frozen Opponents

```text
R = RandomBot
S = StrategicHeuristicBot
A = terminal_rank 500k
B = winner_only 1M
C = score_margin 1M
D0 = Stage D 1.3M champion
```

本轮不加入 Human Expert Bots。

---

# 10. Repair Hypothesis

上一轮训练常见的是：

```text
一个 S + 其他类型
```

而正式 retention gate 是：

```text
E + S + S + S
```

本轮优先验证：

> learner 学会了 mixed table 中处理单个 S，
> 但未保留 Strategic-heavy table 的策略分布。

因此修复重点是明确加入 Strategic-heavy ecology。

---

# 11. Curriculum Buckets

## Bucket A — Historical / Self-Play

至少：

```text
D0 + A + B
D0 + A + C
D0 + B + C
A + B + C
D0 + D0 + A
D0 + D0 + B
D0 + D0 + C
```

## Bucket B — Mixed Strategic

至少：

```text
D0 + S + R
D0 + S + A
D0 + S + B
D0 + S + C
S + A + B
S + A + C
S + B + C
```

## Bucket C — Strategic Heavy

必须至少：

```text
S + S + S
S + S + D0
S + S + A
S + S + B
S + S + C
S + S + R
```

---

# 12. Suggested Sampling Mix

建议：

```text
Historical / Self-Play: 35%
Mixed Strategic:        35%
Strategic Heavy:        30%
```

不得让：

```text
Strategic Heavy < 25%
Historical/Self-Play < 25%
```

实际记录：

```text
composition
samples
episodes
share
learner seat
opponent seats
seed namespace
```

固定 seed 下 composition sequence 必须 reproducible。

---

# 13. Training Budget

建议：

```text
200k additional steps
```

Milestones：

```text
+25k
+50k
+75k
+100k
+150k
+200k
```

每个 milestone 保存 checkpoint。

支持个人电脑安全暂停 / 恢复。

---

# 14. Early-Stop Retention Guard

每个 milestone 至少快速评估：

```text
Q1: E + RRR
Q2: E + SSS
Q3: E + D0³
Q4: E + ABC
```

必须用同 seeds 的 D0 baseline。

如果连续两个 milestone：

```text
SSS first-place delta < -0.05
AND
SSS average-rank improvement < -0.25
```

立即：

```text
EARLY STOP
DO NOT CONTINUE
```

并保留 earlier retention-safe checkpoint。

---

# 15. Promotion Gate

## Strategic Retention

```text
E + SSS
```

相对 D0：

```text
first-place decline <= 0.05 absolute
average-rank regression <= 0.25
```

## Self-Play Improvement

```text
E + D0³
```

至少 two-of-three 改善：

```text
first-place
average rank
score margin
```

## Random Retention

```text
E + RRR
```

不得 catastrophic forgetting。

## Historical Retention

```text
E + ABC
```

不得显著退化。

## Health

```text
illegal_actions = 0
empty_mask_failures = 0
NaN = 0
Inf = 0
determinism = PASS
recovery = PASS
```

---

# 16. Best Checkpoint Selection

禁止：

```text
latest == best
```

先筛掉 Strategic retention FAIL checkpoint。

在 PASS checkpoints 中综合：

```text
D0³ improvement
SSS retention/improvement
RRR retention
ABC retention
seat stability
score margin
```

选择：

```text
E1R_best
```

---

# 17. Seed Isolation

建立：

```text
TRAIN_SEEDS
QUICK_MILESTONE_SEEDS
FORMAL_GATE_SEEDS
FINAL_HOLDOUT_SEEDS
DETERMINISM_SEEDS
RECOVERY_SEEDS
```

不得与此前正式范围重叠，包括：

```text
0–62
1000–1062
2000–2249
3000–3099
4000–4099
5000–5003
14000–14063
21000–21015
25000–25003
26000–26007
```

还要检查代码中实际已使用的其他正式 seed ranges。

---

# 18. Formal Gate Matrix

E1R_best 至少评估：

```text
G1: E + R + R + R
G2: E + S + R + R
G3: E + S + S + R
G4: E + S + S + S
G5: E + D0 + D0 + D0
G6: E + A + B + C
G7: E + D0 + A + S
G8: E + D0 + B + S
G9: E + D0 + C + S
```

全部重新跑 D0 baseline：

```text
same seeds
same seat protocol
same deterministic masked argmax
exact ties preserved
```

不得直接使用旧报告数值比较。

---

# 19. Track A Completion

如果 PASS：

可以冻结为：

```text
E1R
```

但本任务不自动：

```text
启动 E2
启动 league
把 Expert Bots 加入训练
```

如果 FAIL：

```text
D0 remains official champion
```

---

# TRACK B — HUMAN EXPERT BOT POOL V1

# 20. Goal

实现：

```text
ExpertBot_01:
SingleLuxuryDiversifiedBot
中文：单高分杂货机器人
简称：SLD

ExpertBot_02:
QuarryBuildingBot
中文：多采石场建筑流机器人
简称：QB
```

共享战术：

```text
T01 TRADE_LOCK
T02 CAPTAIN_DENIAL
T03 MAYOR_COLONIST_SWING
```

目标：

```text
行为正确
可解释
确定性
不读取隐藏信息
战报可人工检查
完成强度校准
```

不是追求最高胜率。

---

# 21. Shared Tactical Architecture

建议：

```text
Expert Strategy Layer
+
Shared Tactical Layer
↓
role/action scoring
```

每个 Bot 暴露 tendency：

```text
trade_lock_tendency
captain_denial_tendency
mayor_colonist_swing_tendency
```

共享战术只增加 / 减少 action score。

不得：

```text
条件满足 => 强制必选
```

必须比较：

```text
即时收益
未来收益
对手损失
机会成本
游戏阶段
终局距离
```

---

# 22. T01 — TRADE_LOCK / 抢交易

核心：

```text
自己合法卖货
+
本次卖出可能填满 Trading House
+
后手玩家因此失去交易
+
下一轮自己 Governor / 前置位时可能再次抢 Trader
```

评估：

```text
own sale value
Small/Large Market bonus
Trading House remaining slots
whether sale fills house
number of opponents denied
estimated denied goods value
next-round governor / role order
own likely goods next round
money marginal value
game phase
opportunity cost
```

前中期高价值。

临近终局金币贬值时降权。

禁止：

```text
can sell => always Trader
```

---

# 23. T02 — CAPTAIN_DENIAL / 攻击性抢船

核心：

如果对手已有高价值 Coffee/Tobacco，并可能等待 Trader，而 Captain 能迫使其装船/损失交易价值，则提高 Captain priority。

评估：

```text
opponent high-value goods
whether Captain actually forces shipment/loss
ship legality/capacity
storage/Wharf escape
opponent likely Trader value
own shipping benefit
own opportunity cost
game phase
```

禁止：

```text
opponent has Coffee => always Captain
```

---

# 24. T03 — MAYOR_COLONIST_SWING / 工头抢工

四人局关键局面：

```text
colonist ship = players + 1 = 5
```

Mayor caller 可能形成：

```text
self new colonists: 3
others: 1 / 1 / 1
```

即相对每个对手多 2。

评估：

```text
valuable empty slots
production-chain completion
Factory activation
Harbor activation
Market/production building activation
Quarry activation
opponent activation value
relative colonist swing
whether Craftsman has not occurred
same-round immediate production value
role opportunity cost
game phase
```

尤其奖励：

```text
Mayor
→ 激活关键生产链
→ 本轮 Craftsman 尚未发生
→ 可以本轮立即兑现
```

禁止：

```text
ship == players+1 => always Mayor
```

---

# 25. SLD — 单高分杂货机器人

核心路线：

```text
前三轮：
Small Market 倾向
Quarry 倾向

生产：
Corn
+
Indigo/Sugar 中相对少竞争的一种
+
Coffee/Tobacco 中与别人错开的一个高级作物

高级作物原则：
只重点经营 Coffee/Tobacco 中的一种

前期：
高级生产
→ Trader
→ 金币
→ Factory

Factory 后：
多品种生产
→ Harbor
→ Small Warehouse
→ 保存独有高级货
→ 主动 Captain
→ VP
```

---

# 26. SLD Opening / Plantation Logic

前三轮：

```text
Small Market = HIGH
Quarry = HIGH
```

均为倾向，不是硬触发。

已经有 Corn 时：

```text
观察其他玩家 Indigo / Sugar 的田与实际生产竞争
→ 优先竞争较少的一种
```

完成：

```text
Corn + Indigo
```

或：

```text
Corn + Sugar
```

后：

降低另一低级作物优先级，开始寻找 Coffee/Tobacco。

如果 Corn 不可选：

允许提前高级作物路线。

---

# 27. SLD Luxury Selection

Coffee/Tobacco 优先与别人错开。

竞争程度综合：

```text
opponent plantation
matching production building
colonist activation
actual production capability
```

一旦 commit：

```text
COFFEE_COMMITMENT
or
TOBACCO_COMMITMENT
```

显著提高对应生产建筑和 Mayor 激活优先级。

---

# 28. SLD Pre-Factory / Post-Factory

## PRE_FACTORY

```text
money value = HIGH
TRADE_LOCK = HIGH
CAPTAIN_DENIAL = MEDIUM-HIGH
MAYOR_COLONIST_SWING = HIGH
```

目标：

```text
luxury good
→ Trader
→ Market bonus
→ Factory
```

## POST_FACTORY

```text
money marginal value ↓
production diversity ↑
shipping/VP value ↑
```

Harbor 高优先，尤其可稳定生产 >= 3 种 goods。

Small Warehouse：

优先保存独有 Coffee/Tobacco，为下一次主动 Captain 准备。

高级货用途：

```text
前期 = trade/cash asset
后期 = shipping/VP asset
```

---

# 29. SLD Behavior Checks

至少检查：

```text
前三轮 Small Market / Quarry 倾向
Indigo/Sugar 是否按竞争错位
Coffee/Tobacco 是否错位
高级田后是否补生产链
Factory 前是否重 Trader/现金
是否机会性 Trade Lock
是否机会性 Captain Denial
Factory 后是否提高 Harbor
Small Warehouse 是否保存高级独有货
后期是否用独有高级货主动 Captain
```

---

# 30. QB — 多采石场建筑流机器人

核心：

```text
Quarry discount
+
杂货生产经济
+
Small/Large Market
+
Factory
↓
持续建筑
↓
3–4 Quarry
↓
抢大型建筑
```

建筑流不等于不生产。

生产主要是：

```text
给建筑经济供血
```

而不是依赖某一种货大量航海刷分。

---

# 31. QB First Quarry / Construction Hut

第一轮如果能主动 Settler：

```text
Quarry #1 = VERY HIGH
```

如果 Builder 比 Settler 先发生：

优先考虑：

```text
Construction Hut
```

使以后：

```text
别人选择 Settler
→ 自己也能拿 Quarry
```

实现必须区分：

```text
Construction Hut = building
Quarry = tile
```

---

# 32. QB Quarry Acquisition Philosophy

获得第一块 Quarry 后，不是简单“不主动 Settler”。

真正逻辑：

> 后续 Quarry 尽量通过别人发起 Settler 时搭便车获得。

典型：

```text
Quarry #1
↓
别人 Builder
↓
买 Construction Hut
↓
安排工人
↓
别人 Settler
↓
利用 Construction Hut 拿 Quarry
```

尤其自己处于 Settler 后置位、剩余 plantation 质量差时，Quarry option 价值很高。

---

# 33. QB Active Settler Exceptions

已有 Quarry 后仍可主动 Settler，如果：

```text
第一 Quarry 尚未完成
Corn 很有价值
基本生产能力不足
Construction Hut 尚未建立/激活
当前 Quarry 对大型建筑节奏非常关键
Settler 综合收益高于其他角色
```

禁止：

```text
Quarry >= 1 => never Settler
```

---

# 34. QB Quarry Targets

```text
Quarry #1 = VERY HIGH
Quarry #2 = HIGH，优先搭便车
Quarry #3 = planned / HIGH after economy stabilized
Quarry #4 = conditional / opportunistic
```

第四块考虑：

```text
remaining game length
large-building race
cash
building slots
future Builder opportunities
```

遵守合法 quarry discount 上限。

---

# 35. QB Production / Economy

Corn：

```text
population-efficient
```

因为只需田上 1 人即可生产，适合大量工人被 Quarry/Buildings 占用的 QB。

如果初始 Indigo：

Quarry foundation 后尽快：

```text
Small Indigo Plant
+
对应工人
```

但不是 Indigo 专精。

生产偏：

```text
杂毛 / diversified small production
```

例如：

```text
Corn + Indigo + Sugar
```

可接受。

主要收入来自：

```text
Small Market
Large Market
Factory
Trader
```

Quarry 只减少支出，不能替代现金来源。

Hospice：

```text
CONDITIONAL
```

用于缓解人口压力，但不是核心必买。

---

# 36. QB Large-Building Race

当：

```text
3–4 Quarry
+
基本现金经济成立
```

进入：

```text
LARGE_BUILDING_RACE
```

利用：

```text
cash + quarry discount
```

比别人更早承担大型建筑价格。

大型建筑按当前局面实际潜在得分评估，不固定死购买顺序。

---

# 37. QB Shared Tactical Tendencies

第一版：

```text
TRADE_LOCK = MEDIUM-HIGH
CAPTAIN_DENIAL = LOW-MEDIUM
MAYOR_COLONIST_SWING = HIGH / VERY HIGH
```

Mayor 对 QB 尤其重要，因为 Quarry + Buildings + production chain 容易产生很多有价值空位。

---

# 38. QB Behavior Checks

至少检查：

```text
第一 Quarry 是否足够积极
Construction Hut 是否正确使用
是否利用别人 Settler 搭便车
后置位坏田时是否偏 Quarry
Corn 是否有人口效率加权
初始 Indigo 是否尽快生产
是否不是“完全不生产”
是否生产偏杂货而非单货堆量
Small/Large Market / Factory 是否提供现金
Quarry #3 是否 planned
Quarry #4 是否 conditional
中后期是否主动抢大型建筑
```

---

# 39. Hidden Information / Determinism

所有 Expert Bots 只能使用合法可见信息。

禁止：

```text
hidden plantation deck order
future RNG
opponent secret VP
任何玩家不可见的内部 simulator 信息
```

相同：

```text
seed
state
seat
bot config
```

必须得到相同行动。

heuristic tie 使用 deterministic tie-break。

---

# 40. Expert Bot Calibration

Expert Bots 本轮：

```text
NOT TRAINED
```

至少评估：

```text
SLD vs 3 RandomBots
QB vs 3 RandomBots

SLD vs 3 StrategicHeuristicBots
QB vs 3 StrategicHeuristicBots

SLD + QB + R + S
SLD + QB + A + D0
```

记录：

```text
first-place
average rank
VP
score margin
seat stability
pairwise outrank
```

目的不是要求打赢 S，而是确认强度和行为。

---

# 41. Scenario Tests

除了完整比赛，必须有可控 scenario / unit tests。

## SLD

```text
Small Market opening
Quarry opening
Indigo/Sugar competition
Coffee/Tobacco differentiation
luxury producer commitment
pre-Factory Trader
Trade Lock
Captain Denial
Factory transition
Harbor multi-good value
Small Warehouse luxury preservation
```

## QB

```text
first Quarry
Construction Hut
borrowed Settler Quarry
late-seat bad-plantation Quarry
Corn population efficiency
starting Indigo production
diversified production
Market/Factory economy
third Quarry
conditional fourth Quarry
large-building race
```

---

# 42. Battle Reports

继续本地：

```text
runs/game_reports/
```

建议：

```text
runs/game_reports/expert_bots_v1/
```

全部：

```text
LOCAL ONLY
DO NOT COMMIT
DO NOT PUSH
```

至少导出：

```text
SLD vs RRR
SLD vs SSS
QB vs RRR
QB vs SSS
SLD + QB + R + S
```

Markdown 每 Round 结束保留四人：

```text
money
VP chips
buildings
building worker occupancy
plantations/quarries
tile worker occupancy
San Juan colonists
goods
semantic actions
```

---

# 43. Human Inspection Summary

最终报告必须分别：

```text
SLD behavior:
MATCHES DESIGN / PARTIAL / FAIL

QB behavior:
MATCHES DESIGN / PARTIAL / FAIL
```

每个列出至少 3–5 条行为证据。

如果胜率高但行为偏离：

不能算 CALIBRATED。

---

# 44. Optional Exploratory Evaluation

Track A 完成 checkpoint selection 后，允许：

```text
E1R_best + SLD + QB + S
E1R_best + SLD + QB + D0
```

但必须标：

```text
EXPLORATORY ONLY
NOT USED FOR PROMOTION
```

---

# 45. Resume / Recovery

Track A 本地维护：

```text
runs/ppo_baseline/stage_e1_retention_repair/pause_state.json
```

记录：

```text
phase
latest safe checkpoint
SHA-256
global step
optimizer continuity
curriculum cursor
seed cursor
last completed quick eval
best retention-safe checkpoint
```

必须支持：

```text
train
checkpoint
exit
later resume
```

不允许：

```text
optimizer reset
global step reset
curriculum reset
seed reset
```

---

# 46. Tests

至少新增 / 保留：

```text
Stage E.1 bucket sampling
Strategic-heavy minimum share
seed disjointness
balanced seats
early-stop guard
promotion gate
best checkpoint selection
resume curriculum
optimizer continuity

shared tactical score API
Trade Lock conditional activation
Trade Lock no unconditional trigger
Captain Denial conditional activation
Captain Denial no unconditional trigger
Mayor Colonist Swing calculation
Mayor no unconditional trigger

SLD opening
SLD luxury differentiation
SLD Factory transition
SLD Harbor preference
SLD warehouse preservation

QB first Quarry
QB Construction Hut
QB borrowed Settler Quarry
QB Corn preference
QB diversified production
QB third/fourth Quarry logic
QB large-building race

ExpertBot hidden-info guard
ExpertBot determinism
battle-report export
battle-report gitignore
```

---

# 47. Full Validation

完成前：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

新增 Stage E.1 / ExpertBot 模块 targeted mypy 必须 PASS。

继续：

```text
Random rollout smoke
replay validation
battle-report replay validation
benchmark
```

既有 mypy 工具层问题可以单独披露，但不得把新增错误归入既有问题。

---

# 48. Suggested Run Paths

Track A：

```text
runs/ppo_baseline/stage_e1_retention_repair/
├── train/
├── milestones/
├── quick_eval/
├── formal_gate/
├── final_holdout/
├── determinism/
├── recovery/
└── pause_state.json
```

Track B：

```text
runs/expert_bot_calibration/v1/
├── sld/
├── qb/
├── crossplay/
└── scenarios/
```

Battle reports：

```text
runs/game_reports/expert_bots_v1/
```

全部 Git ignored。

---

# 49. Final Decision Rules

## Track A

```text
E1R:
PASS / PARTIAL PASS / FAIL
```

PASS：

```text
可冻结 E1R candidate
但不自动启动 E2
```

FAIL：

```text
D0 remains official champion
```

## Track B

```text
SLD:
CALIBRATED / NEEDS REVISION

QB:
CALIBRATED / NEEDS REVISION
```

只有行为符合设计，未来才允许进入 opponent pool。

---

# 50. Git Commit Strategy

建议：

```text
Commit 1:
Stage E.1 retention-repair curriculum / gates

Commit 2:
Shared expert tactical layer

Commit 3:
SLD / QB expert bots + behavior tests

Commit 4:
Calibration / battle-report validation

Commit 5:
Final report
```

禁止提交：

```text
.pt
runs/
battle reports
large replay logs
calibration artifacts
```

完成后 push 当前 branch。

不 merge，不 tag。

---

# 51. Required Final Report

默认：

```text
reports/15_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md
```

至少包含：

## Track A

```text
Starting D0
Failed E1 diagnostic
Curriculum bucket shares
Milestones
Early-stop status
Best checkpoint
Formal gate
RRR retention
SRR
SSR
SSS retention
D0³ improvement
ABC retention
seat stability
determinism
recovery
```

## Track B

```text
Shared tactical modules
SLD implementation
QB implementation
Behavioral scenarios
Calibration
Cross-play
Battle-report inspection
Hidden-info audit
Determinism
```

必须明确：

```text
Expert Bots were NOT used in Stage E.1 training or promotion.
```

---

# 52. Final Response Format

任务结束输出：

```text
Branch:

Commits:

Push status:


TRACK A — STAGE E.1

Starting champion:
D0

Starting SHA:

Added training steps:

Best checkpoint:

Best SHA:

RRR retention:

SRR:

SSR:

SSS retention:

D0³ improvement:

ABC retention:

Early-stop triggered:
YES / NO

Recovery:
PASS / FAIL

Determinism:
PASS / FAIL

E1R:
PASS / PARTIAL PASS / FAIL

Official champion after task:
D0 / E1R


TRACK B — HUMAN EXPERT BOT POOL V1

Shared tactics:
TRADE_LOCK
CAPTAIN_DENIAL
MAYOR_COLONIST_SWING

SLD:
CALIBRATED / NEEDS REVISION

QB:
CALIBRATED / NEEDS REVISION

SLD vs Random:

SLD vs Strategic:

QB vs Random:

QB vs Strategic:

Expert cross-play:

Behavior match:

Hidden-info audit:

ExpertBot determinism:

Battle reports:
LOCAL ONLY / GIT IGNORED

Expert Bots used in E1R training:
NO


Tests:

Benchmark:

Prompt:
prompts/12_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_PROMPT.md

Report:
reports/<actual_next_number>_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md

Git status:

NEXT READINESS:

NEXT RECOMMENDATION:
```

---

# Final Goal

本轮回答两个互相独立的问题：

## A

> 能否让 limited self-play 保留对 D0 的学习收益，同时不再牺牲面对 Strategic-heavy table 的能力？

## B

> 能否把资深玩家提供的两套真实战略，实现成行为可解释、确定性、无隐藏信息作弊的 Expert Bots？

只有两者分别验证清楚后，下一阶段才考虑：

```text
E1R historical self-play continuation
+
Human Expert Bot Pool as new opponent diversity
```

而不能在本轮混在一起训练。
