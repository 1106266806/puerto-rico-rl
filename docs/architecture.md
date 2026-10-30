# Architecture

## External Evolver port boundary

`scripts/evolver_port/` converts the locally supplied Tony Mitton Evolver 1.52
workbook into an independent Python legacy simulator and opponent implementation.
Generated source and all 10,000 DNA rows remain local under ignored `runs/`.
The port preserves upstream decisions and legacy rules; it does not replace,
extend or bypass `puerto_rico.core`. Its three/five-player standalone options do
not change this project's four-player scope. Existing breeding and Excel UI are
outside the port. Source/data audit and Python replay verification are distinct
from the still-unverified Excel differential comparison. No training pool entry
exists until an observation/action bridge, information-boundary audit and rule
conformance checks pass. Usage and detailed limitations are in
`scripts/evolver_port/README.md` and `reports/163_EVOLVER_PYTHON_PORT_REPORT.md`.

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
