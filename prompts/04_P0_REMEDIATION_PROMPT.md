# Puerto Rico P0 Remediation Prompt

> 用途：在第一次独立验收 `VALIDATION_REPORT.md` 判定 `FAIL / NOT READY` 后，专门修复其中已经确认的 P0 问题。
>
> 本轮是 **Remediation（缺陷修复）**，不是重新开发，也不是最终验收。修复完成后必须由新的 Codex 会话重新执行完整 Acceptance Validation。

## 任务背景

当前项目已经完成：

- Puerto Rico 原版 Basic Game 标准 4 人规则引擎；
- Web UI；
- RandomBot / HeuristicBot；
- FastAPI API；
- deterministic seed / replay；
- RL action codec；
- action mask；
- observation；
- AEC-shaped RL env；
- vector wrapper；
- Optionality / Pass 策略空间专项审计。

此前 Optionality Audit 已经通过，但随后使用独立 Codex 会话执行完整：

```text
ACCEPTANCE_VALIDATION_PROMPT.md
```

得到：

```text
FINAL VERDICT: FAIL
RL READINESS: NOT READY
Score: 52 / 100
```

独立验收报告位于：

```text
VALIDATION_REPORT.md
```

验收发现 4 个 P0。

本任务必须以仓库中的 `VALIDATION_REPORT.md` 为首要缺陷清单，并重新对照官方规则进行确认。

官方主要规则依据：

```text
Rio Grande Games
Puerto Rico Basic Game Rules
https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf
```

不要仅依据本 Prompt 的概括修代码；必须阅读完整 `VALIDATION_REPORT.md` 中的证据、复现方式和实际实现位置。

---

## 开始前

先阅读：

```text
AGENTS.md
README.md
DEVELOPMENT_PROMPT.md
OPTIONALITY_AUDIT_REPORT.md
VALIDATION_REPORT.md

docs/product-spec.md
docs/rules-reference.md
docs/architecture.md
docs/action-model.md
docs/rl-interface.md
docs/test-matrix.md
docs/decisions.md
```

然后：

```bash
git status
git rev-parse HEAD
git log -1 --oneline
```

如果当前目录仍不是 Git repository：

- 不要因此停止任务；
- 在报告中明确写 `Git metadata unavailable`；
- 不要伪造 commit 信息。

修改产品代码前，先输出每个 P0 的：
- 当前行为
- 官方规则
- 可能根因
- 预计修改模块
- 需要新增测试

---

## 本轮硬约束

本轮只围绕：

1. 修复 `VALIDATION_REPORT.md` 中确认的 P0；
2. 修复由这些 P0 直接暴露出的相邻同类 bug；
3. 增加 regression tests；
4. 更新相关 docs；
5. 跑全量回归。

禁止：

- 推倒重写引擎；
- 趁机大规模重构无关模块；
- 为让测试通过而修改正确规则；
- 删除失败测试；
- 将官方规则改成项目现有行为；
- 降低 hidden-information 约束；
- 破坏 deterministic replay；
- 破坏 stable action schema；
- 修改 HeuristicBot 来掩盖 engine bug；
- 修改 UI 来掩盖 API / core bug。

原则：

```text
官方规则
   >
正确的 Game Core semantics
   >
RL / API / Web adapter
   >
现有测试
```

---

## P0-1：Mayor Privilege

重新核对官方规则，然后检查：

```text
Mayor phase initialization
Colonist ship distribution
Mayor privilege
Colonist supply
Mayor allocation
refill
end-game trigger
replay/events
```

目标语义：

- 选择 Mayor 的玩家获得额外 1 个 colonist；
- 该 privilege colonist 来自公共 colonist supply；
- 随后才进行 colonist ship 的正常轮流领取流程；
- 正常领取从 Mayor 开始按顺时针进行；
- privilege colonist 不能错误地从 colonist ship 中扣除。

必须检查：

- colonist conservation；
- supply 不足；
- Mayor 终局条件；
- refill ship；
- event sequence；
- replay；
- Web display；
- RL observation。

至少新增：

```text
test_mayor_privilege_comes_from_general_supply
test_mayor_privilege_does_not_reduce_colonist_ship
test_mayor_distribution_starts_with_mayor_after_privilege
test_mayor_colonist_conservation
```

再增加至少一个 supply 边界场景。

---

## P0-2：Settler 市场清理与补充

Settler phase 完成后：

1. 当前所有未被选择的 face-up plantation 进入 discard；
2. 然后重新抽取 `player_count + 1`；
3. 标准 4 人局重新展示 5 块。

玩家 `PASS` 不得导致旧的 face-up plantation 保留到下一 Settler phase。

必须检查：

