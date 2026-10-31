# P2 Astra 审查：有限容量编码、内存与恢复准入

日期：2026-10-31，北京时间。审查基点：`0d6165399ddb92160f94ff7f6e6ad65b3dbeb50b`。

实际 turn_context：`2026-10-31T05:17:27.658Z`，turn `01a19062-6109-72f2-882a-27888fe6ece4`，模型 `gpt-6-astra`，effort `high`。本次是用户明确要求的 Astra 审查，不是 Sol 实施回合。

## 结论与适用范围

**技术审查赞成将 San Juan 的无限容量哨兵在 P2 新输入契约中表示为79；当前实现仍不具备训练准入资格。** 79是可证明不约束合法状态的上界，不是按训练效果选择的归一化参数。修订范围应局限于该字段，两臂共享。不能因此宣称数值问题已解决、内存已通过或恢复已可靠。

本次只输出审查意见与验收条件；没有改编码、执行协议、manifest、`scientific_review_required.json` 或心跳，没有运行 optimizer、pilot、formal，也没有建立控制器。原审查阻断记录保留。后续 Sol 应在实施前登记明确的修订依据和身份，完成下列资格后才能解除生产阻断；本报告不是生产准入收据。

报告174正确区分了微型探针与完整资格，也正确阻止了未经审查的科学改动。补充审查发现：恢复检查存在无证据赋值为真的问题、E6 焦点锚点漏收角色边界通知、四环境日程消费并非全局日程前缀。这些都是 pilot 前必须修正的阻断项。

## 1. 79 的依据和允许的修订

官方 Basic Game 规则第2页分别列出四人初始船上4人和供应区75人：
[Rio Grande Games 官方规则](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf)。
`src/puerto_rico/core/catalog.py:83`、`:84` 与此一致。初始玩家没有殖民者；Mayor、Hospice、University 转移现有殖民者，不创造殖民者。因此合法四人局总量为79，任一玩家本次分配总数不超过79。Mayor 正在发放时还须计入尚未落到玩家板的 received，守恒检查不能漏算或重复算这一暂存区。

`core/engine.py:278` 将 San Juan 容量设为 `10**9`；`bots/expert_pool/observation.py` 把它放入实体 kind=16、target kind=3 的第6列（从0计数）。`rl/action_codec.py:267` 已用 `min(capacity, expected_total)` 限制候选数量。对合法的 `expected_total <= 79`，无限容量和79对合法可选数量等价。这里不声称79是单个玩家实际可达的最大人数，只需要它是安全上界。

Sol 的有限修订应满足：

1. 新建 **P2 专用、版本化** 编码，例如 `expert-pool-p2-observation-v1`；P1 `expert-pool-observation-v1`、历史模型和历史 replay 原样保留。引擎哨兵、规则身份 `basic-4p-v2`、动作 schema 3 均不改。
2. 上界从 `FOUR_PLAYER_SETUP.colonist_supply + colonist_ship` 推导并断言当前合同为79。只替换明确识别的 San Juan 容量字段，不做全矩阵 clamp，不将所有大数都改成79。
3. 未识别的目标、意外容量、可见 `expected_total > 79` 等输入合同异常要显式拒绝，不能静默截断。编码器不可读取隐藏状态总和来决定输出；79是公开规则常量。
4. flat 必须由修订后的同一 entities 构造；padding、mask、其他列逐元素不变。新合同传递到 frame、checkpoint、评测收据、源码冻结和恢复身份，不只改文档名称。
5. A/B 都从新的工程随机模型和各自预登记初始化开始；旧 probe/full01 模型只保留为失败证据，不接续为 pilot。七专家及四个留出配置继续用原受验输入和资产。

必要测试：Mayor 四座位，0/1/78/79 的分配上界夹具、San Juan 被选前/中/后、非 San Juan 槽位未满/已满、无 Mayor micro 的观察；逐元素差异只能落在上述字段。上界夹具必须满足对应规则/微动作前提，不能把资源超量的随意造局当合法状态。另测超过上界拒绝、旧合同恢复拒绝、隐藏字段扰动不变、flat/entities 等价、mask 与语义动作/replay 不变。

