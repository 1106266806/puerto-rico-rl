# Codex 开发主提示词：Puerto Rico 4 人可视化 + RL-ready 引擎

你现在是这个项目的首席开发 Agent。请在当前 Git 仓库中开发一个完整的《波多黎各（Puerto Rico）》原版 Basic Game **标准 4 人模式**数字版，并从架构第一天就为后续强化学习（Reinforcement Learning, RL）自我对抗训练做好接口。

最终目标是训练出一个**在真实规则和真实信息边界内，能够击败我朋友**的强机器人。当前任务不是立即训练最强模型，而是先交付一个：

> **规则正确、可视化可玩、可确定性重放、可 headless 高速运行、可直接接 RL 的游戏平台。**

请把规则引擎当作未来训练系统最重要的基础设施，而不是把它当作 Web 游戏的附属代码。

---

## 先执行这些动作

开始写代码前：

1. 阅读仓库根目录 `AGENTS.md`。
2. 检查当前仓库结构、已有代码、依赖、README、测试和 `git status`。
3. 如果仓库已经存在实现，不要推倒重写；先评估可复用部分。
4. 如果是空仓库，按 `AGENTS.md` 建立合理项目骨架。
5. 先创建或更新以下文档：
   - `docs/product-spec.md`
   - `docs/rules-reference.md`
   - `docs/architecture.md`
   - `docs/action-model.md`
   - `docs/rl-interface.md`
   - `docs/test-matrix.md`
   - `docs/decisions.md`
6. 在 `docs/rules-reference.md` 中建立“规则事实 → 实现模块 → 测试用例”的映射。
7. 使用 Rio Grande Games 原版 / Basic Game 英文规则作为主要事实源。不要依赖记忆补规则；如可联网，请核对原始规则资料。
8. 不要复制规则书大段原文；结构化整理和自行总结即可。
9. 写出一个分阶段 execution plan，再开始第一阶段实现。

如果你发现规则歧义：

- 先核对权威规则；
- 无法确认时，在 `docs/decisions.md` 记录歧义；
- 不要私自发明规则；
- 不影响其他工作的情况下继续开发；
- 只有真正阻塞时才向我提出一个简洁、具体的问题。

---

# 产品范围

## 目标版本

只实现：

- Puerto Rico 原版 Basic Game；
- 4 players；
- 标准建筑；
- 标准角色；
- 标准商品、种植园、采石场、殖民者、贸易所和货船规则。

当前阶段明确不做：

- 扩展；
- 替代紫色建筑；
- 2 / 3 / 5 人变体；
- house rules；
- 移动端 App；
- 账号系统；
- 公网 matchmaking；
- 云端训练集群；
- 大规模神经网络训练；
- MCTS。

架构可以为后续功能留接口，但不要过度设计。

---

# 产品形态

第一阶段最终应能：

1. 浏览器打开一个可视化 Puerto Rico 游戏；
2. 创建一局标准 4 人游戏；
3. 选择 seat 为 Human / RandomBot / HeuristicBot；
4. 至少支持 `1 Human + 3 RandomBot` 完整打完一局；
5. 支持 `4 RandomBot` 在无 UI 状态下自动跑完；
6. 可以指定 seed 重新开始；
7. 可以导出 replay；
8. 可以重新加载 replay 并得到相同结果；
9. 可以在开发模式查看完整 debug state；
10. 普通玩家模式严格遵守隐藏信息。

---

# 请采用的总体架构

采用：

```text
                    ┌────────────────────┐
                    │     React Web      │
                    └─────────┬──────────┘
                              │ HTTP / WS
                    ┌─────────▼──────────┐
                    │   FastAPI Server   │
                    └─────────┬──────────┘
                              │
                     semantic actions
                              │
              ┌───────────────▼───────────────┐
              │      Headless Game Core       │
              │ rules / state / events / RNG  │
              └───────────────┬───────────────┘
                              │
             ┌────────────────┼────────────────┐
             │                │                │
      ┌──────▼──────┐  ┌──────▼──────┐ ┌─────▼──────┐
      │ Random Bot  │  │ HeuristicBot│ │ RL Adapter │
      └─────────────┘  └─────────────┘ └─────┬──────┘
                                              │
                                   PPO / MAPPO / self-play
                                           （后续）
```

