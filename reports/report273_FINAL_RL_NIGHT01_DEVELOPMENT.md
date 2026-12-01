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

## 原窗口恢复后的开发结果

22:37 恢复同一截止的前台值守。实测等候进程 RSS 25,501,696 B，以 Windows 原生 Job 包含实际工作子树。见运行目录 `operator-watch.py` 和 `operator-watch/commands`。22:48 首个真实资格更新提交，22:50 双臂分别完成不间断运行与从 F 冷恢复后的下一更新等价验证。资格回执 `ppo/qualification/ready.json` SHA `af33894d2395daaf9eca2bdbceddc0ed698bbb94255847235ae9bf0cb3574963`。22:51 完成首配对生产更新。三配对首个生产批的 GAE 前摘要在配对内相同，GAE 后摘要不同。

22:57 之后 r0A 固定三桌的 144 局全部完成，发起聊天独立重放通过。双盘 `evidence/baseline-144-summary.json` SHA `842ad7cca193bf12619c9a3ac5ede4d271eb6e4be2f27a32e1665a709af06e96`。三桌等权平均名次 2.1875，首位分摊 34.03%，对三对手平均分差 +2.5069 VP。

23:32 已提交所有六个固定生产终点，各 16 更新，总计 96 更新、196,608 learner 样本、1,200 个完整训练终局。逐提交的 D/F SHA 全链核验通过，训练原生 204 个登记身份与 0 幸存者同六终点哈希见双盘 `evidence/production-ppo-96-verified.json`，SHA `9333cebbc8328830e4a21e93b8d84f780cc596f621d1104b2af7363880ec9f9f`。独立 DEV 评测的主设计仍是 1,008 局，另有不进入主统计的 r0A 对 E6×3 压力桌，具体结论记录于最终核验段落。

## 冻结 F21 M 产品筛选和跨桌验证

本轮固定 T_S 筛选由三个 M 各 48 局、复用 r0A 48 局和单独 4 局 r0A 工程复现组成。按平均名次和预登记同分顺序得到 s1M、s2M、s0M、r0A。双盘摘要 `FINAL_PROJECT_20261214_F21_M_PRODUCT_SCREEN/summary.json` SHA `2d81adb5ccaffb88709f271fe62f2ce454cfe50132e02cd7b3810621f69aae0b`。用户直接授权的实际并行区间、最低内存、退出以及首 120 局的逐局读回复验见 `f21-m-product-screen/overlap-audit.json`。22:58:20 seed09 完整收尾后的停发和 23:04 恢复的两个新块均有独立回执。全轮外部核对 20 个原生身份均已退出，`f21-m-product-screen/final-native-audit.json` SHA `805e109492d0045f6a0fe0229d86ccd91d9eaca43e212e61e3e2b5b001d009db`。

独立追加 T_X/T_E 288 新局，复用原三桌的配对 r0A T_X/T_E 96 局和 T_S 的 192 行。两桌各单独复现 r0A 的 seed00 四座，8 局资格不计入结果。双盘全量 `FINAL_PROJECT_20261214_F21_M_CROSS_TABLE/summary.json` SHA `4df45fd3dece04b31d123f4ecc3a1af141ff1f34062f2e74a0b1b8e5c22f8a51`，每个模型桌次 48 局，下面单元格依次是平均名次、分摊首位率、相对三对手平均 VP 差。

| 策略 | 常规 T_S | 混合 T_X | 强压力 T_E | T_S/T_X 等权名次 | 对 r0A 配对改善 [95%区间] |
| --- | --- | --- | --- | ---: | --- |
| r0A | 2.2917 / 29.17% / +1.2569 | 2.2708 / 31.25% / +3.2153 | 2.0000 / 41.67% / +3.0486 | 2.2813 | 参照 |
| s0M | 1.5833 / 60.42% / +8.5833 | 1.8333 / 48.96% / +6.2222 | 1.6875 / 54.17% / +6.1944 | 1.7083 | +0.5729 [+0.2604, +0.8333] |
| s1M | 1.4167 / 72.92% / +10.2708 | 2.2708 / 30.21% / +2.6667 | 2.3958 / 27.08% / +1.8681 | 1.8438 | +0.4375 [+0.1771, +0.6563] |
| s2M | 1.5208 / 68.75% / +9.5000 | 2.1875 / 35.42% / +3.4722 | 2.0208 / 41.67% / +2.8958 | 1.8542 | +0.4271 [+0.0625, +0.7396] |

