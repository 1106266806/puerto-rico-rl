# 期末 RL 第一夜开发回执

运行窗口 2026-12-01 21:36 至 2026-12-02 07:00，北京时间。计算停止线 06:30。科学协议 `PR-FINAL-N01-SEMANTIC-LAMBDA-V1`，冻结源码 `850d24da8b5d78ef415f641b89afdd06d40b6411`。共享主工作树为 `F:\puertorico`，本轮分支为 `codex/final-rl-night01`。

- 实际执行委派归档 `prompts/prompt201_FINAL_RL_NIGHT01_DEVELOPMENT.md`。
- 事前设计 `docs/final-rl-night01-protocol.md`。
- 共享交接 `F:\puertorico\runs\final_project_20261214\night01\handoff.md`。
- 主资产 `D:\PuertoRicoArtifacts\FINAL_PROJECT_20261214_NIGHT01`。
- F 独立备份 `F:\puertorico\PuertoRicoArtifactBackup\FINAL_PROJECT_20261214_NIGHT01`。兼容入口 `F:\PuertoRicoArtifactBackup` 指向其父目录。
- 冻结协议 `ppo_manifest.json` 双盘一致，SHA-256 `2b8218d3b09840f461f4ac9f099f9957f988e1efc752aea9b3f00f734c35a914`。

## 研究取舍

本夜进入策略优化和独立对局评测。F21 Reports 161/162 已用三父模型检验固定 Strategic 与 Strategic/M2/E 的 50/25/25 混合分布，独立复评未建立改善。F24 以固定历史池掺入做完三对、18,816 局，保留门槛未过。F27 已对固定池配比作后续比较。Report235 的 λ 衰减诊断和 Report239 的事前建议提出了不同的单因素。相比 Report200/206 的时钟对照、Report234 的 γ 对照和 Report237 的 critic 对照，本轮只比较相同语义时钟上的 λ=.95 与 1.0。

两臂同一 F21_r0A 权重和 Adam 起跑，固定 Strategic×3，语义 γ=1、内部微步 γ=λ=1，保留原 PPO 参数与终局 rank 奖励。源父检查点规则标签为 v1，本轮开全新 v2 对局，实际引擎 0.1.0、动作 schema 3、观察 schema 2。训练用 CPU FP32 合法掩码采样，独立 DEV 用同样 CPU FP32 合法掩码 argmax。Web 旧包使用相同来源的 r0A 权重和 argmax，旧包 v1 成绩仅作历史背景。混合桌使用不同研究权重 s0M；E6 压力桌单独归档。教师及其建议、隐藏信息和受保护对手组合均从训练排除。核验了 34 份历史种子登记，本夜种子与已登记历史种子无交集。封存的期末确认种子及文件未打开。

## 资产及工程

D/F 原始 r0A 检查点 SHA `580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349`。原配置 SHA `a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437`。原训练计数 2,348,576 样本、1,153 更新，不计作本夜新增。冷恢复在新目录按 SHA 复制并检查 18 个原件，六个冻结策略在普通初始观察下给出合法动作。输入资格推进 0 个游戏步骤、0 局、0 更新。

执行前定向测试覆盖规则可见性、确定性回放、语义 GAE、保存状态与强化学习接口。原生通用回归在无 Python 重定向入口 9 项通过，虚拟环境重定向入口发现 1 项观察者身份登记不匹配。当前 PPO 实际入口另外登记启动器和执行解释器身份，执行级资格以本轮原生回执为准。Ruff 及六个源码文件的范围内类型检查通过。

## 复现入口

在 `F:\puertorico\runs\final_project_20261214\night01\worktree`，使用 `F:\puertorico\.venv\gpu\Scripts\python.exe -X utf8 -B`。Windows supervisor 调用有界窗口，以实际进程退出记录复核。

| 目的 | 程序及参数 |
| --- | --- |
| DEV 输入冷恢复 | `scripts/final_night01_dev.py qualify-inputs` |
| DEV 已注册完整局 | `scripts/final_night01_dev.py dispatch --table T_S --first 0 --last 0 --unit-seconds 180` |
| 从 D/F 比对及重放 | `scripts/final_night01_dev.py verify --table T_S --first 0 --last 11` |
| 双臂真实更新资格 | `scripts/final_night01_ppo.py qualify` |
| 首个训练种子配对试跑 | `scripts/final_night01_ppo.py pilot` |
| 续跑锁定的 96 更新 | `scripts/final_night01_ppo.py train` |
| 核验训练游标及原生退出 | `scripts/final_night01_ppo.py status`、`scripts/final_night01_ppo.py verify-exit` |

