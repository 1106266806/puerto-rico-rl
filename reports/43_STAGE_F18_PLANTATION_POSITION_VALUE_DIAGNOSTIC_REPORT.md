# Stage F18 — Plantation Position and Downstream Value Diagnostic Report

## 本轮结论与后续动作

F18 已实际执行完成，诊断结论为 **证据不足，不启动 PPO 训练**。D0 继续担任冠军，未生成训练 checkpoint、未晋级模型。

1. **存在明显选位偏好，但尚不能认定为 vanilla 独有的失败根因。** vanilla 在作物选择中极偏好市场第一格，其他模型则偏好第四格。置换后四个模型的语义选择变化率均约 49%；限制到原先选择作物的状态后均约 60%。模型间配对差异区间包含零，不能把位置依赖本身当成强度下降的证明。
2. **替代作物没有跨至少两种组合的稳定增益证据。** G1 相对 vanilla 仅在 M2、D0 接续下表现出显著的排名改善（+0.2826，95% CI [0.1159, 0.4565]）和分差改善（+3.1522，95% CI [1.4487, 5.0437]）；其他组合的主分析区间均包含零。M9 的敏感性点估计还由正转负，不能称为接续稳健。
3. **收益链与敏感性证据仍有缺口。** M3 的 D0 接续未覆盖 Craftsman/Captain，虽经过 Trader 却没有实际贸易收入。每组 12 个敏感性状态中，有 2 个 vanilla 选择采石场而不在作物比较域内，因此 G1-vs-vanilla 实际只剩 10 个原始种子，全部只能作描述性分析。

下一步应先设计新的覆盖补充诊断：区分“自然发生收益阶段的机会”与“作物选择在既定接续下的收益”，补足作物可比较的敏感性原始种子，重点解释 M3 的跨回合角色选择链。不能在本轮内强制角色、事后更换样本或据此自动续训。只有新的独立诊断满足跨组合收益与接续稳健性要求后，才讨论从 D0 出发的单因素 PPO 干预。

本轮共采集 480 局（120 个原始种子），完成 300 个主分析状态、60 个敏感性状态、15,744 条续局；其中不同的“状态／作物／终局结果”组合为 1,926。旧 F17 的 5,079 个状态中有 4,761 个符合置换条件，共评估 114,600 种不同市场排列。完整计算在预算内提前完成，没有缩减样本或为凑时长重复计算。

## Executive decision

- Execution status: `COMPLETE`.
- Next route: `INSUFFICIENT_EVIDENCE`.
- Official champion: **D0**; formal observation: **V2**.
- PPO training / optimizer updates / new trained checkpoint / promotion: **NO**.
- This is a frozen, local intervention diagnostic, not a formal holdout or human-strength claim.
- Diagnostic wall time from preflight through integrity verification: **1.62 hours**. The 8–12-hour allocation was a budget, not a reason to repeat completed work; all requested units were retained.

## Inputs, method and immutable identities

- Executed request: `prompts/40_STAGE_F18_PLANTATION_POSITION_VALUE_DIAGNOSTIC_PROMPT.md`.
- Runner: `scripts/diagnose_stage_f18.py`; output: `runs/strategy_diagnostics/stage_f18/`.
- Branch: `codex/stage-f18-plantation-diagnostics`.
- Four workers, one Torch thread per process. All distinct legal crops evaluated; duplicate crops share one branch.
- Each forced-crop branch uses 16 paired future-RNG seeds. Existing hidden decks are preserved; policies receive only the normal rules-visible observation.
- Main continuation uses D0 in the focal seat and the original frozen opponents. Sensitivity continuation changes only the focal policy to frozen Strategic.
- Market permutations are diagnostic copies, not additional legal player actions or production engine changes.
- Duplicate crops use their first legal slot. Removing another occurrence can leave a differently ordered offer, so these are crop-normalized interventions rather than every possible market-index action.
- Primary directional outcome is average-rank improvement (positive is better); score margin is supporting evidence. G1-vs-vanilla is the routing comparison; D0/V2 are references.
- The numerical position-dependence screen uses a lower 95% CI above 0.10 for semantic switching. This is a diagnostic threshold, not a game rule or promotion gate.
- Confidence intervals resample original game seeds (2,000 bootstrap replicates, 2.5/97.5 percentiles); each seed receives equal weight after averaging its paired state deltas.
- Same initial seed across four focal seats is one bootstrap cluster. Continuation seeds are not independent original-game samples.
- A 12-state sensitivity cell is descriptive unless its actual comparable subset retains at least 12 original seeds.

