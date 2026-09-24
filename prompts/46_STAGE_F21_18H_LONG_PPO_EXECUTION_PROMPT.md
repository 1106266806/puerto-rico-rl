PLEASE IMPLEMENT THIS PLAN:
# F21：18 小时长期 PPO 实验——含核心代码的执行规格

本计划完整替代上一版 F21 计划。面向后续使用的 Sol Extra High 执行者：实验参数、调度顺序、恢复规则、统计门槛已固定；未覆盖的语义问题保存证据并交接，不现场重新设计实验。

以下代码分为**可直接实现的纯函数**和**固定调用顺序的流程骨架**。流程骨架中的辅助函数必须按对应契约实现，不能用空实现、始终返回 PASS 或跳过校验替代。

## 1. 固定协议、模块边界与预算

### 1.1 实验常量

```python
PROTOCOL = "stage_f21_role_exploration_v1"

PARENT_GLOBAL_STEPS = 1_300_000
TARGET_SAMPLES = 1_048_576

ROLLOUT_STEPS = 512
NUM_ENVS = 4
SAMPLES_PER_UPDATE = ROLLOUT_STEPS * NUM_ENVS
UPDATES_PER_RUN = TARGET_SAMPLES // SAMPLES_PER_UPDATE

SEGMENT_UPDATES = 32
SEGMENT_SAMPLES = SEGMENT_UPDATES * SAMPLES_PER_UPDATE

PILOT_SAMPLES = 16_384
PILOT_UPDATES = PILOT_SAMPLES // SAMPLES_PER_UPDATE

RUN_IDS = ("r0A", "r0B", "r1A", "r1B", "r2A", "r2B")
WAVES = (
    ("r0A", "r0B", "r1A", "r1B"),
    ("r2A", "r2B"),
)
MILESTONES = (
    TARGET_SAMPLES // 4,
    TARGET_SAMPLES // 2,
    TARGET_SAMPLES,
)

TOTAL_SECONDS = 18 * 3600
FINALIZATION_SECONDS = 3600
MAX_UNIT_SECONDS = 15 * 60
SAFETY_FACTOR = 1.25

BOOTSTRAP_REPETITIONS = 10_000
BOOTSTRAP_SEED = 20020

assert SAMPLES_PER_UPDATE == 2048
assert UPDATES_PER_RUN == 512
assert TARGET_SAMPLES % SEGMENT_SAMPLES == 0
assert len(RUN_IDS) * TARGET_SAMPLES == 6_291_456
assert MILESTONES == (262_144, 524_288, 1_048_576)
```

固定实验：

- A：D0 权重及 Adam，继续标准 PPO。
- B：相同起点，只增加 F20 已实现的早期角色熵。
- 三个训练重复，A/B 配对。
- 奖励、网络、课程、对手、学习率及其他 PPO 参数全部沿用冻结配置。
- CPU，正式调度配置固定四个工作进程上限，每进程一个 Torch 线程。
- 仅训练终点评开发集；N/4、N/2 只保存 checkpoint。
- 完整留出保留 96 seeds、13 组合、四座位、六模型及 D0。
- 生产和角色行为只作解释，不进入奖励和成功门槛。
- D0 保持冠军。

**不要修改基础 PPO 配置中的 `total_env_steps`。** 当前 `load_checkpoint()` 要求配置与 D0 完全一致；F21 的新增训练目标由上述协议常量及 manifest 管理。

### 1.2 文件与复用边界

新增：

```text
scripts/stage_f21.py
scripts/train_stage_f21.py
scripts/evaluate_stage_f21.py
```

另建 F21 配置、测试和文档。正式规则引擎、基础 trainer、正式 schema、F20 文件及历史产物保持不变。

允许直接复用：

```python
from scripts.stage_f20 import (
    F20PPOUpdater,
    RoleSidecar,
    update_extra,
    balanced_assignments,
    focal_policy_map,
    crossed_paired_ci,
    evidence_label,
    snapshot_opponents,
    restore_opponents,
    progression_intersects,
)
```

其中 `update_extra()` 传入 F21 的 `TARGET_SAMPLES`。不重新实现 PPO 损失，不改变额外熵的归一化：

```python
# 此处展示已确定语义，实际复用 F20 updater。
role_entropy = (
    distribution.entropy() * role_flags.float()
).mean()

loss = original_ppo_loss - extra_coefficient * role_entropy
```

这里按**整个 minibatch**取均值，不能改成仅在角色样本上取均值。

禁止复用 F20 的：

- 正式调度入口；
- 带固定 F20 路径的运行时构造；
- 固定 12 小时的预算函数；
- 固定旧开发集数量的任务生成器；
- 写入 `stage_f20_state` 的 checkpoint 包装。