现场监督按已实测常规桌启动保留线 6.75 GiB 和运行期 6 GiB 执行。强桌和本夜冻结 PPO 仍要求 9 GiB 启动，不重算或降低已冻结窗口的门槛。截止后的接续使用重新授权和登记的新窗口。

## 已独立确认的常规桌基准

常规桌完成 48/48 局，四座各 12 局。独立读取 D/F 成对文件并重放 48 局全部通过。两次 Windows 原生作业均正常退出，18 个登记身份经独立进程快照核验无幸存者。

| 桌 | N | 平均名次 | 首位分摊 | 对最高对手 VP 差 | 对三对手平均 VP 差 |
| --- | ---: | ---: | ---: | ---: | ---: |
| T_S | 48 | 2.2917 | 29.17% | −4.7083 | +1.2569 |

首局 `dev/F21_r0A/T_S/seed00_seat0.json` 双盘 SHA `789b97ff36a6d5d9744ae569f55b7c6b8db468e125e79f2c621e770b1b095103`，四席 VP 34/32/40/41，257 个语义动作。统计样表、逐局复验、种子登记、人机与进程退出证据双盘索引 `evidence/first-baseline-and-human-proof.json`，SHA `9c22bb27201570adc17412311c5c42dd711874bedd5f1eddf58b19465e9992d3`。

常规桌 worker 树峰值 594,812,928 B，另有外部测得包装进程约 43.5 MB。全树所需余量上取至 0.75 GiB。本夜常规桌两批次启动读数都超过 6.75 GiB，最低运行可用 6,812,667,904 B。早期资源低于 6 GiB 时暂停派发，强桌与 PPO 按各自预登记启动门槛等待。

## 独立的人机会话工程修复

`codex/final-human-session-ruleset` 的 `7eeba84761faebf293e5626cf4be93dbf2dc45d9` 已推送并核验远端。真实 F21_r0A CPU HTTP 整局和 59 项定向测试通过。新清单和回放均自实际 v2 环境取规则版本。新样本独立重放了 302 个语义动作，845 个微步和 45/39/51/27 的终局 VP 一致。既有真实 v1 存档在拒绝接续后四个原文件字节和修改时间仍一致。既有误标只在已提交日志存在 v2 独有合法性且完整重放吻合时允许接续。此修复与 RL 冻结分支分开。

本机保底包位于 `F:\puertorico\runs\final_project_20261214\playable-v2`，双击 `Start-Puerto-Rico-v2.cmd` 启动，关闭命令窗口或 Ctrl+C 退出。绑定本机回环，新局写该包的 `games`。沿用主目录 v2 已构建前端和 canonical 792 字节配置。104 个包文件通过 SHA 检查，包清单 SHA `09ce25ad02051f1c3060ee041ad75054944ed3f45cebd2d7dd1e64868c91beef`。该包自己的外部运行核验待发起聊天执行。前述完整对局属于同源修复分支的 HTTP 验收。

## 本次阶段交接

截至北京时间 22:28，三桌基准完成 48/144 局，T_S 48/48、T_X 0/48、T_E 0/48。独立 E6 压力桌 0/48。PPO 工程资格真实更新 0，生产 0/96 更新、0/196,608 样本、0 完整训练局。所有六条生产路线的游标均为零。22:20 的启动尝试外部观测可用 10,007,048,192 B，控制器加载后为 9,337,647,104 B，低于已冻结 9 GiB 入场要求。控制器以资源保护拒绝退出，未派发原生计算。混合桌排队后未达到自身 9 GiB 启动线。22:27 可用内存 5.59 GiB，低于持续运行的 6 GiB 保护线。

- 执行 `PAUSED_RESOURCE`，常规桌回执及退出为完成，混合/强压力基线和 PPO 资格待有效启动资源。
- 学习证据 `NOT_ASSESSED`，λ 比较无可用于方法判断的新结果。
- 回退继续使用冻结 F21_r0A。PPO 研究工作树和人机修复各在自己的开发分支，合并与采用由用户决定。
- 若在本夜原窗口内解除资源限制，先按冻结边界核验后用上述入口派发剩余两桌和 `qualify`，取回真实更新冷恢复与退出证据，再执行 `pilot` 与其固定预算。过窗后按新授权登记，保持原清单和原始计数。
