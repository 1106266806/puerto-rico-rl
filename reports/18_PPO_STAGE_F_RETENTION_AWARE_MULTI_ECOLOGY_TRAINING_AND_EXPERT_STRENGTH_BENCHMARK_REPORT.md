# PPO Stage F Retention-Aware Multi-Ecology Training and Expert Strength Benchmark

执行日期：2026-08-28（Asia/Shanghai）  
执行 Prompt：`prompts/15_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_PROMPT.md`  
本报告：`reports/18_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_REPORT.md`

## Executive result

- Stage F PPO 已从 D0-derived safe checkpoint 完成到 `1,500,000` global env steps，未超过 `+200,000` budget。
- 训练健康指标 PASS：NaN、Inf、illegal action、empty mask 均为 `0`；early-stop 未触发。
- 两层 checkpoint selection 选出 `StageF_best`：step `1,450,000`。step `1,500,000` 保留为 latest，没有被直接当作 best。
- 正式 F1–F12 holdout 已完成，但最终 G1–G9 为 `DO NOT PROMOTE`；D0 继续作为 champion。
- Expert Bots 在本 Prompt 15 的 Track A 训练中按要求进入 opponent pool：`YES`。这是 Prompt 15 明确授权的 frozen v3 pool 使用，不代表它们来自或改变了历史 PPO snapshot pool。
- 本轮没有新增第三个 Expert Bot；只有冻结的 `SLD_v2`、`QB_v2`、`HHE_v2`。
- 本轮 Stage F 执行没有新的 response-stream disconnect，也没有重复启动第二份训练。已有产物均保留。

## 1. Starting point and continuity

正式 D0 身份保持不变：

| 项目 | 值 |
|---|---|
| D0 checkpoint | `runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt` |
| D0 global step | `1,300,000` |
| D0 SHA-256 | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| PPO contract | `terminal_rank`, hidden dims `128-128` |
| ruleset / schemas | `basic-4p-v1`, action `3`, observation `2` |

训练开始前已存在的 Stage F smoke continuation 为：

1. D0 `1,300,000` → `1,302,048`；
2. 从该 safe checkpoint 自动 resume → `1,304,096`；
3. 正式长跑从 `step_001304096.pt` 开始，SHA-256 为 `6ED9F44BA9EA57CD06135B18ACFBE3FDCB7C01474F25D487DE76167E53C5B250`。

正式训练命令：

```text
python scripts/train_stage_f.py --additional-steps 195904
```

没有使用失败的 Stage E `1.55M` checkpoint，没有 reset、删除、覆盖历史，也没有重复启动训练。

最终连续性：

| 字段 | 最终值 |
|---|---:|
| global env steps | `1,500,000` |
| PPO update count | `743` |
| episode cursor | `7,751` |
| curriculum cursor | `7,751` |
| seed cursor | `7,751` |
| optimizer state entries | `8` |
| new historical snapshots | `0` |
| frozen historical IDs | `D0, A, B, C` |

最终 latest checkpoint：`runs/ppo_baseline/stage_f_retention_multiecology/checkpoints/step_001500000.pt`  
SHA-256：`7D3412613CE09066A388E7C97200D5BA694E4835A30A16995ABB766DAA73056A`

## 2. Implementation delivered

本阶段新增/修改的逻辑包括：

- `configs/ppo_stage_f_retention_multiecology.json`：D0、frozen pool、seed namespace、20-slot curriculum、floors、milestones、guards、formal F1–F12 和分类阈值。
- `src/puerto_rico/rl/expert_strength.py`：EB1–EB7 正式 strength benchmark、balanced seats、bootstrap CI、分类、direct/mixed pairwise evidence 和本地战报。
- `src/puerto_rico/rl/stage_f.py`：四生态 scheduler、frozen Expert Bot factories、checkpoint state、RNG、floor/selection/early-stop helpers。
- `src/puerto_rico/rl/stage_f_eval.py`：Q1–Q10 milestone、F1–F12 formal protocols、retention/conversion/strategic/expert gate。
- `scripts/train_stage_f.py`：D0 resume、optimizer/cursor/RNG/registry continuation、safe checkpoint、milestone evaluation、early-stop。
- `scripts/prepare_stage_f_promotion.py`：归一化 milestone 并执行 latest-not-privileged 的两层候选选择。
- `scripts/validate_stage_f_recovery.py`：checkpoint continuity 与 deterministic digest 验证。
- `scripts/complete_stage_f_gate.py`：正式 gate、promotion decision 和 Stage F local battle reports。
- `tests/training/test_stage_f_multiecology.py`：配置、seed、bucket、Expert assignment、early-stop、selection 和 formal gate 回归覆盖。

