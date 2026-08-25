# Puerto Rico AI 阶段验收报告

## 验收结论

**FINAL VERDICT:** FAIL

**RL READINESS:** NOT READY

**Score:** 52 / 100

独立验证在 Mayor、Settler、Captain 三个核心角色发现会改变游戏结果的规则错误，并发现普通 replay API 暴露 seed、RL observation 契约不完整以及前后端开发态 API 不连通；因此当前仓库不是可信的 Basic Game 4 人 RL 训练底座。

验收依据的规则来源为 [Rio Grande Games 原版 Puerto Rico Rules PDF](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf)。本次只新增 validation/ 验收脚本和本报告，没有修改 src/ 或 web/src/ 产品实现。

---

## 验收对象

- Commit: unavailable；仓库根目录没有 .git，git status、git rev-parse HEAD、git log -1 --oneline 均返回 not a git repository。
- Dirty tree: unavailable for the same reason；本次产品源码未修改，仅新增 validation/acceptance_audit.py、validation/bot_baseline.py 和本报告。
- Date: 2026-08-24
- OS: Windows NT 10.0.26200.0；CPU: AMD Ryzen 9 8945HX with Radeon Graphics
- Python: 3.14.2
- Node: v24.12.0
- Backend: FastAPI/Uvicorn，入口 src/puerto_rico/server/app.py；启动方式为 python -m uvicorn puerto_rico.server.app:app --app-dir src
- Frontend: React + Vite，目录 web/；开发方式为 npm.cmd run dev
- Dependency management: Python pyproject.toml/pytest/ruff/mypy；Frontend web/package.json + package-lock.json

---

## 成品能力摘要

### 已验证可用

- Headless core 可在无 Web、无 HTTP 的情况下运行完整随机局并到达 terminal。
- 4 人初始 setup 锚点、49 个建筑 tile 的数量构成、生产建筑静态字段和大建筑部分计分场景通过独立探针。
- Typed semantic actions、固定 128 大小的 RL action domain、跨进程 action mapping 和大量 mask ↔ engine 检查通过。
- 普通 snapshot 会隐藏对手精确 secret VP 和 hidden plantation deck；显式 debug view 有 DEBUG / OMNISCIENT 标记。
- 1000/10000 局随机 rollout、资源不变量检查、同进程 100 局 deterministic replay 和跨进程 20 个 seed replay 均完成，未发现死循环或资源负数。
- Core import boundary、Ruff、mypy、pytest、compileall 和 Vite production build 通过。

### 声称存在但未验证

- 浏览器中由 1 Human + 3 RandomBot 完成所有角色、多轮并正常终局。
- 17 种紫色建筑逐项的 ability / occupied 条件 / interaction golden matrix。
- Mayor、Builder、Captain 三种终局条件的 3 个 golden replay，以及 3 个 tie 场景。
- Frontend 的 export/load/validate replay、最终排名、完整 board 交互和浏览器 Network 隐藏信息渗透测试。
- 固定 shape/dtype、seat permutation 后等价的 RL observation contract。

### 明确缺失

- web/vite.config.ts 没有 /api proxy；开发前端访问 http://127.0.0.1:5173/api/games 得到 404。
- PuertoRicoEnv.reset() 返回的 info 只有 replay_id，不包含 action/observation schema version。
- 普通 GET /api/games/{game_id}/replay 未按 viewer 过滤，返回 replay seed。
- scripts/validate_replays.py 检查字段存在但不检查 schema version 的兼容性。
- state_hash() 的 payload 没有 RNG internal state。
- 生产 BuildingSpec 有成本、VP、槽位等字段，但紫色建筑 ability semantics 没有作为结构化 catalog 字段，文档也没有完成逐项实现映射。

---

## P0 问题

### P0-001 Mayor privilege 没有从 colonist supply 取额外殖民者

- 现象：Mayor privilege 应先从公共 colonist supply 取 1 名殖民者，再把 colonist ship 上的殖民者按顺时针分发。
- 证据：src/puerto_rico/core/engine.py:_compute_mayor_receipts()（约第 298 行）只读取并清空 state.colonist_ship，连续给 Governor 两次，然后从第二个 seat 开始分发；没有扣减 state.colonist_supply。
- 复现：seed=704，governor=0；动作序列 ChooseRole(Role.MAYOR)。
- 预期：colonist_supply=74，ship receipt 为 {0: 2, 1: 1, 2: 1, 3: 1}，总计 5 名。
- 实际：colonist_supply=75，colonist_ship=0，receipt 为 {0: 2, 1: 1, 2: 1, 3: 0}，总计 4 名。
- 影响：Mayor 轮的殖民者数量、后续空位补充和终局时点均可能错误，属于核心结果错误。现有 tests/rules/test_mayor.py 手工预置 mayor_received={0: 1, ...}，没有覆盖 role privilege 的真实入口。

