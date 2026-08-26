# PPO Stage D Opponent Curriculum Training — Final Report

**状态：COMPLETE / PASS**

**完成时间：2026-08-27**

**实际执行 Prompt：** `prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md`
**暂停记录：** `reports/12_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_REPORT.md`

## 1. 执行范围

本报告记录 Stage D 对手课程训练、阶段 gate、checkpoint 选择、暂停/恢复、确定性、恢复连续性和最终 holdout。训练从 Stage C 冠军 checkpoint `A_terminal_rank_500k` 开始：

- 起始 global step：`500,000`
- 起始 checkpoint SHA-256：`48D445D4F07E3A650372F2DB9976FCDD151F936C5F66A8F098E4828A472960CD`
- reward：`terminal_rank`
- ruleset：`basic-4p-v1`
- observation schema：`2`
- action schema：`3`
- active learner：Stage D PPO policy `D`
- frozen comparison policy：Stage C PPO policy `A`
- frozen opponent lanes：`R=RandomBot`、`S=StrategicHeuristicBot`、`A/B/C=历史 PPO checkpoint`

保持了共享 `128-128 ReLU` 网络、action masking、persistent lane、canonical seat、完整 optimizer/policy/value/global/schema resume 约束。未把 hidden plantation deck 顺序或对手 secret VP 暴露给 normal/RL observation。

## 2. 最终 checkpoint 与暂停恢复

最终使用的 checkpoint：

```text
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt
SHA-256: DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
global step: 1,300,000
update: 641
episode cursor: 6,568
```

按暂停要求，已在安全 checkpoint `1,150,000`（SHA-256 `38DDBD9ADD6CB2058759F9AF45D3DC85E34FE9592011C2540AC2B5CA9C390F1A`）留下记录；随后通过 `scripts/resume_stage_d.py` 从该状态继续到 `1,300,000`。恢复后的 checkpoint、optimizer state 和 phase3 gate 均已验证。`runs/ppo_baseline/stage_d_curriculum/pause_state.json` 已更新为 `FINAL_HOLDOUT_COMPLETE`，因此后续仍可定位完整恢复链路。

最终 checkpoint health：

```text
nan_count=0
inf_count=0
illegal_actions=0
empty_mask_failures=0
```

## 3. 三阶段训练与 gate

| Phase | 训练区间 | 对手组成 | checkpoint 选择 | Gate |
|---|---:|---|---:|---|
| Phase 1 | 500k → 750k（+250k） | R + R + S | 550k | PASS |
| Phase 2 | 550k → 800k（+250k） | R + S + S | 800k | PASS |
| Phase 3 | 800k → 1.3M（+500k） | 7 个课程混合 | 1.3M | PASS |

Phase 1 选中 550k 而非最新 750k，因为 milestone/full validation 显示较晚 checkpoint 在 `D+RRR` 上退化。Phase 2 选中 800k，因为 800k 在四种 R/S 混合协议上恢复并超过 gate。Phase 3 通过 900k、1.05M、1.3M milestone 逐步筛选，最终选择 1.3M。

Phase 3 全部 500,000 training samples 的实际组成：

| Composition | Samples | Share |
|---|---:|---:|
| A+B+C | 43,317 | 8.6634% |
| R+A+S | 79,984 | 15.9968% |
| R+B+S | 75,820 | 15.1640% |
| R+C+S | 84,631 | 16.9262% |
| S+A+B | 71,037 | 14.2074% |
| S+A+C | 76,505 | 15.3010% |
| S+B+C | 68,706 | 13.7412% |

三阶段训练均无 NaN、Inf、illegal action 或 empty-mask failure；learner/opponent seat coverage 完成平衡检查。

## 4. Final holdout

Holdout 使用固定 unseen seed `14000–14063`，每个协议 64 seeds、1,536 games；D 与冻结的 A baseline 同局比较，采用 deterministic masked argmax、exact tie。`rank improvement` 定义为 baseline rank 减去 D rank，正数表示 D 更好。

| Eval | D first | D rank | D VP | D margin | Δ first | Δ rank | Δ margin | D seat-rank range |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 D+RRR | 0.932943 | 1.080729 | 37.727 | -0.283 | +0.216797 | +0.289062 | +1.420 | 0.039062 |
| E2 D+SRR | 0.287760 | 1.728516 | 42.455 | -9.135 | +0.268880 | +0.345052 | +16.639 | 0.049479 |
| E3 D+SSR | 0.115885 | 2.560547 | 38.956 | -14.617 | +0.111979 | +0.408203 | +10.284 | 0.085938 |
| E4 D+SSS | 0.054688 | 3.378906 | 32.387 | -13.316 | +0.054688 | +0.417969 | +7.000 | 0.203125 |
| E5 D+ABC | 0.974609 | 1.025391 | 21.672 | -0.142 | +0.921875 | +1.936849 | +14.553 | 0.015625 |
| E6 D+SAB | 0.365885 | 1.756510 | 44.008 | -5.597 | +0.361979 | +1.268229 | +19.494 | 0.067708 |
| E7 D+SAC | 0.146484 | 1.932943 | 46.283 | -14.505 | +0.145833 | +0.895182 | +20.637 | 0.054688 |
| E8 D+SBC | 0.376302 | 1.666016 | 42.425 | -6.358 | +0.371745 | +0.882812 | +14.754 | 0.072917 |