## 3. FORMAL EXPERT BOT STRENGTH BENCHMARK

这是独立的 strength benchmark，不是 calibration。命令为：

```text
python scripts/benchmark_expert_strength_stage_f.py --workers 4 --bootstrap-replicates 400
```

首次正式运行共 `5,760` games：

| Suite | Table games | Coverage |
|---|---:|---|
| EB1 SLD/QB/HHE + RRR | 1,152 | direct |
| EB2 SLD/QB/HHE + SSS | 1,152 | direct |
| EB3 SLD/QB/HHE + D0³ | 1,152 | direct |
| EB4 SLD/QB/HHE + ABC | 1,152 | direct |
| EB5 Expert triple + R | 384 | mixed |
| EB6 Expert triple + S | 384 | mixed |
| EB7 Expert triple + D0 | 384 | mixed |

首次运行耗时 `2,682.191s`（约 44.7 分钟），每组均满足至少 384 games，座位 permutations 平衡。之后只用 `--reuse-rows` 重算了一次分类摘要；没有重新跑 games。

### Classification thresholds

原始 metric 的 `average_score_margin` 定义为相对于该桌最高分的差值，因此其理论上不大于 `0`。在审计结果后，将配置中的阈值修正为语义一致的：DOMINANT `>= -1 VP`、STRONG `>= -3 VP`、COMPETITIVE `>= -7 VP`。修正只影响分类解释，没有改变任何 row、game、seed 或 checkpoint。

### Bootstrap metrics and 95% CI

| Suite | Bot | Classification | First place (95% CI) | Avg rank (95% CI) | Score margin (95% CI) |
|---|---|---|---|---|---|
| EB1 | SLD_v2 | DOMINANT | 0.992 [0.984, 1.000] | 1.008 [1.000, 1.018] | -0.036 [-0.086, 0.000] |
| EB1 | QB_v2 | DOMINANT | 0.990 [0.976, 1.000] | 1.010 [1.000, 1.021] | -0.055 [-0.138, 0.000] |
| EB1 | HHE_v2 | DOMINANT | 0.919 [0.891, 0.948] | 1.115 [1.068, 1.162] | -0.401 [-0.609, -0.200] |
| EB2 | SLD_v2 | WEAK | 0.237 [0.198, 0.286] | 2.589 [2.471, 2.703] | -8.448 [-9.261, -7.671] |
| EB2 | QB_v2 | WEAK | 0.031 [0.016, 0.047] | 3.372 [3.297, 3.440] | -14.417 [-15.081, -13.723] |
| EB2 | HHE_v2 | WEAK | 0.052 [0.031, 0.076] | 3.464 [3.378, 3.544] | -12.904 [-13.605, -12.210] |
| EB3 | SLD_v2 | DOMINANT | 0.971 [0.953, 0.990] | 1.029 [1.013, 1.044] | -0.065 [-0.107, -0.029] |
| EB3 | QB_v2 | DOMINANT | 0.927 [0.904, 0.953] | 1.138 [1.094, 1.203] | -0.312 [-0.440, -0.203] |
| EB3 | HHE_v2 | DOMINANT | 0.839 [0.805, 0.875] | 1.388 [1.294, 1.487] | -0.792 [-0.995, -0.594] |
| EB4 | SLD_v2 | DOMINANT | 0.794 [0.760, 0.823] | 1.211 [1.174, 1.247] | -0.411 [-0.464, -0.357] |
| EB4 | QB_v2 | COMPETITIVE | 0.505 [0.466, 0.547] | 1.914 [1.789, 2.047] | -3.875 [-4.375, -3.437] |
| EB4 | HHE_v2 | COMPETITIVE | 0.375 [0.331, 0.417] | 2.109 [2.029, 2.206] | -4.188 [-4.682, -3.713] |
| EB5 | SLD_v2 | UNRESOLVED (point STRONG) | 0.693 [0.651, 0.729] | 1.417 [1.359, 1.482] | -2.742 [-3.386, -2.181] |
| EB5 | QB_v2 | WEAK | 0.180 [0.156, 0.203] | 2.151 [2.086, 2.219] | -10.581 [-11.224, -9.919] |
| EB5 | HHE_v2 | WEAK | 0.130 [0.101, 0.161] | 2.544 [2.453, 2.628] | -14.120 [-15.512, -12.853] |
| EB6 | SLD_v2 | WEAK | 0.281 [0.234, 0.326] | 2.174 [2.115, 2.232] | -7.779 [-8.666, -6.830] |
| EB6 | QB_v2 | WEAK | 0.081 [0.047, 0.115] | 3.034 [2.938, 3.120] | -13.396 [-14.401, -12.456] |
| EB6 | HHE_v2 | WEAK | 0.044 [0.029, 0.062] | 3.260 [3.187, 3.331] | -15.516 [-16.185, -14.737] |
| EB7 | SLD_v2 | STRONG | 0.706 [0.648, 0.763] | 1.430 [1.341, 1.516] | -2.008 [-2.438, -1.510] |
| EB7 | QB_v2 | WEAK | 0.086 [0.057, 0.117] | 2.951 [2.812, 3.094] | -14.547 [-15.719, -13.268] |
| EB7 | HHE_v2 | WEAK | 0.081 [0.052, 0.115] | 3.102 [2.964, 3.221] | -16.510 [-17.784, -15.341] |

