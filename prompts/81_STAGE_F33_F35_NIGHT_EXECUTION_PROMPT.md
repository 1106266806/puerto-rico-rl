PLEASE IMPLEMENT THIS PLAN:
# F33–F35 夜间计划：筛选现有候选、验证课程调整、独立确认

## 一、目标、执行边界与整体流程

本轮优先追求**完整对局的整体实力提升**，允许预先限定的局部取舍。采用“一轮新训练＋一次独立确认”，各阶段按固定条件自动衔接，不临时追加第二种训练方案，也不要求耗尽可用时间。

本计划包含核心算法代码及接入要求。代码片段不等于完整可运行程序，更不等于工程验收通过；生产计算必须等待完整实现、测试、本地提交和准入核验。

- **总截止：北京时间 2026 年 10 月 17 日 08:00。** 首次实际实施记录 T0，实现、暂停、恢复、评测和交付均计入同一窗口；若已有本协议窗口，必须沿用，不重置时钟。
- **执行代理：GPT‑6.1 Sol／xhigh。** 每次接续从实际 `turn_context` 或只读线程配置核验；不匹配时不启动生产计算，报告配置问题。
- 协议：`stage_f33_f35_curriculum_confirmation_v1`。
- 执行状态、学习证据、候选状态分别记录；所有结果均保持 `promotion_status=NOT_AUTHORIZED`。
- 保留 F21、F31、F32 全部模型及历史结论，不更换 H1，不修改 main、Tag，不消费真人数据，不重启旧实验或旧监控。
- 不从随机参数重练；新训练统一从 **F21 r0A 的权重和完整 Adam** 出发，重置新实验 RNG、活动对局和课程状态。
- 不调整系统睡眠设置。提前完成即可提前交付、关闭。

固定流程：

```text
核验环境、执行配置与 F32 终局输入
→ F33：选择历史候选 H
→ 完整 G1
→ Pilot／CAL
→ 一次冻结正式执行预算
→ F34 正式训练
→ 完整 DEV
→ 选择新候选 N
→ 冻结确认模型身份
→ F35 完整 CONFIRM
→ 完整 G5
→ 确认统计
→ 独立审计
→ 报告、备份、交付
→ 独立停机复核、暂停本轮心跳
```

DEV 筛选在 G1 通过后运行；最终确认统计和结论在 G5 通过后生成。源码、输入、数值或未知退出异常不能当作普通预算不足处理。

## 二、F33：复用已有结果，确定唯一历史挑战者 H

### 输入与选择规则

本阶段不训练、不生成新游戏。

1. 验证 F32 终局、统计审计、评测清单、结果摘要的哈希绑定，以及所有候选检查点身份。
2. 复用已审计统计，不重复旧 bootstrap 或机制计算。
3. 候选范围固定为 F32 同场评测中的五个 F31-U 起点和十五个 F32 正式终点，共二十个。
4. F21 r0A 始终作为基准 P；不加入 Pilot 或中间检查点。
5. 二十八桌等权平均名次增益作为整体指标，三个大类固定为：
   - 原 M 系列十三桌；
   - X01–X09 九张专家桌；
   - D01–D03、H01–H03 六张模型池桌。

候选相对 P 的点估计须同时满足：

- 整体名次增益 ≥0.05；
- 每个大类名次增益 ≥−0.10；
- 每张桌名次增益 ≥−0.25；
- 每张桌首位率差 ≥−0.05。

合格者按整体增益降序、最差大类增益降序、固定模型 ID 升序，选出唯一 H；无人合格则 H=P。

输出全部候选的收益／损失表和未入选原因。明确这是**利用历史数据提出新候选**，不能把新标准追溯写成旧实验通过，也不能作为独立确认。

F33 及后续候选整理累计最多两小时。输入身份异常时停止依赖该输入的后续阶段。

### 核心候选筛选代码

F33 与 F34 DEV 共用以下点估计筛选内核：

