# F24：冻结模型对手课程对照——原计划与继续执行规格

本文件完整记录本轮实际采用的执行协议。原 F24 计划与后续 F24 继续执行规格共同约束此轮；后续规格补齐了课程适配、事务恢复、控制器和停机细节。执行身份为 stage_f24_frozen_pool_curriculum_v1。F24 是标准 PPO 的课程对照，两个臂均不启用额外角色熵。D0 保持冠军，不自动晋级模型，不合并 main，不创建 Tag。

## 时间、来源和 Git 边界

- 已有实验 manifest 起点 1790532645.349，即北京时间 2026-09-28 02:10:45.349。评测截止 1790557200.0，即09:00；总截止 1790560800.0，即10:00。不得重置原时钟。实施、GitHub 排查、测试、pilot、训练、评测、暂停、归档均计入。
- 最多四 worker，每个一 Torch 线程。初始化最长300秒，完整 update 或四座位分片最长900秒，阶段截止前900秒停止派发并排空。最后一小时保留最终检查与交付。10:00前结束计算进程，给10:30出门留30分钟。没有核实 worker、控制器、验证进程退出及锁释放，不得声称可安全合盖。
- GitHub 先前待备份提交已有 runs/maintenance/github_backup_recovery/20260928_verified.json 核验，远程至 1acc9ebd230250729a4f81dac2137b5d667a6e07。manifest 内 PUSH_PENDING 是历史字段，不篡改冻结起点；另存恢复核验记录。F24 源码冻结后正常 commit/push，网络失败最多重试一次，可在单次 push 使用 HTTP/1.1，不改远程或强推；仍失败则停止正式训练并记录 PUSH_PENDING。
- 从 codex/stage-f24-frozen-pool-9h 分支工作，保留33个既有未跟踪历史文件。仅添加 F24 脚本、测试、配置、执行文档与本轮 Prompt/Report；F4、F20–F23执行代码、规则引擎、历史产物不变。

## 六运行、起点和课程

- 运行顺序 s0A/s0B/s1A/s1B/s2A/s2B。先四路 s0A/s0B/s1A/s1B，后两路 s2A/s2B。每次 update 为512 steps×4env＝2048样本；segment 为65536样本。pilot 六运行各16384样本、8次update。正式每运行 N 只能是131072或262144，由完整 pilot 实测选择一次。
- 六路均从 runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt 的同一父模型与 Adam 初始化。父哈希 580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349，历史 global steps 2348576；父 update_count 必须从 checkpoint 读取和校验，不用步数除法推算。不改基础 PPO 配置 total_env_steps；保持网络、学习率、terminal_rank 奖励、非终局零奖励和正式 schema。
- A 沿用冻结 F4 五组课程。顺序为 ANCHOR_HISTORICAL、STRATEGIC_DUAL、MIXED_STRATEGIC_EXPERT、EXPERT_CONTROL、CONVERSION_CHALLENGE，目标比例0.25/0.20/0.35/0.10/0.10，floors 0.20/0.15/0.30/0.05/0.05。A 直接走原 F4 collector 路径。
- B 的原五组比例与 floors 均乘0.8，再加入 FROZEN_POOL 目标0.20、floor0.15。池组合依序轮转 (P0,P0,P0)、(P1,P1,P1)、(P2,P2,P2)、(P0,P1,P2)。P0/P1/P2 始终是原冻结 r0A/r1A/r2A，不随 learner 更新。不建立动态池或探索噪声。B 用 F24 局部六组调度和 collector 适配器，不改 F4 全局变量。
- 六组调度保持原 F4 floor 优先、样本欠额决策及固定 tie-break；旧五组 expected episode samples 126/181/190/182/190，新增池190，仅用于决策。真实 learner 样本从 buffer 记录，不以对局数比例代替。适配器可显式传入五组仪器配置，与原 F4 比较动作、buffer、奖励、环境、RNG。
- B 终点池样本占比须在15%～25%，非池样本重新归一化后原五组仍需通过原 floors；失败为课程完整性错误，不追加训练修补。报告池四组合实际 learner 样本分布，不宣称恰好相等。两个臂调用 F20PPOUpdater.update(buffer, flags, 0.0)，不得按 B 名称启用 F21 角色熵。

## 身份、恢复与事务提交

