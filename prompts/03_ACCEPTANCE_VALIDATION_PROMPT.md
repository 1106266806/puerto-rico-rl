# Codex 独立验收提示词：Puerto Rico 4 人可视化 + RL-ready Simulator

你现在不是这个项目的开发者，而是**独立验收工程师、桌游规则审计员、强化学习环境审计员和 QA负责人**。

你的任务不是“让项目看起来通过”，而是尽可能证明它存在错误。

目标仓库声称已经完成：

> Puerto Rico 原版 Basic Game 标准 4 人模式的可视化 Web 游戏、headless 规则引擎、Bot 接口、确定性 replay、以及后续 PPO / MAPPO / self-play 所需的 RL-ready 接口。

你必须对这一声明做独立验收，并最终在仓库根目录生成：

```text
VALIDATION_REPORT.md
```

除新增必要的验收测试、验收脚本和 `VALIDATION_REPORT.md` 外，**不要修改产品实现来帮助它通过验收**。

如果发现 bug：

- 记录 bug；
- 记录复现命令；
- 记录最小复现 seed / action sequence；
- 记录预期行为与实际行为；
- 不要顺手修复后再写“通过”。

如确实需要写额外验证代码，优先放：

```text
validation/
```

或：

```text
tests/validation/
```

这些代码只能验证产品，不能改变产品行为。

---

# 一、验收原则

## 1. 不信任声明

不要因为以下内容存在就判定通过：

- README 写着“支持完整规则”；
- `AGENTS.md` 写着“必须支持”；
- 某个函数名叫 `legal_actions`；
- 某个测试文件名叫 `test_captain.py`；
- CI 是绿色；
- Web 页面能打开；
- RandomBot 能跑完一局。

必须实际检查：

- 实现；
- 测试；
- 行为；
- 边界条件；
- 隐藏信息；
- deterministic replay；
- RL action / observation semantics。

---

## 2. 不信任现有测试

现有测试只能作为证据之一。

至少针对高风险部分设计**独立 adversarial tests（对抗式测试）**。

重点寻找：

- 测试和实现共享同一个错误常量；
- 测试只覆盖 happy path；
- 测试只检查“没有异常”而没有检查结果；
- UI 与 core 各自实现一套规则；
- mask 与 engine 的合法动作定义不一致；
- opponent VP 只是 UI 隐藏，但已经发送到浏览器；
- RL observation 偷看 hidden deck；
- replay 只在同一 Python process 内“确定”；
- `hash()` 被错误用作跨进程 state hash；
- action id 实际是动态 legal-actions 下标；
- Captain / Mayor 被过度简化。

---

## 3. 证据优先

所有结论必须提供至少一种证据：

```text
文件路径 + 行 / symbol
测试名
运行命令
seed
action sequence
API response 摘要
state snapshot 摘要
benchmark 输出
截图 / 浏览器 E2E 结果（如可用）
```

不得只写：

> “看起来没问题。”

---

# 二、先确定验收对象

开始前执行并记录：

```bash
git status
git rev-parse HEAD
git log -1 --oneline
```

记录：

- commit；
- dirty files；
- Python 版本；
- Node 版本；
- OS；
- 依赖管理方式；
- backend / frontend 启动方法；
- 测试命令。

阅读：

```text
AGENTS.md
DEVELOPMENT_PROMPT.md
README.md
docs/product-spec.md
docs/rules-reference.md
docs/architecture.md
docs/action-model.md
docs/rl-interface.md
docs/test-matrix.md
docs/decisions.md
```

然后检查仓库实际结构是否与文档一致。

如果文档不存在，记录为缺陷，不要自行补齐后判定通过。

---

# 三、最终产品形态验收

最终成品应该同时存在以下 5 层。

```text
┌───────────────────────────────────────────────┐
│              Browser / React UI               │
│       Human + Bots，可完整完成一局游戏          │
└──────────────────────┬────────────────────────┘
                       │
┌──────────────────────▼────────────────────────┐
│                Server / API                   │
│           viewer-specific filtered state      │
└──────────────────────┬────────────────────────┘
                       │
┌──────────────────────▼────────────────────────┐
│              Headless Game Core               │
│     rules + RNG + events + scoring + replay   │
└──────────────┬───────────────────┬────────────┘
               │                   │
       ┌───────▼───────┐   ┌──────▼────────────┐
       │ Random/Heur.  │   │    RL Adapter     │
       │     Bots      │   │ obs/mask/step     │
       └───────────────┘   └───────────────────┘
```

