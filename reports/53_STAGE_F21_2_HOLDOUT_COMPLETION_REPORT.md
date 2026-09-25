# F21.2：F21 v3 留出补评测完成报告

## 结论与边界

本轮在固定六个 F21 v3 训练终点上补齐 HOLDOUT，没有新增 PPO 样本或更新。引用原实验已验证的 4,395 个分片，新增执行 4,341 个分片，合并得到全部 **8,736 个四座位分片、34,944 局**。原 DEV 的 1,092 个分片、4,368 局保持引用。旧 v3 实验仍为 `INCOMPLETE / UNIT_TIMEOUT`；本轮补评测独立记为 `COMPLETE`，不能把它写回成一次无中断的原实验，也不是独立训练重复。

| 状态 | 结果 |
|---|---|
| `origin_execution_status` | `INCOMPLETE`，旧运行文件原样保留 |
| `completion_execution_status` | `COMPLETE` |
| `evaluation_complete` | `true` |
| `learning_evidence_status` | `LONG_TRAINING_SIGNAL_ONLY`，由冻结的 `evidence_label()` 输出 |
| `promotion_status` | `NOT_AUTHORIZED`；D0 继续为冠军 |
| `backup_status` | `PUSH_PENDING`；GitHub 连接失败，已有本地提交，报告提交和推送见文末 |

主问题是额外早期角色熵 B 相对标准 PPO 续训 A 是否带来收益。M7–M12 上，**B−A 排名改善仅 +0.0029，配对 95% 区间 [−0.1703, +0.2374]**；三个训练重复为 −0.1467、−0.0968、+0.2522，未达到预设的改善与一致性门槛。A−D0 与 B−D0 均有明显正向长训信号，但不能据此认定 B 干预优于 A。区间跨零也不证明两臂等价。结果不授权晋级、续训或修改冠军。

## 数据来源与完整性

执行身份为 `stage_f21_v3_holdout_completion_v1`，来源身份为 `stage_f21_role_exploration_v3`。从原冻结任务清单按语义键生成 8,736 个 HOLDOUT 任务；仅依据磁盘分片的有效性分为引用和缺失，不依据结果选择。原进度漏记但有效的 `eval/HOLDOUT/r1A/M7_S_OLD_SLD_QB/0075` 计入引用一次，没有重跑。各任务只有一个权威来源；旧分片保留原路径和哈希，新分片带独立执行源码身份。没有修改旧运行文件。

| 来源 | 四座位分片 | 对局 |
|---|---:|---:|
| 原 v3 有效 HOLDOUT 引用 | 4,395 | 17,580 |
| F21.2 新提交 HOLDOUT | 4,341 | 17,364 |
| 合并 HOLDOUT | **8,736** | **34,944** |
| 原 v3 DEV 引用 | 1,092 | 4,368 |

六个训练模型各已在原实验新增 1,048,576 learner 样本、512 次 update；原实验合计 6,291,456 样本、3,072 次 update。本轮新增训练样本、update 和训练 checkpoint 均为 **零**。采用 13 种冻结对手组合、96 个原始 HOLDOUT seed、四个焦点座位及七个评测模型（D0 和六个训练终点），合并数组为 `(7, 13, 96, 4)`，无缺行和未终局对局。

正式补评测前，在独立仪器目录重放 20 个旧分片，覆盖所有 13 种组合和七个评测模型；同进程、跨进程的动作、终局、RNG、排名、真实收益和公开诊断一致。原模型与对手身份、旧源码清单的 163 个记录文件、冻结输入、任务清单及本轮执行源码均通过身份校验。公开诊断只使用可见状态和事件，未进入策略输入；没有通过诊断增加 `act()`、RNG 或 `step()` 调用。

## 配对统计与固定门槛

正值代表后列模型排名更好。每个原始 seed 先在四座位上配对取均值，然后按组合与三个训练重复聚合；使用冻结的交叉配对 bootstrap，10,000 次、统计 seed `20020`。D0 的三次引用不增加独立训练重复。下表是 M7–M12 六种混合组合的平均排名改善：

