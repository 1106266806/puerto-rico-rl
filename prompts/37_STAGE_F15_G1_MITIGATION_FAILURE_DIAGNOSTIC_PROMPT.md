# 37_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_PROMPT.md

# Stage F.15 — G1 Mitigation Failure Diagnostic
## Fallback Attribution × M3 Failure Attribution × Projected-vs-Fallback Drift × Gate-C Robustness
## READ-ONLY DIAGNOSTIC — NO PPO TRAINING / NO OPTIMIZER STEP / NO NEW CHECKPOINT

## Mission

执行：

`Stage F15 — GRADIENT_MITIGATION_FAIL_DIAGNOSTIC`

F14 正式结论：

- `NO_G1_CANDIDATE`
- `GRADIENT_MITIGATION_FAIL_DIAGNOSTIC`
- Gate A = FAIL
- Gate B = 仅 1.4M PASS
- Gate C = FAIL
- Formal holdout = SKIPPED
- Promotion = NONE
- Champion = D0
- Formal observation baseline = V2

F15 不再验证 G1 实现是否正确。F14 已证明 G1 数值实现、provenance、head preservation、runtime health、recovery、determinism 都通过。

F15 只回答四个问题：

1. 352 次 fallback 为什么发生，集中在哪里？
2. 为什么 C11 系列在 M3 / D0×3 上持续失败？
3. projection-heavy 与 fallback-heavy training windows 是否对应不同 policy/value drift？
4. 1.4M Gate C 的两个 mixed practical regressions 是稳健损失还是 milestone sample noise？

---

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
- +50k / +100k budget extension
- 提高 projection strength
- 修改 fallback rule
- symmetric PCGrad / CAGrad / GradNorm
- curriculum change
- reward change
- network change
- observation change
- opponent-registry change

允许：
- checkpoint loading
- frozen inference
- frozen backward
- training-log analysis
- counterfactual continuation
- expanded diagnostic evaluation
- policy/value drift analysis
- fallback/projection attribution
- bootstrap
- determinism/replay validation

---

## Authoritative inputs

必须读取：
- `AGENTS.md`
- `prompts/35_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_PROMPT.md`
- `prompts/36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md`
- `reports/38_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md`
- `reports/39_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_REPORT.md`

复用：
- `runs/ppo_baseline/stage_f14_gradient_mitigation/`
- `runs/strategy_diagnostics/stage_f12/`
- `runs/strategy_diagnostics/stage_f13/`

不得重新训练 F14。

---

## Formal status

整个 F15 始终：
- Official Champion = D0
- Formal Observation Baseline = V2
- F14 V2 rerun = control/reference
- F14 C11 vanilla = research-only
- F14 C11 G1 = research-only

禁止 promotion。

---

## Protected checkpoints

F14 final checkpoints：

Arm A / V2 1.4M:
`16E32C12FBED9FB32051D526676EB60BB8C475E2A541B5C36E32C2CE3682F63F`

Arm B / C11 vanilla 1.4M:
`878B9E15C9ED427770F252F304A019E7FCCB5C124664CB84FCF5A2EF6FDF7EB8`

Arm C / C11 G1 1.4M:
`D4C0B35A061236CAC61F49C2FCE8FA4F50FD0862788D23801FA088BECA4CF3EF`

D0:
`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`

全部 READ-ONLY。

---

## F14 reproduction gate

先精确复现：

- G1 projection rows = 218
- G1 fallback rows = 352
- head mismatch = 0
- mixed retention mean ≈ 0.9866
- mixed retention min ≈ 0.7132
- distortion mean ≈ 0.0562
- Gate A = FAIL
- Gate B = PASS only at 1.4M
- Gate C = FAIL

1.4M：
- Gate A FAIL due M3
- Gate B PASS，mixed 6/6，NEW 3/3
- Gate C FAIL，2 mixed practical regressions vs C11 vanilla

若不一致：
`STOP / F14_DIAGNOSTIC_REPRODUCTION_FAIL`

---

# PART A — FALLBACK ATTRIBUTION

## Fallback reason taxonomy