验收要证明：

- UI 不拥有规则真相；
- Server 不拥有第二套规则真相；
- Bot 不作弊；
- RL 不作弊；
- Core 无 Web / RL framework 依赖；
- Headless 模式不需要浏览器或 HTTP。

只实现其中 1～2 层，不能判为当前阶段完成。

---

# 四、规则版本与静态资产清点

目标必须严格是：

```text
Puerto Rico
Original / Basic Game
4 players
No expansions
No alternative violet buildings
No house rules
```

检查 `rules-reference` 是否给出权威来源与实现映射。

## 4 人 setup 必须独立验证

必须验证：

- player count = 4；
- 每人 3 doubloons；
- Governor / seat 1：Indigo；
- seat 2：Indigo；
- seat 3 / 4：Corn；
- VP supply = 100；
- colonist supply = 75；
- Colonist ship 初始 = 4；
- cargo ships = 5 / 6 / 7；
- face-up plantations = 5；
- quarries = 8；
- 使用恰好 7 张 role：
  - Settler
  - Mayor
  - Builder
  - Craftsman
  - Trader
  - Captain
  - Prospector
- 第二张 Prospector 不参与 4 人局；
- 一轮选 4 张 role；
- 恰好 3 张未选 role 各增加 1 doubloon；
- Governor 正确轮换。

---

## 建筑 inventory

程序数据中必须精确得到：

```text
49 buildings total
20 production buildings
24 small violet buildings
5 large violet buildings
```

### 小型紫色建筑

每种必须恰好 2 栋：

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

每种必须恰好 1 栋：

- Guild Hall
- Residence
- Fortress
- Customs House
- City Hall

### 生产建筑

不要只检查总数 20。

必须核对：

- 每一种生产建筑；
- copy 数量；
- cost；
- VP；
- colonist circles；
- production capacity；
- building column / quarry discount limit。

同时核对所有紫色建筑：

- cost；
- VP；
- colonist slot；
- city-space footprint；
- ability semantics。

如仓库的 `rules-reference` 没有足够依据，应标记为至少 P1。

---

# 五、规则完整性验收

为以下每一个角色做：

```text
implementation inspection
existing test inspection
independent golden test
至少一个 interaction / edge-case test
```

---

## Settler

必须验证：

- role privilege；
- Quarry 权限；
- Construction Hut；
- Hacienda；
- Hospice；
- Hacienda + Construction Hut；
- Hacienda + Hospice；
- Construction Hut + Hospice；
- 三者共同存在；
- face-up plantation 更新；
- hidden plantation draw；
- deck / discard reshuffle；
- island 已满 12 tile；
- 非法 Quarry / plantation 行为被拒绝。

---

## Mayor

必须验证：

- Mayor privilege；
- Colonist ship 分发顺序；
- 每次按顺时针领取；
- 已有 colonists 可以重新分配；
- 空位存在时不能非法把 colonist 留在 San Juan；
- building / plantation / quarry occupancy；
- refill 统计逻辑；
- refill minimum = 4；
- refill 不错误统计 plantation / quarry 的空位；
- colonist supply 不足；
- end-game trigger 时点；
- 触发终局后本轮是否正确继续；
- 多玩家重新摆放的顺序效应；
- colonist conservation。

---

## Builder

必须验证：

- Builder privilege；
- occupied quarry 才有 discount；
- quarry discount 上限由 building column 限制；
- privilege 与 quarry 可叠加；
- cost 不低于 0；
- 每玩家每 phase 最多建 1 栋；
- 玩家不能拥有重复 building；
- building supply 正确扣减；
- University；
- 大型建筑占 2 个相邻 city spaces；
- 第 12 city space 触发 end flag；
- end flag 不错误地立即终止本轮。

---

## Craftsman

必须验证：

- occupied plantation；
- occupied production building；
- 两端 capacity 共同约束；
- Corn 不需要 production building；
- public goods supply scarcity；
- 多玩家生产顺序；
- Factory；
- Craftsman privilege；
- bonus good 必须来自实际可生产类型；
- bonus good 需要 supply 尚有货；
- goods conservation。

---

## Trader

必须验证：

