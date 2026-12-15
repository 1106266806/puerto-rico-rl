# 39_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_PROMPT.md

# Stage F.17 — Settler Follow-up Diagnostic
## M3 / D0×3 × Plantation-Choice Divergence × Production-Specialization Consequences
## READ-ONLY DIAGNOSTIC — NO PPO TRAINING / NO OPTIMIZER STEP / NO NEW CHECKPOINT

## Mission

执行 `Stage F17 — SETTLER_FOLLOWUP_DIAGNOSTIC`。

这是 F16 唯一路由：`S3_SETTLER_FOLLOWUP_DIAGNOSTIC`。

F16 已确认：
- Role-selection mechanism = PARTIAL
- Champion = D0
- Formal Observation Baseline = V2
- NO_UPDATE_PROOF = PASS

F16 同时发现：
- Settler phase states = 1500
- Settler phase divergence states = 1067
- 四模型高层 action category 总数几乎一致，但具体 plantation action 分布差异极大。

F16 top-action counts：
- D0：17=456，20=723
- V2：17=409，19=47，20=723
- C11 vanilla：17=1162，19=1，20=16
- C11 G1：17=95，19=361，20=723

因此本阶段核心问题是：

> 在 Settler phase 内，C11 vanilla 为什么几乎塌缩到某一种 plantation choice，而 G1/V2/D0 保留更丰富的 plantation selection；这种 plantation-level divergence 是否造成后续 production / Craftsman / Trader / Captain / VP 转化差异，并能解释 M3 表现差距？

## Hard scope

本阶段：
- PPO training = NO
- PPO smoke = NO
- optimizer.step = NO
- parameter update = NO
- new trained checkpoint = NO
- promotion = NO

禁止：
- 继续 G1 训练
- 修改 Settler policy / reward
- 修改 observation / curriculum / opponent registry / network / terminal_rank
- imitation / auxiliary loss

允许：
- frozen inference
- public-state analysis
- action-schema mapping
- Settler sub-action decomposition
- forced-action continuation
- production/trade/shipping follow-through
- bootstrap
- interpretable classifier
- frozen sensitivity analysis

## Authoritative inputs

必须读取：
- `AGENTS.md`
- `prompts/37_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_PROMPT.md`
- `prompts/38_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_PROMPT.md`
- `reports/40_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_REPORT.md`
- `reports/41_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_REPORT.md`

复用：
- `runs/strategy_diagnostics/stage_f16/`
- `runs/strategy_diagnostics/stage_f15/`
- `runs/ppo_baseline/stage_f14_gradient_mitigation/`

不得重新训练 F14。

## Protected models

D0:
`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`

F14 V2 1.4M:
`16E32C12FBED9FB32051D526676EB60BB8C475E2A541B5C36E32C2CE3682F63F`

F14 C11 vanilla 1.4M:
`878B9E15C9ED427770F252F304A019E7FCCB5C124664CB84FCF5A2EF6FDF7EB8`

F14 C11 G1 1.4M:
`D4C0B35A061236CAC61F49C2FCE8FA4F50FD0862788D23801FA088BECA4CF3EF`

全部 READ-ONLY。

## Formal status

整个 F17：
- Official Champion = D0
- Formal Observation Baseline = V2
- C11 vanilla = research-only
- C11 G1 = research-only

不得 promotion。

# PART A — F16 REPRODUCTION

必须精确复现：
- Settler phase states = 1500
- Settler phase divergence states = 1067
- action category totals
- top_action_counts
- 100-state × 16-seed Settler counterfactual summary

至少复现：
- vanilla 17=1162, 19=1, 20=16
- G1 17=95, 19=361, 20=723
- V2 17=409, 19=47, 20=723

若不一致：
`STOP / F16_SETTLER_SIGNAL_REPRODUCTION_FAIL`

# PART B — ACTION-ID SEMANTIC RESOLUTION

