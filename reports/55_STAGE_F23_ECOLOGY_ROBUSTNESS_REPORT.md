# F23 新对手组合与多模型桌稳健性测试报告

## 结果与停止原因

**本轮执行状态为 `INVALID`，正式稳健性效果为 `NOT_ASSESSED`。** G0 来源核验、G1 工程验收、源码／种子／任务清单冻结均完成；统一控制器在再次执行 G0 预检时停止。轨迹重放、校准、正式确认与 G5 均未开始。没有新增训练、校准或确认对局，不能由本轮推断 r0A 在新增桌型上的效果。D0 继续作为冠军，`promotion_status=NOT_AUTHORIZED`。

直接错误是 `frozen artifact differs: .../input_manifest.json`。首个差异已定位为桌型常量的容器类型：首次预检把 Python tuple 写成 JSON 数组，重新预检时读取为 list，却直接拿它与原 tuple 比较。语义内容相同；直接比较为 false，按 JSON 结构规范化后比较为 true。源码冻结之后发生了这个身份错误，按本轮协议停止；没有修改冻结脚本、重置时钟、删除来源文件或另起评测。最小证据见被忽略运行目录中的 `needs_astra.json`、`final.json` 和 `checkpoints/G0_resume_failure.json`。此前的 `checkpoints/G0.json=PASS` 记录的是**首次**预检，不能覆盖重新进入时的失败事实。

后续修复应使用新的工程／实验身份，在写入和比对冻结 JSON 时采用同一种规范表示，并加入“连续执行两次预检、然后经真实控制器重新进入”的回归。不能把此报告的零局结果当成负向模型证据，也不能在旧 F23 身份上就地修复后继续。

## 固定数量与实际执行

| 项目 | 计划 | 实际 |
|---|---:|---:|
| 候选及基线 | r0A、D0 | 身份核验通过 |
| 桌型 | 16 | 清单已冻结16 |
| CALIBRATION 分片／对局 | 192／768 | 0／0 |
| CONFIRM 分片／对局 | 6,144／24,576 | 0／0 |
| 固定旧轨迹重放 | 26 分片各两次 | 0 |
| 新桌型仪器重放 | 32 分片各两次 | 0 |
| PPO learner 样本／update | 0／0 | 0／0 |

`missing.json` 明确记录缺失的192个校准和6,144个确认分片；没有把缺失填为零收益。`seed_manifest.json` 固定了 CALIBRATION `280000000..280000005` 与 CONFIRM `280000216..280000407`，两组互不相交并通过历史排除检查。这些种子被分配，**没有执行对局**；未来种子台账必须区分“预留”与“使用”。任务顺序和6,336个唯一任务身份保存在 `task_manifest.json`。

## 时间与资源

| 边界 | UTC | 北京时间 |
|---|---|---|
| manifest 首次创建 | 2026-09-26 15:47:16.639 | 2026-09-26 23:47:16.639 |
| 统一控制器启动 | 2026-09-26 16:11:44.513 | 2026-09-27 00:11:44.513 |
| 控制器停止为 INVALID | 2026-09-26 16:12:03.912 | 2026-09-27 00:12:03.912 |
| 原第11小时评测截止 | 2026-09-27 02:47:16.639 | 2026-09-27 10:47:16.639 |
| 原第12小时总截止 | 2026-09-27 03:47:16.639 | 2026-09-27 11:47:16.639 |

首次 manifest 到 INVALID 为 **1,487.273 秒（24分47.273秒）**，远未耗尽12小时；其中控制器重新进入预检耗时19.399秒。先前实现、来源审计、G1、冻结及提交／推送位于其余约1,467.874秒内；这些子阶段没有完整独立起止账本，不能虚构精确拆分。G1 八条命令的**活动耗时累计**为551.070秒，不作为额外墙钟相加。重放、校准、正式评测和 G5 活动时间均为0；正式 worker 累计活动时间为0。报告编写及 Git 交付发生在控制器停止之后，另列于文末交付记录。