硬约束：

- `core` 不依赖 Web；
- `core` 不依赖 RL framework；
- `core` 不依赖 PyTorch；
- RL 不通过 HTTP 推进游戏；
- Web 不实现规则；
- Server 不拥有第二套规则；
- 所有 action 都必须由 engine 验证。

---

# 推荐技术栈

如仓库没有既有约束，优先采用：

## Backend / Core

- Python 3.12+
- `uv`
- `pytest`
- `hypothesis`
- FastAPI
- Ruff
- mypy 或 pyright，二选一并配置好

核心优先使用 Python 标准结构：

- dataclass
- Enum / IntEnum
- typed containers
- 明确 domain errors

Pydantic 主要用于 API 边界。

## Frontend

- TypeScript
- React
- Vite

UI 美术请使用原创的简洁桌游风格：

- CSS；
- SVG；
- 几何图形；
- 文本与 icon。

不要下载或提交官方扫描图、卡牌图或整版游戏美术。

---

# 标准 4 人规则锚点

把下面内容写成自动化测试，而不仅是注释。

## Setup

4 人局：

- 4 players；
- 每人 3 doubloons；
- Governor：Indigo；
- 第二位玩家：Indigo；
- 第三、第四位玩家：Corn；
- 100 VP public supply；
- 75 colonists in supply；
- Colonist ship 初始 4；
- Cargo ships：5、6、7；
- face-up plantations：5；
- quarries：8；
- 7 role cards：
  - Settler
  - Mayor
  - Builder
  - Craftsman
  - Trader
  - Captain
  - Prospector
- 每轮 4 张 role 被选择；
- 剩余 3 张 role 每张 +1 doubloon；
- Governor 顺时针轮换。

## Buildings

完整实现原版 `49` 栋建筑。

### 生产建筑

总数 `20`，数量、cost、VP、colonist slots 与生产能力必须从权威规则 / 游戏板资料结构化核对。

### 小型紫色建筑

12 种，每种 2 栋：

- Small Market
- Hacienda
- Construction Hut
- Small Warehouse
- Hospice
- Office
- Large Market
- Large Warehouse
- Factory
- University
- Harbor
- Wharf

### 大型紫色建筑

5 种，每种唯一：

- Guild Hall
- Residence
- Fortress
- Customs House
- City Hall

大型建筑：

- 占两个相邻 city spaces；
- 算一栋 building；
- 自身 VP 即使 unoccupied 也结算；
- 特殊终局奖励只有 occupied 时生效。

---

# 隐藏信息设计

这个机器人最终要真正和朋友玩，因此禁止 omniscient cheating。

普通 observation 不允许包含：

- hidden plantation deck 的顺序；
- 对手 secret VP chip 总数；
- 任何只存在于 engine 内部而桌面上不可知的信息。

需要同时提供三种 view：

```text
omniscient_debug_state
rules_visible_observation
perfect_public_recall_observation  # 可选但建议
```

其中：

- `omniscient_debug_state` 只允许测试与显式 Debug spectator；
- `rules_visible_observation` 是严格桌游可见信息；
- `perfect_public_recall_observation` 可以额外总结由公开事件历史严格推导出的信息，但不能读取秘密字段。

普通 API 与 RL 默认禁止返回 omniscient state。

---

# 先设计游戏状态机，不要从 UI 开始写规则

我要一个显式 decision-driven engine。

建议：

```python
state = new_game(config, seed)

while not state.game_over:
    decision = next_decision(state)
    actions = legal_actions(state, decision.actor)
    action = policy.act(...)
    transition = apply_action(state, action)
```

引擎负责自动推进所有无选择步骤，直到：

- 需要某个玩家选择；
- 或到 terminal。

核心概念：