Holdout 结论：D 在八个协议中均提升 first-place rate 和平均 rank；在含 StrategicHeuristicBot 的协议中也明显改善 margin。D+ABC 具有很高的排名表现，但 VP 不是跨协议可直接比较的唯一强度指标，应以 protocol 内的 paired comparison 和 rank 为主。

## 5. Pairwise 与解释边界

在 E5 的 1,536 局中，D 对历史 PPO：

- D vs A：`1503 / 32 / 1`（D better / A better / tie），D win rate `0.978516`；
- D vs B：`1536 / 0 / 0`，D win rate `1.000000`；
- D vs C：`1529 / 7 / 0`，D win rate `0.995443`。

这证明 D 已击败 A/B/C 的冻结同代策略对手，但不应据此宣称 D 普遍强于 StrategicHeuristicBot：混合协议中的直接 D-vs-S 结果分别为 E6 `563/966/7`、E7 `220/1311/5`、E8 `576/958/2`。因此本阶段结论是“通过相对于 A 的 Stage D gate，并显著提升历史 PPO cross-play”，而不是“击败所有 S”。

## 6. Determinism、恢复与产物

- Phase 1、Phase 2、Phase 3 均执行双进程 deterministic evaluation；每个协议的 canonical rows hash 在两进程间完全一致。
- Phase 3 最终 8 个协议的 rows hash：

```text
D+ABC A2AC618BFFBC577D977E54C471BD121EA02440E84E37F6528C31CE3559CC99C1
D+RRR 53BB3423EEAD62ADFEA6DF65F722489D77FBFC3BED9A0F8389466B73C0C0A8B6
D+SAB 602C290A1B00D70DAE5A8AB1853F7D17D72AA6EEB44444B427E3E1C17020A041
D+SAC 1A6A1186F8A4DB1D36EFFE434950F56486C0BCDFEE6A47CD4A1B00CD33195E19
D+SBC 1BCB6093B92E01C2D7AA8E0A2F6735FC5B961C4BA32639B9768DD38EA9058144
D+SRR 5809220E9DCF185DFF4E068DD37B29D47A221FB20A25C870EE167F855590DA80
D+SSR B1BED5D1A00B951A7F9865DD8E943D9234DC425705B36AFD44C5D7B2E90E9C1C
D+SSS C5F8A5A0C7685B1A7DF6EBABB710F0B7721597F51F5BB95BC3241B008B9D2345
```

- Phase 1 recovery：从 550k 恢复到 554,096 / 558,192，两条进程和 validator 均 PASS，optimizer state entries=`8`。
- Phase 2 recovery：从 800k 恢复到 804,096 / 808,192，PASS，optimizer state entries=`8`。
- Phase 3 recovery：从 1.3M 恢复到 1,304,096 / 1,308,192，PASS，optimizer state entries=`8`。
- Final holdout artifact：`runs/ppo_baseline/stage_d_curriculum/final_holdout/step_001300000/summary.json`
- Gate artifacts：`phase1/phase1_gate.json`、`phase2/phase2_gate.json`、`phase3/phase3_gate.json`

## 7. 验证命令

| Command | Result |
|---|---|
| `python -m pytest -q` | PASS — 130 passed |
| `ruff check src tests scripts` | PASS |
| `python -m compileall -q src scripts tests` | PASS |
| targeted `mypy` on Stage D scripts/module/tests | PASS — 7 files |
| `python scripts/play_random_games.py --games 10 --seed 0` | PASS — 2,570 decisions |
| `python scripts/validate_replays.py` | PASS — replay schema fields |
| `python scripts/benchmark_env.py --games 10` | PASS — 129.50 games/s, 33,281.19 decisions/s, p50 0.007469s/game, p95 0.009908s/game |

完整 `mypy src scripts tests` 仍有两个既有工具层问题：`scripts/benchmark_env.py` 缺少 psutil stubs，以及 `scripts/evaluate_stage_c5.py` 同时被发现为顶层模块和包模块。Stage D 定向 mypy 已通过；本阶段未引入新的 Stage D 类型错误。

## 8. 归档与 Git

- 本次 Prompt 已存在并沿用：`prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md`，未重复复制。
- 暂停中间报告保留为不可覆盖历史：`reports/12_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_REPORT.md`。
- 本最终报告归档为：`reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md`。
- `AGENTS.md` 保留在仓库根目录。
- 未修改 `main`，未创建或移动正式 Tag，最终是否 merge 由用户决定。
- `runs/`、checkpoint、replay/训练缓存均未加入 Git；暂停记录和训练产物按项目规则保持为本地运行产物。

**最终结论：Stage D 对手课程训练、gate、最终 holdout、确定性和恢复验证全部完成；最终 checkpoint 可作为下一阶段 self-play / league 评测的候选起点。**
