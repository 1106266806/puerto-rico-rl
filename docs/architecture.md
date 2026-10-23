# Architecture

## Versioned boundary contracts

The core state is authoritative for semantic actions, event history, terminal
scores and explicit `ranking_groups`. The RL adapter currently publishes
action schema 3 and observation schema 2. It rotates policy tensors to the
viewer perspective and keeps Mayor/Storage composite choices in a bounded
adapter-only micro state. The Web server and UI never bypass `apply_action()`.

Internal replay may retain seed and RNG checkpoints for deterministic
validation. Public replay, normal API views and policy observations filter
those fields and opponent exact VP at their respective serialization
boundaries.

## 边界

```text
React Web ─────┐
FastAPI ───────┼──> semantic actions ──> core engine ──> GameState / Events
Bots ──────────┤                                  └──> Replay
RL adapter ────┘
```

`core` 只依赖 Python 标准库。它不能 import React、FastAPI、PyTorch、PettingZoo 或 HTTP 客户端。所有动作都经过核心引擎验证，客户端只提交语义动作。

## 状态与推进

核心公开概念是 `GameState`、`PlayerState`、`DecisionRequest`、`Action`、`Transition` 与 `GameEvent`。状态机应由 `auto_advance()` 推进无选择步骤，直到需要玩家决策或达到 terminal。

当前实现已覆盖从 role selection 到 terminal 的完整状态机。仍未验收的外层能力（例如本机前端构建）必须在文档和最终报告中明确标记，不能静默当作已完成。

## 隐藏信息

状态内部可以保存隐藏 plantation deck 和对手 secret VP，但 `serialize_view(..., RULES_VISIBLE)` 只返回桌游规则可见信息。omniscient state 必须显式使用 debug 模式，且带有 `DEBUG / OMNISCIENT` 标记。

## 可复现性

seed、语义动作、事件序列和 state hash 构成 replay 基础。随机源只属于 core state / engine，不通过前端坐标或当前 legal action 列表下标编码策略。

## Expert Bot calibration boundary

`SingleLuxuryDiversifiedBot` (SLD), `QuarryBuildingBot` (QB), and
`HaciendaHospiceExpansionBot` (HHE) are rules-visible, deterministic policy
clients in the `bots` boundary. Their shared tactical layer only contributes
conditional action scores; it cannot override the core validator. HHE keeps
the Hacienda extra tile and normal Settler/Hospice decision as separate core
events and never reads the hidden deck.

The Stage E.1 retention-repair training and Stage E.2 behavior diagnosis load
only frozen PPO snapshots, `RandomBot`, and `StrategicHeuristicBot` for Track A.
SLD/QB/HHE are restricted to the separate calibration and battle-report track;
they cannot change a training distribution, promotion gate, or checkpoint
selection.


## F36 frozen-opponent selection

The existing human-session adapter now uses a closed, lazy provider registry for
F21_r0A and independently confirmed F32_s0U. The default remains F21. New games
choose one model for all three bot seats; persisted model identity controls
recovery, independent of current UI selection. No engine/RL schema or H1 change.
`GET /api/human-games/models` returns display/availability metadata only;
`POST /api/human-games` accepts an optional registered `model_id`, never a path.
See the F36–F38 protocol for checkpoint identity and night-execution controls.


## F39–F41 retention diagnostic
The isolated experiment adapters add internal action recording and explicit uniform H-anchor coefficients without changing core rules, schemas or server interfaces. See stage-f39-f41-retention-diagnostic.md.


## F42 isolated offline audit

See docs/stage-f42-offline-retention-audit.md. F42 binds an explicit execution context,
keeps historical inputs read-only, and validates legal-only diagnostic argmax plus
independent seed-cluster/probability reductions and native process identity/Job exits.
No game rule, reward or policy schema changes.


## F43 fixed-endpoint fresh-seed replication
Explicit F43 context reuses frozen deterministic policies and rule/RL replay adapters. 512 four-seat tasks/2048 games, full task identity and first4/last4 visible samples, no training. Two-stage content verification then native writer/Job exit proof prevents self-certification. Regression adds missing/duplicate/identity refusal, shared64-seed statistics and actual terminal-child/stray-worker/timeout tests.

## F44 restart

Isolated F44 context and 64-seed replication preserve the frozen policy evaluation design. Regression seed fixtures use an explicit SHA-bound manifest and actual G1/G5 namespace; tests cover missing/tampered bindings and the original recording/replay assertions. See the F44 protocol document.


## F45 explicit experiment context

F45 reuses the existing headless PPO updater and generation transaction store through an explicit isolated execution context. Scientific training and evaluation use F45 entry points and immutable window/source/input/seed bindings. The F42 compatibility dispatcher admits only engineering instruments for this context. Historical production entry points retain their original restrictions. Exact integer numerators determine zero and sign changes before descriptive division; a separate raw extractor and Fraction/multiplicity audit verify F44 supplemental statistics.


F46 frozen-policy role intervention: see `stage-f46-bidirectional-role-swap.md`. CHOOSE_ROLE-only routing, identity combinations, exact paired statistics, independent multiplicity audit, real recovery and native exit tests are in `tests/training/test_f46.py` and the F46 validation instrument.


## F48 session filesystem boundary

Session roots and journal entrypoints normalize Windows IO paths internally, including UNC, before creation/readback/publication/enumeration/recovery. Public schemas and checkpoint identities retain original values. Exclusive same-directory staging, fsync, hash verification and no-replace hard links remain mandatory; cleanup cannot replace a primary failure.

### F53 test event barriers
READY scheduling constraints needed by a test are arranged by test-only spawn Events and observed-state completion gates. The production asynchronous supervisor is unchanged. Full-body preflight uses the qualification source router and all five evidence plugins; import-only spawn probes are complementary.


### F54 existing-data supplemental audit

F54 binds original F46 input, new outputs, raw-source routing, deadline and budget explicitly. The frozen unique driver qualifies Q1/Q2 and imports only committed original transactions. Direct compute CLI stages require a passing current Q1 and the one-time budget/fresh-quota receipt. Original effects remain sealed until independent numeric and inherited historical SHA gates pass. No public game API, schema or policy weights change.


### F55 role-state replay runtime

F55 retains the F40 PPO update order and adds one H-to-learner KL term on an independent H CHOOSE_ROLE state bank in the R arm. U consumes no bank RNG and remains bit-exact with the inherited updater. Explicit F55 training/evaluation adapters bind the new output root, H weights and complete Adam state, parent curriculum, immutable source/seed identities and earliest lease. Role-bank sampling has a private checkpointed NumPy RNG; it cannot perturb environment or PPO sampling streams. New native registry records publish only complete fsynced files through exclusive same-directory links; malformed records fail closed. Scientific CLI phases require their actual once-only prerequisites; engineering fixtures never stand in for a scientific bank or a full Q1/Q2 pass.
