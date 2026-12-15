# 36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md

# Stage F.14 — C11 Gradient Conflict Mitigation Controlled PPO Execution
## Three-Arm Paired PPO: V2 Rerun vs C11 Vanilla vs C11+G1
## FORMAL TRAINING AUTHORIZED UNDER LOCKED F13 CONTRACT

## Mission

执行：

`Stage F14 — C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION`

前置条件：

`reports/38_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md`

必须明确给出：

`READY_FOR_F14_EXECUTION`

否则：

`STOP / F14_NOT_AUTHORIZED`

本阶段首次授权：
- PPO training = YES
- optimizer.step = YES
- new checkpoints = YES

核心因果问题：

> 在完全相同的 C11 observation、network、reward、curriculum、opponents、parent、budget、seed 与 evaluation protocol 下，仅改变 shared-trunk gradient composition，G1 是否能提高 control retention，同时保留 C11 的 mixed-ecology 优势？

---

## Authoritative inputs

必须读取：
- `AGENTS.md`
- `prompts/32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md`
- `prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md`
- `prompts/34_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_PROMPT.md`
- `prompts/35_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_PROMPT.md`
- `reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md`
- `reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md`
- `reports/37_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_REPORT.md`
- `reports/38_STAGE_F13_FULL_BLOCKER_RESOLUTION_AND_MITIGATION_DESIGN_REPORT.md`

并复用 F4/F10 scheduler、F13 provenance metadata、G1 contract、F11/F13 evaluator/recovery tooling。

---

## Formal status before training

开始前：
- Official Champion = D0
- Formal Observation Baseline = V2
- C11 vanilla = research arm
- C11 G1 = not yet formally trained

训练过程中不得提前修改 champion。

---

## Protected parent

D0：
`runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt`

SHA-256：
`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`

READ-ONLY。

F11 historical V2/C11 milestones 保留为 read-only references。

F13 已决定：

`V2 = RERUN_V2`

不得把 V2 rerun 省略。

---

## Arms

### Arm A — V2 rerun
- representation = Formal V2
- input = 447
- parent = D0 @1.3M

### Arm B — C11 vanilla
- representation = C11 groupwise compact
- input = 462
- mitigation = NONE
- parent = D0 @1.3M

### Arm C — C11 G1
- representation = C11 groupwise compact
- input = 462
- mitigation = `G1_ASYMMETRIC_TRUNK_CONFLICT_PROJECTION`
- parent = D0 @1.3M

Arm B 与 Arm C 唯一允许差异：
`shared-trunk gradient projection`

以下必须相同：
- parent
- optimizer transfer
- architecture
- observation/PCA
- reward
- PPO hyperparameters
- curriculum
- opponent registry
- budget
- seeds
- seat formula
- checkpoint cadence
- evaluation protocol

否则：
`STOP / F14_CAUSAL_CONTRACT_BROKEN`

---

## Provenance contract

沿用 F13：

`CONTROL_RETENTION_SET = ANCHOR_HISTORICAL + STRATEGIC_DUAL + EXPERT_CONTROL`

`MIXED_SET = MIXED_STRATEGIC_EXPERT`

`OTHER_SET = CONVERSION_CHALLENGE`

归属依据：
`SOURCE_BUCKET_PROVENANCE`

禁止 composition reverse inference、double counting、post-hoc relabeling。

---

## G1 contract

仅作用 shared trunk：

```text
if dot(g_m, g_c) >= 0:
    g_m_proj = g_m
else:
    g_m_proj =
        g_m
        - dot(g_m,g_c)/(||g_c||^2 + 1e-12) * g_c
```

最终 trunk gradient 按真实 sample mass 加权。

Policy head = vanilla。
Value head = vanilla。

禁止：
- extra regularization
- extra control weighting
- extra clipping
- cross-update gradient cache

若 CONTROL 或 MIXED 为空：
`fallback to vanilla PPO for that update`

记录：
- fallback_update_count
- fallback_update_fraction

---

## Optimizer / clipping

保持 F13 锁定：
- same Adam
- same lr/betas/eps/weight decay
- same D0 optimizer-state transfer

顺序：
`backward/decomposition -> G1 projection -> existing grad clipping -> optimizer.step`

AMP 当前关闭，继续关闭。

---

## Preflight gates

训练前必须通过：
- F9 rules carry-forward
- no rules code drift
- public-info boundary unchanged
- C11/PCA unchanged
- D0/reference hashes unchanged
- opponent registry unchanged
- F13 G1 unit/contract tests PASS

若 rules code changed：
`STOP / RULE_GATE_STALE`

若 public-info drift：
`STOP / PUBLIC_INFO_GATE_FAIL`

若 hash mismatch：
`STOP / PROTECTED_HASH_MISMATCH`

