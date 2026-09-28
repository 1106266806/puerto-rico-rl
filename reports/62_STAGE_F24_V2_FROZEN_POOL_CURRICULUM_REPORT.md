# F24 v2 冻结模型课程对照执行报告

## 结论

本轮工程验收通过，但正式入口在 **pilot 初始化**时因并发写入同一冻结文件而停止。v2 的 `final.json` 为 `INVALID`，没有完成任何 pilot update、正式训练或评测；因此`learning_evidence_status=NOT_ASSESSED`、`promotion_status=NOT_AUTHORIZED`。本次没有产生模型强弱证据，D0仍为冠军。按照源码冻结后的停止规则，没有修改执行代码并继续同一实验。

这次故障的第一处异常是两个同重复worker几乎同时在 `build_runtime()` 写入 `pilot/s0_initial.json`。`write_once()`先检查目标是否存在，然后两者共用 `s0_initial.json.tmp`；Windows在其中一个worker执行`os.replace()`时返回`WinError 32`。四worker仪器测试曾通过，但未用事件同步强制两臂同时到达这一共享写入点，因此未覆盖此竞争。错误归入`ProtocolViolation`并使控制器标记`INVALID`。首个回溯及原文件保存在本轮运行目录的`controller.stderr.log`与`final.json`。

## 身份、时间与执行量

| 项目 | 事实 |
|---|---|
| 协议 | `stage_f24_frozen_pool_curriculum_v2` |
| 分支 | `codex/stage-f24-v2-noon-local-backup` |
| v2 manifest 起点 | 2026-09-28 14:13:53.630595 UTC / 北京时间22:13:53.630595 |
| 原定评测截止 | 北京时间2026-09-29 11:00 |
| 原定总截止 | 北京时间2026-09-29 12:00 |
| 控制器启动 | 2026-09-28 15:15:54.950746 UTC / 北京时间23:15:54.950746，PID 61376 |
| pilot 首波开始 | 2026-09-28 15:16:02.502999 UTC / 北京时间23:16:02.502999 |
| 首波停止 | 2026-09-28 15:16:08.251925 UTC / 北京时间23:16:08.251925 |
| 终止记录 | 2026-09-28 15:16:08.254730 UTC / 北京时间23:16:08.254730 |
| 从manifest到终止的墙钟 | 3,734.624秒（1小时2分14.624秒） |
| pilot首波活动区间 | 5.749秒；没有update提交 |

| 固定任务 | 已完成 | 目标 | 说明 |
|---|---:|---:|---|
| pilot训练样本 / update | 0 / 0 | 98,304 / 48 | 四个worker在初始化期间退出；没有`latest.json`或checkpoint |
| pilot校准分片 / 对局 | 0 / 0 | 336 / 1,344 | 未开始 |
| 正式六运行样本 | 0 | 每运行131,072或262,144 | 未冻结预算和N；六终点均缺失 |
| 正式探索评测分片 / 对局 | 0 / 0 | 4,704 / 18,816 | 未开始，未读取效果 |
| 角色样本、课程分布 | `null` | 按协议验收 | 无已提交learner样本 |
| worker累计任务活动秒数 | `null` | — | 未有可信READY/BUSY任务计时；不能把首波墙钟冒充worker时间 |
| rollout / PPO / checkpoint耗时 | `null` | — | 没有已提交update或完整receipt |
| 预算及训练截止 | `null` | 一次性pilot冻结 | pilot与校准不完整，不能估时或改N |
| G5、统计与归档前验证 | 未执行 | 完整数据后执行 | 终止状态不允许输出效果标签 |

`pilot/wave_000016384_s0A_s0B_s1A_s1B.events.json`记录四次SPAWN和四次RETIRED，没有READY或COMMITTED。`pilot`目录仅留初始化与首波事件的JSON证据；没有`.pt`或`latest.json`。`missing.json`如实标记pilot、正式训练、评测和G5缺失。暂停次数为0；没有睡眠或远程连接导致的中断。

## 工程验收与来源保护

G1于2026-09-28 15:11:27.769000 UTC完成，八条固定命令全部退出0，命令累计1,122.508秒：

