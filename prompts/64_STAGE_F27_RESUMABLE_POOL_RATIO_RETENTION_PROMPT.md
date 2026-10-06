# F27：低学习率下的模型池比例对照——今晚21:00安全暂停，支持后续分时段续跑

以下完整保存用户2026年10月6日实际要求实施的规格。用户以“PLEASE IMPLEMENT THIS PLAN”授权执行；
正文“本次只制定计划，不创建manifest或启动计算”是上一规划阶段的陈述，由本次实施请求覆盖。

## 1. 目标与今晚交付

由 **GPT-6.1 Sol** 执行，建议继续使用 **xhigh** 推理强度。

采用已确认方向：从原F21 r0A重新初始化，固定低学习率，对比 **20%与10%冻结模型池**。检验减少模型对手占比，能否缓解原有能力退化，同时保留模型池收益。

依据：

- F25证明降低学习率改善了相对保留表现，但没有满足全面保留门槛。
- F26在新种子上确认M2存在方向性排名退化；M13、X01的部分保留证据仍不足。
- 因此本轮只改变课程比例，不同时改变学习率、训练量或奖励。

规划时北京时间约 **2026年10月6日17:52**，今晚只有约3小时。历史完整训练约65分钟、完整评测约3小时41分钟，另需开发与验收，**今晚不承诺完整实验结束**。

今晚目标按顺序为：

1. 实现并验收可靠的跨时段恢复。
2. 冻结实验及源码，完成本地提交。
3. 自动推进pilot、校准及能够安全完成的训练任务。
4. **21:00前暂停、保存、核验所有自有进程退出，并交付进度报告。**

后续由用户明确提供新的可用时间并要求恢复。原先“10月7日12:00持续运行”的授权不再作为自动续跑依据。今晚不设置自动唤醒。

本次只制定计划，不创建manifest或启动计算。

## 2. 固定实验及关键训练代码

### 实验身份与规模

从实施时核验的当前开发提交继续建立分支：

```text
codex/stage-f27-pool-ratio-retention
```

目前基线为：

```text
1fec08a760caa8173735cfe3521646dce558cdd6
```

新增三个F27入口，复用既有训练组件，不修改F20–F26冻结代码、规则引擎或H1人机接口：

```text
scripts/stage_f27.py
scripts/train_stage_f27.py
scripts/evaluate_stage_f27.py
```

固定身份：

```python
PROTOCOL = "stage_f27_pool_ratio_retention_v1"
RUN_DIRECTORY = "runs/ppo_baseline/stage_f27_pool_ratio_retention"

RUN_IDS = tuple(
    f"s{rep}{arm}"
    for rep in range(3)
    for arm in ("P20", "P10")
)
RUN_SPEC = {
    f"s{rep}{arm}": {"replicate": rep, "arm": arm}
    for rep in range(3)
    for arm in ("P20", "P10")
}
POOL_SHARE = {"P20": 0.20, "P10": 0.10}

LEARNING_RATE = 7.5e-5
TARGET_SAMPLES = 131_072
PILOT_SAMPLES = 16_384
SAMPLES_PER_UPDATE = 2_048
SEGMENT_SAMPLES = 65_536
WORKERS = 4
TORCH_THREADS = 1
```

不得通过运行名最后一个字符推导课程或学习率，统一读取`RUN_SPEC`。

| 项目 | 固定数量 |
|---|---:|
| 正式运行 | 两臂×三次重复 |
| 每运行正式训练 | 131,072样本／64 update |
| 正式总训练 | 786,432样本／384 update |
| pilot | 六运行各16,384样本，共48 update |
| 校准 | PARENT及两个pilot臂×28桌×6seed＝504分片 |
| 正式评测 | PARENT及六终点×28桌×24seed＝4,704分片／18,816局 |

正式训练按每65,536样本形成六运行公平屏障，执行四路／两路两波。暂停可以发生在屏障内部，恢复只补当前屏障缺口。

### 起点与课程

父模型仍为原F21 r0A终点，继承权重、Adam moments和历史计数：

```text
runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt

SHA256:
580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
```

实际核验父累计样本2,348,576、update 1,153。先按父配置严格加载，再仅将两臂Adam学习率改为0.000075；不重置moments或step。恢复时学习率错误必须拒绝。

两臂都使用冻结原r0A/r1A/r2A，即P0/P1/P2。池内四种组合、轮转、预期episode样本、原五组内部组合和样本欠额调度保持一致。