## 2. 数值资格不能只看 finite

已复读原始 stdout：A probe02 的平均 loss 为 `8.387019264e10`、裁剪前梯度 norm 为 `2.2151579828224e13`；B probe03 虽 loss 约0.0183、旧 value 约1.04，裁剪前梯度 norm 仍约 `1.2691485918448e13`。**B 并未因为 value 较小就通过数值审查。** 现有证据没有完成受控因果实验，不能断言替换79已消除全部异常。

当前 `Trainer.unit()` 只检查 loss/梯度/参数 finite，并做梯度裁剪。巨大有限数仍会通过；裁剪也不等于有效学习。Sol 应先冻结独立数值资格夹具及检查规格，再运行修订后的两臂资格：

- 记录各字段范围，确认无无限容量哨兵泄漏；逐模块激活、合法 logits、value、return、policy/value/entropy loss、裁剪前后梯度、参数更新量、ratio/KL/clip fraction。分项记录，不能只保留均值掩盖尖峰。
- 原始与新编码的受控同输入前向对照可作为缺陷定位证据；旧版反向探针已有失败记录，不必继续扩大旧版优化计算。
- 在第一次 optimizer step 前按保存 mask 重算所有行为 log-prob，仍使用 `atol=rtol=1e-5`。完整更新后复查参数与 Adam 状态有限；clip 后 norm 符合既有0.5约定，不能用放宽 clip/容差掩盖异常。
- 重新跑 A、B 各完整2048样本更新及后续冷恢复资格。若仍有极端梯度/数值尺度异常，保留分层诊断并再次审查；不允许仅以“没 NaN”放行，也不要临时增加归一化、改初始化、学习率或奖励。
- 不应要求修订前后神经网络 logits 相等：输入数值已明确改变。必须相等的是其余输入、可见信息、mask、规则行为，以及同一新版本的恢复结果。

## 3. 内存：真实失败原因和未覆盖峰值

`qualification/full01/A_base/.../stderr.log` 给出的失败瞬间：

| 项目 | 实测 | 门槛/解释 |
|---|---:|---|
| 作业树 RSS | 3,669,024,768 B，约3.42 GiB | 小于6 GiB |
| 系统可用内存 | 6,376,206,336 B，约5.94 GiB | 小于6 GiB，差约63.2 MiB |
| CUDA allocated | 156,958,720 B | 未触及4 GiB |
| CUDA 空闲 | 7,066,353,664 B | 大于1.5 GiB |

这是系统可用内存门槛触发，不是已证明的作业内存超限或 GPU OOM。原停止行为正确。差额虽小，也不能放宽门槛；同一桌面环境下留量过小可能反复失败。不能擅自关闭用户应用或把迁移 CPU 当成已批准的替代。

代码风险与修订要求：

- `Trainer.resources` 在模型和 workers 初始化之后才建立；`Resources.check()` 主要在采样/更新中执行，**初始化、worker spawn、snapshot、CPU clone、压缩、双副本写入、冷加载**的峰值没有完整覆盖。必须从真实入口启动外部监测，覆盖整个作业树及这些阶段。
- `training()` 保留 `saved` 和上一轮 `snapshot` 的引用；`cpu_state()` 又 clone tensor，workers snapshot 会传回全部专家状态。应测清对象生存期，提交并验证后及时释放不再需要的引用，避免新旧全量状态长期重叠。不能删除恢复所需 RNG、微动作队列或事务状态来省内存。
- `FrozenExpert` 的 M 权重已有进程内缓存，不能重复承诺“加缓存即可解决”。Evolver 实例的只读数据与可变 VM 状态需要量化后再优化；任何共享仅限已证实只读部分，不能共享可变 RNG/队列/阶段。不得直接修改冻结专家原件。
- `P2_SCOPE_PID` 当前绑定内部 Python 进程。生产资源和退出监控还需覆盖 Windows venv launcher、原生 supervisor、子进程与 owner 死亡后的 Job 成员，身份用 PID+创建 ticks；不可把该内部 RSS 总和写成完整外层作业证明。
- 在已冻结两 worker、四环境、2048/256、GPU FP32 条件下，分别完成两臂初始化、连续全长更新、双副本保存、关闭后冷恢复；报告 sampled minimum system/CUDA free 与 maximum RSS/allocated/reserved/peak，说明采样周期。外部原生监控负责补足 Python 检查空档。