```python
GameState
PlayerState
DecisionRequest
Action
Transition
GameEvent
Replay
```

不要将“当前页面弹窗是什么”作为游戏状态机。

---

# Decision / Action 设计

请先在 `docs/action-model.md` 画出完整状态机，再实现。

需要覆盖至少以下决策族：

```text
CHOOSE_ROLE

SETTLER:
  HACIENDA_OPTION
  CHOOSE_PLANTATION_OR_QUARRY
  HOSPICE_OPTION

MAYOR:
  COLONIST_ALLOCATION

BUILDER:
  CHOOSE_BUILDING_OR_PASS
  UNIVERSITY_OPTION

CRAFTSMAN:
  CHOOSE_BONUS_GOOD

TRADER:
  CHOOSE_GOOD_OR_PASS

CAPTAIN:
  CHOOSE_SHIPMENT
  WHARF_OPTION / WHARF_SHIPMENT
  STORAGE_PLAN
```

如果经过规则核对发现某些选择可以自动化或需要进一步拆分，请以规则正确性为准调整。

---

# Mayor 的组合动作

Mayor allocation 是 RL 动作空间最危险的地方之一。

核心引擎应允许一个语义清晰的完整方案，例如：

```python
SubmitColonistAllocation(...)
```

UI 可通过拖拽 / 点击编辑 allocation，然后一次 submit。

RL adapter 可以将它拆成 micro-decisions，例如：

```text
select source
select destination
move / place
...
confirm
```

但请保证：

- micro-step 有明确上界；
- 不允许 agent 无限来回移动造成 episode 不结束；
- 可以 canonicalize；
- 最终 allocation 必须由 engine 完整校验；
- 有空 tile slots 时不能非法把 colonists 留在 San Juan。

---

# Captain 必须重点实现

Captain 是整个项目最容易出现“看起来能玩但规则错”的地方。

请为以下情况分别建立 golden tests：

1. 玩家有可装货物时不能 pass；
2. 一艘实体船只允许一种 goods；
3. 不同实体船不能装同一种 goods；
4. 空船选择与已有同类船的限制；
5. 必须遵守最大可装载数量约束；
6. 一名玩家在一个 Captain phase 可轮到多次；
7. 每桶货物 1 VP；
8. Captain privilege 整个 phase 只奖励一次；
9. Harbor 每次实际 shipment action 的奖励；
10. Wharf 与实体船共存；
11. Wharf 一 phase 只能用一次；
12. Wharf 选择的 goods 可以和实体船货种相同；
13. Warehouse 不允许玩家逃避强制 shipping；
14. phase 结束才进行 storage；
15. Small Warehouse；
16. Large Warehouse；
17. 两者叠加；
18. 完全装满的实体船在 phase 结束时清空；
19. 未装满的实体船保留到下一个 Captain phase；
20. VP supply 用完后的额外得分继续正确记录；
21. 对手秘密 VP 不通过普通 API 泄露。

---

# 紫色建筑能力

每个紫色建筑能力都实现为独立、可测试规则。

必须有组合交互测试，例如：

```text
Hacienda + Construction Hut + Hospice
Small Market + Large Market
Small Warehouse + Large Warehouse
Harbor + Wharf
Builder privilege + quarry + University
Office + Trader
Factory + goods scarcity
```

不要只测试单建筑 happy path。

---

# Quarry / Builder

必须核对并测试：

- occupied quarry 才产生 discount；
- building 所在价格列限制 quarry discount 最大值；
- Builder role privilege 与 quarry discount 叠加；
- building cost 不能低于 0；
- 每名玩家一个 Builder phase 最多建 1 栋；
- 同一玩家不能拥有同名建筑两栋；
- building supply 会减少；
- 大型建筑占两格；
- 第 12 city space 触发 end flag，但整轮继续按规则完成。

所有 cost / column / VP 数据都从统一 `BUILDING_CATALOG` 读取。

---

# Event log

所有公开动作都产生结构化 event。

例如：