完整原始 rows、summary、CI、classification 和 manifest 保存在 `runs/expert_bot_strength/stage_f/`（Git ignored）。

### Pairwise matrix and style findings

- direct matrix：6 cells（每个 Expert 对 Strategic 和 D0）；mixed matrix：9 cells，且标明 direct/mixed source。
- direct vs D0 outrank rates：SLD `98.96%`，QB `95.05%`，HHE `85.68%`。
- direct SLD vs Strategic 为 `46.61%` vs `53.13%`；说明 Strategic 在该桌面仍有竞争力。
- mixed SLD vs D0 为 `81.25%`，SLD vs QB `79.51%`，SLD vs HHE `81.68%`。
- 主要结论：Expert Bots 对 RRR/D0 direct tables 很强，但在 SSS 和 mixed Strategic tables 上显著变弱；SLD 是 mixed ecology 中最稳定的 Expert，QB/HHE 需要后续策略修复。

本轮 benchmark 本身没有把 Expert Bot 训练进任何模型；其 manifest 的 `expert_bots_in_track_a_training` 为 `false`。Prompt 15 的 Stage F PPO run 单独记录为 `true`，两者保持隔离。

## 4. STAGE F PPO TRAINING

### Curriculum contract

固定 20-slot schedule 的目标比例为：HISTORICAL `25%`、STRATEGIC_HEAVY `30%`、HUMAN_EXPERT_STYLES `25%`、MIXED_ANCHORS `20%`；slot floor 校验 PASS。

实际按 env samples 统计的比例为：

| Bucket | Actual samples | Required floor | Result |
|---|---:|---:|---|
| HISTORICAL | 18.6245% | 20% | FAIL |
| STRATEGIC_HEAVY | 32.1640% | 25% | PASS |
| HUMAN_EXPERT_STYLES | 26.9150% | 20% | PASS |
| MIXED_ANCHORS | 22.2965% | 15% | PASS |

因此 `bucket_floor_check` 的总体结果为 `FAIL`。原因是当前 scheduler 按 episode/slot 固定比例选择 composition，而不同 ecology 的 episode length 不同，导致按 env sample 加权后 HISTORICAL 低于 20%。该问题已记录，没有通过篡改结果或删除产物掩盖；后续应专门修复 sample-weighted quota，再开新的训练 Prompt。

Frozen opponent registry：

- historical：`D0, A, B, C`，`new_historical_snapshots=0`；
- Expert：`SLD_v2`, `QB_v2`, `HHE_v2`，registry hash `967FFD015B874B527555F4AD16EA06D811196A7223FC18D0C7B1712C6958D745`；
- Expert v3 config hashes：SLD `474DA84F43E830781DFAA0E753D9519C957ECE2D5120CF5E7F0625F060CDCBFC`，QB `7754E25BC1E4F0450D731DD204C28AEAF076775FEC19FA132E790916A21C86C0`，HHE `3DE312A4E8A7D5E72189480C150411B144CD7304AA938B7043DE23342CAA3A77`。

### Milestone retention table

数值为 candidate 相对 fresh same-seed D0 的 delta；rank improvement 为正表示 candidate 排名更好。

