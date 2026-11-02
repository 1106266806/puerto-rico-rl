# EXPERT_POOL_ROLE_VALUE_01

用户2026-11-02批准本聊天计划实施；Sol/xhigh单主代理。母体C1M128
SHA daf4a65e0ee20095045dd8ac44d5e830cbe8c1f25cb0c1aa1188102b047d2460。
旧封存、原网络/PPO/奖励/专家/信息边界不变，不部署Web。

## 科学规格

A：T1–T6×8场景×4座位=192新H_role完整局；每局按非强制选角总数n，
桌号+场景号+座位偶取floor(n/3)，奇取floor(2n/3)，零基。先完成原局，
再从动作轨迹重建完整状态。所有合法角色各4条H_role终局接续，最多5376。
每条从同一typed完整快照冷恢复，重复内焦点RNG起点共享、重复间独立；
角色干预时照常生成并丢弃候选采样，后续仍每微步抽候选。专家/引擎起点固定。
前两重复按原terminal_rank选最佳非greedy角色，平分最低动作ID；后两重复
估计rank(greedy)-rank(候选)。T1/T2/T3/T4/T6等权、同场景跨桌座位8块，
均值>=.10且>=6块正才准入B。T5单列、不影响准入。10000次配对bootstrap。

B：非T5的160状态，标签为四次terminal_rank均值，合法域softmax(Q/.25)。
Bias原logits+b；Context原logits+W标准化h+b；h为原A网络128维冻结输出。
训练集总体标准差(ddof0)下限1e-6，统计不含T5。FP32，零初始化，Adam
lr=.001、weight_decay=0、batch32、100epochs、clip_norm1，无额外正则。
3个预登记shuffle种子，两臂同顺序，共3000监督更新。只评100轮，
不选优/早停；完整Adam、游标、shuffle与RNG保存恢复。原PPO新增步/更新0。

C：原argmax/H_role/sample及Bias/Context各3种子=9条件；各六桌×8新场景
×四座位=192，合计1728。组合池按原DEV，c=floor((i+.5)*len(pool)/8)，
原permutation=i%6；T5仅E59/E469 DEV，禁TEST。A/C/Q种子域独立。
主六桌等权，T5单列，逐优化种子及8场景块报告；不是独立PPO种子。
Context相对Bias/argmax均改善>=.10、各>=6/8块正、3种子均正；
相对H_role/sample及T5原argmax退化<=.10，才建议后续确认，非正式晋级。

种子：SHA256紧凑JSON[ID,9600000,*labels]首4字节big-endian&0x7fffffff。
bootstrap同域标签独立。优化种子标签optimizer,0/1/2。完整清单先冻结。
标签可由真实隐藏实现产生，策略和模块只读原合法输入；不是信息集最优Q。

## 工程、资源与窗口

独立Q域24局(六桌四座位)及各合法角色四接续测完整成本。重建/冷恢复/重复
同角色、全部typed专家、Mayor/仓储微动作、隐藏隔离、原模型/非选角不变、
训练中断恢复与独立replay通过；离散精确、FP32 atol=rtol=1e-5。
工程模型不进生产。负例含缺块/重复/非法动作/错SHA/损坏恢复/超时/Job停机。
沿原RAM树6GiB/空闲6GiB，CUDA allocated/peak4GiB/空闲1.5GiB，C15/D30GiB。
单元接续/评测300秒，训练保存600秒，回收120秒；原生Job独立截止。
A和B分别以新入口最慢完整受验单元计算全部剩余阶段：
1.5*(收集+接续+训练+评测+1200秒审计双备份)+3600秒，须容纳于计算截止。
不足不缩量、不延窗。已提交事务不重复，失败原件保留，同根因十轮继承。

北京时间2026-11-03：07:00工程/下载/模型请求停止，07:30计算，08:00报告主备，
08:10常规写入Git，08:20外部核验，08:30全部归属退出。提前完成封存删心跳。
同聊天30分钟心跳，实际Sol/xhigh及真实定时收据；配置/手动/真实触发分开。
唯一controller；健康只读、意义变化才通知；故障遵守sol-astra-escalation-boundary。
本地验收commit为生产门槛，push最多重试一次/PUSH_PENDING独立；main/Tag保护。
主D:/PuertoRicoArtifacts/EXPERT_POOL_ROLE_VALUE_01，备C:/Users/Lenovo/
PuertoRicoArtifactBackup/EXPERT_POOL_ROLE_VALUE_01；每事务规范字节双发布核独立身份。
