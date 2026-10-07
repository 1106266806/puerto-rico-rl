# F28：父策略约束工程实现与主动暂停——窗口0001报告

状态：**ENGINEERING_CHECKPOINT**；原因：**USER_REQUEST**。完整G1尚未通过，生产计算未启动。
探索性标签：NOT_ASSESSED；promotion_status=NOT_AUTHORIZED。

用户在实施期间通知2026年10月7日13:00临时出门、需要熄屏，要求有序停止并保留接续能力。
已停止自动推进，保留原manifest/窗口时间记录，另存提前停止约束及唯一暂停请求；不生成实验终止final.json。

## 已完成实现

- 新增F28公共逻辑、训练/评测入口、两份配置、执行说明和两份测试。
- C/K均为学习率0.000075、20%冻结模型池；唯一干预为K加入0.10×KL(parent||learner)，温度1、全部learner决策等权。
- 参考按父配置严格加载；旧加载器要求optimizer，因此构造独立临时Adam加载后丢弃。参考eval/无梯度，不进入learner Adam。
- 构造参考使用fork_rng；每rollout按512批次缓存，KL在同次backward/裁剪之前加入；不替learner选动作。
- 独立恢复身份绑定系数、方向、范围、温度、参考模型/配置和objective；权重加载前拒绝差异。
- 复用既有collector、事务底层、整局执行和通用worker生命周期；保留公平屏障、跨窗口提交、暂停及watchdog。

## 时间和安全退出

- 实施起点UTC / 北京时间：2026-10-07T04:04:38.000+00:00 / 2026-10-07T12:04:38.000+08:00
- 原窗口截止（保留历史）：2026-10-08T05:00:00.000+00:00 / 2026-10-08T13:00:00.000+08:00
- 用户本次提前截止：2026-10-07T05:00:00.000+00:00 / 2026-10-07T13:00:00.000+08:00
- 定向测试起止：2026-10-07T04:17:36.118+00:00 / 2026-10-07T12:17:36.118+08:00 → 2026-10-07T04:27:54.740+00:00 / 2026-10-07T12:27:54.740+08:00；受监督墙钟618.621693秒。
- 安全关闭：2026-10-07T04:33:07.704+00:00 / 2026-10-07T12:33:07.704+08:00。
- 截至关闭实施墙钟：1709.704211秒，不等同并行worker累计。
- 报告生成：2026-10-07T04:36:44.436+00:00 / 2026-10-07T12:36:44.436+08:00。
- 计算、测试及验证进程和watchdog均实际身份核验已退出；controller.lock已释放。
- 已安全停止，可以合盖。报告Git操作有限时，delivery_receipt再次核验进程退出。
- 未修改睡眠设置、未自动关机、未创建F28自动续查；旧F27续查保持PAUSED。

## 生产进度

| 阶段 | 实际完成 | 固定总量 |
|---|---:|---:|
| pilot update / 样本 | 0 / 0 | 48 / 98,304 |
| 校准分片 / 对局 | 0 / 0 | 504 / 2,016 |
| 正式update / 样本 | 0 / 0 | 384 / 786,432 |
| 正式评测分片 / 对局 | 0 / 0 | 4,704 / 18,816 |
| 公平屏障 | 0 | 2 |

六路s0C/s0K/s1C/s1K/s2C/s2K的pilot/formal游标均为0。
正式source/input/seed、预算、计划和READY尚未冻结。PREPARATION_READY不存在，完整G1/G5没有完成。
没有生产已提交样本需要重训，也没有生产样本丢失；下次从工程验收接续，仪器权重不得进入正式训练。

## 实际检查

- 完整F28定向pytest：43 passed，测试自身617.32秒。不是全仓库pytest/G1。
- C与原F27 P20连续两次2048样本更新模型/Adam及原PPO指标精确一致。
- C/K连续两次更新与一次提交退出、换窗口跨进程恢复第二次，模型/Adam/环境/对手/课程/RNG/计数精确一致。
- 真实四worker、READY/ACK/暂停/排空/异常退出/进程回收、非法身份及不可变写入回归通过。
- PARENT/K仪器终点×M2/X01/D03/H03，同/跨进程16分片、64局，PASS。
- F28仪器已提交21次完整update、43008样本；另有F27等价参照2次update/4096样本。全部为独立测试，不计生产。

