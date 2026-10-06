# F26 固定低学习率终点针对性保留复核报告

**执行状态 `COMPLETE`；证据标签 `TARGETED_RETENTION_NOT_ESTABLISHED`；晋级状态 `NOT_AUTHORIZED`。**

对应 [Prompt62](../prompts/62_STAGE_F26_TARGETED_RETENTION_PROMPT.md)。协议 `stage_f26_low_lr_targeted_retention_v1`。全部三个F25 L正式终点与原F21 r0A固定；F26生产流程没有训练、PPO更新或终点选择；全量工程套件包含历史独立仪器训练回归，不计本轮数量。D0仍为冠军。

六桌是原五个控制桌加X01，由F25已观察的保留缺口预先选择；只对这些既有三个终点与指定桌型作新种子复核，不证明28桌全面保留，也不回答L−R模型池收益非劣。F25历史结论及产物没有改写。

## 固定规模与实际完成量

| 集合 | 目标分片 | 实际分片 | 实际局数 |
| --- | --- | --- | --- |
| INSTRUMENT重放 | 16 | 16 | 64 |
| CALIBRATION | 96 | 96 | 384 |
| CONFIRM | 1536 | 1536 | 6144 |
| F26正式训练样本/update | 0 | 0 | 0 |

模型顺序PARENT/s0L/s1L/s2L，桌型顺序M1_RRR, M2_SSS, M3_D0_3, M4_ABC, M13_EXPERT_TRIPLE, X01。任务顺序seed_index→桌型→模型；每个任务四焦点座位完整、身份和终局校验后原子提交。历史对手与相对顺序固定，E才随焦点变化。

## 真实时间与安全停止

| 阶段 | 真实UTC / 北京时间 | 秒数 |
| --- | --- | --- |
| manifest起点 | 2026-10-06 00:52:11.561 UTC / 2026-10-06 08:52:11.561 北京时间 | — |
| final终止 | 2026-10-06 03:20:15.714 UTC / 2026-10-06 11:20:15.714 北京时间 | 8884.152 |
| 评测截止 | 2026-10-06 04:00:00.000 UTC / 2026-10-06 12:00:00.000 北京时间 | 绝对12:00 |
| 验证截止 | 2026-10-06 04:50:00.000 UTC / 2026-10-06 12:50:00.000 北京时间 | 绝对12:50 |
| watchdog回收 | 2026-10-06 04:59:00.000 UTC / 2026-10-06 12:59:00.000 北京时间 | 绝对12:59 |
| 全部交付总截止 | 2026-10-06 05:00:00.000 UTC / 2026-10-06 13:00:00.000 北京时间 | 绝对13:00 |
| 独立终止核验 | 2026-10-06 03:27:39.199 UTC / 2026-10-06 11:27:39.199 北京时间 → 2026-10-06 03:28:30.631 UTC / 2026-10-06 11:28:30.631 北京时间 | 51.431 |

实现区间从manifest至G1启动，包含交错定向测试和来源审计；单独净实现/审计时间未拆分，保留null。工程阶段曾修正父checkpoint计数字段名、显式Python模块导出及历史输入返回值适配；均在G1及源码冻结前修正。16项定向测试通过，24.02秒；类型与Ruff通过。前期失败描述见engineering_activity.json，非正式训练/评测，不伪造独立日志或计时。

