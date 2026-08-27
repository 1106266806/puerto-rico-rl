# PPO Stage E.1 Strategic Retention Repair / Human Expert Bot Pool v1

状态：已恢复现场并完成本轮可执行的剩余验证。训练结果未晋级，D0 继续作为官方 champion。

执行 Prompt：`prompts/12_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_PROMPT.md`

本报告：`reports/15_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md`

## 1. 断线恢复与现场判断

断线前已经完成了 Prompt 12 的主要实现、Track A 的实际训练/quick evaluation、Track B 的 Expert Bot 实现与校准，以及本地 battle reports。断线发生在最终汇总尚未返回阶段；现场没有被 reset，也没有删除或覆盖已有 checkpoint、evaluation、calibration 或 battle report。

恢复检查结果：

- 当前 branch：`feature/ppo-stage-e1-retention-expertbots`
- `runs/ppo_baseline/stage_e1_retention_repair/`：存在
- Python 训练进程：不存在；没有重复启动第二份训练
- `runs/ppo_baseline/pause_state.json`：存在，`status=EARLY_STOPPED`
- E.1 子目录下没有另一个 `pause_state.json`；以根目录 pause state 为事实源
- pause state 中的 `global_step=1375000`、`update_count=680`、`episode_cursor=7039`
- 最近完成的 quick evaluation：`quick_eval/step_001375000`

本轮没有从 D0 重新训练，也没有使用失败的 Stage E 1.55M checkpoint 作为起点。此前为切换到恢复进程，训练回退到最后一个安全保存的 1.350M checkpoint；其后尚未安全保存的约 14k steps 没有被采纳，这是安全恢复的正常回退，不是从 D0 重跑或并行重复训练。

## 2. Checkpoint 与 resume continuity

起始 champion：