| 检查命令 | 退出码 | 实测秒 |
|---|---:|---:|
| C:\Python\Python314\python.exe -m ruff check src tests scripts validation | 0 | 0.074900 |
| C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f28.py scripts/train_stage_f28.py scripts/evaluate_stage_f28.py tests/training/test_stage_f28_training.py tests/training/test_stage_f28_evaluation.py | 0 | 0.063612 |
| C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f28_checkpoint_mypy_src | 0 | 16.402935 |
| C:\Python\Python314\python.exe -m mypy scripts/stage_f28.py scripts/train_stage_f28.py scripts/evaluate_stage_f28.py --follow-imports=silent --cache-dir runs/f28_checkpoint_mypy | 0 | 14.084533 |
| C:\Python\Python314\python.exe -m compileall -q src scripts tests validation | 0 | 0.124492 |
| C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0 | 0 | 0.307587 |
| C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0 | 0 | 1.013736 |

完整pytest尚未运行，不拼接部分测试冒充G1。格式/类型/随机整局/replay均是本次实际结果。
历史兼容插件与冻结F20–F27源码未修改，临时根f27_f28前缀继续原夹具路径范围，未扩大插件来隐藏失败。

### 保留的早期错误

- types_1：5项类型错误，涉及可选期限接口和旧模块显式导出；已修正，日志保留。
- targeted_fast_1：7项通过后，临时目录父目录缺失引发fixture错误；改为独立平面临时根。
- targeted_fast_2：8项通过后，collector尚未启动lane，初始snapshot失败。夹具按原初始化顺序启动lane后比较，未采样learner动作，仅排除臂标识phase。
- targeted_fast_3：37 passed/6 deselected，作为排查证据；之后完整F28定向43项通过。
- 报告维护脚本首次把JSON数组交给对象读取器而失败，发生在任何报告写入前；已改为显式数组读取。与训练无关。
- 原日志和尝试证据保留，失败不算生产update。

### 测试源码与工程快照

测试期间没有修改执行源码。engineering_test_source.json取自本次真实仪器目录。
测试后仅在docs/Prompt补充用户暂停指令；全部执行代码、配置和测试哈希仍等于测试清单。
engineering_checkpoint.json保存当前完整源码/运行时快照及本地提交；完整G1仍待下次执行。

## Git、哈希和归档

- Branch：codex/stage-f28-parent-policy-anchor。
- 工程提交：c4e18dcdf0534140e2d75140beea5d38d9bc60d1。
- 工程源码备份：SYNCED；普通推送一次成功，远程跟踪ref等于该提交。
- 报告单独提交，完整commit、实际文件SHA/Git blob SHA与最终推送状态由delivery_receipt独立记录。
- 33个历史未跟踪Prompt保留；只提交本轮文件，未改main/Tag/D0/H1，不消费真人数据。
- 权重、仪器回放和runs忽略，不宣称Git备份。
- Prompt：prompts/66_STAGE_F28_PARENT_POLICY_ANCHOR_PROMPT.md（原规格和实际停止补充）。
- Report：reports/70_STAGE_F28_PARENT_POLICY_ANCHOR_WINDOW1_REPORT.md。

| 文件 | SHA-256 |
|---|---|
| manifest.json | 804B090D37A29CC0264E9BF12427E2FB8B5FFA4096D12D4B9402FC39D58043F7 |
| engineering_checkpoint.json | 914F1CCBE216E151765EB3DF4077BC1754475B8ABBD68165D5660C15F980781E |
| engineering_inputs.json | CAC83D3C11D33A26381A8AC4E4BCAACC8330FEA8A8EC8F0837412A4298E40D06 |
| engineering_test_source.json | 1E349CDF9CD3EC1E7813F20AC5383CEF2A6EE2F0A9F847E5A2F2D0CFD6135355 |
| windows/0001/window.json | 6F121E97AA396C881935953F66575A0FD714C716F7AEB7678C042F709AB4A56B |
| windows/0001/user_requested_early_stop.json | 07B97872374FEA91C062E02C6C82273821E5EAA10EC6962EED6A0047F6CA9D25 |
| windows/0001/pause_request.json | 5E52C4B846A609282AF6BBB3C67FDD6CCCF90641599D6115A3AEF909A45E6C24 |
| windows/0001/pause_result.json | 297F103DADEB038BBCF299DAD576CD33BD7B01ED1BF66002611008ED0B24870E |
| windows/0001/closure.json | 952F26396D5BF3883C0785B26BB63B1603C9DBB4659BDD7CD15A0EF9719E2B2B |
| windows/0001/terminal_audit.json | 54631DB513570162494CEFD98CF8F14E99DC28289705790717442F8790180EFA |
| targeted_full_1.log | DD5A4DCB02BB3D72EB89E404DBFBCD608A97B463C5A0C8902F86DDB2D292243A |
| final_static_results.json | 23AAE15EF9FE156F1905A23D35E431E19DEEAB93893B43BF1155D71BEC3FEAFB |

