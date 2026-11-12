# Puerto Rico AI Project — Codex Agent Instructions

> 说明：Codex 默认自动发现的项目指令文件名是 `AGENTS.md`。如果你下载后文件名仍为 `agent.md`，请将其重命名为 `AGENTS.md` 并放在仓库根目录。
>
> 本文件是“项目地图与硬约束”，不是规则书全文。详细规则、架构、测试矩阵与 RL 接口规范应维护在 `docs/` 下，避免把 `AGENTS.md` 变成过长且易腐化的百科全书。

## GitHub 账号与远程仓库归属（2026-11-03 用户确认）

- GitHub 账号 `1106266806` 是用户本人拥有的另一个账号，专门用于存储桌游相关项目。
- 本工程统一使用 `1106266806/puerto-rico-rl` 作为远程代码备份仓库；`origin` 的预期地址为 `https://github.com/1106266806/puerto-rico-rl.git`。
- 本工程后续新版本、策略网络升级、训练体系与相关开发分支继续推送到该仓库；不因版本升级自动新建仓库，也不自动迁移到插件当前登录账号名下。
- GitHub 插件或其他工具登录不同账号，不代表上述远程配置错误。访问失败时检查该工具的身份和仓库访问权限，不擅自修改远程地址；本条确认仓库归属，不保证任何工具已具备访问权限。
- “全部推到 GitHub”指本工程适合版本控制的代码、测试、配置、文档及任务归档。仍须检查差异并按任务提交，不得为备份而混入无关未提交工作；凭据、虚拟环境、缓存、大型模型权重与训练产物仍按既有规则排除或单独备份。
- 推送前核对分支、工作区和远程地址。开发分支可按既有权限提交和正常推送；`main` 合并与推送、正式 Tag、强推及历史改写仍须遵守原有保护规则。本条不授权批量推送所有历史分支或修改 Tag。

## 项目目标

开发一个《波多黎各（Puerto Rico）》**原版 / Basic Game 标准 4 人模式**的完整数字实现，并为后续强化学习（Reinforcement Learning, RL）训练机器人打好基础。

最终目标不是模仿人类风格，而是：

- 在遵守真实桌游信息边界的前提下，训练出能够稳定击败熟悉本游戏的朋友的机器人；
- 支持自我对抗（self-play）训练；
- 支持历史策略池、联赛评测与未来的搜索算法；
- 训练时不得通过读取隐藏牌堆顺序、对手秘密 VP 等方式作弊。

当前阶段优先级：

1. 正确、完整、可测试的 4 人标准规则引擎；
2. 可直接游玩的 Web 可视化版本；
3. 从第一天就提供稳定的 RL / Bot 接口；
4. 先不追求大规模训练，不允许为了“先把 UI 跑起来”而污染核心引擎架构。

---

## 权威规则版本

唯一目标版本：

- Andreas Seyfarth 原版《Puerto Rico》Basic Game；
- 4 players；
- 不含扩展；
- 不含替代紫色建筑；
- 不含后续版本的新角色、新建筑、新商品或任何 house rule；
- 如不同版本规则存在差异，以 Rio Grande Games 的原版 / Basic Game 英文规则为首要依据，并在 `docs/rules-reference.md` 记录来源与页码；
- 不允许凭记忆猜规则。遇到歧义时先核对规则书，再实现。

不要复制整份受版权保护的规则书到仓库。可以：

- 记录结构化事实；
- 用自己的话总结规则；
- 记录页码、章节与测试案例；
- 为建筑与角色建立结构化数据表。

---

## 已确认的标准 4 人关键锚点

这些事实应进入自动化测试，防止误做成 3 / 5 人规则或扩展规则。

### 初始设置

- 玩家数固定为 `4`。
- 每位玩家初始金钱：`3 doubloons`。
- 随机 / 指定一名 Governor。
- Governor 初始获得 1 块 Indigo plantation。
- 顺时针第 2 位玩家初始获得 1 块 Indigo plantation。
- 第 3、4 位玩家各获得 1 块 Corn plantation。
- 公共 VP 供应：`100 VP`。
- Colonist supply：`75`。
- Colonist ship 初始：`4 colonists`。
- Cargo ships 容量：`5 / 6 / 7`。
- 牌面朝上的 plantation：`5` 块，即玩家数 + 1。
- Quarry：`8` 块。
- 4 人局使用 7 张角色牌：Settler、Mayor、Builder、Craftsman、Trader、Captain、Prospector 各 1 张；第二张 Prospector 不使用。
- 每轮 4 名玩家各选 1 张角色，因此恰有 3 张未选角色牌；轮末每张未选角色牌增加 1 doubloon。

### 基础建筑总数

必须实现原版全部 `49` 栋建筑：

- `20` 栋生产建筑；
- `12` 种小型紫色建筑，每种 `2` 栋，共 `24` 栋；
- `5` 种大型紫色建筑，每种唯一，共 `5` 栋；
- 大型紫色建筑占 2 个相邻城市格，但仍算 1 栋建筑。

小型紫色建筑的 12 种类型必须包括：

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

大型紫色建筑必须包括：

- Guild Hall
- Residence
- Fortress
- Customs House
- City Hall

生产建筑及数量必须结构化实现并由规则资料核对，不得硬编码在 UI。

### 信息边界

- 玩家自己的 VP 可见。
- 对手持有的 VP chips 按桌游规则为秘密信息，普通玩家视图不能直接显示精确总数。
- 但公开发生的得分事件必须进入 event log；未来可实现“perfect public recall（公开信息完美记忆）”观察模式。
- Plantation face-down deck 的未来顺序是隐藏随机信息，不得进入玩家 / RL observation。
- Debug / test 可以有 omniscient state，但必须通过显式的 debug API，与正常玩家和训练 observation 完全隔离。

### 终局

终局条件只在规则规定的时点触发，并在**本轮结束时**结算。至少包括：

- Mayor 阶段结束时，殖民者供应不足以按规则补充下一艘 Colonist ship；
- Builder 阶段有玩家填满第 12 个 city space；
- Captain 阶段公共 VP chips 耗尽。

最终分数包括：

