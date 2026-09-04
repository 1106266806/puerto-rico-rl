# Stage F12 Compact PPO Optimization / Credit Diagnostic Report

## 1. 执行范围

- 授权 Prompt：`prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md`
- 报告归档：`reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md`
- 执行分支：`analysis/stage-f12-compact-ppo-optimization-credit-diagnostic`
- 执行日期：2026-09-05（Asia/Shanghai）
- 规则引擎、PPO trainer、optimizer 与既有 checkpoint 未修改。
- 本阶段为只读诊断：没有 PPO training、optimizer step、参数更新或新 checkpoint。

F12 使用 F11 已落盘的 gates/raw artifacts 复现 gate，并在冻结模型上做 public-state、credit、gradient、role、counterfactual 和 expanded ecology 诊断。所有大型输出写入被 `.gitignore` 忽略的 `runs/strategy_diagnostics/stage_f12/`。

## 2. 输入与保护对象

主要输入：

- F11 checkpoints：`runs/ppo_baseline/stage_f11_compact_ablation/`
  - Formal V2：`arm_a_v2`
  - Compact C11：`arm_b_c11`
  - Compact C9：`arm_c_c9`
  - milestones：1.325M、1.350M、1.375M、1.400M
- D0：`runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt`
- F5 divergence library：`runs/strategy_diagnostics/stage_f5/`
- F6 public frozen arrays：`runs/strategy_diagnostics/stage_f6/frozen_dataset/`
- F8 critic reference：`runs/strategy_diagnostics/stage_f8/critic/summary.json`

runner 在运行前后核对了 protected checkpoint bytes 与 parameter digests。D0 保护哈希为：

`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`

其余 V2/C11/C9 milestone hashes 也逐一写入 `runs/strategy_diagnostics/stage_f12/no_update_proof/` 与最终 summary。

## 3. F11 gate 复现

来源为已落盘 F11 gates；没有重新训练或重新执行 F11 evaluator。8 个 model/milestone gate 均与锁定表匹配，`F11_REPRODUCTION=PASS`。

| Milestone | Model | Mixed improvement cells | Control failures | 复现 |
|---|---:|---:|---|---|
| 1.325M | C11 | 0 | M1, M2 | PASS |
| 1.325M | C9 | 3 | M1, M2 | PASS |
| 1.350M | C11 | 0 | M2, M13 | PASS |
| 1.350M | C9 | 0 | M1, M2, M13 | PASS |
| 1.375M | C11 | 5 | M2, M13 | PASS |
| 1.375M | C9 | 5 | M2, M3, M13 | PASS |
| 1.400M | C11 | 6 | M2 | PASS |
| 1.400M | C9 | 6 | M2, M3 | PASS |

## 4. Frozen public-state bundles

| Bundle | Unique public decisions | 用途 |
|---|---:|---|
| M2 / SSS | 1,000 | control / counterfactual source |
| M3 / D0-3 | 250 | anchor control |
| MIXED / M7-M12 | 1,200 | six ecologies × 200 |
| M13 / expert triple | 200 | expert control |

bundle manifest 位于 `runs/strategy_diagnostics/stage_f12/states/manifest.json`。manifest 明确排除 `secret_vp`、`hidden_deck`、`rng_state` 和 terminal outcome；public-information boundary 检查为 PASS。

## 5. Policy drift 与 action taxonomy

在相同 public fixed states 上比较 1.400M 冻结模型：

| Bundle | C11 mismatch / KL(candidate‖V2) | C9 mismatch / KL(candidate‖V2) |
|---|---:|---:|
| M2 | 13.5% / 0.169 | 7.6% / 0.073 |
| M3 | 32.4% / 0.557 | 21.2% / 0.250 |
| MIXED | 52.4% / 0.473 | 48.8% / 0.415 |
| M13 | 56.5% / 0.495 | 50.5% / 0.338 |

M2 的 top disagreement taxonomy：

- C11：Settler 42.2%、role selection 37.0%、Captain/shipping 17.0%。
- C9：role selection 64.5%、colonist allocation 13.2%、Captain/shipping 11.8%。

M3 的差异更偏向 Settler（C11 76.5%）或 role selection / colonist allocation（C9 64.2% / 32.1%）。MIXED 中 role selection 占 C11 75.4%、C9 92.7% 的 divergence categories。

按 EARLY/MID/LATE 分层，M2 与 MIXED 两个模型均被分类为 `MIXED` timing，未得到单一早期或晚期根因定位。

## 6. Role-selection audit

公共 role proxy audit 的 role-state divergence share 为 74.4%。最终 role frequency：

| Model | Builder | Mayor | Settler | Trader | Prospector |
|---|---:|---:|---:|---:|---:|
| V2 | 47.7% | 21.1% | 30.4% | 0.5% | 0.2% |
| C11 | 35.1% | 47.0% | 0.7% | 12.1% | 5.1% |
| C9 | 24.3% | 52.1% | 0.0% | 21.7% | 1.9% |