- Trading House 容量；
- goods base prices；
- 不能卖重复 goods type；
- Office；
- Small Market；
- Large Market；
- Small + Large Market 叠加；
- Trader privilege；
- Trading House 清空时机；
- pass 的合法与非法情况；
- doubloon conservation / 正确变化。

---

## Captain

Captain 是 P0 / P1 高风险区，必须重点审计。

逐项验证：

- 有可装货物时不能 pass；
- shipment 是强制行为；
- 一艘实体船只能有一种 goods；
- 不同实体船不能装同一种 goods；
- 空船选择约束；
- “必须选择能装最多数量的合法船”规则；
- 同一玩家一 phase 可行动多次；
- 每 barrel 获得 1 VP；
- Captain privilege 一整个 phase 只额外 +1 VP；
- Harbor 对每次实际 shipment action 的奖励；
- Wharf 一 phase 最多使用一次；
- Wharf cargo 可以和实体船 goods type 重复；
- Wharf 不污染实体船约束；
- Warehouse 不允许逃避强制 shipping；
- Small Warehouse；
- Large Warehouse；
- Small + Large Warehouse；
- storage 只在 Captain phase 结束；
- 装满的 physical ship 在 phase 结束清空；
- 未装满 physical ship 保留；
- VP pool 耗尽时仍能记录实际获得 VP；
- VP pool 耗尽只触发 end condition，不破坏当前 phase / round；
- Captain phase 不产生死循环；
- goods conservation；
- VP conservation / overflow accounting。

至少构造 10 个 Captain adversarial states，而不是只跑随机局。

---

## Prospector

必须验证：

- 只有 role chooser 获得 privilege；
- 其他玩家无行动；
- 金钱变化正确；
- phase 自动推进正确。

---

# 六、所有紫色建筑逐一验收

对 17 种紫色建筑建立矩阵：

```text
building
catalog correct?
ability implemented?
requires occupied?
golden test?
interaction test?
PASS/FAIL
```

大型建筑必须独立检查终局评分：

- Guild Hall
- Residence
- Fortress
- Customs House
- City Hall

特别检查：

- 自身 printed VP 是否无论 occupancy 都计入；
- bonus ability 是否只有 occupied 时生效；
- city-space footprint 是否为 2；
- “占两个格”没有被错误当成“两栋建筑”。

---

# 七、终局与计分

必须分别构造三种终局：

1. Mayor：colonist supply 无法正确补充下一艘 Colonist ship；
2. Builder：玩家填满第 12 city space；
3. Captain：公共 VP supply 耗尽。

检查：

- trigger timing；
- game 不错误立即中断；
- round completion；
- final scoring 只执行一次；
- base building VP；
- game VP；
- large building bonus；
- VP overflow；
- ranking；
- tie-break：
  - doubloons + goods；
  - 仍相同则真正并列；
- 不得私自增加第三 tie-break。

至少生成：

```text
3 end-condition golden replays
5 large-building scoring scenarios
3 tie scenarios
```

---

# 八、隐藏信息与“机器人不作弊”验收

这是最终能否拿去和真人玩的关键验收项。

## 普通 Human API

创建一局并分别以 4 个 viewer 请求 snapshot。

验证：

- 当前玩家自己的 secret VP 可见；
- 对手 secret VP 精确值不可见；
- hidden plantation deck order 不可见；
- RNG internal state 不可见；
- debug-only fields 不可见。

不要只检查 UI DOM。

**必须检查真实 HTTP JSON / server serialization。**

如果 server 把：

```json
{"opponent_vp": 17}
```

发送到前端，然后 CSS 隐藏，判定 P0。

---

## RL observation

对 4 个 agent 分别获取 observation。

验证不存在：

- opponent secret VP；
- hidden deck order；
- hidden RNG state；
- omniscient future randomness；
- debug snapshot reference；
- 可以通过 padding / sentinel / tensor slot 间接还原秘密字段的泄漏。

如果 observation 是 tensor，要结合 schema 逐字段解释，不接受“不知道第 143 维是什么”。

---

## Bot

RandomBot / HeuristicBot 只能接收：

```text
Observation
DecisionRequest
Legal Action Mask
```

或等价的合法 public interface。

如果 Bot 直接收到 omniscient `GameState` 且能访问 secret fields，至少 P1；如果实际利用这些字段，P0。

---

