# F21.1 / F21 v2 调度与恢复工程修复报告

> 工程验收 PASS。尚未启动新的 pilot 或正式实验；本轮到修复交付为止。

## 范围与历史故障

本轮只做工程修复和独立 INSTRUMENT 验收。没有启动六路 pilot、正式训练、DEV 或 HOLDOUT；没有创建未来 v2 正式实验 manifest。D0 继续为冠军，不产生学习效果结论或晋级许可。

F21 v1 父进程把 worker 的“尚无活动任务”误当作“初始化完成”，在首次 READY 前派发评测任务，随后把合法 READY 判为重复。原测试直接等待 worker READY，未覆盖真实父进程循环。v1 已完成的 pilot 权重和两个评测分片不导入 v2；历史文件保留。

## 实现

- 训练和评测共用 STARTING／IDLE／BUSY／RETIRED 生命周期；首次 READY 校验后才派发。worker 实例、lease、task 和磁盘提交身份共同校验 ACK。
- 初始化上限 300 秒，单 update／四座位分片上限 900 秒，均受阶段绝对截止约束。只回收自有进程；EOF、超时和异常退出先回收，再核对提交事实。Windows 的 `PipeConnection.poll()` 断管异常纳入该路径。
- 重复 ACK 不重复记完成；未知中断不自动重试。已确认外部中断的单次恢复额度按训练 run／评测 split 持久保存。
- `latest.json` 仍是唯一训练提交点；从已提交 checkpoint 重建缺失的 receipt、里程碑和 progress。损坏的已提交文件拒绝恢复，未提交 generation 保留到 quarantine。无法恢复的保存耗时为 null，pilot 缺少可信时间时拒绝定预算。
- 恢复 pilot summary 时重新核对六终点、156 分片、身份与计时证据；缺失 frozen plan／READY 按保存预算补建，已有内容冲突则拒绝覆盖。
- `preflight` 在工程目录验收和冻结准备身份；未来 `all` 校验准备身份后才创建独立 18 小时实验时钟。INVALID 拒绝续跑，COMPLETE 只验证，INCOMPLETE 不延长原截止时间。
- INSTRUMENT 采用独立目录、种子、规格和恢复身份。F20 仅修改临时测试夹具中的时钟；F20 执行源码和历史运行文件不变。
- PPO updater、角色熵归一化／退火、奖励、网络、课程、对手、统计门槛不变。未来保留六运行，每运行 1,048,576 样本，DEV 4,368 局，HOLDOUT 34,944 局。

## 定向回归记录

第一轮：32 通过、5 失败，314.76 秒。两项恢复比较错误地比较了 pickle 序列化字节和实测吞吐字段；实际模型和 Adam 相等。比较改为完整解码环境状态的严格摘要，剔除仅两项耗时／吞吐遥测，不放宽状态、RNG 或张量相等条件。另三项发现 Windows 在 poll 阶段就会抛 BrokenPipeError，现已修复。

第二轮：37 通过，310.17 秒。包含 A/B 连续两次完整 update 对比跨进程恢复后的下一次 update、四 worker 八任务 READY 调度、EOF／ACK 丢失、硬截止回收、六处提交故障注入、真实四座位分片和小型端到端中断恢复。

后续全量验收还增加累计角色样本和完成对局计数的精确比较。测试不排除已知失败项，不把仪器结果计入正式学习样本。

首次全量验收：387 通过、2 失败，pytest 401.18 秒（调用墙钟 402.721 秒）。失败发生在新修改的 F20 临时夹具：错误地使用了 F21 的浮点时间字段，而 F20 使用 `started_at_utc`／`deadline_at_utc`。修复为通过 F20 原 `clock_seconds()` 读取时长，在临时副本写入新的 UTC 起止时间，未修改 F20 历史 manifest。

