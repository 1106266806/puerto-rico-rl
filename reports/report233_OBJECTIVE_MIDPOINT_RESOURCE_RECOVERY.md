# 旧P目标对照：中期内存保护与恢复

2026-11-06，北京时间。继续执行prompt166已授权的
EXPERT_POOL_OBJECTIVE_REFINEMENT_01，真实Sol6.1/xhigh，单主代理。

18:40左右，中期评测触发原系统可用内存6GiB保护线。独立外层记录：
minimum_system_free=6409351168字节（约5.969GiB），maximum_tree_rss=5369556992字节
（约5.001GiB，低于原6GiB整树上限）。据原分类器核实为
external_system_memory_pressure；不修改原运行保护线，不结束其他应用。

九条完整训练游标均为64/128，共576次更新、1179648微步。主资产和F盘独立副本
的全部九个当前完整检查点，以及144局中期评测和52局最终基线评测的回执和载荷
逐一核SHA通过。下一未提交组为midpoint/A_s0/H_role/D2/000；未提交组不计正式局数。
中期144局和基线52局属于同一7040局DEV预算，不另加局数。

独立原生双快照核验4889个登记身份全部退出，survivors/unknown/exclusions均为空。
旧监督器原生封闭回执另确认其4355个子树身份均退出。独立证明位于
control/resource_exit02.json；完整性细表位于control/resource_integrity02.json，
两者经objective_ops写入D/F；不把本报告写入者的退出包含在旧进程退出证明内。

失败外层资源日志的187365个已落盘样本连续、SHA链正确，最大采样间隔约0.407秒。
monitor_result记录187366个样本：继承监控的异常路径留下最后一个触发样本未落盘，
触发时资源极值保存在原monitor_result。保留所有原件，不声称失败日志全量完整，
不重建不存在的最后样本。修复objective_monitor：触及原内存边界时先fsync当前
采样，再由原监控触发停止；原6GiB比较和停止行为保持。

objective_resource_wait支持显式attempt隔离每次回执、共享原生owner锁拒绝不同
attempt并发、绑定冻结历史中的累计原因计数。首轮resource_wait01及night05
证据保留；本次使用resource_wait02、resource_outer02及night06。
external_system_memory_pressure累计从8到9，outer_monitor_final_flush_loss从4到5，
原每原因最多10次不变，不改名清零。

29项定向测试通过：objective资源恢复、generalist资源等待、objective核心组件。
相关三个改动文件的Ruff与format检查通过。测试包含错误attempt、累计计数不一致、
不同attempt共享真实原生锁、系统内存下限与整树上限触发采样的即时持久化。
未重跑训练数学资格更新；数学源码、奖励、对手、种子及已有资格均逐SHA保持。

恢复资格要求原6GiB系统余量加本次观察峰值向上取整到5.25GiB，共11.25GiB，
连续两次相隔30秒达标，并保留C/D/F原磁盘余量。新启动余量更保守，运行中仍
使用原6GiB保护线。通过后使用原schema2适配器从F实际冷加载九条完整状态，
先完成恢复验证再继续原中期组；不清除失败原件、不复用旧launcher、不增加预算。
本报告签发时冷恢复尚未执行，实际等待/派发/恢复证据以后续control回执为准。

北京时间11月9日07:00修复、07:30科学、08:00报告、08:10写入/Git、08:20外部
核验、08:30全部退出的绝对截止均不变。全量估时及GitHub连通性不否决已授权计算。

Git：codex/next-generation-ai；origin为1106266806/puerto-rico-rl。
本次仅提交恢复代码、对应测试与本报告，保留原33个未跟踪历史Prompt。
提交和正常推送回执存control/resource_recovery02_git.json。
未触碰main、未创建或移动Tag、不自动部署；Merge由用户决定。

归档：沿用prompts/prompt166_OBJECTIVE_REFINEMENT_IMPLEMENTATION.md；
本次报告reports/report233_OBJECTIVE_MIDPOINT_RESOURCE_RECOVERY.md。