| 比较 | 点估计 | 95% 区间 | 原主门槛 |
|---|---:|---:|---|
| A−D0 | +0.9336 | [+0.7908, +1.0573] | 标准续训正向信号 |
| B−A | **+0.0029** | **[−0.1703, +0.2374]** | 未达到 ≥+0.10 且下界 >0 |
| B−D0 | +0.9365 | [+0.8205, +1.0543] | 达到单项主门槛 |

13 个组合等权宏平均排名改善分别为 A−D0 **+0.7778** [0.6583, 0.8731]、B−A **+0.0445** [−0.0940, 0.2151]、B−D0 **+0.8223** [0.7522, 0.8873]。B−A 的三个训练重复在 M7–M12 分别为 **−0.1467、−0.0968、+0.2522**，不满足“至少两个重复 >0 且无重复 <−0.10”。

固定 gate 结果：`ad_primary=true`、`a_retention=true`、`bd_primary=true`，但 `ba_primary=false`、`b_consistency=false`、`b_retention=false`。B−A 在控制组 M13 的排名差为 +0.1328，区间 [−0.2396, +0.4844]；首位率差为 +0.0773，区间 [−0.1302, +0.2891]，两项非劣下界均未达到预设门槛。其余 M1/M2/M3/M4 的 B−A 控制组非劣检查通过；A−D0 与 B−D0 的五个控制组合均通过。完整逐组合结果见运行目录中的 `summary.json`，该文件仅在 HOLDOUT 全部完成后产生。

公开角色机会、产能、库存、供应和事件统计只用于解释。`summary.json` 共保存 1,797 个模型×组合×公开条件统计，其中 1,745 项达到至少 50 个原始 seed 的预设覆盖线，52 项只作描述。覆盖充分也不能把“有理论产能”解释为选择 Craftsman 必然更好：对手行动、商品供应与终局时机仍会改变实际收益。本轮不据此修改奖励或训练门槛。

## 运行时间与预算

本轮 manifest 首次创建于 **2026-09-25 11:38:32.375 UTC／19:38:32.375 北京时间**，原截止为 **2026-09-26 15:38:32.375 UTC／23:38:32.375 北京时间**。计时包含实现、验收、重放、评测与交付，恢复不重置。控制器在 **2026-09-25 16:41:08.392 UTC／09-26 00:41:08.392 北京时间**结束，其时距 manifest 创建 **18,156.017 秒（5 小时 2 分 36.017 秒）**，远早于 28 小时上限。本报告与 Git 归档在控制器之后进行；本轮从 manifest 至归档完成的总墙钟见文末交付记录，不与控制器活动时间混用。旧 v3 实验的 **36,701.600 秒（10 小时 11 分 41.6 秒）**单列，不计入本轮。

| 环节 | 可核验时间或耗时 | 说明 |
|---|---:|---|
| 实现、预检及 G1 验收 | manifest 11:38:32 UTC 至正式控制器约 12:09:32 UTC 的区间内 | 实现与 G1 未保存互斥分段计时，不伪造各自秒数；G1 全量 pytest 404 passed / 527.60 s |
| 固定重放 | **417.415 s**，12:09:02 UTC 完成 | 20 个旧分片，七个模型，G2 PASS |
| 正式控制器 | **16,296.170 s**，12:09:32–16:41:08 UTC | 含评测、最终验证与汇总 |
| 新 HOLDOUT 调度 | **15,134.098 s**，12:09:36.777–16:21:50.875 UTC | 4,341 个原子分片，4,341 次 DISPATCH 和 COMMITTED |
| 新 HOLDOUT worker 累计活动 | **60,244.784 s** | 四路并行任务的累计值，不是墙钟 |
| G5 全量 pytest | **1,029.137 s**命令墙钟；404 passed / 1,026.41 s | 其他校验详见下文 |
| 最终验证、统计及控制器收尾 | HOLDOUT 结束至控制器结束约 **1,157.517 s** | 包含 G5 和汇总，不能再与 G5 秒数相加 |
| 主动暂停 | **0 次** | 本轮未合盖暂停；无恢复或额外时钟 |

G2 固定预算证据：原 v3 外推剩余评测 8,620.324 s；本轮重放按组合外推 19,237.490 s，取后者并乘 1.25，且预留最后 3,600 s，判定 `PASS`。冻结评测截止为 2026-09-26 14:38:32.375 UTC；本轮没有缩减任务、重选模型或延长截止。评测期间只监控完成量、完整性与耗时；未在留出完整前读取效果。