### 1.3 18 小时预算函数

新运行目录：

```text
runs/ppo_baseline/stage_f21_role_exploration/
```

实施开始时首次创建 manifest，包含：

```python
{
    "protocol": PROTOCOL,
    "started_at": started_at_unix,
    "deadline_at": started_at_unix + TOTAL_SECONDS,
    "target_samples": TARGET_SAMPLES,
    "workers": 4,
    "torch_threads": 1,
}
```

已有 manifest 必须读取并验证，不能覆盖或重置。父进程持有运行目录的独占锁，禁止两个 `all` 控制器同时操作同一实验。

预算使用完整任务耗时，不再限制留出只能占 2.5 小时：

```python
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class FrozenBudget:
    train_finish: float
    dev_finish: float
    holdout_finish: float
    deadline: float
    estimated_train_seconds: float
    estimated_dev_seconds: float
    estimated_holdout_seconds: float


def freeze_budget(
    *,
    started_at: float,
    now: float,
    pilot_cycle_seconds: float,
    dev_seconds: float,
    holdout_seconds: float,
) -> FrozenBudget | None:
    values = (
        started_at, now, pilot_cycle_seconds,
        dev_seconds, holdout_seconds,
    )
    if not all(math.isfinite(x) for x in values):
        raise ValueError("nonfinite timing input")
    if now < started_at:
        raise ValueError("clock precedes manifest start")
    if min(pilot_cycle_seconds, dev_seconds, holdout_seconds) <= 0:
        raise ValueError("invalid pilot timing")

    deadline = started_at + TOTAL_SECONDS
    holdout_finish = deadline - FINALIZATION_SECONDS
    dev_finish = holdout_finish - SAFETY_FACTOR * holdout_seconds
    train_finish = dev_finish - SAFETY_FACTOR * dev_seconds
    train_seconds = (
        pilot_cycle_seconds * TARGET_SAMPLES / PILOT_SAMPLES
    )

    if now + SAFETY_FACTOR * train_seconds > train_finish:
        return None

    return FrozenBudget(
        train_finish=train_finish,
        dev_finish=dev_finish,
        holdout_finish=holdout_finish,
        deadline=deadline,
        estimated_train_seconds=train_seconds,
        estimated_dev_seconds=dev_seconds,
        estimated_holdout_seconds=holdout_seconds,
    )
```

按 F20 实测，六路正式训练约 6.67 小时，终点开发约 0.59 小时，留出约 4.70 小时；计算合计约 11.96 小时，乘 1.25 后约 14.95 小时。

本轮仍须用 F21 pilot 实测重新验证。预算不足返回 `BUDGET_INSUFFICIENT`，**不降低 N、不减少评测、不追加时间**。各阶段提前完成即进入下一阶段，不等待固定时点。

---

## 2. G0–G1：输入、种子、身份和事务式 checkpoint

### 2.1 G0 输入冻结

从 `5738252` 开发历史创建或继续：

```text
codex/stage-f21-18h-long-ppo
```

核对 D0、基础 PPO 配置、F4 课程、对手注册表、F19 integrity、F20 源码和 pilot 证据。所有输入保存路径、SHA-256 和验证结果；缺失或不符即停止。

种子规格：

```python
SEED_STRIDE = 1_000_003

SEED_SPECS = (
    [(f"TRAIN_r{i}", TARGET_SAMPLES + 4, SEED_STRIDE)
     for i in range(3)]
    + [(f"PILOT_TRAIN_r{i}", PILOT_SAMPLES + 4, SEED_STRIDE)
       for i in range(3)]
    + [
        ("PILOT_EVAL", 6, 1),
        ("DEV", 12, 1),
        ("HOLDOUT", 96, 1),
        ("REPLAY", 16, 1),
    ]
)
```

候选从 `220_000_000` 逐整数扫描，每个命名空间最多尝试 10,000 个。使用 F20 的精确有界等差数列相交函数，但不能复用其固定为旧最大样本档的规格列表。

历史排除必须加入 F20 pilot、实际执行的仪器用例，以及有 checkpoint/log 上界证据的训练公式。仅预留未使用的命名空间单独标注，不能当成实际使用记录。

每个训练 episode 满足：

```python
game_seed = namespace_base + SEED_STRIDE * episode_id
0 <= episode_id < namespace_count
```

在 F21 局部 collector 包装中，于启动新 episode **之前**检查上界；同时验证完成的 episode 至少贡献一个 learner 样本。越界或零贡献破坏上界依据时停止，不能现场扩充种子空间。

### 2.2 恢复身份与 READY 校验

