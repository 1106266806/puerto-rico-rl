# ROLE_ECONOMY_20261103_20261105_0830

执行依据：用户于2026-11-03批准本聊天Astra方案并要求切换Sol后执行。
完整执行版本归档于prompts/prompt157_ROLE_ECONOMY_CONFIRM_AND_CONDITIONAL_LEARNING.md，
其中保留新窗口、原计划和防过度克隆补充授权。实际开发执行Sol6.1/xhigh单主。

## 固定科学定义

A任务EXPERT_POOL_ROLE_ECONOMY_CONFIRM_01，沿用已归档确认规格的全部192根、
960条五组接续、种子、DEV组合、配对和统计；新运行授权与旧specification_only配置
分离登记，新入口为role_window_control，不解锁或重写旧规格入口。
32场景块10000次bootstrap；主五桌、去T6四桌、T5单列。T5不参与准入或训练。
模型、H_role、Strategic、规则、输入、奖励和精度不改。A内优化次数均0。

学习R准入：主五桌R对S、R对B及去T6后R对B的名次改善区间下界均>0。
学习J准入：主五桌交互、J对B及去T6后J对B的区间下界均>0。
存在准入路线才启动原PPO对照P；两条均失败则停止生产学习，保留诊断与完整交付。
只属于本窗口投入筛选，不追溯旧失败、也不是校正多重检验后的普遍结论。

学习任务EXPERT_POOL_ROLE_ECONOMY_LEARN_01严格遵循Prompt157：共同母体C1M128；
512训练示范+128验证示范，M分布、不用T5/TEST、固定Strategic全程示范；
R只用非强制选角标签，J类别均匀再类内记录均匀；三个新种子，各2000次BC更新，
batch256、masked CE、Adam3e-4/(.9,.999)/eps1e-5/零weight decay、clip .5。
共享encoder/policy更新、value head冻结；BC对非选角漂移单列，不保证不变。
不为追求100%相似增加BC、重训或按验证成绩选步数。报告动作相似度与策略熵。
PPO三组均从共同母体或对应BC终点重置Adam和环境，C1M、原PPO、四环境两worker，
每更新2048 learner微步、4epoch/batch256，各128次新增更新；教师不代打、BC loss关闭。
不将教师数据伪装on-policy。全部活动路线×三种子按种子/更新/组别轮转。
终点评测H_role/argmax/sample，各六桌32场景i%4，共同新评测场景。
完整三组9408局（含Strategic192局），单模仿路线5952局；不以成绩删条件。
固定终点评测和后续投入判据见Prompt157，不自动晋级或部署。

## 资格、完整性与身份

A真实Q六桌×五组30接续+独立备份J冷重复6条+原H_role等价6条。
每个共同根+五组接续独立回放、主备核SHA后原子计完成，Q/P分开。
检查原模型digest、全typed专家恢复、四座位、隐藏隔离、Mayor/仓储微动作。
恢复/计分/资源错误先停止依赖派发，Sol按升级边界诊断普通工程根因；
继承原根因次数、原失败和源资产，不换名清零，不热改生产冻结科学依赖。
所有新增真实学习资格、监督/PPO中断恢复、完整优化器/RNG/worker对照必须通过
后才能学习；仅规格测试不等于实际资格。离散精确、FP32恢复atol=rtol=1e-5，统计<=1e-12。

真实输入依赖按主备逐文件SHA、不同文件身份及实际冷加载核验。A采用旧真实输入清单，
旧结果只作背景。代码先本地提交再冻结；A和学习分阶段冻结，后续学习新文件不属于
A执行依赖时可独立开发，不能改A冻结闭包。生产freeze记录原始字节与Git blob身份。

## 监督与时间

北京时间2026-11-05：07:00修复/下载/新模型请求截止，07:30计算截止，08:00报告，
08:10常规写入/Git/网络截止，08:20外部退出证明，08:30全部归属退出。
新窗口不复用11月3日旧lease。单元A/评测300秒、训练单元600秒、回收120秒，
完整单元需另留至少600秒审计余量；学习全量按资格实测完整单元总和×1.5+7200秒准入。
不缩量冒充完成、不延窗。监督与资源等待服从同一绝对/单调截止。
RAM树<=6GiB、系统可用>=6GiB、CUDA allocated/peak<=4GiB、显存空闲>=1.5GiB，
C/D盘>=15/30GiB；A/评测单worker，训练两worker四环境，不并行抢资源。

同聊天30分钟心跳在资格前配置；实际Sol/xhigh及manifest SHA、pending目录、唯一锁
每次重核。主代理活跃时去重；健康无变化静默，失败/完成/需操作才通知。
配置、手动只读及真实scheduled触发各自留证，不伪造触发；无人值守生产需真实触发通过。
本地原生Job与资源监控独立于心跳硬截止，延迟/重复唤醒不能新增driver。
本轮权威控制目录runs/engineering_validation/role_economy_window_01，requests为待响应目录。

确认主D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_ECONOMY_CONFIRM_01，
备C:/Users/Lenovo/PuertoRicoArtifactBackup/EXPERT_POOL_ROLE_ECONOMY_CONFIRM_01；
学习分别位于相同父目录下EXPERT_POOL_ROLE_ECONOMY_LEARN_01。
模型/轨迹另行主备；Git仅备份代码文本。codex/next-generation-ai先本地提交，
push最多重试一次后PUSH_PENDING，不单因GitHub阻止已授权计算。main/Tag不改。
提前完成封存删/停心跳；科学、工程、晋级、备份、安全与真实数量分别报告。
