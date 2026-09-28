# F24 v2：冻结模型课程对照——9月29日12:00前执行规格

本文件归档用户本轮授权的实际执行要求。实施者使用 Sol xhigh；本次完整替代旧F24的时间、运行身份和远程备份启动条件，其余科学参数沿用原F24冻结协议。

## 时间、身份和来源

- 协议：`stage_f24_frozen_pool_curriculum_v2`；目录：`runs/ppo_baseline/stage_f24_frozen_pool_curriculum_v2`。
- 首次实施前原子创建manifest；已有manifest只核验并恢复。绝对截止：北京时间2026年9月29日12:00；11:00停止评测活动，11:55完成G5计算，11:59开始最后进程回收。
- 不设旧9小时上限。实现、G1、Git、pilot、训练、评测、暂停和归档都计入同一时钟；暂停或重启不重置。
- 旧F24 v1的manifest、终止状态、种子清单、报告与产物保持原样；v2拒绝v1 checkpoint、READY和恢复身份。
- 父checkpoint：F21 v3正式r0A终点，SHA-256 `580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`，从其中严格继承权重和Adam；父global steps 2,348,576，父update从文件核验。
- 从已同步基线`d292e67`创建`codex/stage-f24-v2-noon-local-backup`。仅修改现有F24三个脚本及其测试、执行说明；F4/F20–F23、规则引擎、基础PPO不修改。

## 固定训练和评测

- 运行：`s0A/s0B/s1A/s1B/s2A/s2B`；三重复A/B配对；两波四路/两路，四个CPU worker各一个Torch线程。
- A使用原F4五组课程；B在原课程80%的基础上加入20%冻结r0A/r1A/r2A模型对手池。P0/P1/P2始终指原模型，不能随learner更新。两臂都用标准PPO，额外角色熵系数0。
- 每update固定512×4＝2,048样本。pilot六运行各16,384样本/8update，共98,304样本/48update。评测校准PARENT和pilot s0B×28桌×6seed＝336四座位分片。
- 正式每运行N仅从131,072与262,144样本中由完整pilot时间选择一次。每65,536样本建立六运行公平屏障；正式训练重新从父模型初始化，不继承pilot权重。N/2和N保存里程碑。
- B终点池样本须占15%–25%，非池样本中的旧五组须通过原floors。样本按learner buffer统计，失败不追加样本修补。
- 评测桌型为F4原13桌＋F23除D00外15桌，核验D00等于M3并只计一个任务。`PARENT,s0A,s0B,s1A,s1B,s2A,s2B`×28桌×24新seed×四座位＝4,704分片/18,816局。任务顺序：seed、桌型、模型。未完整前不读效果。
- 父D0仍是冠军；不自动晋级。不改变奖励、网络、基础PPO配置、规则、observation/action schema或统计门槛。

## 恢复、备份与预算

- 逐update checkpoint以`latest.json`为唯一提交事实。恢复按已提交指针核验文件哈希、身份、模型/Adam、collector、对手、课程及全部RNG；先补receipt、里程碑和progress再允许下一次update。已提交损坏即停止，不回退上一代，不把半update计数。
- 已提交公平屏障是连续前缀；旧屏障验证当时receipt与身份，当前游标可以进入下一段但不能越过其上界。六路到齐而屏障尚未写入时可验证后补建。已完成波次和校准只核验证据，不重跑也不重写实测活动时间。pilot时间未知则停止预算冻结。
- 历史种子按准确等差数列排除，增加旧F24 v1全部预留（实际未正式执行）空间；仪器base `960000041`、stride `1000003`、8196范围重复使用并明确记录。新正式种子从300000000逐整数扫描，每namespace至多10000次。
- 工程G1通过后冻结执行源码，逐文件暂存并创建本地Git提交；核验提交对象、执行文件均已跟踪、文件内容与提交一致，并记录本地提交ID。GitHub推送最多一次正常重试、每次有界；远程失败只记`PUSH_PENDING`并继续已授权计算，不降低其他验收。模型与运行产物不因Git提交而成为异地备份。
- 训练周期取实际两波墙钟与稳定update外推较大值。评测时间取完整校准墙钟×4704/336、逐桌最大任务时间外推、历史`13461.218173×4704/6144`三者最大值，安全系数1.25。训练截止在评测截止前预留完整评测及两个900秒排空窗口。预算不足`BUDGET_INSUFFICIENT`，不缩规模。