| 阶段 | UTC / 北京时间 | 实测秒/说明 |
| --- | --- | --- |
| 实施至G1启动（合并墙钟） | 2026-10-06 00:52:11.561 UTC / 2026-10-06 08:52:11.561 北京时间 → 2026-10-06 01:13:28.537 UTC / 2026-10-06 09:13:28.537 北京时间 | 1276.976 |
| 预检同进程2次/独立进程1次 | 2026-10-06 01:45:21.978 UTC / 2026-10-06 09:45:21.978 北京时间 → 2026-10-06 01:47:12.034 UTC / 2026-10-06 09:47:12.034 北京时间 | 110.057 |
| 固定重放 | 2026-10-06 01:48:29.170 UTC / 2026-10-06 09:48:29.170 北京时间 → 2026-10-06 01:50:43.192 UTC / 2026-10-06 09:50:43.192 北京时间 | 134.022 |
| G1完整命令边界 | 2026-10-06 01:14:04.205 UTC / 2026-10-06 09:14:04.205 北京时间 → 2026-10-06 01:44:21.034 UTC / 2026-10-06 09:44:21.034 北京时间 | 1816.829 |
| G5完整命令边界 | 2026-10-06 02:51:51.250 UTC / 2026-10-06 10:51:51.250 北京时间 → 2026-10-06 03:19:32.755 UTC / 2026-10-06 11:19:32.755 北京时间 | 1661.505 |
| 预算冻结时点 | 2026-10-06 01:54:49.415 UTC / 2026-10-06 09:54:49.415 北京时间 | 一次性决定，不重算或选档 |
| 本地源码commit（Git秒精度） | 2026-10-06 01:48:23.000 UTC / 2026-10-06 09:48:23.000 北京时间 | 命令净耗时null |
| 源码正常push | 2026-10-06 01:48:57.562 UTC / 2026-10-06 09:48:57.562 北京时间 → 2026-10-06 01:48:59.881 UTC / 2026-10-06 09:48:59.881 北京时间 | 2.319 |

工程全量套件中旧阶段仪器训练样本与额外测试对局总数未统一汇总，记null；它们不计入F26正式训练（0）或固定64/384/6144局。没有主动暂停、未知退出或硬停止。

独立终止核验重算统计，与保存summary逐字段严格一致；核验期间新增游戏0、新增更新0。131个正式控制器登记子进程全部退出；G1与独立重入控制器退出证据另存g1_watchdog_cleanup.json、reentry_watchdog_cleanup.json。

| calibration活动区间 | UTC / 北京时间 | 墙钟秒 |
| --- | --- | --- |
| 0 | 2026-10-06 01:50:43.576 UTC / 2026-10-06 09:50:43.576 北京时间 → 2026-10-06 01:54:49.413 UTC / 2026-10-06 09:54:49.413 北京时间 | 245.837 |

calibration worker任务活动秒累计：952.1078005998861; 与总墙钟分开。

并行worker生命周期累计：981.838秒；未退休记录0，不当作总墙钟。

| confirm活动区间 | UTC / 北京时间 | 墙钟秒 |
| --- | --- | --- |
| 0 | 2026-10-06 01:54:54.468 UTC / 2026-10-06 09:54:54.468 北京时间 → 2026-10-06 02:51:51.182 UTC / 2026-10-06 10:51:51.182 北京时间 | 3416.714 |

confirm worker任务活动秒累计：13526.528916299809; 与总墙钟分开。

并行worker生命周期累计：13665.051秒；未退休记录0，不当作总墙钟。

固定重放证据：{"ended_at": 1791251443.192591, "evidence": {"instrument/cross_process.json": "C1B0FD2DCEEDA603A8A87D0E209C7E00D51C4DBD769AC8CE695D2AAA5464D4A7", "instrument/input_manifest.json": "E7178CB0CDDFD21B4B4740FC418BE1E68A9D009FF118DF08090F3423715F08CA", "instrument/instrument_task_manifest.json": "7E5497E14FDE61215F4994FEAD622B5B959D6817BD5A65D42BFF2EC69CA0214F", "instrument/manifest.json": "8ABF47E886885677B6256B094F25F2485F68119003AAF9B3FFA4553706B6A350", "instrument/same_process.json": "C1B0FD2DCEEDA603A8A87D0E209C7E00D51C4DBD769AC8CE695D2AAA5464D4A7", "instrument/seed_manifest.json": "819C5C643D5074F2FA8A725D80FD3C1EC755BB633127508B56E443D6F0F2FC15", "instrument/source_manifest.json": "765772E7C4F4AF5FEF94BA129E5313E503B54BC2DB8D3B26955E503382EA64A8"}, "games": 64, "protocol": "stage_f26_low_lr_targeted_retention_v1", "shards_executed": 16, "source_hash": "765772E7C4F4AF5FEF94BA129E5313E503B54BC2DB8D3B26955E503382EA64A8", "started_at": 1791251309.1708179, "status": "PASS"}

