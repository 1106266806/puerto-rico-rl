# 后续夜间自动修复与睡前预演

2026-10-31 优先规则：[Sol/Astra 升级边界](sol-astra-escalation-boundary.md)。
普通工程问题默认由 Sol 完成严格验收后接续；恢复失败先诊断，不一律交 Astra。
具体升级条件、生产冻结限制和当前 P2 类型恢复接续按该规范执行；旧失败证据不改写。

2026-10-27更新：**后续新作业默认采用[按问题分级恢复策略（schema 2）](night-recovery-policy-v2.md)**。
取消整夜两次/九十分钟的停止额度，改为同一根因最多十轮、重大问题升级Astra；
未分类退出先独立诊断，核验安全后允许修复恢复。九十分钟仅为耗时风险提示。
本文以下schema 1的固定额度及未知退出直接终止描述保留为兼容说明，不是新作业默认。
其余科学完整性、本地提交、原生回收和截止约束继续适用；历史计划不会自动迁移。

2026-10-29补充：后续获授权无人值守作业按[30分钟心跳监督规范](heartbeat-supervision.md)
从资格阶段安排同聊天重新接手。心跳可处理真实待响应的范围内修复，但不能代替原生监督、
保证模型容量或重启旧driver。下文历史交付的“不重启心跳”不构成未来新窗口的默认禁用规则。

用户于 2026-10-25 授权：后续夜间作业在约定工程范围内自动修复、验证并继续，
无需再次等待用户确认。不得改变实验标准、重置预算或延长硬截止。本次交付仅实现
和验证组件，不启动新训练，不重启历史实验或心跳。

2026-10-26补充：新计划同时采用[实验组织规范](experiment-operations.md)。该规范新增的是
后续准备与验收要求，本次仅修改文档，不表示本文已有组件已经实现资产备份、通用跨窗口接续
或完整故障矩阵。旧计划、源码、账本和终态不因规范更新而变化。

## 接入现有架构

入口为 `python scripts/night_recovery.py run <冻结计划.json>`。
当前执行后端为 Windows 原生 Job / 文件锁；不声称支持其他系统的实际夜间执行。
`check` 仅检查计划结构；不启动任务，也不能代替工程准入。
新入口复用 `training_runtime_safety.publish_once`、原生创建 ticks 和现有
`f35_maintenance.JobScope`。没有修改历史冻结 runner、模型、实验 manifest 或旧报告。

监督器执行真实的 `task → repair → validate → Git commit → restore → task` 闭环。
它不猜日志、不生成虚假的验证结果。`repair` 是计划中提前登记的非交互修复命令：
可以是针对已知故障的确定性脚本，也可以是已有的编码代理执行适配器。所有命令
必须在睡前配置和验收；缺少适配器不能宣称已经具备通用故障修复能力。
本次提供了可运行的确定性修复预演，没有部署额外 LLM 服务或创建付费 API 调用。

实际实验的验证和恢复必须复用其现有接口。通用监督器不重写 PPO、恢复、统计或
规则验证，也不能仅凭子命令 exit 0 当作全量验收通过。

### 实际训练接入审查补充（2026-10-25）

实际训练计划必须声明 `workload=TRAINING`，并提供 `training_window_file`，指向
已列入 `protected_files` 的原始窗口 JSON。`hard_deadline` 不得晚于其中的
`stop_at`；每个 PRODUCTION 阶段截止不得晚于 `compute_finish_at`。未声明的计划
只具备通用工程监督能力，不能作为训练接入验收。原控制器内部更早的停止派发时点
和单次 lease 截止继续生效。命令挂起创建、记录身份后，在恢复执行前再次检查截止。

TRAINING 的 restore 回执除 checks 外必须包含本次 `stage` 和 `resume`：

```json
{
  "resume": {
    "artifacts": {"runs/新实验/formal/s0B/latest.json": "sha256",
                  "runs/新实验/formal/s0B/checkpoints/update_000032.pt": "sha256"},
    "cursor": {"s0B": {"added_samples": 65536, "updates": 32,
                       "checkpoint_sha256": "sha256", "receipt_sha256": "sha256"}}
  }
}
```

这里省略了其他路线和协议文件；实际 hook 必须逐一列全所有运行路线、latest 指针、
当前及上一代 checkpoint、对应 receipt、科学配置/种子/预算/窗口和冻结依赖绑定。
全部 SHA 使用小写。初始游标为零时必须验证尚无提交工作及初始模型、Adam 和种子身份。
不能把回执中的 checks 填常量用于正式实验。

