# Puerto Rico — Acceptance Round 2 Remediation Prompt

> 用途：基于第二轮独立验收报告，对当前 Puerto Rico 4 人 Basic Game 项目进行第二轮集中修复。
>
> 本轮目标：一次性修复 Acceptance Round 2 中的 **全部 2 个 P0 + 5 个 P1**。
>
> 本轮不是最终验收。修复完成后，必须换一个全新的 Codex 会话重新执行完整 `ACCEPTANCE_VALIDATION_PROMPT.md`，形成 Acceptance Round 3。

---

## 1. 任务背景

第二轮独立验收结论：

```text
FINAL VERDICT: FAIL
RL READINESS: NOT READY
Score: 56 / 100
```

Round 1 的 4 个 P0 已确认修复，但 Round 2 新发现：

```text
P0-001 Exact tie 被 absolute seat 私自打破
P0-002 默认随机 Governor 的 replay 不可重放

P1-001 RL canonical seat rotation 未实现
P1-002 RL schema metadata / 固定 observation contract 不完整
P1-003 Mayor allocation / Captain storage 的 RL 策略空间不完整
P1-004 Vite dev server 未连接 authoritative API
P1-005 关键规则独立 golden / matrix 证据不足
```

本轮必须先读取仓库中最新的 Acceptance Round 2 报告。

如果根目录找不到 `VALIDATION_REPORT.md`，按照 `AGENTS.md` 的归档规范，到 `reports/` 中寻找最新的 Round 2 Acceptance report，并在修复报告中记录实际读取路径。

规则依据：

```text
Rio Grande Games
Puerto Rico Basic Game Rules
https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf
```

规则相关修改必须重新核对官方规则，不能只根据现有测试修补。

---

## 2. 开始前

先读取：

```text
AGENTS.md
README.md
最新 Acceptance Round 2 Report
最新 P0 Remediation Report
最新 Optionality Audit Report

docs/product-spec.md
docs/rules-reference.md
docs/architecture.md
docs/action-model.md
docs/rl-interface.md
docs/test-matrix.md
docs/decisions.md
```

然后执行：

```bash
git status
git branch --show-current
git rev-parse HEAD
git log -3 --oneline --decorate
```

记录：

- branch；
- commit；
- dirty tree；
- 用户已有但不属于本轮的未提交修改。

不要覆盖或回滚用户已有修改。

修改代码前先输出：

```markdown
# Round 2 Remediation Plan

## P0-001 Exact Tie
- 当前行为
- 正确语义
- 根因
- 修改位置
- 测试计划

## P0-002 Random Governor Replay
...

## P1-001 Canonical Seat Rotation
...

## P1-002 Observation Contract
...

## P1-003 Mayor / Storage RL Strategy Space
...

## P1-004 Web API Integration
...

## P1-005 Independent Rule Evidence
...
```

---

# 3. P0-001：Exact Tie 必须保留真正并列

当前错误：

```text
final VP 相同
+
doubloons + goods 相同
```

后仍使用 seat 作为第三排序键。

这是错误规则。

正确语义：

1. 比较 final VP；
2. VP 相同时比较 `doubloons + goods`；
3. 两者仍相同则保留并列；
4. 不得使用 seat / Governor / turn order / random 等自创 tie-break。

不要只删一个排序键，而要让数据模型真正能表达 tie。

允许的表示例如：

```python
rank_by_player = {
    0: 1,
    1: 1,
    2: 3,
    3: 4,
}
```

或：

```python
ranking_groups = [
    [0, 1],
    [2],
    [3],
]
```

同步检查：

```text
core/scoring
GameEnded event
terminal GameState
Replay serialization
API result
Web final result
PuertoRicoEnv.ranking
winner_only reward
terminal_rank reward
terminal_score_margin reward
evaluation/tournament helpers
```

### Reward

如果两名玩家并列第一：

- `winner_only` 不得偷偷只奖励 seat 更小者；
- `terminal_rank` 必须给并列者相同 rank 语义；
- tie reward 规则必须文档化并测试。

### 至少新增测试