配对区间由 12 个四座种子块计算。强压力单独考察，s0M 对 r0A 的名次改善 +0.3125，区间 [−0.0208, +0.6458]。s1M 常规桌领先，但混合桌名次持平、强压力桌差 −0.3958。接下来的跨桌确认优先 s0M。s1M 保留为按独立常规筛选选出的可玩候选，所有正式盲测保持封存。两套筛选源码 `cd01bda`、`cc662fe` 均在 `codex/final-f21-m-product-screen`，远端已读回。跨桌原生 29 个身份均已退出，双盘 `engineering/native-exit.json` SHA `14cb89651fc586eb28453879dd8a2a5cf4b23e624091cfe26999ab1677b27353`。

## 本地试玩包

- r0A 包 `F:\puertorico\runs\final_project_20261214\playable-v2\Start-Puerto-Rico-v2.cmd`。22:41 发起聊天在隔离包通过完整外部 HTTP 验收，770 微步、242 语义动作，终局哈希 `192b0d446d21baf0b6accab83e8c04c94a3471de16bb2256c553f1d8742ce94f`，收据 `audit-playable/human-a591ce8255194b49b71818d1d04a0ee5-receipt.json`。
- s1M 包 `F:\puertorico\runs\final_project_20261214\playable-v2-s1M\Start-Puerto-Rico-s1M.cmd`。源码 `b772e9e` 已推送 `codex/final-human-session-ruleset` 并读回。Python 和前端各 5 项通过，mypy、Ruff、生产构建和候选独立包 HTTP 整局均通过。显式模型 ID、SHA、CPU 掩码 argmax、存档与回放同一身份。验收 775 微步、263 语义动作，独立终局哈希 `31b223e012bf5c4ef6d9efd44046bd58f79f51e7162ec2c9cdee26e5c01c817c`。候选正式存档保持空白，验收服务已回收。双盘验收索引 `FINAL_PROJECT_20261214_F21_M_PRODUCT_SCREEN/evidence/playable-s1M/evidence.json`，SHA `a71671daae4ae25772bbe445d9e0a61dd68405f67788d4b5db0f7aa3751ac951`。
- s0M 包 `F:\puertorico\runs\final_project_20261214\playable-v2-s0M\Start-Puerto-Rico-s0M.cmd`。以 T_S/T_X 等权 DEV 排名获得首选试玩身份，T_X 含 s0M 镜像对手，正式泛化仍待独立确认。复用源码 b772e9e 和同一已验证网页构建，独立存档，回环默认端口 8769。权重 SHA f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639，包清单 SHA 1a83a0f67a0c724e10424570eaa58b3478e6f5355b21aac6c56cd14eac8a976e。隔离 HTTP 完整验收 706 微步、252 语义动作，终局哈希 9da29b71c5e7d8ad5e1947d06f9b4a6403030519d852e408418da79948ff29ac，API、会话及导出绑定同一 SHA。首轮助手接口失配后关闭进程，以固定助手重验成功。两次原生退出与双盘见证索引 `FINAL_PROJECT_20261214_F21_M_CROSS_TABLE/evidence/playable-s0M/evidence.json`，SHA da08015c15ca1629383a6ae3c4eb064a218514794de1bee7a3d3666c052d2c1f。

- s0M 的规划审计方也已在独立冷副本通过实际验收。HTTP 588 微步、221 语义动作、四座 VP 14/17/24/21，复演哈希 4c2f340110f2b888a3f7a88233ac2db7cb7b2ad35237ed2a3709c18aaac24391。真实 Chromium 验证开局、三席身份、隐藏 VP、落子、刷新恢复和下载。D/F `FINAL_PROJECT_20261214_PLAYABLE_V2_S0M` 六个包与证据逐项同 SHA，`Puerto-Rico-v2-s0M-DEV.zip` SHA `9c5de4066f9cad183f118066fecfd97b50f27ed13db191957c568b4258c1c0a6`。

