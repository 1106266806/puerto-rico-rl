# Puerto Rico AI 阶段验收报告

## 验收结论

**FINAL VERDICT:** FAIL

**RL READINESS:** NOT READY

**Score:** 56 / 100

核心引擎可以无头运行完整随机对局，且此前四个 P0 修复（Mayor、Settler、Captain 船选择、公开 replay seed）本轮均通过；但当前实现仍在最终排名并列处理和默认随机 Governor 的 replay 路径上产生结果级错误，并且 RL observation/action 契约与开发态 Web 连接尚未达到可训练、可游玩的验收标准。

规则核对依据为 [Rio Grande Games 原版 Puerto Rico Basic Game Rules](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf)，重点核对 printed pp. 2–12 / PDF pages 1–12 的 setup、角色、建筑、Captain、终局和计分规则。

---

## 验收对象

- Commit: `db2962e3f54e4f363117edbec5e87f81c522103f` (`docs: archive P0 remediation report`)
- Branch: `fix/acceptance-p0`
- Dirty tree: 是。任务开始时已存在：根目录历史 Prompt/Report 删除、`AGENTS.md` 修改、`prompts/` 未跟踪归档目录，以及 `reports/OPTIONALITY_AUDIT_REPORT.md`、`reports/VALIDATION_REPORT.md`。这些内容未被覆盖或回滚。
- Date: 2026-08-25
- OS: Microsoft Windows 11 Home Chinese, `10.0.26200`, build `26200`
- CPU: AMD Ryzen 9 8945HX with Radeon Graphics, 16 cores / 32 logical processors
- Python: `3.14.2`
- Node: `v24.12.0`
- uv: 未安装（`uv --version` 命令不可用）
- Backend: FastAPI/Uvicorn，`src/puerto_rico/server/app.py`，README 启动命令为 `python -m uvicorn puerto_rico.server.app:app --app-dir src --reload`
- Frontend: React + Vite，目录 `web/`，README 启动命令为 `npm.cmd run dev`
- Dependency management: `pyproject.toml` + pytest/Ruff/mypy；`web/package.json` + `package-lock.json`
- 本次实际读取的验收 Prompt: `prompts/ACCEPTANCE_VALIDATION_PROMPT.md`
- 历史开发 Prompt 的实际归档路径: `prompts/DEVELOPMENT_PROMPT.md`（根目录 `DEVELOPMENT_PROMPT.md` 已被归档删除）

---

## 成品能力摘要

### 已验证可用

- `core` 可直接 headless 推进完整四人随机对局，不需要 Web、HTTP、FastAPI 或 RL 框架。
- 4 人 setup、Governor-relative 初始 plantation、公共资源、7 张角色和 49 栋建筑的数量构成通过独立静态探针。
- Mayor privilege、Settler 阶段 market discard/refill、Captain 实际最大装载量平局和 public replay redaction 的既有 P0 修复通过。
- Captain 独立对抗套件 10/10 通过；其中包含强制装船、并列船、Wharf、Harbor、Warehouse 清理时点和未满船保留。
- 普通 snapshot 隐藏对手精确 VP、hidden plantation deck、seed 和 RNG；显式 debug snapshot 带 `DEBUG / OMNISCIENT` 标签。
- 固定 128-id action domain 的简单语义映射跨 Python process 一致；已返回的 mask 项可被 engine 接受。
- 10,000 局 RandomBot rollout 完成，未发现死锁、无 action 或基本资源/状态不变量失败。
- explicit `governor=0` 的跨进程 replay digest、SHA-256 digest 和 RNG checkpoint 探针通过。
- Ruff、mypy、compileall、69 个 pytest 和 Vite production build 通过。

### 声称存在但未验证

- 浏览器中由 `1 Human + 3 RandomBot` 完成全角色、多轮、终局、重启和 replay 导入导出的完整 E2E。
- 浏览器 Network/WebSocket payload 的实际隐藏信息渗透测试。
- 17 种紫色建筑逐项 ability、occupied 条件和组合交互的完整独立矩阵。
- 3 个完整终局 golden replay、5 个大型建筑 scoring scenario 和 3 个 tie scenario。
- RL observation 的固定 shape/dtype、字段 schema 完整性和 seat permutation 等价性。
- 1,000 局 HeuristicBot vs RandomBot 基线统计；该命令在 184 秒超时，只有 100 局统计完成。

### 明确缺失或不符合契约