```text
settler phase completion
pass behavior
face_up_market
discard
hidden deck
reshuffle
deck exhaustion
Hacienda interaction
replay
events
visibility
```

至少新增：

```text
test_settler_discards_all_unselected_face_up_tiles_at_phase_end
test_settler_pass_does_not_preserve_market_for_next_round
test_settler_refills_five_face_up_tiles_in_four_player_game
test_settler_market_cleanup_preserves_tile_conservation
test_settler_reshuffles_discard_when_draw_pile_is_insufficient
```

测试尽量使用 tile identity，而不仅检查数量。

---

## P0-3：Captain 空船最大装载平局规则

Captain 强制装船的核心是：

> 对于某种 goods，必须选择能够装入最多 barrels 的合法实体 cargo ship。

比较的是：

```text
实际可以装入的 barrels 数量
```

不是：

```text
ship.capacity
```

对于每艘合法候选 ship：

```python
loadable_amount = min(player_goods_count, ship_remaining_capacity)
```

在满足其他 Captain 规则后，所有 `loadable_amount == max_load` 的候选 ship 都必须保留。

必须覆盖：

### Case A

```text
Player has 2 Corn
Ships 5 / 6 / 7 are all empty
```

结果：

```text
Ship5 = legal
Ship6 = legal
Ship7 = legal
```

### Case B

```text
Player has 6 Sugar
Ship5 and Ship7 are empty
```

结果：

```text
Ship5 = illegal
Ship7 = legal
```

### Case C

```text
Player has 8 Sugar
Ships 5 / 6 / 7 are empty
```

结果：

```text
Ship7 = legal
```

再补至少一个：

```text
partially filled ship + empty ships
```

场景。

必须检查全链路：

```text
Game Core legal_actions
→ ActionCodec
→ RL action mask
→ API legal actions
→ Web clickable actions
```

至少新增：

```text
test_captain_allows_all_ships_tied_for_max_load
test_captain_does_not_equate_max_load_with_max_ship_capacity
test_captain_requires_unique_max_load_ship
test_captain_partial_ship_max_load_rule
test_captain_ship_choice_engine_mask_equivalence
```

---

## P0-4：普通 Replay 暴露 Seed / 隐藏随机信息

如果普通 replay API 暴露 game seed，而 seed 足以重建 hidden plantation deck / future RNG，则属于 hidden-information leak。

不要删除整个系统里的 seed。

必须区分：

```text
Internal / Debug Replay
Public / Player Replay
```

### Internal replay

可用于：

```text
tests
debug
RL training
reproduction
offline analysis
```

可以包含：

```text
seed
ruleset version
engine version
action schema version
semantic actions
full deterministic metadata
```

### Public replay

active game 中给普通玩家 / Web Client 的 replay 不得包含：

```text
seed
RNG internal state
hidden plantation deck order
future draws
opponent secret VP
debug state
```

可以包含：

```text
公开 semantic actions
公开 events
公开历史
ruleset/schema version
game identifier
```

游戏结束后是否允许公开 seed，可以选择：

- 永不公开；或
- 仅 `terminal == True` 后公开。

无论选哪种都必须文档化。

至少新增：

```text
test_active_public_replay_does_not_expose_seed
test_active_public_replay_does_not_expose_hidden_deck
test_active_public_snapshot_does_not_expose_rng_state
test_internal_replay_retains_seed_for_determinism
```

---

## Hidden-information 全链路审计

检查：

```text
GET game snapshot
GET replay
GET events
GET legal actions
WebSocket payload
React initial state
Bot observation
RL observation
debug endpoint
```

normal player 不得获得：

```text
seed
hidden deck order
RNG state
opponent secret VP
```

Debug / internal path 必须显式分开。

---

## 跨进程 Replay 验证

此前只做过同进程 replay，本次必须补做跨进程。

创建或扩展：

```text
scripts/validate_cross_process_replay.py
```

验证：

```text
Process A:
seed + action sequence
→ state digest A

Process B:
same seed + same actions
→ state digest B
```

要求：

```text
digest A == digest B
```

禁止使用 Python `hash(...)` 作为跨进程稳定 digest。

优先：

```text
canonical serialization
+
SHA-256 / BLAKE2
```

---

## Schema 兼容性

检查这次修复有没有改变：

```text
action id meaning
action space size
observation semantics
replay schema
```

如果 action id 语义发生变化：

```text
action_schema_version bump
```

如果 observation shape / field semantics 改变：

```text
observation_schema_version bump
```

不得 silent reinterpret 旧 checkpoint。

将结论写入：

```text
docs/decisions.md
P0_REMEDIATION_REPORT.md
```

---

## Action Mask ↔ Engine 等价

对大量 seeded state 比较：