```text
test_exact_tie_preserves_joint_rank
test_score_tie_broken_by_doubloons_plus_goods
test_exact_tie_not_broken_by_seat
test_game_ended_event_preserves_tie
test_env_ranking_preserves_tie
test_winner_only_reward_handles_joint_winners
test_terminal_rank_reward_handles_tie
```

至少构造 3 类 scenario：

```text
A. VP 不同
B. VP 相同但 money + goods 不同
C. VP 与 money + goods 都相同
```

---

# 4. P0-002：默认随机 Governor Replay 必须完全可重放

当前问题：

```text
new_game(seed=S, governor=None)
```

会先通过 RNG 随机 Governor，因此消耗 RNG。

但 replay 只保存 resolved Governor，重放时如果改成：

```text
new_game(seed=S, governor=resolved_governor)
```

就少消耗一次 RNG，导致：

```text
hidden plantation deck
face-up market
future RNG
```

错位。

Replay / initial config 至少要能区分：

```text
requested_governor = None
resolved_governor = 3
```

与：

```text
requested_governor = 3
resolved_governor = 3
```

推荐两类修复方案之一：

### 方案 A

Replay 保存原始创建配置：

```text
seed
requested_governor
resolved_governor
```

重放时严格复现：

```python
new_game(seed=S, governor=None)
```

### 方案 B

Replay 保存初始化后稳定 RNG checkpoint，并明确恢复点。

无论选哪种：

```text
random Governor
explicit Governor
```

都必须支持 same-process 和 cross-process deterministic replay。

同步检查：

```text
core replay
scripts/validate_replays.py
scripts/validate_cross_process_replay.py
server replay export
replay import
tamper tests
```

至少新增：

```text
test_random_governor_replay_same_process
test_random_governor_replay_cross_process
test_random_governor_replay_preserves_initial_market
test_explicit_governor_replay_still_works
test_requested_and_resolved_governor_are_distinguishable
test_replay_tamper_random_governor_is_detected
```

跨进程测试必须真实包含：

```text
governor=None
```

不能继续全部写死 `governor=0`。

---

# 5. P1-001：实现 RL Canonical Seat Rotation

当前文档声明当前 agent 应 canonicalize 到 seat 0，但实际 observation 仍按 absolute `[0,1,2,3]` 输出。

推荐规则：

对 viewer/agent 的 absolute seat `k`：

```text
[k, k+1, k+2, k+3] mod 4
```

即：

```text
canonical seat 0 = self
canonical seat 1 = clockwise next
canonical seat 2 = opposite
canonical seat 3 = clockwise previous
```

如果项目已有其他明确相对顺序也可，但必须：

- 稳定；
- 四个 seat 一致；
- 文档化；
- 有 golden tests。

为了 replay/debug/UI，可保留：

```text
absolute_seat
relative_seat
```

但 policy observation 的位置顺序必须 canonical。

不仅旋转 `players[]`，还检查所有 seat-relative 字段：

```text
Governor
current actor
role owner
turn order
player references
public-history player ids
```

至少新增：

```text
test_observation_self_is_canonical_seat_zero
test_observation_seat_rotation_for_all_four_viewers
test_canonical_observation_preserves_absolute_seat_metadata
test_governor_feature_rotates_consistently
test_current_actor_rotates_consistently
test_seat_permutation_equivalence
```

其中 `seat_permutation_equivalence` 要证明：

> 仅 absolute seat 编号整体旋转，但相对局面相同时，canonical policy observation 等价。

---

# 6. P1-002：建立正式 Observation Contract

当前 observation 更像 API/debug nested dict，仍含可变长 lists，不能稳定绑定 checkpoint。

本轮必须定义真正的：

```text
ObservationSpec
```

正式训练接口至少具备：

```text
固定 shape
固定 dtype
固定字段顺序
固定字段语义
固定 observation_schema_version
```

可以保留结构化调试 observation，同时增加：

```text
StructuredObservation
        ↓
ObservationEncoder
        ↓
PolicyObservation
```

`PolicyObservation` 可是：

```text
dict[str, ndarray]
```

不强制 flatten，只要每个字段 shape/dtype 固定。

至少明确：

