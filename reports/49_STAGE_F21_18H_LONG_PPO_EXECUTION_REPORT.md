# F21 18 小时长期 PPO 执行报告

日期：2026-09-24（Asia/Shanghai）。本报告只记录已执行结果。原始执行规格完整保存在
`prompts/46_STAGE_F21_18H_LONG_PPO_EXECUTION_PROMPT.md`；实验数据在被忽略的
`runs/ppo_baseline/stage_f21_role_exploration/`。

## 结论与状态

**本轮在 G2 pilot 评测时因冻结后的调度器错误停止，正式长期训练没有启动。** 六个 pilot
克隆的训练完整，但评测只完成 2/156 个四座位分片。父进程在接收评测 worker 的首次
`READY` 前已经给它派发任务，随后因该 worker 已有活动任务而错误抛出
`F21 duplicate eval worker READY`。这是 F21 评测调度实现错误，与策略强弱无关。
按协议，源码在 pilot 前已冻结；没有修改执行代码、绕过 READY 校验或在相同 manifest
下重试。`needs_astra.json` 保存首个差异与交接要求。

| 独立状态 | 实际值 |
|---|---|
| `execution_status` | `INVALID`；G0/G1 PASS，G2 FAIL，G3/G4 NOT_RUN |
| `learning_evidence_status` | `NOT_ASSESSED`；无正式训练终点与留出结果 |
| `promotion_status` | `NOT_AUTHORIZED`；D0 继续为冠军 |
| `backup_status` | `BACKED_UP`；执行源码与本报告均已正常推送到开发分支 |

pilot 权重只用于吞吐校准，不能用于晋级或作为 A/B 效果证据。正式计划原定六路共
**6,291,456** learner 样本、开发 **4,368** 局、留出 **34,944** 局；实际分别为
**0、0、0**。没有 `frozen_plan.json`、`READY_FOR_FORMAL.json`、正式 checkpoint、
配对 bootstrap 区间或证据标签。不能把 pilot 的完成量填入正式训练量。

## 运行时间

manifest 首次创建：**2026-09-24 03:22:06.150 UTC／11:22:06.150 北京时间**；
18 小时硬截止：**2026-09-24 21:22:06.150 UTC／次日 05:22:06.150 北京时间**。
控制器因错误结束：**2026-09-24 04:12:17.375 UTC／12:12:17.375 北京时间**。
从首次 manifest 到错误停止的本轮墙钟为 **3,011.225 秒（50 分 11.225 秒）**。
其中首次 manifest 到正式 `all` 入口的剩余实现、输入与预检为 **2,424.022 秒**；
它属于本轮 18 小时计时。此前 F20 G1 的 19 分 56 秒不计入本轮。

| 阶段 | UTC 起止 | 北京时间起止 | 实测墙钟秒数 | 结果 |
|---|---|---|---:|---|
| 实现、独立预检与新测试 | 03:22:06–04:02:30 | 11:22:06–12:02:30 | 2,424.022 | 完成；新 Prompt 原文归档 |
| 控制器 G0 | 04:02:30–04:02:34 | 12:02:30–12:02:34 | 4.338 | PASS |
| 控制器 G1 | 04:02:34–04:05:54 | 12:02:34–12:05:54 | 199.609 | 38 passed、1 项历史过期时钟测试 deselected；源码冻结 |
| G2 pilot 训练第一波 | 04:05:54–04:09:02 | 12:05:54–12:09:02 | 188.369 | r0A/r0B/r1A/r1B 各 8 次 update |
| G2 pilot 训练第二波 | 04:09:02–04:12:08 | 12:09:02–12:12:08 | 186.266 | r2A/r2B 各 8 次 update |
| G2 pilot 评测至异常 | 04:12:08–04:12:17 | 12:12:08–12:12:17 | 约 8.6 | 2 个完整分片，154 个缺失；INVALID |
| 正式 rollout／PPO update、开发、留出 | — | — | 0 | NOT_RUN |
| 停机后验证与归档 | 见交付时间 | 见交付时间 | 单列于下 | 不计作训练运行 |

