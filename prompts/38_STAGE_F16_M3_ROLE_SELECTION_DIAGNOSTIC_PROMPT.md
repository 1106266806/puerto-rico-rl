# 38_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_PROMPT.md

# Stage F.16 — M3 Role-Selection Diagnostic
## D0×3 Control Ecology × Role-Choice Mechanism × Settler/Builder/Mayor Attribution
## READ-ONLY DIAGNOSTIC — NO PPO TRAINING / NO OPTIMIZER STEP / NO NEW CHECKPOINT

## Mission

执行：

`Stage F16 — M3_ROLE_SELECTION_DIAGNOSTIC`

这是 F15 唯一路由：

`R3_M3_ROLE_SELECTION_DIAGNOSTIC`

F15 已确认：
- Champion = D0
- Formal Observation Baseline = V2
- G1 recommendation = MORE EVIDENCE
- Gradient-conflict hypothesis = WEAKENED
- NO_UPDATE_PROOF = PASS

关键 M3 signal：
- G1 vs vanilla top-1 mismatch = 0.5340
- symmetric KL mean ≈ 1.0945
- G1 vs vanilla first-place delta = +0.3975
- divergence taxonomy 高度集中 Settler / role selection / Builder
- vanilla 更 Mayor-heavy
- G1/V2 更 Builder-heavy

本阶段唯一目标：

> 解释 C11 vanilla 与 C11 G1 在 M3 / D0×3 中的 role-selection policy 为什么发生巨大分化，以及这些 role-choice differences 是否能解释 vanilla 的 M3 退化与 G1 的 M3 改善。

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
- role reward 修改
- role imitation
- role oversampling
- curriculum/reward/network/observation/opponent change
- role-specific auxiliary loss

允许：
- frozen policy inference
- public-state collection
- role-choice decomposition
- counterfactual continuation
- role-benefit analysis
- round/seat/economy stratification
- policy logits/probabilities
- critic/value analysis
- bootstrap
- simple interpretable classifier

## Authoritative inputs

必须读取：
- `AGENTS.md`
- `prompts/36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md`
- `prompts/37_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_PROMPT.md`
- `reports/39_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_REPORT.md`
- `reports/40_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_REPORT.md`

复用：
- `runs/ppo_baseline/stage_f14_gradient_mitigation/`
- `runs/strategy_diagnostics/stage_f15/`

必要时复用 F5/F12 diagnostics/counterfactual tooling。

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

整个 F16：
- Champion = D0
- Formal Observation Baseline = V2
- C11 vanilla = research-only
- C11 G1 = research-only

不得 promotion。

# PART A — F15 REPRODUCTION

必须精确复现：
- M3 top-1 mismatch G1 vs vanilla = 0.5340
- M3 role-choice public states = 431
- V2 role counts: Builder 281, Mayor 101, Prospector 40, Settler 9, Trader 0
- vanilla: Builder 159, Mayor 249, Prospector 0, Settler 12, Trader 11
- G1: Builder 320, Mayor 45, Prospector 48, Settler 9, Trader 9
- G1-vs-vanilla taxonomy roughly Settler 50.19%, role selection 39.33%, Builder 10.49%

若不一致：
`STOP / F15_ROLE_SIGNAL_REPRODUCTION_FAIL`

# PART B — LARGE M3 ROLE-STATE DATASET

收集：
`>=5000 unique public role-choice states`

来自 M3 / D0×3。

优选：
`8000–10000`

要求：
- balanced learner seats
- multi-seed
- public-info only
- deterministic manifest

每 state 至少保存：
- seed
- episode
- seat
- round
- governor
- role coins
- available roles
- money
- goods
- production capacity
- plantations
- buildings
- colonists
- public VP-visible fields only
- shipping state
- trade house
- ships
- public endgame pressure
- next-round seat relation
- public opponent economy summaries

禁止 secret VP / hidden deck / future RNG / future action / terminal leakage。

对每 state frozen inference：
- D0
- V2
- vanilla
- G1

保存每 role：
- masked logit
- probability
- rank
- top-role indicator
- top-2 gap
- entropy
- value

# PART C — ROLE CHOICE MATRIX

生成：
- V2 vs vanilla
- V2 vs G1
- vanilla vs G1
- D0 vs V2
- D0 vs vanilla
- D0 vs G1

完整 role confusion matrix。

重点：
- vanilla Mayor -> G1 Builder
- vanilla Mayor -> V2 Builder
- vanilla Builder -> G1 Builder
- V2 Builder -> G1 Builder

按 role 还要报告：
- mean probability delta
- median
- p10/p90
- calibration-style summary

