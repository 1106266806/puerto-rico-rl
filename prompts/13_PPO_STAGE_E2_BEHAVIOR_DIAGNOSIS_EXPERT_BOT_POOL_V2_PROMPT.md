# 13_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_PROMPT.md

## Mission

执行下一阶段：

```text
Stage E.2 — Behavior Diagnosis
+
Human Expert Bot Pool v2 — HHE Implementation & Calibration
```

本阶段**不进行新的主 PPO 训练**。

目标分成两条严格隔离的工作线：

```text
Track A — Behavior Diagnosis
诊断：
为什么 self-play / historical PPO 优化会提升 D0³ 表现，
却持续损害 SSS Strategic-heavy retention？

Track B — Human Expert Bot Pool v2
新增 ExpertBot_03：
HaciendaHospiceExpansionBot（HHE）
农庄民宿扩张流机器人

只实现、校准、看战报；
不进入 Track A；
不进入任何 PPO training opponent pool。
```

当前正式冠军仍然是：

```text
D0
global step = 1,300,000

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

不得因为后续 checkpoint global step 更高而替换 D0。

---

# 1. Authoritative Inputs

开始前必须读取：

```text
AGENTS.md
reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md
reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md
reports/15_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md
prompts/11_PPO_STAGE_E_LIMITED_SELF_PLAY_PROMPT.md
prompts/12_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_PROMPT.md
docs/architecture.md
docs/action-model.md
docs/rl-interface.md
```

如果实际文件编号/路径有变化，以仓库为准。

不得覆盖、重编号或重写历史 Prompt / Report。

---

# 2. Archive Naming

本 Prompt 归档为：

```text
prompts/13_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_PROMPT.md
```

默认最终报告：

```text
reports/16_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_REPORT.md
```

正式归档前检查实际 max 编号，使用实际 `max + 1`。

Prompt / Report 编号独立。

---

# 3. Git Branch

建议新分支：

```text
diagnosis/ppo-stage-e2-behavior-expertbots-v2
```

以最新包含 Stage E.1 / Expert Bot v1 基础设施的安全 commit 为代码起点。

开始前：

```bash
git status
git branch --show-current
git log -8 --oneline --decorate
```

如果分支不存在：

```bash
git switch -c diagnosis/ppo-stage-e2-behavior-expertbots-v2
git push -u origin diagnosis/ppo-stage-e2-behavior-expertbots-v2
```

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

# 4. No Main Training In This Task

本 Prompt 禁止：

```text
PPO main training
resume D0 training
resume failed E1 training
resume 1.350M / 1.375M repair training
E2 self-play training
league training
Expert Bot curriculum training
```

本轮只允许：

```text
evaluation
replay
behavior statistics
diagnostic analysis
scenario tests
ExpertBot_03 implementation/calibration
```

---

# TRACK A — BEHAVIOR DIAGNOSIS

# 5. Policies To Diagnose

至少比较三个 checkpoint。

## P0 — Official Champion D0

```text
ID: D0
global step: 1,300,000
SHA:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

## P1 — Failed Stage E E1

```text
ID: E1_failed_1550k
global step: 1,550,000
SHA:
B6E19883D48A0D13EE98F64B1FCE6CDEB2A12A82C9F8FCAEC7790104D646993C
```

只用于诊断。

## P2 — E.1 Repair 1.350M

定位 Stage E.1：

```text
global step = 1,350,000
```

checkpoint。

报告记录：

```text
exact path
SHA-256
metadata
```

这是重点 checkpoint，因为它对 D0³ 明显改善，但 SSS retention 明显失败。

如果 1.350M checkpoint 不存在：
不得重训生成；使用现存 closest safe diagnostic checkpoint，并披露差异。

---

# 6. Core Diagnostic Question

必须回答：

> P1 / P2 相比 D0，究竟学会了哪些更适合 historical PPO / D0³ 的行为，
> 同时又丢掉了哪些面对 Strategic-heavy table 所需的行为？

禁止只输出：

```text
SSS win rate lower
```

必须落到行为层。

---

# 7. Ecosystems

至少：

```text
ECO_A:
policy + D0 + D0 + D0
简称 D0³

ECO_B:
policy + S + S + S
简称 SSS
```

建议增加：

```text
ECO_C:
policy + A + B + C

ECO_D:
policy + S + D0 + A

ECO_E:
policy + S + S + D0
```