```text
players: fixed shape
ships: fixed shape
roles: fixed shape
buildings: fixed representation
plantations/island: fixed representation
global_features: fixed shape
action_mask: fixed shape
```

正式 policy observation 不允许：

```text
variable-length list
Python object
dynamic dict keys
unbounded events
hidden plantation deck
future RNG
opponent exact secret VP
```

### Env metadata

`reset()` 的 info 至少包含：

```python
{
    "replay_id": ...,
    "action_schema_version": ...,
    "observation_schema_version": ...,
    "ruleset_version": ...,
}
```

`step()` info 也应保留这些版本信息。

env 本身最好也暴露：

```text
env.action_schema_version
env.observation_schema_version
env.ruleset_version
```

如果本轮 observation contract 与 v1 不兼容：

```text
observation_schema_version += 1
```

至少新增：

```text
test_policy_observation_has_fixed_shape
test_policy_observation_has_fixed_dtype
test_policy_observation_schema_version
test_reset_info_contains_schema_versions
test_step_info_contains_schema_versions
test_policy_observation_no_hidden_information
test_policy_observation_shape_stable_across_random_games
```

---

# 7. P1-003：Mayor Allocation / Captain Storage RL 策略空间必须完整

这是本轮最关键的 RL P1。

当前问题是：

```text
Core 能接受多个真实合法方案
```

但：

```text
legal_actions / ActionCodec / mask
```

只暴露一个默认方案，或者把不同方案都压到同一个 id。

禁止：

```text
different semantic result
→ same undecidable action id
```

例如：

```text
SubmitColonistAllocation(plan A) -> 121
SubmitColonistAllocation(plan B) -> 121
```

然后 decode 永远返回默认 plan，这是不合格的。

Captain storage 同理。

---

## 推荐：bounded micro-decision adapter

不要把所有完整组合硬塞进超大 action table。

Core 保持自然语义：

```text
SubmitColonistAllocation(full_plan)
SubmitStoragePlan(full_plan)
```

RL adapter 负责有限、有界 micro-decisions。

### Mayor

设计可类似：

```text
MAYOR_ALLOCATION_START
→ select/place/move
→ ...
→ CONFIRM
```

也可以做更 canonical 的 sequential placement。

要求：

- 所有 Core 合法最终 allocation 都能表达；
- 非法方案不可最终提交；
- 有严格 step upper bound；
- 禁止无限来回移动；
- 尽量消除等价顺序；
- micro-state 只存在 RL adapter；
- 最终仍由 Core validator 校验完整 plan。

### Captain storage

类似：

```text
STORAGE_START
→ choose kept goods / warehouse assignment
→ ...
→ CONFIRM
```

要求：

- 所有合法 storage plan 可表达；
- 仓库规则完整；
- micro steps 有上界；
- 无无限循环；
- 最终由 Core 校验 `SubmitStoragePlan`。

---

## Action schema

如果新增 micro actions：

必须 bump action schema，例如：

```text
action_schema_version = 3
```

不要偷偷改变旧 action id 含义。

旧的 `120 / 121` 如何处理必须明确：

```text
deprecated
kept for compatibility
or redefined only under new schema
```

不能 silent reinterpret。

---

## 策略空间验证要区分 Soundness / Completeness

### Soundness

```text
mask=True
→ decode 后 action 合法可执行
```

### Completeness

```text
Core 允许的每种真实策略结果
→ RL 都有办法表达
```

不能再只证明第一项。

至少新增：

```text
test_rl_can_represent_multiple_legal_mayor_allocations
test_rl_mayor_micro_decision_has_finite_upper_bound
test_rl_mayor_micro_decision_cannot_loop_forever
test_rl_mayor_confirm_reconstructs_valid_core_action
test_rl_mayor_strategy_space_matches_core

test_rl_can_represent_multiple_legal_storage_plans
test_rl_storage_micro_decision_has_finite_upper_bound
test_rl_storage_confirm_reconstructs_valid_core_action
test_rl_storage_strategy_space_matches_core
```

必须复现 Acceptance Round 2 中：

```text
MAYOR_LEGAL_COUNT = 1
但 alternative allocation 被 Core 接受
```

的局面。