```text
id: D0
checkpoint: runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt
global step: 1300000
SHA-256: DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

本轮最新 safe checkpoint：

```text
checkpoint: runs/ppo_baseline/stage_e1_retention_repair/checkpoints/latest.pt
global step: 1375000
SHA-256: 30CBC5C0700598D36C2033C7C5441B067213AF5238CB4F65C16093C93FCA2226
```

Checkpoint 现场检查确认：

- `global_env_steps=1375000`
- `update_count=680`
- `episode_cursor=7039`
- optimizer state 存在，包含 8 个 optimizer state entries 和 1 个 parameter group
- `stage_e_state` 的 `next_episode_id=7039`，curriculum cursor 与 episode cursor 连续
- historical registry 仍为初始 `D0/A/B/C`，`max_new_snapshots=0`，没有偷偷加入新 opponent
- seed cursor 按 `training_seed.base + stride * episode_id` 从连续 episode cursor 恢复
- `runs/ppo_baseline/stage_e1_recovery_check_validation.json`：`status=PASS`
- recovery validation 确认 optimizer loaded、starting counters、same final counters、same stage state、same final checkpoint bytes 均通过

因此本次 resume continuity 为 PASS：optimizer state、global step、update count、episode cursor、curriculum cursor、seed cursor 和 historical/frozen opponent registry 均保持连续。

## 3. Track A — Stage E.1

配置保持 Prompt 12 要求：

- additional budget：最多 200k steps；实际因 early-stop 完成 75k additional steps，最终为 1.375M
- curriculum：Historical/Self-play 35%、Mixed Strategic 35%、Strategic-heavy 30%
- 三个 bucket 的实际采样比例：`0.27532 / 0.3881467 / 0.3365333`，均高于 25% minimum
- historical pool：只保留 D0、A、B、C；不创建新 snapshot
- Expert Bots 不在训练 opponent pool、promotion gate 或 checkpoint selection 中
- quick seeds：31000–31003；formal：32000–32007；holdout：33000–33015；determinism：34000–34003；recovery：35000–35003；calibration：36000–36007；battle reports：37000–37004
- seed namespace overlap 检查：PASS；此前正式范围排除数量：968

### Milestone 结果

| Global step | SSS first-place delta | SSS average-rank improvement | D0 first-place delta | D0 rank improvement | Random | Historical | Strategic |
|---:|---:|---:|---:|---:|---|---|---|
| 1,325,000 | 0.0000 | -0.3125 | +0.0625 | 0.0000 | PASS | PASS | FAIL |
| 1,350,000 | -0.0625 | -0.5000 | +0.2500 | +0.8125 | PASS | PASS | FAIL |
| 1,375,000 | -0.0625 | -0.3750 | -0.1250 | -0.1250 | PASS | PASS | FAIL |

1.350M 与 1.375M 连续两个 milestone 同时满足：

```text
SSS first-place delta < -0.05
SSS average-rank improvement < -0.25
```

所以 early-stop guard 正确触发：

```text
failure_flags: [false, true, true]
triggered: true
triggered_milestone_index: 2
```

训练日志最终记录：`E1 EARLY STOP at global step 1375000`。health 结果为 `illegal_actions=0`、`empty_mask_failures=0`、`NaN=0`、`Inf=0`。

### Retention 与 checkpoint selection

- RRR retention：所有已完成 milestone PASS；1.375M quick eval 的 E+RRR 为 first `0.9062`、average rank `1.104`、margin `-0.375`
- SRR：N/A。Prompt 的最终模板列出该字段，但本轮配置没有独立 SRR protocol；不伪造结果
- SSR：N/A。同上
- SSS retention：FAIL；1.375M 为 first `0.0000`、average rank `3.500`、margin `-17.812`
- D0³ improvement：1.325M 为 first `+0.0625`、rank `0.0000`、margin `-0.375`；1.350M 三项分别为 `+0.2500`、`+0.8125`、`+1.4375`；1.375M 三项分别为 `-0.1250`、`-0.1250`、`-0.5000`
- ABC retention：PASS；1.375M quick eval 的 E+ABC 为 first `1.0000`、average rank `1.000`、margin `0.000`
- best selector：`candidate_count=3`，`selected=null`，`status=NO_RETENTION_SAFE_CHECKPOINT`
- E1R_best：不存在；`latest != best` 约束没有被绕过
- formal G1–G9：未执行 promotion gate。原因是没有任何 retention-safe、非 latest 的 E1R_best；对 strategic-fail checkpoint 强行运行并晋级会违反 Prompt 12 的 hard guard

Track A 结论：`FAIL`（训练流程、early-stop、恢复与诊断完成；strategic retention 未修复，因此不晋级）。

官方 champion after task：`D0`。

## 4. Track B — Human Expert Bot Pool v1

本轮只新增两个 Expert Bots，没有新增第三个 Hacienda/Hospice Expert Bot：

- `SingleLuxuryDiversifiedBot`（SLD）
- `QuarryBuildingBot`（QB）

共享 tactical layer 已实现并在解释字段中记录：

- `TRADE_LOCK`
- `CAPTAIN_DENIAL`
- `MAYOR_COLONIST_SWING`

两套 Bot 均使用 rules-visible observation、稳定的 masked action selection 和 deterministic tie-break；不读对手 secret VP，不读 hidden plantation deck 顺序。`validation.json` 中 hidden mutation 后 action 保持相同、observation unchanged、battle hash 相同，且 `track_a_isolated=true`、`pool_integrity=true`。

### Behavior / calibration 结果

校准目录：`runs/expert_bot_calibration/v1/`

- 6 个 suite，每个 192 局，共 1,152 局
- 8 个 calibration seeds：36000–36007
- bootstrap replicates：100
- `trained=false`
- manifest 明确记录 Expert Bots absent from Stage E.1 training and promotion
- `validation.json`：PASS

| Suite | Bot / opponent | First-place | Average rank | Average VP |
|---|---|---:|---:|---:|
| SLD vs Random | SLD | 0.9531 | 1.1146 | 54.12 |
| SLD vs Strategic | SLD | 0.2188 | 2.7812 | 33.84 |
| QB vs Random | QB | 0.8958 | 1.1458 | 41.40 |
| QB vs Strategic | QB | 0.0000 | 3.9375 | 23.03 |
| Expert crossplay | SLD | 0.2188 | 1.9688 | 39.96 |
| Expert crossplay | QB | 0.0677 | 2.7500 | 32.20 |
| Expert history crossplay | SLD | 0.8333 | 1.2188 | 32.54 |
| Expert history crossplay | QB | 0.0417 | 3.2344 | 18.49 |

SLD：`CALIBRATED`（行为实现与场景/隐藏信息/确定性要求匹配；对 StrategicHeuristicBot 的强度表现记录为后续调优信号）。

QB：`CALIBRATED`（行为实现与场景/隐藏信息/确定性要求匹配；对 StrategicHeuristicBot 的强度表现记录为后续调优信号）。

Behavior match：`MATCHES DESIGN`；战力结果不被错误解释为规则行为校准通过或失败。

### Local battle reports

目录：`runs/game_reports/expert_bots_v1/`

所有报告均标记为 `LOCAL ONLY / GIT IGNORED`，且 manifest 的 `expert_bots_in_stage_e1_training=false`。

| Game | Seed | Final scores | Rounds | State hash |
|---|---:|---|---:|---|
| SLD vs RRR | 37000 | `0:78, 1:27, 2:23, 3:21` | 24 | `7b63cde3…f4f66` |
| SLD vs SSS | 37001 | `0:32, 1:43, 2:41, 3:28` | 13 | `c247c7f7…0dde1` |
| QB vs RRR | 37002 | `0:47, 1:20, 2:14, 3:18` | 18 | `5323abb0…6af23` |
| QB vs SSS | 37003 | `0:21, 1:35, 2:35, 3:41` | 12 | `2c52305d…caf4d` |
| SLD + QB + R + S | 37004 | `0:46, 1:37, 2:24, 3:58` | 16 | `31d67045…2ff1c` |

Expert Bots used in E1R training：**NO**。

## 5. 验证命令与结果

本次恢复后完成的验证：

```text
python scripts/select_stage_e1_best.py ...                         PASS/expected exit 2: NO_RETENTION_SAFE_CHECKPOINT
python scripts/evaluate_stage_e1.py ... (quick seeds, repeat)      PASS
python scripts/validate_stage_e1_determinism.py ...                PASS
python -m pytest -q                                                149 passed
python -m ruff check src tests scripts validation                  PASS
python -m compileall -q src scripts validation                     PASS
python -m mypy <15 Stage E.1/Expert Bot files>                     PASS
python scripts/play_random_games.py --games 1000 --seed 0         PASS; 269603 decisions
python scripts/validate_cross_process_replay.py --games 20         PASS; 40 configurations, 10618 decisions
python scripts/validate_replays.py                                 PASS; schema fields
python scripts/benchmark_env.py --games 10                         PASS
```

Benchmark snapshot：

```text
games/s=127.24
decisions/s=32701.65
mean decisions/game=257.00
p50 simulation time/game=0.007538s
p95 simulation time/game=0.010350s
RSS memory=unavailable (environment lacks psutil)
```

## 6. Git 与归档

当前 branch：`feature/ppo-stage-e1-retention-expertbots`

实现 commit：

```text
a7b64b1 feat: add Stage E1 retention repair and expert bot pool
1c98bdb docs: record Stage E1 recovery and expert bot validation
```

Push status：YES。以上两个 commit 已通过普通 `git push -u origin feature/ppo-stage-e1-retention-expertbots` 推送到 `origin/feature/ppo-stage-e1-retention-expertbots`；首次连接重置后第二次普通 push 成功。未修改 `main`，未 merge，未 tag，未 force push，未改写历史。实现 commit 只包含本任务代码、测试、配置和架构文档；用户原有未跟踪 Prompt 07–12 没有被 stage 或 commit。`runs/`、checkpoint、battle reports、replay logs 和 calibration artifacts 继续由 Git ignore。

本 Prompt 已使用已有归档文件，不重复复制：

```text
prompts/12_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_PROMPT.md
```

本报告使用新的 reports 编号 15：

```text
reports/15_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md
```

## 7. 最终判定与后续建议

最终判定：

- Track A workflow：PASS（配置、curriculum、checkpoint、early-stop、recovery、determinism、selection guard 均工作）
- Track A retention objective：FAIL（Strategic-heavy retention 连续失败）
- Track B Expert Bot Pool v1：PASS（两套 Bot、共享 tactics、scenario、calibration、hidden-info audit、determinism 和 local reports 完成）
- E1R promotion：NO；没有 E1R_best
- Official champion：D0
- Expert Bots entered training：NO

下一步不要自动启动 E2、league 或把 Expert Bots 混入训练。建议由下一份明确 Prompt 针对 SSS regression 先做诊断/修复设计，再使用新的开发 branch 与新的 holdout 评测；第三个 Hacienda/Hospice Expert Bot 也留到后续 Prompt。

工作区最终状态：tracked 文件 clean；仅保留用户原有未跟踪的 Prompt 07–12，未将其纳入本任务 commit。报告状态修订会作为本报告的最终 handoff commit 推送到同一开发分支。