控制器与watchdog均退出，全部登记子进程已核验退出，锁释放；没有HARD_STOP。未修改系统睡眠设置、未自动关机。

## 模型、桌型、种子与预算

| 模型 | Checkpoint SHA-256 |
| --- | --- |
| PARENT | 580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349 |
| s0L | DBEFF4C2EBA6CC2A595546CC131715D6F1B3DCC0E1B8ADC866AB31D9E2E1FAEA |
| s1L | 7409CFFCFB44B13125F4903FEA5E31FA8F3A6E856FDE4CA8D9DB56DFEC003BBB |
| s2L | 9B12833BD3DF25684877B5DA9329614A32DFFB3CC4601655E138541A441A2B08 |

| 桌型 | 模板 |
| --- | --- |
| M1_RRR | E / R / R / R |
| M2_SSS | E / StrategicHeuristicBot / StrategicHeuristicBot / StrategicHeuristicBot |
| M3_D0_3 | E / D0 / D0 / D0 |
| M4_ABC | E / A / B / C |
| M13_EXPERT_TRIPLE | E / SLD_v3 / QB_v3 / HHE_v3 |
| X01 | E / SLD_v3 / SLD_v3 / SLD_v3 |

PARENT使用原ppo_stage_c配置；三个L使用ppo_stage_f25_L严格配置，lr0.000075。F25来源身份、131072新增样本/64update和Adam学习率在加载前核验；允许只读加载器构造临时Adam，禁止执行优化器更新。

种子清单：
```json
{
  "CALIBRATION": {
    "base": 340000000,
    "count": 4,
    "stride": 1
  },
  "CONFIRM": {
    "base": 340000198,
    "count": 64,
    "stride": 1
  }
}
```

从340000000逐整数扫描，有界等差数列精确相交排除历史实际/预留/仪器范围；旧F24 v2初始化游标未知时保守排除整个预留范围。仪器仅复用F25 EVALUATION首seed，正式新CONFIRM seed未用于测试/校准。原始来源证据与所有排除空间见seed_manifest.json；F25 15624件分片/提交/timing及F24 15120件保护文件均核验。

预算：
```json
{
  "calibration_sha256": "C3AD7073FCBAB5192BAB9614C7AB028A73C3581C25D3555B7151384265737910",
  "decided_at": 1791251689.4155352,
  "decision": {
    "drain_seconds": 900,
    "estimated_seconds": 4322.070587428571,
    "evaluation_finish_at": 1791259200.0,
    "expected_shards": 1536,
    "feasible": true,
    "safety_factor": 1.25
  },
  "input_hash": "E7178CB0CDDFD21B4B4740FC418BE1E68A9D009FF118DF08090F3423715F08CA",
  "manifest_hash": "7DCD9A1555423DC43678F6E9948F05BBAA637065AA7DF7A4DA93E7AF2AB50161",
  "protocol": "stage_f26_low_lr_targeted_retention_v1",
  "seed_hash": "819C5C643D5074F2FA8A725D80FD3C1EC755BB633127508B56E443D6F0F2FC15",
  "source_hash": "765772E7C4F4AF5FEF94BA129E5313E503B54BC2DB8D3B26955E503382EA64A8",
  "status": "PASS",
  "task_hash": "D937CA7A068D7949F692772DD97954DE6825C403FF7CB6727A09B3F1E97E3725"
}
```

