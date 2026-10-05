# F25：降低学习率能否缓解模型池续训的能力退化——Sol 6.1 xhigh 夜间执行规格

## 1. 研究目标、固定规模与时间

由 **GPT-6.1 Sol xhigh** 实施并执行。按照你确认的方向，**保持20%冻结模型池不变，比较原学习率与四分之一学习率**。

F24 已完成，池课程在六个主要模型桌上带来明显改善，但原有能力保留不足。本轮只检验：

> 降低更新幅度，能否保留模型池课程收益，同时减少其他桌型上的退化？

本轮仍从**原 F21 r0A**初始化，不从表现较好的 F24 终点继续，不挑选训练重复。这样学习率是两臂间唯一计划内差异。

### 两臂与固定数量

| 项目 | 设置 |
|---|---|
| R 臂 | 学习率 `0.0003`，20%冻结模型池 |
| L 臂 | 学习率 `0.000075`，同一20%冻结模型池 |
| 重复 | 三次配对：s0R/s0L、s1R/s1L、s2R/s2L |
| 每运行正式训练 | 131,072样本、64次update |
| 六运行合计 | 786,432样本、384次update |
| pilot | 六运行各16,384样本，共48次update |
| 校准 | PARENT、pilot s0R、pilot s0L ×28桌×6seed |
| 校准数量 | 504分片／2,016局 |
| 正式评测 | 七模型×28桌×24seed×四座位 |
| 正式评测数量 | 4,704分片／18,816局 |
| 资源 | CPU、最多4 worker、每worker 1 Torch线程 |

**固定使用131,072档，不再选择262,144档。** 本轮重点是与F24相同训练量下的学习率影响；不得根据结果追加训练或换档。

两臂都使用标准PPO，额外角色熵为零；其余网络、Adam参数、GAE、基础熵、reward、动作和观察接口保持不变。D0继续作为冠军。

### 截止时间

你在 **10月6日13:00出门**，默认留出30分钟缓冲，**12:30前结束所有本轮计算并完成本地交付**。不叠加旧9小时上限。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
import math

PROTOCOL = "stage_f25_pool_learning_rate_retention_v1"

SAFE_OFF_AT = datetime(
    2026, 10, 6, 12, 30,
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
        "evaluation_finish_at": SAFE_OFF_AT - 3600,  # 11:30
        "validation_finish_at": SAFE_OFF_AT - 300,   # 12:25
        "watchdog_reap_at": SAFE_OFF_AT - 60,         # 12:29
        "safe_off_at": SAFE_OFF_AT,
    }
```

开始实施、修改代码前创建F25 manifest；已有manifest则核验并沿用。实现、测试、Git、暂停、训练和交付全部计时。本计划阶段不创建运行。

---

## 2. 工程实现与关键初始化代码

### 基线与修改边界

从当前已核验提交：

```text
54372ce21a93b1b6ec55b75859308a3648dcc8b3
```

创建或继续：

```text
codex/stage-f25-pool-lr-retention
```

新增F25的公共逻辑、训练入口和评测入口：

```text
scripts/stage_f25.py
scripts/train_stage_f25.py
scripts/evaluate_stage_f25.py
```

配套新增测试、两臂配置和执行说明。运行目录：

```text
runs/ppo_baseline/stage_f25_pool_learning_rate_retention/
```

不修改已冻结的F20–F24执行源码、历史产物或规则引擎。保留33个历史未跟踪文件。

复用F24已验收的池课程、事务存储底层、整局评测和通用worker生命周期；F25自己定义实验身份、阶段编排、配置映射和统计标签，不复制PPO实现。

### 父模型与课程

父checkpoint保持：

```text
runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt
```

SHA-256：

```text
580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
```

核验实际累计样本 **2,348,576**、历史update **1,153**。历史计数从checkpoint读取，不用除法推算。

两臂全部使用F24的B课程：

```python
RUN_IDS = ("s0R", "s0L", "s1R", "s1L", "s2R", "s2L")
WAVES = (
    ("s0R", "s0L", "s1R", "s1L"),
    ("s2R", "s2L"),
)
ARM_LR = {"R": 3e-4, "L": 7.5e-5}

