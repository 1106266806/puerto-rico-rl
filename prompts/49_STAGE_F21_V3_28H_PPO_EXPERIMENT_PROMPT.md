PLEASE IMPLEMENT THIS PLAN:
# F21 v3：28 小时原规模 PPO 实验与完整交付

## 一、已确认的协议

本计划替代 F21 v2 的 18 小时执行安排。**由 Sol Extra High 完成必要修改和工程验收，通过后自动启动实验。** 工程准备独立计时；首次创建 v3 实验 manifest 时，才开始连续的 28 小时预算。

沿用已验收的 F21.1 调度和恢复实现，保留原研究问题：相同训练量下，早期角色熵干预 B 是否优于标准 PPO 续训 A。

| 项目 | 固定设置 |
|---|---|
| A/B 起点 | D0 权重和 Adam，历史步数 1,300,000 |
| A 臂 | 标准 PPO |
| B 臂 | 已实现的早期角色熵干预 |
| 训练重复 | 三次，A/B 配对，共六运行 |
| 每运行新增样本 | 1,048,576 |
| 每次 update | 512 steps × 4 environments＝2,048 样本 |
| 每运行 update | 512 |
| 六运行总新增样本 | 6,291,456 |
| 调度 | 每段 32 次 update；四路、两路分两波 |
| checkpoint | 每次 update 提交；N/4、N/2、N 留存 |
| DEV | 仅终点，12 seeds、13 组合、四座位、六模型加 D0 |
| HOLDOUT | 96 seeds、13 组合、四座位、六模型加 D0 |
| 资源 | CPU，最多四个 worker，每个一个 Torch 线程 |
| 总预算 | 28 小时，最后一小时用于验证和交付 |
| 冠军 | D0；不自动晋级 |

奖励仍为 `terminal_rank`，非终局零奖励。网络、课程、对手、学习率、基础 PPO 配置和统计门槛沿用冻结设置。生产条件、角色选择和“仅焦点玩家有产能”仅作解释性记录。

**不修改基础 PPO 配置中的 `total_env_steps`。** 新增训练量由 F21 协议常量管理。

v2 实测外推约需 25.75 小时，28 小时提供约 2.25 小时额外余量。这只是规划依据；v3 必须重新完成 pilot 校准。

## 二、必要实现：独立身份、完整种子证据和预算

### 2.1 版本与修改范围

从 `5ffe4eb` 创建或继续：

```text
codex/stage-f21-v3-28h-experiment
```

直接更新现有三个入口，不复制另一套调度器：

- `scripts/stage_f21.py`
- `scripts/train_stage_f21.py`
- `scripts/evaluate_stage_f21.py`

配套更新 F21 协议配置、测试和执行说明。保留 F20 执行源码、规则引擎、基础 trainer、正式 schema 及历史报告。

固定新身份：

```python
PROTOCOL = "stage_f21_role_exploration_v3"
TOTAL_SECONDS = 28 * 3600
FINALIZATION_SECONDS = 3600

ENGINEERING_ROOT = "runs/engineering_validation/stage_f21_v3"
EXPERIMENT_ROOT = "runs/ppo_baseline/stage_f21_role_exploration_v3"

TARGET_SAMPLES = 1_048_576
PILOT_SAMPLES = 16_384
SAMPLES_PER_UPDATE = 2048

assert TOTAL_SECONDS == 100_800
assert TARGET_SAMPLES // SAMPLES_PER_UPDATE == 512
```

保持 `stage_f21_state` checkpoint 字段名，使用内部 `protocol` 和完整恢复身份区分版本。v3 必须拒绝 v1/v2 checkpoint、READY 和恢复身份。

旧 v1/v2 的运行目录、工程准备文件和产物全部保留。旧准备文件只按历史哈希核验，不能用 v3 代码重跑旧 preflight 来更新它们。

### 2.2 历史种子排除

现有 `freeze_seed_history()` 显式处理了 v1，需要补入刚完成的 v2 pilot。

必须逐项读取并核验：

1. v1、v2 的 manifest 和 seed manifest。
2. 各自六个 pilot 的 `latest.json`、所指 checkpoint 哈希和恢复身份。
3. checkpoint 中的 `collector_state.episode_cursor`。
4. 已执行评测分片中的实际 seed。
5. 原工程验收的种子证据和本轮 INSTRUMENT 种子。

按原始训练重复合并 A/B 的使用范围：

```python
# episode_cursor 是下一个 episode ID，包含已启动的活动对局。
used_count = max(cursor_a, cursor_b)
used_progression = (namespace_base, 1_000_003, used_count)
```

要求：

- checkpoint 中的训练 seed 必须匹配对应 namespace。
- v2 六个 pilot 必须均为 16,384 样本、8 次 update。
- v2 全部 156 个分片及 624 局完整性必须通过。
- 未执行的旧 TRAIN／DEV／HOLDOUT 空间记为“预留”，不能伪称已使用。
- 保留 v1 未完整落盘轨迹的保守排除范围，并注明证据性质。
- 来源缺失、哈希冲突或上界不明时停止，不换起点绕过。
- 将临时来源复制到工程目录的内容哈希快照，避免后续 pytest 清理影响证据。