另在交接复核中修正测试自身对“正式 manifest 不存在”的依赖：改为每项测试前后字节完全不变，并用已存在 manifest 的临时案例验证 preflight 隔离。这样未来正式实验后的 G5 不会因实验已经存在而误失败。

## 最终验收、时间、完整性与 Git

工程状态：**PASS**。`formal_training_started=false`、`pilot_started=false`、`learning_evidence_status=NOT_ASSESSED`、`promotion_status=NOT_AUTHORIZED`；remaining_blockers 为空。

### 最终验证命令

| 命令 | 结果 | 调用墙钟秒数 |
|---|---|---:|
| `python -m pytest -q --basetemp runs/f21_v2_pytest_tmp -o cache_dir=runs/f21_v2_pytest_cache` | PASS | 527.051 |
| `python -m ruff check src tests scripts validation` | PASS | 0.078 |
| `python -m ruff format --check scripts/stage_f21.py scripts/train_stage_f21.py scripts/evaluate_stage_f21.py tests/training/test_stage_f21_training.py tests/training/test_stage_f21_evaluation.py tests/training/test_stage_f20_training.py` | PASS | 0.074 |
| `python -m mypy scripts/stage_f21.py scripts/train_stage_f21.py scripts/evaluate_stage_f21.py --follow-imports=silent --cache-dir runs/f21_mypy_cache` | PASS | 15.467 |
| `python -m compileall -q scripts/stage_f21.py scripts/train_stage_f21.py scripts/evaluate_stage_f21.py` | PASS | 0.072 |
| `python -m mypy src --cache-dir runs/f21_v2_mypy_cache` | PASS | 20.066 |
| `python -m compileall -q src scripts tests validation` | PASS | 0.128 |
| `python scripts/play_random_games.py --games 10 --seed 0` | PASS | 0.317 |
| `python scripts/validate_cross_process_replay.py --games 2 --seed 0` | PASS | 1.067 |

全量 pytest：**389 passed in 525.60s**，进程调用墙钟 527.05 秒。没有排除测试。mypy 的范围为 `src` 和三个 F21 脚本，未声称全仓库脚本类型检查通过。

### 实测时间

| 阶段 | UTC 起止 | 北京时间起止 | 秒数 |
|---|---|---|---:|
| 定位、实现、定向回归及修复（合并） | 2026-09-24T13:01:23.739+00:00 → 2026-09-24T13:48:33.785+00:00 | 2026-09-24T21:01:23.739+08:00 → 2026-09-24T21:48:33.785+08:00 | 2830.045 |
| 首次全量验收、夹具修复和复测 | 2026-09-24T13:48:33.785+00:00 → 2026-09-24T13:59:07.395+00:00 | 2026-09-24T21:48:33.785+08:00 → 2026-09-24T21:59:07.395+08:00 | 633.610 |
| 最终全量工程验收、哈希和种子证据冻结 | 2026-09-24T13:59:07.395+00:00 → 2026-09-24T14:09:32.332+00:00 | 2026-09-24T21:59:07.395+08:00 → 2026-09-24T22:09:32.332+08:00 | 624.937 |
| 报告归档与交接整理（Git 提交前） | 2026-09-24T14:09:32.332+00:00 → 2026-09-24T14:11:41.573+00:00 | 2026-09-24T22:09:32.332+08:00 → 2026-09-24T22:11:41.573+08:00 | 129.242 |

截至本报告首次落盘总墙钟：**4217.834 秒（70.30 分钟）**。Git 备份完成后的交付时间另在下方补记。早期定位与实现未各自单列可靠计时，因此合并报告，不伪造分项秒数。与之前 F21 v1 的 50 分 11.225 秒分开，本轮不消耗未来实验的 18 小时预算。

最终全量验收中，真实控制器记录的 worker 活动小计 **99.636 秒**：训练采样／优化／持久化及加载 77.135 秒，评测 22.501 秒。这是明确范围的小计，未包含 pytest 主进程直接执行的更新、单独启动的恢复比较子进程加载／退出及此前重跑；不把它当作总墙钟或全部 worker 时间。原始路径列于 `timing_ledger.json`。