```python
from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class RecoveryIdentity:
    protocol: str
    run_kind: str                 # PILOT / FORMAL / INSTRUMENT
    run_id: str
    arm: str
    replicate: int
    target_samples: int          # pilot=16384；formal=1048576
    schedule_target_samples: int # pilot/formal 均为1048576
    training_seed: int
    started_at: float
    deadline_at: float
    source_manifest_hash: str
    input_manifest_hash: str
    seed_manifest_hash: str
    plan_hash: str
```

`INSTRUMENT` 不能恢复进 PILOT 或 FORMAL。pilot 使用独立的冻结 pilot 规格哈希，不能填空串冒充正式计划。

所有正式入口及 worker 调用同一个 READY 校验器：

```python
def validate_ready(ready: dict, expected: dict) -> None:
    if ready.get("status") != "PASS":
        raise ValueError("READY is not PASS")
    if ready.get("all_g1_pass") is not True:
        raise ValueError("G1 is not PASS")
    if ready.get("missing") != []:
        raise ValueError("READY contains missing requirements")

    for key in (
        "protocol", "target_samples",
        "started_at", "deadline_at",
        "source_manifest_hash", "input_manifest_hash",
        "seed_manifest_hash", "frozen_plan_hash",
    ):
        if ready.get(key) != expected[key]:
            raise ValueError(f"READY identity mismatch: {key}")
```

`expected` 必须从实际文件重新计算，不能从 READY 自身复制。

源码身份覆盖 F21 执行代码、复用的 F20 工具、实际使用的 `src/puerto_rico` 源码、配置、依赖声明及运行时版本。报告文件不进入执行源码指纹。首次训练前和每次进程恢复重新核验。

### 2.3 恢复顺序

```python
def restore_runtime(context, committed_checkpoint):
    # 1. 文件哈希、F21 身份和计数校验。
    payload = preview_and_validate_checkpoint(
        committed_checkpoint,
        expected_identity=context.identity,
        expected_config=context.ppo_config,
    )

    # 2. 创建并严格加载模型、Adam；复用核心 load_checkpoint。
    model, optimizer = build_model_and_optimizer(context)
    load_strict_core_payload(
        committed_checkpoint, model, optimizer, context.ppo_config
    )

    # 3. 冻结对手及 F4 环境/课程恢复。
    frozen = load_frozen_opponents(context)
    saved = payload["stage_f21_state"]
    collector = build_f4_collector(
        context=context,
        model=model,
        frozen=frozen,
        saved_state=saved["collector_state"],
    )
    restore_opponents(collector, saved["opponents"])
    updater = F20PPOUpdater(model, context.ppo_config, optimizer)

    # 4. 所有可能消耗 RNG 的构造完成之后，再恢复 RNG。
    restore_f4_rng_state(
        saved["collector_state"]["rng_state"],
        collector.lanes,
    )

    return assemble_runtime(
        context, model, optimizer, collector, updater, saved
    )
```

`build_f4_collector()` 沿用 F20 已验证的参数映射：`episode_cursor`、distribution、health、sample-weighted scheduler、stage state、对手注册表和哈希，`learner_seat_formula="episode_id_mod_4"`。

基础 `save_checkpoint()` 没有替 F21 保存完整 RNG；必须保存 `collector.state_snapshot()` 和活动对手快照。不得省略。

### 2.4 唯一提交标记

为避免 `latest.pt` 与外部进度在崩溃时互相矛盾，F21 使用：

```text
checkpoints/update_000001.pt
checkpoints/update_000002.pt
latest.json
progress.json
```

- 每次新 checkpoint 写到新的 generation 文件。
- **`latest.json` 是唯一提交标记**，指向当前及上一有效 generation，包含文件哈希、身份哈希、样本数和 update 数。
- `progress.json` 是可重建的展示文件，不能作为训练完成证据。
- 普通 generation 只保留当前、上一有效版本；三个里程碑单独保留。清理仅针对本轮生成且路径验证通过的旧文件，不能清理整个运行目录。
- 指针未引用的文件属于未提交产物，不能自动晋升为有效 checkpoint。

原子写入基础函数：

```python
import os
from pathlib import Path


def atomic_bytes(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
```

checkpoint 提交顺序固定：

