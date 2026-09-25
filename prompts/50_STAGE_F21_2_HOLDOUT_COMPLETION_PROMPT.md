# F21.2：补齐现有留出评测，支持主动暂停与恢复

本 Prompt 记录本轮实际执行的固定方案。用户明确选择“仅补齐现有评测”；可用总墙钟 28 小时，实施模型为 Sol xhigh。旧 F21 v3 的六路训练和 DEV 已完整，HOLDOUT 在电脑睡眠后因单分片 `UNIT_TIMEOUT` 停止。本轮是版本化的中断后补评测，不是训练重复。

## 固定目标与身份

```python
PROTOCOL = "stage_f21_v3_holdout_completion_v1"
ORIGIN_PROTOCOL = "stage_f21_role_exploration_v3"
TOTAL_SECONDS = 28 * 3600
FINALIZATION_SECONDS = 3600
WORKERS = 4
TORCH_THREADS = 1
STARTUP_SECONDS = 300
MAX_SHARD_SECONDS = 900
EXPECTED_REFERENCED = 4395
EXPECTED_NEW = 4341
EXPECTED_TOTAL = 8736
assert EXPECTED_REFERENCED + EXPECTED_NEW == EXPECTED_TOTAL
```

六个训练终点各为 1,048,576 learner 样本；DEV 引用 1,092 分片／4,368 局；HOLDOUT 引用旧 4,395 分片／17,580 局，新执行 4,341 分片／17,364 局，合并 8,736 分片／34,944 局。预检必须重算并核对，数量不符即停止。新 manifest 首次创建即开始 28 小时连续计时，包含实现、测试、评测、暂停和交付；第 27 小时停止派发评测，最后一小时验收与归档，提前完成即结束。

不训练 PPO，不调用 optimizer，不重做 pilot，不改变已有模型、D0、对手、种子、动作、奖励和统计门槛。旧 v3 的 `INCOMPLETE / UNIT_TIMEOUT / resume_allowed=false` 原样保留。

## 代码与数据来源

从提交 `3972319` 创建或继续 `codex/stage-f21-v3-holdout-completion`。新入口为 `scripts/complete_stage_f21_holdout.py`，模式 `preflight / replay / evaluate / pause / status / summarize / all`；正式命令为：

```powershell
python scripts/complete_stage_f21_holdout.py --mode all --workers 4
```

所有新产物放入 `runs/strategy_diagnostics/stage_f21_v3_holdout_completion/`。只新增脚本、测试和文档；不改 F20/F21 旧脚本、旧配置或历史产物。保留原有 33 个未跟踪 Prompt，不批量暂存。

G0 逐项核验旧 manifest、输入／种子／源码／冻结计划／READY、六个终点 checkpoint、D0、对手、配置、课程 floors、DEV、旧最终状态、缺失清单、睡眠证据和停止后完整性审计，保存路径及 SHA-256。使用原冻结计划生成 8,736 个语义任务，仅依据任务键和经验证的磁盘分片划分引用与缺失。睡眠边界分片 `eval/HOLDOUT/r1A/M7_S_OLD_SLD_QB/0075` 已落盘，必须引用一次。

旧 `verify_sources()` 会动态枚举脚本目录；新增脚本后不能直接调用它，也不能改写旧源码清单。改为逐项核对旧清单已记录文件及运行时版本，再冻结本轮新增脚本、测试和依赖的独立源码身份。不得调用会写旧目录的旧 `run_evaluation()`、`summarize()` 或 `all`。可以复用原整局函数、四座位验证器、配对统计和 worker 生命周期。

旧分片仅按路径／哈希引用，不复制成新结果。新分片保留原语义任务、模型、种子、座位与对手顺序，记录本轮执行协议和源码、旧来源协议与哈希。一个语义任务只能有一个权威来源；重复、身份冲突或已提交损坏即停止。

## 固定执行顺序