```python
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class CandidateScore:
    model_id: str
    identity: str
    overall: float
    worst_family: float
    min_table_rank: float
    min_table_first: float

    @property
    def eligible(self) -> bool:
        return (
            self.overall >= 0.05
            and self.worst_family >= -0.10
            and self.min_table_rank >= -0.25
            and self.min_table_first >= -0.05
        )


def score_candidate(
    model_id, identity, parent, candidate, table_order, families
):
    """名次越小越好；首位率越大越好。"""
    rank_gain = {}
    first_gain = {}

    for table in table_order:
        p = parent[table]
        c = candidate[table]
        values = (
            p["mean_rank"],
            c["mean_rank"],
            p["first_place_rate"],
            c["first_place_rate"],
        )
        if not all(math.isfinite(x) for x in values):
            raise ValueError("non-finite candidate input")

        rank_gain[table] = p["mean_rank"] - c["mean_rank"]
        first_gain[table] = (
            c["first_place_rate"] - p["first_place_rate"]
        )

    family_gain = [
        sum(rank_gain[t] for t in group) / len(group)
        for group in families
    ]
    return CandidateScore(
        model_id=model_id,
        identity=identity,
        overall=sum(rank_gain.values()) / len(table_order),
        worst_family=min(family_gain),
        min_table_rank=min(rank_gain.values()),
        min_table_first=min(first_gain.values()),
    )


def choose_candidate(scores):
    qualified = [x for x in scores if x.eligible]
    if not qualified:
        return None
    return min(
        qualified,
        key=lambda x: (
            -x.overall,
            -x.worst_family,
            x.model_id,
        ),
    )
```

接入层必须先验证二十八桌完整唯一，三个大类互不重叠且完整覆盖，输入范围合法，摘要与检查点身份匹配。身份异常必须报错，不能静默跳过候选。

`identity` 绑定检查点 SHA、配置 SHA 和 schema。全部判定使用原始精度，展示时才四舍五入，不增加门槛容差。

## 三、F34：只改变课程覆盖的一轮配对训练

### 固定训练设计

从同一 F21 r0A 分叉，三个独立训练种子，每个种子配对 C、B 两臂，共六条路线。

| 项目 | C：原课程对照 | B：均衡覆盖课程 |
|---|---|---|
| 课程 | F31-U 原课程＋20% 冻结模型池 | 原有二十八桌按 learner 样本等权 |
| 起点 | F21 r0A 权重和完整 Adam | 相同 |
| 学习率 | 0.000075 | 相同 |
| 教师约束 | 当前局面全决策等权 0.10×KL(parent‖learner) | 相同 |
| 网络、schema、reward、PPO | 原配置，`terminal_rank` | 相同 |
| 温度／额外角色熵 | 1／0 | 相同 |

老师固定为 F21。不加入复习库、角色加权、独立蒸馏或动态对手池。

两臂复用现有 `F31PPOUpdater` 的 U 数值路径：

```python
updater = F31PPOUpdater(
    model=learner,
    config=config,
    optimizer=optimizer,
    reference=frozen_f21_teacher,
    role_coefficient=0.10,
    other_coefficient=0.10,
)
```

C/B 是外层课程身份，不改变更新器内部 U 路径的运算顺序。完整加载并核验 Adam 状态后，按协议设置学习率；教师参数不得进入 learner 优化器。

| 阶段 | 每路样本 | 路数 | 总样本 | 总 updates |
|---|---:|---:|---:|---:|
| Pilot | 32,768 | 6 | 196,608 | 96 |
| 正式 | 524,288 | 6 | 3,145,728 | 1,536 |

正式训练重新从原起点开始，不继承 Pilot。每新增 65,536 样本设置全六路公平屏障，共八次、四十八个里程碑。最多四个 worker，每个一个 Torch 线程，完整波次为 4／2。只使用正式终点选候选，中间检查点用于恢复和曲线检查。

### B 臂样本调度与恢复

现有课程组件包含固定课程桶和恢复假设，不能直接替换为二十八桌配置。新增独立课程适配层；C 保持旧路径。

B 固定采用以下规则：