- exact tie 仍由绝对 seat 作为第三排序键，不能保留并列。
- `governor=None` 创建的 replay 只保存实际 Governor，不保存该随机选择已经消耗的 RNG 步骤；使用 replay envelope 重放会失败。
- RL observation 没有按文档把当前 agent 旋转为 canonical seat 0。
- `PuertoRicoEnv.reset()` 的 `info` 只有 `replay_id`，没有 action/observation schema metadata；observation 也没有固定 shape/dtype contract。
- Mayor allocation 和 Captain storage 的多个合法语义方案被压缩到单个 RL id，RL 无法选择这些方案。
- Vite dev server 没有 `/api` proxy；按 README 分别启动前后端时，浏览器向 `5173/api/games` 提交得到 404。
- frontend 没有 test script，页面仍有 `market-placeholder`，缺少验收要求的完整桌游桌面和 replay/event UI。

---

## P0 问题

### P0-001 — Exact tie 被绝对 seat 私自打破

- 现象：最终分数相同且 `doubloons + goods` 也相同的玩家，仍被按 seat 排出先后，没有并列结果。
- 证据：`src/puerto_rico/core/scoring.py:60-70` 的 `rank_players()` 排序键为 `(-score, -(money + goods), seat)`；没有 tie group 或并列 rank 表达。
- 复现命令：

  ```powershell
  $env:PYTHONPATH='src'
  @'
  from puerto_rico.core.model import PlayerState
  from puerto_rico.core.scoring import rank_players
  players = [PlayerState(seat=i, name=f"P{i}") for i in range(4)]
  print(rank_players(players, {0: 10, 1: 10, 2: 4, 3: 2}))
  '@ | python -
  ```

- 实际：`[0, 1, 2, 3]`。玩家 0 和玩家 1 的分数及资源相同，但 ranking 仍声称玩家 0 排在玩家 1 前面。
- 预期：先比较 `doubloons + goods`；仍完全相同则保留并列，不引入 seat 作为第三 tie-break。
- 影响：final ranking、`GameEnded.ranking` 和 `PuertoRicoEnv.ranking` 会在合法的完全平局中给出错误结果；这属于终局规则结果错误。

### P0-002 — 默认随机 Governor 的 replay 不可重放

- 现象：`new_game(seed=..., governor=None)` 会先用 RNG 抽 Governor；Replay 只保存 `initial_governor`，验证器随后以显式 Governor 重建，导致 RNG 状态和 hidden plantation deck 不同。
- 证据：`src/puerto_rico/core/engine.py:120-132`；`src/puerto_rico/core/replay.py:99-170`；`scripts/validate_replays.py:48-59`。
- 最小复现：

  ```powershell
  $env:PYTHONPATH='src'
  @'
  from puerto_rico.core.engine import new_game
  from puerto_rico.core.replay import state_hash
  a = new_game(seed=0)
  b = new_game(seed=0, governor=a.initial_governor)
  print(a.initial_governor, state_hash(a) == state_hash(b))
  '@ | python -
  ```

- 实际：seed `0` 的 `initial_governor=3`，digest 为 `False`，两局初始 face-up market 已不同。
- 端到端 replay 复现：对 `GameStore.create(seed=0, governor=None, bot_seats=frozenset())` 生成 internal replay，再运行 `python scripts/validate_replays.py <temp replay>`，返回码 `1`，报 `replay state hash mismatch`。
- 预期：replay envelope 中的 seed、seat configuration、Governor 和 RNG 起点应足以重建完全相同的初始状态及 action sequence。
- 影响：API 的默认 Governor 配置不满足 deterministic replay；当前显式 `governor=0` 的脚本路径不能覆盖这个公开配置。

---

## P1 问题

### P1-001 — RL canonical seat rotation 未实现

- 文档 `docs/rl-interface.md` 声明当前 agent 应旋转为 canonical seat 0。
- 证据：`src/puerto_rico/rl/observation.py:12-16` 直接调用 `serialize_view()`；`src/puerto_rico/core/visibility.py:73` 按绝对 `[0, 1, 2, 3]` 输出 players。
- 复现：`observe(new_game(seed=711, governor=0), 2)` 输出 `OBS_SEAT_ORDER [0, 1, 2, 3]`。
- 预期：viewer/agent 2 应位于 canonical observation 的第一个相对 seat，其他玩家按固定相对顺序排列，并保留 absolute seat 供 replay/UI 使用。
- 影响：共享策略会产生不必要的 seat bias，seat permutation contract 不成立。

### P1-002 — RL schema metadata 和 observation tensor contract 不完整