- 游戏中获得的 VP；
- 建筑自身 VP；
- 已被占用的大型紫色建筑产生的终局额外 VP。

基础建筑自身 VP 即使未被占用也应计分；建筑特殊能力通常要求建筑 occupied。

并列最高分时，按规则比较 doubloons + goods；如果仍完全相同，则保留并列，不得私自发明新的 tie-break。

---

## 核心架构原则

### 一条最重要的原则

**游戏规则引擎必须是 headless、纯逻辑、与 UI 和 PyTorch 完全解耦的。**

Web 页面、Bot、RL 环境、回放工具都只能作为核心引擎的客户端 / 适配层。

不要出现：

- 在 React 中实现规则；
- 在 FastAPI route 中实现规则；
- 在 RL wrapper 中重新写一套规则；
- 为了 UI 方便直接修改 state 绕过 `apply_action()`；
- 训练代码依赖浏览器或 HTTP 服务才能推进游戏。

### 推荐仓库结构

```text
.
├── AGENTS.md
├── README.md
├── pyproject.toml
├── prompts/
│   ├── 01_XXX_PROMPT.md
│   ├── 02_XXX_PROMPT.md
│   └── ...
├── reports/
│   ├── 01_XXX_REPORT.md
│   ├── 02_XXX_REPORT.md
│   └── ...
├── docs/
│   ├── product-spec.md
│   ├── rules-reference.md
│   ├── architecture.md
│   ├── rl-interface.md
│   ├── action-model.md
│   ├── test-matrix.md
│   └── decisions.md
├── src/
│   └── puerto_rico/
│       ├── core/
│       │   ├── model.py
│       │   ├── enums.py
│       │   ├── actions.py
│       │   ├── decisions.py
│       │   ├── engine.py
│       │   ├── scoring.py
│       │   ├── visibility.py
│       │   ├── events.py
│       │   ├── replay.py
│       │   └── catalog.py
│       ├── bots/
│       │   ├── base.py
│       │   ├── random_bot.py
│       │   └── heuristic_bot.py
│       ├── rl/
│       │   ├── env.py
│       │   ├── action_codec.py
│       │   ├── observation.py
│       │   ├── rewards.py
│       │   └── vector_env.py
│       └── server/
│           ├── app.py
│           ├── api.py
│           └── schemas.py
├── web/
│   └── ...
├── tests/
│   ├── unit/
│   ├── rules/
│   ├── golden/
│   ├── property/
│   └── integration/
└── scripts/
    ├── play_random_games.py
    ├── benchmark_env.py
    └── validate_replays.py
```

可以根据实际项目适度调整，但必须保持 `core / web / server / rl` 的边界。

---

## 技术栈偏好

### Python

优先：

- Python 3.12+；
- `uv` 管理 Python 依赖与虚拟环境；
- `pytest`；
- `hypothesis` 用于 property-based testing（性质测试）；
- FastAPI 仅作为 Web server / API 层；
- Pydantic 主要用于 API schema，不要求核心内部每一步都走 Pydantic，以免拖慢 RL 仿真。

核心引擎优先使用：

- `dataclass`；
- `Enum` / `IntEnum`；
- 紧凑的 list / array / integer state；
- 明确类型注解。

### Web

优先：

- TypeScript；
- React；
- Vite；
- 使用自制 CSS / SVG / 图标，不复制官方游戏美术资产；
- UI 状态来自 server snapshot / event stream，不维护第二套“真状态”。

### RL

第一阶段只提供接口和随机 / 启发式 bot，不要求立即训练神经网络。

后续优先兼容：

- Gymnasium；
- PettingZoo AEC（Agent Environment Cycle，适合轮流行动的多智能体环境）；
- PyTorch 作为可选训练依赖；
- PPO / MAPPO；
- self-play 与 historical policy pool；
- 未来 MCTS / search。

`core` 绝对不能 import PyTorch、PettingZoo、FastAPI 或 React 相关依赖。

---

## 游戏状态模型

核心至少要明确建模：

### GameState

- round index；
- governor player；
- current role selection position；
- 当前 role phase；
- 当前 actor；
- RNG state / seed；
- role cards 与 role doubloons；
- plantation face-up market；
- hidden plantation deck 与 discard；
- quarry supply；
- colonist supply；
- colonist ship；
- VP supply 与 overflow VP tracking；
- goods supply；
- trading house；
- 3 艘 cargo ships；
- 4 个 PlayerState；
- pending decision；
- triggered end conditions；
- game over；
- final scores / rank；
- event sequence number。

### PlayerState

至少包括：

- doubloons；
- secret VP；
- goods；
- plantations；
- quarries；
- buildings；
- 每块 tile / building 上的 colonists；
- San Juan colonists；
- 本轮选择的 role；
- 当前 phase 中一次性能力使用状态，例如 Wharf；
- 可由公开历史推导的统计信息不得和真正秘密字段混淆。

---

## 状态机与决策模型

不要把整局游戏写成大量互相调用、难以回放的 UI callback。

核心应是显式状态机：

```text
new_game()
  -> auto_advance()
  -> DecisionRequest
  -> legal_actions()
  -> apply_action()
  -> auto_advance()
  -> next DecisionRequest
  -> ...
  -> terminal
```

核心公开 API 应稳定围绕以下概念：

```python
new_game(config, seed) -> GameState

next_decision(state) -> DecisionRequest | None

legal_actions(state, player_id) -> Sequence[Action]

apply_action(state, action) -> Transition

observe(state, player_id, information_mode=...) -> Observation

serialize_view(state, viewer_id, mode=...) -> JSON-safe snapshot
```

`Transition` 至少返回：

- actor；
- action；
- emitted events；
- next decision；
- terminal flag；
- 如果 terminal，final score / ranking。

所有非选择性的规则推进应由 `auto_advance()` 完成。

---

## Engine Action 与 RL Action 必须分层

不要让核心引擎为了 RL 强行使用一个巨大的整数动作空间。

核心层使用语义清晰的 typed actions，例如：