---

## Git

从 F13 latest safe commit 创建：

`train/stage-f14-c11-gradient-conflict-mitigation`

禁止 merge main / tag / force push / reset / rebase / 删除历史 prompts。

---

# Smoke

顺序：
`A -> B -> C`

每 arm：
`4096 env steps`

全部从 fresh D0 开始。

Smoke 完成后：
`discard smoke weights`

正式训练重新从 D0。

Smoke 必须：
- finite loss/gradients
- NaN=0
- Inf=0
- illegal=0
- empty-mask=0
- update count >0
- exact step accounting

Arm C 额外：
- provenance present
- G1 metrics finite
- head-gradient mismatch=0
- fallback count recorded

任一失败：
`STOP / F14_SMOKE_FAIL`

至少 Arm B/C 做 save/reload recovery：
- model
- optimizer
- global step
- RNG
- scheduler
- collector
- provenance
- G1 counters

失败：
`STOP / F14_RECOVERY_FAIL`

---

# Formal training

顺序：
`A -> B -> C`

每 arm：
`1.300M -> 1.400M`

严格：
`+100,000 env steps`

不得延长。

Milestones：
- 1.325M
- 1.350M
- 1.375M
- 1.400M

建议 run root：

`runs/ppo_baseline/stage_f14_gradient_mitigation/`

子目录：
- `arm_a_v2`
- `arm_b_c11_vanilla`
- `arm_c_c11_g1`
- `evaluations`
- `formal_holdout`
- `diagnostics`
- `recovery`
- `determinism`

大型 runs/checkpoints ignored/local。

---

## Seeds / pairing

使用 F13 锁定 namespace：
- F14_TRAIN
- F14_PAIRED
- F14_MILESTONE
- F14_HOLDOUT
- F14_RECOVERY
- F14_DETERMINISM
- F14_BOOTSTRAP
- F14_FIXED_PREFIX

Arm A/B/C 同 index 必须尽可能 paired：
- same seed
- same scheduler bucket draw
- same composition draw
- same learner seat formula

learner seat：
`episode_id % 4`

---

## Sample accounting

每 arm 报告五 bucket：
- ANCHOR_HISTORICAL
- STRATEGIC_DUAL
- MIXED_STRATEGIC_EXPERT
- EXPERT_CONTROL
- CONVERSION_CHALLENGE

记录 count/share/floor。

Arm C 额外：
- CONTROL rows
- MIXED rows
- OTHER rows
- conflict update count
- projection update count
- fallback count

---

## G1 runtime diagnostics

每 update 或固定窗口记录：
- cosine before
- dot before
- cosine after
- dot after
- projection norm
- mixed retention
- final-gradient distortion
- fallback flag

至少 milestone 汇总 mean/median/p10/p90/min/max。

---

## Runtime safety

若出现：
- NaN/Inf
- illegal action
- empty mask
- provenance missing
- head gradient mismatch
- parameter partition mismatch
- recovery failure
- determinism failure
- checkpoint corruption

立即：
`STOP / F14_TRAINING_SAFETY_FAIL`

若 Arm C 中：
`>25% projection updates have mixed_retention < 0.25`

则：
`STOP / MIXED_SIGNAL_COLLAPSE`

若：
`>25% projection updates have distortion > 1.0`

则：
`STOP / AGGRESSIVE_INTERVENTION_RUNTIME`

---

# Milestone evaluation

每 milestone 运行完整 M1–M13：

- M1 RRR
- M2 SSS
- M3 D0×3
- M4 ABC
- M5 OLD+D0+A
- M6 NEW+D0+A
- M7 OLD+SLD+QB
- M8 NEW+SLD+QB
- M9 OLD+QB+HHE
- M10 NEW+QB+HHE
- M11 OLD+SLD+HHE
- M12 NEW+SLD+HHE
- M13 SLD+QB+HHE

每 milestone 至少比较：
1. G1 vs C11 vanilla
2. G1 vs V2
3. C11 vanilla vs V2
4. V2 vs D0 diagnostic

不得用 D0 comparison 替代 matched comparisons。

---

## Practical thresholds

non-regression：
- first-place >= -0.03
- avg-rank improvement >= -0.10
- score-margin >= -1.5

practical improvement：
- first-place >= +0.03
or
- avg-rank improvement >= +0.10
or
- score-margin >= +1.5

---

# Gate A — Control retention vs V2

G1 在：
- M1
- M2
- M3
- M4
- M13

全部 non-regressive。

特别单列 M2/M3/M13。

---

# Gate B — Mixed preservation vs V2

M7–M12：
- >=4/6 practical improvements
- remaining non-regressive

NEW：
- M8/M10/M12 >=2/3 improvements

---