| Step | SSS rank | SSS margin | SSS conversion | RRR rank | ABC rank | D0 improved metrics | Expert improved | Hard pass |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1,325,000 | -1.1250 | -7.2500 | -0.0011 | -0.0417 | 0.0000 | 3 | 1 | NO |
| 1,350,000 | -0.7500 | -3.0000 | 0.0347 | -0.0417 | -0.0208 | 3 | 0 | NO |
| 1,375,000 | -1.3750 | -9.6250 | 0.0191 | -0.1875 | -0.0208 | 1 | 0 | NO |
| 1,400,000 | -0.7500 | -5.1250 | -0.0205 | -0.1875 | -0.2500 | 3 | 0 | NO |
| 1,450,000 | 0.1250 | 6.5000 | 0.1056 | -0.0625 | 0.0000 | 3 | 3 | YES |
| 1,500,000 | 0.3750 | 4.0000 | 0.0407 | 0.0000 | 0.0000 | 3 | 3 | YES |

所有 milestone 的 health 均为 `0/0/0/0`。六次 early-stop flags 全部为 `false`，没有连续两个同时满足 SSS rank regression、margin regression 和 conversion guard FAIL 的 milestone。

Role guard 使用 Prompt-compliant semantics：role distribution 极端漂移只有在同时出现 outcome 与 conversion 恶化时才阻断，不强制模仿 D0。长跑父进程已在 role guard 修正前加载；收尾阶段使用已保存 Q2 metrics 重新归一化该诊断 guard，没有重跑训练或 games。

## 5. Two-layer selection and formal promotion

`prepare_stage_f_promotion.py` 重新归一化所有 milestone 后的 selection：

- eligible：仅 step `1,450,000`；
- rejected：1.325M–1.4M hard behavior gate failure；1.5M 因 `latest_checkpoint_not_privileged` rejection；
- `StageF_best.pt`：`runs/ppo_baseline/stage_f_retention_multiecology/checkpoints/StageF_best.pt`；
- StageF_best SHA-256：`562768521E25516FF5E038B6A60AB620C97E706C4A40A99DCBF4C72E302C4AE4`。

正式 holdout 命令：

```text
python scripts/evaluate_stage_f.py --checkpoint StageF_best.pt --baseline-checkpoint step_001300000.pt --seed-start 85000 --seed-count 16 --workers 4 --bootstrap-replicates 500 --protocol F1_RRR --protocol F2_SRR --protocol F3_SSR --protocol F4_SSS --protocol F5_D0_3 --protocol F6_ABC --protocol F7_S_D0_A --protocol F8_S_S_D0 --protocol F9_EXPERT_TRIPLE --protocol F10_S_SLD_QB --protocol F11_S_QB_HHE --protocol F12_S_SLD_HHE
```

Holdout 共 `3,072` candidate rows + `3,072` fresh-D0 control rows，即 `6,144` games，耗时 `3,517.288s`。结果在 `runs/ppo_baseline/stage_f_retention_multiecology/final_holdout/`。

### Formal F1–F12 results

| Protocol | Games | First delta | Rank improvement | Margin delta | Conversion delta |
|---|---:|---:|---:|---:|---:|
| F1 RRR | 64 | -0.0781 | -0.2344 | -0.1719 | -0.0012 |
| F2 SRR | 192 | -0.0365 | -0.0938 | -1.5573 | 0.0111 |
| F3 SSR | 192 | 0.0260 | -0.0104 | 0.6510 | 0.0234 |
| F4 SSS | 64 | 0.2031 | 0.5000 | 4.4219 | -0.0013 |
| F5 D0³ | 64 | 0.0938 | 0.3438 | 0.5469 | 0.0000 |
| F6 ABC | 384 | 0.0156 | 0.0156 | 0.0990 | -0.1608 |
| F7 S+D0+A | 384 | -0.0130 | -0.2500 | 2.3724 | 0.0215 |
| F8 S+S+D0 | 192 | 0.0208 | -0.2396 | 4.2500 | 0.0466 |
| F9 Expert triple | 384 | 0.1615 | 0.1979 | 0.7188 | 0.0403 |
| F10 S+SLD+QB | 384 | 0.0521 | 0.0208 | 0.7891 | 0.0004 |
| F11 S+QB+HHE | 384 | 0.0365 | -0.0286 | 0.6745 | -0.0002 |
| F12 S+SLD+HHE | 384 | -0.0417 | -0.3333 | -2.6510 | 0.0060 |

