# 14_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_PROMPT.md

## Mission

执行：

```text
Stage E.3 — Expert Bot Pool v3 Completion
+
Retention-Aware PPO Repair Protocol Design
```

本阶段不进行新的长时间 PPO 主训练。

分为两条严格隔离的工作线：

```text
Track A — Human Expert Bot Pool v3
把 SLD / QB / HHE 从“主战略正确的第一版”
升级成有完整中盘、终盘、Plan B、fallback、对手威胁判断的成熟冻结版本。

Track B — Retention-Aware PPO Repair Protocol
把 Prompt 13 的诊断结果转成下一轮可执行训练协议，
重点保护角色选择、生产→交易→航运转换、Mayor/colonist 使用、
终局剩余 goods/money、建筑容量利用、游戏节奏等能力。
```

只有 Track A 完成冻结、Track B protocol 验证通过后，
下一 Prompt 才允许正式把 Expert Bots 纳入 PPO opponent pool 并进行新一轮训练。

---

# 1. Authoritative Inputs

开始前必须读取：

```text
AGENTS.md
reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md
reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md
reports/15_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md
reports/16_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_REPORT.md
prompts/12_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_PROMPT.md
prompts/13_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_PROMPT.md
docs/architecture.md
docs/action-model.md
docs/rl-interface.md
```

不得覆盖、重编号或重写历史 Prompt / Report。

---

# 2. Current Official Champion

继续保持：

```text
ID: D0
global step: 1,300,000
SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

本阶段不得 promotion，不得替换 D0。

---

# 3. Archive Naming

本 Prompt：

```text
prompts/14_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_PROMPT.md
```

默认报告：

```text
reports/17_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_REPORT.md
```

正式归档前检查实际 max 编号并使用 `max + 1`。

---

# 4. Git

建议新分支：

```text
feature/ppo-stage-e3-expertbots-v3-repair-protocol
```

从包含 Prompt 13 最终诊断与 Expert Bot Pool v2 的最新安全 commit 创建。

禁止：

```text
修改 main
merge
tag
force push
history rewrite
```

保留用户已有未跟踪 Prompt 文件，不擅自提交。

---

# 5. No Long PPO Training

本阶段禁止：

```text
长时间 PPO training
resume failed E1/E1R training
resume P2 training
league training
full self-play
ExpertBot curriculum training
```

允许：

```text
protocol dry-run
small smoke rollout
evaluator validation
fixed diagnostic evaluation
Expert Bot calibration
scenario tests
battle report inspection
```

---

# TRACK A — HUMAN EXPERT BOT POOL V3

# 6. Expert Bots

升级：

```text
SLD → SLD v2
QB  → QB v2
HHE → HHE v2
```

目标冻结为：

```text
Human Expert Bot Pool v3
```

---

# 7. Design Principle

三个 Bot 必须保持不同战略人格。

不得全部变成：

```text
StrategicHeuristicBot with different names
```

推荐结构：

```text
Generic Strong-Play Base Layer
+
Shared Tactical Layer
+
Bot-Specific Strategy Layer
+
Bot-Specific Plan B
+
Endgame Policy
```

---

# 8. Generic Strong-Play Base Layer

所有 Expert Bot 必须具备通用评分基础：

```text
Immediate Economic Value
Expected VP Value
Future Economic Value
Strategy Synergy
Opponent Denial
Future Flexibility
Worker Efficiency
Role Opportunity Cost
Resource Waste
Endgame Value
Game Pace
Opponent Threat
```

概念上：

```text
Action Score
=
Immediate Value
+ Expected VP
+ Economy
+ Strategy Synergy
+ Denial
+ Flexibility
+ Endgame Value
- Opportunity Cost
- Waste
```

各 Bot 通过 phase / tendency 改变权重。

---

# 9. Money Marginal Value

所有 Bot 根据：

```text
current money
planned purchases
remaining rounds
expected Builder opportunities
```

估计金币边际价值。

避免：

```text
最后一轮仍为了 +5 金放弃 +4 VP Captain
```

---

# 10. VP Conversion Value

引入：

```text
vp_conversion_value
```

比较：

```text
Trader income
Builder purchase
Captain shipping
Large-building purchase
```

最终能转换成多少胜分。

---

# 11. Shared Tactical Layer v2

保留：

```text
T01 TRADE_LOCK
T02 CAPTAIN_DENIAL
T03 MAYOR_COLONIST_SWING
```

新增：

```text
T04 ENDGAME_ACCELERATION
T05 ENDGAME_DELAY
T06 OPPONENT_THREAT
```

全部是 score modifier，不是无条件触发器。

---

# 12. ENDGAME_ACCELERATION

如果：

```text
自己领先
+
已把大部分经济转成 VP
+
继续拖延对手收益更大
```

提高：

```text
Captain
填满城市
消耗 colonist supply
推进 VP chip exhaustion
```

的价值。

---

# 13. ENDGAME_DELAY

如果：

```text
自己暂时落后
+
已有未兑现经济
+
即将购买大型建筑或关键发动机
```

降低快速结束游戏动作的价值。

---

# 14. OPPONENT_THREAT

所有 Expert Bot 必须考虑：

```text
如果我不拿这个角色
哪个对手最可能拿？
他能获得多少收益？
```

至少识别：

```text
Coffee/Tobacco + Market → Trader threat
大量 goods → Captain threat
大量空位 → Mayor threat
可买大型建筑 → Builder threat
Factory/Harbor engine → Craftsman/Captain threat
```

只使用 public information。

---

# 15. Generic Fallback

如果没有特殊战略规则触发：

不得选择第一个合法行动。

必须使用通用：

```text
role scoring
building scoring
plantation/quarry scoring
Mayor allocation
Trader scoring
Captain/storage scoring
```

并综合：

```text
own gain
opponent gain
future conversion
strategy synergy
game phase
endgame pressure
```

---

# 16. Generic Colonist Allocation

Mayor 分配至少考虑：

```text
production chain completion
Factory
Harbor
Market
Quarry
large-building activation
unused production building
tile efficiency
San Juan overflow
```

优先完成“两个工人一起才真正产生价值”的生产链。

---

# 17. Plan B Framework

每个 Bot 必须定义：

```text
PRIMARY PLAN
PLAN B
ABORT CONDITIONS
```

不得死磕主路线。

---

# 18. SLD v2

主路线保持：

```text
Corn
+
one low good
+
one differentiated luxury good
↓
Trader / Market
↓
Factory
↓
Harbor / Small Warehouse
↓
Captain / VP
```

Plan B 至少包括：

```text
Luxury route blocked
→ 转 diversified Factory / shipping