| 检查 | 实际结果 |
|---|---|
| 全量pytest | **472 passed**，1,086.25秒；独立`f24_v2_g1`缓存 |
| 全范围Ruff | PASS |
| 五个F24文件格式检查 | PASS |
| `mypy src` | 67个源码文件，PASS |
| 三个F24入口mypy | PASS |
| compileall | PASS |
| 10局随机整局 | 2,570决策，PASS |
| 2 seed跨进程replay | 四种配置、1,095决策，PASS |

定向F24测试另外为21项PASS；登记子进程的watchdog早退回收回归为1项PASS。G1通过不能抹去正式入口之后的并发故障。源代码冻结后没有为本轮修补`write_once()`或重试pilot。

v2来源哈希：`input_manifest.json` SHA-256 `6439B4801E3332F644FB9C65AC7A30D9A6D2B4975A50BF781144A28F3651803F`；`source_manifest.json` SHA-256 `0E3FFEE860E0EFD15B0387A621AD5AD3CEF35072CA86F882DB4DA449FE6BD6EB`；`seed_manifest.json` SHA-256 `73797E38D9BD65371D5183D379D38004739BAB277AACED2B0E67A29479ACDFE7`；`PREPARATION_READY.json` SHA-256 `A8FF69BFBA618040F6AA7B990691536408D01A8BBCB28FE8E50272659078ED0B`。父r0A checkpoint SHA-256 `580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`，历史update读取为1,153；PPO配置哈希`A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437`，F4配置哈希`9E4C1FF1AEBA5CE5AA6144DDE1ABA7D97E042E02465158072CFE426BD703DB7D`。

旧F24 v1证据保持原样：其manifest、`NEEDS_HANDOFF`终止记录和seed manifest哈希依次为`F644FF28D545E16146EF8E5EE2F8CAE510DCE20006B5A2C479FB25A652068227`、`26D0E0126EE235D583538EDC76340E933792D9BC574E4A61738CBA3804C3BCE6`、`783F9537DA989A355D754F66C17686E14A39D5454D0490D9A5D6CBFBB7D784D1`。F23 v2最终记录哈希`D3F02DA0EED92D4E0E67AC168FDFE499B4CB5CABE081817BBD3830FB52316267`。新正式训练种子已预留但未执行：TRAIN s0/s1/s2 base分别为300000036/37/38；PILOT base为300000039/40/41；校准base300000042，评测base300000048。旧F24 v1预留namespace仍被排除；新seed不得在后续无证据复用时被误记为已执行。

## 备份、停机与后续修复范围

G1后将本轮执行代码、测试、执行说明和完整Prompt58作为本地提交`16e9701769f27c2500ffb75f312e8c4cf624594d`；`local_backup.json`核验该提交对象可读取、168个冻结执行文件均受Git跟踪且工作文件与提交一致。该源码提交已正常推送至`origin/codex/stage-f24-v2-noon-local-backup`。运行产物和模型在忽略目录，不属于Git异地备份。历史33个未跟踪Prompt保持未暂存。Report62为单独归档提交，提交与推送结果以本报告之后的Git记录为准。

watchdog于北京时间23:16:09记录`CONTROLLER_EXIT_CLEANUP`，登记子进程`survivors={}`；PID 61376已退出，`controller.lock`已释放，复核时无Python计算进程。本轮未触发12:00硬停机。`final.json` SHA-256 `347027AB76BA3896EC3F39919A47378EF1FC7914A4A0FF0FF89C2DFF90F91907`，v2状态永久保留为`INVALID`，不删除或改写以冒充恢复。

下一轮若获独立协议授权，修复应把配对初始模型/Adam身份写入移至父进程一次性冻结，或让并发写入使用各自唯一临时路径并对已存在目标做严格内容一致性核验；以事件同步强制同重复A/B同时到达该点，验证首次执行及跨进程重入。之后须重新完成全量工程验收与源码冻结，在新身份和新时钟下开始，不能修改本v2源码后续跑同一运行。

本轮使用归档`prompts/58_STAGE_F24_V2_NOON_EXECUTION_PROMPT.md`，新增本报告`reports/62_STAGE_F24_V2_FROZEN_POOL_CURRICULUM_REPORT.md`。没有合并main、创建Tag或授权晋级。
