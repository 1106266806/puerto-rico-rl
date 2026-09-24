PLEASE IMPLEMENT THIS PLAN:
# F21.1：调度与恢复工程修复——验收后交付 Sol，暂不启动长期训练

## 1. 原因、目标与边界

F21 没有完成的直接原因是**新增评测调度器存在启动顺序错误**：

1. 父进程启动 worker 后，把“没有活动任务”当成“已经可以接收任务”。
2. worker 尚未完成初始化，父进程就派发了评测任务。
3. worker 随后发送首次合法 `READY`，父进程发现它已有活动任务，错误抛出 `F21 duplicate eval worker READY`。
4. 错误发生于源码冻结之后，按原计划停止本轮，而没有现场修改后继续。

验收没发现这个错误，是因为现有测试直接操作 worker，并主动等待 `READY`，没有经过真实父进程调度循环。

实际结果：

- 六路 pilot 完成 98,304 个样本、48 次更新。
- pilot 评测仅完成 2/156 个分片。
- 正式训练、开发评测、留出评测均未开始。
- manifest 创建至停止为 **50 分 11.225 秒**，并非耗尽 18 小时。
- 这次失败不能说明 PPO 无效、机器性能不足或 B 臂效果不好。

本轮由 Astra Medium **只修复工程并完成验收**。不启动六路 pilot、正式长期训练、开发集或留出集；允许在独立 `INSTRUMENT` 身份下运行必要的短更新与整局回归测试。未来由 Sol Extra High 启动的新实验，仍采用修复验收完成后独立计算的 18 小时预算。

继续沿用原实验参数、奖励、对手、统计门槛和 D0 冠军身份。

## 2. 修改范围与关键调度代码

从 `8a3c8f0` 创建或继续开发分支：

```text
codex/stage-f21-v2-runtime-repair
```

直接修复现有三个 F21 脚本，避免再复制一套调度实现：

- `scripts/stage_f21.py`
- `scripts/train_stage_f21.py`
- `scripts/evaluate_stage_f21.py`

新执行身份固定为：

```python
PROTOCOL = "stage_f21_role_exploration_v2"
ENGINEERING_ROOT = "runs/engineering_validation/stage_f21_v2"
EXPERIMENT_ROOT = "runs/ppo_baseline/stage_f21_role_exploration_v2"
```

旧 F21 v1 的运行目录、manifest、模型、报告和 Prompt 保留原样；旧源码通过 Git 提交保留。v2 不导入旧 pilot 权重或分片，不转换旧恢复身份。

### 2.1 明确区分 worker 启动、空闲和忙碌

训练和评测使用同一套小型 worker 生命周期类型，但保留各自的任务执行函数，不重构基础 trainer：

```python
from enum import Enum, auto

class WorkerState(Enum):
    STARTING = auto()
    IDLE = auto()
    BUSY = auto()
    RETIRED = auto()


def receive_ready(worker, message):
    if worker.state is not WorkerState.STARTING:
        raise ProtocolViolation("unexpected READY")

    validate_worker_identity(worker, message)
    worker.state = WorkerState.IDLE


def dispatch(worker, task, lease):
    if worker.state is not WorkerState.IDLE:
        raise ProtocolViolation("worker is not ready")
    if not worker.process.is_alive():
        raise WorkerExited("worker exited before dispatch")

    worker.active_task = task
    worker.active_lease = lease
    worker.state = WorkerState.BUSY
    worker.connection.send({
        "op": task.operation,
        "task": task,
        "lease": lease,
    })
```

固定规则：

- 第一次收到并校验 `READY` 之前禁止派发。
- 每个 worker 同时最多一个 lease。
- ACK 必须匹配 task、lease、worker 实例和已提交产物。
- 首次 READY 后再次出现 READY 属于协议错误。
- 合法完成后才转回 `IDLE`。
- 初始化最长 300 秒，同时受阶段截止时间约束；不能让初始化卡住无限等待。
- 单次 update／四座位评测分片仍最长 900 秒，训练段不受这个单元上限限制。

### 2.2 ACK 丢失、进程退出和超时先核对提交事实

当前实现部分路径先因 EOF 报错，或者发现产物后让原 worker 继续参与调度。修复为：

```python
def reconcile_interrupted_task(worker, task, store):
    stop_and_join_owned_worker(worker)
    worker.state = WorkerState.RETIRED

    committed = store.lookup_committed_task(task.task_id)
    if committed is not None:
        store.validate_committed_task(task, committed)
        record_completion_once(task.task_id, committed)
        return "COMMITTED"

    return "UNCOMMITTED"
```

