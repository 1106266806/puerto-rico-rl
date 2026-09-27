# F23 v2：修复后正式稳健性评测——Sol xhigh 夜间执行计划

## 1. 当前状态与固定目标

F23 v1 因冻结桌型从 Python tuple 写入 JSON 后读回为 list，被错误判定为输入变化而停止。F23.1 已修复该问题：工程准备凭证为 PASS，重复预检、跨进程重入、64 局仪器回归、全量 450 项测试和其他工程检查通过。v2 正式实验尚未启动，修复提交为 `58afa60`、`c9724a6`，远程备份待补推。

本轮完成原定 F23 固定 checkpoint 稳健性评测，不新增 PPO 训练。协议 `stage_f23_ecology_robustness_v2`，候选 `r0A`，D0 继续为冠军。沿用 16 桌、D0/r0A 配对、P0/P1/P2 对手映射和原统计门槛；不重新选择候选、更新模型或自动晋级。最多 12 小时，末 1 小时留作验证交付；四个 worker、每进程一个 Torch 线程。CALIBRATION 固定 192 个四座位分片／768 局；CONFIRM 固定 6,144 分片／24,576 局。首次创建 v2 正式 manifest 时才启动时钟，F23.1 工程时间单列。

## 2. G0：补齐备份，核验准备凭证

继续 `codex/stage-f23-manifest-recovery-repair`。先检查 AGENTS、Git、远程、未提交内容、原控制器和锁；保留 33 个历史未跟踪文件，不批量暂存。按归档最大编号新增本 Prompt 和 Report，不覆盖 Prompt 53、Report 56。

先正常执行 `git push -u origin codex/stage-f23-manifest-recovery-repair`。网络失败正常重试一次；仍失败即记 `PUSH_PENDING`，**停止本轮启动，不创建正式 manifest**。冲突不得强推或自行覆盖。

用 `load_and_verify_preparation_ready()` 核验 `runs/engineering_validation/stage_f23_v2/PREPARATION_READY.json` 的 PASS、空 missing 和完整身份；用 `status(RUN_ROOT)` 核验正式状态。`NOT_STARTED` 可首次启动；已有控制器只监控；`PAUSED` 仅在用户明确要求时恢复；其他终止状态保留证据。源码或准备身份不符交接 Astra，不现场修复。准备有效时不重复工程 preflight 或 450 项测试，正式结束仍执行 G5。

## 3. G1–G3：唯一控制器、重放、校准和确认

统一入口 `python scripts/evaluate_stage_f23.py --mode all --workers 4`，运行目录 `runs/strategy_diagnostics/stage_f23_ecology_robustness_v2/`。仅一个持续运行控制器；后台启动时使用隐藏窗口，保存 PID、进程创建时间、命令及独立 stdout/stderr 路径。首次启动后验证 manifest 协议、`run_kind=EXPERIMENT`、`deadline_at=started_at+43200`、`eval_finish_at=started_at+39600`、`training_started=false`。旧 v1 INVALID 和时间不变。

G1 固定重放：F22 旧 D0/r0A ×13 组合、`seed_index=0` 共 26 分片；F23 新 16 桌 × 两焦点、既有 F22 种子共 32 分片。每片同进程和跨进程各一次，合计 116 次分片／464 局。比较动作、RNG、终局、排名、真实收益、公开诊断，仅排除耗时和来源元数据。F23.1 的 64 局不替代该重放，差异即保存首个不同字段并停止。

G2 运行 192 个完整四座位校准分片，仅输出数量、完整性和耗时，不展示效果。可信计时需包括 timing receipt 和累计活动区间；缺失不得填零。正式耗时估计为下列三者最大值：校准总墙钟 ×6144/192；逐模型×桌型六片的最大完整耗时外推并含启动收尾；F22 实测 `13900.672 × 6144/4992` 秒。只有 `now + 1.25 × estimate <= manifest.eval_finish_at` 才冻结预算并继续。不足则 `BUDGET_INSUFFICIENT`，不减规模；冻结后不重估。

G3 按 `seed_index → TABLE_ORDER → D0、r0A` 执行 6,144 分片、24,576 局。焦点变更时三个对手保持身份。每片四座位完整、真实终局且身份与摘要校验通过后原子提交；已提交损坏不得删除重跑。初始化最长 300 秒，四座位单片最长 900 秒并受第 11 小时阶段截止；第 12 小时结束本轮工作。提前完成即交付，不追加实验。

## 4. 监控、暂停和异常

可在当前任务建立每 30 分钟静默续查，旧 F23 续查维持暂停。仅读紧凑数量、完整性和耗时；6,144 片未齐前不读确认效果。仅在阶段变化、失败、完成或需用户操作时通知。控制器活着不得启动第二份，进度暂时不变不能当作进程退出。

主动暂停使用 `python scripts/evaluate_stage_f23.py --mode pause`。只有停止派发、在途片安全完成、自有 worker 退出、PAUSED/缺失清单落盘且锁释放后，才显示“已安全暂停，可以合盖”。恢复须用户明确要求，以同一 all 入口补缺；暂停计入 12 小时，不重置时钟、种子、预算或结果计数。未主动暂停的睡眠、未知退出、单元超时停止交接。

低胜率、负效果或有限的异常行为指标按协议继续。源码、模型、身份或轨迹冲突保存证据交接 Astra；非法动作、空 mask、NaN/Inf 或信息边界破坏标 INVALID；纯时间不足标 INCOMPLETE。冻结执行代码、策略和门槛不得现场修改。

## 5. G4–G5：完整统计、验收和交付

全部确认数据完整后，排名和首位数组形状均须为 `(2,16,192,4)`；D0−r0A 排名差和 r0A−D0 首位率差先在相同 seed 的四座位配对均值。以原始 seed 重采样，10,000 次 bootstrap、seed `23023`，全部指标共用抽样。主指标三类桌型各占三分之一，逐类、16 桌、宏平均、密度交互、相对起始座位按冻结实现计算。

`ROBUSTNESS_PASS` 要求：三类等权排名改善点估计 ≥0.10 且 95% 区间下界 >0；每类排名下界 ≥0；全部 16 桌排名下界 ≥−0.10、首位率差下界 ≥−0.03；16 桌宏平均排名下界 ≥0；完整性、重放、信息边界及 G5 全部通过。其余完整结果由 `robustness_label()` 原代码判定为 `AVERAGE_GAIN_WITH_ROBUSTNESS_GAPS` 或 `NO_SUPPORTED_GENERALIZATION`。非 COMPLETE 为 `NOT_ASSESSED`，始终 `promotion_status=NOT_AUTHORIZED`。报告 16 桌绝对表现、独占／共同第一、交互、起始位置和解释性覆盖；不将生产条件视为角色必然更优。

G5 用独立 `f23_v2_g5` 缓存执行全量 pytest、全范围 Ruff、修改文件格式检查、`mypy src` 和 F23 入口类型检查、compileall、10 局随机整局、两 seed 跨进程 replay，并核验模型、源码、历史输入和分片。统计完整但 G5 失败不能标正式通过。

报告包含新实验 UTC/北京时间起止与总墙钟、来源核验／重放／校准／确认／暂停／G5／统计／交付实测时间、worker 累计活动秒数、数量和缺失、哈希、门槛、异常、执行／证据／晋级／备份状态。F23.1 工程约 32 分 12 秒、含交付约 36 分 48 秒仅作历史背景。结束后只提交本轮 Prompt、Report 和必要交付记录，正常 push；失败重试一次后记录 `PUSH_PENDING`。保留历史未跟踪文件，不合并 main、不建 Tag、不晋级。