重点 Builder / Mayor / Settler / Trader / Prospector / Craftsman / Captain。

# PART D — CONDITIONAL ROLE BEHAVIOR

按 round：
- early = 1–3
- mid = 4–6
- late = >=7

按 learner seat 0/1/2/3。

按 governor relation：
- is governor
- distance to governor
- next-round governor relation

按 economy：
- coins
- total goods
- production diversity
- occupied production capacity
- city-space pressure
- staffing pressure
- building economy

建议 low/medium/high quantile bins。

按 public opponent pressure：
- strongest opponent economy proxy
- learner-vs-leader public gap
- shipping threat
- trade threat
- building/endgame pressure

只用公开信息。

# PART E — BUILDER vs MAYOR PRIMARY CONTRAST

主分析对象：

`vanilla chooses Mayor while G1 chooses Builder`

以及：

`vanilla Mayor vs V2 Builder`

至少收集：
`>=500 such states`

如果不足，全部使用并报告实际 n。

Builder public proxies：
- affordable building count
- best affordable building cost
- privilege discount value
- building VP
- production/trade/shipping utility proxy
- large-building/endgame pressure
- city-space utilization

Mayor public proxies：
- unoccupied circles
- production activation potential
- building activation potential
- colonist scarcity
- colonist-ship supply
- staffing deficit

对 Builder/Mayor 都计算：
- learner immediate benefit
- strongest-opponent immediate benefit
- self-minus-opponent net benefit
- denial opportunity
- next-round control/handoff proxy

同时分析：
- Builder role coins
- Mayor role coins
- coin delta

# PART F — FORCED-ROLE COUNTERFACTUALS

从：
- vanilla Mayor / G1 Builder
- vanilla Mayor / V2 Builder

抽取：
`>=200 states`

优选 300。

每 state forced：
- Builder
- Mayor
- vanilla chosen role
- G1 chosen role
- V2 chosen role

去重。

每 role：
`>=32 continuation seeds`
优选 64。

记录：
- first place
- terminal rank
- score margin
- VP
- coins
- goods
- shipping VP if schema supports
- trade income if schema supports
- rounds
- end reason
- immediate post-role public state
- end-of-round public state if available

若字段不可用，明确 unavailable。

用 sampled branches 定义：
`CF_BEST_ROLE`

报告：
- D0 matches CF best %
- V2 matches CF best %
- vanilla matches CF best %
- G1 matches CF best %

必须标：
`counterfactual diagnostic best role, not omniscient ground truth`

# PART G — SETTLER DIVERGENCE

F15 taxonomy 中 Settler 很突出，因此区分：
1. role chosen = Settler
2. action inside Settler phase

不要混为一谈。

Settler sub-taxonomy：
- quarry vs plantation
- which plantation
- Hacienda
- Hospice
- pass
- resource expansion
- production completion
- island/endgame pressure

若主要是 Settler phase action quality：
选 >=100 states 做 forced-action continuation。

否则明确：
`Settler signal mostly downstream of role-selection divergence`

# PART H — BUILDER FOLLOW-THROUGH

若 G1/V2 更常 Builder，分析随后 Builder phase：
- build rate
- pass rate
- building choice
- cost
- VP
- production building
- purple building
- large building
- city-space pressure

比较：
- G1 Builder choices
- V2 Builder choices
- vanilla Builder choices
- D0 Builder choices

同一 fixed public Builder states。

回答：
> G1 的 M3 优势来自更常选 Builder，还是选了 Builder 后也更会 build？

# PART I — MAYOR FOLLOW-THROUGH

对 vanilla 更常 Mayor 的状态分析：
- colonist allocation
- production activation
- building activation
- idle colonists
- San Juan colonists
- staffing efficiency proxy

分析 Mayor opportunity cost：
- foregone Builder opportunity
- foregone shipping/trading pressure
- endgame delay/acceleration

基于 public counterfactual。

# PART J — VALUE / LOGIT DECOMPOSITION

在 role divergence states 比较：
- D0 value
- V2 value
- vanilla value
- G1 value
- value error vs continuation mean

重点报告：
`Builder logit - Mayor logit`
和
`Builder prob - Mayor prob`

按：
- model
- round
- seat
- economy bin
- opponent pressure

分层。

# PART K — RELATIONAL FEATURE SENSITIVITY

只做 frozen attribution。

对 Builder-vs-Mayor logit difference 计算 C11 relational sensitivity：
- R2
- R3
- R4

比较 vanilla vs G1。

目的：
> role shift 是否通过 relational coordinates 被表达？

不恢复 generic gradient-conflict claim。

# PART L — SIMPLE INTERPRETABLE CLASSIFIER