```python
RoleChosen
RoleBonusCollected
PlantationTaken
BuildingBuilt
ColonistsAllocated
GoodsProduced
GoodSold
GoodsShipped
VictoryPointsEarned
CargoShipCleared
GameEndTriggered
GameEnded
```

Event 要用于：

- Web 动画 / 日志；
- replay；
- 调试；
- perfect public recall；
- 后续训练分析。

不要把自然语言字符串当作唯一 event 数据。

---

# Replay

每局保存：

```text
ruleset_version
engine_version
seed
seat configuration
semantic actions
event log
final scores
state hash
```

要求：

```text
same seed + same semantic action sequence
=> same final state hash
```

写：

```bash
python scripts/validate_replays.py
```

并有自动测试。

---

# Bot 抽象

定义统一 policy interface。

例如：

```python
class Policy(Protocol):
    def act(
        self,
        observation,
        decision,
        legal_action_mask,
    ) -> int:
        ...
```

第一阶段至少：

## RandomBot

只在 legal mask 中均匀随机选择。

## HeuristicBot

写一个不追求高手水平、但明显好于完全随机的规则型 bot。

它的目的：

- 让我先在可视化页面中有一个“像在玩”的对手；
- 作为未来 RL 的第一条 baseline；
- 作为 regression opponent。

启发式必须在 `bots/`，不能进入 engine。

---

# RL-ready 接口

当前阶段必须完成 RL 环境接口，但不用大规模训练。

我希望后续可以这样使用：

```python
env = PuertoRicoEnv()

obs, info = env.reset(seed=42)

while not env.done:
    agent = env.agent_selection
    obs = env.observe(agent)
    mask = env.action_mask(agent)
    action = policy(obs, mask)
    env.step(action)
```

请兼容或容易适配 PettingZoo AEC。

至少提供：

```text
reset(seed)
agent_selection
observe(player_id)
legal_action_mask(player_id)
step(action_id)
terminated
truncated
final_scores
ranking
episode_stats
```

---

# Semantic action 与固定 action id

核心 action 必须是 typed semantic action。

RL 额外实现：

```python
ActionCodec.encode(...)
ActionCodec.decode(...)
ActionCodec.legal_action_mask(...)
```

绝对禁止：

```python
action_id = index_in_current_legal_actions
```

因为这个下标会随着状态变化，不是稳定策略输出空间。

要求：

```text
action_schema_version
observation_schema_version
```

写入：

- replay；
- checkpoint metadata；
- tournament metadata。

即使现在还没有 checkpoint，也要先把版本字段设计好。

---

# Observation 设计

先做清晰、稳定、正确的结构化 observation，不要一开始就纠结最优神经网络。

观察信息可组织为：

```text
global:
  round
  governor
  current role
  current actor
  role availability
  role doubloon bonuses
  visible plantation market
  quarry count
  colonist supply
  colonist ship
  VP supply
  goods supply
  trading house
  cargo ships

players[4]:
  relative seat
  money
  goods
  plantations
  quarries
  buildings
  colonist occupancy
  san_juan
  selected role
  own secret VP or hidden marker
```

RL adapter 应使用“当前 agent 为 seat 0”的 canonical player rotation，降低 seat bias。

同时保留真实 absolute seat id 供 replay / UI 使用。

---

# Reward 先做成插件

核心 engine 不输出训练 shaping reward。

RL wrapper 第一版提供：

```text
winner_only
terminal_rank
terminal_score_margin
```

并允许完全关闭 / 自定义。

不要把：

- 金钱；
- 建筑数量；
- 生产数量；
- 每一步即时 VP

直接硬编码成训练 reward。

后续是否 shaping 由训练实验决定。

---

# Web 产品

我要的是一个“桌游桌面”，不是后台管理 dashboard。

## 桌面中央

展示：

- roles；
- role doubloon bonus；
- plantation market；
- quarry；
- colonist supply / ship；
- VP supply；
- goods supply；
- Trading House；
- 3 Cargo Ships。

## 四周玩家区域

每位玩家：