## 工程和交付门槛

- G1修复并验证：v2时钟、本地Git备份门槛、第一和第二公平屏障恢复、已完成波次不重写计时、完整校准与预算不重算、所有独立模式状态守卫、验证命令边界暂停，以及控制器异常退出后的watchdog回收。
- 原F24的五组collector轨迹等价、A/B标准PPO两次跨进程恢复、事务故障注入、四worker调度、64局整局重放继续保留。
- G1和G5各执行全量pytest、Ruff、格式、`mypy src`与三个F24入口、compileall、10局随机整局和两个seed跨进程replay；各用独立v2缓存，无失败排除。
- 900秒单元上限、300秒初始化上限、阶段前900秒停止派发。主动暂停等待在途完整提交并回收自有worker、保存状态、释放锁后才提示可合盖；PAUSED不自动唤醒。
- watchdog按PID和创建时间管理登记的自有进程；控制器早退也核查及回收子进程；11:59开始回收，所有等待共用至12:00的总期限。进程与锁未核验退出不能报安全合盖。
- 完整评测后用共同的10,000次交叉配对bootstrap，seed24024，比较B−A、B−PARENT、A−PARENT，六主桌`D01,D02,D03,H01,H02,H03`等权，保留原全部控制桌、重复与28桌门槛。24seed仅作探索性证据；非COMPLETE为NOT_ASSESSED，promotion始终NOT_AUTHORIZED。
- 当前任务可每30分钟静默续查，只在阶段变化、失败、完成或需操作时通知；监控不代替本地watchdog。
- 归档Prompt58和另编号Report62；报告实际时钟、worker时间、六运行、预算、数量、全部统计或缺失、哈希、G1/G5、Git和安全停止。未知耗时保留null，保留33个历史未跟踪文件，只暂存本轮文件；不合并main、不建Tag。

统一执行与恢复命令：`python scripts/train_stage_f24.py --mode all --workers 4`。提前完成即交付；时间或工程不足时安全停止并如实报告，不缩减科学要求。

## 本轮执行代码契约

时钟必须按本轮已有 manifest 的实际起点核验，不能从旧 v1 复制或在恢复时重新创建。绝对时间的定义为：

```python
SAFE_OFF_AT = datetime(2026, 9, 29, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
FINALIZATION_SECONDS = 3600
DRAIN_SECONDS = 900
UNIT_SECONDS = 900
STARTUP_SECONDS = 300

def initial_clock(started_at):
    if not math.isfinite(started_at) or started_at >= SAFE_OFF_AT - 3600:
        raise ValueError("insufficient execution window")
    return {
        "started_at": started_at,
        "deadline_at": SAFE_OFF_AT,
        "evaluation_finish_at": SAFE_OFF_AT - 3600,
        "validation_finish_at": SAFE_OFF_AT - 300,
        "watchdog_reap_at": SAFE_OFF_AT - 60,
        "safe_off_at": SAFE_OFF_AT,
    }
```

本地提交核验必须同时检查当前为开发分支、提交对象可读取、每个冻结执行文件已被 Git 跟踪、工作文件与提交一致。`git diff` 本身不会发现未跟踪文件，因此必须配合 `git ls-files --error-unmatch`。`local_backup.json`绑定完整commit ID与源码清单哈希。本地核验失败停止；远程推送失败最多正常重试一次，记`PUSH_PENDING`后继续已授权计算。模型及运行结果另行落盘，不能称已受Git备份。

公平屏障的纯边界函数必须验证六个固定运行、N档位、2,048样本倍数、历史屏障连续前缀，以及当前游标在最后完整屏障和下一屏障之间。历史屏障另核验当时六份receipt的哈希、协议和计划身份。当前已进入后续段，不要求游标仍等于旧屏障。六运行到齐而屏障文件缺失时核对receipt并补写一次。

已完成训练波次重入时，核验每次已提交更新的receipt及原始活动时间，不再次派发或用当前时刻重写墙钟。校准PASS重入只校验全部336分片、timing receipt和活动区间。pilot summary可从完整波次与校准证据重建；若计时来源不可信则停止预算冻结。预算、计划或READY已有部分产物时按保存决定补齐，不重新选择N。G1/G5验收缓存必须绑定完整源码身份、命令清单和退出码；验证边界的主动暂停应形成PAUSED，而非被误判为失败。

