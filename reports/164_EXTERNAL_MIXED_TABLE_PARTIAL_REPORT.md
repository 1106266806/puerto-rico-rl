# 三外部对手 + F21M：统一引擎接入与 100 局评测（本窗口部分完成）

日期：2026-10-30，Asia/Shanghai。
执行状态：**PARTIAL，2/100 局**；科学强度结论：**尚不可评估**；晋级/训练池准入：未请求、未执行。

## 用户要求与实际完成

用户要求三个外部 AI 同桌跑 100 局，并指定第四席 F21M；随后说明约 12 点暂时关机。
此前三个外部 AI 仅在各自原生引擎运行，不能直接与本项目模型同桌。本次完成了统一规则
引擎的适配、工程验收、可接续评测入口，以及截止前能安全派发的两局正式样本。

执行协议：[external-mixed-evaluation.md](../docs/external-mixed-evaluation.md)。
Prompt：[128_EXTERNAL_MIXED_TABLE_EVALUATION_PROMPT.md](../prompts/128_EXTERNAL_MIXED_TABLE_EVALUATION_PROMPT.md)。

- 保留现有四人、初始三钱、Basic Game 权威引擎；核心规则没有修改。
- Evolver 调用此前转换的原版 Python 决策过程，并映射合法行动、市长分配、船长装船和存货。
  保留原版在**每位玩家选职业前**更新全部 DNA 阶段的时点；不只在 Evolver 自己行动时更新。
- Competition 原版 Max-N UCT 搜索代码不改，接入本项目 forward model。
- TAG 使用官方 v4 JAR 内的 MCTS，通过 Java/Python 回调搜索同一引擎。
  动作启发式作显式映射；市长/仓库改为 schema-3 计数微动作，故是 shared-core 变体，
  不是原生 TAG 强度或完全等价性测试。
- 两个搜索变体固定每次决策 60 次模拟、rollout 深度 40；TAG tree depth 40。
- F21M 固定 s0M 第 64 次更新，未从三个重复中按成绩挑优；SHA256：
  `f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639`。
- Evolver 固定原工作表 P1–P4 的第 6 行；不代表整个 10000 条 DNA 的平均实力。

## 时间与已完成正式样本

纯计算并非几分钟。最初同桌工程局约 124 秒；最终两局正式局分别约 208.45 秒和 152.75 秒。
按当前机器、60/40 搜索配置和两个并行进程，100 局建议预留 **2–3 小时**。
这是小样本估时，不是固定完成保证；后续应按完整批次吞吐更新。

本窗口 compute_end 为 11:50，每局原生上限 600 秒，派发须另留 10 秒。
没有缩短搜索预算来赶关机时间。两局结束时已经没有完整单局上限的余量，故停止新派发。
窗口于 **11:42:04 左右**正常关闭，未等待到硬截止。

以下仅记录原始成绩，不输出胜率或排序结论：

| 正式 game index | F21M s0M | Evolver row 6 | Competition shared | TAG shared | 耗时 |
|---|---:|---:|---:|---:|---:|
| 0 | 46 | 53 | 25 | 41 | 208.45 秒 |
| 1 | 43 | 59 | 17 | 32 | 152.75 秒 |

两局属于同一 seed block（9200300）的两种座位旋转；**连一个完整四旋转 block 都未完成**。
不能据此认定 Evolver 最强、F21M 胜率不足，或给训练对手分级。完成后再按完整 25 个
seed block 统计；100 局并不等于 100 个独立种子。

已提交局：`[0, 1]`；剩余：`2..99`，共 98 局。未更换种子、对手、模型或样本规模。

## 验证及证据

- `python -m pytest tests/unit/test_external_mixed_bridge.py tests/unit/test_evolver_port.py -q`
  ：17 PASS。包括现有 env.step 与快速推进完整对局逐步一致、隐藏顺序/RNG/VP 扰动隔离、
  搜索分支独立、座位总体平衡、四局 Evolver 权威引擎回放、阶段边界与现金公式。
