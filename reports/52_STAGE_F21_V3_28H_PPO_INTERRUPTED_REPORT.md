# F21 v3：28 小时 PPO 实验中断报告

## 结论与状态

F21 v3 的六路长期 PPO 训练、pilot 和 DEV 均按冻结协议完成；HOLDOUT 在 Windows 合盖睡眠后触发单分片 `UNIT_TIMEOUT`，控制器于 2026-09-25 14:05:42 北京时间停止。原始实验没有完成完整留出评测，因此**不计算确认性 B−A、A−D0、B−D0 效果及证据标签**。这次中断不是 PPO 数值失败，也不是总 28 小时预算耗尽。

| 状态字段 | 实际值 |
|---|---|
| `execution_status` | `INCOMPLETE` |
| `learning_evidence_status` | `NOT_ASSESSED` |
| `promotion_status` | `NOT_AUTHORIZED`；D0 继续为冠军 |
| `backup_status` | `PUSHED`；本报告及工程提交均在开发分支备份 |
| `resume_allowed` | `false`；原 v3 入口不得直接续跑 |

本报告仅说明已提交产物和中断事实。HOLDOUT 未完整前没有读取或汇总效果；由于缺失分片，现有留出子集不能代替完整的 `(7, 13, 96, 4)` 配对数组。Prompt 原文见 [Prompt 49](../prompts/49_STAGE_F21_V3_28H_PPO_EXPERIMENT_PROMPT.md)。

## 执行数量与中断原因

| 阶段 | 固定目标 | 已完成 | 结果 |
|---|---:|---:|---|
| 六路 pilot 训练 | 98,304 learner 样本、48 update | 全部 | PASS |
| PILOT_EVAL | 156 分片、624 局 | 156 分片、624 局 | PASS |
| 六路正式训练 | 6,291,456 learner 样本、3,072 update | 全部 | PASS |
| DEV | 1,092 分片、4,368 局 | 全部 | PASS |
| HOLDOUT | 8,736 分片、34,944 局 | **4,395 有效分片、17,580 局** | INCOMPLETE |
| HOLDOUT 缺失 | 0 | **4,341 分片、17,364 局** | 不填零、不做效果判定 |

`final_execution.json` 记录 `phase=HOLDOUT`、`error=UNIT_TIMEOUT`、`resume_allowed=false`。Windows System 事件显示 13:49:42 因按钮或合盖进入睡眠，14:05:45 唤醒，低功耗持续约 16 分钟，超过每个评测分片固定的 900 秒期限。控制器退出时总实验预算仍剩约 64,098 秒；停止条件是**单元期限**，不是 28 小时总期限。系统事件已快照到 `sleep_evidence.json`，SHA-256 为 `AD91A9EA7F251D6ADA6A7BC6CB127790AE27CCC496258110C5EFD45F869EC79A`。

磁盘上的 4,395 个 HOLDOUT 分片已逐个使用正式 `validate_complete_shard()` 校验，均为四座位真实终局，身份与模型匹配。`progress.json` 和 worker 事件各只记录 4,394 个；额外的有效分片是 `eval/HOLDOUT/r1A/M7_S_OLD_SLD_QB/0075`，13:49:46 已原子落盘，SHA-256 为 `A1278A398ED3B3A3930BE110B95F68A8277B50014A9C12832D8216A748F23A6D`。它是在睡眠边界写入、事件账本尚未更新的一条；`missing.json` 以磁盘事实列出 4,341 个缺失任务，无完整性错误。校验快照为 `poststop_holdout_integrity.json`，状态 `PASS_WITH_JOURNAL_GAP`，没有把该缺口解释为新对局结果。

## 时间记录

工程准备与实验分开计时。工程 `engineering_manifest.json` 在 2026-09-24 19:40:36 UTC／09-25 03:40:36 北京时间创建，`PREPARATION_READY.json` 在 19:51:25 UTC／03:51:25 北京时间通过，**仪器记录区间为 649.168 秒**。Git reflog 显示开发分支在 03:35:07 创建，03:53:15 完成工程提交；分支创建到后台控制器 03:53:46 启动约 18 分 39 秒。代码实现开始前的阅读未单独计时，不能把 649.168 秒冒充全部工程耗时；定位、实现、归档也无可靠独立秒数，记为未单列。

实验 manifest 于 **2026-09-24 19:54:01 UTC／09-25 03:54:01 北京时间**首次创建，原截止为 **09-25 23:54:01 UTC／09-26 07:54:01 北京时间**。控制器于 **09-25 06:05:42 UTC／14:05:42 北京时间**停止；本次实验墙钟 **36,701.600 秒（10 小时 11 分 41.6 秒）**，包括睡眠时间，未重置或延长时钟。