父/参考SHA：580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349；实际累计样本2348576、update1153核验通过。

## 接续入口

用户明确给出新的可用截止后，核验工程提交/快照、窗口0001 closure/delivery，再追加窗口0002。
原manifest起点沿用；旧10月8日13:00授权不自动唤醒已关闭窗口。

```powershell
python scripts/train_stage_f28.py --mode preflight --workers 4 --resume-paused --stop-at <新的授权截止ISO时间>
# 完整G1通过、正式源码冻结与本地提交核验后：
python scripts/train_stage_f28.py --mode all --workers 4
```

剩余顺序：完整G1 → 冻结/本地准入 → 六pilot → 504校准 → 预算 → 正式训练 → 4704评测 → G5/统计/交付。
当前为可接续工程检查点，不标正式准入。未知耗时null，worker完整活动秒数未独立计量，不与墙钟混算。

### 仪器提交清单（非生产）

```json
[
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_two_real_updates_exact_af1\\resumed\\instrument\\s0K\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "EBED718C87102805893F9B3E815C68FF1CCE0A527DBD6D345E24D839D74C5D1A"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_two_real_updates_exact_af1\\direct\\instrument\\s0K\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "4FA0308CE02FCA32BBF194C6E89371BF1EB5FCAFC23E4736F5C0686C91DFE770"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_two_real_updates_exact_af0\\resumed\\instrument\\s0C\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "0B09BDE7C1B812C0E1C10BD01D5C24A60C847E417E21D02CCB7BBD50247E696C"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_two_real_updates_exact_af0\\direct\\instrument\\s0C\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "BFA48DD6688900C9671AA6A29FEF78354592E2D251E55E9E698A7A36375E6D8D"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_reference_construction_pr0\\reference\\instrument\\s0K\\latest.json",
    "samples": 2048,
    "updates": 1,
    "sha256": "FA8415B943C28EEB1261973241BF0419F89DE8B8FC5D730357BE60007094E4E5"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_real_low_lr_instrument_ch0\\real_games\\instrument\\s0K\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "151D3B86FE4245F0850E396FD1C0CE4B7CC66AAE62CD40560683450CD8E3B1F2"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_four_real_workers_complet0\\wave\\instrument\\s0C\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "3B426C32740E7B5AA11C23FF78A8F1944025A6AC237AE52EED17F81A256D8FE7"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_four_real_workers_complet0\\wave\\instrument\\s0K\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "3E8E051B0E9AD7FCCC86C4D3C80EBCA1F316FF11BC970EEB4704106B6A9B6D24"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_four_real_workers_complet0\\wave\\instrument\\s1C\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "321F34D3FC5847C0C3CD88621ACFB7E60026F7CCFB348E6A8CFEA227F0C26C10"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_four_real_workers_complet0\\wave\\instrument\\s1K\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "90E057756651693294A02790369B586DADADD2D662C31A0E84E18C4526880D6C"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_c_matches_f27_p20_two_ful0\\f28\\instrument\\s0C\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "AFEA07ECE7FBF9547B97BDC307ED5B12F8986E04334DABA0160562298D72D282"
  },
  {
    "path": "D:\\spark\\编程练习\\波多黎各\\runs\\f27_f28_targeted_tmp\\test_c_matches_f27_p20_two_ful0\\f27\\instrument\\s0P20\\latest.json",
    "samples": 4096,
    "updates": 2,
    "sha256": "F17A59E0576E3C62B4C16CE5CA11451440B2A4A7C54A7E9A62C3FB6289932F22"
  }
]
```