允许训练 diagnostic-only interpretable classifier，目标预测：

`G1 chooses Builder vs vanilla chooses Mayor`

输入只能 public engineered features。

推荐：
- logistic regression
- small decision tree

禁止 black-box deep model。

报告：
- cross-validated accuracy
- balanced accuracy
- top coefficients / splits

目标是解释，不是刷准确率。

# PART M — HYPOTHESES

至少评估：
- H1 VANILLA_OVERSELECTS_MAYOR
- H2 G1_BUILDER_SELECTION_DRIVES_M3_GAIN
- H3 V2_BUILDER_POLICY_IS_REFERENCE_PATTERN
- H4 ROLE_COIN_SENSITIVITY_EXPLAINS_SHIFT
- H5 STAFFING_PRESSURE_EXPLAINS_VANILLA_MAYOR
- H6 PUBLIC_OPPONENT_PRESSURE_EXPLAINS_G1_BUILDER
- H7 SETTLER_SIGNAL_IS_DOWNSTREAM_OF_ROLE_SELECTION
- H8 BUILDER_FOLLOW_THROUGH_QUALITY_MATTERS
- H9 CRITIC_VALUE_BIAS_DRIVES_ROLE_SELECTION
- H10 RELATIONAL_FEATURE_SENSITIVITY_DRIVES_ROLE_SHIFT

输出：
| Hypothesis | Evidence For | Evidence Against | Confidence |

Confidence 仅 HIGH / MEDIUM / LOW。

禁止 PROVEN CAUSE。

# PART N — ROOT-CAUSE RANKING

输出 Top 3–5：
- mechanism
- evidence
- counterevidence
- confidence

# PART O — NEXT ROUTER

最终只能选一个：
- `S1_ROLE_SELECTION_POLICY_DIAGNOSTIC_CONFIRMED`
- `S2_BUILDER_MAYOR_TARGETED_INTERVENTION_DESIGN`
- `S3_SETTLER_FOLLOWUP_DIAGNOSTIC`
- `S4_VALUE_CALIBRATION_ROLE_DIAGNOSTIC`
- `S5_RELATIONAL_ROLE_SENSITIVITY_DIAGNOSTIC`
- `S6_STOP_COMPACT_G1_LINE`
- `S7_MORE_EVIDENCE`

S2 只有当：
- Builder-vs-Mayor divergence robust
- counterfactual favors Builder in vanilla-Major/G1-Builder states
- G1/V2 match CF-best role substantially more often than vanilla

才允许。

S3：Settler divergence 主要来自 Settler phase action quality。

S4：value error 强烈关联错误 Mayor/Builder choice。

S5：R2/R3/R4 sensitivity 明确分离 G1/V2 与 vanilla，且 counterfactual 支持。

S6：role divergence 大，但没有稳定 actionable mechanism。

S7：关键 artifacts 不足。

# PART P — NO UPDATE PROOF

必须证明：
- optimizer.step calls = 0
- parameter updates = 0
- new trained checkpoints = 0
- protected hashes unchanged

输出：
`NO_UPDATE_PROOF = PASS`

# PART Q — VALIDATION

至少：
- `python -m pytest -q`
- `ruff check src tests scripts validation`
- `python -m compileall -q src scripts tests validation`
- `python -m mypy src`

以及：
- F15 role-signal reproduction PASS
- M3 role-state determinism PASS
- role probability inference determinism PASS
- counterfactual determinism PASS
- classifier fixed-seed determinism PASS
- public-info PASS
- protected SHA PASS
- same-process replay PASS
- cross-process replay PASS
- NO_UPDATE_PROOF PASS

# PART R — ARTIFACTS

建议：
`runs/strategy_diagnostics/stage_f16/`

子目录：
- reproduction/
- role_states/
- role_probabilities/
- confusion/
- stratification/
- builder_mayor/
- counterfactuals/
- settler/
- builder_followthrough/
- mayor_followthrough/
- value/
- relational_sensitivity/
- classifier/
- evidence_matrix/
- router/

全部 ignored/local。

# PART S — REPORT

创建：
`reports/<max+1>_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_REPORT.md`

预计：
`reports/41_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_REPORT.md`

必须实际扫描 max+1。