| 阶段 | UTC 起止 | 北京时间起止 | 实测墙钟秒数 | 状态 |
|---|---|---|---:|---|
| G0 输入与种子 | 09-24 19:54:01–19:54:08 | 09-25 03:54:01–03:54:08 | 7.232 | PASS |
| G1 准备凭证引用 | 09-24 19:54:08–19:54:15 | 09-25 03:54:08–03:54:15 | 7.054 | PASS |
| G2 新 pilot、评测与预算 | 09-24 19:54:15–20:05:50 | 09-25 03:54:15–04:05:50 | 694.561 | PASS |
| G3 六路训练 | 09-24 20:05:50–09-25 02:37:27 | 09-25 04:05:50–10:37:27 | 23,497.130 | PASS |
| DEV | 09-25 02:37:27–03:11:49 | 09-25 10:37:27–11:11:49 | 2,062.139 | PASS |
| HOLDOUT | 09-25 03:11:49–06:05:42 | 09-25 11:11:49–14:05:42 | 10,433.419 | INCOMPLETE |
| G5 正式完成验收 | — | — | 未运行 | 仅做停止后工程复核 |

新 pilot 实测六路训练周期 **421.046 秒**；按冻结公式外推正式训练 **26,946.920 秒**、DEV **2,168.485 秒**、HOLDOUT **17,347.880 秒**，保留 1.25 安全系数及最后 3,600 秒，因此预算判定 PASS。冻结阶段截止分别为 09-26 **00:07:25**（训练）、**00:52:36**（DEV）、**06:54:01**（HOLDOUT），均为北京时间；本次中断发生得更早。

六路正式训练的 receipt／checkpoint 遥测合计：rollout **64,359.273 秒**，PPO update **4,490.096 秒**，checkpoint 校验与提交 **545.244 秒**；均为各 worker 内累计，彼此与其他 worker 并行，不能相加当作实验墙钟。六路 checkpoint 保存耗时均有记录，`checkpoint_seconds_unknown_count=0`。pilot 两波 worker 活动 **1,118.010 秒**，pilot 评测 **1,197.140 秒**，正式训练两波 **69,488.262 秒**，DEV 评测 **8,183.782 秒**；HOLDOUT 仅对已有事件的已提交任务可计 **37,701.510 秒**，不含睡眠边界那个无提交事件的有效分片及未完成任务。上述可复核 worker 活动合计下界 **117,688.705 秒**，覆盖范围不同于总墙钟。

## 六路训练产物

资源为 CPU，最多四个 worker，每进程一个 Torch 线程。吞吐按每运行 `新增 learner 样本／(rollout＋PPO update＋checkpoint 实测秒数)` 计算；并行训练整体墙钟吞吐不等于表中单路数值。六运行均从 D0 权重与 Adam 开始，训练课程 sample floors 全部 PASS。

| 运行 | 新增样本 / update | 完成训练对局 | 角色样本 | rollout 秒 | update 秒 | checkpoint 秒 | 单路样本/活动秒 | 终点 SHA-256 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| r0A | 1,048,576 / 512 | 6,465 | 103,800 | 10,997.799 | 748.989 | 93.587 | 88.56 | `580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349` |
| r0B | 1,048,576 / 512 | 6,471 | 102,613 | 10,970.977 | 795.892 | 93.492 | 88.41 | `C2632D77FE8D54E524B721C7114D4962E91B9CDDBFC20C9CE8B75CF03DD2C5B1` |
| r1A | 1,048,576 / 512 | 6,524 | 104,736 | 10,990.920 | 751.040 | 94.047 | 88.59 | `7ECFE1DA45EA68A6714558E4C4515EC120407DA1B7A86D1A00B64699D1D4333C` |
| r1B | 1,048,576 / 512 | 6,484 | 103,156 | 10,985.366 | 796.471 | 94.222 | 88.29 | `9207DC67DE2835480249D189481158D8DC86D1E73EF3E545A40450C7FD549B1B` |
| r2A | 1,048,576 / 512 | 6,572 | 106,046 | 10,238.399 | 681.865 | 84.787 | 95.28 | `2E45F07409F103C01673B9EA197F68E354448BD42D18322F8EE81EAE8D2B7742` |
| r2B | 1,048,576 / 512 | 6,580 | 105,230 | 10,175.814 | 715.838 | 85.109 | 95.53 | `2EF1DB7CCFCCB6A993FB4084C7473A00036441485C61772EE73103AA6B181812` |
| 合计 | **6,291,456 / 3,072** | **39,096** | **625,581** | **64,359.273** | **4,490.096** | **545.244** | — | — |