Factory 太晚无法回本
→ 放弃 Factory，直接转 VP

Harbor 太晚
→ 根据 remaining Captain phases 判断是否放弃
```

明确 phase：

```text
OPENING
LOW-GOODS SETUP
LUXURY COMMITMENT
PRE_FACTORY CASH ENGINE
POST_FACTORY SHIPPING ENGINE
ENDGAME
```

---

# 19. QB v2

主路线保持：

```text
Quarry foundation
+
Construction Hut / borrowed Settler
+
杂货生产供血
+
Small/Large Market or Factory
+
3 Quarry planned
+
4th Quarry conditional
+
Large-building race
```

新增：

```text
cash_needed_for_next_build_targets
quarry_marginal_value
large-building expected VP
```

Plan B：

```text
Quarry 获取失败
→ 转普通建筑经济

大型建筑被抢
→ 转其他大型建筑 / 高效率中型建筑 / Captain VP
```

不得因为是建筑流就忽略明显航运收益。

---

# 20. HHE v2

主路线保持：

```text
1 Quarry
↓
Hacienda + Hospice
↓
fast plantation expansion
↓
Mayor fills empty Hacienda tiles
↓
adaptive production
↓
Large Market / Factory
↓
early Captain power spike
```

必须新增：

```text
EXPANSION_STOP_RULE
```

若：

```text
island nearly full
worker shortage severe
production buildings lag
remaining rounds low
new random plantation marginal value low
Captain/VP opportunity much higher
```

降低 Settler / expansion priority。

Plan B：

```text
Hacienda random tiles poor + colonist bottleneck
→ 停止扩张
→ 用已有生产转 Craftsman/Captain
```

动态评估：

```text
Residence
Fortress
```

但不得 always Residence。

---

# 21. Expert Bot Calibration v3

完善后重新 calibration：

```text
SLD v2 vs RRR
SLD v2 vs SSS
QB v2 vs RRR
QB v2 vs SSS
HHE v2 vs RRR
HHE v2 vs SSS
SLD + QB + HHE + R
SLD + QB + HHE + S
SLD + QB + HHE + D0
```

建议增加：

```text
SLD/QB/HHE pairwise outrank matrix
```

---

# 22. Calibration Goal

不是要求三个 Bot 都击败 Strategic。

要求：

```text
明显减少低级决策
保持流派人格
中盘/终盘行为合理
Plan B 可触发
终局资源浪费下降
```

---

# 23. Calibration Metrics

除：

```text
first-place
average rank
VP
margin
```

增加：

```text
terminal unused money
terminal unused goods
unused building capacity
shipping VP
trading income
role frequencies
game length
end condition
```

---

# 24. Human-Readable Evidence

每个 Bot 至少输出：

```text
5–10 个代表性行为证据
```

例如：

```text
SLD 在 luxury route blocked 时切换 Plan B
QB 在 Quarry 边际价值过低时放弃继续拿 Quarry
HHE 在人口严重不足时停止扩张
```

---

# 25. Local Battle Reports

保存：

```text
runs/game_reports/expert_bots_v3/
```

全部：

```text
LOCAL ONLY
GIT IGNORED
```

至少：

```text
SLD v2 vs SSS
QB v2 vs SSS
HHE v2 vs SSS
SLD + QB + HHE + S
SLD + QB + HHE + D0
```

每 Round 继续记录：

```text
money
VP chips
buildings
workers
plantations/quarries
goods
San Juan
semantic actions
```

---

# 26. Freeze Expert Bot Pool v3

只有三个 Bot 都：

```text
scenario tests PASS
hidden-info audit PASS
determinism PASS
battle-report inspection PASS
behavior match PASS
```

才允许冻结：

```text
SLD_v2
QB_v2
HHE_v2
```

并记录：

```text
strategy ID
version
source commit
config hash
behavior manifest
```

---

# TRACK B — RETENTION-AWARE PPO REPAIR PROTOCOL

# 27. Carry Forward Prompt 13 Diagnosis

下一轮 protocol 必须显式针对：

```text
Role-selection shift
Economy greed / delayed VP conversion
Shipping timing regression
Trading conversion regression
Colonist allocation regression
Building-plan mismatch
Production-structure mismatch
Game-pace mismatch
Style matchup / ecology sensitivity
```

不得重新退回“只看 first-place / average rank”。

---

# 28. No Behavior Cloning

下一轮 PPO 不要求模仿 D0。

禁止：

```text
force role frequency to match D0
force Trader/Captain count to match D0
```

behavior metrics 只做：

```text
collapse guard
retention guard
diagnostic signal
```

不是 imitation objective。

---

# 29. Future Opponent Pool

Track B 只设计，不训练：

```text
R
S
D0
A
B
C
SLD_v2
QB_v2
HHE_v2
```

Expert Bots 只有 Track A freeze PASS 后才可进入未来正式 training pool。

---

# 30. Future Curriculum Buckets

至少设计四个 bucket。

## Historical PPO

```text
D0 + A + B
D0 + A + C
D0 + B + C
A + B + C
D0 + D0 + A/B/C
```

## Strategic Heavy

```text
S + S + S
S + S + D0
S + S + A/B/C
```

## Human Expert Styles

仅在 Expert Pool v3 READY 后：

```text
SLD + QB + HHE
SLD + QB + S
SLD + HHE + S
QB + HHE + S
SLD + QB + D0
SLD + HHE + D0
QB + HHE + D0
```

## Mixed Anchors

```text
S + D0 + Expert
R + S + Expert
D0 + A/B/C + Expert
```

---

# 31. Behavior Retention Guards

未来正式 checkpoint gate 除结果指标外，
至少包含 SSS 的：

```text
terminal unused goods
terminal unused money
shipping VP
Trader selection / conversion
Mayor usage
unused building capacity
```

Mixed Strategic：

```text
S + D0 + A
S + S + D0
```

作为 secondary guards。

---

# 32. Role-Selection Guard

重点监控：

```text
Builder
Mayor
Trader
Captain
Craftsman
```

按：

```text
early
mid
late
endgame
```

统计。

但不得要求固定频率。

只有：

```text
相对 baseline 极端漂移
+
outcome / conversion 同时恶化
```

才 fail/warn。

---

# 33. Conversion Guard

正式 checkpoint 必须检查：

```text
goods produced
goods sold
goods shipped
terminal unused goods
terminal unused money
shipping VP
trading income
```

防止再次出现：

```text
经济发展更大
但经济→VP 转换更差
```

---

# 34. Colonist / Capacity Guard

至少：

```text
Mayor frequency
colonists gained
unused building capacity
empty important production slots
```

如果：

```text
建更多建筑
但终局空建筑更多
```

需要 flag。

---

# 35. Game-Pace Guard

至少：

```text
average rounds
end-condition distribution
```

如果：

```text
游戏更长
+
终局剩余 goods/money 更多
+
排名没有改善
```

标记：

```text
DELAYED CONVERSION / PACE MISMATCH
```

---

# 36. Future Checkpoint Selection

禁止：

```text
latest == best
```

分两层：

```text
Layer 1:
hard retention / health filters

