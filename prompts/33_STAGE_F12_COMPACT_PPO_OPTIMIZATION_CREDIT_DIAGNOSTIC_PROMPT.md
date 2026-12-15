# 33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md

# Stage F.12 — Compact PPO Optimization / Credit Diagnostic
## READ-ONLY: Control-Ecology Regression × Mixed Gains × Critic Drift × Gradient Conflict
## NO PPO TRAINING / NO OPTIMIZER UPDATE / NO CHECKPOINT

## Mission

执行 `Stage F.12 — OPTIMIZATION_CREDIT_DIAGNOSTIC`。

F11 已确认：
- C11 @1.4M：M7–M12 = 6/6 improvements，NEW = 3/3，但 M2 control FAIL。
- C9 @1.4M：M7–M12 = 6/6 improvements，NEW = 3/3，但 M2、M3 control FAIL。
- Formal holdout 正确跳过。
- Champion 保持 D0；正式 Observation baseline 保持 V2。
- 本阶段只做只读归因，不训练、不更新 optimizer、不生成 checkpoint。

核心问题：
> 为什么 compact PPO 显著改善 mixed-table ecology，却系统性损伤 control ecology，尤其 M2 Strategic NEW ×3？

Primary target：C11 @1.4M。
Secondary：C9 @1.4M。
Controls：step-matched V2、D0、以及 C11/C9 的 1.325/1.350/1.375M checkpoints。

## Authoritative inputs

必须读取：
- `AGENTS.md`
- `reports/34_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_REPORT.md`
- `reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md`
- `prompts/31_STAGE_F10_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN_PROMPT.md`
- `prompts/32_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_PROMPT.md`
- `runs/ppo_baseline/stage_f11_compact_ablation/`

## Protected checkpoints

D0:
`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`

V2 F11:
- 1.325M `2014D5D00A0449CD8D3A7BDEAE776AC3A25395E7D4C11952EDF02D21CFB5419F`
- 1.350M `ED7BD4E73F0CB31597F00836ACD629990D4B74BA8291FCB6AC6EA600B33DBBF1`
- 1.375M `F03120D53F6DD2BA2492C13689229D02EEEB3EB22A74963279CAD5E3DDFC36A1`
- 1.400M `75C1CC5B65131BF99E110A052864C856A682CA44722DE9C752265A55E70091EB`

C11:
- 1.325M `E2885B2406DE7CE7F936E2982366C701592BFCF0E2089C0C548BC65DC18FAED3`
- 1.350M `B7BBA1EDFC94FB143D57C40176D5B267926B9C06DF9A7475C76C48788E6E7A02`
- 1.375M `39CEAFA15F4D1E73B5DC5080174992C17ADD62079372F5E1E0CB58BB0B035675`
- 1.400M `AB47F4F128E3A493F6391515AF11122887F9CA3847B149C18779E4D4A26B0CA3`

C9:
- 1.325M `8EB4303A38E989A24633BC874A5E6936BE1B477BCCDB8980C94C7FE2C593F137`
- 1.350M `EBE6D464BAC6DFAEAD3E69751D5600E5878266608BA67253F3BE5BED3E542F1E`
- 1.375M `1A1452DA7A2CA5FB4D8587C7ABB8496BC11FEE765FA42EE17BB3839C97387151`
- 1.400M `BF562290DB816851C68F03E99ADF3717579EF7984544E74C397942AFA211F5D2`

全部 READ-ONLY。

## Git

创建：
`analysis/stage-f12-compact-ppo-optimization-credit-diagnostic`

禁止 merge/tag/force-push/reset/rebase；保留历史未跟踪 prompts。

## Reproduction gate

先精确复现 F11 milestone gate：

C11：
- 1.325M mixed 0/6；M1/M2 fail
- 1.350M mixed 0/6；M2/M13 fail
- 1.375M mixed 5/6；M2/M13 fail
- 1.400M mixed 6/6；M2 fail