必须从 action schema v3、legal-action encoder、Settler implementation 解析：
- action 16
- action 17
- action 19
- action 20
- action 113
- action 123

输出机器可审计 mapping：
| Action ID | Semantic action | Plantation/building type | Legality context |

禁止凭编号猜测。

若 action 17/19/20 无法稳定映射到具体 Settler decision semantics：
`STOP / F17_ACTION_SCHEMA_UNRESOLVED`

# PART C — LARGE SETTLER PUBLIC-STATE DATASET

收集：
`>=5000 unique public Settler-phase learner decision states`

来自 M3 / D0×3。

优选 8000。

要求：
- balanced seats
- >=96 seeds
- public-only
- deterministic manifest

每 state 至少保存：
- seed / episode / seat / round / governor relation
- visible plantation/quarry offer
- quarry supply
- learner island
- learner production buildings
- occupied production circles
- production diversity
- goods / coins / colonists / city spaces
- public buildings
- Hacienda/Hospice public status
- opponent public plantations/production/goods/economy
- Craftsman opportunity proxy
- Trader opportunity proxy
- Captain/shipping opportunity proxy
- endgame pressure

禁止 hidden plantation deck order / future draw / future RNG / secret VP / terminal leakage。

# PART D — FIXED-STATE SETTLER POLICY

对每 state、每模型 D0/V2/vanilla/G1 获取所有 legal Settler actions：
- logit
- probability
- rank
- top action
- top-2 gap
- entropy
- value

生成 confusion matrices：
- vanilla vs G1
- vanilla vs V2
- G1 vs V2
- D0 vs V2
- D0 vs vanilla
- D0 vs G1

重点检查 vanilla dominant plantation -> G1/V2 alternatives。

同时报告：
- top-action concentration
- Herfindahl-style concentration
- policy entropy
- effective number of Settler actions

分类：
`CLEAR_COLLAPSE / PARTIAL_COLLAPSE / NO_COLLAPSE`

# PART E — PLANTATION-CHOICE MECHANISM

如果 17/19/20 对应不同 plantation types，则对每 type 计算：
- current learner count
- occupied/usable production capacity
- missing production building
- surplus production building
- goods inventory
- production diversity
- marginal production activation
- trade value
- shipping value
- scarcity/competition proxy
- endgame island-fill effect

定义并审计：
- COMPLETES_PRODUCTION_CHAIN
- plantation redundancy
- production saturation
- unused corresponding building capacity

Factory proxy 必须遵守正式 payout：
- 2 types = 1
- 3 types = 2
- 4 types = 3
- 5 types = 5

# PART F — STRATIFICATION

按：
- round 1–3 / 4–6 / >=7
- seat 0/1/2/3
- governor / next-governor relation
- coins
- goods
- production diversity
- occupied capacity
- unused production buildings
- quarries
- city/staffing pressure
- opponent public production leader
- shipping threat
- trade threat
- Factory presence
- endgame pressure

分析 plantation-choice distribution。

# PART G — PRIMARY COUNTERFACTUALS

优先选：
`vanilla chooses dominant plantation while G1/V2 choose alternative`

目标：
`>=300 states`
优选 500。

每 state forced：
- vanilla chosen
- G1 chosen
- V2 chosen
- D0 chosen

去重。

如 legal alternatives 包含主要 plantation actions，尽量全部加入。

每 forced action：
`>=32 continuation seeds`
优选 64。

记录：
- first place
- terminal rank
- score margin
- VP
- coins
- goods
- rounds
- end reason
- production by good type if available
- total goods produced
- Trader income
- shipping VP
- Factory income

若 schema 不支持某字段，明确 unavailable，不虚构。

# PART H — ONE-ROUND FOLLOW-THROUGH

对 forced plantation 后追踪至少到下一完整 round：

- plantation 是否被 staffing
- 是否有对应 production building
- next Craftsman production
- next Trader sale opportunity
- next Captain shipment
- goods produced/sold/shipped
- public state quality

