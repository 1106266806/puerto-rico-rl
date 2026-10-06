# F27 第二执行窗口：完成工程验收并推进池比例对照——Sol 6.1 xhigh，10月7日11:00前交付

执行说明：用户以PLEASE IMPLEMENT THIS PLAN明确授权实施；下文保留规划阶段的“本次仅制定计划”原句，其不阻止本次执行。窗口0001、Prompt64、Report68不覆盖。

## 1. 当前状态、目标与时间

由 **GPT-6.1 Sol xhigh** 执行。继续现有 F27，不另开实验，不重置实验起点。

已核验：

- 当前分支：`codex/stage-f27-pool-ratio-retention`。
- 当前提交：`1026a37c3f90cc6c02cb623de8fcbd60166e7a77`。
- 第一窗口状态为 `ENGINEERING_CHECKPOINT`，已安全关闭。
- 最终25项定向测试通过，但**完整G1尚未通过**。
- pilot、正式训练、校准和评测实际完成量均为0。
- 正式源码、输入、种子、预算和READY尚未冻结。
- 受跟踪工作区干净，33个历史未跟踪文件保留。

本窗口目标是：**先完成最终源码的完整G1，再自动进入pilot、校准、正式训练和完整评测；时间不足则按完整提交单位安全暂停。**

截止按北京时间 **2026年10月7日11:00** 执行：

| 时间 | 要求 |
|---|---|
| 实际恢复时 | 追加新执行窗口，预计编号0002 |
| 最迟10:30 | 停止派发训练update和评测分片 |
| 10:45 | 全部训练、评测及验证计算结束 |
| 10:55 | 完成本地报告、提交及交付核验；不再启动网络推送 |
| 10:59 | watchdog最后有界回收 |
| 11:00前 | 所有本轮进程退出，锁释放，完成交付 |

正式评测采用更早的阶段截止，为G5预留时间，具体计算见第3节。提前完成立即交付。

本次仅制定计划，不创建窗口或启动计算。

## 2. 先完成必要修正，再完整验收

继续更新现有三个F27入口及其测试、执行说明：

```text
scripts/stage_f27.py
scripts/train_stage_f27.py
scripts/evaluate_stage_f27.py
```

不修改F20–F26冻结执行代码、规则引擎或H1接口，不重新实现PPO。

### 开始前核验与窗口恢复

重新核验Git、manifest、第一窗口closure、delivery receipt及登记进程。确认旧控制器、worker、验证进程和watchdog退出、锁不存在后，追加新窗口。

保留原manifest：

```python
PROTOCOL = "stage_f27_pool_ratio_retention_v1"
ORIGINAL_STARTED_AT = 1791280665.1549635
```

新窗口使用已有函数：

```python
from datetime import datetime
from zoneinfo import ZoneInfo

STOP_AT = datetime(
    2026, 10, 7, 11, 0,
    tzinfo=ZoneInfo("Asia/Shanghai"),
).timestamp()

window = execution_window(time.time(), STOP_AT)
# dispatch_stop_at = 10:30
# compute_finish_at = 10:45
# watchdog_reap_at = 10:59
```

在长测试开始前建立本地watchdog。工程修改期间与正式计算共用本次时间窗口，但不允许一边运行验收一边修改其源码。

### 本次必须补齐的工程项

1. **格式检查覆盖新增兼容插件。** 当前`validation_commands()`遗漏`tests/training/f27_legacy_web_compat.py`，将其加入G1/G5格式检查。
2. **最终验收预留。** 当前剩余预算只计算训练和评测，不包含完整G5；增加窗口级阶段时间安排，覆盖`all`和单独执行入口。
3. **控制器退出分类。** 当前watchdog会清理退出控制器的子进程，但非正常退出可能留下`RUNNING`且没有明确交接状态。补充受验证的正常阶段退出凭证；没有正常凭证的意外退出必须转为`NEEDS_HANDOFF`，不能随后自动重启。
4. **验收尝试隔离。** 源码或命令清单变化后，旧尝试和日志完整保留，新尝试使用独立编号。不得删除旧失败以“恢复”，也不得把多个不完整pytest结果拼成全量PASS。
5. **收尾幂等。** 已经COMPLETE且窗口闭合时，入口只核验已有交付，不创建新窗口、不重复计算。正常preflight完成到`all`启动之间允许明确的阶段交接，不误判为异常退出。

历史兼容插件只处理已经识别并鉴真的历史服务文件清单及历史测试时钟。**不得扩大成任意哈希放行、跳过失败测试或固定返回PASS。** 新出现失败先保存首个差异，判断是否属于真实问题。

### G1准入

最终源码固定后，完整执行：

- 全量pytest，显式加载现有两个兼容插件；不排除失败项。
- 全范围Ruff、F27源码及测试格式检查。
- `mypy src`及三个F27入口。
- compileall、10局随机整局、2seed跨进程replay。
- 既有真实两次update恢复、P20与F25 L等价、64局仪器重放及真实控制器回归。
- 新增窗口阶段截止、异常退出分类、正常交接、验收缓存隔离和COMPLETE重入测试。

