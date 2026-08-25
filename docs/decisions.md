# Engineering decisions

## ADR-009 - Exact ties are first-class terminal data

Status: accepted

Final ordering compares score and then public resources (`doubloons + goods`).
If both are equal, the result is a joint `ranking_groups` entry. The engine,
`GameEnded`, terminal views, replay envelope, environment and terminal rewards
use the groups; the old flat ranking is retained only as a deterministic
display compatibility projection. Competition ranks therefore skip positions
after a tie (`1, 1, 3, 4`).

## ADR-010 - Replay preserves Governor request and resolution

Status: accepted

Replay records both `requested_governor` and resolved `initial_governor`.
Reconstruction passes the original request to `new_game()` so the RNG stream
is consumed in the same way for random Governor games. Explicit Governor
games remain distinguishable from random games even when they resolve to the
same seat. Replay schema version is 2.

## ADR-011 - Policy observations are fixed and canonical

Status: accepted

Observation schema version 2 exposes fixed NumPy shapes and dtypes. Player
axes are rotated into viewer-relative order, while structured/debug views keep
absolute ids as an additional field. Secret opponent VP, hidden deck order and
RNG state are excluded from the policy contract. Reset and step metadata
contains both schema versions and the ruleset version.

## ADR-012 - Composite RL actions use bounded micro domains

Status: accepted

Action schema version 3 keeps existing semantic ids and adds fixed domains for
Mayor allocation and Captain storage. A canonical finite sequence sets one
target or goods amount at a time and confirms a complete semantic action. The
core remains the final validator; the adapter cannot replace an invalid plan
with a default legal-list entry or create an unbounded loop.

## ADR-013 - Quarry limits are explicit catalog data

Status: accepted

Each building stores its printed board column. The maximum quarry discount is
the occupied-quarry count capped by that column. It is not derived from cost,
VP, or building category. The full 23-kind column mapping is covered by the
catalog test and documented in `docs/rules-reference.md`.

## ADR-001 — Core is headless and dependency-free

状态：accepted

规则、状态、动作、事件和随机源放在 `src/puerto_rico/core/`，只依赖标准库。Web、server、bot 和 RL 都是客户端 / 适配层。

原因：同一份规则必须支持浏览器、headless rollout、replay 和未来 self-play；HTTP 或 UI callback 不能成为仿真前进的必要条件。

## ADR-002 — Semantic actions precede integer actions

状态：accepted

核心使用 typed semantic action。固定 action id、mask 和 codec 由 RL adapter 管理，不能把当前 legal action 列表下标当作长期策略输出。

原因：合法动作数量随状态变化，动态下标会破坏 checkpoint 和 replay 的稳定性。

## ADR-003 — Secret fields are filtered at serialization boundary

状态：accepted

`GameState` 可以保存真实隐藏信息；普通 observation / API view 只能看到规则允许的信息。Debug 视图必须显式请求并带有标记。

原因：仅把 secret 数据发给前端再用 CSS 隐藏，会让普通玩家和 RL policy 获得不应有的信息。

## ADR-004 — Basic Game source and unresolved ambiguity policy

状态：accepted

以 Rio Grande Games 原版 Basic Game 英文规则为事实源；遇到版本歧义先记录来源页码和测试案例，未确认前不把猜测写入规则实现。
## ADR-005 — Optionality is part of the public strategy space

Status: accepted

The core represents a player-declined optional decision with the typed
`PassOptionalAction`. It is recorded in semantic actions and emits an
`ACTION_PASSED` event containing the `DecisionKind`. Automatic advancement is
reserved for rule-driven states with no meaningful choice and does not create
a pass timestep. Captain shipment remains `REQUIRED_IF_POSSIBLE`, while role
selection and Mayor allocation remain required decisions.

The action schema was bumped from version 1 to version 2 because the public
action domain now includes `ProduceGoods` and `UseHospice`, and because pass
semantics are now explicitly replayable. Stable existing ids remain unchanged.

## ADR-006 — Public replay is a redacted projection

Status: accepted

`Replay.to_dict()` remains the internal/debug deterministic envelope and
retains the seed. The normal Server replay endpoint calls
`to_public_dict()`, which removes the seed and contains no hidden deck or RNG
state. The public form never reveals the seed, including after terminal state;
`debug=true` is the explicit internal path.

Reason: a seed is enough to reconstruct the hidden plantation draw order. Replay
is useful player-facing history, but it must not become a cheating interface.

## ADR-007 — Captain compares actual load, preserving ties

Status: accepted

For each goods type, a legal physical ship candidate is scored by
`min(player_goods_count, ship_remaining_capacity)`. The core preserves every
candidate with the maximum score. This keeps the rule's strategy space intact
for cases such as 2 goods and empty 5 / 6 / 7 ships, while still forcing a
unique 7-space ship when only it can take all 8 goods.

## ADR-008 — Replay digest includes the RNG checkpoint

Status: accepted

`state_hash()` includes `random.Random.getstate()` in its canonical SHA-256
payload. This does not expose the RNG state through public views; it only makes
internal audit/replay digests distinguish states with equal visible fields but
different future random outcomes. The action and observation schema versions
remain unchanged. Replay validation rejects mismatched ruleset, engine, action,
or observation schema metadata instead of silently interpreting it.
