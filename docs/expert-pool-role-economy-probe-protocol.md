# EXPERT_POOL_ROLE_ECONOMY_PROBE_01

依据用户批准Prompt154，实际GPT-6.1 Sol/xhigh单主。母体C1M128 SHA
daf4a65e0ee20095045dd8ac44d5e830cbe8c1f25cb0c1aa1188102b047d2460。
StrategicHeuristicBot(cross_round_enabled=True)固定，不训练、晋级或修改公共API。

六DEV桌各八新场景，座位i%4；组合floor((i+.5)*N/8)，排列i%6。
共同H_role前缀到第一次非强制选角，typed环境/专家及焦点RNG完整冷恢复。
B原H_role，S只在根选角用Strategic，R全部选角用Strategic，E全部非选角用
Strategic，J全部用Strategic。五组各一次，共48根240接续。允许动作不变。
所有焦点微步原模型推理并抽样一次，再按路由决定执行；不同路径仅共享初始RNG。
新种子SHA256紧凑JSON[ID,9900000,*labels]前四字节big-endian&0x7fffffff。
Q/P/bootstrap独立；对手沿credit.seed，stream=ID/domain。顺序i优先，桌型循环轮转。

主五桌T1/T2/T3/T4/T6等权，T5单列，另报去T6四桌。主要比较rank(S)-rank(R)
与rank(R)+rank(E)-rank(J)-rank(B)。八场景块10000次bootstrap，描述性95%区间，
共享数据不视独立，跨零为证据不足。所有臂对B报告名次、分摊胜率、原奖励、
自身分及对平均/最高/最低对手分差。没有训练准入。四玩家经济轨迹从独立语义回放
提取；报告累计产出时同时列剩余轮数，不把局长变化称效率变化。

Q六桌各一根，座位(t-1)%4，五组30接续；每桌独立备份J冷重复6条；另6条
原H_role基线等价接续为工程计数，不能混入240正式接续。覆盖隐藏隔离、类型、
Mayor/仓储微动作及完整恢复。每根原子事务，双副本与独立语义回放通过后计数。
独立统计用原始分数和资源tie-break重算名次；离散精确、数值<=1e-12。

单控制器/单工作进程、Torch单线程，GPU FP32焦点/CPU专家。RAM树6GiB、
系统空闲6GiB，CUDA allocated/peak4GiB、空闲1.5GiB，C/D盘空闲15/30GiB。
事务硬上限300秒，回收120秒，终末复核至少600秒；完整单元派发门槛严格检查。
总估时仅提示风险，不因总估时偏高终止安全可保存单元。不缩量冒充完整完成。

北京时间2026-11-03：11:10停止新修复，11:25全部计算，11:40报告主备，11:45
常规写入/Git/网络，11:50外部收据，12:00全部归属退出。30分钟同聊天静默健康
心跳，实际触发单列；独立原生监督负责硬截止。普通工程修复沿Sol/Astra边界、
同根因十轮累计，禁止生产中热改冻结计算依赖。旧终态只读。

源代码先本地提交再冻结；远程最多重试一次/PUSH_PENDING独立。不合并main/改Tag。
主D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_ECONOMY_PROBE_01，备C:/Users/Lenovo/
PuertoRicoArtifactBackup/EXPERT_POOL_ROLE_ECONOMY_PROBE_01。旧资产背景不无限纳入
必需审计；实际母体、专家和加载依赖均核SHA。Prompt154、Report214。