### G1–G9 gate

| Gate | Result | Evidence |
|---|---|---|
| G1 required protocols | PASS | F1–F12 all present |
| G2 health | PASS | all four runtime health counters are 0 |
| G3 determinism | PASS | identical recovery validation digest |
| G4 recovery | PASS | model/optimizer/cursors/RNG/registries restored |
| G5 seat stability | PASS | all formal candidate/control seat rank ranges ≤ 1.5 |
| G6 random + historical retention | FAIL | F1 random first-place/rank decline exceeds the configured limits; F6 ABC itself passes |
| G7 SSS retention + conversion | PASS | F4 SSS retained and conversion collapse guard passes |
| G8 D0³ + F7/F8 strategic | FAIL | F5 D0³ passes, but F7/F8 do not satisfy one improved + one non-regressed criterion |
| G9 Expert strength | PASS | F9–F12 no collapse and at least two core protocols improve rank/margin |

正式结论：`DO NOT PROMOTE`。  
`runs/ppo_baseline/stage_f_retention_multiecology/formal_gate/promotion_decision.json` 明确记录 `D0_REMAINS_CHAMPION`。StageF_best 是有诊断价值的候选 checkpoint，不是新的 official champion。

## 6. Recovery, determinism, and local reports

验证文件：`runs/ppo_baseline/stage_f_retention_multiecology/recovery/recovery_determinism.json`。

- recovery：PASS；model、optimizer、global step、update、episode cursor、curriculum cursor、seed cursor、bucket sampler、historical registry、RNG 均存在；两次加载的 counters 和 stage state 相同。
- determinism seeds：`86000–86003`，Q2 same seats；两次 digest 均为 `6564D09583822050FB26B2928B5D7BE4939B17F976542B5D39491DC6AF4FBB60`。
- Stage F local battle reports：6 份，覆盖 D0 vs SSS、StageF vs SSS、D0 vs D0³、StageF vs D0³、StageF vs SLD+QB+HHE、StageF vs S+two Experts。
- Expert strength local reports：4 份。
- 上述 10 份 JSON battle report 均通过 `scripts/validate_replays.py` 的 schema、replay state hash 和 cross-process validation。
- local reports、checkpoint、runs、replay logs、calibration/benchmark artifacts 均由 `.gitignore` 排除。

## 7. Validation commands

| Command | Result |
|---|---|
| `python -m pytest -q` | `175 passed` |
| `ruff check src tests scripts validation` | PASS |
| `python -m compileall -q src scripts tests validation` | PASS |
| targeted `mypy` on Stage F source/scripts | PASS |
| `python scripts/play_random_games.py --games 1000 --seed 0` | PASS; 269,603 decisions |
| `python scripts/benchmark_env.py --games 1000` | PASS; 116.72 games/s, 31,467.85 decisions/s |
| Stage F recovery/determinism | PASS |
| 6 Stage F + 4 Expert local replay reports | PASS |

## 8. Git, archive, and handoff

当前开发 branch：`training/ppo-stage-f-retention-multiecology`。  
`main` 未修改；没有 merge、tag、force push、reset、rebase 或历史改写。

本 Prompt 15 的代码/config/tests 已保存于 commit：

```text
457fec3 feat: add Stage F multi-ecology training and strength benchmark
```

本报告随后作为独立 docs commit 保存：

```text
8b02ce6 docs: record Stage F training and benchmark results
```

最终 handoff metadata commit：`fd2e9cb docs: finalize Stage F handoff metadata`。  
Push status：`PASS`，`origin/training/ppo-stage-f-retention-multiecology` 已建立并包含上述 commits；没有提交用户原有未跟踪 Prompt 文件。

归档检查：

- Prompt 15 已存在且沿用原归档路径：`prompts/15_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_PROMPT.md`；没有重复复制。
- 本次新增 report 使用 reports 最大序号 `17 + 1`：`reports/18_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_REPORT.md`。
- `prompts/`、`reports/` 均存在。
- `runs/`、`.pt`、battle reports、replay logs、benchmark/calibration artifacts 均保持 ignored。
- 用户原有 `prompts/07` 至 `prompts/15` untracked 文件未被 stage 或修改。

最终 promotion 状态：D0 remains champion；是否将当前开发 branch merge 到 `main` 由用户决定。
