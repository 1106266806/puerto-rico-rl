# Codex 二次审计与修复提示词：Puerto Rico 4 人规则 / Pass 语义 / RL 策略空间

你现在接手的是一个**已经执行过 `DEVELOPMENT_PROMPT.md` 并已有完整实现的仓库**。

本次任务不是重新开发项目，也不是推倒重写，而是：

> **对现有实现进行一次面向“策略空间正确性”的专项审计，修复所有会让真人或 RL 被迫做出本不应强制的动作的问题，并同步补齐规则测试、action mask 测试、replay 测试和文档。**

尤其重点检查：

- Builder 有钱且存在可买建筑时，是否仍然可以 `PASS`；
- 其他角色阶段是否正确区分“可主动放弃”和“规则强制”；
- 紫色建筑能力是否被错误自动触发；
- RL action mask 是否错误地把 `PASS` 当成“没有其他动作时的 fallback”；
- engine 是否替策略做了本应由玩家 / AI 自己决定的“显然选择”。

本任务结束后，项目仍必须保持：

```text
Web UI
Bot
RL Adapter
        ↓
同一个 Headless Game Core
```

不要引入第二套规则。

---

# 一、开始前先做只读检查

先阅读：

```text
AGENTS.md
README.md
DEVELOPMENT_PROMPT.md
docs/product-spec.md
docs/rules-reference.md
docs/architecture.md
docs/action-model.md
docs/rl-interface.md
docs/test-matrix.md
docs/decisions.md
```

然后检查：

```bash
git status
git rev-parse HEAD
git log -1 --oneline
```

记录当前 commit 和 dirty state。

搜索所有与以下关键词相关的实现：

```text
pass
skip
decline
optional
mandatory
required
legal_actions
action_mask
can_build
affordable
must_ship
auto_advance
Hacienda
Hospice
University
Wharf
Builder
Trader
Settler
Captain
Mayor
Craftsman
Prospector
```

在修改任何代码前，先输出一份短审计计划。

---

# 二、本次最核心的设计原则

必须把以下原则当作硬约束：

## 规则引擎只负责“什么允许做”

不要替玩家 / Bot / RL 做策略决策。

下面这些行为如果规则允许放弃，就必须把“放弃”作为真实策略动作暴露出来：

```text
有钱可以买建筑 ≠ 必须买
有商品可以卖 ≠ 必须卖
有 plantation 可拿 ≠ 必须拿
有 Hacienda ≠ 必须使用
有 Hospice ≠ 必须使用
有 University ≠ 必须使用
有 Wharf ≠ 必须使用
```

而真正由规则强制的动作，才允许 engine 限制玩家：

```text
轮到选择角色时必须选择一个可用角色
Captain 阶段能合法装船时必须装
```

---

# 三、建立统一的 Optionality 模型

检查当前代码是否已经有统一的“决策可选性”语义。

如果没有，优先引入一个集中式模型，例如：

```python
from enum import Enum

class DecisionOptionality(Enum):
    REQUIRED = "required"
    OPTIONAL = "optional"
    REQUIRED_IF_POSSIBLE = "required_if_possible"
```

建议语义：

```text
REQUIRED
    玩家必须从当前合法动作中选择一个；
    不存在 PASS。

OPTIONAL
    即使存在其他合法动作，也必须允许主动 PASS / DECLINE。

REQUIRED_IF_POSSIBLE
    如果存在规则要求执行的合法动作，则不能 PASS；
    如果不存在任何该类动作，engine 自动推进，避免生成无意义 timestep。
```

不要为了形式主义强行重构全部代码。

如果当前架构已有等价机制，可以保留，但必须：

- 语义集中；
- 可测试；
- 文档化；
- 不依赖“legal_actions 是否为空”来猜是否能 PASS。

---

# 四、Builder 专项：必须允许“有钱也不买”

这是本次任务的第一优先级。

构造至少一个明确 golden state：

```text
Player:
  doubloons = 6

Available buildings:
  Small Market = affordable
  Hacienda = affordable
  Office = affordable
  Large Market = affordable
  Harbor = unaffordable
  Wharf = unaffordable
```

调用：

```python
actions = legal_actions(state, player_id)
```

必须同时包含：

