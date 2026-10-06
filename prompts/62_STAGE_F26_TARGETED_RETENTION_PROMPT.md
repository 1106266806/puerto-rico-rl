# F26：低学习率终点的针对性保留复核——Sol 6.1 xhigh执行，10月6日13:00前交付

## 1. 目标、固定范围与时间

本轮按已确认的方向，**不新增训练，固定F25三个低学习率终点，使用新种子复核原有能力保留情况**。

F25已经证明：相对原学习率，低学习率在22个保留桌上的平均排名改善为 **+0.147569，95%区间[+0.086963,+0.203125]**。但M2、M13的保留区间及X01的点估计未满足全部门槛。

本轮回答：

> 在独立的新评测种子上，F25三个低学习率终点相对父模型，能否共同通过六个指定桌型的保留门槛？

这不是全面28桌验收，也不检验L相对R的模型池收益非劣性。增加评测seed不增加独立训练重复；结论限定于已有三个冻结终点。

### 固定模型、桌型和数量

模型顺序：

```python
MODEL_ORDER = ("PARENT", "s0L", "s1L", "s2L")
```

全部三个L终点参加，不选择表现最好的一次；使用F25正式131,072样本终点，不换中间里程碑。

桌型顺序：

```python
TABLE_ORDER = (
    "M1_RRR",
    "M2_SSS",
    "M3_D0_3",
    "M4_ABC",
    "M13_EXPERT_TRIPLE",
    "X01",
)
```

前五桌是原固定控制桌，X01是F25中L−PARENT排名点估计低于−0.10的桌型。选择依据必须写入协议，不能称为对所有桌型的无选择验证。

| 集合 | 固定规模 | 分片 | 对局 |
|---|---|---:|---:|
| 仪器重放 | 4模型×2桌×1个既有seed×两种执行方式 | 16 | 64 |
| 新CALIBRATION | 4模型×6桌×4个seed | 96 | 384 |
| 新CONFIRM | 4模型×6桌×64个seed | 1,536 | 6,144 |

资源固定CPU、4 worker、每worker一个Torch线程。不运行训练pilot或任何PPO更新。

### 时间

制定计划时约为北京时间 **2026年10月6日08:47**，剩余约4小时13分钟。F25完整评测实测约3小时41分钟，本轮规模较小，但能否执行仍由新校准决定，不承诺一定完成。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
import math

PROTOCOL = "stage_f26_low_lr_targeted_retention_v1"
SAFE_OFF_AT = datetime(
    2026, 10, 6, 13, 0,
    tzinfo=ZoneInfo("Asia/Shanghai"),
).timestamp()

def initial_clock(started_at: float) -> dict[str, float]:
    if not math.isfinite(started_at):
        raise ValueError("nonfinite start")
    if started_at >= SAFE_OFF_AT - 3600:
        raise ValueError("insufficient execution window")
    return {
        "started_at": started_at,
        "deadline_at": SAFE_OFF_AT,
        "evaluation_finish_at": SAFE_OFF_AT - 3600, # 12:00
        "validation_finish_at": SAFE_OFF_AT - 600, # 12:50
        "watchdog_reap_at": SAFE_OFF_AT - 60,      # 12:59
        "safe_off_at": SAFE_OFF_AT,
    }