冻结耗时的三个投影分别为：3933.388905秒, 4169.436362秒, 4322.070587秒。终止后仅依据原冻结校准receipt核验最大值与原4322.070587秒一致，没有重新选择预算、重写budget/READY或改变准入。

源码首次正常push已核验到b22205ed1d8e2e2f1c2baef0487faef5cdb48175；报告生成及后续本地提交/远程核验真实时间另存report_generation、report_commit、remote_backup、delivery_receipt，未知净归档耗时不填零。

## 新种子配对统计与全部门槛

形状(4,6,64,4)，先同seed与座位配对后平均四座位。三既有训练重复×64原始seed交叉bootstrap10000次，seed26026，各指标共享draws。PARENT三次引用不增加独立训练重复。以下为边际95%区间，不称同时置信带。

| 桌型 | L−PARENT排名改善[95%CI] | 第一组差[95%CI] | 排名≥−0.10 | 首位≥−0.03 | 三重复排名点估计 |
| --- | --- | --- | --- | --- | --- |
| M1_RRR | -0.002604 [-0.011719, +0.007812] | -0.002604 [-0.011719, +0.007812] | PASS | PASS | -0.007812, +0.000000, +0.000000 |
| M2_SSS | -0.165365 [-0.296875, -0.029948] | -0.026042 [-0.093750, +0.040365] | FAIL | FAIL | -0.218750, -0.128906, -0.148438 |
| M3_D0_3 | +0.066406 [+0.019531, +0.114583] | +0.057292 [+0.015625, +0.098958] | PASS | PASS | +0.078125, +0.062500, +0.058594 |
| M4_ABC | -0.001302 [-0.007812, +0.000000] | -0.001302 [-0.007812, +0.000000] | PASS | PASS | -0.003906, +0.000000, +0.000000 |
| M13_EXPERT_TRIPLE | +0.026042 [-0.058594, +0.105469] | +0.016927 [-0.048177, +0.082031] | PASS | FAIL | -0.015625, +0.070312, +0.023438 |
| X01 | -0.042969 [-0.121094, +0.036458] | -0.019531 [-0.074219, +0.037760] | FAIL | FAIL | -0.023438, -0.070312, -0.035156 |

六桌宏平均排名：-0.019965 [-0.049913, +0.009766]；第一组差：+0.004123 [-0.014757, +0.024089]。三重复宏排名：[-0.031901041666666664, -0.011067708333333334, -0.016927083333333332]。

主要结果：M1/M3/M4的两项门槛通过；M13首位率门槛、M2和X01的两项门槛未过。M2三重复排名点估计均为负，排名CI上界<0，支持方向性退化；但上界仍高于−0.10，不能声称超过容忍幅度已被区间确认。M13/X01的未过指标区间包含0，属于保留证据不足。六桌宏平均区间也包含0，不能用它替代逐桌门槛。

逐桌区间解释：

- M1_RRR rank：通过预设非劣门槛；-0.002604 [-0.011719, +0.007812]。

- M1_RRR first_place：通过预设非劣门槛；-0.002604 [-0.011719, +0.007812]。

- M2_SSS rank：方向性负效应证据，但未证实超过容忍幅度；-0.165365 [-0.296875, -0.029948]。

- M2_SSS first_place：非劣证据不足；-0.026042 [-0.093750, +0.040365]。

- M3_D0_3 rank：通过预设非劣门槛；+0.066406 [+0.019531, +0.114583]。

- M3_D0_3 first_place：通过预设非劣门槛；+0.057292 [+0.015625, +0.098958]。

- M4_ABC rank：通过预设非劣门槛；-0.001302 [-0.007812, +0.000000]。

- M4_ABC first_place：通过预设非劣门槛；-0.001302 [-0.007812, +0.000000]。

- M13_EXPERT_TRIPLE rank：通过预设非劣门槛；+0.026042 [-0.058594, +0.105469]。

- M13_EXPERT_TRIPLE first_place：非劣证据不足；+0.016927 [-0.048177, +0.082031]。