- `ChooseRole`
- `ChoosePlantation`
- `UseHacienda`
- `UseHospice`
- `SubmitColonistAllocation`
- `BuildBuilding`
- `ChooseCraftsmanBonusGood`
- `SellGood`
- `ShipGoods`
- `UseWharf`
- `SubmitStoragePlan`
- `PassOptionalAction`

RL adapter 再把这些动作映射到稳定的离散 `action_id`。

需要：

```python
action_id = action_codec.encode(decision, semantic_action)
semantic_action = action_codec.decode(decision, action_id)
mask = action_codec.legal_action_mask(decision)
```

稳定性要求：

- 同一版本中 action id 的含义不能随一局游戏动态变化；
- 不得用“当前 legal_actions 列表下标”作为长期动作 ID；
- 每个 decision kind 都应有明确 action domain；
- 非法 action 必须在 engine 层再次拒绝，即使 mask 已屏蔽。

---

## 对组合动作的处理

Mayor colonist allocation、Captain storage 等动作可能产生组合爆炸。

核心引擎可以保留自然的“一次提交完整方案”的语义动作；RL wrapper 可把它转成若干 micro-decisions。

例如：

```text
MAYOR_ALLOCATION
  -> RL micro action: place / move one colonist
  -> ...
  -> confirm
```

但必须满足：

- micro-decision 只存在于 adapter，不改变桌游真实规则；
- UI 可以使用拖拽或批量分配后一次提交；
- engine 最终验证完整 allocation；
- 禁止产生“无限移动殖民者”导致 RL 卡死的循环；
- adapter 应有 canonical sequence 或明确步数上界。

---

## 规则实现中特别容易出错的部分

必须优先建立 golden tests：

### Settler

- Governor / role privilege 与普通玩家拿 Quarry 权限不同；
- Construction Hut；
- Hacienda；
- Hospice；
- 三者组合时的边界；
- face-down plantation 抽取与弃牌重洗；
- island 12 格满后的行为。

### Mayor

- Mayor privilege；
- Colonist ship 按顺时针逐个领取；
- 可重新移动已有 colonists；
- 有空位时不能故意把 colonist 留在 San Juan；
- refill 只统计 buildings 的空 colonist circles，不统计 plantations / quarries；
- refill 最少为 4；
- supply 耗尽的终局触发时点；
- 如果摆放决策相互影响，按 Mayor 起顺时针顺序处理。

### Builder

- Builder privilege；
- occupied quarry discount；
- 不同建筑列允许的最大 quarry discount；
- 最低价格为 0；
- 每个玩家每个 Builder phase 最多建 1 栋；
- 每名玩家不能重复拥有同一种建筑；
- 大型建筑占 2 个相邻 city spaces；
- University；
- 填满第 12 city space 只触发本轮结束条件，不立刻中断整轮。

### Craftsman

- 生产由 occupied plantation + occupied production capacity 两边共同约束；
- Corn 不需要生产建筑；
- goods supply scarcity；
- 按玩家行动顺序从公共供应取货；
- Factory；
- Craftsman privilege 只从实际能生产的种类中选择额外 1 个，且供应必须还有。

### Trader

- Trading House 容量；
- 通常不能卖已经存在的 goods type；
- Office；
- Small / Large Market 可叠加；
- Trader privilege；
- Trading House 满 / 阶段结束后的清空规则。

### Captain

这是最高风险模块之一，必须大量测试。

- 如果可以装船，则 Captain action 是强制的；
- 每艘实体船只能装一种 goods；
- 不同实体船不能装同一种 goods；
- 选择船时必须遵守“能够装最多”的规则；
- 一个玩家可能在同一 Captain phase 中轮到多次；
- 每桶 1 VP；
- Captain privilege 一整个 phase 只多 1 VP；
- Harbor 每次装载动作的额外 VP；
- Wharf 每个 Captain phase 最多使用一次；
- Wharf 的货物种类可与实体船重复；
- Warehouse 只影响 Captain phase 结束后的存储，不免除强制装船；
- Small + Large Warehouse 的叠加；
- 只在阶段结束时进行 storage；
- 只清空已经装满的实体 cargo ship，未满船保留；
- 对手 VP 对普通视图保持秘密。

### Large buildings / end scoring

分别为：

- Guild Hall；
- Residence；
- Fortress；
- Customs House；
- City Hall。

所有终局额外计分应独立实现为可单测函数。

---

## Rule Catalog

建筑、角色、商品、价格、VP、容量、数量等静态信息必须集中在 catalog / data 层，禁止散落魔法数字。

建议至少有：

```python
BUILDING_CATALOG
ROLE_CATALOG
GOODS_CATALOG
PLANTATION_COUNTS
FOUR_PLAYER_SETUP
```

所有 UI label、API 输出和 RL encoding 尽可能引用同一 catalog。

---

## 可视化产品要求

第一版不是“训练监控页面”，而是一个真的能玩的桌游页面。

### 主桌面必须能看见

- 7 张 role cards；
- 每张 role card 当前累积 doubloons；
- 5 张 face-up plantation；
- quarry supply；
- colonist supply；
- colonist ship；
- 100 VP 公共池剩余量；
- goods supply；
- Trading House；
- 5 / 6 / 7 Cargo Ships；
- 4 个玩家区域。

### 每个玩家区域

至少展示：

- seat / name；
- Governor 标记；
- doubloons；
- goods；
- plantations / quarries；
- buildings；
- colonist occupancy；
- San Juan colonists；
- 自己的 VP；
- 对手 VP 使用“隐藏”表现，不直接泄露数值；
- 当前选中的 role；
- 当前行动者高亮。

### 交互

- 当前 legal actions 必须明显高亮；
- 非法操作不可提交；
- 支持 `Pass` 的阶段只在规则允许时出现；
- Captain 强制动作不能显示错误的 Pass；
- 支持查看最近 event log；
- 支持重新开始指定 seed；
- 支持复制 / 保存 replay；
- 开发模式可切换 omniscient spectator，但必须有明显“DEBUG”标识；
- UI 不得通过直接改 state 完成操作。

### 初始 seat 类型

至少支持：

- Human；
- RandomBot；
- HeuristicBot；
- ExternalPolicy / RLPolicy 占位接口。