### P0-002 Settler 阶段结束没有把未选择的 face-up plantation 放入 discard 并补市场

- 现象：规则要求 Settler 阶段所有玩家完成选择后，未被选择的明置 plantation tile 进入 discard，再补足下一轮明置市场。
- 证据：src/puerto_rico/core/engine.py:_settler_actions()（约第 363 行）提供选择，但 _finish_role_phase()（约第 737 行）直接进入下一个 role selection；除 setup 和 deck 耗尽时的重洗路径外，没有 Settler 市场清理动作。
- 复现：seed=703；ChooseRole(Role.SETTLER)，随后对 4 名玩家各执行 PassOptionalAction()。
- 预期：原 before_market 中未选择的 tile 出现在 plantation_discard，市场从 deck/discard 补足。
- 实际：plantation_discard=[]，市场仍为原始的 5 张 tile；独立探针输出 discard=[] before=(coffee,corn,tobacco,sugar,indigo)。
- 影响：公开 plantation 市场和隐藏 deck/discard 状态错误，长期改变可用 tile 分布和策略结果。

### P0-003 Captain 对空船平局和“装到最大”规则过度收紧

- 现象：当多个空 physical cargo ship 对当前 goods 可以装下同样的最大数量时，玩家应可在这些并列最大方案中选择；实现只返回容量最大的船。
- 证据：src/puerto_rico/core/engine.py:_physical_ship_options()（约第 581–597 行）计算 max_capacity 后只保留 ship.capacity == max_capacity，没有按“实际可装数量”保留并列方案。
- 复现：独立构造 seed=701 Captain state，phase_context 为 order [0,1,2,3]、cursor 0。
  - 玩家 0 持有 3 Indigo：预期可选 ship {0,1,2}，实际 {2}。
  - 玩家 0 持有 6 Indigo：预期可选 ship {1,2}，实际 {2}。
- 预期：遵守“能装最多”的强制约束，同时允许等量最大装载的 physical ship 选择。
- 实际：始终仅暴露 7 容量 ship 2；现有 tests/golden/test_captain.py::test_empty_ship_selection_uses_ship_with_largest_capacity 只用 5 个 goods，因此把该错误固定成了 happy-path 断言。
- 影响：合法动作集合错误，Captain 决策、船清空顺序、货物可运送量和终局分数可能改变。

### P0-004 普通 replay API 暴露 seed，可重建 hidden plantation deck

- 现象：正常 viewer 请求 /api/games/{game_id}/replay 时返回 replay envelope 的 seed。
- 证据：src/puerto_rico/server/app.py:get_replay()（约第 197–200 行）直接返回 Replay.from_state(record.state, record.actions).to_dict()；Replay 包含 seed，没有 viewer/information-mode 过滤。
- 复现：实际启动 backend 后创建 seed=714 的游戏，正常 GET /api/games/{id}/replay 返回 keys ...,"seed",...，响应中 replay_seed=714；同时正常 snapshot 没有 plantation_deck。
- 预期：普通玩家 replay 只能包含可公开重放所需信息，不能暴露可预测 hidden future randomness；seed 应仅限显式 debug/受控 replay 语境，或使用不包含秘密状态的公开 replay。
- 实际：seed 直接下发浏览器。结合当前固定 RNG 初始化方式和 semantic action log，可重新构造隐藏 plantation deck 顺序。
- 影响：违反普通 Human/RL information boundary；属于可作弊的隐藏信息泄漏。

---

## P1 问题

### P1-001 RL observation 没有实现文档声明的 canonical seat rotation

- 证据：docs/rl-interface.md 声明当前 agent 应旋转为 canonical seat 0；但 src/puerto_rico/rl/observation.py:12–16 直接调用 serialize_view(state, player_id, RULES_VISIBLE)，src/puerto_rico/core/visibility.py 按绝对 seat 顺序输出 players。
- 复现：seed=711，observe(state, 2)；实际 observation["players"][0]["seat"] == 0，预期当前 player 2 为 canonical 第一席。
- 影响：seat bias、跨 seat 参数共享和 seat permutation 等价性不成立。

### P1-002 RL reset metadata 和 observation shape/dtype contract 不完整

- 证据：src/puerto_rico/rl/env.py:54–59 的 reset() 只返回 {"replay_id": ...}；独立探针 seed=712 读取 info["action_schema_version"] 时得到 KeyError。Observation 是含可变长度 players[*].buildings、plantations、events 的嵌套 dict，没有固定 shape/dtype 说明。
- 预期：observation_schema_version、action_schema_version 进入 env metadata，且每个字段有稳定 shape/dtype/语义。
- 影响：checkpoint、policy、tournament 元数据无法可靠绑定 schema；不能直接视为 RL-ready。