```python
OLD_ORDER = (
    "ANCHOR_HISTORICAL",
    "STRATEGIC_DUAL",
    "MIXED_STRATEGIC_EXPERT",
    "EXPERT_CONTROL",
    "CONVERSION_CHALLENGE",
)
OLD_TARGETS = dict(zip(
    OLD_ORDER, (0.25, 0.20, 0.35, 0.10, 0.10), strict=True
))
OLD_FLOORS = dict(zip(
    OLD_ORDER, (0.20, 0.15, 0.30, 0.05, 0.05), strict=True
))

def curriculum(arm):
    p = POOL_SHARE[arm]
    targets = {
        **{k: v * (1 - p) for k, v in OLD_TARGETS.items()},
        "FROZEN_POOL": p,
    }
    floors = {
        **{k: v * (1 - p) for k, v in OLD_FLOORS.items()},
        "FROZEN_POOL": 0.75 * p,
    }
    return targets, floors
```

通过现有F24 collector的显式` scheduler_targets / scheduler_floors`参数接入，不修改历史模块全局变量。

正式终点按真实learner buffer统计验收：

```python
def validate_distribution(samples, arm):
    if set(samples) != set(OLD_ORDER) | {"FROZEN_POOL"}:
        raise ValueError("wrong curriculum buckets")
    if any(type(v) is not int or v < 0 for v in samples.values()):
        raise ValueError("invalid curriculum counts")
    if sum(samples.values()) != TARGET_SAMPLES:
        raise ValueError("sample total differs")

    p = POOL_SHARE[arm]
    pool = samples["FROZEN_POOL"]
    if not 0.75 * p <= pool / TARGET_SAMPLES <= 1.25 * p:
        raise ValueError("pool share outside frozen range")

    non_pool = TARGET_SAMPLES - pool
    for bucket in OLD_ORDER:
        if samples[bucket] / non_pool < OLD_FLOORS[bucket]:
            raise ValueError(f"conditional floor failed: {bucket}")
```

即P20允许15%～25%，P10允许7.5%～12.5%；不达标不能追加采样修补。

两臂更新保持标准PPO：

```python
metrics = updater.update(
    buffer,
    role_flags,
    0.0,
    deadline_at=lease.deadline_at,
)
```

不使用F25终点继续训练，不消费H1人机数据，不更新冻结对手。D0保持冠军。

## 3. 分时段执行与恢复：本轮最重要的工程变化

### 实验身份与执行窗口分开

旧实现将绝对截止绑定到checkpoint身份，不能简单修改旧manifest来延长运行。F27采用两层记录：

- **实验manifest**：永久冻结模型、课程、样本量、种子、源码、任务和统计规则，以及首次实施时间。
- **执行窗口**：每次运行追加一个独立、不可变的窗口记录，绑定实验manifest哈希、开始时间、用户授权截止及前一窗口收尾凭证。

checkpoint恢复身份绑定实验，不绑定某个窗口截止；每次lease和receipt另外绑定窗口ID及其截止。历史窗口和checkpoint不改写。

F27使用独立恢复身份和校验器，可复用F24事务存储底层，但不能填一个虚假未来截止来绕过旧身份检查。

首次窗口固定：

```python
from datetime import datetime
from zoneinfo import ZoneInfo

FIRST_STOP_AT = datetime(
    2026, 10, 6, 21, 0,
    tzinfo=ZoneInfo("Asia/Shanghai"),
).timestamp()

def execution_window(started_at, stop_at):
    if not math.isfinite(started_at) or not math.isfinite(stop_at):
        raise ValueError("nonfinite window")
    if stop_at <= started_at + 1800:
        raise ValueError("insufficient safe execution window")
    return {
        "started_at": started_at,
        "stop_at": stop_at,
        "dispatch_stop_at": stop_at - 1800,
        "compute_finish_at": stop_at - 900,
        "watchdog_reap_at": stop_at - 60,
    }
```

今晚时间安排：

- **20:30**：停止派发新update和评测分片。
- **20:45**：在途计算与验证命令结束，进入保存和交付。
- **20:59**：最后有界强制回收。
- **21:00前**：进程核验、报告与本地保存完成。

lease只读取一次当前时间：

```python
def make_job(task, window, pause_requested):
    now = time.time()
    if pause_requested or now >= window["dispatch_stop_at"]:
        return None
    deadline = min(now + 900, window["compute_finish_at"])
    return WorkerJob(
        task_id=task.task_id,
        request=build_request(
            task,
            window_id=window["window_id"],
            deadline_at=deadline,
        ),
        deadline_at=deadline,
    )
```