# Gate C — G1 vs vanilla C11

这是 F14 核心因果 gate。

Control：
- aggregate control outcome non-regressive
- M2/M3/M13 不允许 broad regression

Mixed：
- 最多 1 个 M7–M12 cell practical regression
- aggregate mixed avg-rank regression <=0.10

---

## Representation admission

某 milestone 只有同时：
- Gate A PASS
- Gate B PASS
- Gate C PASS
- health PASS
- accounting PASS
- recovery PASS
- determinism PASS
- public-info PASS
- rules PASS

才：
`MITIGATION_REPRESENTATION_PASS`

若多个 milestone PASS，选择唯一 best approved milestone，排序：
1. control retention
2. mixed performance
3. G1-vs-vanilla strength
4. tighter uncertainty
5. later milestone only as tie-break

禁止 single-cell/metric cherry-pick。

若无 milestone PASS：
- `NO_G1_CANDIDATE`
- formal holdout = SKIPPED
- next = `GRADIENT_MITIGATION_FAIL_DIAGNOSTIC`
- 不追加训练

---

# Formal holdout

只有 `MITIGATION_REPRESENTATION_PASS` 才运行。

Models：
- selected G1
- step-matched C11 vanilla
- step-matched V2
- fresh D0

Games：
`4000 games/model`

Seats：
`1000 per seat`

Bootstrap：
`1000 seed-clustered replicates`

完整 H1–H13。

---

## Formal representation vs V2

- H7–H12 >=4/6 improvements
- remaining non-regressive
- NEW H8/H10/H12 >=2/3
- controls H1/H2/H3/H4/H13 non-regressive
- H5/H6 retained and reported

---

## Formal mitigation vs vanilla

G1 必须：
- control aggregate non-regressive
- mixed aggregate non-regressive
- 至少一个主要维度 practical improvement：
  - first-place
  - avg rank
  - score margin

若仅等价：
`MITIGATION_NO_GAIN`

不 promotion。

---

## Absolute strength vs D0

仅在 formal representation + mitigation gate PASS 后执行/判定。

不得用 milestone D0 诊断替代。

---

## Promotion eligibility

只有全部：
- formal representation PASS
- mitigation-vs-vanilla PASS
- absolute strength PASS
- health PASS
- recovery PASS
- determinism PASS
- public-info PASS
- rule gate PASS

才：
`PROMOTION_ELIGIBLE`

即使 eligible：
只报告 `PROMOTION_RECOMMENDED`

不得自动：
- merge main
- tag
- overwrite champion
- delete D0

用户另行决定。

---

# Fixed-prefix diagnostics

最终 selected checkpoint：
>=50 public states

比较：
- D0
- V2
- C11 vanilla
- C11 G1

记录：
- top action
- mismatch
- KL
- value

确认无 forbidden fields。

---

# Recovery / determinism

每 formal arm：
save -> reload -> deterministic continuation

覆盖：
- model
- optimizer
- global step
- RNG
- collector
- scheduler
- provenance
- G1 counters

必须：
- same-process resume PASS
- cross-process replay PASS
- paired scheduler digest PASS

Arm C 额外：
- projection-stat digest PASS

---

# Public information audit

禁止：
- secret VP
- hidden plantation order
- future RNG
- hidden deck
- future role/action
- terminal outcome leakage

---

# Validation

至少：

`python -m pytest -q`

`ruff check src tests scripts validation`

`python -m compileall -q src scripts tests validation`

`python -m mypy src`

以及：
- rules carry-forward PASS
- protected SHA PASS
- public-info PASS
- provenance PASS
- G1 integration tests PASS
- smoke PASS
- recovery PASS
- determinism PASS
- sample accounting PASS
- milestone evaluation PASS
- formal-trigger correctness PASS

---

# Report

创建：

`reports/<max+1>_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_REPORT.md`

预计：

`reports/39_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_REPORT.md`

必须实际扫描 max+1。

至少包含：
- Executive Decision
- F13 Authorization
- Rules/Public-info Gate
- Protected Parent
- Arm Definitions
- Smoke
- Recovery
- Training Health
- Sample/Provenance Accounting
- G1 Runtime Diagnostics
- Arm A/B/C Training
- Checkpoint Hashes
- Milestone Evaluations
- G1 vs Vanilla
- G1 vs V2
- Vanilla vs V2
- Control Gate
- Mixed Gate
- Mitigation Gate
- Milestone Selection
- Formal Holdout
- Bootstrap CIs
- Formal Representation
- Formal Mitigation
- Absolute Strength
- Promotion Eligibility
- Fixed-prefix
- Determinism
- Public-info Audit
- Final Champion Decision
- Next Experiment
- Validation
- Git Handoff

---

# Git

建议 branch：