# 九、架构隔离验收

检查 core dependency graph。

Core 不应依赖：

```text
FastAPI
Starlette
Pydantic API schemas（除非仅非常轻量且不形成 server coupling）
React
Node
PyTorch
PettingZoo
Gymnasium
Ray
HTTP client
WebSocket
```

允许 RL / server 依赖 core。

不允许 core 反向依赖 RL / server。

通过：

- imports 检查；
- package dependency 检查；
- 直接 headless import；
- headless game execution；

进行验证。

必须实际证明：

```bash
python scripts/play_random_games.py ...
```

不需要启动 Web server。

---

# 十、Action 模型验收

## Semantic action

核心 engine action 必须有稳定、语义清晰的 typed representation。

检查是否存在“UI 点击坐标就是规则动作”之类耦合。

---

## Fixed RL action space

这是重点。

验证：

- action space size 在不同 game、round、player、decision 下保持固定；
- `action_id` 含义由 schema 决定；
- 不是 `legal_actions()` 当前列表下标；
- action mapping 在不同 Python process 中一致；
- action mapping 在相同 schema version 中一致。

建议独立做：

```text
process A: dump action_id -> semantic meaning
process B: dump action_id -> semantic meaning
diff
```

必须完全一致。

如果 action ID 是：

```python
legal_actions()[action_id]
```

判为 P0：该接口不能安全训练长期 policy。

---

## Mask ↔ Engine 等价性

对于大量随机 state：

```text
mask[action_id] == True
```

必须意味着：

```text
decode(action_id)
```

被 engine 接受。

并检查：

```text
mask == False
```

的代表性 action 被 engine 拒绝。

理想情况下验证：

```text
{decode(i) | mask[i]}
==
semantic legal action set
```

如果有多个 id 表示同一 semantic action，要说明设计原因，否则记录缺陷。

---

# 十一、Mayor RL micro-action 验收

如果 RL adapter 把完整 allocation 拆成 micro-actions：

验证：

- 不改变桌游真实规则；
- UI / core 仍使用完整合法 allocation；
- micro state 不泄露秘密信息；
- action sequence 有有限上界；
- agent 不能通过 move A→B→A→B 无限拖延；
- confirm 前有完整 legality check；
- 不会产生“RL 可以做、真人 UI 做不了”的规则差异；
- episode 决策计数有合理上界。

构造故意循环的 policy，确认环境不会无限运行。

---

# 十二、Observation schema 验收

验证：

```text
observation_schema_version
action_schema_version
```

真实存在并进入：

- RL env metadata；
- replay metadata；
- checkpoint / tournament metadata 接口（如果当前阶段尚无 checkpoint，可至少存在 schema contract）。

验证 observation：

- shape 固定；
- dtype 固定；
- 每个字段有 schema 文档；
- seat canonicalization 正确；
- 当前 agent 旋转为 canonical seat 0 时，对手相对顺序稳定；
- absolute seat 仍可用于 replay / UI；
- 不因玩家 index 产生不必要 seat bias。

做一个 seat permutation test：

对等价局面整体旋转玩家 seat 后，canonical observation 应按设计等价。

---

# 十三、Reward 层验收

Core 不应该知道训练 reward。

检查 core 中不存在类似：

```python
reward += 0.01 * money
reward += building_count
```

RL wrapper 可提供：

- winner_only；
- terminal_rank；
- terminal_score_margin。

验证 reward strategy：

- 可替换；
- 可关闭；
- 不改变 engine state；
- 不影响 replay；
- 不影响 legal action。

---

# 十四、Determinism 与 Replay

这是 P0 级验收。

## 同进程

至少 100 个 seed：

```text
seed + same actions
=> same event stream
=> same terminal scores
=> same state digest
```

---

## 跨进程

必须启动两个独立 Python process。

比较：

```text
same seed
same action sequence
```

最终结果必须相同。

如果只在同一 process 一致，而跨 process 不一致，判失败。

---

## State digest

检查实现。

不能使用 Python：

```python
hash(...)
```

作为跨进程 replay digest。

推荐：

```text
canonical serialization
+
SHA-256 / BLAKE2
```

序列化时：

- map ordering 稳定；
- set ordering 稳定；
- 不包含 memory address；
- 不包含 wall-clock time；
- 不包含非规则 UI state。

---

## Replay tamper detection

至少测试：

