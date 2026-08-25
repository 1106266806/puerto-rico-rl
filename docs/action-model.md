# Action model

## Round 2 RL action contract

The current action schema is version 3. Core actions remain typed semantic
dataclasses. The fixed RL domain is derived from the published bounded
domains: legacy macro ids 0-123 are
stable, while ids 128 and above are reserved for bounded composite-turn
micro-actions. Macro ids 120 and 121 remain decodable for old replay
compatibility but are not used by the environment for Mayor or Storage
strategy selection.

Mayor allocation is encoded as a canonical sequence of at most 25 target
assignments, followed by confirmation. Each target amount is bounded by a
128-value field and the adapter rejects prefixes that cannot be completed by
the core validator. Captain storage uses the five goods in catalog order,
with a bounded 12-value amount field and a final confirmation. Both adapters
have a finite `max_steps` and never create a pass-or-loop action.

The adapter is only a transport layer: `SubmitColonistAllocation` and
`SubmitStoragePlan` are still validated by `core.apply_action()`. Stable ids
are not indexes into a dynamic `legal_actions()` list.

## 状态机

```text
new_game
  -> ROLE_SELECTION
  -> CHOOSE_ROLE
  -> role phase
  -> next player role choice
  -> ROUND_END
  -> next round / GAME_END
```

所有无选择步骤由引擎自动推进。UI 的弹窗、拖拽状态和按钮位置不是游戏状态。

## Decision families

目标状态机覆盖以下决策族：

```text
CHOOSE_ROLE
SETTLER: HACIENDA_OPTION / CHOOSE_PLANTATION_OR_QUARRY / HOSPICE_OPTION
MAYOR: COLONIST_ALLOCATION
BUILDER: CHOOSE_BUILDING_OR_PASS / UNIVERSITY_OPTION
CRAFTSMAN: CHOOSE_PRODUCTION / CHOOSE_BONUS_GOOD
TRADER: CHOOSE_GOOD_OR_PASS
CAPTAIN: CHOOSE_SHIPMENT / WHARF_OPTION / WHARF_SHIPMENT / STORAGE_PLAN
```

Mayor allocation 和 Captain storage 在 core 中保持一次提交的语义动作；当前 RL adapter 已拆成有上界的 micro-decisions，但不能改变真实规则。

## Semantic actions

核心动作使用 typed dataclass，例如 `ChooseRole`、`ChoosePlantation`、`SubmitColonistAllocation`、`BuildBuilding`、`SellGood`、`ShipGoods`、`UseWharf` 和 `SubmitStoragePlan`。RL 的固定整数 action id 只存在于 adapter，绝不能是当前合法动作列表的动态下标。

## 验证约束

引擎必须验证 actor、decision kind、资源、容量、唯一性和 terminal 状态。非法动作抛出明确 domain error；mask 只帮助客户端，不能替代引擎验证。

## Captain 船选择约束

`CHOOSE_SHIPMENT` 的 `ShipGoods` 候选由 core 根据实际装载量生成。对某种
goods 和每艘其他规则均允许的船，比较值为：

```text
min(player_goods_count, ship_remaining_capacity)
```

所有达到最大值的船都必须出现在 `legal_actions()` 中；因此少量货物可能让
5 / 6 / 7 容量的空船同时合法，而货物多到只能由最大船完整装下时才只保留
最大船。Captain 仍然没有 generic `PASS`：只要存在 physical ship 或 Wharf
动作，就必须选择其中一个。

## Replay visibility

`Replay.to_dict()` 是 internal/debug deterministic envelope，可包含 seed；
Server 普通 `/replay` 使用 `Replay.to_public_dict()`，永久移除 seed，不包含
hidden deck 或 RNG state。显式 `debug=true` 才请求 internal envelope。公开
semantic actions、events 和 schema metadata 可以保留，供玩家查看公开历史。
## Optionality audit (2026-08)

The core distinguishes a strategic `PassOptionalAction` from auto-advance. A
pass is submitted by the player, is recorded in semantic replay, receives an
`ACTION_PASSED` event, and has a stable RL id. Auto-advance is used only when
there is no meaningful legal choice; it creates no pass action and no RL
timestep.

| DecisionKind | Rule meaning | Optionality | Explicit Pass | Auto-advance when no choice |
|---|---|---|---|---|
| CHOOSE_ROLE | Select an available role | REQUIRED | No | No |
| HACIENDA_OPTION | Take one extra face-down tile | OPTIONAL | Yes | Yes, if no draw is available |
| CHOOSE_PLANTATION_OR_QUARRY | Take a plantation/quarry | OPTIONAL | Yes | Yes, if no tile is available |
| HOSPICE_OPTION | Place a colonist on the newly placed tile | OPTIONAL | Yes | Yes, if no colonist is available |
| COLONIST_ALLOCATION | Complete Mayor placement | REQUIRED | No | No |
| CHOOSE_BUILDING_OR_PASS | Build at most one building | OPTIONAL | Yes | Yes, if no building is affordable |
| UNIVERSITY_OPTION | Place a colonist on the just-built building | OPTIONAL | Yes | Yes, if no colonist is available |
| CHOOSE_CRAFTSMAN_PRODUCTION | Produce all currently possible goods | OPTIONAL | Yes | Yes, if production is impossible |
| CHOOSE_CRAFTSMAN_BONUS_GOOD | Take one optional bonus good | OPTIONAL | Yes | Yes, if no bonus good is available |
| CHOOSE_GOOD_OR_PASS | Sell one good | OPTIONAL | Yes | Yes, if no good can be sold |
| CHOOSE_SHIPMENT | Load a cargo ship / use Wharf | REQUIRED_IF_POSSIBLE | No | Yes, if no shipment exists |
| WHARF_OPTION | Decide whether to use Wharf | OPTIONAL | Yes | Yes, if the option is not available |
| WHARF_SHIPMENT | Complete a selected Wharf shipment | REQUIRED_IF_POSSIBLE | No | Yes, if no shipment exists |
| STORAGE_PLAN | Submit a valid end-of-Captain storage plan when storage is constrained | REQUIRED | No | Yes, if all goods can be kept |

Mayor remains a required allocation decision: the rules require filling all
possible circles before San Juan overflow is used, so a generic Mayor PASS is
not a valid implementation.