- F24 RecoveryIdentity 至少绑定 protocol、run_kind、run_id、arm、replicate、父 checkpoint 哈希、父 global steps 与 update_count、target、training seed、curriculum hash、原 started_at/deadline_at、source/input/seed/plan hash。INSTRUMENT、PILOT、FORMAL 严格隔离，instrument 不进正式任务；期望身份从实际文件重新计算，不从 READY 或 checkpoint 抄取。身份错误须在加载权重前失败。
- 新运行只继承父模型、Adam和历史计数，另建 F24 环境、RNG、活动对局与课程计数。恢复时先验证指针/哈希/身份，严格加载模型和 Adam，恢复课程、环境、活动对手，最后恢复 Python、NumPy、Torch、环境与对手 RNG，补齐 receipt/里程碑/progress，之后才可下一次 update。
- 单次 lease 必须恰从当前已提交样本前进2048且不超过 target。用 RoleSidecar 收集512×4角色 flags，验证动作与 flags 形状(2048,)，进行额外系数0的标准 PPO；检查模型、Adam与指标有限、collector健康、episode上界及样本记账。payload 保存模型、Adam、collector、活动对手、课程、全部 RNG、任务身份、全局与新增计数、已知遥测。期限包装退出后再保存环境；异常后 worker 退出，半 rollout/半 update 不算完成。
- 每次 update 写新 generation，临时文件 flush/fsync，读回比较全部关键字段及有限数值，原子移成 generation，再原子提交 latest.json。该指针是唯一训练提交事实。指针后崩溃恢复补 receipt、N/2及N里程碑、progress；无法精确恢复的保存耗时保留 null。无指针 generation 不计数、隔离但不自动晋升；已提交文件损坏立即停止，不回退。指针保留当前和上一代；清理前核验 receipt、里程碑与路径范围。不可变 JSON 比较 tuple/list 等价、字典键顺序无关、数组顺序保留、标量类型区分，拒绝 NaN/Inf 与隐式对象转换；等价重复写入不改变原文件哈希或 mtime。
- 复用通用 STARTING→IDLE→BUSY→RETIRED worker 生命周期，READY 前禁派发；worker 同时最多一个 lease；ACK 必须匹配 worker、lease、任务和磁盘提交。EOF、超时、ACK 丢失先有界回收自有 worker 再核对提交事实；已提交只计一次，矛盾 ACK 和损坏文件停止；未知退出不自动重试。单次读取 now 建立统一请求与 lease 截止，派发关闭后有明确排空完成条件，不能无限等待。
- 主动暂停使用唯一请求 ID；停止派发、等待完整在途 update/四座位分片、回收 worker、记录缺失与时间账本、消费请求、释放锁后才显示安全合盖。显式恢复沿用原时钟和提交事实，不重新 pilot/定N；未经主动暂停的睡眠或未知退出保全结果并交接。
- 在长计算或验收前建立独立本地 watchdog，登记本轮 PID、创建时间、用途及父子关系。只对身份匹配的本轮进程有界终止，绝不按进程名杀所有 Python。10:00仍有自有进程时保存 HARD_STOP，不把半任务或未完验证标 PASS。pytest 不受900秒分片上限但受总截止；Git 命令有限超时。

## 种子与 G1 工程验收

- 正式空间从300000000逐整数扫描，每命名空间最多尝试10000次，采用精确有界等差数列相交检查。TRAIN_s0/s1/s2 各预留262144+4个 episode，PILOT_s0/s1/s2 各16384+4个，stride1000003；CALIBRATION为6个连续seed，EVALUATION为24个连续seed。递归核验历史已使用与预留来源，包括F23。仪器 base960000041，预留8196个episode，实际游标另存，整个预留范围排除出正式空间。episode启动前检查上界，已完成episode零learner贡献停止。
- 先通过新 collector 与原F4五组轨迹等价、两臂额外系数0与原PPO更新等价；A/B各连续两次完整2048样本update与一次update后跨进程恢复再update的模型、Adam、环境、对手、课程、RNG和计数一致。已有短rollout不能充当完整恢复验收。
- 故障注入覆盖 generation、指针、receipt、里程碑、progress；真实父调度覆盖READY延迟、连续任务、ACK丢失、死亡worker、暂停、排空和绝对截止。源码/READY变化在加载权重前失败。原F23已用seed在 D00/D03/H02/H03 × D0/PARENT 同进程与跨进程整局回归共64局，另验证F24仪器checkpoint作为E加载。
- G1与G5各运行全量pytest、全范围Ruff及格式检查、mypy src 与 F24 三脚本、compileall、10局随机整局、两个跨进程replay。独立缓存、不排除失败、不并行争用同一basetemp；规则引擎未改不重跑千局验收。源码冻结后有语义差异、身份冲突、非法动作、NaN/Inf或信息泄露即停止，不现场改算法继续同轮。