修复后 RL 必须真的可以选择 alternative。

---

# 8. P1-004：Vite 必须连接 authoritative API

当前 README 的典型开发启动方式：

```text
backend :8000
frontend :5173
```

React 使用：

```text
/api/...
```

但 Vite 无 proxy：

```text
POST http://127.0.0.1:5173/api/games
→ 404
```

优先在：

```text
web/vite.config.ts
```

配置 dev proxy，例如：

```ts
server: {
  proxy: {
    "/api": {
      target: "http://127.0.0.1:8000",
      changeOrigin: true,
    },
  },
}
```

如果采用其他同源方案也可，但必须可复现。

至少验证：

```text
GET frontend = 200
POST 5173/api/games = 200
GET  5173/api/games/{id} = 200
POST action through 5173 = success
```

即使没有浏览器，也能 HTTP smoke。

---

## 增加前端最小 test infrastructure

Round 2 报告指出 frontend 没有 test script。

本轮至少增加：

```text
Vitest
React Testing Library
```

或等价轻量方案。

至少覆盖：

```text
App renders
legal action list renders
Pass renders when server returns it
API path uses /api
```

不要求没有浏览器时强做 Playwright E2E。

---

# 9. P1-005：补足规则独立证据矩阵

这不是已证明的单一 bug，而是验收证据不足。

本轮补齐以下矩阵。

---

## 12 种 Small Violet

```text
Small Market
Hacienda
Construction Hut
Small Warehouse
Hospice
Office
Large Market
Large Warehouse
Factory
University
Harbor
Wharf
```

## 5 种 Large Violet

```text
Guild Hall
Residence
Fortress
Customs House
City Hall
```

每栋至少验证：

```text
ability
occupied requirement
unoccupied behavior
phase timing
key boundary / interaction
```

被动 modifier 不要制造假的 decision。

---

## Large Building Scoring

至少 5 个精确 golden scenario：

```text
Guild Hall
Residence
Fortress
Customs House
City Hall
```

每个明确：

```text
input board
printed VP
bonus VP
occupied/unoccupied
expected total
```

---

## End-condition Golden Replay

至少 3 个完整 replay：

```text
Mayor colonist shortage
Builder 12th city space
Captain VP supply exhaustion
```

每个验证：

```text
trigger 时点
本轮是否继续
round end game_over
final score
ranking
replay determinism
```

---

## Tie Scenarios

至少：

```text
score unequal
score equal but resources differ
exact tie
```

可与 P0-001 tests 共用。

---

## rules-reference 映射

更新：

```text
docs/rules-reference.md
```

建立：

```text
Rule / Building
Official source page / section
Implementation
Test
```

映射。

不要复制规则书大段原文。

---

# 10. Quarry Discount 静态规则专项核对

Round 2 指出：

```text
BuildingSpec.quarry_discount_limit
```

可能由 VP 推导，但官方折扣上限是建筑所在 board column 的规则。

本轮必须独立核对：

```text
每栋建筑所属列
每栋建筑最大 quarry discount
```

不得通过：

```text
VP
cost
building type
```

间接猜列。

如果当前结果数值碰巧正确但数据模型脆弱，优先在 catalog 显式存：

```text
building_column
quarry_discount_limit
```

并增加 catalog tests。

---

# 11. Hidden Information 回归

本轮会修改：

```text
replay
observation
schema
```

因此重新检查 normal/public surfaces 不泄漏：

```text
seed
RNG state
hidden plantation deck
future draw order
opponent exact secret VP
```

覆盖：

```text
Game snapshot
Public replay
Events
RL structured observation
RL policy observation
Web API
```

Internal/debug replay 可保留 deterministic metadata，但必须明确隔离。

---

# 12. Schema 版本纪律

本轮很可能涉及：

```text
action_schema_version
observation_schema_version
replay schema
```

要求：

- breaking semantic change 必须 bump；
- docs 更新；
- env metadata 更新；
- replay metadata 更新；
- tests 检查；
- 不 silent reinterpret 旧 checkpoint / replay。

如果尚未存在训练 checkpoint，可明确写：

```text
No trained checkpoint migration required
```

但不能因此跳过版本管理。