本轮继承父r0A的权重及Adam，父全局样本2,348,576，父update实际记录1,153。A使用原F4五组课程，B使用旧五组目标份额×0.8和冻结池目标0.20；旧五组floor×0.8、池floor0.15，池比例终点允许0.15至0.25。训练样本数来自learner buffer，P0/P1/P2始终为原r0A/r1A/r2A checkpoint。两臂的额外角色熵一律为0。旧v1已预留但未正式执行的训练、pilot和评测namespace继续保守排除，并按旧seed manifest与停止证据核验，不把预留说成已使用。

六个pilot克隆各8 update，四路/两路分波。校准为PARENT与pilot s0B，在28桌、6seed上执行336完整分片。一次性预算的核心公式：

```python
evaluation_estimate = max(
    calibration_wall_seconds * 4704 / 336,
    cell_max_projection_seconds,
    13461.218173 * 4704 / 6144,
)
train_finish = manifest["evaluation_finish_at"] - 900 - 1.25 * evaluation_estimate
for target in (131_072, 262_144):
    training_estimate = max(
        pilot_cycle_seconds * target / 16_384,
        23497.130078 * target / 1_048_576,
    )
    feasible = now + 1.25 * training_estimate + 900 <= train_finish
```

仅取通过判定的最高固定档，不足则`BUDGET_INSUFFICIENT`。正式六运行重新从父checkpoint开始，以65,536样本屏障配对推进；不继承pilot权重。末端课程floors失败不追加训练修补。评测原F4十三桌与F23十五新桌，共28桌；`D00`与`M3`先核验语义再只计一个。七模型、24共同新seed、四座位，严格4,704原子分片。全部完成前不读取部分效果。

统计先对同seed、同座位及对手顺序求配对差，再平均四座位；形状为三个训练重复×28桌×24seed。10,000次交叉配对bootstrap使用固定seed24024，重复索引和原始seed索引在所有指标和比较中共用。PARENT在三个对照里重复引用不增加独立训练重复。主桌固定`D01,D02,D03,H01,H02,H03`；输出B−A、B−PARENT、A−PARENT、逐重复、原M7–M12、专家集中桌、五控制桌及全部28桌。`POOL_CURRICULUM_FOLLOWUP_CANDIDATE`要求B−A和B−PARENT主改善均≥0.10且95%下界>0、至少两重复B−A>0且全重复≥−0.10、控制桌区间保留、B−PARENT各桌点估计≥−0.10及宏均值下界≥0。主改善存在但保留不足用`POOL_SIGNAL_WITH_RETENTION_GAPS`；仅A−PARENT符合主改善及保留用`STANDARD_CONTINUATION_SIGNAL_ONLY`；其余完整结果用`NO_SUPPORTED_IMPROVEMENT`。非COMPLETE均`NOT_ASSESSED`。

每单元派发前只读取一次时钟；在阶段完成前900秒停止新派发，已派发任务绝对期限不超过阶段期限或900秒。主动暂停等待当前完整update或分片提交，随后有界回收worker、保存缺失与活动账本、消费唯一请求并释放锁。只有核验全部计算进程退出且锁释放后才提示安全合盖。PAUSED须用户明确恢复，原截止不变。watchdog只针对PID与创建时间匹配的本轮进程；控制器意外退出仍回收已登记子进程。11:59起共享到12:00的强制回收总期限，无法确认进程和锁状态时不得声称已安全停机。

G1/G5各运行全量pytest、Ruff、F24文件格式检查、`mypy src`与三个F24入口、compileall、10局随机整局、2个seed跨进程replay，使用独立v2缓存，不排除失败项。完整性、身份或工程验收未通过不能输出探索性有效标签；未知时间保留null。交付报告分列各阶段墙钟与worker累计活动秒数，六运行实际样本/update/完整局/角色与课程分布、pilot与评测数量、一次性预算、统计或缺失、G1/G5、受保护哈希、本地/远程备份、进程退出与锁释放。源码冻结提交与最终报告提交分开，只暂存本轮文件，保留原有33个未跟踪历史文件，不合并main、不建Tag、不晋级D0。