目标是建立：
`Settler choice -> production -> Craftsman -> Trader/Captain -> terminal outcome`

# PART I — CF-BEST SETTLER ACTION

按 sampled continuation mean 定义：
`CF_BEST_SETTLER_ACTION`

报告 agreement：
- D0
- V2
- vanilla
- G1

必须标记：
`sampled counterfactual diagnostic best action, not omniscient ground truth`

并用 1000 seed-cluster bootstrap 报告主要 paired deltas：
- first-place
- rank
- margin

# PART J — QUARRY / HOSPICE / HACIENDA

Quarry：
如 same-state quarry vs plantation disagreement >=100，做 counterfactual。

Hospice：
必须保持正式规则：
- Hospice staffed
- normal Settler plantation/quarry可获得 colonist
- Hacienda extra facedown plantation不获得 Hospice colonist

Hacienda：
若样本极少，仅 descriptive，不外推。

# PART K — SETTLER→CRAFTSMAN→TRADER/CAPTAIN CHAIN

Craftsman：
- goods produced by type
- total goods
- optional privilege bonus
- supply-limited production

Trader：
- eligibility
- good sold
- base price
- Small/Large Market
- Office
- trade income

Captain：
- legal shipment
- goods shipped
- shipping VP
- mandatory shipping
- post-cleanup retention

全部遵守已通过 F9 的正式规则。

# PART L — BUILDING INTERACTION

分析 learner 的 production buildings：
- small/large indigo
- small/large sugar
- tobacco
- coffee

检查 plantation choice 与 capacity 匹配。

若 staffed Factory：
分析 diversity 对 expected Factory payout 的影响。

若 trade relevant：
分析 Small Market / Large Market / Office。

# PART M — VALUE / LOGIT

对主要 plantation pairs 报告：
- logit margin
- probability margin

report 中必须显示语义名，而不只 action ID。

在 Settler divergence states 比较四模型 value vs continuation target：
- bias
- MAE
- RMSE
- Pearson
- Spearman

# PART N — RELATIONAL SENSITIVITY

对主要 plantation-choice logit difference 计算 C11：
- R2
- R3
- R4

比较 vanilla vs G1。

分类：
`CLEAR_GROUP_SEPARATION / PARTIAL / NO_CLEAR_SIGNAL`

不得恢复 generic gradient-conflict causal claim。

# PART O — INTERPRETABLE CLASSIFIER

训练 diagnostic-only：
- logistic regression 或 small decision tree

目标：
`vanilla chooses dominant plantation vs G1/V2 choose alternative`

只用 public engineered features。

报告：
- 5-fold CV
- balanced accuracy
- top coefficients/splits

# PART P — HYPOTHESES

至少评估：
- H1 VANILLA_SETTLER_ACTION_COLLAPSE
- H2 VANILLA_OVERSELECTS_ONE_PLANTATION_TYPE
- H3 G1_V2_BETTER_MATCH_PRODUCTION_CAPACITY
- H4 PRODUCTION_DIVERSITY_DRIVES_ALTERNATIVE_CHOICE
- H5 FACTORY_OR_TRADE_VALUE_DRIVES_ALTERNATIVE_CHOICE
- H6 SHIPPING_FLEXIBILITY_DRIVES_ALTERNATIVE_CHOICE
- H7 SETTLER_DIFFERENCE_EXPLAINS_PART_OF_M3_GAIN
- H8 SETTLER_SIGNAL_IS_ONLY_DOWNSTREAM_OF_ROLE_SELECTION
- H9 VALUE_MISCALIBRATION_DRIVES_SETTLER_CHOICE
- H10 RELATIONAL_SENSITIVITY_DRIVES_SETTLER_CHOICE

输出：
| Hypothesis | Evidence For | Evidence Against | Confidence |

Confidence 仅 HIGH / MEDIUM / LOW。
禁止 PROVEN CAUSE。