## 统计、解释与下一步

既定主比较需要每个候选、13 组合、96 个原始 seed、四座位完整配对，并以 10,000 次交叉配对 bootstrap（统计种子 20020）判定。HOLDOUT 缺 4,341 个分片，因此 `B−A`、`A−D0`、`B−D0` 的点估计、95% 区间、逐重复一致性和保留能力门槛**均不作正式计算**。DEV 虽完整，但只有 12 seeds，不能代替 96-seed 留出，也不用于选择模型。生产条件、角色行为和“仅焦点有产能”的解释性分析同样不从部分留出推断机制。

建议另立**版本化的中断后留出补评测协议**：锁定本轮六个终点 checkpoint、D0、原 HOLDOUT 96 seeds／13 组合／四座位任务清单及 4,395 个已验证分片的路径和哈希；仅补 4,341 个缺失分片，完成后对完整配对数组计算原固定统计。该补评测是同一已训练模型的后续测量，必须清楚标注中断和复用来源，**不能倒填本次 v3 为 COMPLETE，也不能称作独立新训练确认**。本轮不擅自启动新协议、续训或晋级。

## 身份、验证与 Git

冻结协议 `stage_f21_role_exploration_v3`；开发代码提交 `053c72aeb55ed15af40641ac5a5b073ecd71505e`。D0 SHA-256 `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`；对手注册表哈希 `FC891AD7C6F70E09C2A4A46CCB6BC5E7820960900D48A3E339FC96A7E93E5470`。输入、源码、种子、冻结计划 manifest 的 SHA-256 分别为：

```text
input_manifest.json   117EFB291B38930E5223FCD423CEFA017036B80AF2166D28AB2C2A757FB6D0C2
source_manifest.json  364F11DABD5B91FEA8E0C71F3617D89D2450949DF70070B809E34FA4A52A314A
seed_manifest.json    35D3B71515F872A0595217D0B6B29AB5FFC7F8B91E56CFE5F4D9FE0EC97463B5
frozen_plan.json      2DB116A0EC6B557A5F086F9690B5981F0771A7D3EBFF34DE8505A25E849DC529
```

工程准备 `preparation_manifest.json` SHA-256 `3FC41247B00646675C01EAF25747726BF2FD3A63C9B70027FE9A1A03D8FA3A56`，历史受保护清单哈希 `E5C05DB2E22F1190387E9DBA47CFE276EF6D2854C661B0B424662D80B8A88C41`。结束后重新执行历史清单、冻结源码、输入快照和六个终点模型文件哈希校验，全部 PASS；v1/v2 历史目录未修改。

G1 工程验收：全量 pytest **393 passed**，Ruff 全范围、修改文件格式、`mypy src`、三个 F21 脚本 mypy、compileall、10 局随机整局及 2 个跨进程 replay 全部 PASS。实验因 HOLDOUT 中断，正式 G5 检查点没有标为 PASS；停止后用独立缓存重跑：

```text
python -m pytest -q --basetemp runs/f21_v3_poststop_pytest_tmp -o cache_dir=runs/f21_v3_poststop_pytest_cache
python -m ruff check src tests scripts validation
python -m ruff format --check scripts/stage_f21.py scripts/train_stage_f21.py scripts/evaluate_stage_f21.py tests/training/test_stage_f21_training.py tests/training/test_stage_f21_evaluation.py
python -m mypy src --cache-dir runs/f21_v3_poststop_mypy_cache
python -m mypy scripts/stage_f21.py scripts/train_stage_f21.py scripts/evaluate_stage_f21.py --follow-imports=silent --cache-dir runs/f21_v3_poststop_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
python scripts/validate_cross_process_replay.py --games 2 --seed 0
```

结果均 PASS；pytest **393 passed，573.657 秒**。其余命令及输出见被忽略运行目录中的 `poststop_validation.json`。规则引擎未改，不重跑千局规则验收。`poststop_holdout_integrity.json` 验证有效分片；`sleep_evidence.json` 保存系统睡眠事件。训练权重和运行产物继续留在被忽略的 `runs/`，未加入 Git。

Git 当前开发分支为 `codex/stage-f21-v3-28h-experiment`，远程为 `origin/codex/stage-f21-v3-28h-experiment`，仅正常 push；未修改 `main`，未创建 Tag。原有 33 个未跟踪历史 Prompt 文件保持原样，未批量暂存。报告交付提交可在本分支 Git 日志中按 `report: archive F21 v3 interrupted experiment` 查询；是否开展中断后补评测，应另定协议后执行。