### 提交与暂停语义

- 训练最小提交单位为完整2048样本update，评测为完整四座位分片。
- `latest.json`继续作为训练唯一提交事实；保存模型、Adam、活动环境、对手、课程、全部RNG及计数。
- 四座位评测提交必须绑定任务、模型和实际文件SHA。
- 新窗口不改变任务ID，不重新分配种子，不重跑已提交任务。
- ACK丢失先回收worker，再核验磁盘提交，计数一次。
- 完成波次、校准和历史屏障只核验，不改写原计时。
- 主动暂停或窗口自然结束，安全排空后写`PAUSED`，原因分别为`USER_REQUEST`或`WINDOW_END`；不生成实验终止`final.json`。
- 意外退出、损坏提交、身份冲突及硬停止记录`NEEDS_HANDOFF`或`INVALID`，不按普通暂停自动恢复。
- 工程尚未验收通过时保存`ENGINEERING_CHECKPOINT`，明确不能进入正式计算。

后续恢复必须同时具备用户明确指令和新截止时间。新窗口核验上一窗口全部进程退出、锁释放、源码一致及提交完整性后，才允许派发。

接口：

```powershell
python scripts/train_stage_f27.py --mode preflight --workers 4 --stop-at 2026-10-06T21:00:00+08:00
python scripts/train_stage_f27.py --mode all --workers 4
python scripts/train_stage_f27.py --mode pause
python scripts/train_stage_f27.py --mode status
```

后续明确恢复时：

```powershell
python scripts/train_stage_f27.py --mode all --workers 4 --resume-paused --stop-at <用户授权的新截止时间>
```

`status`只读；`pause`不创建实验；独立模式不能绕过G1、本地提交、阶段前置条件或终止状态。

### 分时段预算

本轮不再要求“整场实验必须塞进当前窗口”才能开始。科学规模固定，预算分为：

1. **一次冻结的完整实验耗时估计**：完整pilot及504分片校准后生成；保留1.25安全系数。
2. **每窗口剩余任务预算**：依据未完成任务、冻结耗时估计和当前窗口截止生成，只决定本窗口能推进多少，不改变科学任务。

训练估计取pilot外推与历史4,445.598022秒较大者；评测估计取校准墙钟外推、逐模型桌型最大完整任务耗时外推、历史14,896.900481秒三者最大值。

完整pilot或校准尚未完成时，可以安全暂停并续做；不能用不完整计时冻结正式预算。正式训练必须等完整pilot、校准与准备凭证通过。

## 4. 验收、评测与预先固定判断

### G1必须通过后才开跑

保留既有真实恢复、PPO、事务与控制器测试，新增：

- P20在相同仪器seed和配置下，与F25低学习率20%路径连续两次完整update精确一致。
- P10/P20分别验证连续两次update与“第一次提交、关闭进程、换窗口恢复、第二次update”精确一致。
- 对模型、Adam、环境、对手、课程、RNG及计数逐项比较；两臂之间不要求训练轨迹相同。
- 同时覆盖pilot、正式屏障中途、校准中途、评测中途和G5命令边界暂停恢复。
- 旧窗口拒绝新派发，旧lease不能在新窗口重复提交；窗口不能重叠。
- 到窗口截止时无任务空转，暂停请求只消费一次。
- 损坏checkpoint、错课程、错学习率、错误源码和旧实验身份在恢复前拒绝。
- 已完成任务及计时不被恢复流程重写。
- watchdog处理控制器提前退出、遗留子进程、PID重用和共享回收期限。
- 不可变JSON并发写入、重复预检和跨进程重入保持字节及mtime不变。

真实整局仪器使用既有seed，PARENT及P10仪器终点，在M2、X01、D03、H03上比较同进程和跨进程执行，共64局。

G1运行完整pytest、Ruff、F27格式检查、`mypy src`及新增入口、compileall、10局随机对局、2seed跨进程replay。保留历史兼容插件既有范围，不扩大范围掩盖失败。

所有验证受窗口期限管理。完整pytest若未执行完，只记录未完成尝试；后续窗口重新完成该命令，不能把部分测试拼成全量PASS。已完成命令仅在源码、命令及运行时身份一致时复用凭证。

G1通过后冻结源码并本地提交，自动推进计算。今晚来不及通过则交付工程检查点，不赶时间跳过恢复测试。

### 来源与种子

正式种子从`360_000_000`逐整数扫描，精确排除F26及之前的已用、预留和仪器范围：