- X01 rank：非劣证据不足；-0.042969 [-0.121094, +0.036458]。

- X01 first_place：非劣证据不足；-0.019531 [-0.074219, +0.037760]。

## 24个模型×桌型绝对表现

| 模型 | 桌型 | 平均名次 | 第一组比例 | 独占第一 | 共同第一 | 平均终局分差 | seed | 局数 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PARENT | M1_RRR | 1.003906 | 0.996094 | 0.996094 | 0.000000 | 0.000000 | 64 | 256 |
| PARENT | M2_SSS | 2.105469 | 0.335938 | 0.335938 | 0.000000 | -5.414062 | 64 | 256 |
| PARENT | M3_D0_3 | 1.125000 | 0.886719 | 0.867188 | 0.019531 | -0.164062 | 64 | 256 |
| PARENT | M4_ABC | 1.000000 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 64 | 256 |
| PARENT | M13_EXPERT_TRIPLE | 1.343750 | 0.703125 | 0.699219 | 0.003906 | -1.781250 | 64 | 256 |
| PARENT | X01 | 1.218750 | 0.828125 | 0.824219 | 0.003906 | -0.695312 | 64 | 256 |
| s0L | M1_RRR | 1.011719 | 0.988281 | 0.988281 | 0.000000 | -0.117188 | 64 | 256 |
| s0L | M2_SSS | 2.324219 | 0.335938 | 0.332031 | 0.003906 | -5.957031 | 64 | 256 |
| s0L | M3_D0_3 | 1.046875 | 0.953125 | 0.949219 | 0.003906 | -0.054688 | 64 | 256 |
| s0L | M4_ABC | 1.003906 | 0.996094 | 0.996094 | 0.000000 | -0.003906 | 64 | 256 |
| s0L | M13_EXPERT_TRIPLE | 1.359375 | 0.695312 | 0.695312 | 0.000000 | -1.933594 | 64 | 256 |
| s0L | X01 | 1.242188 | 0.824219 | 0.824219 | 0.000000 | -0.867188 | 64 | 256 |
| s1L | M1_RRR | 1.003906 | 0.996094 | 0.996094 | 0.000000 | -0.011719 | 64 | 256 |
| s1L | M2_SSS | 2.234375 | 0.300781 | 0.285156 | 0.015625 | -5.890625 | 64 | 256 |
| s1L | M3_D0_3 | 1.062500 | 0.937500 | 0.933594 | 0.003906 | -0.066406 | 64 | 256 |
| s1L | M4_ABC | 1.000000 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 64 | 256 |
| s1L | M13_EXPERT_TRIPLE | 1.273438 | 0.757812 | 0.750000 | 0.007812 | -1.351562 | 64 | 256 |
| s1L | X01 | 1.289062 | 0.789062 | 0.781250 | 0.007812 | -0.976562 | 64 | 256 |
| s2L | M1_RRR | 1.003906 | 0.996094 | 0.996094 | 0.000000 | -0.007812 | 64 | 256 |
| s2L | M2_SSS | 2.253906 | 0.292969 | 0.292969 | 0.000000 | -5.718750 | 64 | 256 |
| s2L | M3_D0_3 | 1.066406 | 0.941406 | 0.925781 | 0.015625 | -0.070312 | 64 | 256 |
| s2L | M4_ABC | 1.000000 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 64 | 256 |
| s2L | M13_EXPERT_TRIPLE | 1.320312 | 0.707031 | 0.707031 | 0.000000 | -1.675781 | 64 | 256 |
| s2L | X01 | 1.253906 | 0.812500 | 0.812500 | 0.000000 | -1.011719 | 64 | 256 |

独占/共同第一从完整players competition rank推导；历史joint_first字段不当作多人并列指示器。机制诊断不作因果结论或现场调参。

终局分差定义为本人最终分数减全场最高分；它不包含doubloons＋goods的并列破同分项，所以分差为0仍可能名次为2。第一组比例使用规则结算后的真实competition rank。