### P1-003 state digest 没有覆盖 RNG internal state

- 证据：src/puerto_rico/core/replay.py:_state_payload()（约第 99 行）序列化 seed、deck 等字段，但没有 state.rng.getstate()；state_hash()（约第 170 行）对该 payload 做 SHA-256。
- 复现：分别 new_game(seed=709)，仅对第二个 state 执行 state.rng.random()；两个 digest 仍相同，独立探针报 RNG mutation did not change digest。
- 影响：digest 声称覆盖规则相关 state，但无法区分同 seed 下 RNG 已被消耗的两个状态；未来若发生未记录随机调用，会造成 replay/audit 误判。

### P1-004 replay validator 静默接受 schema version 不匹配

- 证据：scripts/validate_replays.py 的 REQUIRED_FIELDS 只检查 key 存在，随后按 seed 和 semantic actions 重放；没有比较 ruleset_version、engine_version、action_schema_version、observation_schema_version。
- 复现：基于 seed=710 的 replay 分别删除 action、替换 action、修改 seed、修改 action_schema_version=999。前三种返回码为 1；schema variant 返回码为 0 并打印 state_hash=PASS。
- 影响：不同 schema 的 replay 可被误判为当前版本有效，旧 checkpoint/replay 兼容性边界不可信。

### P1-005 Web 开发态前后端没有建立 API 连接，完整 Web 验收无法成立

- 证据：web/vite.config.ts 只有 React plugin，没有 proxy；web/src/App.tsx 使用相对 /api URL。backend 127.0.0.1:8000/health 返回 200，但 frontend 127.0.0.1:5173 上 POST /api/games 返回 404。
- 影响：按 README 的分别启动方式，浏览器无法创建游戏；即使改为同源部署，当前 UI 也没有完整 board/replay/export/load 交互，不能宣称可完整游玩一局。

### P1-006 关键完整性测试矩阵没有独立满足验收数量

- 证据：独立验证只构造了 3 个大建筑 scoring 场景；没有 5 个 large-building scenarios、3 个 end-condition golden replays、3 个 tie scenarios，也没有 17 种紫色建筑逐项 ability/interaction matrix。现有 tests 只有少量 test_scoring.py、test_builder.py 和 option/mask 测试。
- 影响：即使随机 rollout 完成，也不能证明终局时点、tie-break、Residence/Customs House/City Hall 等全部 Basic Game 语义正确。

### P1-007 规则资料没有提供完整的紫色建筑结构化语义映射

- 证据：docs/rules-reference.md 的 Violet catalog 仅列出类型和总量；catalog.BuildingSpec 保存 cost/VP/slots/footprint，但 ability semantics 分散在 engine 条件分支，未形成逐建筑的规则来源、occupied 条件和测试映射表。
- 影响：规则追溯和版本审计不足，尤其是大型建筑终局奖励和 Warehouse/Wharf 等高风险能力。

---

## P2 问题

### P2-001 Frontend 没有测试脚本

web/package.json 只有 dev、build、preview。运行 npm.cmd test -- --runInBand 返回 npm error Missing script: "test"。因此 frontend 没有声明的自动化测试入口。

### P2-002 当前 UI 仍是最小操作面板，不是验收要求的完整桌游桌面

web/src/App.tsx 展示 role bonus、部分资源和玩家摘要，但 market-placeholder 仍是占位区域；没有完整的 Quarry/goods/trading-house/cargo-ship 视觉区、建筑 occupancy/island board、event log、final ranking、replay export/load。Restart 和 Debug 按钮存在，但完整流程未通过浏览器点击验证。

### P2-003 HeuristicBot 基线策略强度很弱

validation/bot_baseline.py 1000 做 seat rotation 的 HeuristicBot vs 3 RandomBot，结果：平均分 6.044；first-place 5/1000 = 0.5%；rank distribution {1:5, 2:31, 3:91, 4:873}。这不阻塞规则修复，但当前 heuristic 作为 RL 回归基线的区分度有限。

### P2-004 RSS 指标未能采集

scripts/benchmark_env.py --games 1000 输出 RSS memory=unavailable (install psutil for process RSS)。这是本环境依赖缺失，不把它误判为产品性能失败；但验收记录不完整。

---

## P3 问题

无当前需要单独列为 P3 的问题；在 P0/P1 修复前，命名和 UI polish 不影响结论。

---

## 规则覆盖矩阵