## Pilot、预算、正式训练和评测

- 六独立父克隆按四路/两路各8次完整update。pilot权重不进正式训练。训练耗时用完整两波墙钟与稳定最后四次update加固定开销外推的较保守值。校准 PARENT 与 pilot s0B ×28桌×6seed＝336四座位分片、1344局，仅看完整性和完整任务耗时，不按效果选档。
- 评测耗时预测取三者最大：完整校准墙钟×4704/336；逐桌取两模型六分片最大完整任务耗时的较慢值，推广七模型×24seed并加启动收尾；历史F23实测13461.218173×4704/6144。缺可信完整 timing receipt 或活动区间则不定预算，不能填零。
- 评测活动截止为原 manifest 的09:00。train_finish = evaluation_finish_at -900-1.25×评测估计。对 N=131072/262144，训练估计取 pilot_cycle_seconds×N/16384 与23497.130078×N/1048576的较大者；仅当 now+1.25×训练估计+900≤train_finish 才可选择。取可行档最大N，均不可行即 BUDGET_INSUFFICIENT。不减少重复、桌型、种子或延长截止。预算、N、任务表与READY一次冻结，恢复不重新pilot或重算。
- 正式六运行重新从父 checkpoint 开始，按每65536样本屏障、先四路后两路；六路精确到齐后提交屏障，只补落后运行，越过未完成屏障是协议错误。不根据中途表现停臂或评测中间checkpoint。通过课程验收后冻结六终点哈希。
- 28桌是F4原13桌加F23除D00外15桌，D00和M3语义相同，仅M3为权威任务。模型顺序 PARENT,s0A,s0B,s1A,s1B,s2A,s2B。任务顺序 seed_index→固定桌序→模型。24新seed、四座位，共4704分片/18816局；P0/P1/P2保持父冻结身份，E只替焦点。F24新验证器核验四座位、排列、模型及对手哈希、真实终局、有限值、action/RNG/terminal摘要和来源；完整原子提交前不计结果。所有分片完整前不读取部分效果。

## 固定统计、状态和交付

- 完整数组形状(7,28,24,4)。比较 B−A、B−PARENT、A−PARENT，先同seed、座位、对手顺序配对，再四座位均值，得到(3,28,24)。主要桌型 D01/D02/D03/H01/H02/H03 等权。10,000次交叉配对bootstrap，统计seed24024，共享重复和原始seed抽样安排；PARENT三次引用不制造三个训练重复。旧96seed函数不能直接用。报告28桌、原M7–M12、专家桌、五控制桌和逐重复。
- POOL_CURRICULUM_FOLLOWUP_CANDIDATE 要求B−A和B−PARENT主排名改善均≥0.10且95%区间下界>0；至少两个重复B−A>0且全部≥−0.10；B−A/B−PARENT在M1/M2/M3/M4/M13排名下界≥−0.10、首位率下界≥−0.03；B−PARENT全28桌排名点估计≥−0.10且宏平均下界≥0；训练、课程、评测、恢复、G5全通过。B−A主指标通过但其余不足标 POOL_SIGNAL_WITH_RETENTION_GAPS；若仅A−PARENT满足同样主和保留门槛标 STANDARD_CONTINUATION_SIGNAL_ONLY；其余完整结果 NO_SUPPORTED_IMPROVEMENT，非COMPLETE为NOT_ASSESSED。全部仅24seed探索性线索，不能替代F22/F23确认；机制分层只作描述。始终 promotion_status=NOT_AUTHORIZED。
- 状态 COMPLETE/PAUSED/BUDGET_INSUFFICIENT/INCOMPLETE/INVALID/NEEDS_HANDOFF。即使未训练也要记录真实停止、缺失及归档，不为赶时间降低工程门槛。统一执行及恢复命令 python scripts/train_stage_f24.py --mode all --workers 4；status只读，其他模式共用身份、锁和阶段守卫。
- 本 Prompt按历史最大编号+1归档为56；Report独立编号预计60，实施时重核。报告列原时钟与北京时间、实现/G1/pilot/rollout/PPO/checkpoint/校准/评测/G5/归档耗时，worker活动秒单列；六路目标/实际样本、update、对局、课程与角色样本，预算证据、完整评测统计或缺失、受保护哈希前后、全部实际验证、异常、Git和安全停止。未知耗时写null。源码冻结与报告分别commit/push，只暂存本轮相关文件；保留33个历史未跟踪Prompt。不强推、不合并main、不建Tag、不自动开始下一轮。