C9：
- 1.325M mixed 3/6；M1/M2 fail
- 1.350M mixed 0/6；M1/M2/M13 fail
- 1.375M mixed 5/6；M2/M3/M13 fail
- 1.400M mixed 6/6；M2/M3 fail

若不一致：`STOP / F11_REPRODUCTION_FAIL`。

## Pre-registered hypotheses

至少评估：
- H1 `CONTROL_SPECIFIC_POLICY_DRIFT`
- H2 `CRITIC_CALIBRATION_DRIFT`
- H3 `SHARED_TRUNK_GRADIENT_CONFLICT`
- H4 `CURRICULUM_UPDATE_IMBALANCE`
- H5 `RELATIONAL_OVER_RELIANCE`
- H6 `ROLE_SELECTION_SHIFT`
- H7 `ENDGAME_CONVERSION_SHIFT`
- H8 `MIXED_ECOLOGY_SPECIALIZATION`

不得提前宣布 root cause。

## State bundles

从 M2、M3、M7–M12、M13 收集/复用 deterministic public states。
目标：
- M2 >=500 unique learner decisions
- M3 >=200
- M7–M12 aggregate >=1000
- M13 >=200

在同一公开状态上 frozen inference：
`V2 / C11 / C9 / D0`。
非 on-policy 的必须标记 `OFF_POLICY_FIXED_STATE`。

## Policy drift

按 ecology 和 milestone 计算：
- action mismatch
- KL(candidate || V2)
- entropy
- top-1 probability
- top-2 gap

重点回答：
- M2 drift 何时出现？
- mixed gains 何时出现？
- 两者是否同步增强？

输出 `EARLY / MID / LATE / MIXED`。

## Decision taxonomy

对 M2 中 V2 与 C11/C9 分歧状态分类：
- role selection
- Settler / Mayor / Builder / Craftsman / Trader / Captain / Prospector
- production expansion
- trade income
- shipping conversion
- endgame acceleration/delay
- threat targeting
- next-round control
- role denial
- building economy
- colonist allocation
- goods conservation

报告 top-10 mismatch categories 及占比。

## Role-selection audit

M2/M3/mixed 比较：
- role frequency
- role choice conditional on public state
- seat / round / economy state
- self-benefit proxy
- strongest-opponent-benefit proxy
- denial proxy
- next-round-control proxy

只用公开信息。

## Critic calibration

两类 target：
1. 可复用的 F5/F8 off-policy D0-action reference。
2. F11 ecology-specific frozen rollout terminal-rank returns。

按 model × milestone × ecology 报告：
- bias
- MAE
- RMSE
- Pearson
- Spearman
- calibration bins

判断：
`CRITIC_LEADS / POLICY_LEADS / SIMULTANEOUS / NO_CLEAR_ORDER`。

## Frozen advantage / credit diagnostic

NO UPDATE rollout。

对 V2/C11/C9 在：
- M2
- M3
- selected mixed ecology

建议 >=128 games/model/ecology；如成本高，最低 >=64。

每 decision 保存：
- public observation digest
- action
- logprob
- value
- reward
- return
- GAE
- done
- seat
- round
- role/phase
- ecology

比较：
- mean advantage
- mean abs advantage
- positive-advantage rate
- value-target error
- role/phase strata

## Frozen PPO-style gradient conflict

这是核心诊断之一，禁止 `optimizer.step()`。

构造：
- CONTROL minibatch：M2/M3
- MIXED minibatch：M7–M12

对 V2/C11/C9 和 milestones 1.325/1.375/1.400M（如便宜则四个全跑）计算 PPO-style loss gradients。

层级：
- first shared hidden
- second shared hidden
- policy head
- value head

指标：
- grad norm
- cosine(control_grad, mixed_grad)
- dot product

分类：
- `ALIGNED`: cosine > +0.20
- `WEAK_ORTHOGONAL`: -0.20 <= cosine <= +0.20
- `CONFLICTING`: cosine < -0.20

这些阈值仅用于诊断。

## Curriculum bucket attribution