```text
Build(SmallMarket)
Build(Hacienda)
Build(Office)
Build(LargeMarket)
PASS
```

绝对禁止这种逻辑：

```python
if affordable_buildings:
    return affordable_buildings
else:
    return [PASS]
```

正确语义应是：

```python
actions = affordable_buildings + [PASS]
```

或者当前架构中的等价实现。

### 必须添加 regression test

测试名建议明确，例如：

```text
test_builder_can_pass_even_when_affordable_buildings_exist
```

至少检查：

```text
money 不变
building inventory 不变
city spaces 不变
building supply 不变
actor 正确推进
event log 明确记录 pass
replay 可重放
```

---

# 五、Builder 的 RL action mask 必须同步正确

如果有固定 `action_id`：

确认 `PASS_BUILDER` 的含义稳定。

在上述“有可买建筑”的局面中：

```python
mask[PASS_BUILDER] == True
```

必须成立。

绝对禁止：

```python
mask[PASS_BUILDER] = not bool(affordable_buildings)
```

增加测试：

```text
test_builder_pass_mask_true_even_with_affordable_buildings
```

同时确认：

```text
semantic legal action set
==
decoded(mask == True) action set
```

至少在 Builder 随机状态上做 property / fuzz 检查。

---

# 六、Settler 专项：检查是否可主动放弃主行动

根据项目使用的原版 Basic Game 权威规则重新核对。

如果规则允许玩家放弃 Settler 行动，则：

即使存在合法 plantation / quarry：

```text
TakePlantation(...)
TakeQuarry(...)
PASS
```

也应同时存在。

重点检查错误模式：

```python
if choices:
    return choices
else:
    return [PASS]
```

如果当前实现符合规则，不要无意义改写。

需要：

```text
规则来源
实现位置
独立测试
RL mask 测试
```

全部对应。

---

# 七、Trader 专项：能卖不等于必须卖

构造局面：

```text
玩家有可合法出售的 goods
Trading House 有空间
```

检查：

```text
Sell(good)
PASS
```

是否同时合法。

特别检查：

- Office；
- Trading House 已存在同种货；
- Small Market；
- Large Market；
- 两个 Market 叠加；
- Trader privilege；
- 有可卖货时 `PASS` 是否仍存在。

增加测试，例如：

```text
test_trader_can_pass_even_when_legal_sale_exists
```

---

# 八、紫色建筑能力：检查所有“可选能力”是否错误自动触发

逐项检查：

```text
Hacienda
Hospice
Construction Hut
Office
Factory
University
Harbor
Wharf
Small / Large Warehouse
Small / Large Market
```

注意：

不是所有建筑能力都需要一个显式 `DECLINE` decision。

应按规则语义分类：

## A. 玩家主动选择是否使用

如果规则允许玩家决定“使用 / 不使用”，则必须暴露策略动作。

例如可能包括：

```text
USE_HACIENDA / DECLINE_HACIENDA
USE_HOSPICE / DECLINE_HOSPICE
USE_UNIVERSITY / DECLINE_UNIVERSITY
USE_WHARF / DECLINE_WHARF
```

具体以权威规则与当前 `rules-reference` 为准。

## B. 被动修正

如果能力是条件满足时自动修正结果，例如某些价格 / 计分 / 容量修正，则不应该制造无意义 `DECLINE`。

必须根据原版规则逐项核对，不能把“occupied 紫色建筑能力通常可选择不使用”简单粗暴实现成所有建筑都弹窗。

---

# 九、Hacienda 是重点

检查是否存在错误：

```text
拥有且 occupied Hacienda
→ Settler 自动抽暗置 plantation
```

如果玩家有权选择是否使用，则必须先给：

```text
USE_HACIENDA
DECLINE_HACIENDA
```

一旦选择 `USE_HACIENDA`：

- 再按规则执行 face-down draw；
- 不允许看完后又退回 `DECLINE`；
- hidden draw 不能提前泄漏给 observation / UI；
- replay 必须记录“选择使用”与后续随机结果可由 seed 重现。

添加：

```text
test_hacienda_can_be_declined
test_hacienda_use_is_committed_before_hidden_draw
```

---

# 十、University / Hospice / Wharf 专项

分别检查：

## University

如果使用建筑能力需要玩家选择：

