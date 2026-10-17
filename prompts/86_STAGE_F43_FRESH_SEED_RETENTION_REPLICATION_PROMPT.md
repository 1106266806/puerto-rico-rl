PLEASE IMPLEMENT THIS PLAN:
# F43 夜间新种子复现实验：截至 2026 年 10 月 18 日 12:00

## 1. 目标、模型与固定范围

采用你已选择的**新种子复现**方案，验证：

> 冻结的三个旧 C，相对 H 在 X01 上的损失、在 D01 上的收益，能否在独立的新评测种子上再次出现？

推荐执行模型：**GPT‑6.1 Sol／xhigh，Standard 速度。**

本轮主要工作是复用评测、统计和身份验证，修复一个明确的收尾缺陷。此前 Sol/xhigh 已完成相关完整回归，因此本轮继续使用它合理。官方文档也将 Sol 定位为兼顾复杂工作能力与成本的模型，并支持 xhigh；这里不将 API 定价换算成 Pro 额度比例。[官方模型说明](https://developers.openai.com/api/docs/models/gpt-6.1-sol)

固定协议与范围：

```text
protocol = stage_f43_fresh_seed_retention_replication_v1
run_scope = ENGINEERING_AND_FROZEN_POLICY_REPLICATION
```

| 项目 | 固定值 |
|---|---|
| 模型顺序 | H、OLD_s0C、OLD_s1C、OLD_s2C |
| 桌顺序 | X01、D01 |
| 新评测种子 | 64 个，两桌及所有模型共享同一组 |
| 座位 | 每个模型／桌／种子完整四座位 |
| 总规模 | 512 个四座位任务，2048 局 |
| 并发 | 4 worker，每个 1 条 Torch 线程，CPU |
| 策略执行 | 沿用原评测的确定性合法动作选择 |
| 新训练样本、PPO 更新 | 科学生产均为零 |
| 禁止 | Pilot、CAL、正式训练、完整 DEV、冠军 CONFIRM、策略互换及新候选筛选 |

工程仪器中的真实更新和测试局独立计数。科学评测模型推理是本轮必要工作，必须如实计数，不能沿用 F42 的“科学推理为零”。

**绝对截止为北京时间今天 12:00。** 本计划生成时约为 00:05 后，原始可用窗口不足十二小时；规划、实施和修复都消耗该窗口，不能在启动时重新获得十二小时。允许提前完成。

本轮只证明指定终点在两桌上的可重复性，不证明整体实力，也不评估 KL 系数 0.20 的训练效果。

## 2. 隔离、工程修复与验收

### 新窗口与输入

从本地提交：

```text
baf2de6a5d662561ce357e137f5680c359a51cf6
```

创建独立受管 worktree，分支：

```text
codex/stage-f43-fresh-seed-retention-replication
```

使用工具返回的真实目录 `NEW_ROOT`，不猜路径。首次实施写入不可覆盖的新 T0；恢复不重置。

```text
运行根：
NEW_ROOT/runs/evaluation/stage_f43_fresh_seed_retention_replication

工程根：
NEW_ROOT/runs/engineering_validation/stage_f43_fresh_seed_retention_replication
```

历史 checkout、F36–F38、旧 F39、重启 F39 和 F42 全部只读。原33个文件、main、Tag、H1及用户服务保持原样。历史测试仅可新增唯一的 `runs/f27_f43_*` 临时目录。

输入从已有审计清单取得，逐项验证：

- H、三个旧 C 的权重、配置、schema、模型身份；禁止重新挑选 checkpoint。
- X01、D01 的对手身份、冻结策略池、F21 对手权重及座位安排。
- F39 原片、完整性凭证、F42 更正和审计结果。
- 所有历史已用及已预留种子，包括失败窗口和工程仪器空间。
- 本机资源、依赖版本及执行源码。

新种子沿用既有“寻找首个不冲突区间”的分配算法，但扫描范围必须补齐上述全部 worktree。未知种子清单格式不能忽略；解析失败即拒绝准入。科学64种子、G1、G5及各工程子仪器分别隔离。

### 接入方式

新增显式执行上下文，携带：

```text
protocol、scope、workspace、run_root、maintenance_root、
input_roots、window_id、deadline、source_hash
```

入口固定：

```text
preflight → source_gate → replicate → g5
→ analyze → audit → deliver → postcheck
```

使用允许列表限制入口。复用既有策略加载、环境、记录器、事务提交和 worker 监督；新增 F43 任务规格适配，不能修改旧入口中的16种子限制、冒用 DIAGNOSTIC／DEV 身份或运行时改全局变量。

### 修复自动收尾

将原来“postcheck 在自身仍运行时要求全部登记进程退出”改成明确的两阶段：

1. **启动 postcheck 前**，observer 核验生产 driver、worker、guardian 等已退出，无生产锁；保存当时的进程集合及原生身份。
2. **postcheck writer**只验证交付内容、SHA、历史保护和源码，发布 `CONTENT_VERIFIED_PENDING_EXIT`；不得自称安全退出。
3. observer 持有 writer 原生句柄，并管理其私有 Job；writer 退出后核验 Job 内进程全部退出，再对完整登记集合执行两次原生快照。
4. 只有 writer 及其后代均退出、除 observer 外无存活或 UNKNOWN、无锁，observer 才发布外部退出凭证。
5. observer 自身退出仍由聊天侧外部原生检查证明，之后才能宣布 `safe_to_sleep=true`。

新增登记字段包含实际可取得的 image、owner PID＋ticks、Job 归属和用途。不能仅凭进程名称、父 PID 或“是后代”就忽略存活进程。正常退出、限时强制回收和未知退出分别记录；安全回收成功不能把执行失败改成 PASS。

### G1／G5

两次均执行完整12命令：历史物理测试源＋新协议＋H接入全量 pytest、Ruff、格式检查、两组 mypy、compile、随机整局、跨进程回放、六路真实更新与恢复／等价／梯度仪器、独立仪器 postcheck、前端测试及构建。

额外加入：

- F43 的四模型×两桌×两个工程种子×四座位，共64局代表性评测及双路径回放；G1、G5分别使用不同工程种子。
- 512任务／2048局完整性、重复、错模型／SHA／种子／轮转、缺座位拒绝。
- 新适配器与原评测在相同工程种子上的动作、终局、RNG一致。
- 确定性策略、录制开关、合法mask及隐藏信息边界。
- 64种子聚类、共享H、正负零差异、留一分析及独立统计。
- 原收尾失败场景、writer自身后代、其他Job遗留worker、observer退出、PID复用、访问拒绝、快照异常、驱动崩溃、网络超时的真实进程测试。

G1最多两次；仅首次普通已知工程失败、科学生产零、全部归属进程退出且清理通过时，允许一次最多45分钟修复及完整重验，均须装入工程期限。身份、数值、源码或 UNKNOWN 异常不走普通重试。G5失败直接失败交付，不循环修复。

## 3. 评测证据与预先固定的统计口径

### 评测与原片

全部2048局保存实际 RL／micro action、实际提交的 semantic action、公开事件、终局排名与分数、状态及RNG摘要、完整任务身份。沿用每类决策首4／末4可见局面采样，但本轮不新增影子策略概率分析。

种子和内部初始化信息只进入回放封套，不进入策略观察。全部游戏完成动作路径和语义路径两种回放核验。回放不调用模型重新决策，不计为新增科学评测局。

一个任务包含完整四座位，四局全部验证后事务提交。恢复只认完整、身份正确的提交；保留残缺原件。不得因为表现差而重跑。未知执行异常停止派发并保留证据，不能作为普通重试。

运行中监督只读取完整性、耗时和错误，不展示部分效果。512任务全部通过、G5通过后，才发布效果汇总。

### 主指标与解释

唯一主指标：

**X01 上三个固定旧 C 的等权平均名次增益。**

名次增益为 `H名次−C名次`，正值表示 C 更好。必须同时展示三个终点的个别结果，不能用平均掩盖异质性。

预先固定次指标：

- X01 三个终点各自名次、首位率、末位率差。
- D01 同口径结果。
- 每个终点的 `D01名次增益−X01名次增益`。
- 全部分座位结果、64个逐种子值及64个留一种子结果。
- 原生名次分布；并列末位组与原生第四名分列。

保留原始并列排名和首位字段。先平均四座位，再按64个评测种子聚类：

```text
bootstrap = 10000
RNG = 43043
interval = 95% descriptive
quantile_method = linear
```

所有模型、桌和指标共享同一个抽样矩阵；三个旧 C 不重采样为训练种子总体。独立审计使用种子出现次数权重及独立排名提取，数值误差≤`1e-12`。

解释标准固定：

- 区间完全在负侧：该指标提供负向复现支持。
- 点估计负、区间跨零：方向相符但证据仍不确定。
- 点估计为零或正：未重复原负向点估计；不能因此宣布等价。
- 次指标区间均为描述性，不作多项独立显著性结论。
- “X01损失＋D01收益”的复现必须分别报告两桌结果，不能仅凭桌间差异成立就声称两者都成立。

旧16种子结果只与新64种子结果并列展示，不合并主分析，不按新结果调整规模或选择终点。

## 4. 一次预算与夜间监督

### 固定期限

全部时间均为2026年10月18日北京时间：

| 时间 | 要求 |
|---|---|
| **04:00** | 工程修复、完整G1、源码准入完成；同时不得超过T0＋4小时 |
| **09:30** | 评测、回放、完整G5及最终统计结束 |
| **11:00** | 独立审计、历史逐文件重型核验结束 |
| **11:45** | 禁止启动新网络操作 |
| **11:55** | 报告、交付及postcheck完成 |
| **11:59** | 最终回收完成 |
| **12:00** | 全部本轮归属进程实际退出 |

阶段从实际准入时刻顺序安排，提前完成立即推进，不铺满窗口。

### 预算依据

已核对历史事实：

- F42完整G1约6544秒、G5约6269秒。
- F39完整1024局诊断、回放及分析约2078.51秒。
- 历史X01、D01最慢四座位任务分别约17.975秒、9.653秒。

这些仅是历史依据，不冒称本轮实测。G1中64局代表性仪器必须按相同资源配置计完整墙钟，包括初始化、采集和双路径回放。

G1通过后只冻结一次预算：

- 评测预留取5400秒、历史外推和本轮工程仪器外推的最大值。
- 额外在途收尾900秒。
- G5预留取9000秒与本轮G1完整墙钟×1.25的最大值。
- 最终统计900秒。
- 独立审计及历史重型核验5400秒。
- 报告交付900秒。

资源不可比、时间证据缺失、预算不通过，均不开科学评测。不得重估到能通过、缩种子或删除验收。预算不足时交付实际工程成果。

### 监督

实施时复用已暂停的 `f39-f41` 心跳，重命名为F43监督，30分钟检查一次；旧17个继续PAUSED，不新增并行生产心跳。

- 实施及每次接续读取实际配置，固定 Sol/xhigh；未匹配不启动新的实施或计算，安全监督与回收仍继续。
- 已有driver存活只读，不重复启动评测、回归、报告或备份。
- 独立guardian、observer、controller／worker watchdog和私有kill-on-close Job承担实际截止。
- 初始化≤300秒，单四座位任务或完整工程update≤900秒，并受阶段剩余时间约束。
- 评测在阶段完成期限前900秒停止新派发；最后writer及observer退出都需外部证明。
- 心跳只在阶段变化、失败、完成或需操作时通知；监督读取失败明确报告。
- 交付和全部原生退出核验通过后暂停心跳，不开启下一实验。

## 5. Sol/xhigh实施核心代码规格与交付

以下代码是需要接入、测试、提交的实现规格，不能直接视为已准入的生产程序。

### A．固定任务集合

模型、对手、配置和种子来源须先通过身份验证，再生成任务。每个任务的期望身份进入不可覆盖的清单；读取原片时按该清单逐字段比对。

```python
from itertools import product

MODELS = ("H", "OLD_s0C", "OLD_s1C", "OLD_s2C")
TABLES = ("X01", "D01")
SCOPE = "ENGINEERING_AND_FROZEN_POLICY_REPLICATION"

ALLOWED = {
    "preflight", "source_gate", "replicate", "g5",
    "analyze", "audit", "deliver", "postcheck", "status",
    "INSTRUMENT",
}

def require_stage(scope, stage):
    if scope != SCOPE or stage not in ALLOWED:
        raise ValueError("stage outside F43 scope")

def make_tasks(seeds, model_bindings, common_binding):
    if (
        len(seeds) != 64
        or len(set(seeds)) != 64
        or any(type(s) is not int or s < 0 for s in seeds)
        or set(model_bindings) != set(MODELS)
    ):
        raise ValueError("invalid frozen task inputs")

    tasks = []
    for seed_index, table, model in product(
        range(64), TABLES, MODELS
    ):
        tasks.append({
            "task_id": f"REPLICATION/{seed_index:03d}/{table}/{model}",
            "model": model,
            "table": table,
            "seed_index": seed_index,
            "seed": seeds[seed_index],
            "focal_seats": [0, 1, 2, 3],
            "model_binding": model_bindings[model],
            "common_binding": common_binding,
        })

    if len(tasks) != 512:
        raise RuntimeError("wrong task count")
    return tasks
```

`common_binding`绑定窗口、源码、输入、种子、规则／schema、对手与轮转规则SHA。每局还须保存实际座位标签；不能只凭数组尺寸或任务数量通过完整性验证。

### B．共享种子聚类统计

输入数组顺序为 `[H及三个C, 两桌, 64种子, 四座位]`。调用前必须完成所有任务、身份、排名及并列字段验证。

```python
import numpy as np

def shared_draws():
    return np.random.default_rng(43043).integers(
        0, 64, size=(10_000, 64), dtype=np.int64
    )

def paired_summary(delta, draws):
    x = np.asarray(delta, dtype=np.float64)
    d = np.asarray(draws)

    if x.shape != (3, 2, 64, 4) or not np.isfinite(x).all():
        raise ValueError("incomplete paired values")
    if (
        d.shape != (10_000, 64)
        or not np.issubdtype(d.dtype, np.integer)
        or np.any((d < 0) | (d >= 64))
    ):
        raise ValueError("invalid shared draws")

    # 每个评测种子为一个簇；四座位先平均。
    paired = x.mean(axis=-1)  # [3 C, 2 tables, 64 seeds]

    # 第四行是固定三个终点的等权平均，不重采样训练终点。
    values = np.concatenate(
        [paired, paired.mean(axis=0, keepdims=True)], axis=0
    )

    def summarize(v):
        point = v.mean(axis=-1)
        boot = np.take(v, d, axis=-1).mean(axis=-1)
        loo = (v.sum(axis=-1, keepdims=True) - v) / 63.0
        flips = (
            ((point[..., None] > 0) & (loo < 0))
            | ((point[..., None] < 0) & (loo > 0))
        ).sum(axis=-1)

        return {
            "point": point.tolist(),
            "descriptive_95_ci": np.quantile(
                boot, [0.025, 0.975],
                axis=-1, method="linear",
            ).tolist(),
            "per_seed": v.tolist(),
            "leave_one_seed_out": loo.tolist(),
            "loo_min": loo.min(axis=-1).tolist(),
            "loo_max": loo.max(axis=-1).tolist(),
            "loo_sign_flips": flips.tolist(),
        }

    return {
        "endpoint_order": [*MODELS[1:], "FIXED_C_MEAN"],
        "tables": list(TABLES),
        "table_results": summarize(values),
        "D01_minus_X01": summarize(values[:, 1] - values[:, 0]),
        "per_seat": x.mean(axis=2).tolist(),
    }

# 完整身份验证后的数组：
# rank_delta = ranks[0:1] - ranks[1:]
# first_delta = first[1:].astype(float) - first[0:1].astype(float)
# 同一份 draws 用于上述全部指标，并保存原矩阵及SHA。
```

独立审计不得调用该函数；使用抽样中每个种子的出现次数作为权重，核对全部点估计、区间、留一结果、分座位及桌间差异。

### C．一次预算准入

```python
import math
from datetime import datetime

def ts(value):
    return datetime.fromisoformat(value).timestamp()

D = ts("2026-10-18T12:00:00+08:00")
COMPUTE_END = ts("2026-10-18T09:30:00+08:00")
AUDIT_END = ts("2026-10-18T11:00:00+08:00")
DELIVERY_END = ts("2026-10-18T11:55:00+08:00")
ENGINEERING_END = ts("2026-10-18T04:00:00+08:00")

def replication_budget(now, t0, g1_wall, probe64_wall):
    timing = (now, t0, g1_wall, probe64_wall)
    if any(
        type(v) not in (int, float)
        or not math.isfinite(v) or v <= 0
        for v in timing
    ):
        raise ValueError("invalid timing evidence")
    if now < t0:
        raise ValueError("invalid window order")

    # 历史实测来源必须随预算绑定其原始凭证SHA。
    history_full = 2 * 2078.5083911418915
    history_tasks = 64 * (
        17.974981799998204 + 9.653128800004197
    ) + 600

    evaluation = max(
        5400.0,
        1.25 * history_full,
        1.25 * history_tasks,
        1.25 * 32 * probe64_wall,
    )
    g5 = max(9000.0, 1.25 * g1_wall)
    compute = evaluation + 900 + g5 + 900
    audit, delivery = 5400.0, 900.0

    return {
        "evaluation_seconds": evaluation,
        "inflight_seconds": 900,
        "g5_seconds": g5,
        "statistics_seconds": 900,
        "audit_seconds": audit,
        "delivery_seconds": delivery,
        "required_seconds": compute + audit + delivery,
        "fits": (
            now <= min(t0 + 4 * 3600, ENGINEERING_END)
            and now + compute <= COMPUTE_END
            and now + compute + audit <= AUDIT_END
            and now + compute + audit + delivery <= DELIVERY_END
        ),
    }
```

预算在独占锁内仅发布一次，绑定实际G1、代表性工程仪器、历史计时、资源配置、输入、源码、任务、种子和窗口SHA。两个历史外推都不能替代本轮完整工程仪器测量。

### 交付规则

生产前提交执行代码、测试、配置和实际Prompt，核验本地Git对象及全部执行依赖逐blob一致。G1通过后执行源码冻结。

本窗口最多两次普通push，每次30秒：源码一次、终局报告一次。失败记录 `PUSH_PENDING`，不阻断其他门槛已通过的计算；新分支同时携带本地Report96，不向旧窗口补记第三次push。

实施时按实际最大编号＋1归档，当前预计 **Prompt86、Report97起**。原片、模型及回放为本地ignored资产，提供索引和SHA。

最终报告分别回答：

- 新64种子是否重复X01损失、D01收益；三个终点是否一致。
- 结果与旧16种子的差别，以及仍不能解释的因果问题。
- 完整G1/G5、回放、独立统计、历史保护与自动收尾是否全部通过。
- 每阶段真实耗时、实际局数、工程更新数、预算分支及原生退出证据。
- 分支、提交、远程状态、未提交文件和归档位置。

固定状态：

```text
scientific_evaluation_games = 2048  # 仅完整通过时
scientific_training_samples = 0
scientific_ppo_updates = 0
formal_training_status = NOT_RUN
analysis_scope = FRESH_SEED_FIXED_ENDPOINT_REPLICATION
candidate_status = NOT_SELECTED_BY_DESIGN
confirmation_status = NOT_PLANNED
promotion_status = NOT_AUTHORIZED
recommendation_role = H
default_model = F21
```

不完整时记录实际完成数，并标记 `INCOMPLETE`，不得将剩余任务补零或宣称复现成功。只有完整数据、G1/G5、独立审计和外部停机证明全部通过才标记 `COMPLETE`。

本次仍为计划阶段，不创建运行目录、不修改代码、不恢复心跳。