```python
def commit_update(store, payload, receipt, unit_deadline):
    generation = store.generation_path(receipt.update_count)
    if generation.exists():
        store.reject_or_quarantine_uncommitted_generation(generation)

    temporary = generation.with_suffix(".pt.tmp")
    torch.save(payload, temporary)
    fsync_file(temporary)

    restored = torch.load(
        temporary, map_location="cpu", weights_only=False
    )
    validate_checkpoint_readback(payload, restored)
    checkpoint_hash = sha256_file(temporary)

    check_deadline(unit_deadline)
    os.replace(temporary, generation)

    # 以下函数原子写入 latest.json；这是提交点。
    check_deadline(unit_deadline)
    store.commit_pointer(
        generation=generation,
        sha256=checkpoint_hash,
        receipt=receipt,
    )

    # 都是提交之后的派生操作，崩溃后可以补齐。
    store.ensure_required_milestone()
    store.rebuild_progress()
```

辅助函数必须满足：

| 函数 | 必须保证 |
|---|---|
| `validate_checkpoint_readback` | 身份、模型、Adam、环境/对手/课程/RNG、计数和遥测一致；参数有限 |
| `commit_pointer` | 保存当前及上一有效记录；相同 update 不允许提交不同内容 |
| `ensure_required_milestone` | 仅从同样本数的已提交 checkpoint 补建；已有文件必须哈希一致 |
| `rebuild_progress` | 只读取已提交 checkpoint；旧进度领先时报告并修正，不能当成真实训练量 |
| `reject_or_quarantine_uncommitted_generation` | 保留异常证据；不把未提交文件当成功，不影响已提交指针 |

已提交 checkpoint 损坏或哈希不符时为 INVALID，不能静默退回上一版本。

---

## 3. G2–G3：pilot、单次更新和父进程调度

### 3.1 Pilot 与 READY

固定六个 D0 克隆，每个 16,384 样本、8 次 update，两波执行。固定评测 r0A/r0B pilot 终点，624 局、156 分片。

记录每次 update 的：

```text
加载/恢复耗时
rollout 耗时
PPO update 耗时
checkpoint 校验/提交耗时
总活动耗时
新增角色样本、完成对局数、累计 learner 样本
```

训练校准取：

1. 两波真实完整墙钟之和；
2. 每波固定加载/收尾开销，加 `8 × 各运行最后四次 update 平均耗时的最大值`，再对两波求和；

二者较大值。update 耗时包含采样、优化和持久化。

评测按总墙钟与逐组合外推取较大值。恢复后的计时必须包含此前活动区间和恢复成本，不能以缓存命中的几秒冒充完整 pilot。

源码在 pilot 前冻结。pilot 后只生成预算证明、完整任务清单及 READY，不再修改执行代码。

### 3.2 每次 update 的核心顺序

```python
def execute_one_update(runtime, lease, store):
    """
    lease 由父进程签发，固定本次 from/to 样本及截止时间。
    异常后必须退出当前 worker，不继续使用部分更新过的内存。
    """
    before = runtime.added_samples
    if lease.from_samples != before:
        raise ValueError("stale update lease")
    if lease.to_samples != before + SAMPLES_PER_UPDATE:
        raise ValueError("wrong update size")
    if lease.to_samples > runtime.target_samples:
        raise ValueError("update exceeds target")

    check_deadline(lease.deadline_at)

    sidecar = RoleSidecar(ROLLOUT_STEPS, NUM_ENVS)
    runtime.collector.sample_hook = sidecar.hook

    rollout_started = time.perf_counter()
    with decision_deadline(
        runtime.collector, lease.deadline_at
    ):
        buffer, rollout_metrics = runtime.collector.collect()

    # 必须已退出临时期限封装，才允许保存环境。
    rollout_seconds = time.perf_counter() - rollout_started
    flags = sidecar.verify(buffer)

    if buffer.flattened()["actions"].shape != (2048,):
        raise ValueError("formal rollout shape mismatch")
    if flags.shape != (2048,):
        raise ValueError("role sidecar shape mismatch")

    extra = update_extra(
        runtime.arm, before, TARGET_SAMPLES
    )

    update_started = time.perf_counter()
    update_metrics = runtime.updater.update(
        buffer,
        flags,
        extra,
        deadline_at=lease.deadline_at,
    )
    update_seconds = time.perf_counter() - update_started

    validate_finite_model_optimizer_and_metrics(
        runtime, rollout_metrics, update_metrics
    )
    validate_episode_budget_and_sample_accounting(runtime)

    after = before + SAMPLES_PER_UPDATE
    added_updates = after // SAMPLES_PER_UPDATE

    payload = make_f21_payload(
        runtime,
        added_samples=after,
        added_updates=added_updates,
        global_steps=PARENT_GLOBAL_STEPS + after,
        global_updates=runtime.parent_update_count + added_updates,
        role_samples_increment=int(flags.sum()),
        rollout_seconds_increment=rollout_seconds,
        update_seconds_increment=update_seconds,
        rollout_metrics=rollout_metrics,
        update_metrics=update_metrics,
    )

    receipt = make_update_receipt(
        lease=lease,
        added_samples=after,
        update_count=added_updates,
    )
    commit_update(store, payload, receipt, lease.deadline_at)

    # 提交成功后才推进内存中的“已提交计数”。
    runtime.accept_committed_payload(payload)
    return store.compact_acknowledgement()
```