第一版可默认：

```text
Seat 0: Human
Seat 1: RandomBot
Seat 2: RandomBot
Seat 3: RandomBot
```

以后可改成 1 人 + 3 RL bot 或任意组合。

---

## Server API

Web server 应是 authoritative server。

至少规划：

```text
POST /api/games
GET  /api/games/{game_id}
GET  /api/games/{game_id}/decision
GET  /api/games/{game_id}/legal-actions
POST /api/games/{game_id}/actions
GET  /api/games/{game_id}/events
GET  /api/games/{game_id}/replay
```

如果使用 WebSocket：

```text
WS /api/games/{game_id}/stream
```

原则：

- 服务端验证所有 action；
- 客户端收到的是针对 viewer 过滤后的 snapshot；
- 不通过 API 把 hidden deck order 和对手 secret VP 泄露给正常 client；
- debug API 必须显式隔离。

---

## Replay 与可复现性

强化学习与规则调试都要求 deterministic replay。

每局至少记录：

- game seed；
- engine version；
- ruleset version；
- 初始 seat 配置；
- semantic actions；
- public events；
- terminal score。

要求：

```python
replay(seed, actions) -> exactly_same_terminal_state
```

相同 seed + 相同 action 序列必须得到相同结果。

不要记录前端坐标、DOM 状态等不可复现信息作为核心 replay。

---

## RL 接口要求

当前阶段不要求训练，但必须让下面接口在第一版完成时可用。

建议：

```python
env = PuertoRicoEnv(config=FourPlayerConfig(...))

obs, info = env.reset(seed=123)
agent = env.agent_selection
mask = env.action_mask(agent)
obs = env.observe(agent)
env.step(action_id)
```

必须提供：

- `reset(seed)`；
- current agent / agent selection；
- observation；
- legal action mask；
- step；
- terminal / truncation；
- final score；
- ranking；
- episode statistics；
- replay id。

### Observation

必须区分：

1. `omniscient_debug_state`
2. `rules_visible_observation`
3. 可选：`perfect_public_recall_observation`

默认训练不要使用 omniscient state。

Observation schema 要版本化，例如：

```text
observation_schema_version = 1
action_schema_version = 1
```

以后改 schema 时不得静默破坏旧 checkpoint。

### Reward

Reward 不属于规则引擎。

第一版提供可插拔 wrapper，例如：

- `terminal_rank`；
- `terminal_score_margin`；
- `winner_only`。

不要在 engine 中写“赚 1 块钱就 +0.01 reward”一类 shaping。

训练策略的 reward shaping 必须独立配置并能完全关闭。

---

## Bot 接口

统一：

```python
class Policy(Protocol):
    def act(
        self,
        observation: Observation,
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        ...
```

至少实现：

### RandomBot

- 在 legal mask 内均匀采样；
- 不允许通过反复重试非法动作来“运行”。

### HeuristicBot

第一版只需合理、可复现，用作：

- UI 自动玩家；
- RL 基线；
- 回归评测对手。

启发式不得进入 engine。

---

## 后续 self-play 兼容性

现在不必实现完整训练系统，但架构必须支持：

```text
current policy
     │
     ├── vs current policy
     ├── vs historical checkpoint
     ├── vs heuristic bots
     └── tournament / league
```

后续策略池需要记录：

- policy id；
- checkpoint path；
- training step；
- observation schema version；
- action schema version；
- Elo / matchup statistics。

不要假设四个 seat 永远由同一个模型控制。

---

## 测试标准

### 单元测试

所有高风险规则都必须有专门测试。

### Golden tests

用人工构造局面验证精确结果。

### Property-based tests

至少覆盖：

- 所有资源数量永不为负；
- 任何建筑供应永不负；
- 玩家不可能拥有同名建筑两栋；
- city occupied spaces ≤ 12；
- island tiles ≤ 12；
- colonist 不会无中生有；
- goods 不会无中生有；
- cargo ship 不超过容量；
- 一个实体 cargo ship 只有一种 goods；
- 不同实体 cargo ships 不装同种 goods；
- `legal_actions` 中每个 action 都可成功执行；
- 被 mask 判为非法的 action 不能被 engine 接受；
- terminal state 不再接受正常游戏 action。

### 随机 rollout

必须提供脚本：

```bash
python scripts/play_random_games.py --games 1000 --seed 0
```

目标不是证明策略强，而是发现：

- 死循环；
- 无 legal action；
- 资源守恒错误；
- 状态机卡死；
- replay 不一致。

CI 可使用较小数量；本地 / slow test 使用更大数量。

### Replay test

从随机游戏生成 action log，然后重放，最终 state hash 必须一致。

---

## 性能原则

第一阶段先正确，再优化，但从一开始避免明显性能陷阱：

禁止：

- 每个 engine step `deepcopy()` 整个对象图；
- 通过 JSON 序列化再反序列化推进状态；
- RL step 调 HTTP；
- 每个 legal action 都重新创建大量复杂对象而无必要；
- 核心逻辑依赖 pandas。

必须提供：

```bash
python scripts/benchmark_env.py
```

至少报告：

- games / second；
- decisions / second；
- 平均 decisions / game；
- p50 / p95 game duration（仿真时间）；
- Python process RSS。

在正确性完成前，不为了 benchmark 写难维护的微优化。

---

## 代码质量

- 所有公开 Python API 有类型注解；
- 关键规则函数有 docstring；
- rule comments 解释“为什么”，不要逐行重复代码；
- 避免 God class；
- 避免字符串拼写决定规则；
- 不把状态机写成无法测试的大型 `if/elif` 单函数；
- 复杂规则拆成纯函数或小型 rule service；
- 不允许 silent fallback；
- 非法 action 抛出明确 domain error；
- API 层把 domain error 转成合理 HTTP error。

---

## 文档是系统事实源

详细信息维护在：

- `docs/product-spec.md`：产品范围、用户体验、阶段目标；
- `docs/rules-reference.md`：规则事实、来源章节、实现映射；
- `docs/architecture.md`：模块边界；
- `docs/action-model.md`：decision / action 状态机；
- `docs/rl-interface.md`：observation、action、mask、reward、版本；
- `docs/test-matrix.md`：规则 → 测试映射；
- `docs/decisions.md`：ADR 风格的重要工程决策。