仪器测试继续使用既有独立范围；不能提前使用新正式seed。旧25项PASS作为修复依据，不替代本次G1。

入口：

```powershell
python scripts/train_stage_f27.py --mode preflight --workers 4 --resume-paused --stop-at 2026-10-07T11:00:00+08:00
```

若为先建立监督而已经追加了0002窗口，随后preflight直接使用当前活动窗口，**不要重复传`--resume-paused`创建窗口**。

G1通过后冻结源码、输入及种子，逐项提交本轮修改，核验本地提交与冻结文件一致并保存`local_backup.json`，随后自动继续。GitHub失败只记`PUSH_PENDING`，不阻止计算。

## 3. 固定实验与夜间编排

### 科学设置不变

| 项目 | 固定设置 |
|---|---|
| 父模型 | 原F21 r0A，继承完整Adam |
| 父累计样本／update | 2,348,576／从checkpoint核验为1,153 |
| 学习率 | 两臂均0.000075 |
| 唯一实验差异 | P20池占比20%，P10池占比10% |
| 重复 | 两臂各三次 |
| 正式训练 | 每运行131,072样本／64 update |
| 正式总量 | 786,432样本／384 update |
| pilot | 六运行各16,384样本，共48 update |
| 校准 | 504分片／2,016局 |
| 正式评测 | 4,704分片／18,816局 |
| 资源 | CPU、最多4 worker，每worker一个Torch线程 |

父模型SHA：

```text
580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
```

两臂都从原父模型重新初始化，不继承F25终点或pilot权重。P0/P1/P2保持原r0A/r1A/r2A。D0保持冠军，不消费H1真人数据。

课程和更新继续使用现有实现：

```python
def curriculum(arm):
    p = POOL_SHARE[arm]
    return (
        {**{k: v * (1 - p) for k, v in OLD_TARGETS.items()},
         "FROZEN_POOL": p},
        {**{k: v * (1 - p) for k, v in OLD_FLOORS.items()},
         "FROZEN_POOL": 0.75 * p},
    )

metrics = updater.update(
    buffer,
    role_flags,
    0.0,
    deadline_at=lease.deadline_at,
)
```

终点P20池样本比例15%～25%，P10为7.5%～12.5%；非池样本内部原五组仍满足原floors。统计来自真实learner buffer，失败不追加采样修补。

### 完整预算与本窗口安排分开

完整pilot和504校准分片完成后，只冻结一次完整实验耗时估计：

```python
training_estimate = max(pilot_cycle_seconds * 8, 4445.598022)

evaluation_estimate = max(
    calibration_active_seconds * 4704 / 504,
    per_model_table_max_projection,
    14896.900481,
)
```

第二项继续按三个校准模型、逐桌六分片最大完整耗时，推广七模型×24seed÷4，并加实测启动收尾。缺可信receipt或活动时间不能冻结预算。

本窗口增加独立、不可变的`phase_schedule.json`，不改实验manifest和checkpoint恢复身份：

```python
def phase_schedule(window, g1_command_seconds):
    if not g1_command_seconds or any(
        not math.isfinite(x) or x <= 0
        for x in g1_command_seconds
    ):
        raise ValueError("missing completed G1 timing")

    g5_reserve = max(3600.0, 1.25 * sum(g1_command_seconds))
    evaluation_finish = window["compute_finish_at"] - g5_reserve

    return {
        "window_id": window["window_id"],
        "g5_reserve_seconds": g5_reserve,
        "evaluation_finish_at": evaluation_finish,
        "evaluation_dispatch_stop_at": evaluation_finish - 900,
        "validation_finish_at": window["compute_finish_at"],
    }
```

至少预留一小时，因此正式评测通常最迟 **09:45结束、09:30停止派发**；若实测G1更慢，进一步提前。该预留是规划余量，不是保证G5必然完成。

所有任务按当前阶段截止生成lease：