- 名称 / seat；
- Governor；
- money；
- goods；
- plantation / quarry；
- city buildings；
- colonists；
- San Juan；
- selected role；
- 当前 actor 状态。

VP：

- 自己显示；
- 对手隐藏。

## UI interaction

当前 decision 出现时：

- 高亮所有合法目标；
- 非法目标不能点；
- 用简洁说明提示“当前阶段 / 当前 actor / 需要做什么”；
- optional action 才出现 Pass；
- Captain 可装货时绝不能错误出现 Pass；
- Mayor allocation 应有清晰的“确认分配”操作；
- 最近 event log 可展开；
- 可显示 seed；
- 可 restart；
- 可导出 replay。

## Debug spectator

允许显式开启：

```text
?debug=1
```

或开发环境按钮。

Debug mode：

- 可看隐藏 VP；
- 可看 hidden deck；
- 必须有醒目的 DEBUG / OMNISCIENT 标签；
- 普通模式绝不复用这个响应对象。

---

# Server API

设计 authoritative server。

建议至少：

```text
POST /api/games
GET  /api/games/{id}
GET  /api/games/{id}/decision
GET  /api/games/{id}/legal-actions
POST /api/games/{id}/actions
GET  /api/games/{id}/events
GET  /api/games/{id}/replay
```

如果适合，可增加 WebSocket：

```text
WS /api/games/{id}/stream
```

Bot 自动行动可以由 server orchestration 调用 engine + policy。

不要让 engine 自己 import Web server。

---

# 测试策略

测试比 UI polish 优先级高。

## Rule unit / golden tests

请覆盖所有角色、建筑与高风险组合。

## Invariants

至少验证：

```text
resource counts never negative
island spaces <= 12
city spaces <= 12
cargo load <= capacity
one goods type per physical ship
no duplicate goods type across physical ships
no duplicate building per player
colonists conserved
goods conserved
building supply conserved
legal actions are executable
illegal actions are rejected
terminal state rejects normal actions
```

## Random rollout

完成：

```bash
python scripts/play_random_games.py --games 1000 --seed 0
```

如果 1000 局发现错误：

- 修 bug；
- 将该 seed 固化成 regression test；
- 重新跑。

不要简单跳过失败 seed。

## Replay

随机生成若干完整局：

- 保存 replay；
- 新 engine instance 重放；
- 比较最终 state hash 与关键 intermediate hashes。

---

# 性能基准

实现：

```bash
python scripts/benchmark_env.py
```

输出：

```text
games/s
decisions/s
mean decisions/game
p50 simulation time/game
p95 simulation time/game
RSS memory
```

不要一开始追求极限，但要保证 RL path：

```text
Python process -> core
```

而不是：

```text
Python -> HTTP -> JSON -> Web server -> core
```

---

# 实施顺序

不要一次性写几千行然后最后才测试。

按以下里程碑推进。

## Milestone A — Project skeleton + rule spec

交付：

- 项目结构；
- pyproject；
- frontend scaffold；
- docs；
- catalog；
- 4-player setup tests；
- 基础 state / action / event types。

验收后再继续。

## Milestone B — Headless engine vertical slice

先跑通：

```text
new game
-> role choice
-> 一个 role phase
-> next player role choice
-> round end
```

建立 deterministic seed / event / replay 骨架。

## Milestone C — Complete seven roles

逐个完成：

- Settler
- Mayor
- Builder
- Craftsman
- Trader
- Captain
- Prospector

每完成一个 role：

- unit test；
- golden test；
- random smoke。

## Milestone D — Complete all 49 buildings

先 production，再 12 small violet，再 5 large violet。

每个建筑有：

- catalog data；
- implementation；
- tests；
- rules-reference mapping。

## Milestone E — Full-game correctness

完成：

- end conditions；
- final scoring；
- tie-break；
- hidden information；
- 1000+ random games；
- deterministic replay。

此时先证明“引擎是真的 Puerto Rico”。

## Milestone F — Bots

完成：

- RandomBot；
- HeuristicBot；
- 4-bot headless orchestration。

## Milestone G — Server + Web

