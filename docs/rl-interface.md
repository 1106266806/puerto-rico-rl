# RL interface

## Schema

当前预留版本：

```text
action_schema_version = 3
observation_schema_version = 2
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

## Fixed evaluation opponents

The PPO runner supports deterministic seat-rotated evaluation against
`RandomBot`, the intentionally modest first-legal-action `HeuristicBot`, and
`StrategicHeuristicBot`. The strategic bot is a transparent, rules-visible
holdout opponent: it prioritizes role bonuses, production chains, buildings,
trade value, cargo loading, and valid storage plans while remaining below the
policy observation information boundary. It is an evaluation baseline, not a
human-strength claim and is not used as the Stage C training opponent.

The isolated Expert Bot calibration track adds `SLD`
(`SingleLuxuryDiversifiedBot`), `QB` (`QuarryBuildingBot`), and HHE
(`HaciendaHospiceExpansionBot`). They consume the same rules-visible
observation and fixed action mask, but are not part of Stage E.1/E.2 training,
diagnostic candidate comparisons, or promotion. Their calibration artifacts
and battle reports remain local under `runs/`. Stage E.2 uses only frozen
checkpoint identities P0/D0, P1, and P2 plus the historical PPO comparison
pool for Track A.
## Fixed policy observation contract

`PuertoRicoEnv.observe()` returns NumPy arrays described by
`POLICY_OBSERVATION_SPEC`. The player axis is always
`viewer, clockwise next, opposite, clockwise previous`; the viewer is row 0
for every seat. The contract includes fixed shapes and dtypes for global
features, players, goods, island tiles, buildings, roles, ships, public
plantations, Trading House, terminal scores, ranks and the boolean action
mask. Opponent exact secret VP is encoded as `-1` with a hidden flag. The
structured observation retains absolute seat ids and adds relative ids for
replay/debug consumers.

Reset and step metadata always includes `ruleset_version`,
`action_schema_version`, `observation_schema_version`, and `replay_id`.

## Optional actions and mask contract

The current action schema is version 3 and the observation schema is version
2. Existing ids are not renumbered. Version 3 adds fixed, bounded micro
domains for Mayor allocation and Captain storage; `PassOptionalAction` keeps
id 112, `ProduceGoods` keeps id 122, and `UseHospice` keeps id 123.

`legal_action_mask` is generated from the core engine's semantic
`legal_actions`. A true mask entry must decode to the same stable action id as
an engine-legal action; the engine still validates the semantic action on
submission. Optional decisions expose `PassOptionalAction` when passing is a
real strategy choice. Captain shipment decisions deliberately do not expose a
pass while a shipment or Wharf action exists.

When multiple Captain ships tie on maximum actual load, every tied
`ShipGoods` action is encoded and masked. The engine remains the authority
that validates the decoded semantic action.

## Composite-turn micro actions

The core accepts one complete Mayor allocation or Storage plan. The RL
adapter exposes the complete strategy space through finite canonical
micro-steps: set each Mayor target then confirm, or set each goods amount then
confirm. Every intermediate mask is prefix-feasible, and the final semantic
action is checked again by the core. No micro state can grow without a fixed
step bound.

## Replay and information boundary

The RL environment may use internal replay metadata for deterministic training
and offline reproduction. Player-facing replay responses use the public replay
form and do not include the seed, hidden plantation deck order, or internal RNG
state. The core state digest uses canonical JSON plus SHA-256 and includes the
RNG checkpoint so an accidental random-state mutation cannot share a digest with
the original state. The replay envelope is version 2 and records requested
Governor separately from resolved `initial_governor`, so random and explicit
Governor creation paths can be reconstructed without consuming a different
RNG step. Public replay still omits the seed; internal replay retains it for
deterministic validation.

## Opt-in expert pool interface

P0/P1 introduces [expert-pool-observation-v1](expert-pool-interface.md), with shared flat/entity inputs and bounded inference. Legacy observation v2/action schema3 remain unchanged. New games use ruleset basic-4p-v2; frozen M checkpoints retain their original training identity. Benchmark reference networks are not trained game policies.
