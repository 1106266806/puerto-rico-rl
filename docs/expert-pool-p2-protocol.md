# EXPERT_POOL_P2_01 执行协议

2026-10-31 最新用户授权：升级权限按 [Sol/Astra 边界](sol-astra-escalation-boundary.md)
执行，覆盖下文及 prompt137 中笼统“无法证明恢复即升级”的流程要求。report177 的
P2 专用类型保真修复可由 Sol/xhigh 独立实施和重新资格，不必反复等待 Astra。
已有审查/失败/manifest 不改；新工程修订和真实验收收据解释后续状态。本授权不是
恢复或生产 PASS，不解除 G0–G5、资源、科学配置及 2026-11-02 原绝对截止。

授权为 prompts/prompt134_EXPERT_POOL_P2_IMPLEMENTATION.md 中的已批准P2方案。
2026-10-31起实施，单主代理gpt-6.1-sol/xhigh，service tier缺省仅作默认。
主控制清单 runs/engineering_validation/expert_pool_p2_01/manifest.json，
SHA256 385a92786c2b6ddc46fd61bdce5b1a2f3f3ca8473d92df3642db84e611e684c5。
本轮唯一控制器是既有 scripts/night_recovery.py；execution.json登记唯一night_plan。

## 科学范围

两臂从头初始化：A两层128 MLP，B两层128/4头/FFN256 Transformer，dropout0，
双方使用P1 entities192×32及padding、action3393，独立scalar value头。
规则basic-4p-v2，expert-pool-observation-v1；不增加历史、模仿、搜索、联赛、奖励shaping。
七训练专家冻结CPU FP32；learner两臂CUDA FP32，不改变Web默认、main或Tag。
初始化沿用PyTorch层默认初始化；同种子标签，架构各自消耗RNG，不声称同参数。

Adam lr3e-4/betas.9,.999/eps1e-5/weight_decay0；gamma.99/GAE.95/clip.2；
value_loss=.5*MSE，loss=policy+.5*value_loss-.01*entropy；norm clip.5。
四环境分配到两个worker，各一个Torch线程；每环境512 learner transitions；
2048一批，minibatch256，4 epochs。单learner座位，专家动作不纳入loss。
一个learner动作至下次learner决策/终局为一个transition，micro动作同样折扣一次。
终局沿用terminal_rank；发生于专家行动也归入上一learner transition。
真实终局bootstrap0；普通rollout边界bootstrap当前可见value，不伪造终局。

每288局T1/T2/T3/T4各72局；每桌learner四座位各18局。
组合按策略ID排序枚举，组合内六种有位置的排列循环；重复ID仍独立实例。
T4的18种组合每块各4次，组合内六种排列跨块连续循环，任一前缀频次差不超过1；
不能将72局误称为包含108种组合/排列的完整笛卡尔积。
具体日程由冻结的 training_episode/opponents 及schedule.json确定，不按成绩重采样。

## 固定预算与评测

pilot A/B各131072=64个更新，DEV各288局；正式A0/B0/B1/A1/A2/B2串行，
每臂每种子262144=128更新。pilot与formal不同种子，从头开始，不接续幸运模型。
总learner样本1835008，工程夹具更新和样本独立记账。
根seed9200000，SHA256长度安全JSON子域，train/pilot/dev/test/fault/bootstrap分离。

正式6720局=六模型×672+四锚点×672；每672=六主桌×24seed×4seat+E6压力桌24×4。
含pilot DEV总7296局。T5 DEV用E59/E469，TEST用E1611/E1239，
两种重复组成等权。TEST仅在六个正式终点齐全后运行，argmax并固定最低ID tie-break。
逐局语义replay核state_hash；缺失/非法/超时不能算输局或换种子。

主指标六桌等权competition rank；Δ=A−B。要求点估计≥.10、双侧95%下界>0，
三训练seed至少两正，最差seed≥−.10；T1/T2/T5名次下界>−.10、胜率下界>−.05，
六约束Bonferroni单侧alpha=.05/6。分层成对bootstrap10000次，保持seed块四座位。
不足结论INCONCLUSIVE，不晋级正式版本。压力桌单列，不并入主指标。

pilot较慢完整单元耗时估正式训练、DEV较慢四座位块估正式评测；
全部预估乘1.5，加7200秒余量，能容纳在compute_end前才进入formal。
该工程预算门槛不看强度；否则完整交付pilot，formal不启动。

## 资格、恢复和证据