| Model | SHA-256 |
|---|---|
| D0 | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| V2 | `16E32C12FBED9FB32051D526676EB60BB8C475E2A541B5C36E32C2CE3682F63F` |
| VANILLA | `878B9E15C9ED427770F252F304A019E7FCCB5C124664CB84FCF5A2EF6FDF7EB8` |
| G1 | `D4C0B35A061236CAC61F49C2FCE8FA4F50FD0862788D23801FA088BECA4CF3EF` |

Frozen expert registry hash: `86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118`.
Protected hashes unchanged: `True`.

## F17 evidence correction

F17 selected 300 states where vanilla chose sugar, then took the lexicographic state-ID head. These states do not represent the full plantation decision population.
Action 17 is market slot 0, not a fixed sugar action. Market crops vary across states.
The table below reuses the original restricted sample but clusters by original game seed. Its equal-seed estimand differs from the old row-weighted mean; a changed point-estimate sign is not proof of reversed causal effect.

| Alternative vs vanilla | Original seeds | States | Seed-balanced score-margin delta | 95% CI |
|---|---:|---:|---:|---|
| G1_action | 48 | 300 | -0.0249 | [-0.1512, 0.1011] |
| V2_action | 48 | 300 | -0.0776 | [-0.1919, 0.0457] |
| D0_action | 48 | 300 | -0.0643 | [-0.1817, 0.0613] |

All three intervals include zero. The old data therefore do not establish a stable improvement. Original reports and artifacts were retained unchanged.

## New collection and sampling

Completed collection games: **480**. Initial seeds: 24 per ecology; four focal-seat rotations. Every ecology reached its target, so no 48-seed extension was needed.

| Ecology | Eligible states | Main selected | Sensitivity selected | Original main seeds |
|---|---:|---:|---:|---:|
| M2_SSS | 493 | 60 | 12 | 24 |
| M3_D0_3 | 1030 | 60 | 12 | 24 |
| M9_S_OLD_QB_HHE | 451 | 60 | 12 | 24 |
| M10_S_NEW_QB_HHE | 440 | 60 | 12 | 24 |
| M11_S_OLD_SLD_HHE | 452 | 60 | 12 | 24 |

Vanilla actions in selected states: `{'tobacco': 51, 'corn': 50, 'indigo': 50, 'sugar': 50, 'coffee': 50, 'quarry': 49}`.
States where a reference policy chooses quarry/another non-crop action remain valid all-crop interventions, but are excluded from that policy-vs-vanilla crop comparison. They are not counted as wrong in best-crop agreement.

## Market permutation result

F17 source states: 5,079. Eligible states: **4761**; distinct market arrangements evaluated: **114600** (four frozen models per arrangement).

| Model | Semantic switching rate, equal original-seed weight | 95% CI |
|---|---:|---|
| D0 | 0.4917 | [0.4877, 0.4955] |
| V2 | 0.4868 | [0.4826, 0.4909] |
| VANILLA | 0.4888 | [0.4823, 0.4950] |
| G1 | 0.4912 | [0.4873, 0.4949] |

| Model vs vanilla | Paired switch-rate difference | 95% CI |
|---|---:|---|
| D0 | 0.0028 | [-0.0016, 0.0073] |
| V2 | -0.0021 | [-0.0071, 0.0030] |
| G1 | 0.0023 | [-0.0036, 0.0083] |

All paired difference intervals include zero: the detected position dependence is shared by these frozen models, not established as a vanilla-specific defect.
This measures crop/action semantics changing when only public offer positions move; it is not a strength score. Per-state raw probabilities/values, slot counts, crop counts and strata by buildings/staffing/island/round are retained in the artifacts. Detailed building/plantation/quarry staffing configurations, crop-only baseline conditioning and critic ranges are in `evidence_supplement.json`.

Position counts below are descriptive, pooled across arrangements (longer, more diverse markets contribute more permutations); they are not independent samples or seed-balanced causal effects. Each model chose a crop in 75,499 arrangements and quarry in 39,101.

| Model | First slot / action 17 | Third slot / action 19 | Fourth slot / action 20 | Switching given baseline crop choice |
|---|---:|---:|---:|---:|
| D0 | 5,921 | 0 | 69,578 | 0.6044 |
| V2 | 5,186 | 735 | 69,578 | 0.5983 |
| VANILLA | 74,030 | 8 | 1,461 | 0.6008 |
| G1 | 530 | 5,391 | 69,578 | 0.6037 |

