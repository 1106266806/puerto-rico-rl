# F27 低学习率模型池比例对照：第一执行窗口报告

**状态 `ENGINEERING_CHECKPOINT`；证据 `NOT_ASSESSED`；晋级 `NOT_AUTHORIZED`。** 今晚安全保存后停止，后续须用户明确授权新的截止时间。

对应Prompt64；分支codex/stage-f27-pool-ratio-retention。两臂从原F21 r0A及完整Adam重新开始，学习率均0.000075，额外角色熵0；P20/P10只改变模型池比例。D0保持冠军，H1接口及历史实验未修改。

## 实际时间与阶段

- 首次仓库/时间核验：2026-10-06 17:55:33北京时间；manifest起点：2026-10-06T09:57:45.154+00:00 / 2026-10-06T17:57:45.154+08:00。此前来源检查与实现属于本次工作，细分未测净耗时为null。
- 第一窗口固定停止时间：2026-10-06T13:00:00.000+00:00 / 2026-10-06T21:00:00.000+08:00；停止派发20:30，计算截止20:45，最后回收20:59。
- 暂停/终止：2026-10-06T12:45:14.474+00:00 / 2026-10-06T20:45:14.474+08:00；实际安全闭合：2026-10-06T12:45:15.528+00:00 / 2026-10-06T20:45:15.528+08:00。
- 报告生成：2026-10-06T12:49:31.288+00:00 / 2026-10-06T20:49:31.288+08:00；manifest至报告墙钟：10306.134秒，不混为worker活动时间。

## 固定目标与实际进度

| 集合 | 固定目标 | 实际 |
|---|---:|---:|
| PILOT | 48 update / 98,304样本 | 0 update / 0样本 |
| FORMAL | 384 update / 786,432样本 | 0 update / 0样本 |
| CALIBRATION | 504分片 / 2,016局 | 0分片 / 0局 |
| EVALUATION | 4,704分片 / 18,816局 | 0分片 / 0局 |

| 运行 | pilot样本/update | 正式样本/update | 正式完整对局 | 正式角色样本 | 当前正式池比例 |
|---|---:|---:|---:|---:|---:|
| s0P20 | 0/0 | 0/0 | 0（未启动） | 0（未启动） | null |
| s0P10 | 0/0 | 0/0 | 0（未启动） | 0（未启动） | null |
| s1P20 | 0/0 | 0/0 | 0（未启动） | 0（未启动） | null |
| s1P10 | 0/0 | 0/0 | 0（未启动） | 0（未启动） | null |
| s2P20 | 0/0 | 0/0 | 0（未启动） | 0（未启动） | null |
| s2P10 | 0/0 | 0/0 | 0（未启动） | 0（未启动） | null |

当前池比例是已提交样本的描述，不代替131,072终点课程验收。没有中途评测、追加样本或更换候选。
公平屏障文件：[]；只补当前未完整屏障缺口。

## 工程验收与保留的失败尝试

- G1尚未全部完成，不能进入正式计算。

F27初版19项定向测试通过，包含两臂两次完整update跨进程/换窗口精确恢复、P20与F25 L同配置等价、四worker暂停重入、ACK丢失/重复、未知退出拒绝以及64局真实模型仪器重放。最终工程凭证以上述最终源码全量G1为准，早期定向结果不代替它。
全量工程套件中的既有及新增仪器训练与整局测试不计PILOT/FORMAL/EVALUATION数量；仪器训练总样本未统一汇总，记null。
早期失败包括：H1已授权改变server/app.py，旧历史清单直接比较当前文件会拒绝；F19两项旧用例还枚举整个src，H1四个新增模块改变清单。F27生产按历史Git blob及H1基线逐项鉴真；补充pytest插件只为这些历史用例提供经过验证的历史服务文件视图。原f25兼容插件范围不扩大，历史规则/训练依赖实际哈希仍检查，新增负例证明引擎变化拒绝。没有跳过测试或固定返回PASS。
另发现watchdog登记摘要使用整数JSON键，真实子进程观测后收尾写入失败；已修为字符串键，并新增管道/事件同步的实际遗留子进程回收回归。相关旧stderr原样保留。
曾因格式修正与尚未通过的预检重叠而取消该次尝试；随后又独立复现F19两项失败并取消已失败尝试。取消记录、独立失败日志和未接受的完整G1尝试均保留，未将部分测试拼成PASS；实际源码最终完整重跑。

G5与正式统计尚未执行，NOT_ASSESSED。最终源码25项定向回归通过；类型、Ruff、格式、compileall、10局随机整局、2seed跨进程replay通过。完整G1尚未通过：早期最近一次全量尝试430项通过后，在历史F25停机时钟用例失败。该旧时钟适配已定向通过，但最终源码的完整全量G1仍须重新执行。本轮没有PREPARATION_READY、正式local_backup、pilot/正式update或评测任务，不能宣称正式准入。只有全部4,704分片和G5完成后才能产生固定探索性标签。