真实入口检验2048样本更新含保存≤600秒；四座位评测块含replay保存≤300秒。
派发额外120秒回收；两臂都要独立进程关闭后从备份恢复，下一批离散结果一致，
FP32 state/optimizer下一更新atol=rtol=1e-5；不放宽数值标准。
完整checkpoint含model/optimizer、CPU/CUDA/Python/NumPy RNG、四环境、
Evolver微队列/角色阶段/决策归属、日程/episode游标、未完成rollout和policy version。
同一rollout权重不变、批次按环境固定顺序；队列不能让过期policy样本进入更新。

初始/每32768样本/终点固定保留；滚动快照仅在新双副本事务核验后保留最近两份，
只回收本协议下被新版本替代且不是里程碑的checkpoint，所有链式收据保留。
字节只生成一次再复制，原子发布，保留未提交attempt，不重复计数。

## 监督、资源和截止

已建立本聊天30分钟心跳p2-a-b，健康静默，有意义变化才通知。
实际首次定时回合核turn_context后用experiment_ops.core.publish写heartbeat_trigger.json：
manifest_sha256、thread_id、automation_id=p2-a-b、model=gpt-6.1-sol、effort=xhigh、
origin=scheduled_heartbeat，以及实际turn_id/context timestamp和触发时间。
人工回合不能伪造。生产前须见真实触发；主代理活跃去重，不另起controller。
配置成功、人工只读和真实触发分开登记；未验证宿主容量故障告警，不声称保障。

作业树RAM6GiB/系统可用6GiB，CUDA allocated/peak4GiB/空闲1.5GiB，记录reserved；
C保留15GiB、D30GiB。资源压力停新派发保存；不减batch、环境数或样本凑通过。
CPU worker仅2，不启4worker；所有归属进程纳入原生Job及精确PID/ticks外部退出证据。
通用schema2同根因10轮，继承P0/P1最终账本；新增根因不与旧根因改名清零。
不热改冻结科学依赖；普通工程修订隔离停止、验收、本地提交重冻结；
身份/数值/科学语义/安全异常升级Astra，不自动切模型或新开代理。

2026-11-02北京时间：07:00停止修复/下载/模型请求；07:30计算结束；
08:00内容交付；08:10停止写入/Git网络；08:20外部只读退出；08:30全部退出。
新入口从manifest取所有绝对截止，禁止导入旧实验截止。
提前完成收尾后删除心跳；过期只读保全，不继续计算或延窗。
本地commit是代码备份门槛；push最多重试一次，仍失败PUSH_PENDING，不据此停已授权计算。

## 归档与规范更新

用户追加2026-10-31要求新归档用promptNN/reportNN，接续旧神经网络任务最大编号，
不重编号历史。两位最小宽度，超99自然扩展。已更新AGENTS.md，因此该治理文件
不再声称与P0/P1的旧源码快照逐字节一致；旧科学源码/资产/终态保持历史原件。
本轮Prompt为prompt134；Report从report173起，以实际占号为准。

## 已授权修订02（2026-10-31）

用户通过 `prompts/prompt137_EXPERT_POOL_P2_CONTINUITY_REVISION.md` 明确授权实施
报告175的全部修订与资格。冲突处以此节和该Prompt为准；原manifest、审查阻断、
旧probe/full01及账本保持原件。修订配置为 `configs/expert_pool_p2_revision02.json`。

P2输入合同改为 `expert-pool-p2-observation-v1`，训练状态为
`expert-pool-p2-training-v2`。仅将San Juan容量字段从10**9表示为catalog推导的79，
不改引擎、P1编码、专家或动作mask。全局日程由主进程在barrier按env ID顺序分配，
焦点专家在第一次推进前注册角色边界通知。

采样中断保存一致barrier的partial；优化中断恢复完整rollout和更新前model/Adam/RNG，
重做未提交优化阶段。checkpoint含新合同、phase、全局episode游标和原完整状态。
提交前完成fsync和双副本校验；读取路径只读，单副本修复显式登记并保留损坏原件。
旧审查阻断由新修订准入收据解释，禁止删除旧阻断文件。

G0登记、G1输入/行为、G2事务/恢复、G3两臂全长更新/冷恢复、G4真实故障/截止、
G5提交冻结和首次真实Sol心跳全部通过后才能pilot；随后按原含保存预算门槛进入正式。
资格和失败尝试独立记账，不混入科学样本。数值异常必须升级，不以finite代替审查。

完整作业树从原生入口监测，覆盖初始化、保存、压缩、冷恢复；资源与截止门槛不变。
普通工程问题由Sol/xhigh按schema2自行诊断、隔离修订、验收提交恢复，继承次数耗时。
生产中不修改冻结计算依赖；需要修改、或存在科学/身份/数值/停机异常则升级Astra。
只复用已证明适用的历史资格和已提交事务，不重启历史driver。生产入口仍以真实
G0–G5证据和绑定执行SHA的新准入收据为门槛；文档和审查结论本身不构成生产资格。