用于判断 Strategic 数量增加时行为是否逐步恶化。

---

# 8. Seed Isolation

建立新的：

```text
DIAG_PRIMARY_SEEDS
DIAG_REPLAY_SEEDS
DIAG_BOOTSTRAP_SEEDS
EXPERT_V2_CALIBRATION_SEEDS
EXPERT_V2_REPORT_SEEDS
DETERMINISM_SEEDS
```

不得重复此前正式 ranges，包括：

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
31000–31003
32000–32007
33000–33015
34000–34003
35000–35003
36000–36007
37000–37004
```

如果仓库还有其他正式 ranges，一并排除。

---

# 9. Evaluation Protocol

每个 policy × ecosystem：

```text
same seeds
balanced learner seats
deterministic masked argmax
exact ties preserved
same engine/ruleset/schema
```

P0/P1/P2 必须 same-protocol same-seed 比较。

---

# 10. Outcome Metrics

保留：

```text
first-place
joint-first
average rank
average VP
score margin
seat stability
pairwise outrank
game length
```

但本阶段重点是行为统计。

---

# 11. Role Choice Diagnostics

统计：

```text
Builder
Settler
Mayor
Craftsman
Trader
Captain
Prospector
```

角色选择频率。

按：

```text
early
mid
late
endgame
```

拆分。

建议同时按 round 与 normalized game progress 展示。

---

# 12. Builder Diagnostics

统计：

```text
buildings purchased per game
average build cost
effective quarry discount
first key building round
building category frequencies
unoccupied building rate
large-building purchase rate
```

检查 self-play 后是否出现经济/建筑节奏漂移。

---

# 13. Plantation / Quarry Diagnostics

统计：

```text
plantations acquired
quarries acquired
corn
indigo
sugar
tobacco
coffee
occupied tile rate
empty tile rate
goods concentration
goods diversity
```

---

# 14. Mayor / Colonist Diagnostics

统计：

```text
Mayor frequency
new colonists gained
San Juan colonists
occupied buildings
occupied plantations/quarries
valuable empty slots
production-chain activation
Factory activation timing
Harbor activation timing
```

只做 replay 后处理，不改变 PPO 行为。

---

# 15. Production Diagnostics

统计：

```text
Craftsman frequency
goods produced per Craftsman
unique goods produced
production per game
first production round
production by good type
Factory income events
Factory income total
```

---

# 16. Trader Diagnostics

至少：

```text
Trader frequency
successful sales
average sale value
total trading income
Small/Large Market bonus income
Trade Lock opportunities
Trade Lock captures
Trade Lock missed opportunities
opponents denied by full Trading House
```

Trade Lock opportunity 可通过 replay 后处理定义，不改变 policy。

---

# 17. Captain Diagnostics

至少：

```text
Captain frequency
goods shipped
VP chips from shipping
shipping VP per Captain
distinct goods shipped
forced shipment events
goods discarded
high-value goods lost
Captain Denial opportunities
captures
missed opportunities
```

---

# 18. Economy / VP Curves

每局记录并聚合：

```text
money after each round
VP chips after each round
goods inventory
occupied production capacity
```

重点对比：

```text
D0 vs P2 in D0³
D0 vs P2 in SSS
```

寻找：

```text
经济领先但 VP 转换延迟
金币堆积
商品堆积
生产领先却不上船
```

等现象。

---

# 19. Game Pace Diagnostics

统计：

```text
total rounds
end condition frequency
colonist-supply end
VP-chip end
city-building-slot end
```

如果 SSS 更快结束，进一步比较：

```text
money at end
unused goods
unused building capacity
unconverted economic advantage
```

---

# 20. Action-Level Divergence

选取固定 diagnostic states，通过相同 replay prefix/public state，让：

```text
D0
P1
P2
```

分别计算：

```text
legal actions
selected action
top-k action probabilities
```

重点提取：

```text
D0 与 P2 选择不同
且对 SSS / D0³ 有解释价值
```

的 10–30 个代表案例。

每个记录：

```text
state summary
role/phase
legal actions
D0 selection
P1 selection
P2 selection
probabilities if available
diagnostic interpretation
```

---

# 21. Replay Case Selection

本地挑选：

```text
D0 strong win vs SSS
D0 close game vs SSS
P2 bad loss vs SSS
P2 best game vs SSS
D0 representative game vs D0³
P2 strong win vs D0³
P1 representative loss vs SSS
P1 representative win vs D0³
```

保存：

```text
runs/game_reports/stage_e2_diagnosis/
```

不进 Git。

---

# 22. Root-Cause Classification

最终允许多选：

```text
A. role-selection shift
B. economy greed / delayed VP conversion
C. shipping timing regression
D. trading behavior regression
E. colonist allocation regression
F. building-plan mismatch
G. production-structure mismatch
H. opponent-specific exploitation
I. game-pace mismatch
J. style matchup / non-transitivity
K. insufficient evidence
```

每项必须有数据证据。

---

# 23. Repair Recommendations

Track A 只提出下一轮训练设计，不实际训练。

每个建议必须对应具体发现。

禁止无证据大改：

```text
reward
network architecture
observation schema
action schema
```

---

# TRACK B — HUMAN EXPERT BOT POOL V2

# 24. ExpertBot_03

新增：

```text
中文：
农庄民宿扩张机器人

