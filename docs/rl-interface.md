# RL interface

## Schema

当前预留版本：

```text
action_schema_version = 2
observation_schema_version = 1
```

任何 schema 破坏性修改都必须升级版本并记录在 `docs/decisions.md`。

## 环境契约

目标接口：

```python
obs, info = env.reset(seed=42)
agent = env.agent_selection
obs = env.observe(agent)
mask = env.action_mask(agent)
env.step(action_id)
```

`PuertoRicoEnv` 提供 `reset(seed)`、`agent_selection`、`observe(player_id)`、`legal_action_mask(player_id)`、`step(action_id)`、`terminated`、`truncated`、`final_scores`、`ranking`、`episode_stats` 与 replay 标识；`VectorPuertoRicoEnv` 提供无框架依赖的批量 `reset / action_masks / step`。

## Observation 信息边界

默认 observation 是 `rules_visible_observation`：包含公共区、当前玩家自己的秘密 VP，以及对手的隐藏 VP 标记；不包含 hidden plantation deck 顺序或对手 secret VP 精确值。`omniscient_debug_state` 只用于测试和显式 Debug spectator。

RL adapter 将当前 agent 旋转为 canonical seat 0，同时保留绝对 seat id 用于 replay 和 UI。

## Reward

reward 不进入 core engine。第一版只定义可插拔的 `winner_only`、`terminal_rank` 与 `terminal_score_margin`，默认关闭 shaping。
## Optional actions and mask contract

The current action schema is version 2. Observation schema remains version 1.
Version 2 adds stable semantic domains for `ProduceGoods` (id 122) and
`UseHospice` (id 123), and formalizes explicit pass events. `PassOptionalAction`
uses id 112. Existing ids are not renumbered.

`legal_action_mask` is generated from the core engine's semantic
`legal_actions`. A true mask entry must decode to the same stable action id as
an engine-legal action; the engine still validates the semantic action on
submission. Optional decisions expose `PassOptionalAction` when passing is a
real strategy choice. Captain shipment decisions deliberately do not expose a
pass while a shipment or Wharf action exists.

When multiple Captain ships tie on maximum actual load, every tied
`ShipGoods` action is encoded and masked. The engine remains the authority
that validates the decoded semantic action.

## Replay and information boundary

The RL environment may use internal replay metadata for deterministic training
and offline reproduction. Player-facing replay responses use the public replay
form and do not include the seed, hidden plantation deck order, or internal RNG
state. The core state digest uses canonical JSON plus SHA-256 and includes the
RNG checkpoint so an accidental random-state mutation cannot share a digest with
the original state. Action and observation schema versions remain unchanged by
the P0 remediation (`2` and `1` respectively).