| Area | Implementation | Existing Tests | Independent Validation | Result |
|---|---|---|---|---|
| 4-player setup | catalog.FourPlayerSetup、engine.new_game | tests/unit/test_setup.py | seed 702，4 个 governor 全部核对 | PASS |
| Settler | _settler_actions、Settler state path | tests/rules/test_optionality.py | seed 703 + 4 次 pass 捕获市场清理错误 | FAIL |
| Mayor | _compute_mayor_receipts、_finish_mayor | tests/rules/test_mayor.py 只测手工 receipt allocation | seed 704 入口测试捕获 privilege 错误 | FAIL |
| Builder | building cost/supply/space path | tests/rules/test_builder.py | mask/invariant 覆盖，未完成全 interaction matrix | PARTIAL |
| Craftsman | production/capacity path | tests/rules/test_optionality.py + rollout | 资源守恒和 rollout，未做独立 scarcity golden | PARTIAL |
| Trader | trading-house/sell path | option tests + rollout | 未做独立完整价格/Office/市场叠加 golden | PARTIAL |
| Captain | _physical_ship_options、_captain_actions | tests/golden/test_captain.py | 10 cases：8 pass、2 fail | FAIL |
| Prospector | ROLE_CATALOG + role phase path | 无专门完整角色 golden | 未独立验证 privilege/无行动/推进 | PARTIAL |
| 12 small violet | 12 types × 2 in BUILDING_CATALOG | catalog/option tests | 无 12 种逐项 ability matrix | PARTIAL |
| 5 large violet | 5 unique types, 2 city spaces | tests/rules/test_scoring.py 少量 | Guild Hall/City Hall/Fortress 3 场景 pass；Residence/Customs 未覆盖 | PARTIAL |
| End game | _trigger_end_condition、_finish_mayor 等 | 无独立三终局 golden 文件 | 未构造 3 个 end-condition replay | PARTIAL |
| Tie-break | scoring/ranking path | 无 3 tie 场景 | 未验证 doubloons + goods 后真正并列 | PARTIAL |
| Hidden information | core.visibility、server viewer mode | tests/unit/test_visibility.py | 普通 snapshot pass；普通 replay seed leak | FAIL |
| Replay | Replay、SHA-256 state_hash | tests/unit/test_replay.py、random integration | same-process/cross-process pass；RNG/schema tamper gaps | FAIL |
| RL action mask | ActionCodec、fixed semantic domains | tests/integration/test_rl_interface.py | 17156 true mask entries 接受，false representative 拒绝 | PASS |
| RL observation | rl.observation.observe | RL integration only | 无 canonical rotation，reset metadata/shape contract 缺失 | FAIL |
| Web E2E | React UI + FastAPI API | 无 frontend test script | 浏览器不可用；直接 frontend /api/games 为 404 | UNVERIFIED / FAIL |

---

## 静态规则数据核对

### Setup

独立 validation/acceptance_audit.py::_setup_probe() 对 governor=0,1,2,3 全部执行：

| 项目 | 实际 | 结果 |
|---|---:|---|
| players | 4 | PASS |
| initial money | 3 each | PASS |
| relative plantations | Indigo, Indigo, Corn, Corn | PASS |
| VP supply | 100 | PASS |
| colonist supply | 75 | PASS |
| colonist ship | 4 | PASS |
| cargo ships | 5 / 6 / 7 | PASS |
| face-up plantation market | 5 | PASS |
| quarry supply | 8 | PASS |
| roles | exactly Settler, Mayor, Builder, Craftsman, Trader, Captain, Prospector | PASS |

独立 setup probe 没有直接完成“每轮 4 选、3 张未选 role 各加 1 doubloon、Governor 轮换”的完整多轮 golden；这些仍依赖现有状态机/随机 rollout 证据。

### Buildings

独立 catalog probe 输出 49 tiles / 20 production / 24 small violet / 5 large violet。生产字段实际为：

| Building | Cost | VP | Quantity | Colonist slots | Production capacity |
|---|---:|---:|---:|---:|---:|
| Small Indigo Plant | 1 | 1 | 4 | 1 | 1 |
| Large Indigo Plant | 3 | 2 | 3 | 3 | 3 |
| Small Sugar Mill | 2 | 1 | 4 | 1 | 1 |
| Large Sugar Mill | 4 | 2 | 3 | 3 | 3 |
| Tobacco Storage | 5 | 3 | 3 | 3 | 3 |
| Coffee Roaster | 6 | 3 | 3 | 2 | 2 |

12 个 small violet 类型各为 2 栋，5 个 large violet 类型各为 1 栋；large violet 的 catalog city_spaces=2、基础 VP=4、slot=1。数量/静态字段通过，然而 quarry discount column 与每种紫色 ability 没有被独立完整核对；BuildingSpec.quarry_discount_limit 是由 VP 推导的属性，不是显式的规则列字段，因此不能给静态规则完整 PASS。