期限封装：

- 检查实际玩家决策边界；PPO updater 检查 minibatch 边界。
- 不调用额外 `act()`、RNG 或 `step()`。
- 不进入持久化环境；快照前必须撤销。
- 封装开启／关闭时的动作、收益、RNG 和下一次恢复更新必须相同。

出现超时、数值异常或存储失败，worker 退出；不能在已经部分更新的 Adam 上继续调用下一次 update。

### 3.3 训练调度与工作单元

**工作单元是一整次 update，训练段只是公平屏障。**

父进程为每个运行签发一条 lease，worker 完成并提交后返回 ACK，父进程才允许该运行进行下一次 update。worker 可以在一个训练段内常驻，避免每次重新加载模型。

```python
@dataclass(frozen=True)
class UpdateLease:
    task_id: str
    run_id: str
    from_samples: int
    to_samples: int
    dispatched_at: float
    deadline_at: float


def make_update_lease(run_id, committed_samples, phase_finish, now):
    if now >= phase_finish:
        raise TimeoutError("training phase closed")

    next_samples = committed_samples + SAMPLES_PER_UPDATE
    return UpdateLease(
        task_id=f"train/{run_id}/{next_samples:09d}",
        run_id=run_id,
        from_samples=committed_samples,
        to_samples=next_samples,
        dispatched_at=now,
        deadline_at=min(now + MAX_UNIT_SECONDS, phase_finish),
    )
```

公平屏障：

```python
def train_all_runs(context, supervisor):
    for segment_end in range(
        SEGMENT_SAMPLES,
        TARGET_SAMPLES + 1,
        SEGMENT_SAMPLES,
    ):
        if context.journal.segment_is_committed(segment_end):
            context.validate_committed_segment(segment_end)
            continue

        for wave in WAVES:
            supervisor.run_training_wave(
                run_ids=wave,
                until_samples=segment_end,
                phase_finish=context.budget.train_finish,
            )

        actual = {
            run_id: context.store(run_id).committed_samples()
            for run_id in RUN_IDS
        }
        if any(value != segment_end for value in actual.values()):
            raise ValueError(f"segment barrier mismatch: {actual}")

        context.journal.commit_segment(segment_end, actual)

    context.validate_final_sample_floors()
    context.freeze_endpoint_model_hashes()
```

恢复时，checkpoint 指针比屏障日志更权威：

- 屏障日志缺失，但六运行都正好达到该屏障：验证后补建日志。
- 当前屏障只有部分运行完成：只补落后运行。
- 某运行越过尚未完整的屏障：协议冲突，停止；不能以 `>=` 忽略。
- ACK 丢失但 checkpoint 已提交：读取指针确认，不重复 update。

父进程监控核心：

```python
def inspect_worker(worker, task, clock, store):
    if worker.has_ack():
        ack = worker.read_ack()
        store.validate_ack_against_committed_pointer(ack)
        return "COMMITTED"

    if store.task_is_committed(task.task_id):
        # worker 在提交后、ACK 前中断。
        store.validate_committed_task(task)
        return "COMMITTED"

    if clock.now() >= task.deadline_at:
        worker.terminate_and_join()
        return "TIMEOUT"

    if not worker.is_alive():
        return "WORKER_EXIT"

    return "RUNNING"
```

补充规则：

- 只终止父进程自己创建并登记的 worker。
- `terminate()` 后有界等待；未退出再对该 worker 使用 `kill()`，随后回收。
- 不使用退出时可能无限等待任务的 executor 包装来代替回收逻辑。
- 语义异常、NaN、非法动作和身份错误不重试。
- 正常绝对期限到达记 INCOMPLETE。
- 单个 update 已耗时 15 分钟但阶段尚未结束：保存 `UNIT_TIMEOUT` 证据并交接，不无限重跑。
- 已明确确认的外部中断，身份和最后提交完整时允许自动恢复一次。训练按运行记录额度；评测按 split 记录额度，均跨控制器重启持久化。第二次停止交接。
- 无法确认中断原因时，不把未知故障自动归类为可重试中断。

---

## 4. G4：任务生成、整局评测和统计代码

### 4.1 固定任务数量

