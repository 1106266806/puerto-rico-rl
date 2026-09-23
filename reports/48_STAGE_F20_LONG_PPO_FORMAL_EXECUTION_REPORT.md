# F20 夜间长期 PPO 正式执行报告

日期：2026-09-24（Asia/Shanghai）。本报告记录实际执行结果；预期任务数不等于已完成数。

## 结论与状态

**G0/G1、六路固定 pilot 和工程验证完成；正式长期训练未启动。** 固定 pilot 的 624 局评测耗时 302.06 秒，按预先规定的保守外推，34,944 局留出评测需 16,915.59 秒（4 小时 41 分 55.59 秒）。`choose_target()` 的第一道门槛要求 `1.25 × holdout_seconds ≤ 2.5 小时`；实际为约 5 小时 52 分 24 秒，因此返回 `None`。按冻结协议停止，未缩减种子、座位、重复或组合，也未改变预算函数。

| 独立状态 | 实际值 |
|---|---|
| `execution_status` | `BUDGET_INSUFFICIENT`；G0、G1、pilot 完整，G3/G4 `NOT_RUN` |
| `learning_evidence_status` | `NOT_ASSESSED`；没有正式终点模型或独立留出结果 |
| `promotion_status` | `NOT_AUTHORIZED`；D0 继续为冠军 |
| `backup_status` | `PUSH_PENDING`；本地代码提交 `59dd1d6`，远程连接失败两次 |

Pilot 的 98,304 个 learner 样本仅用于吞吐校准，权重保存在被忽略的运行目录；它们没有进入正式 A/B 训练，也不构成效果证据。未生成正式 `frozen_plan.json`、`READY_FOR_FORMAL.json` 或正式训练 checkpoint。固定正式清单原定开发 11,856 局、留出 34,944 局，**实际均为 0**；故 B−A、A−D0、B−D0 的排名、首位率、配对区间、逐重复结果、保留门槛和机制分层全部为“未评估”，不能以 pilot 结果填补。

## 实测时间

正式 manifest 首次创建于 **02:08:23**，硬截止为当日 **14:08:23**。以下为北京时间，秒数取自各阶段记录；本轮完成即交付，不空等至 12 小时。此前单独实施的 G1 前置工作为 **19 分 56 秒**，没有计入本轮。

截至 **03:11:00 报告定稿**，本轮已用总墙钟约 **3,757 秒（1 小时 2 分 37 秒）**，包含实现、试跑、验证、归档与两次失败的远程连接尝试；Git 提交与最终交付可能再增加少量时间，以 manifest 起点和最终交付时间计算为准。

| 阶段 | 开始 | 结束 | 本轮墙钟秒数 | 结果 |
|---|---|---|---:|---|
| 剩余实现、输入/种子预检 G0 | 02:08:23 | 02:46:31 | 2,288 | PASS；包含一次并发测试临时目录冲突的定位 |
| 仪器测试、恢复与整局 smoke G1 | 02:46:31 | 02:48:51 | 140 | 22 项通过，源码冻结 |
| pilot 六路训练及固定评测 G2 | 02:48:51 | 03:00:08 | 677 | 完整；选档为 `None` |
| 正式 rollout／PPO update G3 | — | — | 0 | NOT_RUN |
| 正式开发／留出评测 G3/G4 | — | — | 0 | NOT_RUN |
| 工程验证 G5 | 03:00:08 | 03:04:15 | 247 | PASS；仅验证工程，不代表学习证据 |
| 报告、归档与 Git | 03:04:15 | 见交付记录 | 见交付记录 | 仅本轮文件，远程备份待网络恢复 |

G2 中训练两波实际墙钟分别为 **199.11 秒**、**176.07 秒**，合计 **375.18 秒**；624 局评测墙钟 **302.06 秒**。六个训练 worker 累计活动 **1,115.16 秒**，其中 rollout **1,031.89 秒**、PPO update **72.78 秒**；评测 worker 累计活动 **1,176.97 秒**。这些并行 worker 秒数**没有**相加为总墙钟。pilot 的固定组合逐组耗时、两波记录及预算证明保存在 `runs/ppo_baseline/stage_f20_role_exploration/pilot_summary.json`。

### 六个 pilot 运行

四个工作进程上限、每个进程一个 Torch 线程、CPU。第一波四个运行、第二波两个运行；各从同一个冻结 D0 权重及 Adam 克隆，正式 rollout 为 512×4=2,048 learner 样本。每个 pilot 运行 8 次完整 PPO update。

| 运行 | 样本 | update | 完成对局 | 角色样本 | rollout 秒 | update 秒 | 本运行秒 | learner 样本/秒 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| r0A | 16,384 | 8 | 97 | 1,702 | 183.54 | 11.98 | 197.33 | 83.0 |
| r0B | 16,384 | 8 | 98 | 1,755 | 180.69 | 12.90 | 195.38 | 83.9 |
| r1A | 16,384 | 8 | 97 | 1,667 | 173.42 | 12.23 | 187.47 | 87.4 |
| r1B | 16,384 | 8 | 95 | 1,656 | 173.09 | 13.09 | 187.96 | 87.2 |
| r2A | 16,384 | 8 | 98 | 1,736 | 160.75 | 10.98 | 173.40 | 94.5 |
| r2B | 16,384 | 8 | 101 | 1,756 | 160.40 | 11.59 | 173.61 | 94.4 |
| 合计 | 98,304 | 48 | 586 | 10,272 | 1,031.89 worker 秒 | 72.78 worker 秒 | 见两波墙钟 | — |