The crop-only subset has 3,874 states and 111 original seeds for every model. Critic ranges across permutations, averaged with equal original-seed weight, are D0 0.0177, V2 0.0265, vanilla 0.0252 and G1 0.0198. These measure value-output sensitivity within each model, not comparable playing strength. Crop-probability movement and its clustered intervals are also retained in `evidence_supplement.json`.

The mean half-L1 movement of the crop-probability vector from the original market ordering is D0 0.3587, V2 0.3611, vanilla 0.2321 and G1 0.3905. This sums crop marginal changes only, excluding quarry/optional probability mass; it is not total variation over the entire action space. Its scale also depends on policy confidence, so it does not establish stronger or weaker crop-value reasoning.

## Paired downstream results

| Ecology | Continuation | G1 vs vanilla rank improvement | 95% CI | Comparable seeds / states |
|---|---|---:|---|---:|
| M9_S_OLD_QB_HHE | D0 | 0.0417 | [-0.1389, 0.2641] | 24 / 50 |
| M2_SSS | D0 | 0.2826 | [0.1159, 0.4565] | 23 / 51 |
| M3_D0_3 | D0 | -0.0773 | [-0.3203, 0.1467] | 24 / 50 |
| M11_S_OLD_SLD_HHE | StrategicHeuristicBot | -0.2000 | [-0.6000, 0.1025] | 10 / 10 |
| M3_D0_3 | StrategicHeuristicBot | 0.0000 | [0.0000, 0.0000] | 10 / 10 |
| M10_S_NEW_QB_HHE | StrategicHeuristicBot | 0.0000 | [-0.3000, 0.3000] | 10 / 10 |
| M10_S_NEW_QB_HHE | D0 | -0.1528 | [-0.4028, 0.0905] | 24 / 50 |
| M2_SSS | StrategicHeuristicBot | 0.3000 | [-0.2000, 0.8000] | 10 / 10 |
| M11_S_OLD_SLD_HHE | D0 | -0.0227 | [-0.2045, 0.1591] | 22 / 50 |
| M9_S_OLD_QB_HHE | StrategicHeuristicBot | -0.1000 | [-0.3000, 0.0000] | 10 / 10 |

All comparisons, including D0/V2 controls and score margins, are in `summary.json`. Best-crop ties admit every equally best crop; policies choosing the same crop share one evaluated branch. No best-crop oracle selected after seeing these rollouts is used as a training-promotion candidate.

### Coverage

| Ecology | Main continuation metric | States reaching relevant phase | Original seeds | Meets 50-state / 12-seed floor |
|---|---|---:|---:|---|
| M2_SSS | production | 57 | 24 | True |
| M2_SSS | trade_income | 56 | 24 | True |
| M2_SSS | shipping_vp | 58 | 24 | True |
| M3_D0_3 | production | 0 | 0 | False |
| M3_D0_3 | trade_income | 60 | 24 | True |
| M3_D0_3 | shipping_vp | 0 | 0 | False |
| M9_S_OLD_QB_HHE | production | 58 | 24 | True |
| M9_S_OLD_QB_HHE | trade_income | 58 | 24 | True |
| M9_S_OLD_QB_HHE | shipping_vp | 59 | 24 | True |
| M10_S_NEW_QB_HHE | production | 59 | 24 | True |
| M10_S_NEW_QB_HHE | trade_income | 58 | 24 | True |
| M10_S_NEW_QB_HHE | shipping_vp | 59 | 24 | True |
| M11_S_OLD_SLD_HHE | production | 58 | 24 | True |
| M11_S_OLD_SLD_HHE | trade_income | 57 | 24 | True |
| M11_S_OLD_SLD_HHE | shipping_vp | 58 | 24 | True |

| Ecology | Main states with positive production | Positive trade income | Positive shipping VP | Positive Factory income |
|---|---:|---:|---:|---:|
| M2_SSS | 57 | 53 | 58 | 22 |
| M3_D0_3 | 0 | 0 | 0 | 0 |
| M9_S_OLD_QB_HHE | 58 | 52 | 59 | 22 |
| M10_S_NEW_QB_HHE | 59 | 51 | 58 | 31 |
| M11_S_OLD_SLD_HHE | 58 | 52 | 58 | 26 |