- 证据：`src/puerto_rico/rl/env.py:54-59` 的 `reset()` 返回 `info` 只有 `replay_id`；`step()` 的 info 也只有 replay id 和 events。
- 复现：`env.reset(seed=712)` 的 `RESET_INFO_KEYS` 为 `['replay_id']`，读取 `info['action_schema_version']` 得到 `KeyError`。
- 预期：`action_schema_version=2`、`observation_schema_version=1` 应真实进入 env metadata，并有稳定字段、shape、dtype 和版本 contract。
- 实际 observation 是包含可变长度 `players[*].plantations`、`buildings`、`events` 的嵌套 dict；没有可供 checkpoint 绑定的固定 shape/dtype 规范。
- 影响：不能可靠绑定 policy/checkpoint/tournament 到 observation schema，也不能把该接口视为完整 RL-ready observation。

### P1-003 — Mayor allocation / Captain storage 的 RL action domain 丢失合法策略选择

- 复现探针：给玩家 0 增加两个空 building circles 后进入 Mayor；engine 接受一个不在 `legal_actions()` 返回列表中的合法替代 allocation。输出为 `MAYOR_LEGAL_COUNT 1`，但 alternative allocation `accepted`。
- 证据：`src/puerto_rico/core/engine.py:1431-1460` 对 `COLONIST_ALLOCATION` 只返回 `_default_allocation()`；`src/puerto_rico/rl/action_codec.py:84-101` 将所有 `SubmitColonistAllocation` 压到 id `121`，并从当前 legal list 选择第一个 canonical payload。
- Captain storage 复现：两种商品各有 2 桶、无仓库时 `STORAGE_LEGAL_COUNT 3`，但所有方案的 codec id 都是 `[120]`。
- 预期：要么提供完整可选宏动作的稳定编码，要么按 Prompt 要求在 adapter 层实现有上界的 micro-decisions；当前实现两者都没有。
- 影响：RL policy 不能控制合法的 Mayor relocation 或 storage choice；当前 mask↔engine 测试只证明“返回出来的动作”可执行，不能证明完整策略空间被表达。

### P1-004 — Web dev server 与 authoritative API 未连通，浏览器完整 E2E 无法成立

- 证据：`web/vite.config.ts` 只有 React plugin，没有 proxy；`web/src/App.tsx:79-110` 使用相对 `/api/...` fetch。
- 实际运行：

  ```text
  backend POST http://127.0.0.1:8000/api/games -> 200
  frontend POST http://127.0.0.1:5173/api/games -> 404
  ```

- 预期：README 的分别启动方式应让 Vite 开发页把 `/api` 转发到 authoritative backend，或提供同源部署方式并完成验证。
- 影响：前端页面即使能加载，也不能按 README 创建游戏和提交动作。

### P1-005 — 关键规则覆盖的独立证据不足

- 现有 69 个 pytest 和随机 rollout 通过，但尚未提供 Prompt 要求的 17 种紫色建筑逐项 ability/interaction matrix、5 个 large-building scoring scenarios、3 个 end-condition golden replays、3 个 tie scenarios。
- `docs/rules-reference.md` 的紫色建筑部分列出类型和数量，但没有逐项 ability、occupied 条件、来源页码到测试的完整映射。
- 影响：随机完成对局不能证明 Residence、Customs House、City Hall、Warehouse、University 等所有边界语义正确；在 P0/P1 修复前不得开始正式 self-play。

---

## P2 问题

### P2-001 — Frontend 不是完整的桌游桌面

- `web/src/App.tsx:164-166` 使用 `market-placeholder`；当前页面没有验收要求的 quarry、goods supply、Trading House、三艘 cargo ships、完整 building occupancy/island、event log、final ranking、replay export/load。
- 页面有 Restart 和 Debug 按钮，但没有通过浏览器完成全局流程的证据。

### P2-002 — Frontend 没有自动化测试入口

- `web/package.json` 只有 `dev`、`build`、`preview`。
- `npm.cmd test -- --runInBand` 返回 `npm error Missing script: "test"`。

### P2-003 — HeuristicBot 基线运行慢且强度很弱

- `validation/bot_baseline.py 1000` 在 184 秒超时（exit code 124）。
- 100 局 seat-rotated 统计完成：`heuristic_first_place_rate=0.01`，rank distribution `{1:1, 2:2, 3:8, 4:89}`，average score `6.19`。
- 这不单独阻塞规则引擎，但当前基线不适合作为有区分度的 RL regression opponent。

### P2-004 — Benchmark 无 RSS

- `python scripts/benchmark_env.py --games 1000` 的 RSS 输出为 `unavailable (install psutil for process RSS)`。
- games/s 和 decisions/s 已测得；这是环境观测缺失，不把它误报为 core correctness failure。