准入仍保持 RAM≤6 GiB、系统可用≥6 GiB、CUDA allocated/peak≤4 GiB、空闲≥1.5 GiB，C/D盘余量15/30 GiB。若私人电脑正常占用下无法稳定满足，停止依赖计算并保留恢复点，不减 batch/env、不改门槛。

## 4. 恢复与事务：阻断项

### R1：partial 只是字段，尚未实现可用的中断恢复

位置：`rl/expert_pool_p2_train.py:224–348`，`scripts/expert_pool_p2.py:162–203`。

异常时只执行 `trainer.close()`，不会发布 partial；现有 `save()` 只允许 update+1，不能保存同一更新内的新进度。optimizer 可能已更新部分 minibatch，但 snapshot 没有 epoch/permutation/minibatch 游标。直接拿中途权重重新跑四个 epochs 会重复更新、改变实验。更新末尾先递增计数/清空 partial 后又调用资源检查，异常还能发生在“内存中已完成、事务未提交”的间隙。

必须区分采样、待更新、更新中、待提交、已提交，绑定 policy version、事务 ID、完整 rollout 的 mask/log-prob、RNG 和日程。采样中断在确定 barrier 发布一致的 partial；发出动作但未收齐 worker 回复时不得拼接成一致快照。

更新中断可选并预登记一种正确方法：

- 精确保存 optimizer、epoch、既定 permutation、minibatch 游标和全部 RNG，继续剩余优化步；或
- 保存不可变的完整 rollout 与更新开始前 model/optimizer/RNG，中断后整个**未提交的更新阶段**确定性重放，废弃且保留旧 attempt 证据。

第二种不等于丢弃部分 rollout，也不把已提交单元重跑。两种均须证明与不中断路径一致。遇到 worker 强制死亡而无法获取完整 barrier，只可从最后有效事务恢复，保留丢失尝试和实际耗时，不能宣称任意指令位置零丢失。

### R2：restore/validate 把未验证项目直接置 True

位置：`scripts/expert_pool_p2.py:466–538`。

`restore()` 查源码和 checkpoint 文件 SHA/链，但没有完整加载并验证恢复语义；随后 `dict.fromkeys(..., True)` 直接标记 `processes_stopped`、`regression`、`full_required_checks` 等。正式/TEST 的完整计数也没有对应严格验证。**必须删除这种无证据放行方式**，每项绑定真实检查和证据哈希；未做就是 PENDING/FAIL，不能伪造通过。

核验至少覆盖：run/arm/seed/contract/manifest/执行冻结身份、样本=更新×2048、各阶段精确清单、逐单元状态和 replay、四个环境及各专家状态、权重 SHA、全进程退出证明。缺一个 TEST 块、缺一锚点、缺一次 replay 都须使完整验收失败，不能由 summary 文件存在来替代。

### R3：双副本、保存期间中断与存储持久性

位置：`scripts/expert_pool_p2.py:56–159`。

当前链式收据和保留两份滚动 checkpoint 的方向合理，但读取 `get/latest` 会补写缺失收据；这不是只读审计。只有一个副本有效时，目前 checkpoint 缺副本直接失败，也尚无经受验的修复/恢复事务。保存主 checkpoint 使用最终 UUID 文件名直接写，关闭后未显式 fsync；在“收据已发布”前必须确立可恢复的持久化顺序。

必须分开只读验证、缺副本修复和提交恢复：生成一次规范字节，写临时 checkpoint、flush/fsync、验证并发布，复制独立备份并核验，再发布提交收据；重新执行同一事务幂等。保留未提交文件/attempt，不把孤立文件算有效进度。双副本冲突或均损坏停止；单一有效副本恢复须登记来源、修复身份和证据，不能静默覆盖冲突副本。只在新事务可靠后回收本轮冗余快照，里程碑与收据保留。