Coverage means the relevant phase was actually reached; positive production/income/VP is separately recorded. Unreached phases are uncovered, not evidence of zero causal effect. Coverage is tracked per ecology rather than pooled to conceal weak cells.
Snapshots/metrics are cumulative from the forced action: immediately after it, at current-round end, after two additional complete rounds, and at terminal. A terminal-before-boundary window is explicitly unavailable.
Immediate/current-round-end/terminal each have all 15,744 rows; the two-full-round window has 14,704 available rows and 1,040 explicitly unavailable rows.

### Effective sample size

| Ecology / continuation | Rollout rows | Distinct state/crop/outcome combinations |
|---|---:|---:|
| M2_SSS / D0 | 2384 | 151 |
| M9_S_OLD_QB_HHE / D0 | 2512 | 157 |
| M3_D0_3 / D0 | 2976 | 1099 |
| M11_S_OLD_SLD_HHE / StrategicHeuristicBot | 544 | 34 |
| M3_D0_3 / StrategicHeuristicBot | 608 | 65 |
| M10_S_NEW_QB_HHE / StrategicHeuristicBot | 512 | 32 |
| M10_S_NEW_QB_HHE / D0 | 2720 | 170 |
| M2_SSS / StrategicHeuristicBot | 480 | 30 |
| M11_S_OLD_SLD_HHE / D0 | 2512 | 157 |
| M9_S_OLD_QB_HHE / StrategicHeuristicBot | 496 | 31 |

Repeated future-RNG outcomes are not additional independent original games.

## Validation and limitations

| Check | Result |
|---|---|
| Targeted F18 tests | 19 passed |
| Full pytest including supplementary aggregation | 315 passed in 48.47s, final rerun |
| Ruff: src tests scripts validation | PASS |
| Formatter: three new Python files | PASS |
| mypy src | PASS, 67 source files; diagnostic scripts are exercised by tests/compileall |
| compileall src scripts tests validation | PASS |
| 10 random games, seed 0 | PASS, 2,570 decisions; same-process replay |
| Cross-process replay, 2 seeds | PASS, 4 configurations, 1,095 decisions |
| Independent F18 collection in another process | PASS, exact result equality |
| Hidden deck/opponent VP/future RNG invariance | PASS, identical observation and frozen outputs |
| Checkpoint / historical artifact integrity | PASS; sources and protected inputs unchanged |
| Runtime | Completed shards passed masks/finite outputs/model parameter-digest guards |

Reproduction / validation commands (local output paths remain ignored):

```powershell
python -u scripts/diagnose_stage_f18.py --mode all --workers 4
python scripts/summarize_stage_f18_evidence.py
python -m pytest -q tests/training/test_stage_f18_diagnostics.py --basetemp runs/f18_targeted_tmp -o cache_dir=runs/f18_pytest_cache
python -m pytest -q --basetemp runs/f18_delivery_full_test_tmp -o cache_dir=runs/f18_pytest_cache
python -m ruff check src tests scripts validation
python -m ruff format --check scripts/diagnose_stage_f18.py scripts/summarize_stage_f18_evidence.py tests/training/test_stage_f18_diagnostics.py
python -m mypy src --cache-dir runs/f18_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
python scripts/validate_cross_process_replay.py --games 2 --seed 0
```

No new 1,000-game rule rollout was run because core rules were unchanged. The public schema remains action 3 / observation 2.
No-update claims apply to the frozen diagnostic and protected policies. The requested full regression suite separately exercises synthetic optimizer/checkpoint tests in temporary directories; these are not new formal PPO experiments.
Uncertainty remains conditional on the collected focal-D0 states, frozen opponents and continuation policies. Permutations are a representation stress test, and finite continuation results are not a proof of a unique training failure mechanism.

## Git and archive handoff

- Implementation commit: `4cdfbe8 feat: add frozen F18 plantation position and value diagnostics`.
- Prompt: `prompts/40_STAGE_F18_PLANTATION_POSITION_VALUE_DIAGNOSTIC_PROMPT.md`.
- Report: `reports/43_STAGE_F18_PLANTATION_POSITION_VALUE_DIAGNOSTIC_REPORT.md`.
- Large local artifacts and model weights remain ignored; historical untracked Prompt 07–39 files are not included in the new commits.
- No main merge, no tag creation/modification and no history rewrite. Remote-backup result is recorded at final handoff.
- Initial implementation backup succeeded using HTTP/1.1 after a transient GitHub connection reset.