英文：
HaciendaHospiceExpansionBot

简称：
HHE
```

本轮只实现 / 校准，不进入 PPO training。

---

# 25. HHE Core Strategy

```text
早期 1 个 Quarry
↓
Hacienda
+
Hospice
↓
快速扩张 plantation
↓
Hospice 让正常 Settler tile 立即带 colonist
↓
Hacienda extra tile 扩大土地规模
↓
Mayor 补 Hacienda 随机空田
↓
更早形成大量 occupied plantations
↓
更早生产更多 goods
↓
更早进入 Captain 发力期
```

---

# 26. Critical Rule Check — Hacienda + Hospice

必须验证：

```text
Hacienda extra face-down plantation
DOES NOT trigger Hospice
```

正确流程：

```text
Hacienda:
+1 random face-down plantation
NO Hospice colonist

Normal Settler tile:
+1 selected plantation/quarry
Hospice may add colonist to THIS normal tile
```

如果 simulator 不一致，先修 core rule，并加 regression test。

---

# 27. HHE Hidden Information

HHE 不得读取：

```text
hidden plantation deck
future RNG
opponent secret VP
```

不得预知 Hacienda 暗抽结果。

---

# 28. HHE Quarry Strategy

```text
Quarry #1:
HIGH / planned

Quarry #2:
CONDITIONAL

Quarry #3+:
normally low
```

第二 Quarry 只在 combo 已搭好、仍有建筑成本压力且不会拖慢生产/航运节奏时提高价值。

---

# 29. HHE Combo Building Priority

```text
Hacienda + Hospice
```

有组合加成。

已有 Hacienda：

```text
Hospice priority ↑↑
```

已有 Hospice：

```text
Hacienda priority ↑↑
```

仍需考虑现金、工人、其他关键建筑。

---

# 30. HHE Settler Preference

combo online 后：

```text
Settler preference = HIGH
```

因为每个 Settler phase 都可能获得：

```text
Hacienda extra plantation
+
normal selected tile
+
Hospice colonist on normal tile
```

但仍与其他角色比较收益。

---

# 31. HHE Random Expansion Adaptation

不固定 Sugar/Coffee 路线。

逻辑：

```text
先扩张
↓
看实际 plantation composition
↓
动态补 production buildings
```

例如 Sugar 多则提高 Sugar Mill，Tobacco 多则提高 Tobacco Storage。

---

# 32. HHE Colonist Pressure

HHE 会快速产生大量需要工人的位置。

因此：

```text
MAYOR_COLONIST_SWING = VERY HIGH
```

尤其：

```text
多个高价值空田
+
Craftsman 本轮未发生
+
colonist ship = players + 1
```

时显著提高 Mayor 价值。

仍不得硬触发。

---

# 33. HHE Economy Choice

核心：

```text
Large Market
OR
Factory
```

如果实际可生产 goods 种类多：

```text
Factory priority ↑
```

如果有稳定高价值交易商品：

```text
Large Market priority ↑
```

允许都买，但都不是必买。

---

# 34. HHE Production / Shipping Power Spike

HHE 的中期优势：

```text
occupied plantation 数较早增加
↓
Craftsman 总产量领先
↓
Captain 发力期提前
```

建议：

```text
EARLY Captain = LOW-MEDIUM
COMBO ONLINE + production advantage = HIGH
MIDGAME = HIGH / VERY HIGH
```

主要目标是利用自身产量刷 VP，而不是 Captain Denial。

---

# 35. HHE Shared Tactical Tendencies

```text
TRADE_LOCK:
MEDIUM