故障注入覆盖保存前、主文件写到一半、复制中途、第一/第二收据发布之间、提交后回收前、重复派发、单副本缺失/损坏、双副本冲突。每次恢复后最终计数恰好一次，旧 attempt 可追踪。

### R4：冷恢复比较范围不够

`scripts/qualify_expert_pool_p2.py:63–100` 当前拟比较两个 update 边界 state；成功时 partial 已为空，部分已结束游戏的动作只在 metrics 中，snapshot 比较不能独立证明完整下一批动作/样本一致。

两臂都应从最终真实入口退出全部旧进程，再只用备份恢复，比较**下一批完整动作序列、transition/episode/seat/mask/行为概率、终局记录和更新结果**。离散数据、RNG、日程与游标精确一致，FP32 模型/optimizer/样本张量按既有1e-5双容差。增加 Mayor/仓储中途 partial、采样 barrier、优化中断路径，不放宽容差。checkpoint load 必须绑定新的输入合同与执行身份，不能仅靠一个沿用的 training-v1 字符串。

## 5. 两个额外的实验语义缺陷

### S1：环境按 lane 固定桌型，不按全局日程消费

`worker()` 在结束后使用 `identities[local] + 4 * generation[local]`，而 `training_episode()` 用 `index % 4` 决定桌型。故 lane0 永远T1、lane1永远T2、lane2永远T3、lane3永远T4。实际各桌游戏长度不同，已派发/完成的集合不是预登记全局顺序的一个前缀。14项测试只数了构造出来的288行，没有核真实 scheduler。

本回合用 AST 提取当前日程函数进行无 Torch 的结构检查：四 lane 前20局的桌型分别固定为T1/T2/T3/T4；构造完成数8/2/3/1时，实际分布就是8/2/3/1。该反例是结构验证，不是实测训练分布。

修订为主进程持有全局不可变日程与下一个 episode 索引，在同步 barrier 按固定 env ID 顺序分配新局，不按 IPC 先后分配。快照保存已派发、进行中、完成及后续游标；各 lane 不再绑定一个桌型。完整288行派发块满足各72局，截止时报告派发前缀、完成子集和最多四个在途局，不能强称完成局也恰好25%。测试必须让四 lane 游戏长度不同、同时结束、乱序返回、冷恢复，检查无重复/遗漏且分配清单一致。A/B共享日程定义，不要求不同策略完成完全相同局数。

### S2：E6 焦点锚点漏收对手的角色边界

位置：`scripts/expert_pool_p2.py:230–260`、`rl/expert_pool_p2.py:154–184`。

评测焦点 `focal` 在 `Lane` 创建并初次推进之后才创建，且不在 `lane.bots` 通知集合中。它只在轮到焦点行动时 `notify()`，因此漏掉初次推进及其他玩家选角色的边界。冻结适配器 `observe_role_boundary()` 明确要求每位玩家选择角色前更新 DNA 阶段。E6 的锚点可能因此与 P0/P1 受验专家行为不同。

本回合用当前 Lane AST 和通知 spy 做纯控制流验证：推进经过actor1→actor2→actor0时，lane内专家得到 `[1,2,0]`，外置focal仅得到 `[0]`。未运行游戏策略或 optimizer。

修订为在任何推进前注册焦点专家为公开事件/角色边界观察者，但保留焦点动作控制方式；每个边界按原受验包装器去重。四座位、初始阶段、所有选择角色、Mayor/仓储微动作与恢复都须和原冻结专家参照轨迹一致。不要借此改写 Evolver 本体内部既有调用次数。

## 6. 截止、性能预算与统计交付