把 Arm C 的 G1 diagnostic/update events 分类：

- `FALLBACK_CONTROL_EMPTY`
- `FALLBACK_MIXED_EMPTY`
- `FALLBACK_BOTH_EMPTY`
- `FALLBACK_OTHER`
- `PROJECTED_CONFLICT`
- `NO_PROJECTION_ALIGNED`

如果现有日志不足，允许 deterministic replay/frozen reconstruction。
禁止重新训练。

## Fallback timing

按训练区间：
- 1.300–1.325M
- 1.325–1.350M
- 1.350–1.375M
- 1.375–1.400M

分别报告：
- fallback count/fraction
- projection count/fraction
- aligned-no-projection count/fraction

## Fallback provenance

按 native bucket：
- ANCHOR_HISTORICAL
- STRATEGIC_DUAL
- MIXED_STRATEGIC_EXPERT
- EXPERT_CONTROL
- CONVERSION_CHALLENGE

报告 fallback 来源。

不得重新按 composition 猜 bucket。

## Fallback context

如果 artifacts 支持，继续按：
- learner seat
- role/phase
- round
- source composition

分层。

## Fallback-window association

比较 fallback-heavy 与 projection-heavy windows 后的：
- M3 fixed-state policy KL
- mixed fixed-state policy KL
- value drift
- entropy
- role-choice drift

只作 descriptive association。

---

# PART B — EXPANDED M3 DIAGNOSTIC

## Expanded M3

M3 = D0×3。

比较：
- F14 V2 1.4M
- F14 C11 vanilla 1.4M
- F14 C11 G1 1.4M
- D0

目标：
`>=2000 games/model`

若算力允许：
`4000 games/model`

必须 balanced seats。

标签：
`EXPANDED M3 DIAGNOSTIC — NOT FORMAL HOLDOUT`

## M3 bootstrap

使用：
`1000 seed-clustered bootstrap replicates`

报告：
- first-place
- mean rank
- score margin
- VP
- 95% CI

## M3 public-state bundle

收集：
`>=1000 unique learner public decision states`

同一状态 frozen inference：
- V2
- C11 vanilla
- C11 G1
- D0

## M3 policy divergence

报告：
- top-1 mismatch
- KL
- entropy
- top-1 probability
- top-2 gap
- value delta

重点：
- G1 vs vanilla
- G1 vs V2
- vanilla vs V2

## M3 action taxonomy

分类：
- role selection
- Settler
- Mayor
- Builder
- Craftsman
- Trader
- Captain
- Prospector
- production expansion
- trade income
- shipping conversion
- endgame acceleration
- endgame delay
- threat targeting
- next-round control
- role denial
- building economy
- colonist allocation
- goods conservation

输出 top-10 divergence categories + share。

## M3 role-choice audit

比较：
- role frequencies
- conditional role probabilities
- round-conditioned role choice
- seat-conditioned role choice
- economy-state-conditioned role choice

重点检查 F12 中出现过明显迁移的 Builder / Mayor / Settler / Trader / Prospector。

## M3 counterfactuals

选取：
`>=100 M3 divergence states`

优选 200。

比较：
- V2 action
- C11 vanilla action
- C11 G1 action

每 action：
`>=32 continuation seeds`

成本高时最低 16。

指标：
- terminal rank
- score margin
- VP
- trading income
- shipping VP
- rounds
- end reason

必须明确：
`diagnostic counterfactual, not formal causal proof`

---

# PART C — PROJECTED VS FALLBACK UPDATE DRIFT

## Window classification

将 Arm C update/window 按已有日志分类：
- PROJECTED
- FALLBACK
- ALIGNED_NO_PROJECTION

不得猜测。

## Temporal resolution audit

先检查现有 F14 artifacts 能支持多细粒度：
- update-level
- window-level
- milestone-level

若不足以支持 projected-vs-fallback temporal attribution：

输出：
`INSUFFICIENT_TEMPORAL_RESOLUTION`

不要伪造中间 checkpoint。

## Drift metrics