TARGET_SAMPLES = 131_072
PILOT_SAMPLES = 16_384
SAMPLES_PER_UPDATE = 2048
SEGMENT_SAMPLES = 65_536
```

课程为原五组目标比例乘0.8，加20% FROZEN_POOL。P0/P1/P2始终指原r0A/r1A/r2A。四个池组合、轮转和sample-weighted调度保持F24原实现。

两臂终点均检查池样本占15%～25%，非池样本归一化后满足原五组floors。不通过则停止，不追加采样修补。

**不能复用“运行名以B结尾才启用池课程”的分支。R、L两臂必须显式使用相同池collector。**

### 正确修改学习率，保留Adam状态

仓库严格加载器要求配置完全匹配；`optimizer.load_state_dict()`还会恢复父学习率。因此不能直接拿低学习率配置加载父checkpoint，也不能先设学习率再加载Adam。

固定流程：

```python
from dataclasses import replace

def initialize_core(parent_path, parent_config, arm):
    if arm not in ARM_LR:
        raise ValueError("unknown arm")
    if parent_config.learning_rate != 3e-4:
        raise ValueError("unexpected parent learning rate")

    model, optimizer = build_core(parent_config)

    # 使用父配置严格加载模型、Adam及历史计数。
    payload = load_checkpoint(
        parent_path, model, optimizer, parent_config
    )
    verify_parent_identity_and_counters(payload)

    # 此时记录两臂完全相同的父模型与完整Adam身份。
    before = snapshot_core(model, optimizer)

    effective_config = replace(
        parent_config,
        learning_rate=ARM_LR[arm],
    )
    for group in optimizer.param_groups:
        group["lr"] = ARM_LR[arm]

    # 模型、Adam moments、step和其他参数均不得改变。
    verify_only_learning_rate_changed(
        before, model, optimizer, expected_lr=ARM_LR[arm]
    )
    return model, optimizer, effective_config, payload
```

以上辅助函数必须实际比较张量与配置，不得只检查对象存在。

固定要求：

- 不重置Adam的`step/exp_avg/exp_avg_sq`。
- 不缩放Adam moments，不增加scheduler或学习率退火。
- 不修改基础配置的`total_env_steps`。
- 配对初始化记录分为“共同父状态”和“各臂学习率变更”；不能要求变更后的完整Adam摘要仍然相同。
- 恢复时按对应臂配置严格加载，并检查保存的每个param group学习率。
- **恢复发现错误学习率必须拒绝，不能现场改回正确值后继续。**

更新保持：

```python
metrics = updater.update(
    buffer,
    role_flags,
    0.0,  # 两臂无额外角色熵。
    deadline_at=lease.deadline_at,
)
```

### 评测配置与恢复身份

F25评测必须按模型选择严格加载配置：

```python
def config_for_model(model_id, parent_config):
    if model_id == "PARENT":
        return parent_config
    if model_id not in RUN_IDS:
        raise ValueError("unknown evaluation model")
    return replace(
        parent_config,
        learning_rate=ARM_LR[model_id[-1]],
    )
```

历史冻结对手仍使用各自原配置；只替换焦点E。不能对所有模型统一传入父配置，否则低学习率checkpoint会被严格加载器拒绝。

F25恢复身份在原完整字段之外明确绑定：

```python
{
    "protocol": PROTOCOL,
    "run_kind": "INSTRUMENT | PILOT | FORMAL",
    "arm": "R | L",
    "learning_rate": ...,
    "effective_config_hash": ...,
    "optimizer_transition": "inherit_all_change_lr_only",
}
```

其他字段继续绑定父哈希、计数、课程、种子、目标、源码、输入、计划及manifest起止时间。预期身份必须从实际冻结文件计算，不能从待验证checkpoint复制。

为避免重写事务存储，允许F25局部适配器复用F24存储布局：

- `stage_f24_state`仅作为兼容的存储字段名；内部实验身份必须为F25。
- collector的原协议标记作为冻结组件序列化版本记录，不代表实验身份。
- 外层F25身份、学习率及配置校验必须在加载模型和恢复collector前完成。
- 不修改历史模块全局变量，不把旧F24 checkpoint当成F25恢复checkpoint。
- `latest.json`仍为唯一提交事实，保留当前、上一代和65,536／131,072里程碑；损坏提交不回退。

---

## 3. 来源、种子、验收、pilot与预算

### 来源与新种子

核验F24完整结果、G5、终点清单、父模型、冻结对手、课程、配置和依赖哈希。F24结果只用于提出假设及耗时参考，不并入本轮正式数组。

种子从新起点扫描：

```python
SEED_SEARCH_START = 320_000_000
SEED_STRIDE = 1_000_003