- `budget()` 读 `metrics.seconds`，不含 snapshot/保存；评测 `seconds` 也在 put 前取值。持久化完整单元耗时，包含IPC、推理/更新、replay、双副本提交和资源检查；启动/关闭及必要维护另计。正式估时仍为768个更新+1680个四座位评测块，乘1.5再保留2小时，不用合成吞吐代替。
- `context()` 对所有角色统一使用 compute_end，导致07:30以后本该执行的只读退出核验/收尾验证也被禁止。按行为区分计算、内容/写入、Git和只读退出截止，过期审计不得顺便通过 get/latest 补写文件。
- heartbeat/agent response 等待循环每次重建 `Deadline`，没有持续持有等待开始时的 monotonic 截止。需要长期有效的单调时钟预算、原生绝对截止及回拨故障演练，不能只依靠每个 PPO 单元的600秒。
- `Workers.exchange()` 的 send、初始化和大型 snapshot 传输不全受其120秒 poll保护；constructor 在 try/finally 之外可能部分创建成功后异常。实际入口需证明启动失败清理、worker退出、IPC卡住、owner死亡、重复心跳和原生Job回收。不允许用当前 read-only 审查冒充这些演练。
- 现有 summary 只读六个learner模型，缺完整锚点报告、分数和成本等交付；validate 也没有确保2688局锚点齐全。完整6720 TEST和576 DEV必须按冻结清单核身份、动作replay和计数。统计另用可手算夹具验证符号、四座位块、训练seed/游戏seed层级、六个非劣约束与缺失拒绝；完整但未达门槛须和资料不足的 INCONCLUSIVE 区分，不能以辅助指标改写结论。
- 正式评测的压力桌/锚点运行路径也要做受验块耗时和资源资格，不能仅假定 DEV 较慢。枚举名单、余数和座次配额应在开跑前固化并测试，保留游戏种子块结构。

## 7. Sol 接续的顺序和放行条件

| 闸门 | 必须完成 | 通过证据 |
|---|---|---|
| G0 修订登记 | 新P2输入合同、差异、失败账本继承、保持旧资产/窗口；实际Sol/xhigh | 独立修订记录及旧/新身份，不覆盖原失败状态 |
| G1 编码和语义 | 仅San Juan容量改79；S1全局日程；S2焦点通知 | 差分、信息隔离、四座位、日程错序/恢复、专家轨迹测试 |
| G2 恢复实现 | R1–R4，幂等提交、真实检查替代硬编码True | 明确事务状态机与逐项证据；断点恢复无多计/漏计 |
| G3 数值和资源资格 | 两臂全长更新、初始化/保存/冷恢复全过程；原资源包络 | 新数值诊断、资源最小余量与峰值；不再出现未解释异常 |
| G4 实际入口故障与时限 | worker/owner死亡、IPC/磁盘/坏资产/重复派发/时钟/截止 | 原生Job退出凭证、PID/ticks、恢复trace；训练含保存≤600秒，评测块≤300秒，各另留120秒 |
| G5 生产冻结 | 完整检查、本地commit、源码冻结、双副本恢复、唯一计划 | 执行身份和准入收据；真实定时触发单列，不用手动回合替代 |
| G6 Pilot与正式门槛 | 先完整A/B pilot及DEV，再作含保存的预算判断 | 不降低规模/阈值；预算不够就保留正式未启动 |

G0–G2是代码和规格修订；G3–G4才运行可丢弃工程模型资格。**不能只改79就直接启动 pilot，也不能把报告175作为 G3–G5 的通过证据。** 部分资格可并行组织普通工具操作，但执行仍单主代理，不另开子代理或重复控制器。

截止仍为2026-11-02北京时间07:00停止新修复/下载/模型请求、07:30计算结束、08:00内容完成、08:10停止写入/Git、08:20退出核验、08:30全部退出。时间不足时保留实际完成项和恢复位置，不延窗、不降规模。

## 8. 本回合验证、归档与 Git 范围

读取并交叉核对报告174、P2协议、manifest、原始probe02/probe03 stdout和full01失败stderr/closed、五个P2实现/测试文件、P1编码/专家包装器、冻结Evolver适配器及规则catalog/动作mask；查阅官方规则第2页。两个无 Torch、无optimizer的 AST 结构反例执行成功。未重复运行原14项测试，未声称本次通过新的训练或恢复资格。

本回合新增仅 `prompts/prompt136_EXPERT_POOL_P2_ASTRA_REVIEW.md` 和本报告。开发分支 `codex/night-auto-recovery`；原33个未跟踪历史文件保留，不纳入提交。报告与Prompt按新规则接续编号。代码基点0d61653未改；不合并main、不建Tag、不启动训练。审查文档的新增commit与push结果以本回合最终交付记录为准。
