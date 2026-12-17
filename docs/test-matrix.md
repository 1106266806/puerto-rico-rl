# Test matrix

## 农庄和采石场 · basic-4p-v2

| 核验范围 | 回归入口 |
|---|---|
| 使用和跳过农庄、开拓者、建筑舍配工、采石场耗尽、0/1/2 空格、救济院、拒绝错误规则标记 | `tests/rules/test_hacienda_quarry_v2.py` |
| 农田面板的合法目标、动作掩码、提交、双重资格、拒绝越权、抽地后存取和旧存档保护 | `tests/integration/test_battle_hacienda.py` |
| 新旧 API 协议的规则元数据、长目录原子保存、仓储重试、隔离 AI 的重载和复盘 | `tests/integration/test_battle_session.py`、`test_battle_storage_form.py`、`test_battle_evolver.py` |
| 训练环境 reset、step 报告规则、动作和观察版本 | `tests/integration/test_rl_interface.py` |

## Round 2 remediation evidence

| Contract / rule | Evidence | Status |
|---|---|---|
| Exact tie groups and competition ranks | `tests/rules/test_ranking.py` | PASS |
| GameEnded, terminal view, replay and reward tie propagation | `tests/rules/test_ranking.py`, `tests/unit/test_replay.py` | PASS |
| Random and explicit Governor same-process replay | `tests/unit/test_replay.py` | PASS |
| Random and explicit Governor cross-process replay | `scripts/validate_cross_process_replay.py`, `validation/acceptance_audit.py` | PASS |
| Canonical seat rotation for all viewers | `tests/integration/test_rl_interface.py`, `validation/acceptance_audit.py` | PASS |
| Seat permutation equivalence and structured absolute-seat metadata | `tests/integration/test_rl_interface.py` | PASS |
| Fixed NumPy observation shapes/dtypes and reset metadata | `tests/integration/test_rl_interface.py` | PASS |
| Step metadata and hidden-information policy regression | `tests/integration/test_rl_interface.py` | PASS |
| Complete, bounded Mayor allocation micro space | `tests/integration/test_rl_interface.py` | PASS |
| Complete, bounded Captain storage micro space | `tests/integration/test_rl_interface.py` | PASS |
| Vite `/api` proxy and frontend smoke test | `web/vite.config.ts`, `web/src/App.test.tsx` | PASS |
| HTTP path 5173 -> proxy -> 8000 | remediation report HTTP smoke command | PASS |
| All 12 small and 5 large violet buildings | `tests/rules/test_violet_matrix.py` | PASS |
| Explicit quarry board columns | `tests/unit/test_catalog.py` | PASS |
| Office/Factory quarry column regression | `tests/rules/test_builder.py::test_office_and_factory_use_their_printed_quarry_discount_columns` | PASS |
| Mayor shortage, twelfth city space, VP exhaustion replays | `tests/integration/test_end_condition_replays.py` | PASS |

The complete status of the commands and the remaining independent Acceptance
Round 3 requirement is recorded in `reports/03_ROUND2_REMEDIATION_REPORT.md`.

| 规则 / 契约 | 测试 | 阶段 |
|---|---|---|
| 四人玩家数、初始金钱、角色、资源 | `tests/unit/test_setup.py` | PASS |
| 49 栋建筑的类别、数量、成本与 VP | `tests/unit/test_catalog.py` | PASS |
| 普通视图过滤对手 VP 与 hidden deck | `tests/unit/test_visibility.py` | PASS |
| semantic action 是 typed object | `tests/unit/test_types.py` | PASS |
| role selection 顺序与角色奖金 | `tests/unit/test_engine.py` | PASS |
| Settler / Hacienda / Construction Hut / Hospice | `tests/unit/test_engine.py`, `tests/integration/test_random_rollout.py`, `tests/rules/test_p0_remediation.py` | PASS / rollout |
| Settler market discard/refill、PASS、deck reshuffle | `tests/rules/test_p0_remediation.py` | PASS |
| Mayor privilege、ship distribution、supply boundary | `tests/rules/test_mayor.py`, `tests/rules/test_p0_remediation.py` | PASS |
| Mayor allocation、refill、终局时点 | `tests/rules/test_mayor.py` | PASS / partial golden |
| Quarry、Builder、University、12 格 | `tests/rules/test_builder.py` | PASS |
| 生产、scarcity、Factory | `tests/integration/test_random_rollout.py` | rollout |
| Trader、Office、Markets | `tests/integration/test_random_rollout.py` | rollout |
| Captain、cargo、Harbor、Wharf、Warehouse | `tests/golden/test_captain.py`, `tests/rules/test_p0_remediation.py` | PASS |
| 五栋大型建筑与 tie-break | `tests/rules/test_scoring.py` | PASS |
| 资源容量与状态不变量 | `tests/integration/test_random_rollout.py` | 1,000 / 3,000 games PASS |
| seed + semantic actions replay 一致、RNG checkpoint digest | `tests/unit/test_replay.py`, `scripts/validate_replays.py` | PASS |
| 跨进程 semantic replay digest | `scripts/validate_cross_process_replay.py` | PASS (运行数量见报告) |
| RandomBot 完整 rollout | `tests/integration/test_random_rollout.py` | PASS |
| stable action codec 唯一性 | `tests/unit/test_action_codec.py` | PASS |
| RL codec / observation / terminal | `tests/integration/test_rl_interface.py` | PASS |

