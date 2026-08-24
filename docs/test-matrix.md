# Test matrix

| 规则 / 契约 | 测试 | 阶段 |
|---|---|---|
| 四人玩家数、初始金钱、角色、资源 | `tests/unit/test_setup.py` | PASS |
| 49 栋建筑的类别、数量、成本与 VP | `tests/unit/test_catalog.py` | PASS |
| 普通视图过滤对手 VP 与 hidden deck | `tests/unit/test_visibility.py` | PASS |
| semantic action 是 typed object | `tests/unit/test_types.py` | PASS |
| role selection 顺序与角色奖金 | `tests/unit/test_engine.py` | PASS |
| Settler / Hacienda / Construction Hut / Hospice | `tests/unit/test_engine.py`, `tests/integration/test_random_rollout.py` | PASS / rollout |
| Mayor allocation、refill、终局时点 | `tests/rules/test_mayor.py` | PASS |
| Quarry、Builder、University、12 格 | `tests/rules/test_builder.py` | PASS |
| 生产、scarcity、Factory | `tests/integration/test_random_rollout.py` | rollout |
| Trader、Office、Markets | `tests/integration/test_random_rollout.py` | rollout |
| Captain、cargo、Harbor、Wharf、Warehouse | `tests/golden/test_captain.py` | PASS |
| 五栋大型建筑与 tie-break | `tests/rules/test_scoring.py` | PASS |
| 资源容量与状态不变量 | `tests/integration/test_random_rollout.py` | 1,000 / 3,000 games PASS |
| seed + semantic actions replay 一致 | `tests/unit/test_replay.py`, `scripts/validate_replays.py` | PASS |
| RandomBot 完整 rollout | `tests/integration/test_random_rollout.py` | PASS |
| stable action codec 唯一性 | `tests/unit/test_action_codec.py` | PASS |
| RL codec / observation / terminal | `tests/integration/test_rl_interface.py` | PASS |

## Optionality audit coverage

| Contract | Test | Status |
|---|---|---|
| Builder PASS remains legal beside affordable buildings | `tests/rules/test_optionality.py` | PASS |
| Trader PASS remains legal beside a legal sale | `tests/rules/test_optionality.py` | PASS |
| Settler, Hacienda, Hospice, University optional decisions | `tests/rules/test_optionality.py` | PASS |
| Craftsman production is Produce/Pass, not automatic | `tests/rules/test_optionality.py` | PASS |
| Captain and role selection reject PASS | `tests/rules/test_optionality.py` | PASS |
| Stable mask has no false positives/negatives on seeded rollouts | `tests/integration/test_rl_interface.py` | PASS |
| Explicit PASS API parser and replay event | `tests/integration/test_server_api.py`, `tests/rules/test_optionality.py` | PASS |