```python
EVAL_SPECS = {
    "PILOT_EVAL": {
        "candidates": ("r0A", "r0B"),
        "seed_count": 6,
        "samples": PILOT_SAMPLES,
    },
    "DEV": {
        "candidates": ("D0",) + RUN_IDS,
        "seed_count": 12,
        "samples": TARGET_SAMPLES,
    },
    "HOLDOUT": {
        "candidates": ("D0",) + RUN_IDS,
        "seed_count": 96,
        "samples": TARGET_SAMPLES,
    },
}

EXPECTED_SHARDS = {
    "PILOT_EVAL": 156,
    "DEV": 1092,
    "HOLDOUT": 8736,
}
EXPECTED_GAMES = {
    split: count * 4
    for split, count in EXPECTED_SHARDS.items()
}

assert EXPECTED_GAMES == {
    "PILOT_EVAL": 624,
    "DEV": 4368,
    "HOLDOUT": 34944,
}
assert EXPECTED_GAMES["DEV"] + EXPECTED_GAMES["HOLDOUT"] == 39312
```

分片身份：

```python
@dataclass(frozen=True)
class ShardKey:
    split: str
    candidate_id: str
    checkpoint_samples: int  # D0 固定为0
    protocol: str
    seed_index: int
    seed: int
```

四个座位属于同一原子分片；行键为 `ShardKey + focal_seat`。

每个 split 生成任务后，检查任务总数、键唯一性、每个组合/模型/seed 的四座位覆盖。DEV 只有终点任务，不生成 N/4、N/2 对局。

### 4.2 评测 worker 骨架

```python
def execute_eval_shard(context, task, lease):
    validate_model_and_opponent_identity(context, task)

    # 缓存键必须带 checkpoint SHA，不能只按文件路径缓存。
    policies = context.policy_cache.get(
        checkpoint_path=task.checkpoint_path,
        checkpoint_sha256=task.checkpoint_sha256,
    )

    assignments = balanced_assignments(
        context.protocol_templates[task.key.protocol],
        task.key.seed_index,
    )

    rows = []
    for focal, labels in enumerate(assignments):
        check_deadline(lease.deadline_at)

        result = play_f21_game(
            seed=task.key.seed,
            permutation_index=focal,
            focal=focal,
            labels=labels,
            policies=policies,
            deadline_at=lease.deadline_at,
        )
        rows.append(make_eval_row(task, focal, labels, result))

    validate_complete_shard(rows, task, context)
    atomic_commit_eval_shard(task.output_path, rows, task.identity)

    # 留出执行期间不向控制器返回排名、首位率或其他效果。
    return {
        "task_id": task.task_id,
        "status": "COMMITTED",
        "rows": 4,
        "path": str(task.output_path),
        "sha256": sha256_file(task.output_path),
        "seconds": lease.elapsed_seconds(),
    }
```

`play_f21_game()` 使用与现有 crossplay 一致的初始化、策略构造和推进顺序：

```python
while not env.done:
    check_deadline(deadline_at)

    actor = env.agent_selection
    decision = env.state.pending_decision
    observation = env.observe(actor)
    mask = env.action_mask(actor)

    if decision is None or not mask.any():
        raise ValueError("invalid evaluation decision")

    # 只读公开诊断；不调用 act、RNG、step，不修改 observation。
    before = trace.public_before(
        env, focal, actor, decision, observation, mask
    )

    action = policies_by_seat[actor].act(
        observation, decision, mask
    )
    if not 0 <= action < len(mask) or not mask[action]:
        raise ValueError("illegal evaluation action")

    event_start = len(env.state.events)
    env.step(action)

    trace.public_after(
        before=before,
        action=action,
        new_events=env.state.events[event_start:],
    )
```

事件字段访问采用仓库真实事件接口适配；不能另写一套生产、贸易、Factory 或装船规则。

`validate_complete_shard()` 不仅检查有四行，还要验证：

- focal 集合恰为 `{0,1,2,3}`；
- 行身份、模型、源码、对手及相对顺序全部匹配；
- `permutation_index == focal`；
- 四局均真实终局，排名、首位率、终局摘要和数值有限；
- 未出现重复行键；
- 终局摘要含可复核 digest；
- 原始分片与预期任务一一对应。

少行、损坏或身份不符的已提交分片为异常，不能删掉后当作普通缺失悄悄重跑。中断留下的未提交临时文件可按原任务重跑。

### 4.3 配对统计

留出数据先完整验证，再装入固定数组：