```

实施开始、修改代码前创建新manifest。实现、验收、校准、暂停、Git及交付全部计时；恢复沿用原时钟。

- 最迟11:45停止派发正式分片，12:00结束评测。
- 12:50前结束G5计算。
- 12:59启动最后回收，全部进程共享13:00总期限。
- 正常完成立即交付，不等待截止。
- 本次规划不创建运行或启动进程。

## 2. 实现、来源冻结与新种子

### 仓库与实现边界

从当前已核验提交 **`402d052bb63244dda24a7e01f58c769c019a5d15`** 创建或继续开发分支：

```text
codex/stage-f26-targeted-retention
```

新增公共逻辑和统一评测入口：

```text
scripts/stage_f26.py
scripts/evaluate_stage_f26.py
```

配套新增测试及执行说明。运行目录：

```text
runs/strategy_diagnostics/stage_f26_low_lr_targeted_retention/
```

复用既有整局函数、座位排列、严格模型加载器、不可变JSON工具和通用worker生命周期。F26自行定义任务、校验器、阶段前置检查及统计；不修改F20–F25冻结代码、不修改历史模块全局变量。

F25的任务生成器、控制器和统计函数硬编码了旧协议、模型数及24seed，**不能通过换目录或修改全局常量直接当作F26入口**。

### 来源和加载

启动前核验：

- F25的COMPLETE、完整统计、G5、终点清单、报告及交付记录。
- 父r0A、三个L终点、历史冻结对手、配置和复用依赖。
- F25终点实际训练样本131,072、update64、L学习率0.000075。
- F25源清单列出的文件及其对应Git内容；本轮新增文件不构成历史源码变化。

模型路径和SHA从F25的`endpoint_models.json`读取，与Report65及实际文件交叉核验后冻结。父模型仍为原F21 r0A，其SHA：

```text
580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
```

焦点模型必须按对应配置严格加载：

```python
def config_path_for_model(model_id):
    if model_id == "PARENT":
        return ROOT / "configs/ppo_stage_c.json"
    if model_id in ("s0L", "s1L", "s2L"):
        return ROOT / "configs/ppo_stage_f25_L.json"
    raise ValueError("unknown F26 model")
```

加载前检查F25来源恢复身份、有效配置及每个Adam参数组的学习率；不能遇到不匹配时现场修正。

历史A/B/C/D0及P0/P1/P2保持原身份，只有E随焦点模型变化。允许严格加载器构造临时optimizer，但禁止`optimizer.step()`、训练collector和训练保存入口。

### 新种子

```python
SEED_SEARCH_START = 340_000_000
SEED_SPECS = (
    ("CALIBRATION", 4, 1),
    ("CONFIRM", 64, 1),
)
```

复用精确有界等差数列相交检查，每namespace最多扫描10,000候选。递归核验并排除F25及此前全部实际、预留、训练和仪器空间，不能只信数量摘要。

仪器使用 **F25已完成EVALUATION的首个seed**，桌型固定M2_SSS、X01；不使用新CONFIRM种子。

### 分片与提交

任务顺序固定：

```text
seed_index → TABLE_ORDER → MODEL_ORDER
```

一个任务四个焦点座位，完全相同的对手和排列。任务身份绑定协议、split、模型/config、对手、桌型、seed，以及manifest、源码、输入、种子和任务清单哈希。

```python
def execute_shard(spec, policies, deadline):
    assignments = balanced_assignments(
        TABLE_TEMPLATES[spec["table_id"]],
        spec["seed_index"],
    )
    rows = []
    for focal, labels in enumerate(assignments):
        check_deadline(deadline)
        result = play_f21_game(
            seed=spec["seed"],
            focal=focal,
            labels=labels,
            policies=policies,
            deadline_at=deadline,
            trace_enabled=True,
        )
        rows.append(build_f26_row(spec, focal, labels, result))

    validate_f26_shard(rows, spec)
    check_deadline(deadline)
    return rows