Layer 2:
strength selection
```

Hard filters：

```text
SSS non-collapse
Random retention
historical retention
illegal=0
NaN/Inf=0
determinism PASS
recovery PASS
```

再综合：

```text
first
rank
margin
mixed-expert performance
conversion metrics
seat stability
```

---

# 37. Protocol Dry-Run

本阶段必须小规模验证：

```text
opponent registry
bucket sampler
ExpertBot identity
seed isolation
balanced seats
behavior metrics extraction
checkpoint gate API
behavior guard API
```

不得进行正式长跑。

---

# 38. Seed Plan

提前建立：

```text
TRAIN_SEEDS
MILESTONE_EVAL_SEEDS
STRATEGIC_GUARD_SEEDS
EXPERT_GUARD_SEEDS
FINAL_HOLDOUT_SEEDS
DETERMINISM_SEEDS
RECOVERY_SEEDS
```

必须与此前正式 ranges 自动 disjoint。

---

# 39. Tests

至少：

```text
generic expert fallback scoring
money marginal value
VP conversion value
ENDGAME_ACCELERATION
ENDGAME_DELAY
OPPONENT_THREAT

SLD Plan B
SLD phase transitions
SLD late Factory/Harbor abort

QB cash target
QB quarry marginal value
QB large-building evaluation
QB Plan B

