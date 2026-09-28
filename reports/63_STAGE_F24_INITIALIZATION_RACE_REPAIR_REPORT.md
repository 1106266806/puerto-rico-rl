# F24 初始化并发写入修复报告

本轮用户请求为“修复目前问题”。工程状态 **PASS**；仅修复与验收，未启动正式pilot、训练、校准或评测，也未创建未来实验manifest。旧F24 v2保持`INVALID / NOT_ASSESSED`，D0未晋级。

## 根因与修改

Report62及旧final记录表明，同重复A/B worker在初始化时同时写入`pilot/s0_initial.json`。旧函数使用同一`s0_initial.json.tmp`，两个进程竞争临时文件和替换操作，触发Windows WinError32。这是本地并发写入问题，与GitHub443连接无关。

只修改F24局部`write_once()`：每个写入者使用独立临时文件，完成flush/fsync及精确字节读回后，以`os.link`在同一文件系统原子发布完整文件，且不覆盖已存在目标。竞争失败者严格核验目标内容：等价内容接受，冲突和损坏拒绝。只清理自己的临时文件；文件系统不支持发布操作时明确失败，不退回覆盖写入。严格JSON规范表示保留，等价重复调用不改变原字节或mtime。

未修改旧F23写入函数、训练算法、PPO/GAE、策略调用顺序、RNG、模型或规则引擎。对应新增回归与执行说明同步更新。

## 回归证据

- 通过双进程同步屏障，使旧实现两个写入者先准备同一临时路径，再按确定顺序发布，稳定复现一个成功、另一个文件错误。首次测试仅同步到发布前，Windows调度下未能稳定暴露错误；补充第二道屏障后得到确定复现，未据此修改生产语义。
- 相同JSON内容并发写入均通过；不同内容只有一个权威提交，另一个报ProtocolViolation。重复写入字节与mtime不变。
- 注入发布失败时无已提交文件或残留私有临时文件；已有损坏文件保持原样并报错。
- 真实`s0A/s0B` INSTRUMENT初始化强制同时到达发布点：模型及Adam摘要完全一致；第二次独立进程重入通过，初始化记录未改写，未创建latest训练提交。
- 定向命令：`python -m pytest -q tests/training/test_stage_f24_training.py -k 'shared_temporary or concurrent_immutable or publication_failure or initialization_synchronized or immutable_f24_json' --basetemp runs/f24_race_targeted2_tmp -o cache_dir=runs/f24_race_targeted2_cache`：5 passed、17 deselected，32.81秒。
- 最终全量pytest：**476 passed，1637.55秒**。保留原A/B真实完整更新及跨进程恢复、四worker波次、事务提交等回归。没有排除失败项。

完整验收命令如下；统一前缀为当前Python解释器，独立缓存位于runs。每个命令退出码均为0，整体源码身份前后相等。

| 命令参数 | 退出码 | 墙钟秒 |
|---|---:|---:|
| `-m pytest -q --basetemp runs/f24_race_full_tmp -o cache_dir=runs/f24_race_full_cache` | 0 | 1639.824 |
| `-m ruff check src tests scripts validation` | 0 | 0.162 |
| `-m ruff format --check scripts/train_stage_f24.py tests/training/test_stage_f24_training.py` | 0 | 0.146 |
| `-m mypy src --cache-dir runs/f24_race_full_mypy_cache` | 0 | 32.833 |
| `-m mypy scripts/stage_f24.py scripts/train_stage_f24.py scripts/evaluate_stage_f24.py --follow-imports=silent --cache-dir runs/f24_race_full_mypy_cache` | 0 | 26.783 |
| `-m compileall -q src scripts tests validation` | 0 | 0.320 |
| `scripts/play_random_games.py --games 10 --seed 0` | 0 | 0.586 |
| `scripts/validate_cross_process_replay.py --games 2 --seed 0` | 0 | 2.067 |

Ruff通过；格式检查2文件通过；mypy src覆盖67文件，三个F24入口类型检查通过；compileall通过；10局随机整局2570决策通过；跨进程replay为2seed、4种配置，1095决策通过。

## 时间与保护证据

- 工程证据开始 UTC / 北京时间：2026-09-28T15:44:50.238676+00:00 / 2026-09-28T23:44:50.238676+08:00。
- 完整验收开始：2026-09-28T15:51:08.102852+00:00 / 2026-09-28T23:51:08.102852+08:00。
- 完整验收结束：2026-09-28T16:19:31.879090+00:00 / 2026-09-29T00:19:31.879090+08:00，墙钟1703.776秒。
- 报告生成：2026-09-28T16:21:27.006736+00:00 / 2026-09-29T00:21:27.006736+08:00，从工程证据起点至此2196.768秒。
- 来源核验、实现、定向回归及归档未分别连续计时，分阶段值为null；并行worker活动累计秒数未采集，保持null，不能将各进程CPU时间当总墙钟。Git提交及网络备份在报告生成后执行，结果以Git记录及交付消息为准。

受保护清单共128文件，前后SHA-256全部一致，含旧F24 v1/v2运行记录、历史依赖、基础配置及父模型。父模型SHA-256仍为`580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`。旧v2 final SHA-256仍为`347027AB76BA3896EC3F39919A47378EF1FC7914A4A0FF0FF89C2DFF90F91907`。

工程证据目录：`runs/engineering_validation/stage_f24_initialization_repair/`，包括protected_before/after、8份验收日志、validation、handoff及进程退出核验。validation.json实际字节SHA-256：`AD7BA21373D2322E73473CD1F61B2C7310B317924ED03AF88FDEFB5DEF11713D`；源码身份规范JSON摘要：`3B3296B925D32F1D8BC6B81BF159F58BEFEB08A017686B5AFA4370D30AFC9270`（该摘要不是历史文件字节哈希）。运行产物和模型仍被Git忽略，不宣称已远程备份。

北京时间00:20:15进程核验：Python进程0，旧v2控制器锁不存在。测试驱动和子进程已退出。本轮没有正式计算控制器或自动续查。

## Git、归档和后续

分支：`codex/stage-f24-initialization-race-repair`，起点`0813b71335eaaf8be2caeec506b9a3533f3d5ef0`。本轮仅暂存F24入口修复、对应测试、执行说明、Prompt59和Report63；原有33个历史未跟踪文件保留。修复及报告在本报告之后形成新本地提交，正常推送最多重试一次；远程失败仅记PUSH_PENDING，不否定本地修复验收。未合并main、未创建或修改Tag、未改写历史。

Prompt：`prompts/59_STAGE_F24_INITIALIZATION_RACE_REPAIR_PROMPT.md`。
Report：`reports/63_STAGE_F24_INITIALIZATION_RACE_REPAIR_REPORT.md`。

此次修复已验收，但旧v2为终止运行且源码身份已经改变，不能直接复用旧READY继续执行。后续实验应另行确定运行身份和准备凭证；本次不启动下一轮。
