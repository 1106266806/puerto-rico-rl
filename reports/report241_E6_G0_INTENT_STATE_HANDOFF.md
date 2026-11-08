# E6指导：G0发现跨决策意图丢失，停止并交Astra审查

2026-11-08北京时间。EXPERT_POOL_E6_STUDENT_IMITATION_01。
用户PLEASE IMPLEMENT及心跳补充已登记；原计划的“仅计划”状态句由本次明确执行授权覆盖。

## 当前结论

第一项真实G0尚未完成第一局，第三个语义决策即不等价。原E6选择quarry，按已批准的“仅沿真实角色边界更新持久观察器、查询副本丢弃”生成的建议却选择corn。原始失败、完整typed教师快照及四次过程级复现已D/F双份保存；G1、A/B、DEV、TEST均未启动，监督更新/PPO更新均0。

这是当前查询协议与原E6跨决策记忆的兼容性问题，不是E6实力差、模仿学习失败或资源不足。没有放宽门槛、换教师或通过只保留合法动作来绕过。

## 原始案例与独立定位

G0 parity case0：T_E，焦点seat0，对手E1973/E1996/E1910，新Q种子域。三次完整语义比较：

1. choose_building_or_pass：双方Small Market，一致。
2. choose_role：双方Settler，一致。
3. choose_plantation_or_quarry：原E6 quarry；查询建议market_index2，即corn，不一致。

失败快照中原生教师与持久观察器的role boundary相同，VM RNG相同，worksheet cells完全相同；globals仅`strcomputer_immediate_choice`不同：原生值`'6'`，观察器`''`。调用计数/解释器计数也不同，未把这些字段谎称为完全相等。

原E6选择角色时会在`strcomputer_immediate_choice`保存后续计划；原`strcomputer_selects_plantation`优先消费这个字段后清空。只在角色边界同步不能保留选角决策新产生的意图，丢弃选角查询副本使下一次种植查询回到常规优先级。

四次有界原生过程对照（无新游戏、神经推理、优化）：从已保存typed状态冷重建原E6，固定相同`intdecide_on_plantation('0123456',1)`输入；选项来自该案五种face-up crop与quarry，0为Pass。

|状态|意图字段|返回|
|---|---|---|
|原生快照|`'6'`|6 quarry|
|观察器快照|`''`|1 corn|
|原生快照仅移除意图|`''`|1 corn|
|观察器快照仅加入意图|`'6'`|6 quarry|

这验证了该字段对原生过程输出的影响，不外推为全局策略强弱的因果证明。没有把人工修改的两个诊断快照用作继续生产的恢复点。

## 交给Astra的具体问题

请审查如何在**不偷偷改变E6定义**的前提下，使teacher跨语义决策计划与学生真实行动保持一致。当前协议禁止未经定义地提交未执行建议的内部状态；仅丢弃又已证实无法原样复现E6。

候选修订仅供审查，尚未采用：

- 如果学生采纳了建议，是否允许将查询后状态作为已执行计划的可信状态提交；学生未采纳时，如何确定清除、重建或保留哪些意图？同样选择Settler是否足以代表采纳其后续quarry计划？
- 是否将角色选择和对应后续计划绑定为更长的teacher事务；这会改变当前“完整语义决策”查询边界及标签归属，应独立版本化。
- 若定义为仅依赖当前状态的派生E6教师，其行为不同，应重新命名、资格和实力验证，不能沿用“与原E6等价已通过”。

不要简单复制所有globals以让A路径通过：B路径会拒绝建议，必须同时定义其意图状态。也不能把teacher内部意图作为新学生输入偷偷绕过可观察性问题。

审查后须给出：明确的接受/拒绝/部分一致时状态转移、RNG/队列和角色阶段语义、公开信息边界、组合动作标签边界、行为版本及受影响资格。需改变科学规格时由用户确认修订；Astra意见不代替原完整资格。保持原硬截止，不自动切模型、开子代理或跨窗口恢复。

## 实际执行、验证与保护

- 实际Sol6.1/xhigh身份已读取；本地执行代码提交后才冻结和进入真实G0。本轮实际核验3个父模型及15个专家文件；原P0/P1/P2和专家主备逐文件SHA、独立文件身份检查通过。
- 初始系统余量两次间隔30秒：约11.74/11.89GiB，均≥11.25GiB。真实G0约10.44秒；任务树峰值约0.604GiB，系统可用最低约11.40GiB。四过程诊断树峰值约0.743GiB，未触发保护。
- 3项查询隔离/重复查询/泄漏拒绝测试通过，新增文件Ruff检查通过；原生Job对真实G0及诊断均完成子树回收并保留stdout/stderr、资源链和closed回执。G0程序以2退出表示不等价，不冒充通过；外层命令以非零结束属预期门槛拒绝。
- 56局、8接续、348更新的完整G0未通过也未全部执行；仅启动1条真实资格轨迹，完成0局，比较3个语义决策，另4次原生过程调用。不得把这称为完整资格或算法阴性结论。
- 计划及输入/源码身份均冻结；旧critic/objective产物未改写。诊断与收尾是独立新增维护工具，不热改冻结查询实现；旧冻结身份原件保留。

## 心跳、资产和交付边界

同聊天30分钟心跳`e6`已真实创建并读取ACTIVE配置；手动核验实际Sol/xhigh、权威清单、原pending为空及失败后的停止状态。发现本问题并在首次定时触发前收尾，不声称已通过真实scheduled触发或无人值守生产资格。

当前科学状态SCIENTIFIC_REVIEW_REQUIRED，dispatch_allowed=false。完成本次失败阶段交付、封存与独立最后writer退出后暂停心跳；不让其自动重启。宿主配置/暂停及独立进程证明以聊天工具回执为准，不用报告自证退出。

主资产D:/PuertoRicoArtifacts/EXPERT_POOL_E6_STUDENT_IMITATION_01；实际备份F:/PuertoRicoArtifactBackup/同任务名；控制目录runs/engineering_validation/e6_student_imitation_01。

主要证据：`qualification/parity/00.json`，原快照`qualification/parity/00_first_divergence.pkl.gz`（SHA92c3f8c245f82874e86afc3c4593a3b52d89d30e36f213bc49678df5279d638a）；`diagnosis/intent_state_reproduction.json`；authority_manifest绑定SHA e8ade9b5110888661f6cc309c2fa946a3ff03844b3882282e2eb9ddc668f9b63；初始freeze SHA887a57d002fabd757410da2076db2c557b8653aa3582bfde651b586c5da6ef9d。

最终控制证据归档/主备清单及seal由收尾程序另行生成。全部原截止保持2026-11-09北京时间07:00/07:30/08:00/08:10/08:20/08:30；本次提前停止是资格拒绝，不是全量估时否决。

归档：[实际Prompt171](../prompts/prompt171_E6_STUDENT_IMITATION_IMPLEMENTATION.md)、[协议](../docs/e6-student-guidance-imitation-protocol.md)、本Report241。开发分支codex/next-generation-ai；执行提交e610752，首个诊断提交11764f2，最终维护/报告提交见聊天。保留原33个未跟踪Prompt；main、Tag未改，不自动合并。