修改规则实现时同步更新对应文档与测试。

---


## Prompt 与 Report 归档规范

`AGENTS.md` 必须始终保留在仓库根目录，不得归档或移动。阶段性任务 Prompt 与任务产出的 Report 则统一归档，避免根目录长期堆积历史文件。

2026-10-31 用户更新：新文件使用 `promptNN_<DESCRIPTIVE_NAME>.md` 和
`reportNN_<DESCRIPTIVE_NAME>.md`，前缀小写。沿用此前多层神经网络等任务的现有编号，
不因 P2、新架构或阶段切换从01重新计数，不批量重命名或重编号历史归档。
两位是最小宽度（01、02……99、100……），超过99自然扩展，不截断或复用编号。
Prompt 与 Report 仍是两套独立递增序列，不要求同号。
求下一编号时须同时识别历史 `NN_...` 与新 `promptNN_...` / `reportNN_...`，
按对应目录内两种格式的最大编号加一；历史文件路径与引用保持有效。
本次切换时，下一Prompt编号为134，下一Report编号为173；若已有实际占号则继续递增。

### 目录自动创建

每次任务开始时检查：

```text
prompts/
reports/
```

如果任一目录不存在，应自动创建：

```bash
mkdir -p prompts reports
```

Windows / PowerShell 环境使用等价命令即可。

不要因为目录不存在而跳过归档。

### Prompt 归档

任何**已经实际执行过**的阶段性 Prompt，在该任务完成后应归档到：

```text
prompts/
```

命名格式：

```text
promptNN_<DESCRIPTIVE_NAME>.md
```

例如：

```text
prompts/
├── prompt01_DEVELOPMENT.md
├── prompt02_OPTIONALITY_AUDIT_FIX.md
├── prompt03_ACCEPTANCE_VALIDATION.md
└── prompt04_P0_REMEDIATION.md
```

规则：

- `NN` 为至少两位、从 `01` 开始的递增序号；
- 序号按**首次实际执行的时间顺序**排列；
- 新 Prompt 使用 `prompts/` 中现有最大序号 `+1`；
- 不得为了插入新文件而重编号旧 Prompt；
- 不得覆盖已有编号或已有历史 Prompt；
- 文件名使用清晰、稳定的英文大写下划线名称；
- 归档时尽量保留实际执行版本的内容，不要事后偷偷改写历史 Prompt；
- 当前正在执行的 Prompt 可以暂时保留原路径，任务结束后再归档；
- 如果某个 Prompt 已经在 `prompts/` 中，则不要重复复制；
- 同一个完全未修改的可复用 Prompt 再次执行时，原则上沿用原归档文件，不重复创建副本；如果 Prompt 内容发生实质修改，则按新的序号归档为新版本。

### Report 归档

所有阶段性审计、验收、修复、训练或评测报告，在任务完成后统一放到：

```text
reports/
```

Report 自己使用一套**独立于 Prompt 的编号序列**，同样从 `01` 开始：

```text
reportNN_<DESCRIPTIVE_NAME>.md
```

例如：

```text
reports/
├── report01_OPTIONALITY_AUDIT.md
├── report02_ACCEPTANCE_ROUND1.md
├── report03_P0_REMEDIATION.md
└── report04_ACCEPTANCE_ROUND2.md
```

规则：

- Report 序号与 Prompt 序号**互不绑定、分别递增**；
- 新 Report 使用 `reports/` 中现有最大序号 `+1`；
- 不覆盖旧报告；
- 不重编号历史报告；
- 多轮执行同一个验收 Prompt 时，每轮报告必须单独保留，例如 `ROUND1`、`ROUND2`；
- 报告名称应体现报告类型和轮次，不使用 `final2`、`new_final`、`latest` 等模糊命名；
- 如果任务 Prompt 要求先生成固定名称，例如 `VALIDATION_REPORT.md` 或 `P0_REMEDIATION_REPORT.md`，可以先按要求生成；任务完成并确认文件有效后，再归档为带序号的文件名；
- 除非外部工具明确依赖根目录固定文件名，否则归档完成后应删除根目录中的重复副本，避免出现两个“事实源”。

### 历史文件解析

后续 Prompt 可能仍引用旧的根目录文件名，例如：

```text
VALIDATION_REPORT.md
OPTIONALITY_AUDIT_REPORT.md
DEVELOPMENT_PROMPT.md
```

如果根目录找不到对应文件：

1. 先搜索 `reports/` 或 `prompts/`；
2. 按文件语义找到匹配项；
3. 如果有多轮报告，默认使用序号最大的、也就是最新一轮匹配报告；
4. 在执行计划或最终报告中明确记录实际读取的归档路径；
5. 不要仅因为文件已归档就重新生成一个空的根目录副本。

例如：

```text
VALIDATION_REPORT.md
```

不存在时，可以解析到：

```text
reports/04_ACCEPTANCE_REPORT_ROUND2.md
```

前提是它确实是最新对应的 Acceptance 报告。

### 任务结束时的归档检查

每次任务结束，在最终汇报前执行一次归档检查：

1. 确认 `prompts/` 与 `reports/` 已存在；
2. 确认本次实际使用的新 Prompt 是否已经按顺序归档；
3. 确认本次新生成的 Report 是否已经按顺序归档；
4. 检查是否误覆盖旧文件；
5. 检查是否存在无必要的根目录重复副本；
6. 在最终汇报中列出本次新增 / 使用的 Prompt 和 Report 的最终归档路径。

归档工作属于项目维护的一部分，不应因为功能开发、修复或验收已经通过而跳过。

---

## 后续训练与夜间执行的备份门槛

### 备份存储位置（2026-11-03 用户指定）