在可支持的最细粒度上比较：
- policy KL on fixed M3 states
- policy KL on fixed mixed states
- value drift
- role-choice drift
- entropy

回答：
- projection-heavy windows 是否更保护 M3？
- projection-heavy windows 是否更容易损伤 Gate C mixed cells？

## Gradient association

将已有：
- projection norm
- cosine before
- mixed retention
- distortion

与随后：
- M3 policy drift
- mixed policy drift

做 descriptive correlation。

禁止因果表述。

---

# PART D — GATE C ROBUSTNESS

## Identify exact failed cells

从 F14 1.4M Gate C artifact 精确读取：

`exactly which 2 M7–M12 cells regressed vs vanilla`

禁止根据摘要猜测。

## Expanded Gate-C cells

对这两个 cells：

C11 G1 1.4M vs C11 vanilla 1.4M

至少：
`2000 games/model/cell`

优选：
`4000`

paired seeds / balanced seats。

## Gate-C bootstrap

每 cell：
`1000 seed-clustered bootstrap reps`

报告：
- first-place delta
- mean-rank delta
- score-margin delta
- 95% CI

## Robustness classification

每 cell 只能：

- `ROBUST_REGRESSION`
- `LIKELY_REGRESSION`
- `INCONCLUSIVE`
- `NO_REGRESSION`

建议：
- ROBUST_REGRESSION = practical threshold crossed + CI supports harmful direction
- LIKELY_REGRESSION = point estimate practical regression but CI overlaps neutral
- INCONCLUSIVE = mixed/small
- NO_REGRESSION = expanded estimate no longer practically regressive

## Full mixed context

为避免只盯两个失败 cell，对 M7–M12 全部再做统一复核：

`>=1000 games/model/cell`

报告六 cell pattern。

---

# PART E — CRITIC / VALUE

## M3 critic calibration

对 V2 / vanilla / G1：

报告：
- bias
- MAE
- RMSE
- Pearson
- Spearman

## Failed mixed-cell critic calibration

对 Gate C 的两个 failed cells 同样报告。

## Interpretation

只允许：
- POLICY_DOMINANT
- CRITIC_DOMINANT
- BOTH
- NO_CLEAR_SIGNAL

不得写 proven cause。

---

# PART F — INTERVENTION DENSITY

## Projection density

定义：

`projection_density = projection opportunities actually projected / eligible opportunities`

报告：
- overall
- per milestone interval

## Intervention magnitude

报告：
- mean projection norm
- median projection norm
- mean distortion
- mean negative cosine corrected
- mixed retention distribution

## Classification

只能：
- INTERVENTION_DENSITY_LOW
- INTERVENTION_DENSITY_MODERATE
- INTERVENTION_DENSITY_HIGH

不得直接写 low density caused failure。

---

# PART G — HYPOTHESIS MATRIX

至少评估：

- H1 `G1_INTERVENTION_DENSITY_TOO_LOW`
- H2 `FALLBACK_PATTERN_BIASES_CONTROL_RETENTION`
- H3 `M3_FAILURE_IS_NOT_GRADIENT_CONFLICT_DRIVEN`
- H4 `G1_PROTECTS_CONTROL_BUT_COSTS_MIXED`
- H5 `G1_HAS_NO_MEANINGFUL_POLICY_LEVEL_EFFECT`
- H6 `GATE_C_FAILURE_IS_SAMPLING_NOISE`
- H7 `ROLE_SELECTION_DRIFT_DRIVES_M3`
- H8 `CRITIC_DRIFT_DRIVES_M3`

输出：

| Hypothesis | Evidence For | Evidence Against | Confidence |

Confidence 只能：
- HIGH
- MEDIUM
- LOW

禁止 `PROVEN CAUSE`。

---

# PART H — ROOT-CAUSE RANKING

最终至少列 Top 3：

1.
2.
3.

每个给：
- evidence
- counterevidence
- confidence

---

# PART I — NEXT ROUTER

最终只能选择一个：