F25背景：L−R保留22桌+0.147569 [0.086963,0.203125]，L−PARENT保留22桌+0.033144 [−0.002841,0.070391]。历史数据未并入F26数组或区间，原RETENTION_SIGNAL_WITH_TRADEOFFS标签不变。

## 工程验收与身份哈希

G1：PASS，所有命令退出码0；总命令活动秒1816.780。

| 实际命令 | 退出码 | 秒数 | 输出末尾 |
| --- | --- | --- | --- |
| C:\Python\Python314\python.exe -m pytest -p tests.training.f25_legacy_compat -q --basetemp runs/f26_g1_pytest_tmp -o cache_dir=runs/f26_g1_pytest_cache | 0 | 1781.277 | ....................................... [ 98%] / ..........                                                               [100%] / 514 passed in 1779.68s (0:29:39) /  |
| C:\Python\Python314\python.exe -m ruff check src tests scripts validation | 0 | 0.083 | All checks passed! /  |
| C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f26.py scripts/evaluate_stage_f26.py tests/training/test_stage_f26_evaluation.py | 0 | 0.075 | 3 files already formatted /  |
| C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f26_g1_mypy_cache | 0 | 18.183 | Success: no issues found in 67 source files /  |
| C:\Python\Python314\python.exe -m mypy scripts/stage_f26.py scripts/evaluate_stage_f26.py --follow-imports=silent --cache-dir runs/f26_g1_mypy_cache | 0 | 15.659 | Success: no issues found in 2 source files /  |
| C:\Python\Python314\python.exe -m compileall -q src scripts tests validation | 0 | 0.133 |  |
| C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0 | 0 | 0.326 | random games=10 seed=0 decisions=2570 status=PASS /  |
| C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0 | 0 | 1.044 | cross-process replay games=2 seed=0 configurations=4 (random+explicit Governor) decisions=1095 digest=sha256 status=PASS /  |

G5：PASS，所有命令退出码0；总命令活动秒1661.456。

| 实际命令 | 退出码 | 秒数 | 输出末尾 |
| --- | --- | --- | --- |
| C:\Python\Python314\python.exe -m pytest -p tests.training.f25_legacy_compat -q --basetemp runs/f26_g5_pytest_tmp -o cache_dir=runs/f26_g5_pytest_cache | 0 | 1628.013 | ....................................... [ 98%] / ..........                                                               [100%] / 514 passed in 1626.53s (0:27:06) /  |
| C:\Python\Python314\python.exe -m ruff check src tests scripts validation | 0 | 0.102 | All checks passed! /  |
| C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f26.py scripts/evaluate_stage_f26.py tests/training/test_stage_f26_evaluation.py | 0 | 0.075 | 3 files already formatted /  |
| C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f26_g5_mypy_cache | 0 | 16.945 | Success: no issues found in 67 source files /  |
| C:\Python\Python314\python.exe -m mypy scripts/stage_f26.py scripts/evaluate_stage_f26.py --follow-imports=silent --cache-dir runs/f26_g5_mypy_cache | 0 | 14.837 | Success: no issues found in 2 source files /  |
| C:\Python\Python314\python.exe -m compileall -q src scripts tests validation | 0 | 0.133 |  |
| C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0 | 0 | 0.322 | random games=10 seed=0 decisions=2570 status=PASS /  |
| C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0 | 0 | 1.029 | cross-process replay games=2 seed=0 configurations=4 (random+explicit Governor) decisions=1095 digest=sha256 status=PASS /  |