---

## P3 问题

无需要单独列为 P3 的问题。当前更高优先级的结果、RL contract 和 Web 集成缺陷未解决。

---

## 规则覆盖矩阵

| Area | Implementation | Existing Tests | Independent Validation | Result |
|---|---|---|---|---|
| 4-player setup | `catalog.py`, `engine.new_game()` | `tests/unit/test_setup.py` | 4 个 Governor seat 的 setup probe | PASS |
| Settler | `_settler_actions()`, `_finish_settler_market()` | `test_optionality.py`, `test_p0_remediation.py` | market discard/refill、Hacienda 路径、tile conservation | PASS / PARTIAL |
| Mayor | `_compute_mayor_receipts()`, `_apply_mayor()` | `test_mayor.py`, `test_p0_remediation.py` | privilege/supply/ship receipt、3 类 trigger fixture | PASS / PARTIAL |
| Builder | `_builder_actions()`, `building_cost()` | `tests/rules/test_builder.py` | quarry/builder/large-space、12th-space trigger | PASS / PARTIAL |
| Craftsman | `_produce_player()`, factory path | rollout、optionality tests | independent production/factory fixture、goods conservation | PASS / PARTIAL |
| Trader | `_trader_actions()`, market/Office modifiers | optionality tests、rollout | Small/Large Market、Office duplicate-type fixture | PASS / PARTIAL |
| Captain | `_physical_ship_options()`, `_apply_ship()` | `tests/golden/test_captain.py`, P0 remediation tests | 10 adversarial cases，mask/API tied ships | PASS |
| Prospector | `_choose_role()`, role phase finish | rollout | no dedicated complete golden; random role coverage | PARTIAL |
| 12 small violet | `BUILDING_CATALOG` + scattered engine branches | catalog/optionality/rollout | limited violet smoke matrix; no 12×ability matrix | PARTIAL |
| 5 large violet | `large_building_bonus()` | 2 scoring tests | generic 5-kind smoke; not 5 precise scenarios | PARTIAL |
| End game | `_trigger_end_condition()`, `_finish_role_phase()` | rollout, partial tests | Mayor/Builder/Captain flags trigger without immediate interruption | PARTIAL |
| Tie-break | `rank_players()` | no exact tie regression | equal score + equal resources returns seat order | FAIL |
| Hidden information | `visibility.py`, public replay | visibility/server tests | 4 viewers, public/debug replay, RL no deck/VP exact | PASS API / UNVERIFIED frontend |
| Replay | `Replay`, `state_hash()`, validators | replay tests | explicit-Governor same/cross-process pass; default-Governor replay fails | FAIL |
| RL action mask | `ActionCodec`, core legal actions | RL interface tests | 14,246 true mask entries decoded/accepted; false sample rejected | PARTIAL |
| RL observation | `rl/observation.py`, visibility | RL interface tests | hidden fields absent; absolute seat order and missing metadata found | FAIL |
| Web E2E | React/Vite + FastAPI | no frontend tests | backend API pass, Vite `/api` 404, browser unavailable | FAIL / UNVERIFIED |

---

## 静态规则数据核对

### Setup

独立 probe 对 `governor=0,1,2,3` 均检查通过：

| 项目 | 实际值 | 结果 |
|---|---:|---|
| players | 4 | PASS |
| initial doubloons | 3 each | PASS |
| relative plantations | Indigo, Indigo, Corn, Corn | PASS |
| VP supply | 100 | PASS |
| colonist supply | 75 | PASS |
| colonist ship | 4 | PASS |
| cargo ships | 5 / 6 / 7 | PASS |
| face-up plantations | 5 | PASS |
| quarry supply | 8 | PASS |
| role cards | 7，含一个 Prospector | PASS |

### Buildings

`BUILDING_CATALOG` 独立输出：`49 tiles / 20 production / 24 small violet / 5 large violet`。

生产建筑字段核对：

| Building | Cost | VP | Quantity | Colonist slots | Production capacity |
|---|---:|---:|---:|---:|---:|
| Small Indigo Plant | 1 | 1 | 4 | 1 | 1 |
| Large Indigo Plant | 3 | 2 | 3 | 3 | 3 |
| Small Sugar Mill | 2 | 1 | 4 | 1 | 1 |
| Large Sugar Mill | 4 | 2 | 3 | 3 | 3 |
| Tobacco Storage | 5 | 3 | 3 | 3 | 3 |
| Coffee Roaster | 6 | 3 | 3 | 2 | 2 |