完成一个真正可玩的浏览器页面：

```text
1 Human + 3 Bots
```

以及：

- event log；
- replay；
- restart seed；
- debug spectator。

## Milestone H — RL adapter

完成：

- stable action codec；
- action mask；
- observation；
- canonical seat rotation；
- reward wrappers；
- PettingZoo AEC compatibility；
- vector / batch 接口预留；
- RL interface tests。

## Milestone I — Final verification

运行全部：

```text
format
lint
typecheck
unit tests
rule tests
property tests
integration tests
1000-game random rollout
replay validation
web build
backend smoke test
benchmark
```

修完所有问题后再宣布当前阶段完成。

---

# Definition of Done

你最终必须给我一个可以实际使用的仓库，而不是 demo。

只有全部满足才完成：

- [ ] 4 人标准 Basic Game setup 正确；
- [ ] 七角色全部完成；
- [ ] 49 栋原版建筑全部完成；
- [ ] Quarry / discount 正确；
- [ ] Captain 全规则正确；
- [ ] Mayor relocation / refill 正确；
- [ ] Trader / Office / Markets 正确；
- [ ] Factory scarcity 正确；
- [ ] Harbor / Wharf / Warehouse 正确；
- [ ] 五栋大型建筑终局计分正确；
- [ ] 三类终局触发正确；
- [ ] tie-break 正确；
- [ ] 对手 secret VP 不泄露；
- [ ] plantation deck 不泄露；
- [ ] deterministic seed；
- [ ] deterministic replay；
- [ ] 1000 RandomBot games 无异常；
- [ ] Web 可完整打一局；
- [ ] 1 Human + 3 Bots 可用；
- [ ] 4 Bots headless 可用；
- [ ] action mask 可用；
- [ ] stable action codec 可用；
- [ ] observation schema versioned；
- [ ] action schema versioned；
- [ ] RL reset / observe / step / terminal 可用；
- [ ] README 有完整启动说明；
- [ ] 所有关键命令实际运行并汇报结果。

---

# 完成每个里程碑时的汇报格式

不要只说“done”。

每个里程碑结束后输出：

```markdown
## 完成内容
- ...

## 关键设计
- ...

## 新增 / 修改文件
- ...

## 规则验证
- 规则点 -> 测试名

## 实际运行的命令
- `...` -> PASS / FAIL

## 当前已知问题
- ...

## 下一里程碑
- ...
```

如果测试失败，不要隐藏。

---

# 额外工程要求

- 不要修改与本任务无关的用户代码；
- 不要删除已有功能来换取简单实现；
- 不要把 TODO 当成已完成功能；
- 不要用 `except Exception: pass` 吞错误；
- 不要把 rules 数据散落在 React component；
- 不要把隐藏数据一起发给前端然后仅靠 CSS 隐藏；
- 不要把 RL policy 的输入直接设为 omniscient GameState；
- 不要先写神经网络；
- 不要为了“AI 看起来聪明”在 HeuristicBot 中作弊；
- 如测试揭示规则 bug，优先修规则，不要修测试去迁就错误实现。

---

# 最终目标提醒

当前阶段的真正产物不是“一个漂亮网页”。

真正产物是：

> **一个被 Web、Bot、RL、自我对抗、未来 MCTS 共同复用的、规则精确且高速的 Puerto Rico 4 人游戏 simulator。**

Web 只是第一个客户端。

未来训练路径预期是：

```text
RandomBot
   ↓
HeuristicBot
   ↓
PPO / MAPPO
   ↓
self-play
   ↓
historical policy pool
   ↓
league evaluation
   ↓
针对真人朋友的固定评测
   ↓
更强策略 / 搜索增强
```

因此现在每一个规则接口、隐藏信息边界、action mask、replay 与 deterministic seed 都要按照“以后会跑数百万甚至更多决策”的标准设计。

现在开始：先检查仓库、阅读 `AGENTS.md`、建立 docs 和 execution plan，再进入 Milestone A。不要跳阶段，也不要先做 UI 假数据。
