# F23.1：冻结清单与恢复链工程修复——Astra medium 验收后停止

## 1. 目标、已确认原因与执行边界

本轮只检测、修复和验收，由 Astra medium 执行。完成后停止，后续由用户切换 Sol xhigh，再启动新的 F23 评测。

已核实本次失败原因：

```text
首次预检：
TABLES 是 Python tuple
→ 写入 JSON 数组

再次预检：
JSON 数组读回为 list
→ 与原 tuple 直接比较
→ 被误判为冻结输入发生变化
→ INVALID
```

旧 F23 完成了工程测试和清单冻结，但固定重放、校准、正式确认均未开始。全量测试曾通过 429 项，缺少的是**真实入口重复执行与控制器重入测试**。此次失败不提供模型强弱证据。

本轮必须遵守：

- 不启动 CALIBRATION、CONFIRM 或完整固定重放任务。
- 不训练、不调用优化器更新、不保存训练 checkpoint。
- 允许独立 `INSTRUMENT` 身份下的小规模真实整局回归。
- 不修改模型、桌型、统计门槛、游戏规则或 F20–F22 执行代码。
- 旧 F23 的 `INVALID`、manifest、源码清单、种子、任务和报告原样保留。
- 不启动自动续查，不自动进入后续实验。
- 工程准备单独计时；本轮不创建未来正式实验 manifest。

后续仍是 **F23 稳健性评测**，不是新增 PPO 训练。保留 16 桌、192 校准分片、6,144 确认分片和原统计规则。

---

## 2. G0：保存故障证据，建立独立工程身份

从当前已同步提交 `c5e5d21` 创建或继续：

```text
codex/stage-f23-manifest-recovery-repair
```

修改范围限定为现有 F23 入口、对应测试和执行说明：

```text
scripts/evaluate_stage_f23.py
tests/training/test_stage_f23_evaluation.py
docs/stage-f23-ecology-robustness.md
```

新增本轮 Prompt、Report；不复制另一套评测调度器。

固定身份：

```python
PROTOCOL = "stage_f23_ecology_robustness_v2"

ENGINEERING_ROOT = (
    ROOT / "runs/engineering_validation/stage_f23_v2"
)
RUN_ROOT = (
    ROOT / "runs/strategy_diagnostics/stage_f23_ecology_robustness_v2"
)
LEGACY_ROOT = (
    ROOT / "runs/strategy_diagnostics/stage_f23_ecology_robustness"
)
```

实施顺序：

1. 阅读 AGENTS，检查 Git、远程、控制器和锁。
2. 保留原有 33 个未跟踪 Prompt；不批量暂存。
3. 读取 Report 55、旧 `needs_astra.json` 和最终状态。
4. 保存旧 F23 清单、故障证据、模型与历史来源文件的路径和 SHA-256。
5. 在工程目录记录开始时间、检查点、测试证据与仪器种子。
6. 用最小夹具复现旧比较错误，不写旧运行目录。

旧 F23 源码通过原提交和 Git 文件内容核验；本轮有意修改的 F23 文件不能再要求与旧源码哈希相等。F20–F22 等未授权修改的依赖仍须与历史身份一致。

**停止条件：**已有控制器仍占用、模型或历史数据哈希不符、无法确认原错误来源。不得通过清理旧目录或改写清单绕过。

---

## 3. G1：修复冻结 JSON 的规范表示与不可变写入

### 3.1 统一规范表示

写入与比较必须使用同一套严格 JSON 规范化函数：

```python
import json
import math
from typing import Any


def normalize_json(value: Any) -> Any:
    if value is None or type(value) in (bool, int, str):
        return value

    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("nonfinite JSON number")
        return value

    if isinstance(value, (list, tuple)):
        return [normalize_json(item) for item in value]

    if isinstance(value, dict):
        if not all(type(key) is str for key in value):
            raise TypeError("JSON object keys must be strings")
        return {
            key: normalize_json(value[key])
            for key in sorted(value)
        }

    raise TypeError(f"unsupported JSON type: {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        normalize_json(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
```

固定语义：

- tuple 与 list 按相同 JSON 数组比较。
- 字典键顺序不影响比较。
- 数组顺序必须保留；桌型或对手顺序变化仍然报错。
- `True` 与 `1`、`1` 与 `1.0` 不自动视为相同。
- 不接受 NaN、Inf、非字符串键、集合或隐式对象转换。
- 禁止 `default=str`，禁止为了通过比较而排序桌型数组或删除身份字段。

### 3.2 修复 `write_once()`

```python
def write_once(path, value):
    expected = canonical_json_bytes(value)

    if path.exists():
        actual_value = read_json(path)
        actual = canonical_json_bytes(actual_value)

        if actual != expected:
            difference = first_json_difference(
                normalize_json(actual_value),
                normalize_json(value),
            )
            raise ProtocolViolation(
                f"frozen artifact differs: {path}; {difference}"
            )

        return  # 相同内容不重写文件

    atomic_write_and_verify_json(path, expected)
```

辅助函数契约：

