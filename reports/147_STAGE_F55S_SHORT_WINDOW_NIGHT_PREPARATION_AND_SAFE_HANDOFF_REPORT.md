# F55S 短窗夜间准备、真实预演与安全交付

本轮工程准备已完成并保留证据；原计划的“只补验入口”兼容性门槛未通过，因此F55专用睡前预演、CAL及正式训练均未启动。原F55R、F55S和CONT01失败状态不改写，科学结论仍NOT_ASSESSED。未恢复旧驱动、心跳或下一实验。执行主代理真实Sol6.1/xhigh，service_tier默认null，符合既定Standard检查。

## 准入停止的真实原因

1. 原verify_source逐项要求冻结的733源文件集合完全相等；加入夜间组件后新增6个scripts/tests路径，原验证器会拒绝。未修改这个验证器、733个原始字节或旧source_manifest。
2. 旧officialbinding包含旧工作树绝对current_root和原生登记根，且绑定文件本身是核心冻结artifact。迁到独立目录会改变artifact/source身份，旧Q1又明确绑定旧source_manifest；不能只换路径便宣称原Q1已验收新运行。
3. 旧CAL的独占cal_task_manifest已存在，属于失败证据。没有覆盖、删除、重贴标签或重新分配种子来绕过。
4. 真实子进程直接调用原冻结guard_root_stage，对新FORMAL根收到原始F55 runtime root outside explicit context异常。没有替换被测函数或优化器。

以上触发用户方案中的明确停止条件：若必须改动冻结计算依赖、科学语义或现有验证器，就停止短窗准入。继承资格被保留，不会因此作废；它也不自动成为改变身份后的生产资格。完整源码集合和绝对绑定迁移需要独立协议及相应重新验收，本轮不擅自放宽。

实际运行了带计划SHA、token和私有Job的夜间监督器及F55 task/repair/validate/restore适配器。其restore回执真实拒绝，监督器终态BLOCKED，task派发0、修复轮数0、CAL0、正式训练0；没有填造恢复成功checks。门槛结果SHA：4F1D357CB9CEBEFA532343C71B954D75301EF50574462BB40ECB99CB9B4F9A0A。新night_id固定F55S_NIGHTPREP01_20261025，不重置该账本。

## 完成的实现和真实回归

从47b9409建立独立codex/f55s-night-preparation工作树；引入来源提交de1f8e0c2db9f4a389b1c7c71d7fc878ee131117中所需夜间监督、恢复凭证和无训练预演组件。上游F34加载器及其新科学依赖未迁入，不能把上游F34审查当F55恢复证据。

新准备包提供完整CAL结构/慢分层外推、仅规划时间预算、资格与60份原始失败SHA保全、兼容性拒绝和四类绑定回执。train/cal命令始终在派发前拒绝。

本机真实回归发现独立夜间组件的WinError206：长中文目录下日志目录创建、夹具回执写入及监督器读取未统一支持扩展Windows路径。保留原组件字节，复现原250/255字符目录失败，只在新组件I/O边界复用既有扩展路径方法，存储身份和截止不变。超过260字符的实际子进程、独占回执、回读SHA和原生退出均通过。733项冻结依赖未变。

最终同候选QA07：
- 准备与长路径：32测试/96 setup-call-teardown，PASS。
- 完整夜间恢复：38测试/114阶段，PASS，202.92秒。
- 原并发登记真实回归：44测试/132阶段，PASS，111.88秒；原183复现10/10，修复2/3写入者20/20，冲突/损坏/CLI拒绝保留。
- 合计114测试/342阶段全部PASS；Ruff格式/lint、mypy11源文件、全部新增Python无字节码compile通过。父QA工具实际正常退出0，整组wall351.578909秒。
- 独立无训练睡前预演PASS：保存计数4到恢复计数8，RNG/值与连续执行一致，真实自动修复/验证/本地提交/恢复/退出闭环；修复耗时7.638579秒，隔离夹具提交7fe448c3b15c9d06b5c17a0a596d50a3f573a62d。它不是项目提交或F55的PPO/Adam/环境下一更新等价证明。
- 工程科学样本/局均0。未改规则、PPO、奖励或引擎RNG，没有用通用八整数预演代替F55 instrument、完整Q1/Q2。