SEED_SPECS = (
    [(f"TRAIN_s{i}", 131_076, SEED_STRIDE) for i in range(3)]
    + [(f"PILOT_s{i}", 16_388, SEED_STRIDE) for i in range(3)]
    + [("CALIBRATION", 6, 1), ("EVALUATION", 24, 1)]
)
```

每namespace最多扫描10,000候选，精确有界等差数列相交检查。递归核验并排除F24 v1/v2/v3及此前实际、预留和仪器范围。

同一重复R/L共享训练namespace；pilot与正式训练分离。课程与策略分歧后轨迹可以不同，不要求强制同步动作。

仪器继续重复使用既有训练范围`960000041`、8196个episode、原stride；记录来源与实际游标。正式新seed不进入测试。episode上界与零learner贡献检查继续有效。

### G1必须新增的回归

在继承原事务、控制器、暂停和截止测试基础上，证明：

1. 同一仪器seed下，两臂首次update前模型、Adam moments、环境、课程和RNG相同，只有学习率不同。
2. R臂与原F24 B路径在同配置下，两次完整update精确一致。
3. R/L分别完成“连续两次2048样本更新”与“一次更新＋跨进程恢复＋下一次更新”比较；模型、Adam、collector、对手、RNG和计数完全一致。
4. 错误学习率、配置哈希、旧协议或错误臂在权重加载前被拒绝。
5. 低学习率checkpoint能通过对应配置严格加载作E；历史对手身份不变。
6. 新初始化记录允许计划内学习率差异，仍拒绝其他Adam差异；并发不可变写入及跨进程重入通过。
7. 公平屏障历史证据、已完成波次计时、校准receipt和预算恢复只核验，不重写或重算。
8. 主动暂停在验证命令边界进入PAUSED；不能把正常暂停误记NEEDS_HANDOFF。
9. 控制器提前退出、遗留worker、PID重用和watchdog共享截止回收继续通过。

真实整局仪器使用已用F23种子，D00/D03/H02/H03 ×PARENT及本轮低学习率仪器checkpoint，各做同进程和跨进程四座位执行，共64局。对同一模型比较动作、终局、RNG、收益及公开诊断；仪器结果不计正式数量。

G1和G5各执行全量pytest、全范围Ruff、F25格式检查、`mypy src`及三个F25入口、compileall、10局随机整局、2seed跨进程replay。使用`f25_g1`和`f25_g5`独立缓存，不排除失败项，不要求沿用旧测试总数。

### 本地备份准入

G1通过后冻结源码、测试、配置、说明及依赖，逐项暂存并创建开发提交。检查提交可读取、执行文件已跟踪且与提交一致，保存绑定源码哈希的`local_backup.json`。

本地备份通过后自动执行pilot。GitHub推送每次最多30秒、失败最多重试一次；仍失败记录`PUSH_PENDING`，继续已授权计算。冻结后发现语义问题停止，不改代码接着跑。

### 完整pilot和504分片校准

六个父模型克隆各8次update，按四路／两路执行。pilot不进入正式训练。

校准三个模型：PARENT、pilot s0R、pilot s0L；28桌×6seed，共504分片。只读取耗时、数量和完整性，不依据效果改变计划。

正式评测估计取最大值：

1. 完整校准活动墙钟×`4704/504`。
2. 每桌取三个模型、各六分片的最大完整任务耗时，推广七模型×24seed、除以4，加实测启动收尾。
3. F24同规模正式评测墙钟：`14896.900481`秒。

训练周期取完整pilot两波活动墙钟与稳定update外推的较大者。正式训练估计同时保留F24相同样本量的历史耗时下界：

```python
def freeze_budget(manifest, now, pilot_cycle, eval_estimates):
    values = (pilot_cycle, *eval_estimates)
    if len(eval_estimates) != 3 or not all(
        math.isfinite(x) and x > 0 for x in values
    ):
        raise ValueError("missing timing evidence")
    if not math.isfinite(now) or now < manifest["started_at"]:
        raise ValueError("invalid budget clock")

    evaluation = max(eval_estimates)
    training = max(
        pilot_cycle * 131_072 / 16_384,
        4445.598022,
    )
    train_finish = (
        manifest["evaluation_finish_at"]
        - 900
        - 1.25 * evaluation
    )
    return {
        "target_samples": 131_072,
        "estimated_train_seconds": training,
        "estimated_evaluation_seconds": evaluation,
        "train_finish_at": train_finish,
        "evaluation_finish_at": manifest["evaluation_finish_at"],
        "feasible": now + 1.25 * training + 900 <= train_finish,
    }