### Goods / prices / supplies

GOODS_CATALOG 实际为：Corn price=0/supply=10、Indigo 1/11、Sugar 2/11、Tobacco 3/9、Coffee 4/9，公共 supply 总量 50。独立探针核对了总 supply 50 和随机 transitions 的 goods conservation；价格逐项仍主要由 tests/unit/test_catalog.py 和 catalog 代码提供证据，未做完整独立价格 golden。

---

## Captain 专项

规则来源为官方规则书 Captain/Shipping 章节；实现和独立状态构造均在 src/puerto_rico/core/engine.py 与 validation/acceptance_audit.py。10 个 adversarial cases 使用 seed 701 的人工 Captain state：

| # | 专项 | 结果 | 证据摘要 |
|---:|---|---|---|
| 1 | 有货时不能 Pass、装船强制 | PASS | 1 Indigo 时无 PassOptionalAction |
| 2 | 3 goods 时空船并列最大装载 | FAIL | 实际 ship {2}，预期 {0,1,2} |
| 3 | 6 goods 时不应留下货物的并列最大装载 | FAIL | 实际 {2}，预期 {1,2} |
| 4 | 已有同类货物的 physical ship 可继续装 | PASS | 只返回 existing ship 0 |
| 5 | 同一种 goods 不得分到多个 physical ships | PASS | mask/action probe 通过 |
| 6 | physical ships blocked 时 Wharf 仍可用 | PASS | UseWharf(Indigo) 可用 |
| 7 | Harbor 每次实际 shipment action 奖励 | PASS | 事件 VP amount=2 |
| 8 | Wharf 每 Captain phase 最多一次 | PASS | 第二次 Wharf 不在 legal actions |
| 9 | 满载实体船在 storage 前清空 | PASS | ship 2 回到 empty |
| 10 | 未满实体船在 phase 结束前保留 | PASS | partial ship 0 保留 |

结论：Captain 不是“全错”，但第 2、3 项是合法 action set 的规则错误，足以保留 P0。

---

## Mayor 专项

独立入口测试 seed=704 -> ChooseRole(MAYOR) 直接检查了 privilege、ship、receipt 总数。实际只分发 ship 上的 4 名殖民者，Governor 获得两次 ship receipt，公共 supply 没有减少。官方规则要求 Mayor privilege 额外从 supply 取 1 名；因此 P0-001 成立。

已有 Mayor allocation 测试能拒绝在有空 building circle 时把 colonist 留在 San Juan，也能提交合法 placement；这证明 allocation validator 的局部行为存在，但不能抵消 Mayor receipt 入口错误。_finish_mayor() 的 refill minimum/shortage/end flag 路径也没有独立终局 golden 覆盖。

---

## End game / scoring 专项

独立 probe 检查了 3 个大建筑奖励场景：

1. Guild Hall occupied/unoccupied production building count：通过；
2. City Hall + Hacienda 的 violet count：通过；
3. Fortress + 5 San Juan colonists + occupied Fortress：通过。

现有 score_player() 也通过了 unoccupied City Hall 的 printed VP 基础分测试。尚未完成：

- Residence、Customs House 独立奖励；
- 5 个大建筑 scenario 的最低数量；
- Mayor colonist refill shortage、Builder 第 12 city space、Captain VP supply exhausted 的三个 golden replay；
- 每个终局“触发但本轮正确收尾”的时点检查；
- 3 个 tie 场景：先比较 doubloons + goods，仍相同保留并列。

因此大建筑局部计分为 PASS，完整 End game/scoring 验收为 PARTIAL，不能作为完成证明。

---

## Hidden-information 审计

### Human API

实际 HTTP backend smoke 使用创建出的 game game-482683ea0171：

- GET /api/games/{id}?viewer=0 返回 200；正常 view 没有 plantation_deck，对手 secret_vp 为 null/hidden，自己的 secret VP 可见。
- GET /api/games/{id}/legal-actions?viewer=0 返回 7 个初始动作；使用非当前 viewer 请求不返回可执行动作。
- GET /api/games/{id}?debug=true 返回 200，view 有 debug_label="DEBUG / OMNISCIENT" 和 deck，属于显式 debug 视图。
- 但 GET /api/games/{id}/replay 返回 replay_seed=714。该接口没有 viewer 过滤，故整体结论不是安全通过。

### Frontend payload

没有可用的 in-app Browser 实例，无法完成 Network/DOM E2E；直接 HTTP 已证明 Vite dev server 的 /api 不是 backend API（404）。不能以页面上“VP hidden”文字替代 payload 级验证。