## P0 information-boundary coverage

| Contract | Test | Status |
|---|---|---|
| Active public replay hides seed/deck/RNG while debug replay retains seed | `tests/unit/test_replay.py`, `tests/integration/test_server_api.py` | PASS |
| Normal snapshot hides seed and RNG state | `tests/unit/test_visibility.py` | PASS |
| Captain engine/API/mask agree on tied maximum-load ships | `tests/rules/test_p0_remediation.py`, `tests/integration/test_server_api.py` | PASS |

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

## Stage E.1 retention repair and Expert Bot calibration

| Contract | Evidence | Status |
|---|---|---|
| Frozen D0 start, schema 3/2, terminal-rank reward | `configs/ppo_stage_e1_retention_repair.json`, `scripts/train_stage_e1.py` | PASS |
| 35/35/30 curriculum with historical and strategic-heavy minimums | `src/puerto_rico/rl/stage_e1.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Fresh disjoint quick/formal/holdout/recovery/calibration seed namespaces | `src/puerto_rico/rl/stage_e1.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Two-consecutive-milestone strategic early-stop guard | `src/puerto_rico/rl/stage_e1.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Non-latest retention-safe checkpoint selection | `scripts/select_stage_e1_best.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Optimizer/counter/byte-identical recovery validation | `scripts/validate_stage_e1_recovery.py` | PASS (smoke) |
| Deterministic repeated E1 evaluation artifact comparison | `scripts/validate_stage_e1_determinism.py` | PASS |
| Expert Bot isolation from PPO training and promotion | `scripts/train_stage_e1.py`, `docs/architecture.md` | PASS |
| SLD/QB rules-visible deterministic action selection | `src/puerto_rico/bots/expert_bots.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| T01/T02/T03 conditional tactical scoring | `src/puerto_rico/bots/expert_tactics.py`, `tests/training/test_stage_e1_retention_expertbots.py` | PASS |
| Required SLD/QB calibration suites and five local battle reports | `scripts/evaluate_expert_bots.py`, `scripts/export_expert_battles.py` | PASS |

## Stage E.2 behavior diagnosis and Expert Bot pool v2

| Contract | Evidence | Status |
|---|---|---|
| Frozen P0/D0, failed P1, and E.1 P2 identities with SHA-256 binding | `configs/ppo_stage_e2_behavior_diagnosis.json`, `src/puerto_rico/rl/stage_e2.py` | PASS |
| Disjoint diagnostic/calibration/report seed namespaces and balanced ecologies | `tests/training/test_stage_e2_behavior_expertbots.py` | PASS |
| Same-protocol outcome, role, economy, production, trading, Captain, and pace metrics | `src/puerto_rico/rl/stage_e2.py`, `scripts/evaluate_stage_e2.py` | PASS (816 games, 15 learner/ecology groups) |
| Fixed-prefix P0/P1/P2 action divergence with legal actions and top-k probabilities | `src/puerto_rico/rl/stage_e2.py` | PASS (24 cases; deterministic rerun) |
| Hacienda extra tile does not trigger Hospice; normal Settler tile may | `src/puerto_rico/core/engine.py`, `tests/rules/test_optionality.py` | PASS |
| HHE quarry/combo/production/Mayor/market/large-building deterministic behavior | `src/puerto_rico/bots/expert_bots.py`, `tests/training/test_stage_e2_behavior_expertbots.py` | PASS |
| HHE hidden-information audit and Track A isolation | `tests/training/test_stage_e2_behavior_expertbots.py` | PASS |
| HHE v2 calibration and local battle reports | `scripts/evaluate_expert_bots_v2.py`, `scripts/export_stage_e2_reports.py` | PASS (400 calibration games; 5 local reports) |

## Stage F18 — frozen plantation position and value diagnostics

| Contract | Evidence | Result |
|---|---|---|
| Stable slot IDs, duplicate crops, short markets and optional actions | `tests/training/test_stage_f18_diagnostics.py` | PASS |
| Identity/inverse permutations and frozen-model encoding | same test module; batched identity checks in runner | PASS |
| Actual Factory occupancy, production, trade and shipping deltas | artificial rule states exercised through the RL environment | PASS |
| Round boundaries, terminal timing and immutable immediate snapshots | six boundary cases and real continuation replay | PASS |
| Seed-cluster inference, tied best actions and stratified sample determinism | targeted statistical tests | PASS |
| Resume input binding, dispatch deadline and frozen opponent assignments | shard/assignment tests | PASS |
| Detailed building/plantation staffing strata | supplementary aggregation regression; 19 targeted F18 tests | PASS |
| Full regression including F18 supplementary aggregation | pytest, 315 passed | PASS |

No core rules or formal observation/action schema changed. The F18 run and its
coverage-dependent conclusion are archived in Report 43; numerical execution
artifacts remain local and ignored under `runs/strategy_diagnostics/stage_f18/`.

## Stage F19 — natural-chain tracing and continuation sensitivity

| Contract | Evidence | Result |
|---|---|---|
| Outcome-independent C selection, same-crop retention and C/T task union | `tests/training/test_stage_f19_diagnostics.py` | PASS |
| Trace on/off equality of actions, RNG, terminal result and windows; one policy call per decision | instrument tests and 40-case frozen pilot | PASS |
| Public capacity, staffing, depleted supply, Corn and hidden-information isolation | synthetic instrument states | PASS |
| Focal/opponent opportunity ownership and ordered production/conversion events | instrument tests | PASS |
| Stage coverage versus positive yield, same-seed paired coverage and missing windows | instrument tests | PASS |
| Original-seed clusters, same-action zero gain and continuation interaction sign | deterministic statistical fixtures | PASS |
| Partial shard/input/source rejection, dispatch deadline and incomplete status | instrument tests | PASS |
| Historic output directory protection and runtime/checkpoint persistence | instrument tests | PASS |
| Full regression including all 15 F19 instrument tests | final G4 pytest, 330 passed in 72.41 seconds | PASS |
| Random whole-game smoke and cross-process replay | 10 games / 2570 decisions; 2 seeds / 4 configurations / 1095 decisions | PASS |

No F16–F18 code, core rules or formal action/observation schema changed. Instrument
verification is distinct from statistical evidence sufficiency. The frozen run
completed all 540 units / 23,392 unique trajectories in 6,183.02 seconds. Final
artifact audit verified 6,448 repeated F18 rows exactly and all protected hashes.
Report 44 records COMPLETE execution with INSUFFICIENT evidence; no training.

## 后续夜间自动修复（2026-10-25）

本项只验收工程监督与恢复边界，不启动新训练，不替代未来具体实验的 G1/G5。

| 契约 | 测试 / 证据 |
|---|---|
| 真实启动→保存→故障→代码修复→回归→Git提交→精确恢复→退出 | `test_night_recovery.py::test_real_bedtime_rehearsal_and_completed_restart_is_noop`；`night_rehearsal.py` |
| 临时恢复不改源码；未知/完整性/越范围/检查点异常拒绝 | `test_transient_restores_without_source_commit_or_repair`；`test_fail_closed_and_no_budget_reset` |
| 修复次数、累计时限、原截止持久化；修复中断不能假装新夜 | `test_repair_budget_is_shared_and_timeout_leaves_evidence`；`test_original_deadline_and_changed_plan_cannot_reset`；`test_incomplete_repair_is_not_forgotten_on_restart` |
| 阶段共享额度，不倒退到生产前，不热修改科学执行 | `test_stages_share_budget_and_completed_work_is_not_repeated`；`test_stages_cannot_reenter_preproduction`；`test_production_rejects_engineering_patch` |
| 生产期只修复已证明隔离的运行文件，无源码恢复无需额外编辑授权 | `test_production_can_repair_explicitly_isolated_runtime_and_resume`；`test_production_transient_recovery_does_not_need_source_edit_permission` |
| 已完成阶段不因其截止过期阻塞后续阶段；换目录不能清零同夜预算 | `test_resume_later_stage_does_not_reapply_expired_completed_cutoff`；`test_new_evidence_directory_cannot_reset_authorized_night` |
| main/路径/非有限预算拒绝；用户暂存/未跟踪文件保留 | `test_reject_invalid_plan_without_execution`；两个 user-work 用例 |
| 原生孙进程回收、兄弟进程隔离、独占锁及异常释放 | `test_timeout_reaps_grandchild_and_preserves_sibling`；`test_exclusive_lock_and_release_after_exception` |
| 长路径不可变发布与现有窗口身份兼容 | `test_training_runtime_safety.py`；`test_training_window_safety.py` |

具体命令、最终通过数量及限制见 `reports/89_NIGHT_AUTO_RECOVERY_IMPLEMENTATION_REPORT.md`。

### 实际训练恢复接入补充

`tests/training/test_night_training_integration.py` 覆盖：完整 RNG 缺失拒绝且不部分
改变进程状态；真实 B/C 检查点的模型、Adam、活动对局、对手、课程和计数恢复；
空 Adam / 缺动量 / 错误游标拒绝；真实子进程中恢复→工程修复提交→自动恢复；
修复期间 checkpoint 被篡改拒绝；任务凭证、worker 连续 receipt 链、原始窗口截止
绑定；挂起启动跨截止不运行子进程；旧已关闭实验不能恢复。全部不执行 PPO 更新。
本轮详细证据及验证限制见 `reports/90_NIGHT_TRAINING_INTEGRATION_AUDIT_REPORT.md`。