- 优先选择真实 learner 样本数最少的桌；
- 样本数相同时，优先选择活动对局较少的桌；
- 再平手按冻结桌顺序；
- 每桌独立轮转 learner 座位和对手相对顺序；
- 样本写入 rollout 后立即记账，批末独立核对，不重复累计。

核心代码：

```python
from dataclasses import dataclass, field
from itertools import permutations


@dataclass
class BalancedTableScheduler:
    tables: tuple[str, ...]
    samples: dict[str, int] = field(default_factory=dict)
    starts: dict[str, int] = field(default_factory=dict)
    episode_table: dict[int, str] = field(default_factory=dict)
    active: dict[int, str] = field(default_factory=dict)
    next_episode: int = 0

    def __post_init__(self):
        if len(self.tables) != 28 or len(set(self.tables)) != 28:
            raise ValueError("expected 28 distinct tables")
        if not self.samples:
            self.samples = dict.fromkeys(self.tables, 0)
        if not self.starts:
            self.starts = dict.fromkeys(self.tables, 0)

    def begin(self, templates):
        active_counts = dict.fromkeys(self.tables, 0)
        for table in self.active.values():
            active_counts[table] += 1

        index = min(
            range(28),
            key=lambda i: (
                self.samples[self.tables[i]],
                active_counts[self.tables[i]],
                i,
            ),
        )
        table = self.tables[index]
        local_index = self.starts[table]

        # 每个模板包含三个对手；适配层插入 learner。
        orders = sorted(set(permutations(templates[table])))
        learner_seat = local_index % 4
        opponent_order = orders[(local_index // 4) % len(orders)]

        episode_id = self.next_episode
        self.next_episode += 1
        self.starts[table] += 1
        self.episode_table[episode_id] = table
        self.active[episode_id] = table

        return episode_id, table, learner_seat, opponent_order

    def record_one_sample(self, episode_id):
        table = self.active[episode_id]
        self.samples[table] += 1

    def finish(self, episode_id):
        del self.active[episode_id]

    def check_endpoint(self, expected_total):
        if sum(self.samples.values()) != expected_total:
            raise ValueError("sample total mismatch")

        deviations = {
            table: self.samples[table] / expected_total - 1 / 28
            for table in self.tables
        }
        if any(abs(x) > 0.005 for x in deviations.values()):
            raise ValueError("balanced curriculum tolerance exceeded")
        return deviations
```

采集器调用顺序固定为：

```text
buffer 写入 learner 样本
→ record_one_sample
→ 若终局，finish
→ 调度下一局
→ 批末按 buffer 独立核对样本增量
```

活动对局数只用于平手选择，不计入实际样本。不得丢弃样本或修改 PPO advantage、return、行为概率来满足课程比例。

恢复凭证完整保存调度器、环境、活动对局分配、RNG、模型、Adam、更新计数及来源身份。恢复时验证活动对局与环境一一对应，样本计数与已提交 update receipt 一致。

正式终点每桌实际样本占比必须位于 `1/28 ±0.005`。不满足时保留失败证据，停止依赖该结果的选型，不追加样本、不改目标比例。

该实验检验整体“课程覆盖方案”，不声称拆分了各类对手变化的独立因果作用。

### CAL、DEV 与种子隔离

历史、工程仪器、Pilot、正式、CAL、DEV、CONFIRM 使用相互隔离的种子空间，排除全部历史已用及预留空间。

配对允许且必须保留：

- 同一训练重复内 C/B 使用对应配对种子；
- 评测中不同模型使用对应的共同环境种子；
- 不同阶段、不同训练重复之间不得意外复用。

完整训练分支 CAL 使用 P、H、Pilot C0、Pilot B0，去重后最多四模型，在三十七桌×六个独立种子×四座位运行，最多 3,552 局。直接确认 H 的分支只校准 P/H。CAL 只读取完整性和耗时；Pilot 模型不能参加候选选择。

DEV 使用 P、六个正式终点、H，去重后最多八模型：

```text
8 × 28桌 × 16新种子 × 4座位 = 最多14,336局
```

完整 DEV 齐全后才读取效果。