- 删除一个 action；
- 替换一个 action；
- 修改 seed；
- schema version 不匹配。

系统必须：

- 明确失败；
- 或得到明确不同 digest；

不得 silent success。

---

# 十五、Invariant / Property-based 验收

在每个 transition 后检查：

```text
resource counts >= 0
island tiles <= 12
city spaces <= 12
cargo load <= capacity
one goods type per physical ship
no same goods type across physical ships
no duplicate building per player
colonists conserved
goods conserved
building supply conserved
quarry supply conserved
VP accounting valid
legal actions executable
illegal actions rejected
terminal state rejects normal actions
```

如果 supply scarcity / VP overflow 导致简单“总量守恒”需要特殊 accounting，必须在报告中说明正确公式。

---

# 十六、随机对局与 Fuzz

首先运行仓库标准要求：

```bash
python scripts/play_random_games.py --games 1000 --seed 0
```

必须记录：

- completed games；
- crashes；
- deadlocks；
- illegal action mismatches；
- invariant violations；
- mean decisions / game；
- min / max decisions / game。

如果性能允许，再运行至少：

```text
10,000 games
```

如果不适合做 10,000 局，不要伪造结果；报告实际执行数量。

任何失败 seed：

- 固化；
- 单独重放；
- 记录最小复现；
- 判定 severity。

---

# 十七、Bot 基线验收

## RandomBot

验证：

- 只选择 mask=True；
- 固定 seed 可复现；
- 不依赖 omniscient state。

---

## HeuristicBot

不要只检查“存在”。

做统计对战：

```text
HeuristicBot vs RandomBot population
```

使用座位轮换，减少 seat bias。

建议至少：

```text
1000 games
```

报告：

- win / first-place rate；
- average score；
- rank distribution；
- seat-conditioned result。

当前阶段不要求 HeuristicBot 很强，但如果它与 RandomBot 无统计差异，应记录 P2：基线价值不足。

不要因此阻塞规则引擎通过。

---

# 十八、Web 产品验收

必须实际启动前后端。

如果项目有 E2E 测试，运行。

如果没有，至少人工 / 浏览器自动化验证：

- 新建 4 人游戏；
- `1 Human + 3 RandomBot`；
- 角色选择；
- Settler；
- Mayor；
- Builder；
- Craftsman；
- Trader；
- Captain；
- Prospector；
- 多轮推进；
- 完整终局；
- 显示 final ranking；
- restart with seed；
- export replay；
- load / validate replay；
- 普通模式对手 VP 隐藏；
- debug mode 可明确显示 omniscient 信息；
- debug mode 有醒目标识。

### UI 不是 Dashboard

检查最终页面是否真正具有桌游桌面结构：

中央：

- role cards；
- plantation market；
- Quarry；
- colonist supply / ship；
- VP supply；
- goods supply；
- Trading House；
- Cargo ships 5 / 6 / 7。

四周：

- 4 个 player board；
- buildings；
- island；
- goods；
- money；
- colonists；
- Governor；
- 当前 actor。

交互必须通过 legal-actions 驱动。

---

# 十九、Frontend 隐藏信息渗透测试

普通模式打开浏览器后：

检查：

- Network response；
- WebSocket payload；
- initial HTML；
- React state（如容易访问）；
- API responses。

不能因为画面上显示 `??` 就算通过。

如果数据已经到达浏览器，视为泄漏。

---

# 二十、API 验收

至少验证：

```text
POST /api/games
GET  /api/games/{id}
GET  /api/games/{id}/decision
GET  /api/games/{id}/legal-actions
POST /api/games/{id}/actions
GET  /api/games/{id}/events
GET  /api/games/{id}/replay
```

如果实际设计不同，按 docs 检查等价能力。

验证：

- wrong actor；
- malformed action；
- illegal action；
- stale action；
- terminal game action；
- unknown game id；
- normal viewer；
- debug viewer。

Server 必须再次验证 action，不能相信客户端 mask。

---

# 二十一、性能验收

运行：

```bash
python scripts/benchmark_env.py
```

报告：

```text
games/s
decisions/s
mean decisions/game
p50 time/game
p95 time/game
RSS
CPU model
Python version
```

本阶段没有统一硬件，因此默认**不设置绝对性能 PASS 门槛**。

但是以下情况判至少 P1：