- 项目备份统一存放在 `F:\PuertoRicoArtifactBackup`。代码工作区与D盘主资产保留原位置；不需要另建工作区。
- 原 `C:\Users\Lenovo\PuertoRicoArtifactBackup` 在全量复制、逐文件SHA核验后作为指向F盘的目录联接兼容入口；它不再表示数据实际存于C盘。历史manifest/模型/封存记录不因迁移改写，后续报告应明确实际备份位于F盘。
- 用户授权迁移该项目备份根内的全部历史和当前数据，并在校验通过后清理对应C盘原文件；不扩展为删除其他C盘数据。严禁通过兼容入口递归删除F盘目标或删除未核验的唯一副本。
- 主资产与备份仍须是独立文件并核SHA，实际从F盘冷恢复；原C/D/RAM保护线保留，并监测F盘空间。F盘不可用时保护停止，不静默改回C盘堆积备份。

用户于2026年9月28日确认：后续训练和评测以**可核验的本地 Git 提交**作为代码备份启动门槛，GitHub 异地备份独立记录，不再作为计算启动或继续的前置条件。具体操作见 `docs/training-standard.md` 第6节。

- 工程验收通过、执行代码/测试/配置/协议已提交到开发分支、冻结源码与本地提交一致，并且其余身份、完整性、资源额度和单元安全派发条件通过后，可以启动或继续已授权的实验。全套任务的预计耗时按下节处理，不作为启动或继续的硬门槛。
- 正常 push 失败最多重试一次；仍失败记录 `backup_status=PUSH_PENDING` 及本地 commit、失败证据，继续已授权计算。不能仅因 GitHub 不通而跳过 pilot、停止训练、标记实验 INVALID/NEEDS_HANDOFF，或重复请求用户允许本地运行。
- 本地未提交的执行代码、提交对象损坏、冻结身份变化或工程验收失败仍须先解决；本地备份通过不替代这些检查。模型和运行产物按实验协议保存并校验，不能声称它们因 Git commit 而得到远程备份。
- 生成后续方案时默认采用此规则。引用旧夜间协议时，应在新执行规格中明确覆盖旧的“push 成功才允许开跑”条款；除非用户之后明确另定要求，不得重新加入该门槛。
- 本次授权仅适用于后续执行安排，不修改已结束实验的 manifest、截止时间或最终状态，也不自动重启旧实验。当前任务只更新通用规则。
- 安全截止、暂停/恢复、科学完整性、main 保护和不自动晋级的要求继续有效。网络恢复后再补推开发分支，禁止强推、绕过证书验证或擅自改远程。

## 已授权实验先执行，取消全量估时否决（2026-11-03 用户更新）

用户明确要求：不要再因预计全套实验耗时超过剩余窗口而停止；先执行已授权工作。
本条覆盖当前聊天及后续执行安排中与其冲突的全量时间预算门槛，包括
Prompt157第5节“完整估时乘1.5再加两小时、放不下则不开始整套学习”的条款。

- **全量估时只作进度和风险参考，不得否决启动或继续。** 例如预计40.77小时、剩余39.65小时，不能因此不跑、提前收尾、删除监督心跳，或生成新的`NOT_RUN_BUDGET`停止决定。无论差额来自全套训练、最终评测、保守倍率还是固定小时预留，都适用本条。
- 对已获授权、真实资格和本地备份等必要检查通过的实验，应及时开始并持续推进可保存、可恢复的工作。不得为了证明整套任务必定能按时完成而反复估时、等待用户延长窗口或重新请求同一启动许可。
- 派发判断只看**下一个受验工作单元能否在截止前安全完成或按已验证机制中断、保存、回收**。保留有实际依据的单元超时和必要保存/退出余量；不得把整套剩余任务耗时、任意放大的余量或固定数小时预留重新包装成启动门槛。确实已到截止，或连下一个最小安全单元及其回收都容纳不了时，才按时间停止派发。
- 继续使用已定科学方案、种子、样本目标、更新数、评测条件及组间调度顺序。到截止仍未完成就如实报告部分完成、保存完整恢复点并列明未完成项；不能为了声称完成而缩规模、删条件、挑结果，不能把不完整评测当成完整结论。
- 实现层若仍存在旧的全量预算拒绝分支，应按本条建立有来源的执行修订，移除该阻断并完成相关验证后接续已授权的未完成工作；不能只改文档而让旧门槛继续生效。不得热改正在运行的冻结依赖。已封存的旧manifest、预算拒绝和终态保留，通过新执行记录承接，不把旧时间预算拒绝当作永久阻断。
- 原绝对硬截止、模型身份、科学完整性、真实恢复资格、资源/费用上限及安全停机要求继续有效。本条取消的是“全套预计跑不完就不开始”的时间门槛，不自动延窗或扩大实验范围。

## 后续实验的主机内存余量（2026-11-10 用户更新）

已授权实验按实测任务进程树占用留启动余量。单 worker 的同类 E6 任务默认以
9 GiB 为可用 RAM 启动线。如同类工况的实测峰值按 0.25 GiB 向上取整后与运行保护线
相加超过 9 GiB，采用较高值。运行中可用 RAM 低于 6 GiB 时停止派发并保存已提交的工作。
并发、不同硬件或显著更大的任务先测实际占用再定启动线。显存、磁盘和截止规则继续按执行规格。
新窗口按本条冻结，已封存记录保留历史配置。

## 目标模式与已授权夜间任务的执行自主权（2026-11-10 用户更新）

用户授权在目标模式和已授权的夜间任务中自行判断并执行推进既定主线所需的工作。
在主线目标、既定风险范围和硬截止内，可以选择有明确判断价值的下一项实验、处理
有界故障、根据结果调整路线，以及为必要的科学修订登记新协议后执行，无需逐项请用户判断。
需要科学复核时仍按 Sol/Astra 分工。新协议记录调整依据、与主线的关系、范围、预算和验收门槛，
先冻结再执行，保留历史失败与账本。

优先做能回答主线问题或解除关键阻碍的工作。局部现象若不影响主线决策，记录后继续主线。
对同一小问题的进一步试验须说明新增证据会改变哪项决策，否则结束该支线。
只有任务实质转向、扩大既有风险或资源授权、或需要延长硬截止时，才提交用户决定。
硬截止及各阶段停派发、保存、封存和独立退出验收时间继续有效。到点时如实交付部分结果。
本条不扩展正式发布、主分支、Tag、破坏性操作等已有权限。