HHE expansion stop
HHE Plan B
HHE game-pace response
HHE Residence/Fortress evaluation

Expert Pool v3 freeze registry
Expert Bot version/config hash
hidden-info audit
determinism
battle-report gitignore

future opponent pool registry
bucket sampling
seed disjointness
behavior retention guard
conversion guard
colonist/capacity guard
game-pace guard
checkpoint two-layer selection
```

---

# 40. Full Validation

完成前：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

新增代码 targeted mypy 必须 PASS。

继续：

```text
Random rollout smoke
cross-process replay
battle report replay validation
benchmark
```

---

# 41. Run Paths

Expert Bot v3：

```text
runs/expert_bot_calibration/v3/
runs/game_reports/expert_bots_v3/
```

Protocol dry-run：

```text
runs/ppo_baseline/stage_e3_repair_protocol/
├── dry_run/
├── evaluator_validation/
├── guard_validation/
└── seed_manifests/
```

全部 Git ignored。

---

# 42. Final Track A Decision

分别输出：

```text
SLD v2:
FROZEN / NEEDS REVISION

QB v2:
FROZEN / NEEDS REVISION

HHE v2:
FROZEN / NEEDS REVISION
```

只有三个都 FROZEN：

```text
Expert Bot Pool v3:
READY
```

否则：

```text
NOT READY
```

---

# 43. Final Track B Decision

输出：

```text
Retention-Aware PPO Repair Protocol:
READY / NEEDS REVISION
```

READY 需要：

```text
bucket sampler validated
ExpertBot registry validated
behavior metrics available
guard logic tested
seed isolation PASS
determinism PASS
no long PPO training performed
```

---

# 44. No Training / No Promotion Statement

最终报告必须明确：

```text
Long PPO training performed:
NO