# PART Q — ROOT-CAUSE RANKING

输出 Top 3–5：
- mechanism
- support
- counterevidence
- confidence

# PART R — ROUTER

最终只能一个：
- `T1_SETTLER_TARGETED_INTERVENTION_DESIGN`
- `T2_PLANTATION_VALUE_REPRESENTATION_DIAGNOSTIC`
- `T3_SETTLER_CRAFTSMAN_CHAIN_DIAGNOSTIC`
- `T4_VALUE_CALIBRATION_SETTLER_DIAGNOSTIC`
- `T5_STOP_COMPACT_G1_LINE`
- `T6_MORE_EVIDENCE`

T1 只有当：
- vanilla Settler action collapse robust
- alternative plantation choices 在 counterfactual 中优于 vanilla dominant choice
- G1/V2 CF-best agreement materially higher than vanilla

T2：counterfactual robust，但当前 public features 无法解释 plantation value。

T3：主要效果通过 Craftsman→Trader/Captain chain 才显现，机制仍不够清楚。

T4：value error 强烈预测错误 plantation choice。

T5：divergence 大但 counterfactual outcome weak/inconsistent。

T6：关键 artifact 不足。

# PART S — NO UPDATE PROOF

必须证明：
- optimizer.step calls = 0
- parameter updates = 0
- new trained checkpoints = 0
- protected hashes unchanged

输出：
`NO_UPDATE_PROOF = PASS`

# PART T — VALIDATION

至少：
- `python -m pytest -q`
- `ruff check src tests scripts validation`
- `python -m compileall -q src scripts tests validation`
- `python -m mypy src`

以及：
- F16 Settler reproduction PASS
- action-schema mapping PASS
- public-state determinism PASS
- counterfactual determinism PASS
- one-round follow-through determinism PASS
- classifier determinism PASS
- public-info PASS
- protected SHA PASS
- same-process replay PASS
- cross-process replay PASS
- NO_UPDATE_PROOF PASS

# PART U — ARTIFACTS

建议：
`runs/strategy_diagnostics/stage_f17/`

子目录：
- reproduction/
- action_mapping/
- settler_states/
- policy/
- confusion/
- collapse/
- stratification/
- plantation_value/
- counterfactuals/
- one_round/
- craftsman/
- trader/
- captain/
- building_interaction/
- value/
- relational_sensitivity/
- classifier/
- evidence_matrix/
- router/

全部 ignored/local。

# PART V — REPORT

创建：
`reports/<max+1>_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_REPORT.md`

预计：
`reports/42_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_REPORT.md`

必须实际扫描 max+1。

报告至少：
- Executive Decision
- F16 Route Carry-Forward
- Protected Checkpoints
- F16 Settler Reproduction
- Action-ID Semantic Mapping
- Settler Public-State Dataset
- Settler Policy Distribution
- Action Concentration / Collapse
- Settler Confusion Matrices
- Round / Seat / Governor Stratification
- Economy Stratification
- Opponent Pressure
- Plantation-Specific Mechanism
- Production Completion / Redundancy
- Production Diversity
- Primary Plantation Counterfactuals
- CF-Best Settler Agreement
- One-Round Follow-Through
- Quarry / Hospice / Hacienda
- Settler→Craftsman Chain
- Trader Consequences
- Captain Consequences
- Production-Building Interaction
- Factory / Market / Office Interaction
- Value Calibration
- Plantation Logit Margins
- Relational Sensitivity
- Interpretable Classifier
- Evidence Matrix
- Root-Cause Ranking
- Settler Mechanism Status
- Next Route
- No-Update Proof
- Validation
- Git Handoff

# PART W — DEFAULTS

保持：
- Champion = D0
- Formal baseline = V2
- Network = 128-128
- Reward = terminal_rank
- Curriculum = fixed
- Opponent registry = fixed
- G1 = research-only

# PART X — GIT