B−C 方法筛选要求：

- 二十八桌平均名次增益 ≥0.03；
- 至少 2/3 配对重复为正；
- 所有重复均 ≥−0.10。

核心代码：

```python
import numpy as np


def dev_method_screen(gain):
    # 输入为座位先配对平均后的 C名次−B名次。
    gain = np.asarray(gain, dtype=np.float64)
    if gain.shape != (3, 28, 16) or not np.isfinite(gain).all():
        raise ValueError("invalid DEV paired tensor")

    per_repeat = gain.mean(axis=(1, 2))
    passed = (
        per_repeat.mean() >= 0.03
        and np.count_nonzero(per_repeat > 0.0) >= 2
        and np.all(per_repeat >= -0.10)
    )

    paired = gain.mean(axis=1)
    rng = np.random.default_rng(34034)
    reps = rng.integers(0, 3, size=(10_000, 3))
    seeds = rng.integers(0, 16, size=(10_000, 16))
    boot = paired[
        reps[:, :, None], seeds[:, None, :]
    ].mean((1, 2))

    interval = np.quantile(
        boot, [0.025, 0.975], method="linear"
    )
    return {
        "passed": bool(passed),
        "per_repeat": per_repeat.tolist(),
        "overall": float(per_repeat.mean()),
        "descriptive_95_ci": interval.tolist(),
    }
```

该区间是三个训练重复×评测种子的交叉 bootstrap，属于开发阶段证据。

C 的三个终点始终参加固定模型筛选；B 仅在方法筛选通过时参加。使用 F33 同一保护线和排序代码确定唯一 N；无合格终点则 N 缺席。H 不混入 N 的新终点候选集合。

不得因接近门槛追加训练、换系数或启动第二轮训练。原二十八桌已成为已知训练分布，报告不得称其为未见对手组合。

## 四、F35：独立确认与最终选择

### 固定确认数据

确认开始前一次冻结 P、H、N 的检查点、配置、schema 身份和角色映射。按完整模型身份去重，不能只按文件名去重。

若去重后仅剩 P，直接交付“无新增候选”。

CONFIRM 使用：

- 原二十八桌；
- 九张训练和 DEV 均未使用的混合桌：`P0/P1/P2 × SLD_v3/QB_v3/HHE_v3 × D0`；
- 每桌九十六个全新确认种子及四座位；
- 最多三模型，共 **42,624 局／10,656 个四座位分片**。

CAL 可以使用新增组合的独立种子，但不得读取效果或用于选择。CONFIRM 全部齐全前不解读效果；解封后不换模型、不补种子、不改标准。

九张新增桌只用于检查跨组合表现，不宣称对所有未知对手或人类的泛化。

### 验收与统计代码

H、N 分别相对 P 接受以下检查：

- 原二十八桌整体名次增益 ≥0.05，区间下界 >0；
- 原三个大类及新增九桌平均名次增益，区间下界均 ≥−0.10；
- 全部三十七桌名次增益点估计均 ≥−0.25；
- 全部三十七桌首位率差点估计均 ≥−0.05。

先配对平均座位，再按种子重采样。固定模型不重采样训练重复。预留 H−P、N−P、N−H 三个比较位置，bootstrap 10,000 次，使用 **98⅓% 双侧区间**；缺席比较不回收额度。