对五个 frozen curriculum buckets：
- ANCHOR_HISTORICAL
- STRATEGIC_DUAL
- MIXED_STRATEGIC_EXPERT
- EXPERT_CONTROL
- CONVERSION_CHALLENGE

采 frozen diagnostic minibatches，计算：
- gradient norm
- cosine vs M2 gradient
- cosine vs mixed gradient

找出最 anti-aligned 的 bucket，但不得写成 causal proof。

## Relational reliance

C11 分组：
- R2 PCA
- R3 PCA
- R4 PCA

C9：
- R2 raw
- R3 PCA
- R4 raw

按 M2/M3/mixed 计算：
- selected-logit input gradient
- value gradient
- first-layer relational contribution norm
- relational/base contribution ratio

输出：
`CONTROL_OVERRELIANCE_SIGNAL / MIXED_SPECIALIZATION_SIGNAL / NO_CLEAR_SIGNAL`。

## Fixed-state counterfactuals

在 M2 divergence states 比较：
- V2 action
- C11 action
- C9 action

如果已有 deterministic continuation machinery：
- >=100 states × >=32 continuations/action 优先
- 成本高时最低 >=50 states × >=16 continuations/action

指标：
- terminal_rank
- score margin
- VP
- trade income
- shipping VP
- rounds
- end reason

用于判断 candidate 的 M2 分歧动作是否真的更差，还是 milestone sample variance。

## Expanded M2 diagnostic

允许做 diagnostic-only 较大 M2 evaluation：
- V2
- C11 1.4M
- C9 1.4M
- >=1000 games/model
- paired seeds/seats
- 500 seed-clustered bootstrap reps

报告 first-place/rank/margin delta + 95% CI。

必须标记：
`DIAGNOSTIC M2 EXPANSION — NOT FORMAL H1-H13 HOLDOUT`。

## Expanded M3

由于 C9 失败 M3：
- 建议 >=500 games/model
- 成本允许则 1000
- V2/C11/C9 同时比较

## Evidence matrix

输出：
| Hypothesis | Evidence For | Evidence Against | Confidence |

覆盖 H1–H8。

Confidence 仅：
`HIGH / MEDIUM / LOW`

禁止写 `PROVEN CAUSE`，除非有真正 causal intervention；本阶段没有。

## Next-experiment router

只能选一个：
- `D1_CONTROL_RETENTION_DIAGNOSTIC`
- `D2_GRADIENT_CONFLICT_MITIGATION_DESIGN`
- `D3_CRITIC_STABILIZATION_DIAGNOSTIC`
- `D4_ROLE_SELECTION_TARGETED_DIAGNOSTIC`
- `D5_COMPACT_LINE_STOP`
- `D6_MORE_EVIDENCE`

规则：
- repeatable shared-trunk conflict -> D2
- critic drift clearly leads -> D3
- divergence concentrated in role selection -> D4
- robust M2 regression but no actionable mechanism -> D5
- evidence insufficient -> D6

## No-update proof

必须证明：
- optimizer updates = 0
- optimizer.step calls = 0
- new checkpoint = 0
- protected hashes unchanged

输出：`NO_UPDATE_PROOF = PASS`

## Validation

至少：
```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
python -m mypy src
```

以及：
- checkpoint SHA verification
- F11 reproduction
- public-info audit
- frozen rollout determinism
- gradient diagnostic determinism
- expanded M2 determinism
- same-process replay
- cross-process replay
- NO_UPDATE_PROOF

## Artifacts

建议：
`runs/strategy_diagnostics/stage_f12/`
下分：
`reproduction/ states/ policy_drift/ action_taxonomy/ role_selection/ critic/ frozen_rollouts/ gradients/ bucket_attribution/ relational_reliance/ counterfactuals/ m2_expanded/ m3_expanded/ evidence_matrix/ decision_router/`

全部 ignored/local。

## Report

创建：
`reports/<max+1>_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md`

预计：
`reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md`

必须实际扫描 max+1。