报告至少：
- Executive Decision
- F15 Route Carry-Forward
- Protected Checkpoints
- F15 Role-Signal Reproduction
- M3 Role-State Dataset
- Role Probability Matrix
- Role Confusion Matrices
- Round Stratification
- Seat Stratification
- Governor / Next-Round Position
- Economy Stratification
- Opponent Pressure
- Builder-vs-Mayor Primary Contrast
- Immediate Role-Benefit Proxies
- Opponent Benefit / Denial
- Role-Coin Sensitivity
- Builder-vs-Mayor Counterfactuals
- Counterfactual Best-Role Agreement
- Settler Divergence
- Settler Counterfactuals
- Builder Follow-Through
- Builder Action Quality
- Mayor Follow-Through
- Mayor Opportunity Cost
- Value Calibration on Role States
- Builder-vs-Mayor Logit Margin
- Relational Feature Sensitivity
- Interpretable Diagnostic Classifier
- Evidence Matrix
- Root-Cause Ranking
- Role-Selection Mechanism Status
- Next Route
- No-Update Proof
- Validation
- Git Handoff

# PART T — DEFAULTS

保持：
- Champion = D0
- Formal baseline = V2
- Network = 128-128
- Reward = terminal_rank
- Curriculum = fixed
- Opponent registry = fixed
- G1 = research-only

# PART U — GIT

从 F15 latest safe commit 创建：

`analysis/stage-f16-m3-role-selection-diagnostic`

建议 commits：
1. `feat: add Stage F16 M3 role-selection diagnostics`
2. `test: validate role-state and counterfactual diagnostics`
3. `docs: record Stage F16 diagnostic report`

若需要真实修复，可增加 `fix:` commit，但只限本阶段发现。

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

STAGE F16

Mode:
READ-ONLY M3 ROLE-SELECTION DIAGNOSTIC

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

F15 REPRODUCTION
M3 G1-vs-vanilla mismatch:
Role states:
Role counts:
PASS / FAIL

M3 ROLE DATASET
States:
Seeds:
Seat balance:
Public-info:

ROLE CONFUSION
Vanilla Mayor -> G1 Builder:
Vanilla Mayor -> V2 Builder:
V2 Builder -> G1 Builder:

ROLE PROBABILITY SHIFT
Builder:
Mayor:
Settler:
Trader:
Prospector:

STRATIFICATION
Early:
Mid:
Late:
Seat:
Governor relation:
Economy:
Opponent pressure:

BUILDER vs MAYOR
Primary divergence states:
Builder immediate-benefit proxy:
Mayor immediate-benefit proxy:
Opponent benefit:
Role coin effect:

COUNTERFACTUAL
States:
Seeds/role:
Builder result:
Mayor result:
G1-chosen result:
Vanilla-chosen result:
V2-chosen result:

CF-best agreement
D0:
V2:
Vanilla:
G1:

SETTLER
Role-choice driven:
YES / NO / MIXED
Settler-phase quality signal:
Counterfactual:

BUILDER FOLLOW-THROUGH
G1:
V2:
Vanilla:

MAYOR FOLLOW-THROUGH
Vanilla:
G1:
V2:

VALUE
Role-state MAE:
Builder-vs-Mayor value error:
Interpretation:

RELATIONAL SENSITIVITY
R2:
R3:
R4:
Signal:

INTERPRETABLE CLASSIFIER
Model:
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

ROLE-SELECTION MECHANISM
CONFIRMED / PARTIAL / WEAK / INCONCLUSIVE

NEXT ROUTE
S1_ROLE_SELECTION_POLICY_DIAGNOSTIC_CONFIRMED
/
S2_BUILDER_MAYOR_TARGETED_INTERVENTION_DESIGN
/
S3_SETTLER_FOLLOWUP_DIAGNOSTIC
/
S4_VALUE_CALIBRATION_ROLE_DIAGNOSTIC
/
S5_RELATIONAL_ROLE_SENSITIVITY_DIAGNOSTIC
/
S6_STOP_COMPACT_G1_LINE
/
S7_MORE_EVIDENCE

NO_UPDATE_PROOF
PASS / FAIL

VALIDATION
pytest:
Ruff:
mypy:
compileall:
F15 reproduction:
Role-state determinism:
Counterfactual determinism:
Classifier determinism:
Public-info:
Protected SHA:
Same-process replay:
Cross-process replay:

Prompt:
prompts/38_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F16_M3_ROLE_SELECTION_DIAGNOSTIC_REPORT.md
```

# Final Principle

F15 已经把 generic gradient-conflict hypothesis 降为 WEAKENED，同时最强的新证据集中在 M3 role-selection mechanism：

- vanilla 更 Mayor-heavy
- G1/V2 更 Builder-heavy

F16 要回答的核心问题是：

> 在哪些公开局面下 vanilla 偏向 Mayor，而 G1/V2 偏向 Builder；这种差异是否通过 counterfactual continuation 真正解释 M3 结果差距？

只有机制证据足够强，才值得设计下一次 targeted intervention。

本阶段始终：
- Official Champion = D0
- Formal Observation Baseline = V2