```python
engine_action_ids = encode(legal_actions)
masked_action_ids = {i for i in range(action_space_n) if mask[i]}
```

要求：

```text
false positives = 0
false negatives = 0
```

重点检查 Captain tied ship choices。

---

## 全量回归

至少执行：

```bash
python -m compileall -q src tests
pytest -q
ruff check src tests scripts
mypy src
python scripts/play_random_games.py --games 1000 --seed 0
python scripts/benchmark_env.py --games 1000
```

Web：

```bash
cd web
npm run build
```

如果适合且性能允许，再跑 10000 局随机完整对局。

记录实际执行数量，不要伪造。

---

## 性能

记录：

```text
games/s
decisions/s
mean decisions/game
p50
p95
RSS if available
```

如果相较当前约：

```text
~116 games/s
~31k decisions/s
```

出现显著下降，必须解释。

正确性优先，但不要引入：

```text
HTTP in RL path
JSON round-trip per step
full deepcopy per step
```

---

## Web / API

即使没有浏览器，也必须：

```text
npm run build = PASS
```

并通过 API 自动化覆盖：

- Mayor；
- Settler；
- Captain tie；
- public replay filtering。

没有浏览器则写：

```text
Browser E2E = NOT VERIFIED
```

不要伪造 PASS。

---

## 文档更新

至少根据实际修改更新：

```text
docs/rules-reference.md
docs/action-model.md
docs/rl-interface.md
docs/test-matrix.md
docs/decisions.md
```

---

## 生成修复报告

最终在仓库根目录生成：

```text
P0_REMEDIATION_REPORT.md
```

至少包含：

```markdown
# Puerto Rico P0 Remediation Report

## Verdict
**P0 REMEDIATION:** PASS / FAIL

注意：这不是整个项目的最终 Acceptance Verdict。

## Baseline
- Source report: VALIDATION_REPORT.md
- Original verdict:
- Original score:
- Git before:
- Git after:

## P0-1 Mayor Privilege
### Original bug
### Official rule
### Root cause
### Fix
### Tests added
### Result

## P0-2 Settler Market Cleanup
...

## P0-3 Captain Maximum-load Tie
...

## P0-4 Public Replay Seed Leak
...

## Adjacent Issues Found
...

## Hidden-information Audit
...

## Action Mask Equivalence
- states:
- false positives:
- false negatives:
- Captain tie cases:

## Replay Determinism
### Same process
### Cross process
### Digest

## Regression Results
- pytest:
- ruff:
- mypy:
- compileall:
- web build:
- random rollout:
- replay:
- benchmark:

## Schema Compatibility
- action_schema_version:
- observation_schema_version:
- replay schema:

## Modified Files
...

## Remaining Risks
...

## Recommendation
Are the four original P0s fixed?
**YES / NO**

Should the project now be sent to a NEW independent Acceptance session?
**YES / NO**
```

---

## 完成标准

只有全部满足才算本轮 P0 remediation 完成：

- [ ] Mayor privilege 与官方规则一致；
- [ ] Mayor privilege 不错误消耗 colonist ship；
- [ ] Mayor colonist conservation 正确；
- [ ] Settler phase 清除所有未选 face-up plantation；
- [ ] 4 人局正确 refill 到 5；
- [ ] Settler PASS 不导致旧市场保留；
- [ ] deck/discard reshuffle 正确；
- [ ] Captain 使用最大实际可装载数，而不是最大 ship capacity；
- [ ] Captain 最大装载平局保留全部真实合法选择；
- [ ] Captain engine 与 RL mask 一致；
- [ ] active public replay 不泄露 seed；
- [ ] active public interfaces 不泄露 hidden deck/RNG；
- [ ] internal replay 仍可 deterministic replay；
- [ ] cross-process replay PASS；
- [ ] regression tests 已新增；
- [ ] full pytest PASS；
- [ ] lint/typecheck/compileall PASS；
- [ ] Web build PASS；
- [ ] ≥1000 random games PASS；
- [ ] benchmark 可运行；
- [ ] docs 已更新；
- [ ] `P0_REMEDIATION_REPORT.md` 已生成。

---

## 完成后不要宣布整个项目通过

你不是最终验收 Agent。

本轮只允许得出：

```text
The four reported P0 defects are fixed / not fixed.
```

修复完成后：

1. 保存当前代码；
2. 退出当前 Codex session；
3. 在同一个工作区开启一个全新的 Codex session；
4. 再次完整执行：

```text
ACCEPTANCE_VALIDATION_PROMPT.md
```

新的 Acceptance Agent 必须重新审计整个项目，而不只是确认这 4 个 P0。

现在开始：先阅读 `VALIDATION_REPORT.md` 并逐项复现 4 个 P0，再实施最小且正确的修复。