- `python -m pytest tests/operations/test_external_mixed_batch.py -q --basetemp runs/pytest_mixed_batch_01`
  ：5 PASS。包括完整孤立结果的恢复、幂等收据、错误种子/配置/分数拒绝、缺失输入与冻结门槛。
- 新增 Python 文件 Ruff PASS；6 个执行模块 mypy PASS；Java bridge 编译 PASS。
- 原版独立运行逻辑不作为本次混合成绩。工程 seeds 9100300 系列独立保存、不计入 100 局。
- 真实混合工程局完成；同种子重复的早期版本终态相同；最后版本经最终批处理入口双进程
  跑完 index 0、3，均通过父进程二次回放验收和双副本提交。
- 最终入口接续检查仅复核并跳过已完成工程局，没有重算/重复计数。
- Windows Job 硬截止实测：20 秒休眠子进程在约 1.02 秒被回收，保留原始关闭收据。
- F21M 从已有 C: 备份实际恢复，核 SHA 后加载；冻结包再次从备份恢复并加载 F21M/Evolver。
  持久路径下 TAG/Competition 真实动作检查通过。
- 冻结清单包含 1162 个主/备资产文件条目、94 个依赖源文件；正式启动前核对实际字节及
  Git 提交中的源码。正式两局各自通过终局 invariants、semantic replay 和父进程复核。
- 关闭后再次核验已登记子进程的 PID + creation time，存活集合为空；结果主备 SHA 相同。

沙箱曾阻止原子硬链接发布、临时目录和安装联网。通过明确的评测范围内提权完成；没有
关闭系统安全设置或修改别的训练进程。JPype 的中文路径原生加载问题通过独立英文资产
路径解决。早期失败尝试及日志保留，未冒充通过记录。

## 持久位置与后续接续

主目录：`D:/PuertoRicoArtifacts/EXTERNAL_MIXED_100_01/`

备份：`C:/Users/Lenovo/PuertoRicoArtifactBackup/EXTERNAL_MIXED_100_01/`

- `frozen01/frozen_config.json`：原模型、原预算、资产 SHA、源码闭包及本地提交。
- `frozen01/asset_inventory.json`：资产来源、大小、主备映射。
- `frozen01/restore_and_admission.json`：实际恢复加载及准入记录。
- `qualification_evidence/qualification_inventory.json`：96 个工程证据文件索引。
- `evaluation01/games/game000.json`、`game001.json`：逐局动作、分数、耗时、回放哈希。
- `evaluation01/receipts/`：主备一致的正式提交收据。
- `evaluation01/windows/morning_20261030_01_closed.json`：PARTIAL，完整剩余列表，无失败。
- `evaluation01/attempts/`：两个正式 worker 的启动、stdout/stderr 和原生关闭收据。

C:、D: 为独立文件副本；没有证明二者位于独立物理硬盘，不声称硬盘故障容灾。
模型和原始运行数据未上传 GitHub；Git 仅备份源码、测试和文档。

回来继续时使用**同一冻结配置、同一正式结果根目录、新授权窗口 ID 与新截止**。
入口会核验原有收据、任务身份、哈希及回放，再从 index 2 继续。旧窗口不能重新打开，
不自行在关机后启动，也不自动创建夜间心跳。若修改策略、预算或科学语义，另建协议，
不能与这两局合并冒充原来的 100 局。

## Git

开发分支：`codex/external-opponent-deployment`。
代码提交：`af3d4315250e5cf04b022437c8c2dff60c05a704`，已推送至同名 origin 分支。
提交前工作区原先 clean；只暂存本任务文件。未修改 main、未创建或移动 Tag、未合并。
本报告随后单独提交；最终工作区与推送状态在聊天交付时再次核对。Merge 决策仍由用户作出。