| 产物 | SHA-256 |
| --- | --- |
| PREPARATION_READY.json | 50444BAD0F6A334419EDAABD4C75391CE36A917E71DD88DCEB9476D6E2C8822A |
| READY_FOR_CONFIRM.json | 888838BA54D194464072BBB3ED48D9564B40C0587D1D1262A418827DBDD66D3F |
| budget.json | 8670E9CE140A09AE1C33DAB0831D9E7E731D2FA25980F580FA21BCD0A7A2F145 |
| calibration_task_manifest.json | 129D184912ABCE27DE8A2477E54777A2042D7F3165BD5B8522E44289B7AEAF6D |
| confirm_task_manifest.json | D937CA7A068D7949F692772DD97954DE6825C403FF7CB6727A09B3F1E97E3725 |
| final.json | AEF6544309095501619B091FD7881AE4E418A85D9E35B133A239C57B3B7C8867 |
| frozen_plan.json | AEBF2E1CCD9851F9660837C06E1FD615903BB784E4A2CFDD46BA03FD206D7401 |
| input_manifest.json | E7178CB0CDDFD21B4B4740FC418BE1E68A9D009FF118DF08090F3423715F08CA |
| local_backup.json | 2FC6263A2F8F17C4A7B548C98C38AF973FF034C4D45DF7D123BDFC7E13B49A45 |
| manifest.json | 7DCD9A1555423DC43678F6E9948F05BBAA637065AA7DF7A4DA93E7AF2AB50161 |
| missing.json | B6A1F6C275F668DEEC0567AA55DF7A2A17104E415441E91E165CA5B09122FA43 |
| protected_inventory.json | 3141D27F0085B6F54B0CDDAC959D38E01691B19EEC896A7ACE2B59C5D60D978A |
| replay_status.json | DB5EBF8744EFA8DDDA0DF431E5B23E8C9067DEAA82F8935432762E6494567D99 |
| seed_lineage_verification.json | 5E347BCB05A1E20E0B38722DBC1F7D819ACD95E4183829470C46B2D70CBD990C |
| seed_manifest.json | 819C5C643D5074F2FA8A725D80FD3C1EC755BB633127508B56E443D6F0F2FC15 |
| source_manifest.json | 765772E7C4F4AF5FEF94BA129E5313E503B54BC2DB8D3B26955E503382EA64A8 |
| summary.json | 6E0E8A2946DBD178D09F50752F5B00B7E445EE4A498B3DB113A30576EF39F82E |
| validation_g1.json | D3EC7E3CA319CE000D8BB70C340B12F927679323D3F5A739E154AE73F82F5A3A |
| validation_g5.json | 20B1B6C8F5F74003991CED40D18C4060260CEA6A663949B06E79E7A8181F84E4 |
| watchdog_cleanup.json | B6EB7AAE53EABC6A168AC5C0EE1BF95DEF85772B38AA9810063752201062DEF6 |

G1/G5显式使用原历史兼容插件，不扩大范围、不跳过失败。新回归证明真实F26控制器连续任务、ACK重复/丢失、暂停排空恢复、错误来源/LR和损坏提交拒绝；16项定向PASS并纳入全量套件。

缺失清单：
```json
{
  "CALIBRATION": [],
  "CONFIRM": [],
  "g5": false,
  "replay": false
}
```

## Git与交付

分支codex/stage-f26-targeted-retention；基线402d052bb63244dda24a7e01f58c769c019a5d15。

源码本地备份：
```json
{
  "execution_file_count": 179,
  "local_commit": "b22205ed1d8e2e2f1c2baef0487faef5cdb48175",
  "source_manifest_sha256": "765772E7C4F4AF5FEF94BA129E5313E503B54BC2DB8D3B26955E503382EA64A8",
  "status": "VERIFIED"
}
```

本报告完成后单独本地commit与正常push，每次30秒、失败最多重试一次。报告自身commit及push在生成时尚未发生，真实结果由delivery_receipt.json绑定本报告字节SHA、最终commit及远程核验，不作自引用承诺。

只暂存本轮文件，保留33个历史未跟踪Prompt。不改main、不merge、不创建Tag、不强推、不晋级。模型和运行产物未通过Git备份。

最终安全停止和完整Git/归档状态以交付receipt再次核验。