```text
USE
DECLINE
```

必须存在。

不能因为买了建筑就自动获得额外 colonist。

---

## Hospice

不能因为拿到 plantation / quarry 就无条件自动放 colonist。

检查玩家是否可选择不使用。

---

## Wharf

这是非常重要的策略动作。

即使 Wharf 当前可使用，也不能：

```text
自动启用 Wharf
```

必须保留：

```text
USE_WHARF
DECLINE_WHARF
```

或当前架构中的等价语义。

因为玩家可能希望保留本 Captain phase 的 Wharf 使用机会，或根本不想在当前时点使用。

检查：

- 一 phase 最多一次；
- 使用时点；
- 与 physical cargo ship 的关系；
- Harbor；
- storage；
- goods type；
- decline 后后续是否仍按规则允许在同一 phase 的其他合法时点使用。

如当前规则明确规定时点不同，以权威规则为准。

---

# 十一、Captain：反向确认不能错误加入 PASS

本次任务虽然强调“别漏 Pass”，但同样必须避免“乱加 Pass”。

构造：

```text
Player has 2 Corn
Ship 5 already has 3 Corn
```

只要这是合法 shipment：

```text
Ship(Corn, Ship5)
```

则：

```text
PASS
```

必须非法。

测试：

```text
test_captain_cannot_pass_when_legal_shipment_exists
```

RL mask：

```text
mask[legal_shipment] == True
mask[PASS_CAPTAIN] == False
```

如果完全不存在合法 shipment：

优先让 engine：

```text
auto_advance()
```

不要为了形式统一创建一个没有策略意义的 forced-pass timestep。

---

# 十二、Role Selection：不能 Pass

轮到选角色时：

```text
CHOOSE_ROLE
```

必须是 `REQUIRED`。

只允许选择当前可用 role。

不应存在：

```text
PASS_ROLE
SKIP_ROLE_SELECTION
```

如果发现类似逻辑，修复并增加测试。

---

# 十三、Mayor：不要轻率套用 PASS 模板

Mayor 规则比 Builder / Trader 更复杂。

不要仅因为“多数角色 action 可选”就机械地：

```text
Mayor -> PASS
```

必须重新对照原版 Basic Game 规则与当前状态机，分别分析：

```text
领取 colonists
重新分配已有 colonists
新增 colonists 的合法摆放
San Juan
refill
```

尤其确认：

- 哪一部分是规则自动流程；
- 哪一部分是真实策略选择；
- 哪一部分可以放弃；
- 哪一部分不能通过 PASS 绕过 colonist placement obligation。

如果当前 Mayor 实现已经正确，不要为了“统一 optionality”破坏它。

将结论写入：

```text
docs/action-model.md
```

并增加至少 2 个专项测试证明没有被此次修改破坏。

---

# 十四、Craftsman：区分“角色 action”与“bonus choice”

检查当前实现是否把：

```text
生产
Craftsman privilege bonus good
Factory
```

混成一个自动动作。

需要按原版规则核对：

- 主生产 action 是否允许放弃；
- 一旦选择生产，哪些产量是自动按规则产生；
- Craftsman privilege 的 bonus good 是否必须 / 可选；
- 没有可选 bonus good 时应 auto-advance 还是生成空动作；
- Factory 是否是自动结算还是策略选择。

不要让 RL 对确定性结算做无意义选择，也不要吞掉真正有策略价值的选择。

---

# 十五、统一 Pass Semantic Action

如果当前项目用：

```python
None
-1
"skip"
```

等不稳定方式表示不同阶段的 Pass，考虑统一成 typed semantic action，例如：

```python
@dataclass(frozen=True)
class PassAction:
    decision_kind: DecisionKind
```

或项目当前架构中的等价设计。

目标：

- replay 中可明确看到谁在什么阶段主动 Pass；
- action codec 可稳定编码；
- event log 可分析；
- Web 可显示；
- Bot / RL 可学习。

如果现有设计已经稳定，则不要为了形式重构。

---

# 十六、Pass 和 Auto-Advance 必须区分

这是重要概念。

## Pass

表示：

> 玩家有真实策略选择，并主动选择“不做”。

必须：

- 进入 action log；
- 进入 replay；
- 可作为 RL action；
- 可进入训练统计。