CAPTAIN_DENIAL:
LOW-MEDIUM

MAYOR_COLONIST_SWING:
VERY HIGH
```

全部为倾向，不是无条件动作。

---

# 36. HHE Game-Pace Side Effect

专门记录：

```text
colonist consumption
game length
colonist-end frequency
average colonists controlled
colonist supply depletion timing
```

验证 HHE 是否真的加快工人消耗和整局节奏。

---

# 37. HHE Large Building Synergy

不要错误实现：

```text
large buildings = 更多工位
```

HHE 的大建筑协同主要是终局价值。

重点考虑：

```text
Residence
```

因为 HHE 往往有很多 plantations/quarries。

如果 colonists 很多：

```text
Fortress
```

也可提高。

其他大建筑按实际得分估算。

不得无脑固定 Residence。

---

# 38. HHE Scenario Tests

至少：

```text
Hacienda extra tile does NOT trigger Hospice
normal Settler tile DOES trigger Hospice when legal
hidden plantation deck guard
first Quarry preference
second Quarry conditional
Hacienda priority
Hospice priority
combo synergy
Settler preference after combo online
random plantation adaptation
production building adaptation
Mayor colonist-pressure response
Large Market vs Factory decision
early production advantage
Captain power spike
Residence synergy
game-pace / colonist depletion tracking
```

---

# 39. Expert Bot Pool v2 Calibration

Pool：

```text
SLD
QB
HHE
```

全部：

```text
hand-authored
deterministic
untrained
public-information-only
```

至少：

```text
HHE vs RRR
HHE vs SSS
SLD + QB + HHE + R
SLD + QB + HHE + S
SLD + QB + HHE + D0
```

建议 pairwise outrank matrix。

记录：

```text
first-place
average rank
VP
score margin
seat stability
game length
end-condition frequency
colonist depletion
```

---

# 40. HHE Calibration Criterion

最终：

```text
HHE:
CALIBRATED / NEEDS REVISION
```

CALIBRATED 依据：

```text
行为符合设计
规则正确
hidden-info audit PASS
determinism PASS
scenario tests PASS
battle report inspection PASS
```

不是要求胜率高。

---

# 41. Local Battle Reports

目录：

```text
runs/game_reports/expert_bots_v2/
```

全部：

```text
LOCAL ONLY
GIT IGNORED
DO NOT COMMIT
DO NOT PUSH
```

至少：

```text
HHE vs RRR
HHE vs SSS
SLD + QB + HHE + R
SLD + QB + HHE + S
```

每 Round 继续记录：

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

HHE 额外记录：

```text
Hacienda extra tile event
whether Hospice applied
colonist source
occupied vs empty plantations
colonist supply remaining
```

---

# 42. Track Isolation

必须验证：

```text
HHE absent from PPO training
SLD/QB/HHE absent from diagnostic policies except explicit exploratory tables
```

报告明确：

```text
Expert Bots used in PPO training:
NO
```

---

# 43. Determinism

Track A：

```text
same checkpoint
same seeds
same ecology
same seat
→ same hash/results
```

Track B：

```text
same state
same HHE config
→ same action
```

Battle report：

```text
same replay
→ same core Markdown
```

---

# 44. Required Tests

至少：

```text
diagnostic seed disjointness
same-protocol checkpoint comparison
role-frequency aggregation
game-phase normalization
building diagnostics
plantation/quarry diagnostics
Mayor/colonist diagnostics
production diagnostics
Trader diagnostics
Captain diagnostics
economy curve aggregation
game-end aggregation
action divergence extraction
diagnostic determinism

Hacienda-Hospice rule regression
Hacienda hidden deck guard
HHE deterministic action
HHE combo scoring
HHE Settler preference
HHE production adaptation
HHE Mayor pressure
HHE Factory/Large Market decision
HHE shipping transition
HHE Residence synergy
HHE game-pace tracking