控制器配置固定为最多4个 CPU worker、每进程1个 Torch线程；因预检失败，没有创建正式评测 worker。主动暂停次数0，中断恢复次数0，单元超时次数0。

## 工程验收、来源与完整性

新增定向测试通过 **12项**。G1 全量 pytest **429 passed**，518.57秒；其余七项全部 PASS：全范围 Ruff、F23 文件格式、`mypy src`、F23 脚本 mypy、compileall、10局随机整局、2个跨进程 replay。G1 八项命令耗时依次约519.74、0.08、0.07、16.56、13.19、0.15、0.30、0.99秒。G5 因 INVALID 未执行，不能声称最终工程验收完成。规则引擎未变，没有重跑千局规则验收。

冻结产物哈希：

| 产物 | SHA-256 |
|---|---|
| F23 执行源码 manifest | `31C44879FDE677EF5ECA5C00B83C57660D5074EE2D71C1248F1BB3133664F7B0` |
| F23 输入 manifest | `8E68442D8D5DE39FDDEC6925DF8510C17D686E93444DA8DE465B93923D35F535` |
| F23 种子 manifest | `3D63C612AF990DE329CB881B5E15BB5369F83E39F3084A0B52C89B87ED4126E0` |
| F23 任务 manifest | `B08449F5F87861156D1CBBA29987E7EB5D33AAAF8DB94765A6BF125` |
| D0 checkpoint | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| r0A checkpoint | `580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349` |
| r1A checkpoint | `7ECFE1DA45EA68A6714558E4C4515EC120407DA1B7A86D1A00B64699D1D4333C` |
| r2A checkpoint | `2E45F07409F103C01673B9EA197F68E354448BD42D18322F8EE81EAE8D2B7742` |

停止后按冻结的输入清单复核了36个历史及模型文件，哈希变化为 **0**。F22 COMPLETE／CANDIDATE_ACCEPTANCE_PASS 与原选择 r0A 仍成立；F22 原报告和产物未修改。F23 `source_manifest.json`、`input_manifest.json`、`seed_manifest.json`、`task_manifest.json` 与报错原始文件均保留。没有模型参数变化、非法动作、空 mask、NaN/Inf 或隐藏信息泄露的运行证据；正式评测没有运行，不能把这些项目报告成正式评测中的“零事件”。

## 归档与 Git

- 本轮 Prompt：[52_STAGE_F23_ECOLOGY_ROBUSTNESS_PROMPT.md](../prompts/52_STAGE_F23_ECOLOGY_ROBUSTNESS_PROMPT.md)。本报告独立编号为 Report 55；旧 Prompt、Report 和未跟踪历史文件未覆盖。
- 分支：`codex/stage-f23-ecology-robustness`，跟踪 `origin/codex/stage-f23-ecology-robustness`。
- 冻结实现提交：`18a4cff feat: add F23 opponent ecology robustness evaluation`，已正常 push。
- 本报告提交与第二次远程备份在报告归档后执行，并在下方补记实际结果。
- 只提交本轮代码、测试、文档和归档；运行产物与模型仍在忽略目录。原有33个未跟踪历史 Prompt 保留。
- 未合并 main、未创建或移动 Tag、未晋级 D0。

最终状态：`execution_status=INVALID`；`learning_evidence_status=NOT_ASSESSED`；`promotion_status=NOT_AUTHORIZED`；`training_started=false`。

### 报告归档与远程备份记录

首次报告提交 `4f57bb6 report: record F23 frozen preflight failure` 已正常推送到 `origin/codex/stage-f23-ecology-robustness`。截至 2026-09-26 16:16:21 UTC／2026-09-27 00:16:21 北京，首次 manifest 至报告远程备份约 **1,744.361 秒（29分04.361秒）**；其中控制器停止至该备份约 **257.088 秒**，属于报告和 Git 交付，不计入 worker 活动秒数。本补记将作为同一开发分支的后续文档提交并正常推送。`backup_status=PUSHED`。