```python
# 模型顺序：
# D0, r0A, r0B, r1A, r1B, r2A, r2B
expected_shape = (7, 13, 96, 4)

if ranks.shape != expected_shape:
    raise ValueError("wrong holdout tensor shape")
if first_place.shape != expected_shape:
    raise ValueError("wrong first-place tensor shape")
if not np.isfinite(ranks).all():
    raise ValueError("missing/nonfinite ranks")
if not np.isfinite(first_place).all():
    raise ValueError("missing/nonfinite first-place values")

comparisons = {
    "B_minus_A": ((1, 3, 5), (2, 4, 6)),
    "A_minus_D0": ((0, 0, 0), (1, 3, 5)),
    "B_minus_D0": ((0, 0, 0), (2, 4, 6)),
}

rank_gains = {}
first_gains = {}

for name, (baseline_indices, candidate_indices) in comparisons.items():
    rank_gains[name] = np.stack([
        (ranks[b] - ranks[c]).mean(axis=-1)
        for b, c in zip(
            baseline_indices, candidate_indices, strict=True
        )
    ])
    first_gains[name] = np.stack([
        (first_place[c] - first_place[b]).mean(axis=-1)
        for b, c in zip(
            baseline_indices, candidate_indices, strict=True
        )
    ])

    assert rank_gains[name].shape == (3, 13, 96)
    assert first_gains[name].shape == (3, 13, 96)
```

随后复用 `crossed_paired_ci()`：

- 输入轴依次为训练重复、组合、原始 seed；
- 10,000 次；
- seed 固定 `20020`；
- 每项比较使用相同重采样安排；
- 四座位已经在配对差中取均值；
- 不将 D0 的三次引用计成三个独立训练结果。

开发集只有 12 seeds，**不能传入要求 96 seeds 的留出统计函数**。开发只作终点描述，不改变继续留出的决定。

主要门槛：

```python
def supported_primary(stat):
    point, (low, high) = stat
    return point >= 0.10 and low > 0.0


def retained_control(rank_stat, first_stat):
    return (
        rank_stat[1][0] >= -0.10
        and first_stat[1][0] >= -0.03
    )
```

固定构造：

- `ba_primary`：B−A 在 M7–M12 通过 `supported_primary`。
- `bd_primary`：B−D0 在同组通过。
- `ad_primary`：A−D0 在同组通过。
- `b_consistency`：三个重复中至少两个 B−A >0，且全部 ≥−0.10。
- `b_retention`：B−A 与 B−D0 在 M1/M2/M3/M4/M13 全通过非劣；每个混合组合的 B−D0 点估计 ≥−0.10；B−D0 的 13 组合宏平均区间下界 ≥0。
- `a_retention`：A−D0 的同类控制非劣、逐混合点估计及宏平均门槛。

使用已有 `evidence_label()`，不另写文字规则覆盖代码输出。完整性未通过时不得计算“正式成功”标签。

---

## 5. G0–G5 验收、夜间停机与归档

### 5.1 必须新增的测试与断言

| 测试 | 核心断言 |
|---|---|
| 正式 rollout | 恰有 2,048 样本，sidecar 顺序一致，不能走 G1 的短 rollout |
| A 等价 | 同模型、Adam、buffer、RNG 下，与原 PPO 的更新精确一致 |
| B 恢复 | 完整 rollout/update 跨进程恢复后的模型、Adam、环境、对手、课程及 RNG 一致 |
| 退火边界 | `update_extra("B", 409*2048, 1048576) == 0`；前一个 rollout 按原公式计算 |
| READY 拒绝 | 改任一哈希、目标、起点、截止、运行身份，均在加载权重前失败 |
| 提交点故障注入 | 在临时文件写完、generation 落盘、指针提交、里程碑、进度写入之间分别中断 |
| 未提交产物 | generation 存在但未被指针引用，不增加样本 |
| 已提交损坏 | 指针指向的文件损坏时 INVALID，不自动回退 |
| 样本屏障 | 六运行不齐不能进入下一段；恢复只补当前缺口 |
| 单元期限 | 整段允许超过 15 分钟；单次 update／四座位分片不允许超过 |
| 进程回收 | 卡住的自有 worker 能被终止并回收，测试本身有硬截止 |
| 恢复额度 | 控制器重启后不会重置自动恢复次数 |
| 分片完整性 | 少行、重复键、旧模型、错顺序、非终局均拒绝 |
| 轨迹一致 | 追踪开关与原 crossplay 的动作序列、终局、收益及 RNG 一致 |
| 信息边界 | 改隐藏牌堆／对手秘密 VP，不改变当前公开诊断特征 |
| 配对与标签 | 同模型零差、符号方向、三重复、D0 复用、全部分类边界 |
| 固定数量 | DEV 4,368、HOLDOUT 34,944，只有终点开发任务 |
| 小型端到端 | 初始化→更新→中断恢复→分片→汇总；产物标 INSTRUMENT，不能进入正式清单 |