监督器独立校验 artifacts。故障后**先恢复核验并锁定科学状态，再运行 repair**；
修复成功、失败重验和最终恢复均不能改变该恢复点。后续 task 获得
`NIGHT_RESTORE_RECEIPT`、`NIGHT_RESTORE_SHA256`、`NIGHT_WORKLOAD`，须在派发前调用
`night_resume.consume_resume()` 并在回执中返回 `restored_from`。不消费恢复凭证的
旧入口会拒绝继续，不能把“再次启动命令成功”当作恢复成功。

实际 `train_stage_f34.build_runtime()` 已接入完整状态比较和 worker 恢复点核验。
`build_runtime_collector()` 同时用于正式 loader 和只读审查，避免另造一套 collector。
模型、Adam 各参数动量和步数、完整 RNG、活动环境、对手状态、课程、统计计数必须
与 checkpoint 一致。缺少任何 RNG 流立即拒绝；不再保留进程中新初始化的随机流。
同一 task 中后续 wave 可以前进，但必须沿已准入 receipt 的哈希链连续推进；不能
因为正常游标增长而重复消费原 checkpoint，也不能以新指针掩盖回退或重复工作。

旧 F33–F35 命令的绝对窗口已经结束，且其 CLI 没有通用 task/repair/validate/restore
回执路由。**不能把它直接填入 commands，也不解除其 PAUSED/终态/冻结源码保护。**
后续新实验必须在新授权规格中注册具体阶段适配器、完整恢复 artifact 集和原验证
命令；适配器负责原控制器的有序排空及明确故障分类，未知退出仍停止。此次没有
给历史实验补造可续跑状态，也没有自动生成可启动新实验的计划。

新增 `audit_training_recovery.py` 可对历史已提交检查点作只读恢复审查：先校验实际
事务、输入和模型资产，再复制到独立 runs 目录，调用真实 loader 比对各组件和下一
次 RNG 值。`test_night_training_integration.py` 进一步在真实子进程中完成该恢复点的
工程故障→修复提交→自动恢复，并注入恢复点损坏、错误游标、截止等故障。
预演 worker 的 validate checks 只描述其独立测试规格，不能用作正式 G1/G5 的实现。
这些检查不调用 collect、backward 或 optimizer.step，不等于下一批 PPO 更新的等价
性验收；正式夜间的 instrument 仍须在获准运行该实验后完成。

## 自动处理范围

| 故障 | 处理 |
|---|---|
| 已明确原因的临时中断 | 保存失败凭证；验证原源码与完整恢复状态；有限重试，不修改源码 |
| 生产前的路径、启动接入、调度等工程缺陷 | 自动运行已登记修复命令；原验证标准全部通过后提交并继续 |
| 生产后的独立报告/交付工程缺陷 | 只在 MAINTENANCE 阶段修复独立维护文件；科学产物与冻结计算依赖只读 |
| 生产期间独立运行保障文件缺陷 | 先暂停；仅提前登记 production_repair_files 且独立验证不属于冻结计算依赖时可修复，完整恢复后继续 |
| 生产计算的冻结源码修复请求 | 拒绝热修改；科学源码迁移需另立明确协议，不能冒充原实验续跑 |
| 数值、规则、样本、输入身份、检查点完整性、未知退出 | 停止受影响任务并保存证据；不按普通临时故障重试 |
| GitHub 连接失败 | 按 training-standard 第6节处理，PUSH_PENDING 不阻断计算 |

监督器串行执行依赖链，不自行拆开公平屏障或推断任务独立性。只有实验适配器已经
明确证明独立的任务才可在其内部继续；不能因为某条路线失败就丢掉该路线再评测。

## 计划和不可改变的边界

计划使用 JSON schema 1，必须在新执行协议中冻结，放在受保护的运行目录。
字段与可运行示例见 `scripts/night_rehearsal.py:prepare`；该示例只运行八个随机整数
的状态恢复，不是科学实验。实际计划必须替换为真实的已授权实验适配器。

- `repository`、`branch`、`origin`、`baseline_commit`：精确本地身份，禁止 main/master/release。
- `night_id`：授权协议中的固定夜间身份。仓库级 `runs/night_recovery_registry/` 首次
  绑定该身份与计划 SHA；改目录或复制计划不能重置同一夜的预算。不得擅自更换夜间身份。
- `evidence`：该夜唯一的 `runs/` 子目录。不得通过换目录、换计划、换阶段规避计数。
- `hard_deadline`、`work_deadline`：绝对 Unix 秒；应由带时区的北京时间截止转换。
  work 截止必须至少比硬截止早五秒，实际实验应保留原协议更长的保存、验收和回收时间。
- `repair_seconds`：累计最多 5,400 秒，包括修复、回归、提交、恢复核验；
  `max_attempts`：整夜最多两轮。临时重试也计数。失败的重验也消耗预算。