这是 H6 role-selection shift 的中等置信度信号，但 role frequency 本身不能证明训练机制或最终胜负因果。

## 7. Critic calibration / lead-lag

冻结 rollout terminal-rank returns 的整体 calibration 结果：

- M2：C11 MAE 0.077、RMSE 0.130、Pearson 0.886、Spearman 0.908；C9 MAE 0.069、RMSE 0.119、Pearson 0.875、Spearman 0.900。
- M3：C11 MAE 0.072、RMSE 0.118；C9 MAE 0.074、RMSE 0.142。
- C11 的阈值 lead-lag 分类为 `POLICY_LEADS`。
- C9 的阈值 lead-lag 分类为 `CRITIC_LEADS`。

F8 off-policy fixed-state reference 与本 F12 M2 bundle 只有 1 个重叠状态，因此 fixed-state critic comparison 的样本量很小；上述结果应视为诊断关联，不应作为 critic 根因的证明。冻结 rollout calibration 的样本量较大，详见 `runs/strategy_diagnostics/stage_f12/critic/summary.json`。

## 8. Frozen advantage / PPO-style credit diagnostics

每个主 frozen rollout 使用 64 games/model/ecology，持久化：

`public_observation_digest`、`input`、`action_mask`、`action`、`logprob`、`value`、`reward`、`return`、`gae`、`done`、`seat`、`round`、`role`、`phase`、`ecology`。

PPO-style loss 只在 fixed batch 上做 gradient inspection；`optimizer_updates=0`、`optimizer_step_calls=0`。control batch 为 M2+M3 共 512 rows，mixed batch 为 M7-M12 共 768 rows。

1.325M / 1.350M / 1.375M / 1.400M 的 control-vs-mixed cosine（C11）为：

`-0.547 / -0.603 / +0.975 / +0.050`

C9 为：

`-0.597 / -0.174 / -0.352 / -0.200`

阈值分类使用 `ALIGNED > 0.2`、`WEAK_ORTHOGONAL ∈ [-0.2, 0.2]`、`CONFLICTING < -0.2`。C11/C9 在部分 milestone 与 mixed batch 出现反向或弱对齐，形成 H3 中等置信度信号；但 V2 control 也出现 conflict，因此这是 shared-trunk batch-interaction proxy，不是 candidate-specific causal proof。

F4 bucket attribution 在 1.400M 的重点结果：

- C11 `MIXED_STRATEGIC_EXPERT` cosine 为 -0.359（CONFLICTING）。
- C9 `MIXED_STRATEGIC_EXPERT` cosine 为 -0.426（CONFLICTING）。
- 两个 candidate 的 `ANCHOR_HISTORICAL` 与 `EXPERT_CONTROL` 多数为 aligned；`CONVERSION_CHALLENGE` 接近弱对齐。

## 9. Relational reliance

1.400M、最多 512 public rows/group 的 relational-to-base ratios：

| Model / group | First-layer ratio | Selected-logit gradient ratio | Value gradient ratio |
|---|---:|---:|---:|
| C11 / M2 | 0.121 | 0.084 | 0.035 |
| C11 / M3 | 0.083 | 0.088 | 0.034 |
| C11 / MIXED | 0.103 | 0.090 | 0.035 |
| C9 / M2 | 0.154 | 0.065 | 0.028 |
| C9 / M3 | 0.142 | 0.066 | 0.027 |
| C9 / MIXED | 0.149 | 0.071 | 0.028 |

输出分类均为 `NO_CLEAR_SIGNAL`，因此 H5 仅为低置信度/未观察到信号。

## 10. Fixed-state counterfactual

- 选取 50 个 M2 role-choice divergence states。
- 每个 state 使用 16 个 continuation seeds。
- 分支为 V2、C11、C9；三分支共 2,400 次 D0 continuation。
- 三分支共享 D0 continuation，`causal_claim=false`。

相对 V2 的平均 delta：

| Branch | Rank delta | Score-margin delta | VP delta | Trading-income delta | Shipping-VP delta |
|---|---:|---:|---:|---:|---:|
| C11 | +0.211 | -0.871 | -0.475 | +0.380 | 0.000 |
| C9 | +0.205 | -0.251 | -0.280 | +0.400 | 0.000 |

两者按 rank delta 的 `worse_action_share` 都为 27.75%；结果存在 mixed effects，不能据此宣称某个 action mechanism 已被证明。

## 11. Expanded M2/M3 diagnostic tables

扩展表使用 500 次 seed-clustered percentile bootstrap，标签严格为：

`DIAGNOSTIC M2 EXPANSION — NOT FORMAL H1-H13 HOLDOUT`

以及：

`EXPANDED M3 CONTROL ECOLOGY — DIAGNOSTIC ONLY`

每个 model 的最终样本量均为 M2=1008、M3=504，且通过 minimum checks。