从 F16 latest safe commit 创建：
`analysis/stage-f17-settler-followup-diagnostic`

建议 commits：
1. `feat: add Stage F17 Settler follow-up diagnostics`
2. `test: validate Settler mapping and counterfactual diagnostics`
3. `docs: record Stage F17 diagnostic report`

若确有 diagnostic tooling bug，可加 `fix:` commit，但不改规则/训练。

普通 push 一次。

若失败：
- 记录
- 保留 commits
- 不 force
- 不无限重试

# Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F17

Mode:
READ-ONLY SETTLER FOLLOW-UP DIAGNOSTIC

PPO training:
NO
Optimizer step:
NO
New checkpoint:
NO

Champion:
D0
Formal Observation Baseline:
V2

F16 REPRODUCTION
Settler states:
Settler divergence states:
Top action counts:
PASS / FAIL

ACTION MAPPING
16:
17:
19:
20:
113:
123:
Gate:
PASS / FAIL

SETTLER DATASET
States:
Seeds:
Seat balance:
Public info:

ACTION COLLAPSE
D0:
V2:
Vanilla:
G1:
Classification:

PRIMARY PLANTATION DIVERGENCE
Vanilla dominant choice:
G1 alternatives:
V2 alternatives:

PRODUCTION FIT
Vanilla:
G1:
V2:

COUNTERFACTUAL
States:
Seeds/action:
Vanilla choice:
G1 choice:
V2 choice:
Alternative plantation:

CF-BEST AGREEMENT
D0:
V2:
Vanilla:
G1:

ONE-ROUND FOLLOW-THROUGH
Production:
Craftsman:
Trader:
Captain:

SETTLER→CRAFTSMAN→TRADE/SHIP CHAIN
Signal:

QUARRY
Signal:

HOSPICE
Rule integrity:

HACIENDA
n:
Interpretation:

VALUE
Bias:
MAE:
RMSE:
Interpretation:

RELATIONAL SENSITIVITY
R2:
R3:
R4:
Signal:

CLASSIFIER
Balanced accuracy:
Top features:
1.
2.
3.
4.
5.

ROOT-CAUSE RANKING
1.
Confidence:
2.
Confidence:
3.
Confidence:

SETTLER MECHANISM
CONFIRMED / PARTIAL / WEAK / INCONCLUSIVE

NEXT ROUTE
T1_SETTLER_TARGETED_INTERVENTION_DESIGN
/
T2_PLANTATION_VALUE_REPRESENTATION_DIAGNOSTIC
/
T3_SETTLER_CRAFTSMAN_CHAIN_DIAGNOSTIC
/
T4_VALUE_CALIBRATION_SETTLER_DIAGNOSTIC
/
T5_STOP_COMPACT_G1_LINE
/
T6_MORE_EVIDENCE

NO_UPDATE_PROOF
PASS / FAIL

VALIDATION
pytest:
Ruff:
mypy:
compileall:
F16 reproduction:
Action mapping:
Counterfactual determinism:
One-round determinism:
Classifier determinism:
Public-info:
Protected SHA:
Same-process replay:
Cross-process replay:

Prompt:
prompts/39_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F17_SETTLER_FOLLOWUP_DIAGNOSTIC_REPORT.md
```

# Final Principle

F16 的最新信号不只是“G1 更喜欢 Builder、vanilla 更喜欢 Mayor”。

更具体的是：
- 进入 Settler phase 后，四个模型选择哪一种具体 plantation 的策略发生巨大分化；
- vanilla 的具体 plantation action 极度集中；
- G1/V2 更分散。

F17 要回答：
> 这种 plantation-choice divergence 是否是有价值的策略差异，还是只是 policy 表象？

只有通过 action semantic mapping + public-state stratification + forced plantation counterfactuals + Settler→Craftsman→Trader/Captain follow-through 建立证据链后，才值得设计 targeted intervention。

本阶段始终：
- Official Champion = D0
- Formal Observation Baseline = V2