- headless RL step 经过 HTTP；
- 每一步完整 JSON round-trip；
- 每一步 deepcopy 巨型对象图；
- 无法在无 Web 环境运行；
- benchmark script 不存在或无法执行。

报告中给出：

```text
是否足以开始单机 PPO/MAPPO 原型训练：YES / BORDERLINE / NO
```

并说明瓶颈。

---

# 二十二、代码质量与工程完整性

运行仓库声明的：

```text
formatter check
linter
type checker
backend tests
frontend tests
frontend build
```

不要猜命令，先查：

```text
pyproject.toml
package.json
README
CI configuration
```

检查：

- `except Exception: pass`；
- 大量 TODO / stub；
- fake data；
- hard-coded UI game state；
- dead code；
- duplicated rules；
- magic numbers；
- unused debug bypass；
- test-only behavior accidentally进入 production。

---

# 二十三、规则覆盖矩阵

最终报告必须提供一个矩阵，至少包含：

| Area | Implementation | Existing Tests | Independent Validation | Result |
|---|---|---|---|---|
| 4-player setup | ... | ... | ... | PASS/FAIL |
| Settler | ... | ... | ... | ... |
| Mayor | ... | ... | ... | ... |
| Builder | ... | ... | ... | ... |
| Craftsman | ... | ... | ... | ... |
| Trader | ... | ... | ... | ... |
| Captain | ... | ... | ... | ... |
| Prospector | ... | ... | ... | ... |
| 12 small violet | ... | ... | ... | ... |
| 5 large violet | ... | ... | ... | ... |
| End game | ... | ... | ... | ... |
| Tie-break | ... | ... | ... | ... |
| Hidden information | ... | ... | ... | ... |
| Replay | ... | ... | ... | ... |
| RL action mask | ... | ... | ... | ... |
| RL observation | ... | ... | ... | ... |
| Web E2E | ... | ... | ... | ... |

---

# 二十四、Severity 标准

## P0 — 不能接受

例如：

- 核心规则错误导致游戏结果错误；
- 4 人 setup 错；
- Captain 强制 shipping 根本错误；
- 漏建筑 / 错建筑；
- final scoring 错；
- 对手 secret VP / hidden deck 泄漏给 RL；
- action id 动态变化，无法训练稳定 policy；
- deterministic replay 失败；
- Web 与 core 使用不同规则；
- 完整游戏无法结束。

任一未解决 P0：

```text
FINAL VERDICT = FAIL
```

---

## P1 — 阻塞进入 RL 训练

例如：

- mask 与 engine 不一致；
- observation schema 不稳定；
- replay 跨进程不稳定；
- Mayor micro-actions 可无限循环；
- headless path 依赖 HTTP；
- 关键规则没有独立验证；
- 隐藏信息 serialization 边界不安全；
- 重要规则资料无法追溯。

任一未解决 P1：

```text
不得开始正式 self-play 训练
```

可以判：

```text
CONDITIONAL FAIL
```

或：

```text
NOT READY FOR RL
```

---

## P2 — 应修复但不一定阻塞

例如：

- HeuristicBot 太弱；
- Web 交互不够清楚；
- E2E 自动化不足；
- 性能一般；
- 文档缺失部分细节；
- observability 不足。

---

## P3 — 维护性 / polish

例如：

- 命名；
- 文档排版；
- UI 小瑕疵；
- 非关键 refactor 建议。

---

# 二十五、评分

总分 100：

```text
规则正确性             30
规则覆盖完整度         15
隐藏信息 / 公平性      10
确定性 / Replay        10
RL action / mask       10
RL observation         10
架构隔离                5
Web 可玩性              5
测试 / fuzz             3
工程质量 / 文档         2
```

规则：

- 有 P0：最高 59；
- 有 P1：最高 74；
- 任何一项没有证据，不得给满分；
- 不要因为“代码量大”加分；
- 不要因为“UI 漂亮”抵消规则错误。

建议解释：

```text
90–100  READY FOR RL TRAINING
80–89   READY AFTER MINOR FIXES
75–79   PROTOTYPE COMPLETE, NOT READY FOR SERIOUS RL
60–74   MAJOR GAPS
<60     FAIL
```

---

# 二十六、最终 `VALIDATION_REPORT.md` 格式

严格生成以下结构：