G1 先完成仪器验收并冻结源码。评测 worker 直接调用原 `play_f21_game()`；每决策只调用一次 `act()` 与 `step()`。四座位为一个原子分片，校验动作／RNG／终局摘要、真实终局、有限值及焦点座位顺序。沿用 STARTING→IDLE→BUSY worker 状态机；READY 前不派发，ACK 必须与 lease、worker 和磁盘提交一致。

G2 在独立 `INSTRUMENT` 目录做重放：每个组合取旧完整分片中任务键最小者，共 13 个；加入睡眠边界分片；去重后按任务键补足 20 个。全部四座位同进程及跨进程重放并与旧动作、终局、RNG、排名、收益及公开诊断对比。七个模型都须加载并跑完整局；未覆盖模型用原 HOLDOUT 第一个任务做仪器对照。仪器产物不进入正式 4,341 分片。

预算取旧 pilot 对剩余任务的外推和本轮逐组合重放外推中较大者，含加载和调度开销，乘 1.25 安全系数。要求 `now + 1.25 * estimate <= deadline - 3600`。缺乏可信计时或预算不足时停止，不缩样本、不延长。

G3 四个 CPU worker、每个一个 Torch 线程，只执行缺失任务。每个四座位分片完整后原子写入。完成前监控只读取数量、完整性和耗时，不读部分效果。

### 主动暂停

出门前运行：

```powershell
python scripts/complete_stage_f21_holdout.py --mode pause
```

暂停请求带唯一 ID。控制器停止派发，等待已有分片在原 900 秒期限内完成，回收自有 worker、保存状态、释放锁并显示“已安全暂停，可以合盖。”；显示前不能宣称安全。到地方用同一 `--mode all` 恢复，只补缺失任务，暂停仍计入 28 小时；请求消费后不重复触发。无主动暂停的睡眠、未知退出、单元超时、非法动作、NaN/Inf 或身份冲突均保留证据并停止，不自动改成合法暂停。

## 统计与验收

G4 仅在完整、来源唯一的 `(7, 13, 96, 4)` 留出排名和首位率数组构成后计算。先座位配对，再形成 `(3, 13, 96)` 的 B−A、A−D0、B−D0 差；复用原 10,000 次、统计 seed 20020 的交叉配对 bootstrap。D0 的重复引用不增加独立训练样本。

保持原候选条件：B−A 和 B−D0 在 M7–M12 的平均排名改善均 ≥0.10 且 95% 下界 >0；至少两个训练重复 B−A >0，全部 ≥−0.10；B−A、B−D0 在 M1/M2/M3/M4/M13 各满足排名下界 ≥−0.10、首位率差下界 ≥−0.03；每个混合组合 B−D0 点估计 ≥−0.10，13 组合宏平均下界 ≥0。A−D0 保持原长训信号门槛。用原 `evidence_label()` 判定。生产、角色和公开产能只是解释，机制分层不足 50 个原始 seed 只作描述。

明确分开旧 `origin_execution_status=INCOMPLETE`、本轮 `completion_execution_status`、`evaluation_complete`、`learning_evidence_status` 和永远 `promotion_status=NOT_AUTHORIZED`。本轮完整性或工程验收失败时学习证据为 `NOT_ASSESSED`。

新增测试覆盖固定划分、旧进度漏记分片、旧源码改动、来源区分、错位／重复／损坏拒绝、真实四 worker 调度、暂停后在途任务完成及恢复、时钟不重置、重放一致、统计方向与标签边界。最终执行全量 pytest、Ruff、修改文件格式、`mypy src` 与新脚本、compileall、10 局随机整局和两个跨进程 replay，前后核对旧历史及六模型 SHA。冻结后出现语义问题交接，不现场改协议。

报告独立记录本轮与旧 v3 时间、实际 worker 活动秒数、所有任务和缺失、配对效果、解释性覆盖、身份哈希、验证结果、暂停／中断、Git 状态。预计 Report 53，落盘前重新查编号。只提交本轮相关文件并正常 push 开发分支；不合并 main，不建 Tag，不晋级 D0。