例如：

```text
Builder PASS
Trader PASS
```

---

## Auto-Advance

表示：

> 当前规则状态没有任何策略选择。

例如：

```text
Prospector 非角色选择者
Captain 玩家没有任何合法 shipment
某个强制结算步骤
```

这种情况：

- 不应该要求 RL 输出 `PASS`；
- 不应该增加无意义 timestep；
- engine 应直接推进到下一个真实 decision。

检查现有实现是否把大量 auto-advance 错误做成 PASS。

---

# 十七、统计所有 DecisionKind

写一个临时或永久审计表，列出所有 `DecisionKind`：

```text
DecisionKind
Rule semantics
Optionality
Has explicit pass?
Auto-advance when no choice?
RL action id
Existing tests
```

将最终结果同步到：

```text
docs/action-model.md
```

建议形成类似：

| Decision | Optionality | Explicit PASS | Auto advance if no meaningful choice |
|---|---|---|---|
| CHOOSE_ROLE | REQUIRED | No | No |
| BUILD | OPTIONAL | Yes | N/A |
| TRADE | OPTIONAL | Yes | N/A |
| SHIP | REQUIRED_IF_POSSIBLE | No | Yes |
| ... | ... | ... | ... |

必须覆盖项目中真实存在的所有 decision kind，不能只填示例。

---

# 十八、Web UI 检查

确保前端没有自行推断：

```text
“有合法建筑 → 不显示 Pass”
```

UI 必须完全由 server / engine 返回的 decision + legal actions 驱动。

Builder 场景：

即使有 4 个 affordable buildings：

页面仍必须显示：

```text
跳过 / Pass
```

并可点击。

点击后：

- server 接受；
- engine 状态推进；
- event log 显示；
- replay 记录。

增加 Web / API 测试，至少覆盖 Builder Pass。

如果已有 E2E 框架，增加 E2E。

---

# 十九、Bot 检查

## RandomBot

如果当前 decision 是 optional：

`PASS` 必须作为合法 action 参与随机选择。

不要人为排除：

```python
actions = [a for a in actions if not is_pass(a)]
```

---

## HeuristicBot

允许 HeuristicBot：

```text
根据规则选择 PASS
```

例如 Builder：

- 当前能买弱建筑；
- heuristic 认为应攒钱；
- 可以 PASS。

不要求本次一定把 heuristic 做得很聪明。

但禁止 framework 层：

```text
“只要有可买建筑，就一定选评分最高的一个”
```

如果这是 HeuristicBot 自己的策略，可以存在；
如果这是 engine / policy wrapper 的强制逻辑，则必须修复。

---

# 二十、RL 检查：策略空间不能被 wrapper 缩窄

检查完整路径：

```text
engine legal actions
        ↓
ActionCodec
        ↓
action mask
        ↓
Policy
```

要求：

```text
engine 允许的真实策略动作
```

不能在 adapter 中被静默删除。

针对所有 optional decisions：

做以下断言：

```text
if engine exposes semantic PASS:
    corresponding stable action_id exists
    mask[action_id] == True
```

并随机抽取大量状态验证。

---

# 二十一、Action mask ↔ Engine 一致性回归

增加一个通用测试：

对大量通过 RandomBot / seeded replay 生成的中间状态：

```python
engine_actions = set(legal_actions(...))
masked_actions = set(
    codec.decode(i)
    for i in range(action_space_n)
    if mask[i]
)
```

在考虑明确的 canonical alias 后，必须等价。

重点统计：

```text
false negative:
engine 合法，但 mask=False

false positive:
engine 非法，但 mask=True
```

两者都必须是 0。

尤其关注所有 `PASS / DECLINE`。

---

# 二十二、Replay 回归

主动 Pass 必须进入 replay。

构造：

```text
Builder can buy buildings
→ PASS
→ later game continues
```

保存 replay。

新进程重放：

```text
same seed + same actions
```

必须：

```text
same state digest
same events
same final result
```

如果此次新增 / 修改 action schema：

- bump `action_schema_version`；
- 写 migration / incompatibility note；
- 不得 silent reinterpret 旧 replay。

如果 action semantics 没变，只是修合法性 bug，可根据项目版本策略决定是否 bump，但必须在 `docs/decisions.md` 记录。