12 种小型紫色各 2 栋，5 种大型紫色各 1 栋，大型建筑 `city_spaces=2`、基础 VP=4、colonist slot=1，静态数量通过。局部 independent violet smoke 覆盖了 Small/Large Market、Office、Hacienda、Construction Hut、Hospice、Factory、University、Harbor、Wharf 和五种 large-building bonus 的存在性；但没有完成 Prompt 所要求的逐建筑精确 matrix。

当前 `BuildingSpec.quarry_discount_limit` 是由 VP 推导的属性，而不是显式的 board-column rule data。官方规则的 quarry discount 以建筑列为准；本次只核对了三 quarry 官方示例对应的局部成本，没有把完整 board-column 映射作为 PASS。

### Goods / prices / supplies

`GOODS_CATALOG`：Corn `price=0/supply=10`，Indigo `1/11`，Sugar `2/11`，Tobacco `3/9`，Coffee `4/9`；总 goods supply=50。随机 conservation probe 覆盖 supply、玩家、cargo ship 和 Trading House 的守恒，逐项 price 的独立 golden 仍不足。

---

## Captain 专项

`validation/acceptance_audit.py` 的 Captain adversarial probe：**10/10 PASS**。

| # | 专项 | 结果 | 证据摘要 |
|---:|---|---|---|
| 1 | 有货时不能 Pass | PASS | 1 Indigo 时无 `PassOptionalAction` |
| 2 | 少量货物的空船并列最大装载 | PASS | 3 Indigo 暴露 ship `{0,1,2}` |
| 3 | 6 goods 的最大实际装载 | PASS | 暴露 ship `{1,2}` |
| 4 | 已有同货种 physical ship | PASS | 只返回已有合法 ship |
| 5 | 不同 physical ship 不重复货种 | PASS | engine/action set 均拒绝重复船 |
| 6 | physical ships blocked 时 Wharf | PASS | Wharf action 仍可用 |
| 7 | Harbor 每次 shipment action | PASS | 1 barrel + Harbor 得 2 VP |
| 8 | Wharf 每 phase 一次 | PASS | 第二个 Wharf 不在 legal actions |
| 9 | 满载实体船 phase 结束清空 | PASS | full ship 回到 empty |
| 10 | 未满实体船保留 | PASS | partial ship 保留 |

Captain 规则实现和此前 P0 修复在本轮没有发现新的结果错误；其 RL action domain 仍受 P1-003 的 storage macro 编码问题影响。

---

## Mayor 专项

- 真实 `ChooseRole(Role.MAYOR)` 入口：colonist supply 从 75 变 74，ship=0，receipt 为 `{0:2, 1:1, 2:1, 3:1}`，PASS。
- Mayor allocation validator 可拒绝有空 circle 时把 colonist 留在 San Juan；默认 allocation 可驱动随机 rollout，PASS。
- 受控 trigger fixture 在 supply=0 时设置 `colonist_ship_refill_shortage`，且在当前角色动作后没有立即把 `game_over` 置真，符合“本轮结束结算”时点，PASS。
- 仍未完成多玩家 relocation 顺序效应、完整 end-condition replay 和所有组合交互的独立 golden，PARTIAL。

---

## End game / scoring 专项

受控 fixture 结果：

```text
MAYOR_TRIGGER True False
BUILDER_TRIGGER True False
CAPTAIN_TRIGGER True False
```

这证明三个 end flag 可被触发且不会在当前 transition 中错误地中断剩余 round；但尚未生成 Prompt 要求的三个完整终局 replay。

large-building 代码与局部 probe：

- Guild Hall：按 small/large production building 计额外分；局部 occupied/unoccupied probe 通过。
- Residence：按 island spaces 分档；局部 probe 通过。
- Fortress：按 player-board colonists 每三名计分；局部 probe 通过。
- Customs House：按已获得的 VP chips/overflow 计分，未把建筑 printed VP 混入；独立全场景未完成。
- City Hall：按所有 violet buildings（含 City Hall 自身）计分；局部 probe 通过。
- 基础 building VP 对 unoccupied building 计入，已有 `test_unoccupied_large_building_scores_base_vp_only` 通过。
- Exact tie 的 ranking 仍 FAIL，见 P0-001。

---

## Hidden-information 审计

### Human API

- 四个 normal viewers 的 snapshot 均不含 `plantation_deck`、seed 或 RNG state。
- viewer 自己的 `secret_vp` 可见，对手精确 VP 为 `None` 并带 `secret_vp_hidden=true`。
- normal replay 不含 seed；显式 `debug=true` replay 保留 seed。
- API endpoint/invalid action smoke：create=200、unknown game=404、malformed action=400、debug label=`DEBUG / OMNISCIENT`、stale action=400。