Champion promotion:
NO

Official champion:
D0

Expert Bots used in formal PPO training:
NO
```

---

# 45. Git Commit Strategy

建议：

```text
Commit 1:
generic expert strong-play / shared tactical v2

Commit 2:
SLD/QB/HHE v2 behavior and Plan B

Commit 3:
Expert Bot Pool v3 calibration/freeze

Commit 4:
retention-aware PPO repair protocol and guards

Commit 5:
final report
```

禁止提交：

```text
runs/
battle reports
replay logs
large evaluation artifacts
checkpoints
```

normal push 当前 branch。

不 merge，不 tag。

---

# 46. Required Final Report

默认：

```text
reports/17_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_REPORT.md
```

至少包含：

## Track A

```text
Generic Strong-Play Base Layer
Shared Tactics T01–T06
SLD v2 primary plan / Plan B / endgame / calibration / freeze
QB v2 primary plan / Plan B / endgame / calibration / freeze
HHE v2 primary plan / Plan B / expansion stop / endgame / calibration / freeze
Expert Pool v3 final registry
```

## Track B

```text
Prompt 13 diagnosis carried forward
future opponent pool
curriculum buckets
sampling rules
behavior guards
conversion guards
colonist/capacity guards
game-pace guards
checkpoint selection
seed plan
dry-run validation
```

---

# 47. Final Response Format

任务结束输出：

```text
Branch:

Commits:

Push status:


TRACK A — EXPERT BOT POOL V3

Shared tactics:
T01 TRADE_LOCK
T02 CAPTAIN_DENIAL
T03 MAYOR_COLONIST_SWING
T04 ENDGAME_ACCELERATION
T05 ENDGAME_DELAY
T06 OPPONENT_THREAT

SLD v2:
FROZEN / NEEDS REVISION
Calibration:
Behavior match:
Plan B:
Endgame:

QB v2:
FROZEN / NEEDS REVISION
Calibration:
Behavior match:
Plan B:
Endgame:

HHE v2:
FROZEN / NEEDS REVISION
Calibration:
Behavior match:
Expansion stop:
Plan B:
Endgame:

Expert Bot Pool v3:
READY / NOT READY


TRACK B — RETENTION-AWARE PPO REPAIR PROTOCOL

Opponent pool:

Curriculum buckets:

Behavior guards:

Conversion guards:

Colonist/capacity guards:

Game-pace guards:

Checkpoint selection:

Dry-run:
PASS / FAIL

Protocol:
READY / NEEDS REVISION


Long PPO training performed:
NO

Expert Bots used in formal PPO training:
NO

Official champion:
D0

Tests:

Benchmark:

Battle reports:
LOCAL ONLY / GIT IGNORED

Prompt:
prompts/14_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_PROMPT.md

Report:
reports/<actual_next_number>_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_REPORT.md

Git status:

NEXT READINESS:

NEXT RECOMMENDATION:
```

---

# Final Goal

本阶段完成两件事：

## A

把 SLD / QB / HHE 从：

```text
有明确开局/主战略的 Expert Bot
```

升级成：

```text
有中盘
有终盘
有 Plan B
有通用 fallback
有对手威胁
有游戏节奏判断
```

的成熟 Human Expert Bot Pool。

## B

把 Prompt 13 发现的：

```text
角色选择漂移
经济→VP 转换不足
Trader/Captain 转换不足
Mayor/colonist 使用差异
建筑容量浪费
游戏节奏失配
```

变成下一轮 PPO 训练真正可执行的 retention-aware protocol。

只有：

```text
Expert Bot Pool v3 READY
+
Repair Protocol READY
```

后，
下一 Prompt 才允许正式开始新一轮 PPO curriculum training。