- `R1_STOP_G1_LINE`
- `R2_G1_DENSITY_DESIGN`
- `R3_M3_ROLE_SELECTION_DIAGNOSTIC`
- `R4_M3_CRITIC_DIAGNOSTIC`
- `R5_GATE_C_REEVALUATION_ONLY`
- `R6_GRADIENT_CONFLICT_HYPOTHESIS_REJECTED`
- `R7_MORE_EVIDENCE`

路由规则：

### R1_STOP_G1_LINE
若：
- G1 effect weak/inconsistent
- Gate C regression robust
- M3 not improved
- no actionable mechanism

### R2_G1_DENSITY_DESIGN
只有：
- fallback/density clearly limits intervention
- projected windows consistently protect control
- mixed harm not robust

### R3_M3_ROLE_SELECTION_DIAGNOSTIC
若：
- M3 divergence 高度集中 role selection
- counterfactual 支持

### R4_M3_CRITIC_DIAGNOSTIC
若：
- critic degradation strongly aligns with M3 failure

### R5_GATE_C_REEVALUATION_ONLY
若：
- expanded Gate C 两 cell regression 消失
- 但 M3 mechanism 仍不明确

### R6_GRADIENT_CONFLICT_HYPOTHESIS_REJECTED
若：
- projection 数值有效
- 但无 control/policy benefit
- 且 density/fallback 不能解释

### R7_MORE_EVIDENCE
仅 artifacts 不足时。

---

# PART J — NO UPDATE PROOF

必须证明：

- optimizer.step calls = 0
- parameter updates = 0
- new trained checkpoint = 0
- protected hashes unchanged

输出：
`NO_UPDATE_PROOF = PASS`

---

# PART K — VALIDATION

至少：

`python -m pytest -q`

`ruff check src tests scripts validation`

`python -m compileall -q src scripts tests validation`

`python -m mypy src`

以及：
- F14 reproduction PASS
- expanded M3 determinism PASS
- Gate-C determinism PASS
- counterfactual determinism PASS
- public-info PASS
- protected SHA PASS
- same-process replay PASS
- cross-process replay PASS
- NO_UPDATE_PROOF PASS

---

# PART L — ARTIFACTS

建议：

`runs/strategy_diagnostics/stage_f15/`

子目录：
- reproduction/
- fallback/
- m3_expanded/
- m3_states/
- m3_policy/
- m3_taxonomy/
- m3_counterfactuals/
- update_drift/
- gate_c_expanded/
- critic/
- intervention_density/
- evidence_matrix/
- router/

全部 ignored/local。

---

# PART M — REPORT

创建：

`reports/<max+1>_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_REPORT.md`

预计：

`reports/40_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_REPORT.md`

必须实际扫描 max+1。

报告至少：
- Executive Decision
- F14 Reproduction
- Protected Checkpoints
- Fallback Attribution
- Fallback Timing
- Fallback Provenance
- M3 Expanded Diagnostic
- M3 Policy Divergence
- M3 Action Taxonomy
- M3 Role-Choice Audit
- M3 Counterfactuals
- Projected vs Fallback Drift
- Temporal Resolution Limits
- Gradient-Direction Association
- Gate C Failed Cells
- Gate C Expanded Evaluation
- Gate C Bootstrap
- Full Mixed Context
- M3 Critic Calibration
- Mixed Critic Calibration
- Policy-vs-Critic Interpretation
- Intervention Density
- Intervention Magnitude
- Evidence Matrix
- Root-Cause Ranking
- G1 Recommendation
- Gradient-Conflict Hypothesis Status
- Next Route
- No-Update Proof
- Validation
- Git Handoff

---

# PART N — DEFAULTS

默认继续：

- Champion = KEEP D0
- Formal baseline = KEEP V2
- Network = KEEP 128-128
- Reward = KEEP terminal_rank
- Curriculum = KEEP FIXED
- Opponent registry = KEEP FIXED

只有诊断证据足够时，才推荐未来新实验。

---

# PART O — GIT

从 F14 latest safe commit 创建：

`analysis/stage-f15-g1-mitigation-failure-diagnostic`