仪器测试可以使用合成计数检查退火边界，但必须处于独立 INSTRUMENT 身份；不能用伪造计数生成正式模型。

### 5.2 统一入口顺序

```python
def run_all(root):
    with exclusive_controller_lock(root):
        context = open_or_create_manifest(root)  # 不重置时钟
        result = None
        try:
            run_g0(context)
            run_g1_and_freeze_sources(context)

            pilot = run_or_restore_pilot(context)
            budget = freeze_or_restore_budget(context, pilot)
            if budget is None:
                result = budget_insufficient_result()
            else:
                validate_or_create_ready(context)
                train_all_runs(context, make_supervisor(context))
                run_complete_dev(context)
                freeze_and_validate_endpoints(context)
                run_complete_holdout(context)

                run_g5_validation(context)
                result = summarize_complete_experiment(context)

        except ProtocolViolation as error:
            result = invalid_result(error)
        except PhaseDeadlineReached as error:
            result = incomplete_result(error)
        except NeedsHandoff as error:
            result = handoff_result(error)

        finally:
            stop_and_join_owned_workers(context)
            reconcile_committed_artifacts(context)
            persist_status_and_missing(context, result)
            persist_timing_ledger(context)

        return result
```

预算停止、异常或时间不足也必须进入交付流程，保存 G0–G5 状态、缺失清单、真实时间和报告。不能因未训练而遗漏归档，也不能把完整性错误降级成普通缺失。

状态优先级固定：

```text
已确认协议/工程破坏 → INVALID
未正式训练且预算不满足 → BUDGET_INSUFFICIENT
必需训练/评测/验证未完成 → INCOMPLETE
全部验收通过 → COMPLETE

非 COMPLETE → learning_evidence_status = NOT_ASSESSED
始终 → promotion_status = NOT_AUTHORIZED
```

### 5.3 夜间执行纪律

- 源码冻结前仅修明确的实现错误；同一问题两次修复失败或机械调试累计超过 30 分钟，交接。
- 更新不等价、恢复分歧、身份／种子证据冲突，保存首个差异和最小复现。
- 源码冻结后不改算法、配置、门槛、样本或对手。
- NaN/Inf、非法动作、空 mask、信息泄露、协议破坏：停止派发，INVALID。
- 有限的低胜率、负效果和异常角色分布：继续冻结协议。
- 纯时间不足保留 N，标 INCOMPLETE，不借恢复延长 18 小时。
- 不自动调用其他模型或创建额外任务。
- 每分钟最多读取一次紧凑进度；不重复读取完整 checkpoint 或留出结果。

### 5.4 最终验证与 Git

G5 执行：

```powershell
python -m pytest -q --basetemp runs/f21_pytest_tmp -o cache_dir=runs/f21_pytest_cache
python -m ruff check src tests scripts validation
python -m ruff format --check scripts/stage_f21.py scripts/train_stage_f21.py scripts/evaluate_stage_f21.py tests/training/test_stage_f21_training.py tests/training/test_stage_f21_evaluation.py
python -m mypy src --cache-dir runs/f21_mypy_cache
python -m mypy scripts/stage_f21.py scripts/train_stage_f21.py scripts/evaluate_stage_f21.py --follow-imports=silent --cache-dir runs/f21_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
python scripts/validate_cross_process_replay.py --games 2 --seed 0
```

不得并行启动两个使用同一 `basetemp` 的 pytest。规则引擎不变，不重跑千局规则验收。

实施时完整归档本计划；预计 Prompt 46、Report 49，实际编号重新核对。报告必须包含：

- 各阶段起止 UTC／北京时间、实测秒数和本轮总墙钟；
- rollout、PPO update、checkpoint、开发、留出、验证／归档耗时；
- worker 累计活动秒数，与总墙钟分开；
- 六运行目标／实际样本、update、对局、角色样本和吞吐；
- 完整统计、逐重复结果、保留门槛、解释性覆盖及缺失；
- 哈希前后核验、验证命令、异常与恢复记录；
- `execution_status`、`learning_evidence_status`、`promotion_status`、`backup_status`；
- 分支、提交、远程同步情况和原有 33 个未跟踪文件状态。

仅暂存本轮相关文件。运行产物和权重保持忽略；正常 push 开发分支，网络失败重试一次，仍失败记录 `PUSH_PENDING`。不强推、不合并 main、不创建 Tag。

正式入口固定为：

```powershell
python scripts/train_stage_f21.py --mode all --workers 4
```

重启仍使用该入口。执行者不得重新 pilot、重新定 N、重置计时，或把已完成分片重复计入结果。