---

# 13. 回归验证

至少执行：

```bash
python -m pytest
ruff check src tests scripts validation
mypy src validation
python -m compileall -q src tests scripts validation
```

Web：

```bash
cd web
npm run build
npm test
```

如果实际 script 名称不同，执行真实配置并记录。

---

## Random rollout

至少：

```bash
python scripts/play_random_games.py --games 1000 --seed 0
```

合理情况下再跑：

```bash
python scripts/play_random_games.py --games 10000 --seed 0
```

---

## Replay

必须覆盖：

```text
explicit Governor
random Governor
same-process
cross-process
tamper
```

---

## RL validation

必须覆盖：

```text
canonical seat
seat permutation equivalence
fixed shape/dtype
schema metadata
Mayor completeness
Storage completeness
mask soundness
strategy-space completeness
finite micro-step bound
```

---

## Web integration

必须真实验证：

```text
5173 -> /api -> 8000
```

不能只跑 `npm build`。

---

# 14. 性能回归

运行：

```bash
python scripts/benchmark_env.py --games 1000
```

报告：

```text
core games/s
core decisions/s
mean core decisions/game
p50
p95
RSS if available
```

如果新增 micro-decisions，最好额外报告：

```text
RL env steps/s
average RL micro-steps/game
```

不要把：

```text
Core decisions
RL micro-decisions
```

混成同一个指标。

性能下降时分析原因。

禁止为了 micro-decisions 引入：

```text
HTTP in RL step
JSON roundtrip per RL step
full GameState deepcopy per micro-step
```

---

# 15. HeuristicBot 不作为本轮 blocker

Round 2 中 HeuristicBot 很弱，属于 P2。

本轮只要求：

- API 不被破坏；
- 可正常行动；
- 不作弊；
- 不读取 hidden state；
- 新 schema 下仍可运行。

不要把大量时间投入 HeuristicBot 强度优化。

---

# 16. Browser E2E

如果当前仍无可用浏览器：

```text
Browser E2E = NOT VERIFIED
```

可以接受。

但本轮最低要求：

```text
Vite proxy PASS
frontend tests PASS
frontend build PASS
frontend dev server -> backend HTTP PASS
```

不要伪造点击 E2E。

---

# 17. 生成修复报告

完成后先生成：

```text
ROUND2_REMEDIATION_REPORT.md
```

然后按照 `AGENTS.md` 归档规范移动到：

```text
reports/
```

文件名使用 `reports/` 当前最大序号 + 1，例如：

```text
reports/03_ROUND2_REMEDIATION_REPORT.md
```

实际编号以当前目录为准。

同时把本 Prompt 按 `AGENTS.md` 归档到：

```text
prompts/
```

并使用该目录当前最大序号 + 1。

不要覆盖或重编号历史文件。

---

# 18. 修复报告格式

```markdown
# Puerto Rico Acceptance Round 2 Remediation Report

## Verdict
**ROUND 2 REMEDIATION:** PASS / FAIL

注意：这不是最终 Acceptance Verdict。

## Baseline
- Source Acceptance report:
- Original score:
- Original P0:
- Original P1:
- Branch:
- Before commit:
- After commit:

## P0-001 Exact Tie
### Original issue
### Root cause
### Fix
### Tests
### Result

## P0-002 Random Governor Replay
...

## P1-001 Canonical Seat Rotation
...

## P1-002 Observation Contract
...

## P1-003 Mayor / Storage RL Strategy Space
...

## P1-004 Web API Integration
...

## P1-005 Independent Rules Matrix
...

## Quarry Discount Audit
...

## Schema Versions

| Schema | Before | After | Breaking? |
|---|---:|---:|---|
| Action | | | |
| Observation | | | |
| Replay | | | |

## RL Strategy-Space Validation
- Mayor:
- Storage:
- Mask soundness:
- Strategy completeness:
- Finite micro-step bound:

## Observation Contract
- canonical seat:
- shape:
- dtype:
- hidden information:
- metadata:
- permutation equivalence:

## Replay
- explicit Governor:
- random Governor:
- same process:
- cross process:
- tamper:

## Rule Coverage Matrix
- 12 small violet:
- 5 large violet:
- 5 large scoring scenarios:
- 3 end-condition replays:
- 3 tie scenarios:

## Web
- Vite proxy:
- frontend tests:
- build:
- frontend -> backend HTTP:
- browser E2E:

## Regression
- pytest:
- ruff:
- mypy:
- compileall:
- random rollout:
- benchmark:

## Remaining P2/P3
...

## Recommendation

Are all Round 2 P0 findings fixed?
**YES / NO**

Are all Round 2 P1 findings fixed?
**YES / NO**

Should a NEW independent Codex session run Acceptance Round 3?
**YES / NO**
```