## 后续夜间自动修复（2026-10-25 用户授权）

2026-10-31 用户再次更新：以 [Sol/Astra 升级边界](docs/sol-astra-escalation-boundary.md)
为当前优先规则，适用于当前 P2 和后续已授权任务。Sol/xhigh 默认自主诊断、修复和
验收普通工程问题；恢复/类型/检查点检查首次失败先停依赖计算并诊断，不自动升级。
可证明不改变实验定义的生产前实现与保存/恢复缺陷由 Sol 重验后接续；需要科学决策、
可信生产状态无法确定、冻结计算依赖迁移、停机失效或同根因十轮未解才升级 Astra。
具体判据、报告177接续和收据要求见上述文件；下文冲突的笼统立即升级表述由其取代。
原失败终态、严格验收、十轮累计、原窗口和不自动切模型要求保持有效。

- 在已授权的新夜间执行中，按 `docs/night-auto-recovery.md` 接入
  `scripts/night_recovery.py`。约定工程范围内自动诊断、修复、验证、本地提交并继续，
  不再要求用户逐次确认。修复命令和真实验收/恢复适配器必须提前登记并通过睡前预演。
- 2026-10-27 用户更新：新作业采用 schema 2，默认由 GPT-6.1 Sol / xhigh / Standard
  处理普通工程故障；不再设置整夜两次/九十分钟的统一停止额度。同一根因最多十轮，
  不同根因分别计数；失败重验、临时恢复、跨阶段复发均记账，不用改名或重启清零。
  九十分钟仅提示时间风险；所有诊断、修复、验证、提交与恢复仍受原工作/安全截止约束。
  重大影响立即升级 Astra；同一问题十轮仍未解决也升级。升级保存证据与恢复位置，
  不自行切模型、另开代理或允许更改科学标准。历史 schema 1 与旧终态不追溯修改。
- 禁止改变规则、奖励、PPO、schema、样本/种子/评测标准、阈值；禁止删除失败测试、
  放宽完整性检查或把修复前后不同科学语义的结果混为同一次实验。
- 生产前工程修复可重验后提交并冻结；生产期间允许无源码恢复，或提前登记且经验证
  不属于冻结计算依赖的独立运行保障文件修复；禁止热改冻结科学源码。生产后仅可修复
  与科学计算隔离的维护路径。未知退出先停止依赖派发并由独立诊断适配器核验；
  证明是范围内工程故障、状态完整、原进程已退后可继续。数值/身份/科学语义异常、
  停机保护失效或无法证明安全恢复升级 Astra，禁止盲重试。
- 2026-10-27补充授权：`.gitignore`、目录布局、启动参数等普通工程问题，不得仅因未在
  原白名单内就直接要求Astra或结束整夜任务。Sol可先停止受影响派发并证明原进程退出、
  输入与恢复点完整，再生成有来源、有差异和账本继承的工程约束修订；重新验收、本地提交、
  冻结后继续。旧失败终态和收据不重写，不改科学逻辑、种子、规模或验收标准，不延硬截止。
  运行中的冻结源码仍不热改；新普通根因进入Sol审查修订，实际越界破坏、重大影响或同根因
  十轮未解决才升级Astra。新目录或修订必须继承已用次数和耗时，不能清零。
- 夜间前运行真实进程睡前预演，覆盖启动、保存、故障、恢复、退出和硬截止。
  通用预演不运行训练，也不能替代具体实验自己的 instrument 和完整准入。
- 本次机制实现与验证不启动新训练、不重启旧实验、不创建或恢复夜间心跳。未来
  新训练仍需已有的实验授权和明确时间窗口；范围内修复后续跑不再另问用户。

## 后续实验组织规范（2026-10-26）

- 新实验和新接续方案先遵守 `docs/experiment-operations.md`：先核齐必需输入，
  再投入耗时准备；关键模型/原始证据脱离临时工作树保管，双副本核验并实际演练恢复。
- 科学协议、资产身份、执行实现和执行窗口分开登记；中间估时默认仅提示风险，
  派发以受验工作单元、保存回收余量及绝对截止为约束，不擅自延长旧窗口。
- 从最终真实入口预演并发、时钟、缺失输入、提交中断和退出；继承资格须说明适用范围。
  规范、组件测试和实际生产资格分开记录，不能仅凭文档已更新就宣称能力已实现。
- 修复沿用既有有限额度与冻结边界，未知退出/身份/数值异常停止依赖任务。
  科学结果、执行、备份和安全状态分别报告。
- 本次仅规范后续组织方式，不启动小规模实验或训练，不恢复心跳、不修改旧产物与终态；
  不据此缩减F55原审计或替换缺失的历史模型。后续小规模测试另定明确规格和窗口。

## 后续实验必须对齐前沿框架（2026-11-09 用户确认）

- 后续实验设计、接续和结果分析遵守 `docs/frontier-framework-alignment.md`，先核对
  `docs/next-generation-expert-pool-local-plan.md` 与最新相关报告，不把原提案中的历史状态当作当前事实。
- 长期目标是有限吸收E6等专家的有效经验，通过独立决策、自主探索、多样对抗及经验证的其他方法
  形成更强策略，并以独立完整对局证明超越E6、保留跨对手能力；不以复制E6或教师一致率为最终目标。
- 每份新实验方案必须说明：所处框架模块、当前证据、唯一主要问题或预登记因素、对照与成功证据、
  正/负/不确定结果各自对应的下一步，以及本轮与主目标的连接。不能只写“降低loss”或“让门槛通过”。
- 诊断支线预先说明它阻塞的主线决策、计算/尝试预算与退出条件；结束时判断是否已回答问题。
  未定位不能包装为解决，不能自动递归增加诊断或改名重试。普通工程修复仍沿既有授权范围执行。
- “前沿框架”是表示、公开历史、策略优化、专家/历史对抗池、有限搜索和独立评测的研究路线，
  不强制Transformer胜出，不要求一次加入所有模块，不因新颖而覆盖已有负面证据。