停机后工程验证于 **2026-09-24 04:19:08.086 UTC／12:19:08.086 北京时间**
完成，从错误停止起历时 **410.712 秒**。截至归档检查点 **04:27:17 UTC／
12:27:17 北京时间**，报告撰写与 Git 准备共再用 **488.914 秒**；从 manifest
首次创建至该检查点的总墙钟为 **3,910.850 秒（1 小时 5 分 10.850 秒）**。
这些停机后工作与上面的 **3,011.225 秒**实验控制器运行时间分开列出。

两波 pilot 训练墙钟共 **374.635 秒**。六个 worker 累计活动 **1,089.106 秒**，
其中 rollout **1,006.399 秒**、PPO update **73.668 秒**、checkpoint
校验／提交 **4.447 秒**；余下为加载和管理时间。并行 worker 秒数没有相加进墙钟。
两个已提交评测分片的累计游戏执行时间为 **10.572 worker 秒**，完成 **8 局**。

### 六个 pilot 运行

CPU、每个 worker 一个 Torch 线程，最多四个并发进程。每次 update 是完整
512 steps × 4 environments＝2,048 learner 样本。

| 运行 | 样本 | update | 完成对局 | 角色样本 | rollout 秒 | PPO 秒 | checkpoint 秒 | pilot 终点 SHA-256 前缀 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| r0A | 16,384 | 8 | 99 | 1,731 | 169.051 | 12.434 | 0.773 | `74B3B5B33E83` |
| r0B | 16,384 | 8 | 98 | 1,685 | 169.076 | 13.064 | 0.731 | `B43FCDCC918E` |
| r1A | 16,384 | 8 | 102 | 1,768 | 168.636 | 12.622 | 0.791 | `1690C4951E2F` |
| r1B | 16,384 | 8 | 99 | 1,698 | 168.090 | 13.216 | 0.806 | `4C3EDF83F1F3` |
| r2A | 16,384 | 8 | 97 | 1,644 | 170.142 | 10.854 | 0.690 | `21C72360D376` |
| r2B | 16,384 | 8 | 98 | 1,664 | 161.405 | 11.479 | 0.656 | `97753189812F` |
| 合计 | **98,304** | **48** | **593** | **10,190** | **1,006.399 worker 秒** | **73.668 worker 秒** | **4.447 worker 秒** | — |

全部 pilot checkpoint 的非法动作、空 mask、NaN、Inf 计数均为零。首次 6 个 pilot
克隆从 D0 加载模型和 Adam，A/B 同重复使用同一训练 seed；F21 不修改 D0。

## 输入、完成量及交接证据

- D0 SHA-256 前后均为
  `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`。
  F19 integrity、F20 source manifest 和 F20 pilot 证据哈希前后均一致。
- F21 冻结源码 SHA-256：
  `C1C0F694F6D0E2C3326B23B2B240D09AE68EABDD1CED13BDFD72E919583C7C86`；
  输入 manifest：`6A074938D6D5D2D3152298FECCB7A735D87BDFEB219DF3CDA47EEFB7F76924E1`；
  seed manifest：`E2000E36A4CC62E378DC3270E33E8DF4B2617E735EBD8CEFB6E166C9B71E86A0`。
- F21 TRAIN r0/r1/r2 的命名空间 base 为 `220000001/2/3`；PILOT_TRAIN
  r0/r1/r2 为 `220000004/5/6`；PILOT_EVAL `220000007`；DEV
  `220000013`；HOLDOUT `220000036`；REPLAY `220000132`。训练 stride 为
  `1,000,003`。历史来源、精确排除关系及哈希在 `seed_manifest.json`。
- pilot 的 156 个预定四座位分片中，完整提交的是
  `r0A/M1_RRR/seed_0002` 与 `seed_0003`，各 4 局；其余 154 个任务逐项列在
  `missing.json`。这两个旧 pilot 分片经身份和终局校验有效，但不足以计算 pilot
  完整时长，更不能支持策略结论。
