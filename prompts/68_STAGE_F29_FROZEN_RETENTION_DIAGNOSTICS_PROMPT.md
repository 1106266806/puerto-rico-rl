# F29：冻结模型退化定位——实际执行规格

用户明确要求PLEASE IMPLEMENT本计划，执行者GPT-6.1 Sol xhigh。
覆盖复制计划中“本次仅制定计划，不创建运行或启动进程”这一规划阶段句子；其余固定规模与16:20截止保留。

## 目标与时间

不新增训练、不更新权重。定位F28续训后哪些决策变化，父策略约束是否在相同局面减少变化。
回答M2/X01变化集中在哪类决策，K是否比C更接近父策略，Mayor/Captain微动作是否稀释总体指标。
机制线索不等于致败原因，不重新判断模型强度。

规划时间2026-10-08 14:48；实施manifest首次起点1791442327.3217432，即14:52:07.322。
开始先核验AGENTS/Git/F28，然后创建manifest与窗口0001和独立watchdog。
15:25停止增加功能；15:40定向验收与本地源码提交完成，未过则工程检查点；
15:50停止派发；16:00游戏与模型前向结束；16:10汇总验证结束；
16:15本地报告提交、不再发起网络；16:19最后有界回收；16:20前全部自有进程退出锁释放。
实施晚于规划不延时；不完整保留已提交分片，PARTIAL或ENGINEERING_CHECKPOINT。

## 固定模型、任务与来源

MODEL_ORDER=(PARENT,s0C,s0K,s1C,s1K,s2C,s2K)。全部F28正式131072样本/64update终点，不选重复。
TABLE_ORDER=(M2_SSS,X01,M1_RRR,D03)。前两桌保留缺口，M1原控制，D03模型池桌。
用F28完整EVALUATION前两个原始seed索引0/1，预期380000012/380000013。
既有结果诊断重放，不是新seed验证。56四座位分片/224局，每轨迹焦点全部决策均记录，
七模型逐批对相同观察只读前向。CPU最多4worker/每worker1Torch线程/固定512批次。

基线9d10cfa77bd860582c0578aa9b04c4b026757851；分支codex/stage-f29-frozen-retention-diagnostics。
新增scripts/stage_f29.py和scripts/diagnose_stage_f29.py，配套tests/docs。
运行目录runs/strategy_diagnostics/stage_f29_frozen_retention_diagnostics。
复用play_f21_game、严格模型加载、排列、通用worker生命周期；旧F20-F28、规则/H1不修改。
先核验F28 COMPLETE、Report71、G5、终点、交付及关闭凭证；按冻结清单实际文件交叉核验。
父配置原ppo_stage_c，六终点F28低学习率配置；身份/有效配置/Adam学习率加载前拒绝错误，不现场改。
父SHA=580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349。
模型eval/requires_grad=False；临时optimizer只严格加载后丢弃；禁止backward/step/训练collector/checkpoint保存。

## 采集与事务

只包装焦点E，每动作delegate.act恰好一次；复制encode_policy_observation和bool合法mask。
记录focal_seq、decision_kind、action_id、可见观察副本、任务/来源/桌/seed/座位/观察版本/各身份SHA。
不序列化完整DecisionRequest或隐藏状态。Mayor/Captain按实际kind单列，保留所有微动作与mask，
不向policy额外添加微状态或隐藏字段。

```python
class RecordingPolicy:
    def __init__(self, delegate, sink):
        self.delegate, self.sink = delegate, sink
        self.focal_seq = 0
    def act(self, observation, decision, legal_action_mask):
        encoded = encode_policy_observation(observation).copy()
        mask = np.asarray(legal_action_mask, dtype=np.bool_).copy()
        action = self.delegate.act(observation, decision, legal_action_mask)
        if not mask[int(action)]:
            raise ValueError("illegal recorded action")
        self.sink.append(dict(focal_seq=self.focal_seq, decision_kind=decision.kind.value,
                              observation=encoded, legal_mask=mask, action_id=int(action)))
        self.focal_seq += 1
        return int(action)
```

完整四座位先比较F28原分片action/RNG/terminal摘要及共有结果字段，一致才发布。
独立临时文件flush/fsync/读回/原子发布；凭证绑定任务清单、文件真实SHA。
未提交文件隔离留证，恢复整片；完整提交核验不重计。任何语义差异保存首个字段并停止解释。
训练消费标记False，观察文件只诊断，不自动进入训练样本库。