- 明确区分有限示范收益、后续自主训练的额外收益、超过E6的实力证据；工程通过与准确率不能替代后两者。
  学生可选择与E6相同的好动作，不为“不能复制”添加惩罚一致动作的目标。教师数据不冒充on-policy PPO样本。
- 每轮报告回填框架位置、实际能力增量、模型是否被后续采用及下一决策；分支实验的更新量不能相加为
  单个模型的累计学习。只维护相关证据与简短对齐说明，避免再增加一套无关审批或执行控制器。
- 本条约束后续设计，不重写冻结/封存实验、不放宽门槛、不自动启动训练或延长截止；
  不恢复全量估时否决，不对已获授权且条件通过的工作重复请求许可。

## Codex 工作方式

每次任务开始：

1. 先阅读仓库根目录 `AGENTS.md`；
2. 检查并在缺失时创建 `prompts/`、`reports/`；
3. 查看相关 `docs/`；
4. 查看现有测试；
5. 查看 `git status`；
6. 先理解现有设计，不重复造第二套架构；
7. 对较大任务先写 / 更新执行计划；
8. 再修改代码。

每次任务结束：

1. 运行相关 unit tests；
2. 运行 formatter / linter / type checker；
3. 运行至少一个端到端 smoke test；
4. 如果改规则，运行随机 rollout；
5. 如果改 replay / RNG，运行 deterministic replay test；
6. 按“Prompt 与 Report 归档规范”整理本次实际使用的 Prompt 和新生成的 Report；
7. 汇报具体运行过的命令及结果；
8. 汇报本次 Prompt / Report 的最终归档路径；
9. 检查 `git diff` 与 `git status`；
10. 不声称“完成”除非验收标准真的满足。

---

## 禁止事项

Codex 不得：

- 擅自加入扩展规则；
- 擅自简化 Captain / Mayor 等麻烦规则；
- 用 UI workaround 绕过规则；
- 将对手隐藏 VP 直接暴露给 RL policy；
- 将 hidden plantation deck 顺序暴露给 policy；
- 为了让测试通过而删除规则约束；
- 用“随机选一个看起来合理的结果”处理歧义；
- 在 core 中 import 深度学习框架；
- 把官方图片、扫描版卡牌或规则书大段原文提交到仓库；
- 在没有测试的情况下大规模重构规则状态机；
- 训练一个模型后用训练胜率替代固定对手评测。

---

## 当前阶段 Definition of Done

这一阶段只有在以下条件全部满足时才算完成：

- [ ] 标准 4 人 Basic Game 可从开局完整运行到终局；
- [ ] 7 个角色完整；
- [ ] 原版全部 49 栋建筑完整；
- [ ] 所有终局计分完整；
- [ ] 关键规则 golden tests 完整；
- [ ] 1000 局 RandomBot rollout 无死锁、无非法状态；
- [ ] 相同 seed + actions 可确定性重放；
- [ ] Web 页面可实际完成一局；
- [ ] 1 Human + 3 RandomBot 可运行；
- [ ] 4 RandomBot 可无 UI headless 运行；
- [ ] normal player view 不泄露 secret VP / hidden deck；
- [ ] semantic `legal_actions` 接口稳定；
- [ ] RL `action_mask` 可用；
- [ ] RL `reset / observe / step / terminal` 可用；
- [ ] observation / action schema 有版本号；
- [ ] README 写明一键启动方式；
- [ ] `docs/rules-reference.md`、`architecture.md`、`rl-interface.md`、`test-matrix.md` 完整；
- [ ] benchmark 脚本可运行并输出基准数据。

这个阶段完成后，才开始 PPO / MAPPO / self-play 的真正训练工作。

## 私人电脑环境配置授权（2026-10-31）

用户授权：后续工作需要的本机开发、测试和 AI 环境，Agent 可以根据实际需要直接配置，
不必对每项必要依赖重复请求确认。包括合适的 Python、CPU/GPU PyTorch、项目依赖、
包管理和验证工具；以适合用户私人电脑的资源、稳定性与使用体验为选择依据。

- 优先采用项目隔离环境与明确版本，按实际 CPU、内存、显存、磁盘容量选择实现，
  避免无必要地占满资源；缓存与大型依赖优先放空间充足的磁盘。
- 保留旧实验的可复现环境；需要迁移时记录新旧版本、兼容性与恢复方法，
  不覆盖正在运行作业的冻结环境或静默改变历史实验的科学依赖。
- 安装后进行与用途相称的能力检查，记录实际解释器、依赖版本和验证结果；
  例如 GPU 环境应实际检查 CUDA 运算，而非只看设备识别成功。
- 此授权覆盖必要环境配置，不自动授权新训练、恢复旧实验、扩大计算规模、
  延长执行窗口或改变既定科学协议；这些继续遵守用户的任务范围与实验约定。
- 本次下一代专家池方案允许安装独立 GPU 环境并运行合成张量检查，仍不启动训练。


## 工作区迁移记录（2026-11-12 用户授权）

- 实际代码工作区及应用所选项目根目录现为 `F:\puertorico`。
- `D:\spark\编程练习\波多黎各` 保留目录外壳；主要子目录及 `.git` 通过 junction 指向 F 盘，Git 主工作树固定为 F 盘。根部四个文件是兼容副本，后续编辑统一使用 F 盘。两条路径共用同一 Git 仓库、分支和工作区；不得把它们当作两份独立代码备份，也不要另行 git init。
- `origin` 与开发分支规则不变；备份目录 `PuertoRicoArtifactBackup/` 和本机 `migration-*/` 证据目录必须保持 Git 忽略，禁止批量提交产物。
- 主实验资产 `D:\PuertoRicoArtifacts` 未迁移。实际 F 备份为 `F:\puertorico\PuertoRicoArtifactBackup`，`F:\PuertoRicoArtifactBackup` 及原 C 入口为兼容联接；历史 manifest 不因迁移改写。
- 当前恢复入口为 `docs/workspace-recovery-state.md` 和 Report260。过期实验已经停止；保存/迁移/工程验证不授权自动续训或延长旧截止。
- D 盘 `.migration-residual-20261112` 目录保留无法读取或变化的原件，未经逐项核验不要递归清理。