### RL observation

observe(state, player_id) 默认不包含 plantation_deck、RNG 字段或对手精确 secret VP；这是 PASS 的局部证据。由于 replay seed 会从正常 API 到达浏览器/客户端，且 canonical/schema contract 也不完整，不能判定 RL 整体公平。

### Bot interface

src/puerto_rico/bots/base.py 的 Policy.act() 只接收 observation、DecisionRequest、legal action mask；RandomBot 仅在 true mask 内采样，HeuristicBot 仅扫描 mask。没有发现 bot 直接接收 omniscient GameState 的生产接口。

结论：
LEAK FOUND

---

## RL 接口审计

### Action space

- fixed size: 128
- schema version: ActionCodec.schema_version=2
- stable across process: PASS；独立 process A/B 的 128 个 id→semantic repr 完全一致
- semantic mapping: PASS；不是当前 legal_actions() 列表下标，独立 probe 观察到 73 个可 decode/mapped ids

### Legal mask

独立对 seed 0..11 的推进状态检查了 true mask 集合是否等于 semantic legal_actions 编码集合；共 decode/execute 17156 个 true entries，全部被 engine 接受；代表性 false ids 被 engine 拒绝。结果 PASS。

### Observation

存在 observation_schema_version=1 字段，但 observation 是 variable-length nested dict，缺少固定 shape/dtype 和每字段 tensor/编码契约。RL reset 的 info 不包含两个 schema version，见 P1-002。

### Canonical seat rotation

FAIL。文档声称当前 agent 为 canonical seat 0，但 observe(state,2) 的第一个 player 仍是 absolute seat 0；没有通过 seat permutation equivalence。

### Rewards

PASS（架构层）：src/puerto_rico/rl/rewards.py 提供 winner_only、terminal_rank、terminal_score_margin，core 没有 reward shaping 字段或 PyTorch/PettingZoo/FastAPI 依赖。reward 没有独立 wrapper property test，但实现边界符合设计。

---

## Determinism / Replay

- same-process: PASS；独立 inline replay probe 对 seed 0..99 重放同一 semantic action sequence，events、final_scores、ranking、SHA-256 state hash 全部一致。
- cross-process: PASS（部分）；validation/acceptance_audit.py 对 20 个 seed 启动两个独立 Python process，action mapping/replay digest 一致。
- digest method: PASS（算法）；replay.state_hash() 使用排序 JSON + SHA-256，没有使用 Python hash()；但 RNG state 未纳入，见 P1-003。
- tamper tests: 删除 action、替换 action、修改 seed 均返回非零并被拒绝；schema version 999 返回 0 并静默通过，见 P1-004。
- baseline replay command python scripts/validate_replays.py 在未提供文件时只打印 replay schema fields=PASS (no file supplied)，不能作为实际 replay 内容验收证据。

---

## Random rollout / Fuzz

- games: 标准脚本 1000 局；额外 10000 局；独立 conservation probe 100 个 seed。
- seeds: 标准 seed=0..999 和 0..9999；独立资源 probe 0..99。
- crashes: 0
- deadlocks: 0；所有局到达 terminal
- invariant failures: 0；标准脚本和独立资源/建筑/goods/plantation/colonist/ship 检查均通过
- action-mask mismatches: 0；17156 个 true mask action 全部可执行，代表性 false action 全部拒绝
- mean decisions/game: 269.69（1000 局统计）
- min/max: 173 / 398 decisions per game（1000 局独立统计）
- standard 1000 output: random games=1000 seed=0 decisions=269687 status=PASS
- standard 10000 output: random games=10000 seed=0 decisions=2669297 status=PASS

说明：rollout 无异常不等于规则正确；本次 Settler/Mayor/Captain adversarial tests 正是在 rollout 之外发现错误。

---

## Bot 基线

### RandomBot

PASS（接口层）：只从 true legal mask 均匀采样，空 mask 抛出明确错误；没有访问 omniscient state 的接口路径。

### HeuristicBot vs RandomBot

python validation/bot_baseline.py 1000，seat rotation 后：

    {"games":1000,"heuristic_average_score":6.044,"heuristic_first_place_rate":0.005,"heuristic_first_place_by_seat":{"0":1,"1":1,"2":2,"3":1},"heuristic_rank_distribution":{"1":5,"2":31,"3":91,"4":873}}

这是 P2 基线质量问题，不把它当成规则正确性的证据或 P0。

---

## Web E2E