- worker 被回收后才确认最终磁盘状态，避免检查期间仍在写入。
- 已提交任务只计数一次；晚到的相同 ACK 经过身份核对后忽略，矛盾 ACK 报错。
- 已退出或超时的 worker 不再接新任务。
- 只终止本控制器创建的进程；`join → terminate → kill` 均使用有界等待。
- 截止时间到达记 `INCOMPLETE`；单元耗尽 900 秒而阶段仍开放，记录 `UNIT_TIMEOUT` 并交接。
- 未知进程故障不自动重试。已确认的外部中断最多恢复一次，额度按训练 run／评测 split 持久化，控制器重启不能重置。
- NaN、非法动作、身份冲突、损坏的已提交文件不重试。

### 2.3 所有修改保持策略轨迹中立

调度、追踪和期限检查不得额外调用 `act()`、RNG 或 `env.step()`；不改变 observation、mask、PPO loss、额外角色熵的归一化或退火函数。

## 3. 修复恢复链和工程验收入口

### 3.1 checkpoint 提交后的附属文件必须可重建

继续以 `latest.json` 为唯一训练提交标记。补齐以下恢复顺序：

```python
def reconcile_run_before_next_update(store):
    pointer = store.validate_committed_pointer()
    if pointer is None:
        return

    payload = store.load_validated_current(pointer)
    store.ensure_required_milestone(payload)
    store.rebuild_missing_receipt(payload, pointer)
    store.rebuild_progress(pointer)
    store.validate_counts_and_identity(payload, pointer)
```

具体要求：

- checkpoint 中保存重建 receipt 所需的任务身份、计数和已知遥测。
- 指针提交后、receipt／里程碑／进度写入前崩溃，恢复时先补齐，再允许下一次更新。
- generation 未被指针引用时不增加训练量。
- 已提交 checkpoint 损坏时停止，禁止退回上一代继续。
- 清理旧 generation 前确认必要里程碑和 receipt 已存在；路径必须位于本轮运行目录。
- 崩溃造成无法精确恢复的保存耗时标为未知，不能填零冒充实测。pilot 预算采用有记录的完整活动区间保守计时；缺乏可信时间证据时停止定预算。

### 3.2 pilot、计划与 READY 的恢复分别校验

修复“存在 `pilot_summary.json` 就直接返回”的路径：

- 已完成 pilot 必须核对六个终点、全部 156 个分片和累计计时。
- pilot summary 已提交但 frozen plan／READY 尚未写完时，按保存的预算结果补齐，禁止重新估时或重新选择预算。
- 已存在计划时逐字段比对，不覆盖。
- 恢复评测时累计先前活动时间及恢复成本，不能以缓存命中的耗时替代完整 pilot 时间。
- `INVALID` 的实验入口拒绝继续，不覆盖原始错误。
- `COMPLETE` 的实验只校验并返回既有结果。
- `INCOMPLETE` 只在身份有效、没有协议错误且原截止时间未到时恢复缺失任务。

### 3.3 工程准备与实验计时分开

`preflight` 改为工程准备入口，不创建正式实验 manifest：

```python
def preflight():
    context = open_engineering_context()
    verify_inputs_and_historical_artifacts(context)
    run_required_regression_suite(context)
    freeze_preparation_identity(context)
    write_preparation_ready(context)
    # 不调用 pilot、正式训练或正式评测。


def run_all():
    preparation = load_and_verify_preparation_ready()

    with exclusive_controller_lock(EXPERIMENT_ROOT):
        context = open_or_create_experiment_manifest(
            preparation=preparation,
            total_seconds=18 * 3600,
        )
        reject_invalid_previous_execution(context)
        resume_existing_phase_or_start_pilot(context)
```

本轮只执行 `preflight` 及测试，不执行 `run_all()`。

交付时生成 `PREPARATION_READY.json`，不生成 `READY_FOR_FORMAL.json`。后者仍必须等待未来完整 pilot、预算证明和任务清单通过。

源码指纹覆盖实际执行依赖、F21 测试、配置、依赖声明及运行时版本；报告不进入指纹。未来启动时重新核验，源码变化则要求重新验收。

### 3.4 修正测试身份与历史时钟依赖

- 真正实现 `INSTRUMENT` runtime，使用独立目录、种子和规格哈希。
- 仪器 target 可设为明确的正整数倍 2,048；退火 target 仍为 1,048,576。
- 禁止通过 `kind="PILOT"` 伪装仪器测试，禁止把仪器产物加入正式任务清单。
- 新测试夹具自行构造配置与身份，不依赖当前实验是否已经创建 manifest。
- 允许修改 `tests/training/test_stage_f20_training.py` 的**临时夹具**：在临时目录创建有效的测试时钟，避免复制已经过期的历史运行时间。F20 执行源码和历史运行文件保持不变。
- 移除 G1 对该历史失败测试的排除条件；全量测试必须实际通过。
- 记录本轮仪器使用的种子与有界训练公式，为未来 v2 种子隔离提供证据。未来正式种子清单本轮不冻结。

