# Rules reference

## basic-4p-v2: Hacienda normal Quarry choice

RGG Basic Game PDF p.9: the optional Hacienda face-down draw precedes the normal
Settler action. The extra draw cannot be replaced by a Quarry; the normal choice
still permits one Quarry for the role chooser or an occupied Construction Hut.
The v2 engine applies this in decision generation, legal actions and validation.
Regression: `tests/rules/test_hacienda_quarry_v2.py`. Old v1 replay must use frozen
v1 source; supplying a v1 config to the corrected engine is rejected explicitly.

## Round 2 evidence matrix

The authoritative source for this matrix is the [Rio Grande Games Basic Game
rules PDF](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf),
especially the building pages (PDF pp. 8-10) and the quarry discount rule
(PDF p. 4). The summaries below are written in project language rather than
copied from the rulebook.

| Building | Source / rule fact | Implementation | Independent evidence |
|---|---|---|---|
| Small Market | Occupied sale bonus +1 | `_apply_trader()` | `test_violet_matrix.py::test_market_and_office_occupied_trader_interactions` |
| Hacienda | Optional extra face-down plantation | Settler Hacienda decision | `test_violet_matrix.py::test_hacienda_and_construction_hut_are_occupied_settler_privileges` |
| Construction Hut | Privilege permits a quarry instead of a face-up plantation | Settler quarry action | same test |
| Small Warehouse | One goods type may be kept in bulk | `_warehouse_bulk_limit()` / storage validator | `test_violet_matrix.py::test_warehouse_factory_harbor_and_wharf_boundaries` |
| Hospice | Optional colonist on the newly placed tile | Hospice decision | `test_violet_matrix.py::test_hospice_and_university_open_occupied_optional_decisions` |
| Office | Permits selling a type already in the Trading House | Trader action validation; column 2 quarry limit | `test_violet_matrix.py::test_market_and_office_occupied_trader_interactions`, `test_builder.py::test_office_and_factory_use_their_printed_quarry_discount_columns` |
| Large Market | Sale bonus +2 and combines with Small Market | `_apply_trader()` | same test |
| Large Warehouse | Two bulk goods types plus the normal single barrel | Storage validator | `test_violet_matrix.py::test_warehouse_factory_harbor_and_wharf_boundaries` |
| Factory | Production count maps to the printed money bonus; column 3 quarry limit | `_produce_player()` / catalog / `building_cost()` | `test_violet_matrix.py::test_warehouse_factory_harbor_and_wharf_boundaries`, `test_builder.py::test_office_and_factory_use_their_printed_quarry_discount_columns` |
| University | Optional colonist on the building just built | University decision | `test_violet_matrix.py::test_hospice_and_university_open_occupied_optional_decisions` |
| Harbor | +1 VP per physical cargo loading action | `_apply_ship()` | `test_violet_matrix.py::test_warehouse_factory_harbor_and_wharf_boundaries` |
| Wharf | One optional imaginary ship action per Captain phase | `_apply_wharf()` | same test and Captain golden suite |
| Guild Hall | Occupied production buildings contribute a size-based bonus | `large_building_bonus()` | `test_violet_matrix.py::test_five_large_buildings_have_precise_occupied_scoring` |
| Residence | Occupied building scores by island-space bands | `large_building_bonus()` | same test |
| Fortress | Occupied building scores one point per three colonists | `large_building_bonus()` | same test |
| Customs House | Occupied building scores one point per four VP chips acquired | `large_building_bonus()` | same test |
| City Hall | Occupied building scores one point per violet building, including itself | `large_building_bonus()` | same test |

The catalog stores `building_column` explicitly for every building. Quarry
discount is the number of occupied quarries capped by that column, never a
value inferred from cost or printed VP. The complete board-column mapping is:

| Column | Building kinds |
|---:|---|
| 1 | Small Indigo Plant, Small Sugar Mill, Small Market, Hacienda, Construction Hut |
| 2 | Large Indigo Plant, Large Sugar Mill, Small Warehouse, Hospice, Office |
| 3 | Tobacco Storage, Coffee Roaster, Large Market, Large Warehouse, Factory |
| 4 | University, Harbor, Wharf, Guild Hall, Residence, Fortress, Customs House, City Hall |

The catalog test covers all 23 kinds.

## Terminal scoring and tie semantics

Each player's final score is VP chips earned during play plus printed building
VP plus occupied large-building bonuses. Ranking first compares score, then
`doubloons + goods`; if both values are equal, players remain in a
`ranking_groups` joint group. `rank_by_player()` exposes competition ranks
such as `1, 1, 3, 4`, while the deterministic flattened `ranking` field is a
legacy display projection. `GameEnded`, terminal views, replay metadata and
RL rewards all consume the explicit groups.

## 权威来源

主要来源是 Rio Grande Games 的原版英文规则：