### Frontend payload

- 无浏览器实例可用，未能读取真实 Network/WebSocket payload。
- API 级 snapshot/replay redaction 通过；不能把它等同于浏览器 E2E 通过。

### RL observation

- `observe()` 的 rules-visible view 不含 hidden deck，也不返回对手 exact secret VP；这部分 PASS。
- canonical seat rotation 和固定 schema contract FAIL/PARTIAL，见 P1-001/P1-002。

### Bot interface

- RandomBot/HeuristicBot 的 `act()` 接收 observation、DecisionRequest 和 legal mask；未发现产品 bot 读取 omniscient GameState 的路径。
- 随机/启发式 bot 的基线强度不代表规则正确性；HeuristicBot 结果见 P2-003。

结论：`NO LEAK FOUND`（已验证的 API/core surfaces）；`FRONTEND PAYLOAD UNVERIFIED`（浏览器不可用）。

---

## RL 接口审计

### Action space

- fixed size: `128`
- action schema version: codec `2`
- observation schema version: `1`
- stable across process: 简单 action domain PASS；两次独立 Python process 的 id→semantic repr 完全一致。
- mapped ids: `73` 个已定义/可解码 id。
- semantic mapping: typed core actions 存在；Mayor/Storage macro domain 不能表达完整合法策略空间，P1-003。

### Legal mask

- `validation/acceptance_audit.py` 在 12 个 seed 完整 rollout 中检查了 `14,246` 个 true mask entries，均 decode 并被 engine 接受。
- false mask representative actions 被 engine 拒绝。
- 该结果只证明 mask 与当前 `legal_actions()` 列表一致；因 Mayor/Storage 的 legal list 本身不完整，不能作为完整 action-space PASS。

### Observation

- rules-visible hidden fields：PASS。
- schema version：observation dict 中有 `1`，但 reset/step info 没有同时提供 action/observation metadata。
- fixed shape/dtype：未实现/未文档化。
- player order：绝对 seat `[0,1,2,3]`，未按 viewer canonicalize。

### Canonical seat rotation

FAIL：`observe(state, 2)` 的第一玩家仍为 absolute seat 0，而不是当前 agent 的 canonical first seat。

### Rewards

- reward 函数在 `src/puerto_rico/rl/rewards.py`，core 没有 reward shaping，PASS。
- `winner_only`、`terminal_rank`、`terminal_score_margin` 可独立调用。
- 由于 core ranking 在 exact tie 使用 seat 作为第三键，`terminal_rank` 在完全平局时会继承错误的 ranking 语义。

---

## Determinism / Replay

- same-process: `python scripts/play_random_games.py --games 10000 --seed 0`，2,679,744 decisions，全部 terminal/replay checks PASS。
- cross-process: `python scripts/validate_cross_process_replay.py --games 20 --seed 0`，5,156 decisions，SHA-256 digest 两个独立 child process 全部一致；该脚本显式使用 `governor=0`。
- digest method: canonical JSON + SHA-256；`state_hash()` 已包含 RNG checkpoint，单独 RNG mutation probe PASS。
- tamper tests: 删除 action、替换 action、修改 seed、schema version=999 均被 validator 拒绝。
- default random Governor: FAIL。`governor=None` 与 replay validator 以 `initial_governor` 重建的状态 digest 不同，见 P0-002。
- public replay: seed/deck/RNG redaction PASS；internal/debug replay保留 seed 用于受控调试。

---

## Random rollout / Fuzz

- games: 标准命令 1,000；扩展 10,000
- seeds: 0–999 / 0–9999，均使用显式 `governor=0`
- completed: 1,000 和 10,000 均完成
- crashes: 0
- deadlocks: 0
- invariant failures: 0；独立 conservation probe 另检查 100 seeds、26,229 decisions
- action-mask mismatches: 0（当前 legal list 范围内）
- mean decisions/game: 1000 局 `269.51`；10000 局 `267.97`
- min/max decisions/game: 1000 局 `185 / 435`
- 资源/建筑/goods/plantation/colonist/cargo 不变量：通过已执行 probe；完整 total VP accounting 仍需更细的终局场景。

---

## Bot 基线

### RandomBot

- 只从 `mask=True` id 中选择；固定 seed rollout 可复现。
- `python validation/bot_baseline.py 1000` 在 184 秒超时（exit code 124），未伪造 1000 局结果。

### HeuristicBot vs RandomBot

