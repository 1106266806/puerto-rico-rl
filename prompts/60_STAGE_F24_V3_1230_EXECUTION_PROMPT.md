# F24 v3：修复后冻结模型课程对照，9月29日12:30前交付

本文件保存本轮实际执行规格。实施者为GPT-6 Sol xhigh。研究问题为：从固定F21 r0A权重及Adam继续训练，相同新增样本下，原F4课程A与80%原课程加20%冻结r0A/r1A/r2A对手池B的差异。两臂均为标准PPO，额外角色熵为零；D0保持冠军。

## 身份与时钟

- 起点：已推送并验收的并发初始化修复提交`2fa757208f983e1a316315868b6403efb7e147fd`；分支`codex/stage-f24-v3-1230-execution`。
- 协议`stage_f24_frozen_pool_curriculum_v3`，目录`runs/ppo_baseline/stage_f24_frozen_pool_curriculum_v3`。修改源码前原子建立manifest。原起点不得重置。
- 北京时间2026-09-29 12:30为绝对截止；11:30结束评测，12:25结束G5计算，12:29开始最后强制回收。不叠加旧9小时上限。实现、验收、网络、暂停和归档都计入窗口。
- 旧F24 v1的`NEEDS_HANDOFF`、v2的`INVALID`及所有运行文件保持原样；不得删final、复制旧READY或续用旧时钟。旧v2没有已提交update，但pilot初始化曾启动，实际episode游标未知。

## 必要适配与来源

只更新现有三个F24入口、对应测试及执行说明。更换v3协议、目录、时钟和独立`f24_v3_g1/g5`缓存。保留修复后的独立临时文件、fsync、读回及不可覆盖原子提交。训练算法、课程、模型、规则、统计阈值和F20–F23源码不变；`stage_f24_state`通过完整恢复身份区分版本。

逐项核验F24 v2 manifest、seed/input/source manifest、READY、pilot spec、初始化记录、波次与watchdog、final哈希。旧源码按冻结manifest及本地提交`16e9701769f27c2500ffb75f312e8c4cf624594d`核验。确认无已提交update；旧v2全部八个namespace按预留范围排除，初始化实际用量未知，不能伪称未使用。继续排除v1、F23及仪器空间。新正式namespace从300000000逐整数扫描，每项最多10000个候选，精确判断有界等差数列相交。仪器沿用960000041、步长1000003、8196个episode预留，记录实际游标。

父checkpoint为F21 v3 r0A终点，SHA-256为`580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`，历史样本2348576，update1153从checkpoint读取核验。六运行`s0A/s0B/s1A/s1B/s2A/s2B`均重新加载相同父模型与Adam。每update为512×4=2048样本，标准PPO额外熵系数固定0。A使用原F4五组课程；B使用80%原五组加20%冻结P0/P1/P2，池组成`P0³/P1³/P2³/P0P1P2`固定轮转。B终点池learner样本占15%–25%，非池内五组归一化后通过原floors。

## 验收、预算和执行

先执行`python scripts/train_stage_f24.py --mode preflight --workers 4`。G1必须完成全量pytest、全范围Ruff、F24格式检查、`mypy src`和三个入口、compileall、10局随机整局、2seed跨进程replay。保留五组collector轨迹等价、A/B真实两次update与跨进程恢复、事务提交、四worker控制器、暂停/排空/watchdog、64局整局回归。增加v3拒绝旧身份、旧v2来源及完整预留排除、并发初始化重入、preflight不可变复入、本地提交准入测试。冻结源码后只暂存本轮文件并本地提交，验证commit可读、源码受跟踪且工作文件一致。GitHub正常推送最多重试一次、每次限30秒；失败记PUSH_PENDING并继续已授权计算。工程或本地提交失败停止。

随后执行`python scripts/train_stage_f24.py --mode all --workers 4`。六个父模型pilot克隆各16384样本、8次update，四路/两路两波；用PARENT和pilot s0B作336个四座位分片校准。只以完整活动时间和receipt估算，不用效果选档。训练周期取两波完整墙钟与稳定update外推较大值；评测估计取校准墙钟×4704/336、逐桌最大完整分片耗时外推、历史`13461.218173×4704/6144`三者最大值。保持1.25安全系数，训练截止为评测截止减900秒排空再减1.25×评测估计。仅在每运行131072和262144样本中选择最大可行档并一次冻结；不可行记BUDGET_INSUFFICIENT，不缩减重复、评测和安全系数。

正式六运行从父checkpoint重新初始化，按每65536样本屏障推进，先四路后两路。`latest.json`是唯一update提交事实；保留当前、上一代、N/2及N里程碑。恢复校验历史屏障当时receipt，只补当前屏障缺口。半update、损坏checkpoint、身份冲突不自动重跑或回退。

训练完整后评测PARENT与六终点，在F4原13桌及F23除D00外15桌、24个新seed上执行4704分片/18816局。D00与M3核验语义相同，只保留一个权威任务。顺序为seed_index、冻结桌型、固定模型顺序；P0/P1/P2始终是原冻结模型。完整前只读数量、完整性和耗时，不看部分效果。

完整数据形状`(7,28,24,4)`。主桌固定D01/D02/D03/H01/H02/H03，报告B−A、B−PARENT、A−PARENT；先配对seed/座位，再均值四座位；10000次交叉bootstrap，统计seed24024，共用重复与seed抽样。保留原机械`evidence_label()`门槛；24seed只给探索性线索。非COMPLETE均NOT_ASSESSED，始终NOT_AUTHORIZED晋级。

## 暂停、安全和交付

初始化最多300秒，update或分片最多900秒。阶段截止前900秒停止派发，等在途提交并有界回收。主动暂停命令`--mode pause`；明确请求恢复时`--mode all --workers 4 --resume-paused`。暂停计入原时钟。未知退出、非法动作、空mask、NaN/Inf、损坏或身份冲突保存证据停止。watchdog仅操作PID和创建时间匹配的自有进程；控制器退出也回收登记子进程。只有进程退出、锁释放才提示安全合盖。

G5重复完整工程检查并核验模型、历史输入和全部分片；失败不能给有效效果标签。Prompt按当前序号归档为本文件；终止后新建Report64，列实际时间、样本/update/课程、pilot/校准/评测数量、预算、统计或缺失、G1/G5、哈希、Git及安全停止证据。worker累计活动时间与墙钟分开，未知值保留null。源码与报告分别本地提交，正常push失败记PUSH_PENDING。保留33个历史未跟踪文件；不合并main、不建Tag、不自动晋级或启动下一轮。