```python
import numpy as np

CONFIRM_ALPHA = 0.05 / 3
CONFIRM_DRAWS = np.random.default_rng(35035).integers(
    0, 96, size=(10_000, 96)
)


def fixed_interval(table_seed_gain, table_indices):
    values = table_seed_gain[table_indices].mean(axis=0)
    if values.shape != (96,) or not np.isfinite(values).all():
        raise ValueError("invalid confirmation metric")

    boot = values[CONFIRM_DRAWS].mean(axis=1)
    lo, hi = np.quantile(
        boot,
        [CONFIRM_ALPHA / 2, 1 - CONFIRM_ALPHA / 2],
        method="linear",
    )
    return float(values.mean()), float(lo), float(hi)


def confirm_candidate(
    rank_gain, first_gain, old28, families, new9
):
    # 输入已按四座位配对平均，形状为 table × seed。
    if rank_gain.shape != (37, 96):
        raise ValueError("incomplete rank tensor")
    if first_gain.shape != (37, 96):
        raise ValueError("incomplete first-place tensor")
    if (
        not np.isfinite(rank_gain).all()
        or not np.isfinite(first_gain).all()
    ):
        raise ValueError("non-finite confirmation input")

    overall = fixed_interval(rank_gain, old28)
    protected = [
        fixed_interval(rank_gain, indices)
        for indices in (*families, new9)
    ]

    checks = {
        "overall_point": overall[0] >= 0.05,
        "overall_ci": overall[1] > 0.0,
        "group_guards": all(x[1] >= -0.10 for x in protected),
        "table_rank_guards": bool(
            np.all(rank_gain.mean(axis=1) >= -0.25)
        ),
        "table_first_guards": bool(
            np.all(first_gain.mean(axis=1) >= -0.05)
        ),
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "overall": overall,
        "protected_groups": protected,
    }


def final_choice(h_pass, n_pass, n_minus_h=None):
    if h_pass and n_pass:
        if n_minus_h is None:
            raise ValueError("missing N-H comparison")
        point, lo, _ = n_minus_h
        return "N" if point >= 0.05 and lo > 0.0 else "H"
    if n_pass:
        return "N"
    if h_pass:
        return "H"
    return "P"
```

指标方向固定：

```python
rank_gain = (parent_rank - candidate_rank).mean(axis=2)
first_gain = (candidate_first - parent_first).mean(axis=2)
```

同一 bootstrap draw 对所有相关桌和模型使用相同 seed-index，保留配对结构。桌集合、顺序、形状及模型角色由冻结清单验证。

最终选择：

- 只有一个候选通过：推荐该候选。
- 两个均通过：仅当 N−H 原二十八桌整体增益 ≥0.05 且区间下界 >0 时推荐 N，否则推荐 H。
- 都未通过：继续推荐 P，结束本路线。
- H=N 时复用同一检查点结果，N−H 为零，不重复运行游戏。

逐桌限制是点估计保护线，不宣称取得逐桌非劣统计证明，也不宣称全部指标区间具有同时覆盖率。固定检查点通过与新课程方法普遍有效必须分别报告。

## 五、工程准入、预算、安全退出和交付

### 实现接口与恢复

在新的 `codex/` 开发分支实现独立协议入口，提供：

```text
status：只读状态
preflight：完整工程准入
all：按已提交阶段凭证推进
pause：停止派发并安全保存、回收
deliver：基于真实终局凭证交付
```

复用已验证的监督、事务保存、恢复和评测组件，不修改游戏／RL 公共接口或历史冻结模块。新增类型限于课程身份、恢复状态、阶段凭证、候选选择和确认结果。

母清单冻结总截止、规模、表顺序、指标、选择规则及来源。阶段凭证绑定前序凭证 SHA、窗口、源码、输入和种子身份；H/N 选择凭证一次发布，不能覆盖。

`all` 独占启动，恢复只复用已提交成果，不重复派发已提交任务。独立 watchdog 使用原生 PID 创建身份，不能依赖心跳保证截止安全。

### 工程验收

工程准备及完整 G1 上限六小时。生产前一次正常工程失败允许最多九十分钟修复和一次完整重验，仍计入原六小时。身份异常、未知退出不能套用普通工程修复分支。

必测：

- C 与旧 U 路径的采集、更新、模型及完整 Adam 数值等价。
- B 即时计数与 buffer 独立统计一致，批末不重复计数；覆盖长短对局、同时结束和跨 update 活动对局。
- B 正式终点真实样本占比达标，不能用调度模拟或开局数替代。
- 同进程／跨进程完整恢复，恢复后的下一批样本、动作、课程选择、模型及 Adam 一致。
- 原模型、教师只读；六路八次公平屏障。
- 缺片、重复、错误模型／seed／窗口／身份全部拒绝。
- 无合格者、同分、H=P、N 缺席、H=N、全部最终选择分支。
- 独立统计实现与生产统计核对，不能调用同一函数冒充独立审计。
- 真实报告写入、有限时备份、锁释放、原生进程退出和终局 postcheck。