- 实际完成 100 局，轮换 HeuristicBot seat：first-place rate `1%`，average score `6.19`，rank distribution `{1:1, 2:2, 3:8, 4:89}`。
- 目前只把它视为弱基线/可运行性证据，不把它作为规则通过或模型强度证据。

---

## Web E2E

- Human + 3 Bots: API 编排路径存在并通过 server smoke；浏览器完整操作未验证。
- complete game: headless RandomBot PASS；browser UI NO EVIDENCE。
- all roles interacted: random headless games 覆盖状态机路径；未完成浏览器点击验证。
- secret VP: normal API PASS；frontend Network 未验证。
- replay: core/internal/public API redaction PASS；frontend export/load 未验证。
- restart seed: API create 支持 seed；浏览器操作未验证。
- debug spectator: API `debug=true` 返回 `DEBUG / OMNISCIENT`；浏览器按钮未验证。
- backend live smoke: `127.0.0.1:8000/api/games` POST=200。
- frontend live smoke: `127.0.0.1:5173/` 可启动，但 `POST /api/games`=404，因为 Vite 无 proxy。
- Browser skill result: runtime setup succeeded but `agent.browsers.list()` 返回 `[]`，因此未能进行点击、截图、Network 或 React state 检查。

---

## 性能

- CPU: AMD Ryzen 9 8945HX with Radeon Graphics
- Python: 3.14.2
- games/s: `112.53`
- decisions/s: `30328.83`
- mean decisions/game: `269.51`
- p50: `0.008702s`
- p95: `0.011513s`
- RSS: unavailable，因为 `psutil` 未安装
- RL path: benchmark 直接调用 core，不经过 HTTP/JSON；这是性能结构上的 PASS。

**单机 RL 原型适用性：** BORDERLINE

headless core 速度足够作为原型基线，但 observation/action contract、default replay 和最终规则排名仍不可信；当前不应开始正式 PPO/MAPPO self-play。

---

## 工程质量

- formatter: 项目未配置独立 formatter command；Ruff check 通过。
- lint: `ruff check src tests scripts validation` PASS。
- typecheck: `mypy src validation` PASS，29 source files。
- backend tests: `python -m pytest` PASS，69 passed。
- frontend tests: 未提供 script；`npm.cmd test -- --runInBand` FAIL（Missing script）。
- frontend build: `npm.cmd run build` PASS，Vite production bundle generated。
- compileall: `python -m compileall -q src scripts tests validation` PASS。
- architecture boundary: core import scan PASS；core 未 import FastAPI/Starlette/Pydantic/React/PyTorch/PettingZoo/Gymnasium/Ray/HTTP client。
- dependency management: `uv` 不可用，但本环境已有 pytest/Ruff/mypy/FastAPI/Node dependencies。
- TODO/stub scan: 未发现 core production 中的 `NotImplemented` 或吞异常；frontend 有明确 `market-placeholder`。

---

## 实际执行命令

以下为本轮实际运行的主要命令及结果：

```text
git status --short --branch                         -> PASS/read-only baseline
git branch --show-current                           -> fix/acceptance-p0
git remote -v                                      -> origin -> github.com/1106266806/puerto-rico-rl.git
git rev-parse HEAD                                 -> db2962e3f54e4f363117edbec5e87f81c522103f
git log -1 --oneline --decorate                    -> docs: archive P0 remediation report
python -m pytest                                   -> PASS, 69 passed
python validation/acceptance_audit.py              -> 16 PASS, 2 FINDING, 0 FAIL
ruff check src tests scripts validation             -> PASS
mypy src validation                                -> PASS, 29 source files
python -m compileall -q src scripts tests validation -> PASS
npm.cmd run build (cwd=web)                        -> PASS
npm.cmd test -- --runInBand (cwd=web)              -> FAIL, Missing script: test
python scripts/play_random_games.py --games 1000 --seed 0 -> PASS, 269513 decisions
python scripts/play_random_games.py --games 10000 --seed 0 -> PASS, 2679744 decisions
python scripts/validate_cross_process_replay.py --games 20 --seed 0 -> PASS, 5156 decisions
python scripts/benchmark_env.py --games 1000       -> PASS, metrics above; RSS unavailable
python validation/bot_baseline.py 1000             -> TIMEOUT after 184s, exit code 124
python validation/bot_baseline.py 100               -> PASS, stats above
independent setup/catalog/Captain/conservation probes -> PASS within acceptance_audit
independent tie/macro/default-Governor probes      -> FINDINGS above
live backend POST /api/games                       -> HTTP 200
live frontend POST /api/games                      -> HTTP 404
FastAPI invalid API smoke                          -> PASS: 404/400/debug label/stale action
Browser runtime discovery                          -> unavailable: browser list []
```