- `command_seconds`：单条命令上限，始终取单命令、剩余修复预算和原工作截止的最小值。
- `phase`：单阶段计划的 PREPRODUCTION / PRODUCTION / MAINTENANCE；多阶段使用
  `stages=[{"id":"preflight","phase":"PREPRODUCTION"}, ...]`，按冻结顺序执行，
  不允许生产后倒退到生产前。各阶段共用一个修复账本和预算，不得另开计划获得额度。
  task hook 通过 NIGHT_STAGE/NIGHT_PHASE 路由到原阶段入口；生产前阶段不得包含生产计算。
  每阶段可冻结更早的 `deadline`，不能晚于 work_deadline；实际接入时必须填入原协议
  的工程、计算、报告截止，适配器内部的更严格截止仍继续生效。
  新协议默认使各生产阶段共用计算截止；耗时预测另作风险信息，不将预测时刻填成deadline。
  若确需更早硬界，写明安全理由并检查整条链的一致性。旧已冻结deadline不自动变更。
- `repair_files`：逐文件列举可编辑的工程脚本/新增回归文件，无目录通配符。
  不得把 core、RL、训练目标、配置、旧验证器或旧测试列入该范围。
- `production_repair_files`：默认空。只能是 repair_files 的明确子集，用于生产期间
  已隔离的启动/外层运行保障代码，不能包含冻结计算的任何依赖。未登记则生产中禁止源码修复。
  新旧提交、变化文件和验证凭证全部留存，不修改旧 source manifest 来冒充同一源码版本。
- `protected_files`：科学协议、配置、数据/模型清单、验证器和修复适配器的 SHA256。
  与可编辑范围互斥。实际科学依赖必须完整列举，不可只保护一个摘要而不复核其绑定。
- `commands`：task/repair/validate/restore 的 argv 数组，不经过 shell，stdin 关闭。
  Python 修复/验证/恢复 hook 必须是仓库内被保护的源码。修复适配器本身不能夜间自改。

源码范围检查同时覆盖 Git 跟踪文件和非忽略的未跟踪文件。既有用户文件保留，暂存区
已有修改或执行源码不干净时拒绝启动。修复不得删除文件、越范围修改、改分支、改
remote 或自行提交。监督器只暂存已验证的修复文件，保存完整 staged diff，检查后
创建新的本地提交；不 amend、不 rebase、不 force push、不操作 Tag/main。
提交后再次验证工作区、父提交和恢复门槛。异地备份单独记录 PUSH_PENDING；后续
交付按既有最多两次、每次三十秒规则补推，不能让网络重试吃掉计算窗口。

范围检查是受信任适配器的工程防误改机制，不是运行恶意脚本的安全沙箱。睡前必须
审核 hook 和其实际工具权限；不得在适配器中启动逃离原生 Job 的外部服务或后台代理。

## 子命令凭证协议

每次命令获得环境变量：`NIGHT_STAGE`、`NIGHT_PHASE`、`NIGHT_PLAN`、`NIGHT_PLAN_SHA256`、`NIGHT_TOKEN`、
`NIGHT_RECEIPT`、`NIGHT_EVIDENCE`、`NIGHT_DEADLINE`。最后一个是绝对命令截止。
各命令将唯一 JSON 写到 NIGHT_RECEIPT，至少回传本次 `plan_sha256` 和 `token`。
旧凭证、缺失凭证、退出码与分类不匹配均拒绝。stdout/stderr、启动原生身份、退出
回收凭证、每条动作和回传凭证 SHA 都独立保留，不覆盖失败证据。

task 成功：exit 0，`status=COMPLETE`；
临时故障：exit 75，`failure_kind=TRANSIENT`；
普通工程故障：exit 76，`failure_kind=ENGINEERING`。
两类故障必须有具体 `reason` 和 `processes_stopped=true`，不能用这种分类包装
未知退出、OOM 导致的隐式批量调整或科学异常。任务必须先停止派发、保存完整状态、
退出自身 Job。独立停止核验仍由真实原生进程机制承担。阶段完成后发布
STAGE_FINISHED，后续接续跳过已提交阶段，不因维护失败重跑训练/评测。
`status <计划.json>` 提供只读的状态、次数和耗时汇总。

repair 成功：exit 0，`status=REPAIRED`；不得自行提交或修改旧实验身份。
validate 成功：exit 0，checks 内以下项目必须全部为 true：

- `regression`：原失败复现用例以及新增回归通过，禁止删测试或降标准。
- `full_required_checks`：本阶段原协议要求的检查全部通过，不能用局部 PASS 替代 G1/G5。
- `scientific_semantics_unchanged`：冻结规则、目标、样本、种子、统计标准不变。

生产阶段额外要求 `repair_outside_frozen_dependencies` 和 `scientific_state_unchanged`
均为 true：真实读取冻结依赖清单逐文件证明修复范围在其之外，并核对已有科学产物。
不能仅根据文件名或注释判定“工程改动”。无该证明时停止，不进入提交/恢复。