### 最终检查点实际命令

- `python -m pytest -q tests/training/test_stage_f27_training.py tests/training/test_stage_f27_evaluation.py tests/training/test_stage_f25_training.py::test_watchdog_reaps_registered_child_after_controller_exits -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat --basetemp runs/f27_final_targeted_tmp -o cache_dir=runs/f27_final_targeted_cache`：退出码0，600.378秒；日志SHA `F4E9CC680D3BDE2B11925CF3F8E809FF3E8E84C875A326E6F8B642DC5A295E49`。
- `python -m mypy scripts/stage_f27.py scripts/train_stage_f27.py scripts/evaluate_stage_f27.py --follow-imports=silent --cache-dir runs/f27_checkpoint_mypy_cache`：退出码0，20.793秒；日志SHA `281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24`。
- `python -m mypy src --cache-dir runs/f27_checkpoint_mypy_cache`：退出码0，26.498秒；日志SHA `EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E`。
- `python -m ruff format --check scripts/stage_f27.py scripts/train_stage_f27.py scripts/evaluate_stage_f27.py tests/training/test_stage_f27_training.py tests/training/test_stage_f27_evaluation.py tests/training/f27_legacy_web_compat.py`：退出码0，0.323秒；日志SHA `EF7D13D02214E98CA902B05257CDBE6A8E84F3B4714508EFDC19766460B54209`。
- `python -m compileall -q src scripts tests validation`：退出码0，0.32秒；日志SHA `E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855`。
- `python scripts/play_random_games.py --games 10 --seed 0`：退出码0，0.589秒；日志SHA `98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF`。
- `python scripts/validate_cross_process_replay.py --games 2 --seed 0`：退出码0，1.148秒；日志SHA `C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED`。

以上检查点证据不替代未完成的全量G1；未来首先完整重跑最终源码。

## 一次冻结预算与活动时间

```json
null
```

完整实验估计不要求在单窗口内完成；每窗口仅决定可推进的工作。预算、计划、种子与已提交任务恢复不重算或重分配。
具体训练波次与评测活动区间、每update rollout/PPO/checkpoint计时保存在原receipt与活动日志；暂停空档计入总墙钟但不计worker活动。

| 集合 | rollout累计秒 | PPO累计秒 |
|---|---:|---:|
| PILOT | 0.000 | 0.000 |
| FORMAL | 0.000 | 0.000 |

这些是并行运行的累计活动秒，不是总墙钟。未独立计时的实现、审计、报告、暂停及Git净耗时为null；不填零冒充实测。

## 冻结身份与历史保护

父checkpoint SHA `580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`，累计2,348,576样本及从文件读取的1,153 update；两臂继承Adam后只改学习率，不重置moments或step。

```json
{
  "manifest.json": "121765F20D8AE8E74F4310930B805D8A69A1F6551C6CF8D631967C031AC8BE6E"
}
```

各已提交运行checkpoint SHA及课程原始样本计数另存window_report_evidence.json；模型和对局不进入Git。F24/F25/F26原源码、manifest、最终状态与数据保留，历史来源核验及数据审计记录保存在engineering_checkpoint/protected_inventory；正式input/source/seed清单尚未生成，种子排除算法仅已实现，需G1通过后实际分配。

## 暂停证明、Git与接续

独立closure SHA `D4D9041229178CC966E54C00219A175E57894B4115C3A491491886D6AFB23FC2`；登记计算进程全部退出，watchdog退出，controller.lock释放。停止原因为 `ENGINEERING_G1_INCOMPLETE; no authorized dispatch after 20:30`，没有自动唤醒。

本地源码提交：`4d0943df545aca1905a62c57af599b5e029681a8`；远程源码备份状态见remote_backup.json。报告提交与最终推送将在报告生成后进行，完整commit、报告SHA与远程状态由delivery_receipt.json记录，不能在这里提前声称成功。

受跟踪的本轮代码及说明按项暂存；33个历史未跟踪文件保留。main、Tag及历史Git未改写。仅GitHub失败时PUSH_PENDING继续有效，本地已核验源码提交仍为准入门槛。

后续需用户明确要求恢复并提供新的可用截止：

```powershell
python scripts/train_stage_f27.py --mode all --workers 4 --resume-paused --stop-at <用户授权的新截止ISO时间>
```

若仍为ENGINEERING_CHECKPOINT，先使用 --mode preflight --workers 4 --resume-paused --stop-at <新授权截止> 完成G1，再核验冻结源码与本地提交，才执行all；不得绕过缺失验收。完整实验目标、种子、统计门槛与原起点沿用，本报告没有执行上述未来恢复命令。