## N01 主评测 1,008 局结论

七个冻结策略各 144 局，三个桌型各 48 局，每种子轮换四座。统计原件双盘 `evidence/n01-dev-1008-summary.json` SHA `4d7420aafea600d80abb6fcf5957b54ebb34042d622abf691cab3812b56d6177`，先在各训练对按同桌、同种子、同座配对，再重采样三个训练配对及 12 个 DEV 种子块。名次改善均用旧策略名次减新策略名次，正值表示新策略更靠前。

| 主三桌等权比较 | 平均名次改善 | 配对 95% 区间 | 分摊首位差 |
| --- | ---: | --- | ---: |
| λ=1.0 相对 λ=.95 | −0.111111 | [−0.319444, +0.111169] | −1.16 个百分点 |
| λ=.95 相对冻结 r0A 父模型 | +0.009259 | [−0.215278, +0.226852] | +0.93 个百分点 |
| λ=1.0 相对冻结 r0A 父模型 | −0.101852 | [−0.379630, +0.143519] | −0.23 个百分点 |

λ=1.0 相对 λ=.95 的三对训练种子点估计为 −0.020833、−0.270833、−0.041667。T_S、T_X、T_E 分别为 −0.111111、−0.145833、−0.076389。相同对照的逐桌名次和首位区间均未满足事前设定的保留筛查，`dev_rank_signal=false`、`dev_retention_screen=false`。这批结果不支持采用 λ=1.0；区间覆盖零，不能确认伤害。保留六个终点及逐局数据，r0A 保留为既有回退。独立 DEV 产品筛选、s0M/s1M 的试玩资格和学到的 PPO 方法分开解释，正式选择留待 12/9 与受保护评测。

## 独立三 E6 压力配对与封存

| 策略 | 局数 | 平均名次 | 首位分摊 | 对三对手平均 VP 差 |
| --- | ---: | ---: | ---: | ---: |
| r0A | 48 | 3.8958 | 0% | −20.5972 |
| s0M | 48 | 3.9375 | 0% | −18.0625 |

两臂每个种子、焦点座位、三位 E6 的顺序及 RNG 配对。s0M 名次改善 −0.041667，12 个四座种子块配对 95% 区间 [−0.145833, +0.083333]。同桌的 VP 分差缩小约 2.535，完整局名次、首位均未显示优势。该压力桌和原 T_E 不同，独立于 1,008 局和 T_S/T_X 的候选排序。双盘 `FINAL_PROJECT_20261214_S0M_E6_PRESSURE/summary.json` SHA `341c194859b16506e68b1782655fe75a406a10fd7b554380de6e5d8420780136`，原生 15 个登记身份均已退出，双盘 `evidence/native-exit.json` SHA `dc2d33f130e4e67d748b54bf3b06cbaea739c7fe0a1579567cfa1bcf4d6bded1`。入口提交 `f2c750f`，远端 `origin/codex/final-f21-m-product-screen` 已核对。

北京时间 2026-12-02 00:27:10，所有已登记派发完成后关闭空闲值守。最终再次逐局重放 N01 的 1,008 主局和 48 局独立 r0A E6 压力桌，核对双盘、六个终点权重关系、对局身份、合法条件及自然终局。原生评测和外层值守共 957 个登记进程身份，独立外部快照没有幸存者。包含最早内存回落前已接受对局的运行最低可用 RAM 为 6,812,667,904 B。D/F `evidence/n01-full-replay-and-exit.json` SHA `35b7b761861ca588df6eb483ae31f67e767335e0716a7816d3e9277a9665cc64`。普通生产 PPO 原生 204 个登记身份的回收另见前述训练全链报告。

执行结论 `COMPLETE`。λ=1.0 的学习结论 `DEV_NO_SUPPORT`，正式晋级没有发生。常规和混合桌的 DEV 证据支持 s0M 首选试玩。s1M 的常规桌试玩与 r0A 回退入口继续可用。E6×3 结果独立说明三专家桌的局限。没有开启正式盲测、替换默认策略、合并 main 或更改 Tag。候选正式判断按 12/9 的独立验证计划处理。