## 验证、哈希和历史保护

G1 源码冻结前全量 pytest **404 passed in 527.60 s**；Ruff 全范围及格式、`mypy src` 与新增入口、compileall、10 局随机整局和 2 个跨进程 replay 均 PASS。源码冻结后未改执行代码。

G5 使用独立测试缓存再运行：全量 pytest **404 passed in 1,026.41 s**；`python -m ruff check src tests scripts validation`、新增脚本和测试的 Ruff 格式检查、`python -m mypy src`、新增脚本 mypy、`python -m compileall -q src scripts tests validation`、`python scripts/play_random_games.py --games 10 --seed 0`、`python scripts/validate_cross_process_replay.py --games 2 --seed 0` 全部 PASS。两次测试均未排除已知失败项。规则引擎未改，因此未重跑千局规则验收。

关键 SHA-256：

```text
F21.2 manifest.json         02053FA26E53C53C35487B3F9182DDCAF4ACAADB388037AB6ED911443CDADEA4
F21.2 source_manifest.json  AFC1B9121E7416160EC8DD58EE253C7B9918705166A2AD925F13E3EA05E21E0B
F21.2 origin_files.json     699F31599104857378E1AB0566F7373E4D1B885589458A1C0DA095C88A304842
F21.2 inventory.json        8DB4B31C8ADB8B2B1F050821837B68C67223BC0292C355C442706C57B9E3241F
F21.2 replay.json           8E83DE7B08A22E4FCC56997396FA035CD6E90A09B24768D0396064488207A69B
F21.2 budget.json           82291B07044FC9C0A6017724B4D6D929B98C59D237D3250FD13AEF9B0A7D5E19
F21.2 summary.json          12FF4F6548AEA20D48B834ED1189D308D5678C20AE54D64BE313EE93BAA22FAB
F21.2 validation.json       D8068FB7D15F2BE41D2BA429AA2B292735DF6515316F6F6279AAA48AB8F05548
F21.2 final.json            35B75C024841C805E6AA829ADDB39B8DCEBD7DD29D29B1C0FE9959A94A2D2511
原 v3 source_manifest       364F11DABD5B91FEA8E0C71F3617D89D2450949DF70070B809E34FA4A52A314A
原 v3 final_execution.json  E03A800B8B440954A5B08B7525B0F4C001C2D0DFF506A00930ECE30792419351
D0 checkpoint               DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
冻结对手注册表               FC891AD7C6F70E09C2A4A46CCB6BC5E7820960900D48A3E339FC96A7E93E5470
```

六个训练终点的路径、SHA-256、样本和课程验收见 [Report 52](52_STAGE_F21_V3_28H_PPO_INTERRUPTED_REPORT.md) 与忽略目录中的 `endpoint_model_hashes.json`。旧 v3 最终状态、F19–F21 历史产物和受保护源码未改；本轮完整性审计 PASS。运行分片、模型和日志保留在 Git 忽略的 `runs/` 下，未提交权重或训练缓存。

## Git 与归档交付

使用分支 `codex/stage-f21-v3-holdout-completion`，工程实现提交 `9978339 feat: complete interrupted F21 holdout with pause support`。本轮实际使用 [Prompt 50](../prompts/50_STAGE_F21_2_HOLDOUT_COMPLETION_PROMPT.md)，本文件是新增 Report 53。原有 33 个未跟踪历史 Prompt 07–39 保留原状，未暂存、覆盖或清理。仅提交本轮报告；不合并 `main`，不创建或修改 Tag，不晋级 D0。远程 `origin` 为 `https://github.com/1106266806/puerto-rico-rl.git`。

截至报告冻结时 **2026-09-25 17:18:30.877 UTC／09-26 01:18:30.877 北京时间**，manifest 创建至此的本轮总墙钟为 **20,398.503 秒（5 小时 39 分 58.503 秒）**，含控制器结束后的统计核对和报告归档。报告仅进入本地开发分支提交；正常 push 与一次重试均因无法连接 `github.com:443` 失败，故 `backup_status=PUSH_PENDING`，远程尚未取得本轮工程提交与报告。后续网络恢复时只需在当前开发分支正常 push，不需要重跑评测；不使用 force push。