- `integrity_audit.json` 检查六个 pilot 指针、角色样本、健康计数、两个完整
  分片和输入哈希；状态为 `PILOT_ARTIFACTS_VALID_EXPERIMENT_INVALID`。
  `final_execution.json` 保存原始异常栈；`needs_astra.json` 保存首个差异和下一步决定。

失败的可定位顺序是：评测父进程启动 worker 后，未等首次 `READY` 就进入“空闲即派发”
路径；worker 完成初始化发出 `READY` 时已在 `active` 中，于是第一个合法 READY
被判成重复。下一轮应先建立 worker readiness 集合，只对已 READY 且无活动 lease 的
worker 派发，并增加父进程对首个 READY／首个 ACK 的序列回归测试。这个修复需要新的
协议和源码指纹；不能在冻结的 F21 v1 中现场修改后沿用当前 pilot 权重或时钟。

## 验证与适用边界

G1 在源码冻结前执行 F20/F21 联合关键测试：**38 passed、1 deselected**。
被排除的 F20 测试会复制其 12 小时 manifest 并启动新 worker；F20 历史时钟已过期，
因此现在运行必定超时。它没有被修改，新的 F21 单次 update 和进程调度测试通过。
G1 的 Ruff、格式、F21 mypy 与编译均通过。

停机后的固定 G5 命令逐项执行：

| 命令 | 实际结果 |
|---|---|
| `python -m pytest -q --basetemp runs/f21_pytest_tmp -o cache_dir=runs/f21_pytest_cache` | **368 passed、1 failed，255.87 秒**；唯一失败为上述 F20 过期时钟测试 |
| `python -m ruff check src tests scripts validation` | PASS |
| `python -m ruff format --check`（3 个 F21 脚本、2 个 F21 测试） | PASS，5 files already formatted |
| `python -m mypy src --cache-dir runs/f21_mypy_cache` | PASS，67 source files |
| `python -m mypy scripts/stage_f21.py scripts/train_stage_f21.py scripts/evaluate_stage_f21.py --follow-imports=silent --cache-dir runs/f21_mypy_cache` | PASS，3 source files；不声称全仓库 mypy 通过 |
| `python -m compileall -q src scripts tests validation` | PASS |
| `python scripts/play_random_games.py --games 10 --seed 0` | PASS，2,570 决策 |
| `python scripts/validate_cross_process_replay.py --games 2 --seed 0` | PASS，4 个配置、1,095 决策 |

G5 检查点记录为 FAIL，原因是全量 pytest 有一项失败；这些其余工程检查通过也不能
覆盖 G2 的实验无效。规则引擎、基础 PPO、正式 action/observation schema 及 F20
历史文件都没有修改，因此没有重跑千局规则验收。无正式训练与留出结果，B−A、A−D0、
B−D0、首位率保留、组合分层、生产／角色解释性覆盖及配对区间均为**未评估**。
生产条件始终只作为公开局势的解释性指标，没有作为奖励或训练成功门槛。

## 归档与 Git 交付

本轮新增 Prompt：`prompts/46_STAGE_F21_18H_LONG_PPO_EXECUTION_PROMPT.md`（用户执行规格原文）；
本报告：`reports/49_STAGE_F21_18H_LONG_PPO_EXECUTION_REPORT.md`；实现记录：
`docs/stage-f21-18h-long-ppo.md`。运行权重、分片、checkpoint、哈希和日志保留在
被忽略的 `runs/`，不进入 Git。原有 33 个未跟踪历史 Prompt 保留原状。

当前分支：`codex/stage-f21-18h-long-ppo`，从开发历史 `5738252` 创建；未修改 main，
未创建或移动 Tag。F21 执行源码、测试、配置、Prompt 与实现记录已提交为
`e66281b experiment: preserve frozen F21 runner and invalid pilot evidence`，
并正常推送到 `origin/codex/stage-f21-18h-long-ppo`；此次推送也备份了此前留在
本地的 F20 提交 `59dd1d6` 与 `5738252`。本报告归档为
`3b3d703 docs: archive F21 invalid pilot execution report`，该提交也已正常推送。
交付状态复核以远程 `origin/codex/stage-f21-18h-long-ppo` 为准。