新正式 namespace 的候选 base 从 **240,000,000** 开始，逐整数扫描，每个 namespace 最多尝试 10,000 次；仍使用精确有界等差数列相交检查。

本轮 INSTRUMENT 固定采用：

```python
INSTRUMENT_TRAIN_BASES = (940_000_041, 940_000_042, 940_000_043)
INSTRUMENT_EVAL_SEEDS = range(940_100_041, 940_100_057)
```

仪器 namespace 的完整预留范围与实际执行证据分别记录，并全部排除出正式空间。新工程验收期间不创建正式 seed manifest。

### 2.3 预算契约

沿用当前 `freeze_budget()` 的算法，只将总预算改为 100,800 秒；不降低 1.25 安全系数。

其判定必须等价于：

```python
estimated_train = pilot_cycle_seconds * TARGET_SAMPLES / PILOT_SAMPLES

required_seconds = (
    now - started_at
    + 1.25 * (
        estimated_train
        + estimated_dev_seconds
        + estimated_holdout_seconds
    )
    + 3600
)

feasible = required_seconds <= 100_800
```

阶段绝对截止时间继续从终点倒推：

```python
deadline = started_at + 100_800
holdout_finish = deadline - 3600
dev_finish = holdout_finish - 1.25 * estimated_holdout_seconds
train_finish = dev_finish - 1.25 * estimated_dev_seconds
```

用 v2 实测输入作为固定预算回归案例：

```python
cycle = 627.1391667227435
dev = 3369.561398744583
holdout = 26956.491189956665
elapsed = 1034.6907420158386

required = elapsed + 1.25 * (cycle * 64 + dev + holdout) + 3600

assert 92_713 < required < 92_714
assert required > 18 * 3600
assert required < 28 * 3600
```

该案例对应训练截止约第 16.47 小时、DEV 截止约第 17.64 小时、HOLDOUT 截止第 27 小时。**这些是测试示例，实际截止必须由 v3 新 pilot 冻结。**

预算不足仍返回 `BUDGET_INSUFFICIENT`，不缩减 N、重复数或评测数量，也不延长本次预算。

## 三、执行顺序与夜间运行纪律

### G0：保护历史、建立工程记录

- 检查 AGENTS、Git、远程和现有未提交修改。
- 保留原有 33 个未跟踪历史文件，不批量暂存。
- 建立工程起止时间和阶段记录。
- 将 F19、F20、F21 v1、F21 v2 产物，以及 v2 工程证据加入受保护哈希清单。
- 核对 D0、冻结对手、基础配置与当前实现基线。
- 用 v2 pilot 数据生成历史容量预测，仅用于提前发现不可能的安排，不代替新 pilot。

### G1：工程验收与源码冻结

执行：

```powershell
python scripts/train_stage_f21.py --mode preflight --workers 4
```

preflight 仅操作 v3 工程目录。通过后生成新的 `PREPARATION_READY.json`；不创建实验 manifest，不生成 `READY_FOR_FORMAL.json`。

全部执行代码、配置、测试和依赖身份冻结后，创建开发提交并正常 push。此后不再修改执行代码。

工程通过后，**无需再次询问用户，直接启动下一阶段**。

### G2：新 pilot 与正式 READY

启动统一入口：

```powershell
python scripts/train_stage_f21.py --mode all --workers 4
```

首次创建 v3 manifest 开始 28 小时时钟。已有 manifest 必须恢复原时钟。

pilot 固定：

- 六个 D0 独立克隆，各 16,384 样本、8 次 update。
- 先 `r0A/r0B/r1A/r1B`，后 `r2A/r2B`。
- B 的退火 target 仍为 1,048,576。
- `r0A/r0B` 终点评测：624 局、156 分片。
- 实际两波墙钟与稳定 update 外推取较保守值。
- 评测按总墙钟及逐组合外推取较保守值。
- 计时缺失为未知；缺乏可信 pilot 时间时停止预算冻结。
- v2 pilot 权重、分片和预算不得导入。

新 pilot 完整且预算通过后，冻结任务清单、阶段截止与 READY。六个正式运行重新从 D0 权重及 Adam 初始化。

### G3–G4：正式训练与完整评测

调度顺序保持：

```python
for segment_end in range(65_536, TARGET_SAMPLES + 1, 65_536):
    run_wave(("r0A", "r0B", "r1A", "r1B"), segment_end)
    run_wave(("r2A", "r2B"), segment_end)
    assert_all_six_reached(segment_end)

validate_final_sample_floors()
freeze_endpoint_model_hashes()
run_complete_dev()
run_complete_holdout()
```

固定任务数量：

| 集合 | 对局数 | 四座位分片 |
|---|---:|---:|
| PILOT_EVAL | 624 | 156 |
| DEV | 4,368 | 1,092 |
| HOLDOUT | 34,944 | 8,736 |
| DEV＋HOLDOUT | 39,312 | 9,828 |

N/4、N/2 仅保存 checkpoint，不增加中途 DEV 或根据表现选模型。DEV 的效果不改变是否执行完整 HOLDOUT。