完整检查包含 pytest、静态检查、格式检查、类型检查、编译、随机整局及跨进程 replay。G5 在最终分析交付前再运行完整检查；阶段间只运行针对性身份、数量和恢复检查。

### 一次冻结预算与自动分支

Pilot 启动前用已核验的历史同资源耗时进行保守准入检查。Pilot 本身计入计算和总窗口，不能把运行过 Pilot 的分支称作“零训练”。

新 Pilot/CAL 完成后，一次冻结正式链条预算：

```python
train_estimate = full_pilot_wave_seconds * 16

eval_estimate = max(
    calibration_scaled_seconds,
    slowest_table_scaled_seconds,
    f32_same_resource_seconds * target_shards / 28_224,
)

g5_reserve = max(
    9_000,
    1.25 * actual_g1_command_seconds,
)
statistics_reserve = 1_800
audit_and_terminal_verification_reserve = 5_400
```

训练、DEV、最大规模 CONFIRM 的生产估计分别乘 1.25，另留各阶段至少 900 秒在途任务收尾和交付时间。F32 历史外推须验证资源口径一致。

只有“完整正式训练＋DEV＋最大规模 CONFIRM＋验证交付”全部能装入窗口，才启动正式训练。不缩规模、不重新估算凑时间。

固定分支：

| 条件 | 动作 |
|---|---|
| 完整链条预算通过 | 执行唯一一轮正式训练及确认 |
| 正式训练不能准入，H≠P 且确认预算充足 | 跳过正式训练，直接确认 H |
| N 缺席但 H≠P | 确认 H |
| 去重后只剩 P | 交付“无新增候选” |
| 源码、输入、数值或未知退出异常 | 停止依赖阶段，保留证据，不盲目继续 |

### 硬截止与实际退出

北京时间 10 月 17 日：

| 时间 | 硬要求 |
|---|---|
| 05:30 前 | 生产、G5、统计结束 |
| 07:00 前 | 独立审计、历史完整性及重型核验结束 |
| 07:45 起 | 禁止新网络操作 |
| 07:55 前 | 报告、交付凭证和独立停机复核完成 |
| 07:59 前 | 最终回收完成 |
| 08:00 | 全部归属进程实际退出 |

生产阶段停止派发至少早于各自完成截止 900 秒；初始化上限 300 秒，完整 update／四座位任务上限 900 秒。request、lease、receipt 必须绑定对应阶段截止。

重型历史核验提前完成并绑定不可变产物；报告和最后停机复核重新检查绑定及真实原生退出，不把长时间核验塞进短报告时限。

只在阶段变化、失败、完成或需操作时通知。全部实际退出、无锁、独立 postcheck 通过后暂停本轮心跳，才允许宣布可以合盖。

### 版本保存与最终交付

执行源码、测试、配置和实际协议必须本地提交，并逐文件核验冻结源码与 Git blob 一致后准入。普通 push 最多两次、每次三十秒；失败记录 `PUSH_PENDING`，不阻断其余条件已满足的授权计算。

历史未跟踪文件原样保留。实际执行的 Prompt、最终 Report 分别按各自最大编号加一归档，不覆盖旧文件。模型和原始数据继续本地忽略保存及哈希核验，不声称已通过 Git 远程备份。

最终交付必须直接回答：

1. 历史候选 H 是谁，为什么值得独立确认？
2. 均衡课程 B 相对 C 是否出现收益？
3. H、N 分别是否通过独立确认？
4. 推荐继续保留 P，还是采用 H／N？
5. 各阶段实际耗时、样本和游戏数量是多少？
6. 是否已安全停机？

同时报告分支、提交、远程备份状态、实际测试结果、未提交文件和归档路径。不以工程完成代替实力提升，不自动部署、合并或晋级候选。