Expert Bot pool v2 isolation
battle-report gitignore
```

---

# 45. Full Validation

完成前：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

新增 diagnosis / HHE 代码 targeted mypy 必须 PASS。

继续：

```text
Random rollout smoke
cross-process replay
battle-report replay validation
benchmark
```

---

# 46. Run Paths

Track A：

```text
runs/ppo_baseline/stage_e2_diagnosis/
├── evaluations/
├── behavior_metrics/
├── divergence_cases/
├── replay_samples/
├── bootstrap/
└── determinism/
```

Track B：

```text
runs/expert_bot_calibration/v2/
├── hhe/
├── expert_crossplay/
├── scenarios/
└── validation/
```

Battle reports：

```text
runs/game_reports/stage_e2_diagnosis/
runs/game_reports/expert_bots_v2/
```

全部 ignored。

---

# 47. No Champion Promotion

本阶段：

```text
不得 promotion
不得替换 D0
不得创建 E2 champion
```

Official champion 始终：

```text
D0
```

---

# 48. Required Final Report

默认：

```text
reports/16_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_REPORT.md
```

至少包含：

## Track A

```text
D0 identity
P1 identity
P2 identity
ecosystem protocols
outcome metrics
role analysis
Builder analysis
plantation/quarry analysis
Mayor/colonist analysis
production analysis
Trader analysis
Captain analysis
economy/VP curves
game pace
end conditions
action divergence cases
root-cause classification
evidence-backed repair recommendations
```

必须明确回答：

```text
Why does P2 improve vs D0³ but regress vs SSS?
```

证据不足时写：

```text
INCONCLUSIVE
```

## Track B

```text
HHE implementation
Hacienda/Hospice rule verification
scenario tests
hidden-info audit
determinism
calibration
expert crossplay
battle reports
game-pace effect
```

---

# 49. Suggested Git Commits

建议：

```text
Commit 1:
Stage E.2 diagnostic metrics and replay analysis

Commit 2:
HHE expert bot + Hacienda/Hospice rule tests

Commit 3:
Expert Bot Pool v2 calibration and validation

Commit 4:
Final diagnosis report
```

禁止提交：

```text
runs/
.pt
battle reports
replay logs
large evaluation artifacts
```

完成后 push 当前 diagnosis branch。

不 merge，不 tag。

---

# 50. Final Response Format

任务结束输出：

```text
Branch:

Commits:

Push status:


TRACK A — STAGE E.2 DIAGNOSIS

Policies:
D0:
P1 E1_failed:
P2 repair checkpoint:

D0³ diagnosis:

SSS diagnosis:

Major behavioral differences:
1.
2.
3.
4.
5.

Root-cause classification:

Role-selection shift:
FOUND / NOT FOUND / INCONCLUSIVE

Economy greed / delayed VP conversion:
FOUND / NOT FOUND / INCONCLUSIVE

Shipping timing regression:
FOUND / NOT FOUND / INCONCLUSIVE

Trading regression:
FOUND / NOT FOUND / INCONCLUSIVE

Colonist allocation regression:
FOUND / NOT FOUND / INCONCLUSIVE

Building-plan mismatch:
FOUND / NOT FOUND / INCONCLUSIVE

Production-structure mismatch:
FOUND / NOT FOUND / INCONCLUSIVE

Game-pace mismatch:
FOUND / NOT FOUND / INCONCLUSIVE

Style matchup / non-transitivity:
FOUND / NOT FOUND / INCONCLUSIVE

Recommended repair:

No training performed:
YES

Official champion:
D0


TRACK B — EXPERT BOT POOL V2

HHE:
CALIBRATED / NEEDS REVISION

Hacienda + Hospice rule:
PASS / FAIL

HHE vs Random:

HHE vs Strategic:

SLD + QB + HHE + R:

SLD + QB + HHE + S:

SLD + QB + HHE + D0:

Colonist/game-pace effect:

Hidden-info audit:

Determinism:

Battle reports:
LOCAL ONLY / GIT IGNORED

Expert Bots used in PPO training:
NO


Tests:

Benchmark:

Prompt:
prompts/13_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_PROMPT.md

Report:
reports/<actual_next_number>_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_REPORT.md

Git status:

NEXT READINESS:

NEXT RECOMMENDATION:
```

---

# Final Goal

本轮不是继续“试着训强一点”。

而是先回答：

> 为什么当前 PPO 在学习打历史 PPO / D0 时，
> 会系统性丢失 Strategic-heavy 能力？

并把答案落到：

```text
角色选择
经济节奏
生产
交易
船长
工人
建筑
游戏结束速度
```

等可观察行为上。

同时把第三个人类专家战略：

```text
Hacienda + Hospice 扩张流
```

实现成可解释、确定性、无隐藏信息作弊的 ExpertBot_03。

只有诊断足够清楚后，下一轮才允许重新设计训练。