```markdown
# Puerto Rico AI 阶段验收报告

## 验收结论

**FINAL VERDICT:** PASS / CONDITIONAL PASS / FAIL

**RL READINESS:** READY / NOT READY

**Score:** XX / 100

一句话说明最关键原因。

---

## 验收对象

- Commit:
- Dirty tree:
- Date:
- OS:
- Python:
- Node:
- Backend:
- Frontend:

---

## 成品能力摘要

### 已验证可用
- ...

### 声称存在但未验证
- ...

### 明确缺失
- ...

---

## P0 问题
### P0-001 ...
- 现象：
- 证据：
- 复现：
- 预期：
- 实际：
- 影响：

如无：
`无。`

---

## P1 问题
...

## P2 问题
...

## P3 问题
...

---

## 规则覆盖矩阵
| ... |

---

## 静态规则数据核对

### Setup
...

### Buildings
...

### Goods / prices / supplies
...

---

## Captain 专项
至少列出全部专项测试结果。

---

## Mayor 专项
...

---

## End game / scoring 专项
...

---

## Hidden-information 审计

### Human API
...

### Frontend payload
...

### RL observation
...

### Bot interface
...

结论：
`NO LEAK FOUND` / `LEAK FOUND`

---

## RL 接口审计

### Action space
- fixed size:
- schema version:
- stable across process:
- semantic mapping:

### Legal mask
...

### Observation
...

### Canonical seat rotation
...

### Rewards
...

---

## Determinism / Replay

- same-process:
- cross-process:
- digest method:
- tamper tests:

---

## Random rollout / Fuzz

- games:
- seeds:
- crashes:
- deadlocks:
- invariant failures:
- action-mask mismatches:
- mean decisions/game:
- min/max:

---

## Bot 基线

### RandomBot
...

### HeuristicBot vs RandomBot
...

---

## Web E2E

- Human + 3 Bots:
- complete game:
- all roles interacted:
- secret VP:
- replay:
- restart seed:
- debug spectator:

---

## 性能

- CPU:
- games/s:
- decisions/s:
- mean decisions/game:
- p50:
- p95:
- RSS:

**单机 RL 原型适用性：** YES / BORDERLINE / NO

---

## 工程质量

- formatter:
- lint:
- typecheck:
- backend tests:
- frontend tests:
- frontend build:
- architecture boundary:

---

## 实际执行命令

逐条列出：

```bash
...
```

及结果。

---

## 未能验证的项目

任何因环境 / 权限 / 浏览器 / 网络等原因没有验证的内容必须列出。

未验证 ≠ PASS。

---

## 评分明细

| Category | Score | Max | Evidence |
|---|---:|---:|---|
| 规则正确性 | | 30 | |
| 规则覆盖完整度 | | 15 | |
| 隐藏信息 / 公平性 | | 10 | |
| Determinism / Replay | | 10 | |
| RL action / mask | | 10 | |
| RL observation | | 10 | |
| 架构隔离 | | 5 | |
| Web 可玩性 | | 5 | |
| 测试 / fuzz | | 3 | |
| 工程质量 / 文档 | | 2 | |
| **Total** | | **100** | |

---

## 是否允许进入下一阶段

### 开始 PPO / MAPPO 原型
YES / NO

理由：

### 开始 self-play
YES / NO

理由：

### 与真人朋友进行强度测试
YES / NO

理由：

---

## 修复优先级

1. ...
2. ...
3. ...

---

## 最终建议

明确回答：

> 当前仓库是否已经是一个可信的 Puerto Rico 4 人 RL 训练底座？

YES / NO，以及原因。
```

---

# 二十七、最后的验收纪律

你必须区分：

```text
“功能存在”
“功能通过测试”
“规则正确”
“适合 RL”
“模型已经很强”
```

它们不是同一件事。

当前阶段即使 100 分，也只表示：

> **已经具备可信的 4 人 Puerto Rico 游戏与 RL 训练基础设施。**

它不表示：

> 已经训练出能击败真人的策略。

只有在下一阶段：

```text
PPO / MAPPO
→ self-play
→ historical policy pool
→ league
→ fixed heuristic baselines
→ human evaluation
```

有真实胜率证据后，才可以声称“机器人很强”。

现在开始独立验收。先只读检查与运行现有测试，再设计 adversarial validation；不要先修改产品代码。最终必须生成 `VALIDATION_REPORT.md`。