- [Puerto Rico Rules PDF](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf)
- 组件与四人设置：规则书 printed pp. 2–3（PDF pages 0–2）；
- 角色与流程：printed pp. 3–8；
- 建筑与建筑能力：printed pp. 9–12。

本文件记录结构化事实与实现映射，不复制规则书原文。规则存在版本差异时，以该 Basic Game 规则为准，并在 `docs/decisions.md` 记录无法确认的歧义。

## 四人 Setup 锚点

| 事实 | Basic Game 四人值 | 实现位置 |
|---|---:|---|
| 玩家数 | 4 | `FourPlayerSetup.player_count` |
| 初始 doubloons | 每人 3 | `FourPlayerSetup.initial_money` |
| Governor 起始岛 | Indigo | `engine.new_game()` |
| 顺时针第二位起始岛 | Indigo | `engine.new_game()` |
| 顺时针第三、四位起始岛 | Corn | `engine.new_game()` |
| 明置 plantation | 5 | `FourPlayerSetup.face_up_plantations` |
| Quarry supply | 8 | `FourPlayerSetup.quarry_supply` |
| Colonist supply | 75 | `FourPlayerSetup.colonist_supply` |
| Colonist ship | 4 | `FourPlayerSetup.colonist_ship` |
| VP supply | 100 | `FourPlayerSetup.vp_supply` |
| Cargo ships | 5 / 6 / 7 | `FourPlayerSetup.cargo_ship_capacities` |
| Role cards | 7（含 1 张 Prospector） | `FOUR_PLAYER_ROLES` |

## 建筑总量

原版组件包含 49 栋建筑：20 栋 production building、12 种小型紫色建筑各 2 栋、5 种大型紫色建筑各 1 栋。大型建筑占两个相邻 city spaces，但按一栋建筑计数。

### Production building catalog

| 建筑 | 商品 | 成本 | VP | 生产槽 | 数量 |
|---|---|---:|---:|---:|---:|
| Small Indigo Plant | Indigo | 1 | 1 | 1 | 4 |
| Large Indigo Plant | Indigo | 3 | 2 | 3 | 3 |
| Small Sugar Mill | Sugar | 2 | 1 | 1 | 4 |
| Large Sugar Mill | Sugar | 4 | 2 | 3 | 3 |
| Tobacco Storage | Tobacco | 5 | 3 | 3 | 3 |
| Coffee Roaster | Coffee | 6 | 3 | 2 | 3 |

Corn 没有 production building；occupied Corn plantation 直接生产 Corn。生产数量同时受 occupied plantation、occupied production slots 与公共 goods supply 限制。

### Violet building catalog

小型紫色建筑各 2 栋：Small Market、Hacienda、Construction Hut、Small Warehouse、Hospice、Office、Large Market、Large Warehouse、Factory、University、Harbor、Wharf。

大型紫色建筑各 1 栋：Guild Hall、Residence、Fortress、Customs House、City Hall。它们自身 VP 即使未占用也计入终局；只有占用时才计算特殊奖励。

## 规则事实到模块 / 测试映射

| 规则事实 | 目标模块 | 当前测试 / 状态 |
|---|---|---|
| 四人 setup 锚点 | `core/engine.py`, `core/catalog.py` | `tests/unit/test_setup.py` |
| 49 栋建筑构成 | `core/catalog.py` | `tests/unit/test_catalog.py` |
| 建筑不允许同名重复 | `core/engine.py` | `tests/rules/test_builder.py` |
| 大建筑占两格 | `core/catalog.py`, `core/engine.py` | `tests/rules/test_builder.py` |
| 殖民者 / goods / VP 守恒 | `core/model.py`, `core/engine.py` | `tests/integration/test_random_rollout.py` |
| Captain 强制装船 | `core/engine.py` | `tests/golden/test_captain.py` |
| 普通视图不泄露秘密字段 | `core/visibility.py` | `tests/unit/test_visibility.py` |

## P0 规则边界

以下高风险细节按 Rio Grande Games Basic Game 规则书 printed pp. 3–6
（PDF pages 2–5）实现：

- Mayor 先从公共 colonist supply 取 1 名 privilege colonist；之后才从
  colonist ship 以 Mayor 为起点按顺时针逐个领取。Supply 耗尽时不领取
  privilege，也不从 ship 中替代扣除。
- Settler 阶段结束时，所有未选择的明置 plantation 进入 discard，再抽取
  `player_count + 1` 张明置 plantation。抽牌不足时先使用剩余牌，再洗
  discard；阶段内不会即时替换被选 tile，牌仍不足时允许下一轮市场少于
  目标数量。
- Captain 装船时，针对某种 goods 的每艘候选船使用
  `min(player_goods, ship_remaining_capacity)` 计算实际可装数量。所有达到
  最大实际装载量的合法船都保留为选择；不能把最大船容量当作唯一标准。

这些规则是 core `legal_actions()` 的合法动作约束，而不是 adapter 层的
策略偏好。因此 ActionCodec mask、Server API 和 Web action list 必须直接
复用同一语义动作集合。