## 同局面指标与汇总

复用F28合法log概率函数；形状/设备/bool mask/有限logits/非空合法集/归一化实际验证。
父到候选KL=sum(parent_p*(parent_logp-candidate_logp))；TV=.5*sum(abs(parent_p-candidate_p))。
确定性动作同现有选动作函数，含并列；记录是否与父动作不同、候选对父动作的概率。
非法概率为0；KL<-1e-5拒绝，微小负值保留raw值并仅汇总clamp到0；记录处理数量。
父top2合法概率差，单合法动作不算top2差。

主要分析父轨迹共同局面；每重复正值表示K更接近父：
kl_reduction=KL(parent,C)-KL(parent,K)，TV同向，flip_reduction=changed_C-changed_K。
其他六来源轨迹各自分析；不能跨来源按第N步配对，不能混淆不同来源均值。
按桌/来源/模型/重复/kind输出样本数、独立游戏数、合法数、KL均值中位P90、TV、flip、父动作概率、
父margin、单合法数、各kind样本占比及总KL贡献。样本等权/先逐局平均两套。
选择角色/建筑动作频数，其他动作引用稳定codec标签；缺kind样本0统计null。
F28原各update parent_kl_after/K加权KL/entropy/clip fraction单列，不与共同局面等同；缺失null不补训练。
M2/X01每桌3案例：父轨迹三个K平均TV降序、每局最多1，稳定task/focal/seq打破并列；
展示公开观察/动作/概率，称变化大的案例，不能称致败动作。
仅2seed不作显著性/晋级/并入F28数组。完整DIAGNOSTIC_COMPLETE。
报告回答K共同父局面是否变化更小、kind分布/微动作稀释、来源轨迹模式差异、无法回答的问题。
不测训练梯度冲突，不重建完整历史访问分布。无自动旧局面复习或KL系数扫描。

## 定向验收与安全入口

不启动约1小时全量训练回归，不声称全量G1/G5。
测试固定56任务、输入身份拒绝、KL手算/零差/单合法/非法屏蔽/极端有限/并列动作，
包装前后调用次数/动作/RNG一致，真实PARENT/s0K×M2/X01×原seed0四座位同/跨进程32局一致且同F28。
32额外验收局单列，不混224局。损坏/缺座位/重复提交/ACK丢失计一次；真实worker暂停排空/截止/PID重用。
status/pause不创建实验；新增+直接涉及旧加载/评测测试，全范围Ruff，新format，mypy src/2入口，compileall。
结束重验模型/依赖SHA、参数无变化无梯度无训练更新。

```powershell
python scripts/diagnose_stage_f29.py --mode preflight --workers 4 --stop-at 2026-10-08T16:20:00+08:00
python scripts/diagnose_stage_f29.py --mode all --workers 4
python scripts/diagnose_stage_f29.py --mode status
python scripts/diagnose_stage_f29.py --mode pause
```

执行模式共锁与准入；未知退出NEEDS_HANDOFF不自动重启。
初始化120秒，四座位任务300秒；request/lease从同一次now得到deadline。
manifest绑定首次起点/科学任务，窗口截止分开。后续仅明确授权新截止和恢复才追加窗口补缺口。
独立watchdog隐藏启动，PID/创建时间/归属登记，只回收本轮身份匹配进程。不自动续查、不改睡眠。

## 归档与Git

核对最大编号，Prompt68本文件，Report72_STAGE_F29_FROZEN_RETENTION_DIAGNOSTICS_REPORT.md。
准入PASS后冻结源码/协议/测试，本地源码commit核验后诊断；报告另commit。只暂存本轮，保留33历史未跟踪。
普通push30秒最多一次重试，失败PUSH_PENDING继续授权计算；16:15后禁新网络。
权重/观察/运行产物忽略，不声称Git远程备份。报告含真实数量/额外验收/诊断表/三重复/确定性/缺失异常/SHA/Git。
未完整明确下一缺失任务与接续入口。所有自有进程退出锁释放关闭凭证通过才能称已安全停止可以合盖。
不改main/Tag、不晋级、不改变F28结论、不替换H1。16:20前完整诊断或可核验工程检查点为成功标准。