- `first_json_difference()` 输出第一个不同字段路径，以及类型或简短值差异。
- 新文件经临时文件、flush/fsync、读回校验后原子提交。
- 已存在且相同的文件不得重写，SHA-256 和修改时间保持不变。
- 已存在但损坏或不同的文件必须报错，不能覆盖修复。
- 文件 SHA-256 继续按实际字节计算；不能把“语义比较哈希”冒充历史文件哈希。

检查所有 F23 冻结产物的“生成→落盘→读取→比对”路径，包括输入、源码、种子、任务、预算及准备凭证。仅修复表示不一致，不弱化字段校验。

---

## 4. G2：工程准备与正式运行分离，补齐入口和恢复校验

### 4.1 工程 `preflight` 不启动实验时钟

修复当前独立 `preflight` 依赖正式 manifest 的问题：

```python
def preflight():
    context = open_engineering_context(ENGINEERING_ROOT)
    verify_protected_inputs(context)
    run_required_engineering_checks(context)
    freeze_preparation_identity(context)
    write_preparation_ready(context)
```

工程通过后只生成：

```text
PREPARATION_READY.json
engineering_manifest.json
validation.json
instrument_evidence.json
handoff.json
```

不得生成正式 `seed_manifest.json`、`task_manifest.json`、预算或正式 READY。未来种子分配器可用纯函数测试，但本轮不冻结正式种子。

准备身份覆盖：

- F23 执行代码、测试、执行说明；
- 实际复用的依赖、配置和运行时版本；
- 模型及历史输入身份；
- 验收命令、退出状态和证据哈希。

报告不进入执行源码指纹。源码变化后，旧准备凭证必须失效。

### 4.2 正式入口先校验准备凭证，再创建新 manifest

```python
def all_modes():
    preparation = load_and_verify_preparation_ready()

    with exclusive_controller_lock(RUN_ROOT):
        context = open_or_create_experiment_manifest(
            preparation=preparation,
            protocol=PROTOCOL,
        )
        validate_execution_state(context)
        return run_or_resume_existing_pipeline(context)
```

本轮**不执行上述正式入口**。只通过独立仪器上下文测试其共同前置逻辑和调度路径。

未来 v2 首次正式启动时才开始新的 12 小时时钟；恢复始终沿用该时钟。旧 v1 的时间和状态不改变。

### 4.3 所有执行模式使用统一前置校验

除只读 `status` 和提交暂停请求外，`replay/calibrate/evaluate/summarize/all` 都必须检查：

- 协议、运行类型、模型与准备凭证；
- 输入、源码、种子和任务身份；
- 原始起止时间、阶段前置条件；
- 终止状态和暂停请求消费状态。

固定处理：

| 状态 | 行为 |
|---|---|
| INVALID／NEEDS_HANDOFF／BUDGET_INSUFFICIENT | 拒绝继续，不覆盖原错误 |
| INCOMPLETE | 按现有 F23 停止协议交接，不自行重试 |
| PAUSED | 用户主动恢复且身份、期限有效时，只补缺失 |
| COMPLETE | 校验已完成产物后返回，不重新执行 |
| 无状态 | 仅在准备凭证有效后启动 |

单独执行 `evaluate` 或 `summarize` 不能绕过上述限制。

### 4.4 已完成阶段不能仅凭 PASS 文件跳过

恢复校验须验证 PASS 所引用的证据：

- 重放：案例清单、源码身份、结果与摘要完整。
- 校准：全部分片、timing receipt 和累计活动区间完整。
- 预算：绑定原 manifest、源码、输入、种子和任务身份，读取原冻结结果，不重新估时。
- 验证：缓存 PASS 必须绑定验收时的代码身份与完整命令清单。
- 最终交付：重新核验模型和受保护历史输入。

缺少可信耗时保留未知并停止预算冻结，不能填零；存在损坏的已提交分片不能当普通缺失重新执行。

当前重放中的跨进程等待也必须有父进程期限和有界回收。只调整 F23 局部封装，不改通用历史调度器，不增加策略调用、RNG 或 `step()`。

### 4.5 保留 v1 种子来源事实

未来分配器必须将旧 F23 两个命名空间作为**已预留、未执行**记录并排除：

```text
CALIBRATION：280000000..280000005
CONFIRM：280000216..280000407
```

读取旧种子清单和停止证据核验这些范围，不能仅硬编码数字。实际仪器回归继续使用既有 F22 种子，记录重复使用来源。本轮不使用新的 CONFIRM 种子。

---

## 5. G3：验收必须经过真实重入与调度路径

### 5.1 必需回归

| 类别 | 必须证明 |
|---|---|
| 根因复现 | 旧逻辑稳定复现 tuple/list 错误；新逻辑通过 |
| 不可变写入 | 连续写入等价内容不改变文件哈希和修改时间 |
| 真变化拒绝 | 桌型顺序、对手、模型哈希、种子或时间变化均失败 |
| 严格序列化 | 非有限值、非字符串键、非法对象拒绝 |
| 预检重入 | 首次、同进程第二次、独立进程再次预检均通过 |
| 控制器重入 | 经真实入口前置链验证，不能只单测 `write_once()` |
| 工程隔离 | preflight 不创建正式 manifest，不派发校准或确认 |
| 模式守卫 | 独立模式不能绕过 INVALID、阶段顺序或源码变化 |
| 恢复缓存 | 伪造 PASS、缺案例、缺 receipt、身份变化均拒绝 |
| 暂停恢复 | 停止派发、完成在途、回收 worker、释放锁；旧请求只消费一次 |
| 截止 | 初始化和分片有界；超时不提交半分片、不标 PASS |
| 历史保护 | 模型、旧数据与未授权修改的源码前后哈希一致 |