restore 成功：exit 0，checks 必须全部通过：`inputs_verified`、
`complete_state_verified`、`source_compatible`、`counters_verified`、
`no_duplicate_work`、`processes_stopped`。这些是实际域检查结果，不能无条件填 true。
训练恢复须包含模型、Adam、所有 RNG、活动对局、课程、计数和预算；只恢复权重
不算通过。报告维护应检查原始结果、统计产物与冻结源码，不能重跑科学计算。
无 checkpoint 的初始准入可以证明“尚无已提交工作”，不能伪造一个恢复成功记录。

## 中断、预算和安全退出

不可变事件链绑定计划 SHA，修复先记 REPAIR_STARTED，所有验收后才记
REPAIR_FINISHED。两轮共享累计墙钟预算；重启不丢弃失败次数、改变截止或清空日志。
普通修复/验收未通过可在剩余次数内自动再试；完整性异常立即停止。
若监督器在修复中途死亡、提交与凭证出现不确定窗口，则保留现场停止，不能猜测
修复已经完成。这种情况需要先核对实际状态，不会自动回滚用户文件或篡改账本。

`run` 启动独立父进程，用原生 kill-on-close Job 包住监督器和整棵命令树；每条命令
再用私有 Job。先挂起创建、登记原生创建 ticks、加入 Job 后才运行，防止子进程
抢跑逃逸。超时、父进程退出、异常退出都回收本 Job，兄弟进程不受影响。
绝对截止与单次运行的 monotonic 剩余时间共同约束。系统睡眠不会让旧绝对截止延后。
不设置无限等待，不依赖聊天心跳保证截止。

COMPLETE/BLOCKED 是不可变终态；再次调用不重跑已完成工作。任务自身也必须基于
唯一 task ID、原子发布和已提交 receipt 幂等接续。不能通过删除 COMPLETE/BLOCKED
或另建同一夜的目录绕过保护。应用额度耗尽、机器关机、磁盘损坏等不保证能自动修复。

## 睡前预演与验收

开发者可直接执行（不会训练）：

```powershell
python scripts/night_rehearsal.py
python -m pytest tests/training/test_night_recovery.py -q
```

预演在 `runs/night_rehearsal/<唯一ID>/repo` 创建独立 Git 仓库，使用真实 Python
子进程保存 RNG/计数，注入启动配置故障，自动修复代码、验证、提交，恢复到与连续
执行一致的最终状态，最后验证原生 Job 全部退出。保留结果、所有日志和修复提交。
不会访问真实模型、创建游戏、消耗实验种子或重写项目 Git；不访问远程网络。

每次正式夜间开始前，除通用预演外，还必须用该次最终源码、真实路径/日志/保存器、
真实控制器/worker 做该实验自己的小规模 instrument：启动→保存→故障→恢复→退出。
核验下一批样本、动作、模型、Adam、RNG 和计数；注入截止，确认全部归属进程退出，
确认已完成分片不重复发布。长路径和兄弟进程隔离回归纳入测试。
预演目录、数据、种子与正式运行隔离，不得把预演数据作为训练或留出评测结果。
通用八整数预演通过不等于任意未来实验已通过 G1 或科学恢复验收。

早晨报告读取事件账本：故障原因、修复次数/耗时、改动文件、本地 commit、每次测试
凭证、恢复位置、已完成阶段、未完成原因、远程备份状态及独立实际退出凭证。
只在有意义的阶段变化、失败、完成或确需人工处理时通知，不要求用户逐次批准范围内修复。

## 后续接入顺序与生产资格

1. 先核完整必需输入、双副本及恢复演练，验证磁盘空间、环境和路径；缺失关键输入时
   不先进入长时间工程验收或签发科学准入。
2. 明确一次实验的科学身份和本次窗口身份；跨窗口属于新授权接续，保留旧终态及账本。
   当前监督器的COMPLETE/BLOCKED仍不可重启；不能直接复制旧计划换日期续跑。
3. 最终入口的真实预演补充强制并发交错、时钟调整、提交前后崩溃、缺失/损坏输入、
   路径/编码、磁盘不足和报告失败。注入只作用于隔离夹具，不调整用户时钟或填满用户磁盘。
4. 把每个故障的原始证据、诊断、恢复点、预算扣除和实际退出关联起来；未知故障不因
   被称为“外部因素”就转为TRANSIENT。小规模通过不替代正式样本、完整Q2和科学审计。

详细矩阵和准备登记表统一维护在实验组织规范第7–8节。下一轮先按该矩阵设计小规模验证规格，
明确受测实现、资源上限、隔离目录、时间窗口和通过条件；本次不执行该测试实验。