pilot 评测完整：**156 个四座位分片，624 局**，13 个既定对手组合，6 个评测 seed。它只用于时间校准，没有以胜率、排名或任何机制指标选择 N。开发集耗时保守估计 **5,739.22 秒**，留出集 **16,915.59 秒**；`1.25 × holdout_seconds` 已超固定 9,000 秒上限，因此未进一步使用训练候选档进行筛选。即使后续独立设计可能重新分配 12 小时预算，本次冻结协议也不得现场修改。

## 身份、隔离与恢复证据

- D0 SHA-256：`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`；G0 与 G5 前后核对一致。F19 完整性产物 SHA-256：`6BB363D42598EEB14EC20B93E573D7224AFF572AECE5916414FCA840BB9F4053`，状态 PASS。
- F20 `input_manifest.json` SHA-256：`2AD6176E803B39091E10A5196D5513516F375A45C2D1F5D9F6A535F556CA1526`；`seed_manifest.json`：`FBDC06CE16CEC962FE1B7CE737C88739FDE627855C09EB618CEEC344298D47B3`；冻结 `source_manifest.json`：`9C50FDB1B39201D46BEEA1CC475DB2A7B09435058563B3D57E7B8DAD5A28EE38`。G5 复核源码身份通过。
- 对手注册表 SHA-256：`FC891AD7C6F70E09C2A4A46CCB6BC5E7820960900D48A3E339FC96A7E93E5470`。历史排除扫描覆盖 2,510 个来源文件、9,359 个明确使用的整数 seed、27 个训练公式来源及 177 个游标来源；42 个仅预留、未实际使用的命名空间作为证据保留，不误当成已用 seed。候选隔离使用整数及有界等差数列相交。
- 命名空间 base：TRAIN r0/r1/r2 为 `210000000/1/2`；PILOT_TRAIN r0/r1/r2 为 `210000003/4/5`；PILOT_EVAL `210000006`；DEV `210000012`；HOLDOUT `210000024`；REPLAY `210000120`。训练公式为 `base + 1_000_003 × episode_id`。种子表已冻结，未为绕过排除或预算重抽。
- G1 的 22 项测试覆盖真实 2,048 样本更新、A 臂等价、B 臂额外熵与末段关闭、跨进程完整恢复、期限封装、四座位评测身份、配对统计、工作进程及种子边界。整局评测循环与原 crossplay 固定案例的动作及终局一致。pilot 正式分片完整，非法动作、空 mask、NaN/Inf、恢复身份冲突和历史哈希变化均未出现。
- 首次 G1 运行遇到**我同时启动的另一个 pytest 使用相同 `basetemp`**，导致恢复测试在临时目录读到并发产物；停止并发后原测试原样重跑 22 项全部通过。证据保存在 `resolved_g1_test_collision.json`，没有改训练算法，也没有将首个失败伪装为通过。

## 验证命令与结果

G1：`python -m pytest -q tests/training/test_stage_f20_training.py tests/training/test_stage_f20_evaluation.py ...`：**22 passed**；真实更新、同进程/跨进程恢复及整局 smoke：PASS。

G5 逐项执行并将退出码、耗时、尾部输出写入 `checkpoints/G5.json` 和 `validation_progress.json`：

| 命令 | 结果 |
|---|---|
| `python -m pytest -q` | 352 passed，187.65 秒测试时间；命令墙钟 188.76 秒 |
| `python -m ruff check src tests scripts validation` | PASS |
| `python -m ruff format --check`（3 个 F20 脚本、2 个 F20 测试） | PASS，5 files already formatted |
| `python -m mypy src` | PASS，67 source files |
| `python -m mypy scripts/stage_f20.py scripts/train_stage_f20.py scripts/evaluate_stage_f20.py --follow-imports=silent` | PASS，3 source files；不声称全仓库 mypy 通过 |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python scripts/play_random_games.py --games 10 --seed 0` | PASS，2,570 决策 |
| `python scripts/validate_cross_process_replay.py --games 2 --seed 0` | PASS，4 个配置、1,095 决策 |

规则引擎、正式 action/observation schema 及 F16–F19 历史代码/产物没有修改；规则引擎不变，按计划没有重跑千局验收。`runs/` 中的 pilot 权重、缓存和评测分片留在忽略目录，没有暂存或上传。

## 交付与后续判定

当前分支：`codex/stage-f20-long-ppo-role-exploration`，起点 `24da096`。实现提交：`59dd1d6 feat: add resumable F20 long PPO experiment runner`。首次 push 返回连接重置；按计划正常重试一次，又因无法连接 github.com:443 失败，故 `origin/codex/stage-f20-long-ppo-role-exploration` 尚未包含本轮提交。没有 force push、merge main 或创建/修改 Tag。本报告归档时仍须将本报告单独提交；其提交与最终工作区状态以最终交付消息及 `git log/status` 为准。原有 33 个未跟踪历史 Prompt 保留，未加入本轮提交。

新增 Prompt：`prompts/45_STAGE_F20_LONG_PPO_FORMAL_EXECUTION_PROMPT.md`；本报告：`reports/48_STAGE_F20_LONG_PPO_FORMAL_EXECUTION_REPORT.md`。G0–G5 检查点、manifest、pilot、完整性与缺失证据均在忽略的 `runs/ppo_baseline/stage_f20_role_exploration/`。G2 决定 `BUDGET_INSUFFICIENT`，G3/G4 明确 `NOT_RUN`，不以零分填缺失项。

下一步需要**另做独立计划**，重新验证完整留出评测所需时间，明确是提高评测吞吐还是改变 12 小时内各阶段预算；应保留全部对手、种子、座位和配对统计标准。不能在本次已冻结、已停止的 F20 manifest 下修改门槛后续跑，也不能从 pilot 权重续训。