---

## 未能验证的项目

- Browser full-game E2E、截图、Network/WebSocket payload、React state 和 frontend replay export/load：环境没有可用 browser instance。
- 1,000 局 HeuristicBot 对战：命令超时；只保留 100 局实际结果。
- 5 个大型建筑 scoring scenarios、3 个完整 end-condition replay、3 个 tie scenarios：未达到 Prompt 要求的独立数量。
- 17 种紫色建筑逐项 ability/occupied/interaction matrix：未达到完整矩阵。
- RL observation 固定 shape/dtype 和 seat permutation golden：未实现/未验证。
- RSS：缺少 `psutil`，未伪造数值。
- `uv` 环境复现：当前机器未安装 uv。

未验证 ≠ PASS。

---

## 评分明细

| Category | Score | Max | Evidence |
|---|---:|---:|---|
| 规则正确性 | 18 | 30 | setup、随机整局、Captain/P0 修复通过；exact tie 和默认 replay 失败 |
| 规则覆盖完整度 | 8 | 15 | 49 构成及主要角色有证据；紫色建筑/终局独立矩阵不足 |
| 隐藏信息 / 公平性 | 8 | 10 | normal snapshot/public replay/RL hidden boundary 通过；frontend payload 未验证 |
| Determinism / Replay | 5 | 10 | explicit Governor 同/跨进程通过；默认随机 Governor replay 失败 |
| RL action / mask | 5 | 10 | 128 fixed domain 和当前 mask 一致；Mayor/Storage action collapse |
| RL observation | 3 | 10 | hidden fields过滤通过；canonical rotation、metadata、shape/dtype 缺失 |
| 架构隔离 | 5 | 5 | core dependency boundary 与 headless path 通过 |
| Web 可玩性 | 1 | 5 | backend/build 通过；Vite `/api` 404，无 browser E2E |
| 测试 / fuzz | 2 | 3 | 69 tests、10,000 rollout、独立 probe 通过；frontend/bot coverage不足 |
| 工程质量 / 文档 | 1 | 2 | Python checks/docs存在；frontend test/完整规则映射不足 |
| **Total** | **56** | **100** | 有 P0，故最终 verdict 必须 FAIL |

---

## 是否允许进入下一阶段

### 开始 PPO / MAPPO 原型

**NO**

理由：P0 终局 ranking/replay 缺陷未解决；RL observation canonicalization、schema metadata 和组合动作策略空间也未达到可绑定 checkpoint 的契约。

### 开始 self-play

**NO**

理由：随机 rollout 的可运行性不等于规则和 RL 接口可信；正式 self-play 前必须修复 P0/P1 并完成 independent golden matrix。

### 与真人朋友进行强度测试

**NO**

理由：headless core 可跑，但按 README 启动的开发态 Web 前后端不连通，且 exact tie ranking 仍可能给出错误胜者。

---

## 修复优先级

1. 修复 exact tie：score 与 `doubloons + goods` 仍相同时提供明确并列表示，移除 seat 第三 tie-break，并增加 terminal/ranking/reward regression tests。
2. 修复 replay 初始随机性：记录随机 Governor 选择是否消耗 RNG，或记录完整可复现 RNG checkpoint/initial configuration；用 `governor=None` API path 做跨进程 replay test。
3. 设计完整 Mayor allocation / Captain storage RL action contract：稳定编码完整宏动作或实现有上界 micro-decisions，保证 policy 可选择每个合法策略。
4. 实现 canonical seat rotation、固定 observation schema/shape/dtype，并把 action/observation versions 放进 reset/step/env metadata。
5. 增加紫色建筑逐项 golden/interaction matrix、3 个终局 replay、5 个 large-building scoring scenarios 和 3 个 tie scenarios。
6. 修复 Vite `/api` proxy 或提供已验证的同源部署；补齐浏览器 E2E、replay UI、event log 和桌游桌面资源区。

---

## 最终建议

> 当前仓库是否已经是一个可信的 Puerto Rico 4 人 RL 训练底座？

**NO。**

它已经是一个有较强 headless 可运行性、资源不变量和 Captain/P0 修复证据的开发分支，但仍存在会改变终局结果的并列排名错误、默认配置 replay 失败，以及 RL/Web 层的契约和集成缺口。修复并独立验证这些问题后，才适合进入 PPO/MAPPO、self-play 和真人强度测试。
