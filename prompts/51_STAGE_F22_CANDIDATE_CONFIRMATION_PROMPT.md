# F22：标准 PPO 候选筛选与独立验收——12 小时夜间执行规格

本 Prompt 归档实际实施的固定协议。由 Sol xhigh 从 F21 v3 三个 A 臂训练终点
`r0A/r1A/r2A` 中选出一个候选，使用新的评测种子与 D0 配对确认。F21.2 已观察到
标准 PPO 续训正向信号，B−A 未达到角色熵干预门槛。本轮不训练、不更新优化器、
不增加 checkpoint；D0 保持冠军。通过只产生可供人工考虑的候选，不自动晋级。

## 身份、数量和时间

```python
PROTOCOL = "stage_f22_candidate_confirmation_v1"
CANDIDATES = ("r0A", "r1A", "r2A")
TARGET_ADDED_SAMPLES = 1_048_576
TOTAL_SECONDS = 12 * 3600
FINALIZATION_SECONDS = 3600
WORKERS = 4
TORCH_THREADS = 1
STARTUP_SECONDS = 300
MAX_SHARD_SECONDS = 900
SAFETY_FACTOR = 1.25
CALIBRATION_SEEDS = 6
CONFIRMATION_SEEDS = 192
BOOTSTRAP_REPETITIONS = 10_000
BOOTSTRAP_SEED = 22022
```

从 `cc7a354` 创建或继续 `codex/stage-f22-candidate-confirmation`。输入旧 DEV 的
D0 与三 A 终点共 624 分片／2,496 局；重放 26 个旧 DEV 分片，每个同进程和
跨进程各一次；新 CALIBRATION 156 分片／624 局；新 CONFIRM 4,992 分片／
19,968 局。只取六个训练运行的终点，不搜索中间里程碑或 B 臂。

首次实施前创建 `runs/strategy_diagnostics/stage_f22_candidate_confirmation/manifest.json`，
时钟涵盖实现、验收、重放、评测、暂停及交付。第 11 小时结束评测活动；
第 12 小时结束工作。恢复不重置时钟。`status` 只读，不创建 manifest。

## G0：来源和旧数据

核对 AGENTS、Git 状态、远程、旧锁及控制器。保留历史未跟踪 Prompt。逐项
冻结并核验 F21 v3 输入／种子／源码／冻结计划／READY／G3／实际
`endpoint_models.json`；六个训练终点和 D0 哈希、各 A 终点 1,048,576 样本、
512 updates、课程 floors PASS。核对 F21.2 的来源、完整性、最终验收和终态。
原 DEV 1,092 个分片全部验证哈希、身份、四座位及终局；选择器只读其中
624 个 D0 与 A 分片。原 v3 `INCOMPLETE` 是预期历史状态，不修改为 COMPLETE。

旧源码身份仅校验原 manifest 中列出的文件和运行时，不重新枚举新脚本；F22
脚本、测试、文档及依赖单独冻结身份。原文件哈希、数量或恢复身份不符即停，
不得换模型。F22 只新增 `scripts/evaluate_stage_f22.py`、
`tests/training/test_stage_f22_evaluation.py` 与
`docs/stage-f22-candidate-confirmation.md`；旧 F20/F21/F21.2 执行代码和历史产物
保持原样。

## G1：唯一候选

DEV 张量固定 `(4, 13, 12, 4)`，顺序 `D0/r0A/r1A/r2A`。组合顺序取冻结
`F4_PROTOCOL_TEMPLATES` 的实际顺序，用名称映射 M7–M12 与
M1/M2/M3/M4/M13，不能对组合名做字典排序。校验排名只能为 1–4，首位只能
为 0/1，全部有限、无重复或缺失。用整数总和及固定分母判定：

- M7–M12 平均排名点改善至少 0.10；
- 五个控制组合逐个满足排名差至少 −0.10、首位率差至少 −0.03；
- 每个混合组合排名差至少 −0.10；13 组合宏平均排名差至少 0。

合格者按混合组合排名改善最高、全组合宏平均改善最高、`run_id` 字典序最小
唯一选择。`selection.json` 保存三候选完整表、DEV 来源哈希、选中路径／哈希，
不可覆盖。没有合格者标 `NO_ELIGIBLE_CANDIDATE` 并进入报告；不启用 B，
不放宽门槛。选择时不得读取旧 HOLDOUT 的逐候选效果，也不得读取新数据。

之后分配互不相交的 CALIBRATION 6 seed 与 CONFIRM 192 seed；从 260,000,000
逐整数扫描，每命名空间最多 10,000 次，使用精确有界等差数列相交。历史排除
包括 v3 工程快照、正式与 pilot checkpoint 真实 `episode_cursor` 的训练公式、
实际评测／仪器种子、F21.2 引用与新增种子。A/B 同重复范围按最大 cursor；
旧预留范围可保守排除，但标明其不是已使用结果。来源、hash、cursor 或
namespace 冲突即停；CONFIRM seed 不进入任何测试、校准或候选选择。

G1 先通过新增测试和全量 pytest、Ruff、格式、mypy、compileall、10 局随机
整局、2 个跨进程 replay，再冻结源码并创建开发提交、正常 push。源码冻结后
不改执行代码。

## G2：固定轨迹重放

固定 `D0` 与选中候选 × 13 组合 × 原 DEV `seed_index=0`，恰 26 分片。
每分片四座位分别同进程／跨进程重放，与旧分片逐字段比较动作 digest、
终局 digest、环境 RNG digest、排名、真实收益及公开诊断，排除耗时和新来源
元数据。任何差异保存首个不同字段及复现，停止交接。