- Human + 3 Bots: backend create endpoint 可创建该 seat 配置；浏览器完整操作未完成。
- complete game: 未验证；浏览器不可用，开发态 frontend /api 404。
- all roles interacted: 未验证。
- secret VP: 正常 backend snapshot 的对手 VP 隐藏通过；普通 replay seed 泄漏失败。
- replay: backend endpoint 存在，但普通 response 暴露 seed；UI 没有 export/load replay 控件。
- restart seed: App.tsx 有 seed 输入和 Restart 源码路径，未通过浏览器点击验证。
- debug spectator: backend debug=true 返回醒目标识和 deck；UI 有 Debug 按钮，但未完成浏览器 E2E。

浏览器证据限制：按 browser skill 流程请求 in-app Browser，agent.browsers.list() 返回空列表，没有可用浏览器实例。因此本节的 browser E2E 不能写成 PASS。

---

## 性能

- CPU: AMD Ryzen 9 8945HX with Radeon Graphics
- Python: 3.14.2
- games/s: 113.29（python scripts/benchmark_env.py --games 1000）
- decisions/s: 30553.89
- mean decisions/game: 269.69
- p50: 0.008659 s/game
- p95: 0.011085 s/game
- RSS: unavailable；benchmark 提示安装 psutil 后才能采集

core headless benchmark 没有经过 HTTP，也没有发现产品 core 使用每步 JSON round-trip 或大对象 deepcopy；因此性能路径本身可用于原型实验。但由于 P0 规则错误、P0 信息泄漏和 P1 observation 契约问题，**单机 PPO/MAPPO 原型适用性：NO**。这里的 NO 是整体可信度结论，不是吞吐量门槛。

---

## 工程质量