首次lint、类型检查、原夜间206失败、过长递归夹具产生WinError3而非目标206的断言失败，以及中间格式失败均保留。WinError3不计为206复现。修复最终从完整静态至全部回归单独通过，不拼不同候选PASS。一次维护JS解析失败发生在任何嵌套工具调用之前，单独留存未执行说明。

资格事件SHA：contract 2CD723D63317765FCD7ACB549B2EAA51EE0E03BA4C5ACC33906B79512C1E3CEE；night BFFD4240E9CF8A0C0DDF94B914B6DE017DCA0CDF5DF90B3C80E8663DD73B1347；race 43EE6CBD2762BBDDE6FB80F34AAF3C5794275994E264D7547DB49F9DED51A8B0。完整QA SHA：92D84757D5F6B1809FC150D0AA4BC1F07B7FD04742570768AF23380ECD06F7E5。

## 资格继承与时间结论

再次逐项核验原733源码rawSHA、完整开发1820/5460、Q1全12/1820/5460、bank512/128全部事务及6个pilot终点；原pilot196608样本/96更新。60份原始失败及副本与原索引全部匹配，新树原字节复制保留。没有再prepare、抽种子或重建bank/pilot。保全审查SHA：2022481B42EDE246835E4E7F6E5A6878F106150852C000D55CF646FBA76B8178。

报告生成北京时间2026-10-25T15:17:07.349090+08:00，距26日08:30剩17:12:52。获准的新规划只重标定DEV历史固定时间下限，完整CAL及慢分层仍须真实测量：
DEV预留=1.25*max(10*完整CALwall,原慢分层外推+1200)。
正式训练仍3:33:29、DEV上限2:15、完整Q2为2:47:50、回放1h、统计0.5h、审计3h、共享恢复1.5h；准入后合计14:36:19。若16:30合格准入，假设上述实测均成立，约07:06:19结束计算；这仅是条件排程。

当前CAL没有完整新实测，未借用旧CAL当资格，未查询新quota、签正式预算/lease或准入。兼容性门槛已经失败，不能凭时间算术启动。按既有Q1实测8056秒再做身份迁移后的新Q1也将错过本轮16:30门槛；不以假定加速凑准入。

完整目标保留：formal1572864/768、DEV4480/1120、Q2全12和1820/5460、固定回放224/896、10000次bootstrap、独立rawinteger/Fraction/multiplicity<=1e-12及全部740702历史SHA。原07:15停计算、07:30停网络、07:45内容、08:00工作进程、08:10外部双证、08:20交接、08:30全部原生退出不变。下一步需要先定义独立迁移/资格边界与足够的新窗口；本轮不自动启动下一轮或延长原截止。

## 安全、Git和归档

报告前已对旧9325个精确身份+167旧浮点记录、新登记134身份及所有新夜间launch记录合并为12648身份，执行双全主机Nt/SystemPID4/GetProcessTimes布局交叉；无存活/UNKNOWN/排除，68个持久锁真实可获取释放且字节不变。该历史fullproof SHA：2d60b4eb3d9ad0b7c238a92b7732e50b9072bcd7c555a18a037e8fe371a0ff71。证明writer、当前报告writer和后续Git helper仍须工具退出后的聊天外部全量双证；本报告不自证退出，safe_to_sleep=false/pending external。

源码提交263c719c5e6b05aa1f318c7de34066ce972eebec，15个新增相关文件。本地Git按既有CRLF/LF内容规范核验733依赖+15新增文件：48 raw相同、700仅换行差异；不称全部rawblob相等。独立树为保存冻结/历史入口原字节而存在换行状态M，未把这些文件纳入新增提交；旧工作树六项用户PromptM未改写。暂存范围选择性检查，无凭据或大型产物。原始运行/模型/轨迹ignored，仅本地SHA索引，不称GitHub模型备份。

报告另作本地逻辑提交；无push，backup_status=PUSH_PENDING；origin仍https://github.com/1106266806/puerto-rico-rl.git。未改main、Tag、远程历史或其他分支。相关源码已本地可靠备份，不把远程推送当计算门槛。

归档：prompts/108_STAGE_F55S_SHORT_WINDOW_NIGHT_PREPARATION_PROMPT.md；本报告reports/147_STAGE_F55S_SHORT_WINDOW_NIGHT_PREPARATION_AND_SAFE_HANDOFF_REPORT.md；文档docs/stage-f55s-short-window-night-preparation.md。没有覆盖旧Prompt/Report或生成根目录重复副本。