继续使用已验收的 worker 生命周期、唯一提交指针、ACK 校验、分片完整性、期限封装与恢复额度：

- 初始化最多 300 秒。
- 单 update／四座位分片最多 900 秒，同时受阶段截止约束。
- checkpoint 已提交、ACK 丢失时按磁盘事实计数一次。
- 损坏的已提交产物、身份冲突、非法动作、空 mask、NaN/Inf：停止并标 INVALID。
- 未知中断不自动重试；已确认外部中断按既有一次额度恢复。
- 低胜率或负效果照常完成协议。
- 纯时间不足保留固定 N 和缺失清单，标 INCOMPLETE。
- 源码冻结后发现语义问题，保存首个差异和复现，交接 Astra；不现场修改后继续同一实验。

### 持续运行与监控

- 使用一个可持续运行的本地控制器；若后台启动，Windows 使用隐藏窗口，保存 PID、进程启动时间及独立 stdout/stderr 日志。
- 仅当确认原控制器退出且锁释放后，才考虑同一入口恢复；不能只凭进度暂时不变启动第二个控制器。
- 允许在同一任务设置每 30 分钟一次的静默续查；旧 v2 续查保持暂停。只在阶段变化、失败、完成或需要处理时通知。
- 续查使用当前 Sol 任务，不创建其他模型任务。终止状态和交付完成后暂停该续查。
- HOLDOUT 未完整结束前，监控仅读取完成量、完整性与耗时，不读取效果汇总。

## 四、验收与统计门槛

### 工程验收

保留 F21.1 全部调度、事务提交、真实 A/B 下一次更新恢复、轨迹中立和信息边界测试，并增加：

1. v2 实测预算案例：18 小时不可行、28 小时可行。
2. 非有限／非正耗时、刚好到截止、重新进入不续时。
3. v3 拒绝旧协议 checkpoint、READY 和 manifest。
4. 历史排除同时覆盖 v1/v2 pilot；旧预留空间不计为实际使用。
5. 种子来源缺失、checkpoint 哈希变化、游标与 namespace 冲突均失败。
6. preflight 不创建正式 manifest；工程准备时间不计入 28 小时。
7. 已存在正式 manifest 时，测试只验证其前后不变。
8. DEV／HOLDOUT 数量仍为 4,368／34,944。

G1 与 G5 各运行全量 pytest、全范围 Ruff、修改文件格式检查、`mypy src`、三个 F21 脚本类型检查、compileall、10 局随机整局和两个跨进程 replay。

两阶段使用各自的 v3 basetemp/cache；不排除已知失败项，不改写旧 v1/v2 测试产物。未改规则引擎，不重跑千局规则验收。

### 效果判定

完整性通过后，沿用 `(7, 13, 96, 4)` 留出数组与交叉配对 bootstrap：10,000 次、统计 seed `20020`。

主比较 B−A，并报告 A−D0、B−D0。候选条件全部保留：

- B−A、B−D0 在 M7–M12 的平均排名改善均 ≥0.10，95% 区间下界均 >0。
- 至少两个训练重复 B−A >0，全部重复均 ≥−0.10。
- B−A、B−D0 在 M1/M2/M3/M4/M13 各自满足排名区间下界 ≥−0.10、首位率区间下界 ≥−0.03。
- 每个混合组合的 B−D0 排名点估计 ≥−0.10，13 组合宏平均区间下界 ≥0。
- 工程、种子、样本量、课程 floors 和评测完整性全部通过。

标签继续由现有 `evidence_label()` 输出，不由执行者自行解释。非 COMPLETE 均为 `NOT_ASSESSED`；始终 `promotion_status=NOT_AUTHORIZED`。

## 五、时间、归档和交付

实施时重新核对编号，预计新增 **Prompt 49、Report 52**。完整归档本计划；历史 Prompt 和 Report 不覆盖。

报告至少包含：

- 工程准备和实验运行各自的起止 UTC／北京时间、阶段秒数和总墙钟。
- pilot、正式 rollout、PPO update、checkpoint、DEV、HOLDOUT、验证及归档耗时。
- checkpoint 保存时间从完整 receipt 汇总；未知值保留 null。
- worker 累计活动时间与总墙钟分开，明确计时覆盖范围。
- 六运行实际／目标样本、update、对局、角色样本及吞吐。
- 新 pilot 的预算计算、冻结截止和所有未完成任务。
- 正式主比较、逐重复结果、保留能力门槛与解释性覆盖。
- 模型、源码、输入、历史产物哈希及实际验证结果。
- `execution_status`、`learning_evidence_status`、`promotion_status`、`backup_status`。
- 分支、提交、远程同步状态，以及原有未跟踪文件状态。

仅提交本轮代码、测试、配置、必要文档和归档。正常 push 当前开发分支，网络失败重试一次，仍失败记录 `PUSH_PENDING`；不强推、不合并 main、不创建 Tag。

**完成标准：**新协议通过工程验收，按固定 28 小时时钟完成或如实终止实验，产物可恢复、状态可信、报告及 Git 交付完整。完整执行不要求模型一定改善。