```

预算不通过记`BUDGET_INSUFFICIENT`。不得减少重复、样本、评测seed或安全系数。缺可信receipt或活动计时不得填零。预算、计划及READY一次冻结。

正式六运行重新从父checkpoint初始化；每65,536样本完成六运行公平屏障。全部终点及课程验收通过后才开始完整正式评测。

---

## 4. 评测、配对统计与固定标签

### 数组与比较

保持F24的28桌及D00→M3唯一别名，顺序不变。模型顺序固定：

```python
EVAL_MODELS = (
    "PARENT",
    "s0R", "s0L",
    "s1R", "s1L",
    "s2R", "s2L",
)
EXPECTED_SHAPE = (7, 28, 24, 4)

POOL_TABLES = ("D01", "D02", "D03", "H01", "H02", "H03")
RETENTION_TABLES = tuple(
    name for name in TABLE_ORDER if name not in POOL_TABLES
)
assert len(RETENTION_TABLES) == 22

COMPARISONS = {
    "L_minus_R": ((1, 3, 5), (2, 4, 6)),
    "L_minus_PARENT": ((0, 0, 0), (2, 4, 6)),
    "R_minus_PARENT": ((0, 0, 0), (1, 3, 5)),
}
```

本轮主要研究指标为：**22个非模型池主要桌上，L相对R的平均排名改善**。这22桌包含不同类型的原能力测试，按桌等权；它们不是全部未训练桌型。

正式任务顺序为`seed_index → 桌型 → EVAL_MODELS`。全部4,704分片完整前只读进度、完整性和耗时。

每分片四座位完整原子提交，检查排列、模型与对手身份、真实终局、有限数值及action/RNG/terminal摘要。P0/P1/P2始终是冻结原模型。

### 关键统计代码

```python
def paired_gains(ranks, first):
    validate_complete_arrays(ranks, first, EXPECTED_SHAPE)
    rank_gain, first_gain = {}, {}

    for name, (baseline, candidate) in COMPARISONS.items():
        rank_gain[name] = np.stack([
            (ranks[b].astype(float) - ranks[c]).mean(axis=-1)
            for b, c in zip(baseline, candidate, strict=True)
        ])
        first_gain[name] = np.stack([
            (first[c].astype(float) - first[b]).mean(axis=-1)
            for b, c in zip(baseline, candidate, strict=True)
        ])
        assert rank_gain[name].shape == (3, 28, 24)

    return rank_gain, first_gain