```python
def make_job(task, window, phase_finish, pause_requested):
    now = time.time()
    dispatch_stop = min(
        window["dispatch_stop_at"],
        phase_finish - 900,
    )
    if pause_requested or now >= dispatch_stop:
        return None

    deadline = min(
        now + 900,
        phase_finish,
        window["compute_finish_at"],
    )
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

正式评测截止后，未齐则安全暂停，不使用G5预留继续补游戏。若还处于pilot、校准或训练，可按训练窗口继续保存完整单位，最迟10:30停止派发。

执行顺序：

```text
完整G1 → 冻结与本地提交
→ 六运行pilot → 504校准分片 → 一次冻结完整预算
→ 六运行正式训练及公平屏障
→ 4,704正式评测分片
→ G5 → 完整统计 → 报告与交付
```

准入后启动：

```powershell
python scripts/train_stage_f27.py --mode all --workers 4
```

不要求整场实验必须装入本窗口才允许开始；窗口不足时保留进度。不得缩减样本、重复或评测数量以换取完成状态。

## 4. 恢复、统计与完成判定

### 提交和跨窗口恢复

- 每次完整2,048样本update提交；`latest.json`是训练唯一提交事实。
- 每65,536样本形成六运行公平屏障，只补当前屏障缺口。
- 每个评测任务四座位完整原子提交，绑定任务身份和文件SHA。
- 当前代、上一代及65,536／131,072里程碑保留；损坏提交停止，不回退。
- 完成波次、校准、历史屏障和receipt只核验，不重写耗时。
- 新窗口不重分seed、不改变任务ID、不重复已提交训练。
- 窗口结束或主动暂停为`PAUSED`；未完成工程准入为`ENGINEERING_CHECKPOINT`。
- 未知退出、损坏或身份冲突为`NEEDS_HANDOFF/INVALID`，不自动恢复。

新增回归要覆盖：第二窗口创建、旧窗口拒绝派发、旧lease拒绝重复提交、跨窗口update精确恢复、校准/评测中途恢复、G5命令边界暂停和进程回收。

### 完整统计

保持原28桌、七模型和24个新seed：

```python
COMPARISONS = {
    "P10_minus_P20": ((1, 3, 5), (2, 4, 6)),
    "P10_minus_PARENT": ((0, 0, 0), (2, 4, 6)),
    "P20_minus_PARENT": ((0, 0, 0), (1, 3, 5)),
}

rng = np.random.default_rng(27027)
rep_draws = rng.integers(0, 3, size=(10_000, 3))
seed_draws = rng.integers(0, 24, size=(10_000, 24))
```

全部4,704分片完整前，只读数量、完整性和耗时，不查看部分效果或中间模型强度。

`REDUCED_POOL_RETENTION_FOLLOWUP_CANDIDATE`须同时满足原门槛：

- P10−P20在22个非POOL桌排名改善≥0.10且区间下界>0。
- 至少两个重复改善>0，全部≥−0.10。
- P10−PARENT六POOL桌改善≥0.10且下界>0；P10−P20六POOL桌下界≥−0.10。
- 五控制桌及X01逐桌排名下界≥−0.10、第一组比例差下界≥−0.03。
- P10−PARENT全部28桌排名点估计≥−0.10，宏平均下界≥0。
- 训练、课程、恢复、完整评测和G5全部通过。

主指标通过但其余条件不足为`RETENTION_SIGNAL_WITH_TRADEOFFS`；主指标未通过为`NO_SUPPORTED_POOL_RATIO_REPAIR`。

**G5没有完成，即使评测齐全，也不能标COMPLETE或输出有效实验标签。** 保存进度，下窗口继续；所有非COMPLETE状态为`NOT_ASSESSED`。始终`promotion_status=NOT_AUTHORIZED`。

## 5. 安全收尾、归档与交付

独立watchdog覆盖工程验收、训练、评测、Git及验证子进程；记录PID、创建时间和所属控制器。只回收身份匹配进程，全部回收共享11:00总截止。不修改睡眠设置，不自动关机。

本次正常阶段交接与意外退出必须可区分：

```python
if controller_exited:
    cleanup_registered_children(shared_deadline=window["stop_at"])
    if verified_normal_phase_exit():
        preserve_completed_stage()
    elif verified_pause_or_final_exit():
        finalize_window_after_process_checks()
    else:
        record_needs_handoff("UNEXPECTED_CONTROLLER_EXIT")
```

以上辅助函数必须核验退出凭证、阶段状态、进程身份和磁盘提交，不能仅凭退出码0判正常。

报告骨架在计算期间准备，收尾时填入最终事实。**10:55后不再发起网络操作**，避免重复上次最后核验超过截止的问题。报告文件与Git内容核验允许规范化CRLF/LF，同时分别记录实际文件SHA和Git blob SHA。

实施时核对归档最大编号，预计：

- Prompt65：`STAGE_F27_WINDOW2_OVERNIGHT_RESUME_PROMPT`
- Report69：`STAGE_F27_POOL_RATIO_RETENTION_WINDOW2_REPORT`

旧Prompt64、Report68及第一窗口记录保留。报告包含：

- 两窗口总墙钟、本窗口活动时间、暂停间隔和worker累计时间。
- G1/G5实际结果及保留的失败尝试。
- pilot、504校准、六运行样本/update、4,704评测实际进度。
- 当前屏障、下一缺失任务、冻结哈希及完整预算。
- 完整统计或尚未评估的原因。
- 本地提交、远程状态、进程退出与锁释放证据。

只暂存本轮相关文件，源码冻结与窗口报告分别提交；保留33个历史未跟踪文件。普通push每次最多30秒、失败最多重试一次，仍失败记`PUSH_PENDING`。不改main、不建Tag、不自动晋级。

可设置本任务每30分钟静默续查，仅在阶段变化、失败、完成或需用户操作时通知；窗口关闭后暂停续查。监控不负责安全停机，也不授权后续自动续跑。

**本窗口成功标准：11:00前完成可核验的固定实验与交付，或安全保存明确的工程／计算进度。只有全部自有进程退出且锁释放，才能报告“已安全停止，可以合盖”。**