## 4. 必须通过的验收

验收重点是经过真实控制器，不能只测 worker 或纯函数。

| 检查 | 必须证明 |
|---|---|
| READY 回归 | worker 延迟 READY 时父进程不派发；收到 READY 后正常派发；重复 READY 被拒绝 |
| 多 worker 调度 | 四个 worker、至少八个测试任务，每个任务恰好完成一次，worker 能连续处理任务 |
| EOF／ACK 丢失 | 提交后退出仍只计一次；提交前退出保留缺失；不向死亡 worker 派发 |
| 硬截止与回收 | 初始化卡住、执行卡住均能有界结束；测试自身有硬超时 |
| 提交故障注入 | 临时文件、generation、指针、里程碑、receipt、进度各写入边界中断后结果正确 |
| 真实 A/B 恢复 | 连续两次完整更新，与一次更新后跨进程恢复再更新，模型、Adam、环境、对手、课程、RNG 和学习计数精确一致 |
| PPO 语义 | A 与原 PPO 等价；B 角色中立、on-policy log-prob、末段熵关闭保持正确 |
| 分片和轨迹 | 四座位完整性、身份、动作序列、收益、终局及 RNG 校验通过 |
| 准备／正式隔离 | preflight 不创建正式 manifest，不启动 pilot；INSTRUMENT 不能进入正式恢复 |
| 恢复状态机 | 缺 READY 可补建、INVALID 拒绝续跑、已有预算不重算、恢复额度不重置 |
| 统计与数量 | DEV 4,368、HOLDOUT 34,944；同模型零差、配对方向、三重复及原证据标签边界正确 |

真实恢复比较必须执行“恢复后的下一次更新”，不能只比较刚加载的模型摘要。耗时、PID 等非确定性遥测单列，不能因它们不同而放宽模型、Adam 或 RNG 的一致性要求。

使用事件／管道同步构造 READY 延迟，避免靠随机 `sleep` 碰运气。故障注入接口只在 `INSTRUMENT` 中启用。

另执行一次小型仪器端到端流程：初始化、短更新、控制器中断恢复、真实四座位分片、完整性汇总。样本量与任务数明确标记为仪器规模，不生成正式学习效果标签。

工程验收执行：

- 全量 pytest，使用本轮独立 `basetemp` 和 cache；不得排除已知失败项。
- Ruff 全范围检查及修改文件格式检查。
- `mypy src` 与三个 F21 脚本类型检查。
- compileall。
- 10 局随机整局与两个跨进程 replay。
- D0、冻结对手及 F19–F21 历史产物哈希前后核对。

遇到无法解释的更新或恢复差异，保存首个不同字段和最小复现，工程状态记 FAIL；不通过放宽相等条件完成验收。

## 5. 时间、归档、Git 与给 Sol 的交接

本轮记录独立的工程计时：开始／结束 UTC 和北京时间、定位、实现、测试、回归、归档各阶段秒数、总墙钟及 worker 累计活动时间。**不启动未来实验的 18 小时时钟。**

实施时重新核对编号，预计归档：

- Prompt 47：本轮实际修复规格。
- Report 50：故障原因、修改、真实验证结果、耗时和 Git 状态。

报告与机器可读交接文件至少包含：

```python
{
    "engineering_status": "PASS",  # 全部验收通过才可填写
    "formal_training_started": False,
    "pilot_started": False,
    "learning_evidence_status": "NOT_ASSESSED",
    "promotion_status": "NOT_AUTHORIZED",
    "remaining_blockers": [],
    "preparation_manifest_hash": "...",
    "next_command":
        "python scripts/train_stage_f21.py --mode all --workers 4",
}
```

`next_command` 仅作为未来 Sol 的交接命令，本轮不执行。交接说明保留原六运行、固定 N、完整评测数量和统计门槛，不重新设计训练干预。

只提交本轮修复、测试、配置和归档；保留原有 33 个未跟踪 Prompt。检查暂存区后正常 commit、push 修复分支，不合并 main、不创建 Tag、不改写历史。

本轮成功标准：**故障已修复，完整调度和恢复路径有实际回归证据，全量工程验收通过，后续训练入口已准备好，但没有启动新的正式实验。**