建议 commits：
1. `feat: add Stage F15 G1 failure diagnostics`
2. `test: validate fallback M3 and Gate-C diagnostics`
3. `docs: record Stage F15 diagnostic report`

禁止：
- merge main
- tag
- force push
- reset/rebase
- 删除历史 prompts

普通 push 一次。
失败则记录，不重复暴力重试。

---

# Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F15

Mode:
READ-ONLY DIAGNOSTIC

PPO training:
NO

Optimizer step:
NO

New trained checkpoint:
NO

Champion:
D0

Formal Observation Baseline:
V2

F14 REPRODUCTION

Projection rows:
218

Fallback rows:
352

Gate A:
FAIL

Gate B @1.4M:
PASS

Gate C:
FAIL

Reproduction:
PASS / FAIL

FALLBACK

CONTROL empty:
...

MIXED empty:
...

BOTH empty:
...

OTHER:
...

Projection fraction:
...

Fallback fraction:
...

Density:
LOW / MODERATE / HIGH

M3 EXPANDED

Games/model:
...

V2:
first:
rank:
margin:

C11 vanilla:
...

C11 G1:
...

D0:
...

G1 vs vanilla CI:
...

G1 vs V2 CI:
...

M3 POLICY

G1-vs-vanilla mismatch:
...

G1-vs-V2 mismatch:
...

KL:
...

M3 TAXONOMY

1.
2.
3.

M3 COUNTERFACTUAL

States:
...

Continuations/action:
...

Result:
...

PROJECTED VS FALLBACK DRIFT

M3:
...

Mixed:
...

Temporal resolution:
SUFFICIENT / INSUFFICIENT

GATE C

Failed cells:
1.
2.

Expanded games/cell:
...

Cell 1:
ROBUST_REGRESSION / LIKELY_REGRESSION / INCONCLUSIVE / NO_REGRESSION

Cell 2:
...

Full mixed pattern:
...

CRITIC

M3:
...

Failed mixed cells:
...

Interpretation:
POLICY_DOMINANT / CRITIC_DOMINANT / BOTH / NO_CLEAR_SIGNAL

INTERVENTION DENSITY

Projection density:
...

Mean projection norm:
...

Mean distortion:
...

Classification:
LOW / MODERATE / HIGH

ROOT-CAUSE RANKING

1.
Confidence:

2.
Confidence:

3.
Confidence:

G1 RECOMMENDATION

CONTINUE DESIGN
/
STOP G1 LINE
/
MORE EVIDENCE

GRADIENT-CONFLICT HYPOTHESIS

SUPPORTED
/
WEAKENED
/
REJECTED
/
INCONCLUSIVE

NEXT ROUTE

R1_STOP_G1_LINE
/
R2_G1_DENSITY_DESIGN
/
R3_M3_ROLE_SELECTION_DIAGNOSTIC
/
R4_M3_CRITIC_DIAGNOSTIC
/
R5_GATE_C_REEVALUATION_ONLY
/
R6_GRADIENT_CONFLICT_HYPOTHESIS_REJECTED
/
R7_MORE_EVIDENCE

NO_UPDATE_PROOF

PASS / FAIL

VALIDATION

pytest:
Ruff:
mypy:
compileall:
F14 reproduction:
Expanded M3 determinism:
Gate-C determinism:
Counterfactual determinism:
Public-info:
Protected SHA:
Same-process replay:
Cross-process replay:

Prompt:
prompts/37_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F15_G1_MITIGATION_FAILURE_DIAGNOSTIC_REPORT.md
```

---

# Final Principle

F14 已证明：

`G1 works numerically but did not earn policy-level admission`

因此 F15 不允许继续凭感觉调 G1。

必须先区分：

- fallback / intervention density 问题
- M3 mechanism 与 gradient conflict 无关
- G1 带来真实 mixed trade-off
- Gate C 只是 milestone sampling noise

只有完成这四项归因后，才决定：
- 是否继续 gradient mitigation
- 是否转向 M3-specific diagnostic
- 或正式停止 G1 / gradient-conflict line

本阶段始终：
- Official Champion = D0
- Formal Observation Baseline = V2