最终全量验收的真实 F21 INSTRUMENT 已提交 **22,528 learner 样本／11 次更新**，真实控制器评测 **36 局／9 分片**。合成故障注入计数、F20 回归以及此前重跑不计入该小计。正式六运行、DEV 和 HOLDOUT 完成量均为零，不能用于学习效果标签。

### 身份和历史完整性

- 867 个受保护历史文件前后核验通过，包含 D0、F19–F21 v1 产物、F20 源码、核心源码及旧归档。
- preparation manifest SHA-256：`B8F9B49281CE446BEFDDBA40440F5CA867B53B7CCB83ED1EE00547600AC5FF51`。
- source manifest SHA-256：`DA660AC131A46D24F71217D0A0FB66F8364386F09F9A4FC326E5A94846D60C42`。
- input manifest SHA-256：`2778659816C7B1B6EE4016CEFE72678D73946A6DB83063DD36C00475B7E2F9EB`。
- seed history SHA-256：`33F540F07880EFE9813484F2D69E8901C48591AB11C146951872CE065F66D24E`。
- 历史种子证据复制为内容哈希命名的工程快照，避免后续 pytest 清理临时目录影响恢复；本轮没有分配或冻结未来正式种子清单。
- v2 正式 manifest 和 READY_FOR_FORMAL 均不存在。INSTRUMENT 权重、日志和运行产物留在忽略目录中。

### Git（提交前状态）

- 分支：`codex/stage-f21-v2-runtime-repair`，基于 `8a3c8f0`。
- 本轮仅修改三个 F21 脚本、协议配置、F21 测试和 F20 临时时钟夹具，另有 Prompt 47、本文和修复说明。
- 原有 33 个未跟踪历史 Prompt 保留，不暂存。main 未修改，不创建或修改 Tag，不自动合并。
- 远程：`origin` = `https://github.com/1106266806/puerto-rico-rl.git`。提交及 push 的实际结果在交付补记记录。
- 机器可读交接：`runs/engineering_validation/stage_f21_v2/handoff.json`；完整验证输出：同目录 `g1_validation.json`。

## 给 Sol 的交接边界

只有 `runs/engineering_validation/stage_f21_v2/PREPARATION_READY.json` 的 engineering_status 为 PASS 且源码／输入指纹复核一致，才可启动下一次实验。未来命令为：

```powershell
python scripts/train_stage_f21.py --mode all --workers 4
```

该命令本轮没有执行。不得导入 v1 pilot 或分片，不得重置已有 v2 实验时钟；不得因预算不足缩减样本或评测。准备文件不等于 `READY_FOR_FORMAL.json`，后者须未来完整 pilot、预算和任务清单通过才生成。


## 交付补记

- 修复、测试和首版归档提交：`22bf7115dd3956f13cf39d3ca65407fd1d0feb5d`，已正常 push 至 `origin/codex/stage-f21-v2-runtime-repair`；本地与远程该提交一致。
- `backup_status=PUSHED`（已确认上述代码提交备份）；本补记作为单独文档提交保存，最终 HEAD 和同步状态记录在工程目录 `handoff.json`。
- 交付补记时间：UTC **2026-09-24T14:13:13.427+00:00**；北京时间 **2026-09-24T22:13:13.427+08:00**。从工程开始至补记实测 **4309.688 秒（71.83 分钟）**。最终文档备份后的结束时间继续记录在 `timing_ledger.json`，不计入未来实验时钟。
- 跟踪文件没有遗留代码修改；原有 **33 个未跟踪 Prompt** 原样保留，因此整个工作区并非 clean。未合并 main，未创建／修改 Tag，是否合并仍由用户决定。
- 提交后再次验证准备身份和历史哈希通过；正式 manifest 仍不存在。本轮停止在工程交付，不执行交接命令。