---

# 二十三、必须增加“策略空间回归测试集”

新增一个明确的 test file，例如：

```text
tests/rules/test_optionality.py
```

或项目现有结构中的等价位置。

至少包含：

```text
Builder:
  can pass when affordable building exists

Trader:
  can pass when legal sale exists

Settler:
  按规则核对后的 optional 行为

Captain:
  cannot pass when shipment exists

Role selection:
  cannot pass

Hacienda:
  can decline if optional

Hospice:
  can decline if optional

University:
  can decline if optional

Wharf:
  can decline / defer if rules allow at that point
```

如果某项经规则核对后不是上述语义：

不要为了测试表格强行实现。

改成：

```text
RULE VERIFIED: actual semantics = ...
```

并在报告解释。

---

# 二十四、主动搜索“策略被自动替玩家决定”的代码

不要只搜 PASS。

搜索以下危险模式：

```python
max(...)
min(...)
best_...
optimal_...
sorted(...)[0]
first_affordable
cheapest
highest_score
if available: choose(...)
auto_build
auto_sell
auto_ship
auto_use
```

判断这些逻辑位于哪里。

允许：

```text
HeuristicBot
```

内部存在策略选择。

禁止：

```text
Game Core
Server orchestration
RL adapter
```

替任意玩家选择“最佳动作”，除非那一步实际上没有策略选择，只是确定性规则结算。

发现后逐项分类：

```text
RULE AUTOMATION
vs
STRATEGY AUTOMATION
```

策略自动化如果出现在 core / adapter，必须修复。

---

# 二十五、重新执行高风险角色 regression

本次修改后，至少重新运行：

```text
Builder tests
Trader tests
Captain tests
Settler tests
Mayor tests
Wharf / Hacienda / University / Hospice tests
end-game tests
replay tests
RL mask tests
```

不能只运行新加的 `optionality` 测试。

---

# 二十六、Random rollout

修复后至少运行：

```bash
python scripts/play_random_games.py --games 1000 --seed 0
```

如果机器性能足够，可增加到：

```text
10000 games
```

记录：

```text
completed
crashes
deadlocks
invariant failures
mask mismatches
mean decisions/game
max decisions/game
```

特别关注：

- 新增 PASS 后是否出现无限 PASS；
- Mayor micro-action 是否出现循环；
- Wharf decline 是否导致 phase 卡死；
- optional decisions 是否允许玩家永久阻塞游戏。

---

# 二十七、防止“无限 Pass”

允许 PASS 不等于允许游戏停滞。

必须检查：

```text
Builder PASS
→ 当前玩家 Builder action 结束
→ 下一玩家
```

而不是：

```text
Builder PASS
→ 同一个 decision 再出现
→ PASS
→ 同一个 decision...
```

每个显式 PASS 都必须消费掉当前玩家在该 decision / phase 的这次机会，除非规则明确允许之后再次被询问。

对所有新增 PASS 建立：

```text
progress test
```

确保状态机向前推进。

---

# 二十八、性能回归

新增 Pass / Decision 抽象后重新运行：

```bash
python scripts/benchmark_env.py
```

比较修改前后（如果有基线）。

不要为了统一 Optionality 在每一步引入：

```text
deepcopy
大量 JSON
HTTP
昂贵反射
```

如果性能明显下降，分析原因。

规则正确性优先，但不能破坏 headless RL 架构。

---

# 二十九、文档更新

至少更新：

```text
docs/action-model.md
docs/rl-interface.md
docs/test-matrix.md
docs/decisions.md
```

明确写出核心原则：

> `PASS` 是真实策略动作，不是“没有别的合法动作时才出现”的 fallback。

以及：

> `Auto-advance` 表示没有策略选择，不应浪费 RL timestep。

---

# 三十、最终输出修复报告

在仓库根目录生成：

```text
OPTIONALITY_AUDIT_REPORT.md
```

格式：