## G3–G4：新校准、新确认、暂停及恢复

评测每分片为同模型、组合、seed 的四座位，焦点始终映射为 `E`，历史对手
`A/B/C/D0` 身份不变。只复用旧无写入的 `play_f21_game()`、分片验证器、
对手顺序、`supervise_workers()` 与哈希／原子写工具。不能调用旧 `all`、旧
调度或旧汇总入口。`play_f21_game()` 内部已有
`permutation_index=focal`，调用端不得多传该参数。任务键绑定新协议、split、
候选、checkpoint SHA、组合、seed_index 和 seed；恢复再绑定 manifest 起止、
源码、输入、选择及任务清单 hash。

worker 先加载 D0、唯一候选及冻结对手；收到首次合法 READY 后才能派发。
STARTING→IDLE→BUSY→RETIRED，同一 worker 最多一 lease。ACK 必须核对
worker、lease、任务与磁盘已提交 SHA。初始化上限 300 秒，单分片上限
900 秒且受阶段截止限制。中断先回收自有 worker，再查磁盘事实；已提交
只计一次。四座位完整验证后原子提交，半分片不提交。已提交损坏、重复、
身份冲突、非法动作、空 mask、NaN/Inf 立即停止；未知故障不自动重试。

CALIBRATION 2 模型 ×13 组合×6 seed＝156 分片，仅返回耗时、数量、完整性，
不得显示效果或改变候选。正式 4,992 分片耗时预算取三者最大：完整校准
墙钟×4992/156；每模型×组合六分片最大耗时×192/4 求和再加启动收尾；
F21.2 已完成补评测墙钟 15134.097792 秒×4992/4341。预算输入必须正且
有限，`now + 1.25*estimate <= deadline - 3600` 才通过。冻结后不得重算、
减样本或延长。恢复校准累计之前活动区间，不用缓存命中时间冒充。

CONFIRM 任务顺序固定：seed_index 升序→冻结 M1…M13 顺序→D0、候选。
本轮只有 CALIBRATION 156 与 CONFIRM 4,992 个新分片；旧 HOLDOUT 不充当
新确认结果。CONFIRM 完整前仅读数量、耗时及完整性，不看效果。

`--mode pause` 停派新分片、等待在途完整提交、有界回收 worker，保存
`PAUSED`、缺失和时间账本，释放锁；收到“已安全暂停，可以合盖”之前不能
合盖。唯一请求 ID 消费后恢复不重复暂停。验证命令在命令边界暂停，不能把
900 秒分片上限套在全量 pytest 上。暂停时间计入 12 小时；恢复仍用 `all`，
不重选、不重校准、不重计时。未主动暂停的睡眠或超时不能伪称安全暂停。

## 固定统计与判定

完整 CONFIRM 张量 `(2,13,192,4)`，顺序 D0、唯一候选。相同 seed、座位、
对手顺序先配对：`rank_gain = D0_rank - candidate_rank`，首位率反向相减；
四座位先均值。13 组合与 192 原始 seed 等权。用同一组 10,000 次 seed 重采样
索引、RNG 22022 求各排名和首位率 95% 区间。不能把固定候选复制三次塞入旧
训练重复 bootstrap；本区间不含训练重复不确定性。

`CANDIDATE_ACCEPTANCE_PASS` 同时要求 M7–M12 平均排名改善 ≥0.10 且
95% 下界 >0；五个控制组合排名下界 ≥−0.10、首位率下界 ≥−0.03；每个混合
组合排名点估计 ≥−0.10；13 组合宏平均排名下界 ≥0。主指标通过但保留能力
未过标 `IMPROVEMENT_WITH_RETENTION_GAPS`，其余标
`NO_SUPPORTED_IMPROVEMENT`。不完整时一律 `NOT_ASSESSED`。
生产、角色、库存、贸易、装船只作解释；少于 50 原始 seed 的分层仅描述。
结果负面也不得换候选、加种子或改门槛。始终
`training_started=False`、`promotion_status=NOT_AUTHORIZED`。

## G5、异常、报告和 Git

G5 再跑全量 pytest、全范围 Ruff、修改文件格式、`mypy src`、F22 脚本 mypy、
compileall、10 局随机整局、两个跨进程 replay，独立缓存，不排除失败项。
前后核验历史及模型哈希。G0–G5 每步保存 PASS/FAIL 证据、缺失项和下一命令。
终态区分 `COMPLETE / NO_ELIGIBLE_CANDIDATE / BUDGET_INSUFFICIENT /
PAUSED / INCOMPLETE / INVALID / NEEDS_HANDOFF`；所有停止路径保留缺失和报告。

报告按 UTC／北京时间记录实现、来源审计、G1、选择、重放、校准、CONFIRM、
暂停、G5、统计、归档的起止和墙钟；worker 累计活动秒数单列，未知耗时为
null。列候选表、hash、种子、预算、数量、全部区间和门槛、异常／暂停及 Git。
预计 Prompt51、Report54，实际归档前重查编号。只提交本轮代码、测试、文档
及归档，运行产物和权重继续忽略；正常 push 开发分支，失败重试一次并记
`PUSH_PENDING`。不强推、不合并 main、不建 Tag、不晋级 D0。

统一命令及恢复命令：

```powershell
python scripts/evaluate_stage_f22.py --mode all --workers 4
```