报告至少：
- Executive Decision
- F11 Evidence Carried Forward
- Protected Checkpoints
- Reproduction Gate
- Milestone Drift
- M2/M3/Mixed Policy Divergence
- Action Taxonomy
- Role-Choice Shift
- Critic Calibration
- Critic Lead/Lag
- Frozen Advantage/Credit
- Shared-Trunk / Policy-Head / Value-Head Gradient Conflict
- Curriculum Bucket Attribution
- Relational Feature Reliance
- Fixed-State Counterfactuals
- Expanded M2/M3 Diagnostic
- Evidence Matrix
- Root-Cause Ranking
- Model/Reward/Curriculum Recommendation
- Next Experiment
- No-Update Proof
- Validation
- Git Handoff

## Defaults

保持：
- Model = `KEEP 128-128`
- Reward = `KEEP terminal_rank`
- Curriculum = `KEEP FIXED`

本阶段只能推荐 future investigation，不得直接更改。

## Git

建议 branch：
`analysis/stage-f12-compact-ppo-optimization-credit-diagnostic`

建议 commits：
1. `feat: add Stage F12 optimization-credit diagnostics`
2. `test: validate frozen gradient and ecology diagnostics`
3. `docs: record Stage F12 diagnostic report`

普通 push 一次；443/timeout 则记录失败，不 force push、不无限重试。

## Final response format

```text
STAGE F.12
Mode: READ-ONLY DIAGNOSTIC
PPO training: NO
Optimizer update: NO
New checkpoint: NO
Champion: D0
Formal Observation Baseline: V2

F11 reproduction: PASS / FAIL

POLICY DRIFT
M2 C11-vs-V2 KL:
M2 C9-vs-V2 KL:
Mixed C11-vs-V2 KL:
Mixed C9-vs-V2 KL:
Drift timing:

ACTION TAXONOMY
Top M2 divergence categories:

ROLE SELECTION
Largest shift:

CRITIC
M2 V2:
M2 C11:
M2 C9:
Mixed:
Lead/Lag:

ADVANTAGE/CREDIT
M2:
Mixed:

GRADIENT CONFLICT
V2 control-vs-mixed trunk cosine:
C11:
C9:
Policy head:
Value head:
Classification:

BUCKET ATTRIBUTION
Most anti-aligned bucket:
Cosine:

RELATIONAL RELIANCE
C11 M2:
C11 mixed:
C9 M2:
C9 mixed:
Interpretation:

COUNTERFACTUAL M2
States:
Continuations/action:
Result:

EXPANDED M2
Games/model:
C11 deltas + CI:
C9 deltas + CI:
Regression robust: YES / NO / MIXED

EXPANDED M3
Games/model:
Result:

ROOT-CAUSE RANKING
1.
2.
3.

MODEL:
KEEP 128-128 / FUTURE INVESTIGATION

REWARD:
KEEP terminal_rank / FUTURE INVESTIGATION

CURRICULUM:
KEEP FIXED / FUTURE INVESTIGATION

NEXT EXPERIMENT:
D1 / D2 / D3 / D4 / D5 / D6

NO_UPDATE_PROOF:
PASS / FAIL

VALIDATION:
pytest:
Ruff:
mypy:
compileall:
Checkpoint SHA:
Public-info:
Frozen rollout determinism:
Gradient determinism:
Expanded M2 determinism:
Same-process replay:
Cross-process replay:

Prompt:
prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md
```

## Final Principle

F11 的关键信号不是“compact 没用”，而是：

`mixed-table gains very strong + control regression persistent`

尤其 C11 @1.4M 已经做到 mixed 6/6、NEW 3/3，却被 M2 单点阻断。

F12 必须把证据链从：
`performance symptom -> policy drift -> decision taxonomy -> critic/value -> gradient interaction -> bucket attribution`
尽量串起来。

只有出现清晰、可重复的 mechanism signal，才值得设计下一次训练干预。

本阶段始终：
`Official Champion = D0`
`Formal Observation Baseline = V2`