- formatter: pyproject.toml 没有声明独立 formatter check；未将“没有命令”冒充 PASS。
- lint: PASS；ruff check src tests scripts 和 ruff check validation
- typecheck: PASS；mypy src、mypy validation
- backend tests: PASS；python -m pytest -q = 50 passed in 1.16s
- frontend tests: FAIL/UNAVAILABLE；npm.cmd test -- --runInBand = Missing script: "test"
- frontend build: PASS；npm.cmd run build，Vite build 完成
- compile: PASS；python -m compileall -q src scripts tests
- architecture boundary: PASS；独立扫描 src/puerto_rico/core/*.py 未发现 FastAPI、Starlette、Pydantic、React、Torch、PettingZoo、Gymnasium、HTTP client 等反向依赖
- code smell scan: 未发现生产代码中的 except Exception: pass、TODO/stub/fake data 或产品 core deepcopy；验证脚本自身的捕获异常仅用于记录 adversarial case。

---

## 实际执行命令

以下命令均在 D:\spark\编程练习\波多黎各 执行，除注明外退出码为 0：

    git status --short
    git rev-parse HEAD
    git log -1 --oneline
    # 三条均失败：not a git repository

    python -m pytest -q
    # 50 passed in 1.16s

    ruff check src tests scripts
    # All checks passed!
    ruff check validation
    # All checks passed!

    mypy src
    # Success: no issues found in 27 source files
    mypy validation
    # Success: no issues found in 2 source files

    python -m compileall -q src scripts tests

    python scripts/play_random_games.py --games 1000 --seed 0
    # random games=1000 seed=0 decisions=269687 status=PASS

    python scripts/play_random_games.py --games 10000 --seed 0
    # random games=10000 seed=0 decisions=2669297 status=PASS

    python scripts/benchmark_env.py --games 100
    # games/s=121.45; decisions/s=31986.66; mean=263.37; p50=.008224s; p95=.009947s; RSS unavailable

    python scripts/benchmark_env.py --games 1000
    # games/s=113.29; decisions/s=30553.89; mean=269.69; p50=.008659s; p95=.011085s; RSS unavailable

    python validation/acceptance_audit.py
    # exit code 1 by design because findings were detected; counts PASS=10, FINDING=8, FAIL=0
    # audit script SHA-256:
    # d669036b96b056c93334e199b12ae83477606c01f08ae9a589d4f5fad0bfa06e

    python validation/bot_baseline.py 1000
    # completed; JSON statistics recorded in Bot 基线 section

    python -m uvicorn puerto_rico.server.app:app --app-dir src --host 127.0.0.1 --port 8000
    # /health=200; API endpoint smoke passed; process was stopped after validation

    cd web
    npm.cmd test -- --runInBand
    # npm error Missing script: "test"
    npm.cmd run build
    # tsc + Vite production build PASS
    npm.cmd run dev -- --host 127.0.0.1 --port 5173
    # GET / = 200; POST /api/games = 404 without proxy

额外独立 inline probes：same-process deterministic replay 100 seeds PASS；1000 局决策统计为 269687，mean 269.69，min 173，max 398。

---

## 未能验证的项目

未验证不等于 PASS：

- 当前环境没有可用的 in-app Browser 实例；完整浏览器 E2E、Network payload、点击所有角色、完整终局和页面视觉结构未验证。
- 仓库没有 .git，无法记录 commit、dirty files 或 diff 范围的机器可验证结果。
- 跨进程 deterministic replay 独立 probe 为 20 个 seed；同进程为 100 个 seed，未执行 100 个跨进程 seed 的扩大矩阵。
- 没有完成 5 个大建筑 scenario、3 个 end-condition golden replay、3 个 tie scenario 和 17 种紫色建筑逐项 interaction matrix。
- API 的 wrong actor、malformed action、stale action、terminal action、unknown game id 等负向 HTTP 矩阵没有逐项独立覆盖；已有 server tests 只覆盖部分路径。
- RSS 因环境缺少 psutil 未采集。
- 没有 checkpoint/tournament metadata 适配器，因此 schema 进入 checkpoint/league 的长期兼容性未验证。

---

## 评分明细

| Category | Score | Max | Evidence |
|---|---:|---:|---|
| 规则正确性 | 13 | 30 | setup/catalog/局部 scoring 通过，但 Mayor、Settler、Captain 有 P0 结果错误 |
| 规则覆盖完整度 | 8 | 15 | 7 roles/49 tiles 存在，独立角色和终局矩阵不完整 |
| 隐藏信息 / 公平性 | 3 | 10 | normal snapshot 过滤通过，但 replay seed 是 P0 leak |
| Determinism / Replay | 6 | 10 | SHA-256、100 同进程、20 跨进程通过；RNG/schema tamper 有缺陷 |
| RL action / mask | 9 | 10 | 固定 128、跨进程稳定、17156 mask entries 等价；缺少更宽负向矩阵 |
| RL observation | 3 | 10 | 有版本字段且无直接 deck/对手 VP，但 canonical、metadata、shape/dtype 不合格 |
| 架构隔离 | 5 | 5 | core headless 且无 server/RL framework 反向依赖 |
| Web 可玩性 | 1 | 5 | build/health 可用，但 /api 404、UI不完整、E2E不可用 |
| 测试 / fuzz | 3 | 3 | 50 tests、10000 rollout、独立 invariants 均运行；仍被 adversarial 找到 bug |
| 工程质量 / 文档 | 1 | 2 | docs/静态检查齐全，但 frontend test script 和完整规则映射缺失 |
| **Total** | **52** | **100** | 有未修复 P0，分数按规则上限低于 60 |

---

## 是否允许进入下一阶段

### 开始 PPO / MAPPO 原型

NO

理由：核心 Basic Game 规则有 P0 错误；正常 replay 可泄露 seed；RL observation 没有稳定 canonical/metadata/shape contract。

### 开始 self-play

NO

理由：self-play 会把错误的 Mayor/Settler/Captain 规则和 hidden-information leak 放大，当前 rollout 不能作为可信训练数据生成器。

### 与真人朋友进行强度测试

NO

理由：规则结果尚不可信，且 Web 浏览器流程没有建立；HeuristicBot 的 0.5% first-place 也不能替代正确性证据。

---

## 修复优先级

1. 修正 Mayor privilege、Settler market discard/refill、Captain 并列最大装载；为每个问题加入从真实 role entry 到 phase end 的独立 golden tests。
2. 重新设计普通 replay 信息策略，禁止普通 viewer 获取 seed/可重建 hidden deck；补 schema version 校验、tamper tests，并把 RNG state 纳入 digest 或明确定义 RNG checkpoint。
3. 实现版本化、固定 shape/dtype、canonical seat rotation 的 RL observation；让 reset/step metadata 明确返回 action/observation schema version，并增加 seat permutation test。
4. 修复 Vite/API 同源或 proxy 配置，完成四人 board、event log、final ranking、replay export/load 和浏览器 E2E；再做 API 负向矩阵及前端测试。
5. 完成 17 种紫色建筑、三种终局、三个 tie 和所有大建筑的规则来源—实现—测试矩阵；随后再评估 HeuristicBot 作为基线的强度。

---

## 最终建议

当前仓库是否已经是一个可信的 Puerto Rico 4 人 RL 训练底座？

**NO。**

它已经具备较好的 headless 架构、固定 semantic action/mask、基础 replay 和随机 rollout 骨架，但独立验收实际证明了三处会改变游戏结果的 P0 规则错误、一个普通 replay hidden-information P0 泄漏，以及多个阻塞 RL/Web 的 P1 缺口。在这些问题通过独立 golden、信息边界和跨进程 schema 验证之前，不应开始正式 PPO/MAPPO 或 self-play 训练。