READY 延迟等并发案例采用事件或管道同步，不靠随机 sleep 碰运气。

### 5.2 固定小型仪器流程

真正使用：

```python
run_kind = "INSTRUMENT"
```

仪器身份、目录、任务清单与正式 CALIBRATION／CONFIRM 分开，不能仅换目录却继续冒用正式 split。

固定真实任务：

- 使用 F22 首个已用 CALIBRATION seed。
- 桌型固定 `X01、D00、D03、H03`。
- 焦点固定 D0、r0A，共 8 个四座位分片。
- 四个 worker 通过真实控制器执行，覆盖连续任务。
- 在第一波任务派发后通过事件同步提交暂停请求；完成在途任务、释放锁，再显式恢复剩余任务。
- 同一批 8 分片另作同进程参考执行，逐字段比较动作、终局、RNG、排名、收益与公开诊断。
- 耗时、PID、执行来源字段单列，不作为确定性相等条件。

这套真实仪器合计 64 局，包含 P0/P1/P2 多模型桌验证，不计入后续正式数量。

另外采用轻量假 worker 做 READY 延迟、提交前退出、提交后 ACK 丢失、重复 ACK、初始化卡住和执行卡住测试。真实提交只计一次，损坏提交仍须失败。

不得用始终返回 PASS 的准备函数或伪造模型哈希代替真实入口回归。故障注入仅对 `INSTRUMENT` 开放。

### 5.3 全量工程验收

执行一次完整验收；之后如代码再改，重跑受影响检查，最终凭证必须对应最终代码：

```powershell
python -m pytest -q --basetemp runs/f23_1_pytest_tmp -o cache_dir=runs/f23_1_pytest_cache
python -m ruff check src tests scripts validation
python -m ruff format --check scripts/evaluate_stage_f23.py tests/training/test_stage_f23_evaluation.py
python -m mypy src --cache-dir runs/f23_1_mypy_cache
python -m mypy scripts/evaluate_stage_f23.py --follow-imports=silent --cache-dir runs/f23_1_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
python scripts/validate_cross_process_replay.py --games 2 --seed 0
```

不排除已知失败项，不重跑千局规则验收，不同时争用同一 pytest 临时目录。

若出现无法解释的轨迹、模型或 RNG 差异，保存首个不同字段和最小复现，工程状态 FAIL；不得放宽比较条件通过验收。

---

## 6. G4：归档、Git 与停止交接

### 时间和状态

记录本轮独立工程时间：

```text
来源核验、故障复现、实现、定向测试、
真实仪器、全量验收、归档和远程备份
```

各阶段记录 UTC、北京时间和实际秒数。worker 活动时间与总墙钟分开；未记录的阶段耗时保留 null。

所有验收通过后交接文件至少包含：

```python
{
    "engineering_status": "PASS",
    "protocol": "stage_f23_ecology_robustness_v2",
    "training_started": False,
    "formal_calibration_started": False,
    "formal_confirmation_started": False,
    "experiment_manifest_created": False,
    "learning_evidence_status": "NOT_ASSESSED",
    "promotion_status": "NOT_AUTHORIZED",
    "remaining_blockers": [],
    "preparation_manifest_hash": "...",
    "next_command":
        "python scripts/evaluate_stage_f23.py --mode all --workers 4",
    "next_command_executed": False,
}
```

`next_command` 仅是未来 Sol xhigh 的交接命令。本轮不运行，不创建后台控制器，不启用 heartbeat。

### Prompt 与 Report

继续按既有口径保存；实施时重新核对最大编号，预计：

```text
prompts/53_STAGE_F23_MANIFEST_RECOVERY_REPAIR_PROMPT.md
reports/56_STAGE_F23_MANIFEST_RECOVERY_REPAIR_REPORT.md
```

- Prompt 完整保存本轮实际执行规格，不用事后摘要替代。
- Report 列根因、修改、回归证据、实际命令、时间、历史哈希、剩余问题与交接状态。
- 旧 Prompt 52、Report 55 不覆盖。
- 即使工程未通过，也写真实失败报告，不生成 PASS 准备凭证。

### Git

仅暂存本轮修复、测试、执行说明和归档。检查暂存区后 commit，正常 push 修复分支；网络失败重试一次，仍失败记录 `PUSH_PENDING`。保留原有 33 个未跟踪文件，不合并 main、不创建 Tag、不改写历史。

**完成标准：同一份输入能够安全重复预检和跨进程重入，真实控制器暂停恢复与完整性检查通过，全量工程验收和归档备份完成；随后停下，等待用户切换 Sol xhigh 并明确启动后续评测。**