```

`validate_f26_shard()`实际验证四个不同座位、模板排列、全部身份、真实终局、排名/首位一致、有限数值及action/terminal/RNG摘要。保存完整终局players信息，以正确推导独占第一和共同第一。

分片读回校验后原子提交，提交记录绑定任务清单和实际文件SHA。已提交损坏立即停止；未提交文件隔离留证；ACK丢失先回收worker，再按磁盘提交事实计一次。

## 3. G1、重放、校准与一次性预算

### 工程验收

新增回归至少证明：

- 固定4模型、6桌、96/1,536任务及对应四座位数量。
- L模型按低学习率配置严格加载，父模型及历史对手配置不变。
- 错协议、错模型、错桌型、错排列、重复/缺座位、损坏提交均拒绝。
- 同进程重复预检及独立进程重入，冻结文件字节和mtime不变。
- 状态/暂停入口不创建实验；独立模式不能绕过G1、预算或终止状态。
- READY、连续派发、ACK丢失、主动暂停、停止派发后排空及watchdog遗留进程回收经过真实控制器路径。
- 新统计形状、配对方向、同模型零差、非法抽样及门槛边界。
- 训练入口被禁止，历史产物与模型前后哈希相同。

G1和G5各运行完整pytest、全范围Ruff、新文件格式检查、`mypy src`及F26入口、compileall、10局随机整局和2seed跨进程replay。独立缓存前缀为`f26_g1`、`f26_g5`。

继续显式加载已归档的`tests.training.f25_legacy_compat`，保留其原有历史测试适用范围；不能扩大它来隐藏新失败。记录实际测试总数，不固定要求恰好498项。

G1通过后冻结源码、测试、执行说明及运行时版本，本地commit并核验所有执行文件已跟踪、与提交一致。GitHub单次推送限30秒，失败最多重试一次；`PUSH_PENDING`不阻止计算。

### 固定重放

4模型×M2_SSS/X01×既有seed，共8种分片：

1. 同进程执行一次。
2. 跨进程执行一次。
3. 两种执行方式互相比，并与F25原分片共有的语义字段比较。

比较动作、终局、RNG、排名、收益和公开诊断，仅排除耗时及新执行来源元数据。新增终局players字段做内部一致性验证，不强求旧分片包含该字段。

共16次分片／64局，单列INSTRUMENT身份。任何语义差异保存首个不同字段并停止。

### 96分片校准与预算

校准覆盖全部4模型×6桌×4seed。只读数量、完整性和耗时，不按效果修改方案。

正式评测估计取三者最大值：

1. 完整校准活动墙钟×`1536/96`。
2. 每模型×桌型四个完整分片耗时的最大值×64，24个单元求和除以4，加实测启动收尾。
3. F25同机器正式评测墙钟按任务数投影：`13236.341174×1536/4704`，约4,322秒。

第三项只是历史参考，不能代替新桌型校准。

```python
def freeze_budget(manifest, now, estimates):
    if (
        len(estimates) != 3
        or not all(math.isfinite(x) and x > 0 for x in estimates)
        or not math.isfinite(now)
        or now < manifest["started_at"]
    ):
        raise ValueError("invalid timing evidence")

    estimate = max(estimates)
    finish = manifest["evaluation_finish_at"]
    return {
        "expected_shards": 1536,
        "estimated_seconds": estimate,
        "safety_factor": 1.25,
        "drain_seconds": 900,
        "evaluation_finish_at": finish,
        "feasible": now + 1.25 * estimate + 900 <= finish,
    }
```

计时包含任务准备、四局、验证和提交；receipt与活动区间必须完整。缺可信计时保留`null`并停止预算冻结。

预算只冻结一次。未通过记`BUDGET_INSUFFICIENT`，不减模型、桌型或seed。可以提前依据历史参考发现显然不可行而停止，但不能据此宣称预算通过。

全部1,536分片完整前不读取正式效果。

## 4. 新种子统计与固定判断

固定数组：

```python
EXPECTED_SHAPE = (4, 6, 64, 4)

def paired_gains(ranks, first):
    validate_complete_arrays(ranks, first, EXPECTED_SHAPE)
    rank_gain = np.stack([
        (ranks[0].astype(float) - ranks[i].astype(float)).mean(-1)
        for i in (1, 2, 3)
    ])
    first_gain = np.stack([
        (first[i].astype(float) - first[0].astype(float)).mean(-1)
        for i in (1, 2, 3)
    ])
    assert rank_gain.shape == first_gain.shape == (3, 6, 64)
    return rank_gain, first_gain
```

正数表示L更好。四座位先配对平均；三个L分别与同一父模型配对，父模型不因此成为三个独立训练重复。

```python
def bootstrap_schedule():
    rng = np.random.default_rng(26026)
    return (
        rng.integers(0, 3, size=(10_000, 3)),
        rng.integers(0, 64, size=(10_000, 64)),
    )

def crossed_ci(gain, group, rep_draws, seed_draws):
    validate_ci_inputs(gain, group, rep_draws, seed_draws)
    by_rep_seed = gain[:, group, :].mean(axis=1)
    samples = np.array([
        by_rep_seed[reps][:, seeds].mean()
        for reps, seeds in zip(rep_draws, seed_draws, strict=True)
    ])
    low, high = np.quantile(samples, (0.025, 0.975))
    return float(by_rep_seed.mean()), (float(low), float(high))