def bootstrap_schedule():
    rng = np.random.default_rng(25025)
    return (
        rng.integers(0, 3, size=(10_000, 3)),
        rng.integers(0, 24, size=(10_000, 24)),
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

输入强制检查形状、有限值、组索引唯一且合法、抽样整数范围。所有比较和指标共用抽样安排。PARENT三次引用不增加独立训练重复。

### 固定判断

`LOW_LR_RETENTION_FOLLOWUP_CANDIDATE`要求同时满足：

1. **保留能力改善**：L−R在22桌平均排名改善≥0.10，95%区间下界>0。
2. **重复一致性**：该指标至少两个重复>0，全部重复≥−0.10。
3. **保留模型池收益**：L−PARENT在六个POOL桌改善≥0.10，区间下界>0。
4. **池收益不明显损失**：L−R在六个POOL桌排名差区间下界≥−0.10。
5. **绝对保留**：L−PARENT在M1/M2/M3/M4/M13逐桌排名差下界≥−0.10、首位率差下界≥−0.03。
6. **整体保留**：L−PARENT全部28桌排名点估计≥−0.10，宏平均排名差下界≥0。
7. 训练、课程、恢复、评测完整性及G5通过。

```python
def evidence_label(status, lr, lp):
    if status != "COMPLETE":
        return "NOT_ASSESSED"

    validate_exact_summary_groups(lr, lp)
    primary = (
        lr["retention_rank"][0] >= 0.10
        and lr["retention_rank"][1][0] > 0
    )
    consistency = (
        sum(x > 0 for x in lr["replicate_retention"]) >= 2
        and all(x >= -0.10 for x in lr["replicate_retention"])
    )
    pool_retained = (
        lp["pool_rank"][0] >= 0.10
        and lp["pool_rank"][1][0] > 0
        and lr["pool_rank"][1][0] >= -0.10
    )

    if (
        primary
        and consistency
        and pool_retained
        and controls_pass(lp["controls"])
        and all(row["rank"][0] >= -0.10 for row in lp["tables"].values())
        and lp["macro_rank"][1][0] >= 0
    ):
        return "LOW_LR_RETENTION_FOLLOWUP_CANDIDATE"
    if primary:
        return "RETENTION_SIGNAL_WITH_TRADEOFFS"
    return "NO_SUPPORTED_RETENTION_REPAIR"
```

辅助校验必须要求恰好三个重复、五个控制桌、28桌及固定分组，禁止空集合通过。

未达到显著改善不等于证明降低学习率无效。报告区分：效果不足、证据不充分、明确退化、或池收益下降。全部标签是24seed探索性线索，不替代独立确认。

报告三组比较、逐重复、28桌绝对表现与区间，以及原M7–M12、专家集中桌、六个POOL桌。KL、clip fraction、entropy、角色和收益诊断只作解释，不用于现场调参。

---

## 5. 暂停、停机、执行顺序与交付

### 执行顺序与入口

```text
读取AGENTS、Git和历史证据
→ 创建F25 manifest与独立watchdog
→ 实现适配及新增测试
→ preflight完成G1
→ 冻结源码、本地提交核验
→ all执行pilot、校准及预算
→ 正式训练与完整评测
→ G5、统计、归档、安全退出
```

```powershell
python scripts/train_stage_f25.py --mode preflight --workers 4
python scripts/train_stage_f25.py --mode all --workers 4
```

模式保持`preflight/pilot/train/evaluate/pause/status/summarize/all`。`status`只读，`pause`只提交请求。所有执行模式共用锁及阶段守卫，不能通过单独入口绕过终止状态或工程验收。

主动暂停：

```powershell
python scripts/train_stage_f25.py --mode pause
```

仅用户明确恢复后：

```powershell
python scripts/train_stage_f25.py --mode all --workers 4 --resume-paused
```

### 安全边界

- 初始化最多300秒；单update或四座位分片最多900秒。
- 阶段截止前900秒停止派发，等待在途提交并有界回收。
- 未知退出、睡眠中断、损坏提交或身份冲突停止交接，不自动重启。
- 暂停时间计入原预算；恢复不重跑已完成校准、不重算预算。
- 验证命令受总截止限制，不把全量pytest错误套用900秒分片上限。
- **11:15最迟停止派发评测，11:30结束评测；12:25结束G5计算；12:29启动最后回收，12:30前退出。**
- watchdog独立本地运行，核验PID及创建时间；控制器意外退出后仍回收登记子进程。只操作本轮身份匹配进程，全部回收共享总期限。
- 不修改系统睡眠设置，不自动关机。

只有确认控制器、worker、验证进程全部退出且锁释放，才显示：

> 已安全停止，可以合盖。

### 归档与Git

实施时核对最大编号，预计：

```text
Prompt61：STAGE_F25_POOL_LR_RETENTION_PROMPT
Report65：STAGE_F25_POOL_LR_RETENTION_REPORT
```

Prompt完整保存实际执行规格。Report包含实际阶段时间、六运行样本/update、课程和角色分布、504／4,704分片数量、预算、全部固定门槛、统计或缺失、G1/G5、模型和源码哈希、异常及安全退出证据。

源码冻结与最终报告分别本地提交。只暂存F25相关文件；远程失败仅记`PUSH_PENDING`。未知耗时保留`null`，worker累计活动秒数与总墙钟分开。

允许每30分钟静默续查，只有阶段变化、失败、完成或需操作时通知；PAUSED不自动唤醒，交付后暂停续查。

始终：

```python
promotion_status = "NOT_AUTHORIZED"
```

**完成标准：12:30前完成固定学习率对照、18,816局完整探索评测及交付，或按真实状态安全停止。不得为赶时间降低验收、缩减任务或延长截止。**

## 本轮实施补充：历史测试上下文隔离

2026年10月6日的完整G1首次运行发现：旧F24两项控制面测试沿用9月29日已到期时钟；旧v2来源测试又将新增F25脚本误判成历史源码集合变化。未修改任何F20–F24源文件或历史产物，未排除测试。F25完整pytest命令额外加载 `-p tests.training.f25_legacy_compat`：仅对这两项旧控制面夹具使用随真实时间推进的历史假时钟；仅对旧来源夹具提供已认证冻结清单的文件视图，原有文件字节、哈希和Git内容检查仍执行。真实耗时、Windows进程句柄、F25时钟、模型更新和其他测试不受该适配器影响。F25正式来源核验自身按已冻结清单逐项核对完整manifest及Git文件，不要求仓库永远没有新增文件。相关适配器、回归及说明一并纳入源码冻结和本地提交；G1与G5仍运行全部测试。失败记录和取消的工程测试证据均单独保留。