---

# 19. 完成标准

本轮只有以下全部满足才算 PASS。

## P0

- [ ] exact tie 不使用 seat 作为 tie-break；
- [ ] final ranking 可显式表达并列；
- [ ] GameEnded / env / rewards 正确处理 joint tie；
- [ ] random Governor replay same-process PASS；
- [ ] random Governor replay cross-process PASS；
- [ ] explicit Governor replay 无回归。

## RL P1

- [ ] 当前 agent 在 policy observation 中 canonicalized 为 seat 0；
- [ ] 四个 seat rotation golden PASS；
- [ ] seat permutation equivalence PASS；
- [ ] policy observation 固定 shape；
- [ ] policy observation 固定 dtype；
- [ ] schema metadata 出现在 reset/step；
- [ ] Mayor 多个合法 allocation 均可由 RL 表达；
- [ ] Captain storage 多个合法 plan 均可由 RL 表达；
- [ ] micro-decision 有严格有限上界；
- [ ] 不存在无限循环；
- [ ] mask soundness PASS；
- [ ] strategy-space completeness PASS；
- [ ] action/observation schema 按需要升级。

## Web P1

- [ ] Vite `/api` proxy 或等价方案可用；
- [ ] 通过 frontend dev server 请求 `/api/games` 成功；
- [ ] frontend test script 存在并 PASS；
- [ ] Vite build PASS。

## Evidence P1

- [ ] 12 small violet 有逐项独立测试映射；
- [ ] 5 large violet 有逐项独立测试映射；
- [ ] 5 large-building scoring scenarios PASS；
- [ ] 3 end-condition golden replays PASS；
- [ ] 3 tie scenarios PASS；
- [ ] quarry discount column rule 独立核对；
- [ ] `docs/rules-reference.md` 更新。

## General

- [ ] full pytest PASS；
- [ ] Ruff PASS；
- [ ] mypy PASS；
- [ ] compileall PASS；
- [ ] ≥1000 random games PASS；
- [ ] replay tamper tests PASS；
- [ ] benchmark 可运行；
- [ ] hidden-information 无新泄漏；
- [ ] Prompt 已归档；
- [ ] Report 已归档。

---

# 20. 完成后不要做的事情

不要：

```text
merge main
tag release
start PPO
start MAPPO
start self-play
宣布 FINAL ACCEPTANCE PASS
```

本轮只负责 remediation。

修复完成后：

1. 保存并 commit 本轮修复；
2. Push 当前修复 branch；
3. 按 `AGENTS.md` 归档本 Prompt 和 Report；
4. 退出当前 Codex 会话；
5. 在同一个工作区、修复后的 branch 上开启一个**全新的 Codex 会话**；
6. 再次完整执行归档中的：

```text
ACCEPTANCE_VALIDATION_PROMPT.md
```

形成：

```text
Acceptance Round 3
```

Round 3 必须重新审计整个项目，不得只复查这 7 个 finding。

---

# 最终目标

本轮必须把项目推进到：

```text
正确的最终排名
+
可完全复现的随机初始化
+
完整 RL 策略空间
+
稳定、canonical、versioned 的 observation contract
+
可实际连接 authoritative backend 的 Web
+
足够完整的独立规则证据
```

只有这些同时成立，Puerto Rico 环境才有资格作为 PPO / MAPPO / self-play 的正式训练底座。

现在开始：先读取最新 Acceptance Round 2 报告，逐项复现其中 2 个 P0 和 5 个 P1，再实施最小、正确、可测试的修复。