M2 first-place rate / mean rank：

| Model | First-place | Mean rank |
|---|---:|---:|
| V2 | 4.1% | 3.492 |
| C11 | 10.3% | 3.245 |
| C9 | 6.8% | 3.491 |

M3 first-place rate / mean rank：

| Model | First-place | Mean rank |
|---|---:|---:|
| V2 | 68.7% | 1.427 |
| C11 | 55.6% | 1.833 |
| C9 | 38.5% | 2.063 |

相对 V2 的 paired delta 显示：M2 上 C11 的 first-place +6.25 percentage points、mean rank -0.247；C9 的 first-place +2.78 points、mean rank约 -0.001。M3 上 C11/C9 的 first-place 分别 -13.10/-30.16 points，mean rank 分别 +0.407/+0.637。故 M2 regression 并不稳健跨 ecology 复现，H7 仍为低置信度/未观察到统一 endgame-conversion 信号。

## 12. H1-H8 evidence matrix

| Hypothesis | 诊断状态 | 置信度 | 说明 |
|---|---|---|---|
| H1 control-specific policy drift | 未观察到统一信号 | LOW | M2/M3 与 mixed 的 drift 不构成 control-specific 单一模式 |
| H2 critic calibration drift | observed diagnostic signal | MEDIUM | calibration + lead-lag；F8 fixed overlap 很小 |
| H3 shared-trunk gradient conflict | observed diagnostic signal | MEDIUM | 部分 candidate/mixed cosine conflicting，但 V2 也有 conflict |
| H4 curriculum update imbalance | 未观察到 | LOW | F4 bucket/floor contract 未改变，未形成独立证据 |
| H5 relational over-reliance | 未观察到 | LOW | ratios 较低且均为 NO_CLEAR_SIGNAL |
| H6 role-selection shift | observed diagnostic signal | MEDIUM | role divergence share 74.4%，频率发生明显迁移 |
| H7 endgame conversion shift | 未观察到统一信号 | LOW | M2/M3 方向不一致，不能作为稳定根因 |
| H8 mixed-ecology specialization | observed diagnostic signal | MEDIUM | mixed drift 与 bucket interaction 明显 |

没有任何 H1-H8 被标记为 `PROVEN`；evidence matrix 明确设置 `no_proven_cause_claim=true`。

## 13. 唯一路由与保留项

Router 输出唯一下一实验：

`D2_gradient_conflict_mitigation_design`

保留默认设置：

- curriculum：`KEEP FIXED`
- network：`KEEP 128-128`
- reward：`KEEP terminal_rank`

选择 D2 的依据是 fixed-batch shared-trunk gradient interaction 形成可操作的中等置信度信号；这不是允许立即训练或修改当前 checkpoint。后续 D2 仍需独立设计、隔离变量并重新通过 formal gate。

## 14. No-update proof

`NO_UPDATE_PROOF=PASS`：

- `optimizer_constructed=false`
- `optimizer_updates=0`
- `optimizer_step_calls=0`
- `new_checkpoint_count=0`
- protected checkpoint bytes unchanged：`true`
- protected parameter digests unchanged：`true`

完整证据：`runs/strategy_diagnostics/stage_f12/no_update_proof/` 和 `runs/strategy_diagnostics/stage_f12/summary.json`。

## 15. 验证结果

| Command | Result |
|---|---|
| `python -m pytest -q` | PASS — 267 passed |
| `ruff check src tests scripts validation` | PASS |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python -m mypy src` | PASS — 65 source files |
| `python scripts/validate_replays.py` | PASS — replay schema fields（no file supplied） |
| F12 pure diagnostic tests | included in pytest; PASS |
| 128-row frozen gradient deterministic probe | PASS；digest `72ff9a188e5bcf5f50e1e19d3316ede27cb6482960d9d56b4f42107e8dedee46` |
| single-seed expanded worker deterministic probe | PASS；digest `8615175e6dcf4f0ca066d8894e23470beeeeb1ddc891af2f2ca91693d13d1766` |

F12 intrinsic validation：public boundary、frozen rollout finite、gradient finite、expanded M2 minimum、expanded M3 minimum 均 PASS。

## 16. 实现与归档文件

本次新增的可审计实现：

- `src/puerto_rico/rl/stage_f12.py`：纯统计/诊断 helper，无 core/game rule 或 PyTorch trainer 依赖。
- `scripts/run_stage_f12_diagnostics.py`：只读 runner、模型冻结加载、状态 bundle、rollout、counterfactual、expanded table、no-update proof。
- `tests/training/test_stage_f12_diagnostics.py`：F12 helper 单元测试。
- `prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md`：本次实际执行 Prompt，已位于规范归档目录。

大型运行产物均保留在 `runs/strategy_diagnostics/stage_f12/`，未加入 Git；历史 Prompt 文件未删除、未重新编号、未纳入本次提交。