```markdown
# Puerto Rico Optionality / Pass 策略空间审计报告

## 结论

**VERDICT:** PASS / FAIL

一句话说明：

---

## 审计 commit

- Before:
- After:
- Dirty tree:

---

## 发现的问题

### P0 / P1 / P2
- ...

---

## Decision Optionality Matrix

| Decision | Rule Semantics | Explicit PASS | Auto Advance | RL Mask | Result |
|---|---|---|---|---|---|
| ... |

---

## Builder 专项

### 有可买建筑时 PASS
- Engine:
- API:
- Web:
- RL mask:
- Replay:
- Result:

---

## Trader 专项
...

## Settler 专项
...

## Captain 反向检查
...

## Purple Buildings

| Building | Optional ability? | Implemented correctly? | Tests | Result |
|---|---|---|---|---|
| Hacienda | | | | |
| Hospice | | | | |
| University | | | | |
| Wharf | | | | |
| ... | | | | |

---

## Strategy Automation Audit

列出所有发现的：

- engine auto-best choice
- adapter filtering
- server auto-choice

以及是否修复。

---

## Action Mask Equivalence

- states checked:
- false positives:
- false negatives:
- PASS mismatches:
- result:

---

## Replay Regression

- explicit pass replay:
- cross-process:
- state digest:
- result:

---

## Random Rollout

- games:
- deadlocks:
- invariant failures:
- max decisions/game:
- result:

---

## 性能

- before:
- after:
- regression:

---

## 新增 Regression Tests

- ...

---

## 实际执行命令

```bash
...
```

逐条记录 PASS / FAIL。

---

## 修改文件

- ...

---

## 剩余风险

- ...

---

## 是否允许进入 RL 训练

**PPO / MAPPO prototype:** YES / NO

**Self-play:** YES / NO

原因：
```

---

# 三十一、验收标准

本次任务只有以下全部满足才算完成：

- [ ] Builder 在有可买建筑时仍能 PASS；
- [ ] Builder PASS 在 RL mask 中合法；
- [ ] Builder PASS 可通过 Web / API 执行；
- [ ] Builder PASS 被 replay 记录并可确定性重放；
- [ ] Trader optional action 按规则正确；
- [ ] Settler optional action 按规则核对并正确；
- [ ] Captain 能装时没有 PASS；
- [ ] Role Selection 没有 PASS；
- [ ] Mayor 没被机械加入错误 PASS；
- [ ] Craftsman 的主行动 / bonus / 自动结算区分正确；
- [ ] Hacienda 等可选紫色建筑能力没有被错误自动触发；
- [ ] Wharf 策略选择时点正确；
- [ ] 所有 DecisionKind 都有 Optionality 审计结果；
- [ ] PASS 与 Auto-Advance 明确分离；
- [ ] core / server / RL adapter 不替玩家选择“当前最优动作”；
- [ ] action mask 与 engine legal actions 无 false positive / false negative；
- [ ] 新增 PASS 不导致死循环；
- [ ] 1000 局 RandomBot rollout 无新回归；
- [ ] replay deterministic；
- [ ] 文档同步更新；
- [ ] `OPTIONALITY_AUDIT_REPORT.md` 已生成。

---

# 三十二、重要纪律

本次不是“让测试过”。

如果现有实现和原版规则冲突：

```text
规则 > 现有代码 > 现有测试
```

先确认权威规则，再修代码和测试。

不要：

- 为了统一设计而改变正确规则；
- 将所有阶段都粗暴加入 PASS；
- 将所有紫色建筑都粗暴加入 DECLINE；
- 把“没有选择”建模成 RL PASS；
- 在 HeuristicBot 之外加入“自动选最优”；
- 为了避免改 action schema 而保留错误策略空间；
- 隐藏失败测试；
- 修改与本任务无关的功能。

---

# 最终目标

这次修改的核心不是增加一个按钮。

核心是保证：

> **RL 的策略空间与真实《波多黎各》玩家拥有的策略空间一致。**

尤其要确保 AI 可以学出：

```text
现在有钱可以买普通建筑
但我选择 PASS
保留资金
等下一轮购买关键建筑
```

而不是被环境逼成：

```text
只要买得起
就必须买一个“当前评分最高”的建筑
```

如果环境把一个合法的长期战略选择删掉，再强的 PPO / MAPPO / self-play 都无法把它学回来。

现在开始：先只读审计现有实现，再修改；最终提交代码、tests、docs 和 `OPTIONALITY_AUDIT_REPORT.md`。