```

输入校验固定为`(3,6,64)`、有限值；组索引非空、唯一且合法；draws形状分别`(10000,3)`和`(10000,64)`，整数且范围正确。所有指标共享抽样安排。

### 主要判断：六桌全部通过保留门槛

每桌都要求：

- L−PARENT排名改善95%区间下界≥−0.10。
- 第一组比例差95%区间下界≥−0.03。

```python
def evidence_label(status, tables):
    if status != "COMPLETE":
        return "NOT_ASSESSED"

    validate_exact_six_tables_and_finite_stats(tables)
    passed = all(
        row["rank"][1][0] >= -0.10
        and row["first_place"][1][0] >= -0.03
        for row in tables.values()
    )
    return (
        "TARGETED_RETENTION_SUPPORTED"
        if passed
        else "TARGETED_RETENTION_NOT_ESTABLISHED"
    )
```

`COMPLETE`必须同时包含重放、完整性和G5通过。

报告区分：

- 区间跨过非劣界限：证据不足。
- 区间上界低于0：支持方向性退化。
- 区间上界低于−0.10或−0.03：支持超过预设容忍幅度的退化。

未通过不自动解释为明确变弱。六个边际95%区间不写成同时95%置信带，也不从个别通过项推导全面保留。

同时报告六桌宏平均、逐重复结果，以及每模型每桌的平均排名、第一组/独占/共同第一比例、平均终局分差、seed和局数。这些描述不增加临时验收门槛。

**只用F26新CONFIRM结果作本轮判断。** F25结果并列作为背景，不合并数组、不累计补到旧实验、不改F25标签。即使本轮通过，也不宣称28桌全部保留、L对R池收益非劣或可以晋级。

## 5. 入口、停止保障与交付

统一入口：

```powershell
python scripts/evaluate_stage_f26.py --mode preflight --workers 4
python scripts/evaluate_stage_f26.py --mode all --workers 4
```

支持：

```text
preflight / replay / calibrate / evaluate
pause / status / summarize / all
```

执行模式共用锁和阶段守卫；只读`status`和暂停请求除外。`all`在有效G1及本地源码提交后自动执行重放、校准、预算和正式评测。

主动暂停：

```powershell
python scripts/evaluate_stage_f26.py --mode pause
```

用户明确恢复后才允许：

```powershell
python scripts/evaluate_stage_f26.py --mode all --workers 4 --resume-paused
```

固定安全要求：

- worker初始化最多300秒，四座位分片最多900秒。
- 单次读取当前时间，request和父进程lease使用相同deadline。
- 阶段截止前900秒停止派发，排空必须覆盖“停止派发且无在途任务”。
- watchdog在长验收前启动，隐藏运行，登记PID、创建时间及所属控制器。
- 控制器意外退出仍回收登记子进程；仅操作身份匹配的本轮进程。
- 未知退出、损坏提交、身份或轨迹冲突保全证据并停止，不自动重启。
- 暂停不续时；完整校准只核验不重跑，预算不重算。
- 不修改系统睡眠设置、不自动关机。
- 只有控制器、worker和验证进程全部退出且锁释放，才显示“已安全停止，可以合盖”。

实施时重新核对编号，预计：

```text
Prompt62：STAGE_F26_TARGETED_RETENTION_PROMPT
Report66：STAGE_F26_TARGETED_RETENTION_REPORT
```

Prompt完整保存本规格。Report记录新实验真实时钟、各阶段及worker时间、96/1,536实际数量、预算、六桌及逐重复统计、全部门槛、G1/G5、身份哈希、异常/缺失、本地commit、远程状态和安全退出证据。未知耗时留`null`。

源码冻结和最终报告分别本地提交；只暂存本轮文件，保留33个历史未跟踪文件。GitHub失败记录`PUSH_PENDING`，不阻止已授权计算。D0不晋级，不改main、不建Tag、不自动启动下一轮。

允许每30分钟静默续查，仅在阶段变化、失败、完成或需操作时通知；交付后暂停。续查不承担安全停机职责。

**完成标准：北京时间2026年10月6日13:00前，完成固定六桌、6,144局新种子复核和完整交付，或按实际状态安全停止；不得为赶时间降低验收、缩减任务或延长截止。**