```python
SEED_STRIDE = 1_000_003
SEED_SPECS = (
    [(f"TRAIN_s{i}", 131_076, SEED_STRIDE) for i in range(3)]
    + [(f"PILOT_s{i}", 16_388, SEED_STRIDE) for i in range(3)]
    + [("CALIBRATION", 6, 1), ("EVALUATION", 24, 1)]
)
```

每namespace最多尝试10,000候选。同一重复两臂共享namespace；pilot与正式分离。仪器继续使用既有独立范围并记录重复使用，不能用正式种子测试。

### 完整评测与统计

28桌及顺序保持F25定义，D00/M3只保留一个权威任务：

```python
EVAL_MODELS = (
    "PARENT",
    "s0P20", "s0P10",
    "s1P20", "s1P10",
    "s2P20", "s2P10",
)
EXPECTED_SHAPE = (7, 28, 24, 4)

COMPARISONS = {
    "P10_minus_P20": ((1, 3, 5), (2, 4, 6)),
    "P10_minus_PARENT": ((0, 0, 0), (2, 4, 6)),
    "P20_minus_PARENT": ((0, 0, 0), (1, 3, 5)),
}
```

任务顺序固定`seed_index → table → model`。全部4,704分片完成前，只读取数量、完整性和耗时，不查看部分效果，也不评估训练中间里程碑。

主要指标：**22个非POOL桌上，P10相对P20的平均排名改善**。六个POOL桌保持D01/D02/D03/H01/H02/H03。

先配对四座位取均值，沿用三重复×24seed的交叉bootstrap，10,000次，统计seed固定`27027`；所有指标共享抽样安排。PARENT重复引用不增加独立训练重复。

`REDUCED_POOL_RETENTION_FOLLOWUP_CANDIDATE`须同时满足：

1. P10−P20的22桌排名改善≥0.10且95%区间下界>0。
2. 三重复至少两个改善>0，全部≥−0.10。
3. P10−PARENT的六POOL桌改善≥0.10且区间下界>0。
4. P10−P20的六POOL桌排名区间下界≥−0.10。
5. P10−PARENT的五控制桌与X01，逐桌排名下界≥−0.10、第一组比例差下界≥−0.03。
6. P10−PARENT全部28桌排名点估计≥−0.10、宏平均区间下界≥0。
7. 训练、课程、恢复、完整评测及G5通过。

主指标通过但其余条件不足：`RETENTION_SIGNAL_WITH_TRADEOFFS`；主指标未通过：`NO_SUPPORTED_POOL_RATIO_REPAIR`。非COMPLETE：`NOT_ASSESSED`。

M2结果单列，但不根据它临时改门槛。报告三组比较、逐重复、28桌绝对表现及区间。24seed仍是探索性结果，不自动晋级或替换人机页面模型。

## 5. 保存、交付与后续接续

独立watchdog在任何长验证或计算前启动，隐藏运行，登记PID、创建时间及用途。只回收本轮身份匹配进程；不修改系统睡眠、不自动关机。

今晚无需执行最终G5来证明“实验完成”。执行暂停完整性验收和恢复凭证核验；**完整实验结束后再执行G5及最终统计**。只有全部自有进程退出、锁释放并保存暂停凭证，才能说“已安全暂停，可以合盖”。

预计归档编号，实施时重新核对：

- Prompt64：`STAGE_F27_RESUMABLE_POOL_RATIO_RETENTION_PROMPT`
- Report68：今晚工程／执行窗口报告。
- 后续每次窗口交付使用下一独立Report编号，不覆盖今晚报告。

今晚报告至少写明：

- 实际起止时间、工程验收结果及未完成项。
- pilot、504校准分片、六运行样本/update、4,704评测分片的真实完成量。
- 当前屏障、下一缺失任务、冻结身份及恢复检查结果。
- 活动墙钟、暂停时间和worker累计时间分别记录。
- 本地提交、远程备份状态及进程退出证据。
- 后续恢复命令，并说明新截止时间需要用户明确提供。

保留33个历史未跟踪文件，只暂存F27相关内容。源码冻结与窗口报告分别提交。正常push单次30秒、失败最多重试一次；`PUSH_PENDING`不停止已授权计算。模型和运行数据按协议本地保存，不能声称已由Git备份。

**今晚的成功标准：在21:00前交付通过验收的可续跑实现及实际完成的任务，或明确的工程检查点；安全暂停不损失已提交进度，后续无需重训已完成部分，也不提前解读不完整评测。**