`train/stage-f14-c11-gradient-conflict-mitigation`

建议 commits：
1. `feat: add Stage F14 G1 PPO execution workflow`
2. `test: validate F14 provenance-aware PPO integration`
3. `fix: ...` only if real execution bug requires it
4. `docs: record Stage F14 execution report`

普通 push 一次。

GitHub timeout/443/reset：
- 记录
- 保留 commits
- no force
- no endless retry

---

# Stop conditions

任一立即停止：
- F14_NOT_AUTHORIZED
- RULE_GATE_STALE
- PROTECTED_HASH_MISMATCH
- PUBLIC_INFO_GATE_FAIL
- F14_CAUSAL_CONTRACT_BROKEN
- F14_SMOKE_FAIL
- F14_RECOVERY_FAIL
- F14_TRAINING_SAFETY_FAIL
- MIXED_SIGNAL_COLLAPSE
- AGGRESSIVE_INTERVENTION_RUNTIME
- PAIRING_CONTRACT_FAIL
- DETERMINISM_FAIL
- CHECKPOINT_CORRUPTION

---

# Final router

Case A — no G1 milestone passes:
`GRADIENT_MITIGATION_FAIL_DIAGNOSTIC`

Case B — milestone passes but formal fails:
`MITIGATION_FORMAL_GENERALIZATION_DIAGNOSTIC`

Case C — formal representation passes but no gain vs vanilla:
`MITIGATION_NO_GAIN`

Case D — formal + absolute strength pass:
`PROMOTION_RECOMMENDED`

---

# Final response format

```text
Branch:
Commits:
Push status:

STAGE F14

PPO training:
YES / STOPPED

Optimizer updates:
YES / NO

New checkpoints:
YES / NO

Pre-stage Champion:
D0

Formal Observation Baseline:
V2

RULE GATE:
PASS / FAIL

PUBLIC INFO:
PASS / FAIL

PROTECTED HASH:
PASS / FAIL

SMOKE
Arm A V2:
Arm B C11 vanilla:
Arm C C11 G1:

TRAINING
Arm A:
1.300M -> ...
updates:
health:

Arm B:
1.300M -> ...
updates:
health:

Arm C:
1.300M -> ...
updates:
health:

G1 RUNTIME
Conflict updates:
Projection updates:
Fallback updates:
Mixed retention:
Distortion:
Safety gate:

CHECKPOINT HASHES
A 1.325:
A 1.350:
A 1.375:
A 1.400:

B 1.325:
B 1.350:
B 1.375:
B 1.400:

C 1.325:
C 1.350:
C 1.375:
C 1.400:

MILESTONE GATES
1.325M:
Control:
Mixed:
Mitigation-vs-vanilla:
Overall:

1.350M:
...

1.375M:
...

1.400M:
...

SELECTED G1 CHECKPOINT:
NONE / <step>

FORMAL HOLDOUT:
RUN / SKIPPED

Games/model:
4000

Bootstrap:
1000

FORMAL REPRESENTATION:
PASS / FAIL / SKIPPED

FORMAL MITIGATION VS VANILLA:
PASS / FAIL / SKIPPED

ABSOLUTE STRENGTH VS D0:
PASS / FAIL / SKIPPED

PROMOTION:
PROMOTION_RECOMMENDED / NOT ELIGIBLE

CHAMPION DECISION:
KEEP D0 / PROMOTION RECOMMENDED — USER DECISION REQUIRED

FORMAL OBSERVATION BASELINE:
KEEP V2 / CHANGE RECOMMENDED — USER DECISION REQUIRED

VALIDATION:
pytest:
Ruff:
mypy:
compileall:
Replay:
Recovery:
Determinism:
Public info:
Protected SHA:

NEXT EXPERIMENT:
GRADIENT_MITIGATION_FAIL_DIAGNOSTIC
/
MITIGATION_FORMAL_GENERALIZATION_DIAGNOSTIC
/
MITIGATION_NO_GAIN
/
PROMOTION_RECERTIFICATION_AND_RELEASE_DECISION

Prompt:
prompts/36_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F14_C11_GRADIENT_CONFLICT_MITIGATION_CONTROLLED_PPO_EXECUTION_REPORT.md
```

---

# Final Principle

F14 是第一次真正检验 G1 是否具有训练层面的因果价值。

必须始终保持：

`C11 vanilla vs C11 + G1`

只差一个变量。

如果 G1 不能在不牺牲 mixed advantage 的情况下改善 control retention：
- 不追加训练
- 不改 curriculum
- 不改 reward
- 不叠加第二种 mitigation

如果 G1 成功：
仍必须经过 formal holdout、absolute strength 和 promotion gate。

本阶段开始前 Champion 仍为 D0，Formal Observation Baseline 仍为 V2。
