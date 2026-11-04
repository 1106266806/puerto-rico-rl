# Generalist factorial 01

执行依据为prompt163及prompt164。当前用户明确要求IMPLEMENT，覆盖Prompt内保留的上一轮“仅计划”句子。
GPT-6.1 Sol/xhigh单主；任务EXPERT_POOL_GENERALIST_FACTORIAL_01，新窗口GENERALIST_20261105_20261106_0830。

MF/MS为同初始化MLP，TF/TS为同初始化实体Transformer；三种子从头训练，各96次2048微步更新，合计1152更新、2359296微步。没有BC、教师代打、新奖励、历史记忆网络或搜索。保持C1时钟及原PPO数学实现。不同网络参数量不相等。

32局日程：strong/history/mixed_e/current/old_m/history/mixed/current，各四座位；含Evolver恰25%。固定外部对手为E6/E1973/E1996/E1910、s0M/s1M/s2M、Strategic、Random。历史初始化P0/P1/P2来自上一轮三个P终点，全部按SHA独立保留。前32更新四组同一固定分布；从更新33起MS/TS使用自身32/48/64/80快照，历史桌50%旧P、50%自身较早快照（不存在则全旧P），最多最近四份。组和种子新增策略不交换。四座位组首次派发绑定版本；已开局不热换对手。只有learner样本进入PPO；新网络对手温度1，各实例独立RNG。

H_role主评D1–D8：三train E、三DEV E、三M、三Strategic、两M一E、一M两E、一P一M一Strategic、一DEV E一P一M。D2为32场景四座位，其他各8场景四座位。12新终点+3旧P+E6+Strategic共5984局。新终点与旧P在D1/D2/D3/D7的sample/argmax配对评测1920局（用户补齐384局）；四组终点交叉同桌192局；开发合计8096局。交叉仅诊断。

整体分Evolver(D1/D2)、旧策略(D3/D4)、新组合(D5–D8)三类等权，类内桌型等权。10000次配对分层bootstrap，四座位场景块不拆开；三训练种子同步重采样。三个机制比较TF-MF/MS-MF/TS-TF：名次改善>=.10、三种子正、Bonferroni 98⅓%区间下界>0。交互探索性。

新策略相对配对P_s需整体改善>=.10、四候选98.75%区间下界>0且三种子正；D2改善>=.20、三种子正、胜率提高>=.05；各类及敏感性模式护栏退化不超过.10。护栏点估计通过不冒充统计非劣。候选按最差类别名次、整体名次、MF/MS/TF/TS固定顺序选择；保留全部三个种子。

条件TEST三表：三TEST E（E1611/E1239重复组合等权）64场景四座位、TEST E/P/M及两不同P/Strategic各32场景四座位；候选3+P3+E6，共3584局。未通过开发筛选不推理TEST。确认须三桌平均改善>=.10且95%下界>0、三种子正，纯E改善>=.20且下界>0及胜率提高>=.05，其他各桌不退化>.10。不回流调参，不自动部署。

生产先本地提交和冻结、真实中断/恢复资格、F盘冷恢复和首次真实scheduled Sol/xhigh触发。双副本D:/PuertoRicoArtifacts/EXPERT_POOL_GENERALIST_FACTORIAL_01、F:/PuertoRicoArtifactBackup/EXPERT_POOL_GENERALIST_FACTORIAL_01。所有科学载荷不可改写；控制状态保存不可变版本，再原子替换仓库内权威指针。旧失败和旧清单保留。状态指针不当作科学收据；每次读权威版本重新核主备SHA。

一次learner、两worker四环境；GPU FP32 learner、CPU FP32冻结对手；每worker最多12份在用缓存权重，按弱引用释放未用模型。按更新、种子、MF/MS/TF/TS轮转；阶段互斥。训练单元600秒，评测四座位块300秒，另120秒回收。RAM树6GiB、系统空闲6GiB；CUDA allocated/peak4GiB、显存空闲1.5GiB；C/D/F盘15/30/15GiB。

北京时间2026-11-06：07:00停止新增修复/下载/模型修复请求；07:30科学计算停止；08:00报告；08:10常规写入/Git/网络；08:20外部核验；08:30全部退出。全量估时只参考，不否决启动继续，只检查下一个最小安全单元及其必要回收；不能重加任意固定小时预留。部分完成如实交付，不缩规模冒充通过。

30分钟同聊天心跳已配置为11-6-08-30；配置、手动检查、真实触发分别留证。心跳监督唯一schema2控制器，健康无变化静默，完成或截止删除。科学完成后仍需报告、主备封存、Git和独立退出证据。旧实验不重启、不改main/Tag，开发分支codex/next-generation-ai。
