# F30R第三执行窗口：进程归属修复后完成夜间长程对照——GPT-6.1 Sol xhigh

用户于2026-10-10明确要求实际实施本规格。原计划末尾“只制定计划”描述由
PLEASE IMPLEMENT THIS PLAN的执行授权覆盖。本文件归档第三窗口实际规格。

## 1. 目标、基线与时间

继续现有F30R，GPT-6.1 Sol xhigh，2026-10-10北京时间18:00绝对截止。
不另开科学实验，不重置首次起点1791479397.661055。
基线分支codex/stage-f30r-runtime-safe-anchor，HEAD
08362b72d2052da5c0788ebf4fee63c2853e2586；进程范围修复提交
8eb78d6027ac3beb66e1ef35618362d1d84f18e7。
窗口0002安全关闭为ENGINEERING_CHECKPOINT；61项修复定向及静态检查PASS，
完整G1尚未重新通过；生产pilot、校准、正式训练、评测均0。

核验AGENTS、Report77/78、Git、PID原生创建ticks、锁、closure及交付凭证后，
仅追加0003，绑定0002 closure真实哈希。前两窗口和Report75—78保留。
旧F30 NEEDS_HANDOFF及76次pilot不迁移。

实施后最多90分钟完成第三窗口编排和定向检查，否则工程检查点交付。
17:30训练/pilot/校准停派发；17:45全部计算、验证和统计结束；17:55本地
交付和禁止新网络；17:59最后有界回收；18:00前自有进程退出、锁释放。
提前完成立即交付，不追加训练占时间。

## 2. 第三窗口接入与一次有界修复

三个现有F30R入口继续使用。第三窗口维护工具独立window3_副本，保留旧副本哈希。
监督、状态、提交、报告和delivery固定绑定0003及其不可变哈希与截止，不跟随
active_window改变监督范围。原生PID/ticks和owner认证覆盖控制器、worker、
验证、Git、编排、维护及watchdog；独立工程监督从长验收前运行。

更新审核文件集合覆盖实际改动与Prompt75；已提交内容正常核验，不造空提交。
verify_local_commit逐文件检查冻结执行代码、测试、配置和协议。本地提交是计算
准入门槛，远程失败PUSH_PENDING；普通push最多两次、每次30秒。

all仅一次不可覆盖launch intent；源码准入维护owner/WD真实退出后单独启动。
preflight尝试01、02分别持久化启动声明、源身份、日志和退出凭证，最多两次；
不删除第一次声明来绕过重复启动保护。本次规格加入执行源码身份。

恢复命令：
```powershell
python scripts/train_stage_f30r.py --mode preflight --workers 4 --resume-paused --stop-at 2026-10-10T18:00:00+08:00
```
如果准备时已追加0003，后续命令使用当前窗口，不再次resume-paused。

用户已选择允许一次有界工程修复重验。仅第一次完整G1失败、生产0且生产身份
未冻结时适用；失败controller/验证/WD退出、有正常错误退出及清理凭证、锁释放。
原因必须明确，限F30R运行管理、测试、接续工程，不改变科学设置、训练数学、
规则或历史冻结模块。从诊断开始最多90分钟，定向检查PASS后，修复必须形成
新源码身份，第二次完整G1从第一条命令开始，不复用首次部分PASS。

第二次失败、原因不明、超过90分钟、未知退出/损坏或需要改变科学逻辑，停止
交付；不得自动第三次尝试、放松进程存活守卫、扩大插件或删除失败证据。
一次修复权限不延长窗口。retry_admission真实记录normal error exit、全部
子进程/WD退出、锁释放、原因、科学边界、开始/结束、检查结果和前后源码哈希。

## 3. 完整G1与固定训练

最终源码确定后停止修改，完整G1：全量pytest，显式原f25_legacy_compat及
f27_legacy_web_compat、独立UUID临时目录；全范围Ruff；F30R/组件/测试格式；
mypy src及三个入口/安全组件按原silent范围；compileall；10局随机整局；
2seed跨进程replay。套件包括U/W两update精确等价、换进程/窗口精确恢复、
64局仪器、真实控制器；最新进程范围、宿主兄弟隔离、孤儿回收、真实G5换进程
恢复、PID重用拒绝、同句柄终止失败复核；0003绑定、两attempt上限、已有提交
准入、all重复启动拒绝。61旧PASS不代替完整G1。

G1成功后两次同进程、一次独立进程preflight重入，核验冻结文件字节/mtime不变；
本地逐文件提交准入后自动生产。窗口G5时间表仅用成功完整G1命令实际耗时。

固定科学设置：
|项目|固定规格|
|---|---|
|两臂|U全决策等权；W仅choose_role原始4，其他1|
|学习率/冻结池|0.000075/20%|
|KL|双方0.10，原父策略到learner，温度1，全部learner rollout决策|
|归一化|完整2048 rollout均值1，只算一次，四轮minibatch复用|
|初始化|原F21 r0A权重与完整Adam，仅修改学习率|
|pilot|六路32768，各16update，总196608样本/96update|
|校准|PARENT、pilot s0U/s0W×28桌×6seed，504四座位分片/2016局|
|正式|六路524288，各256update，总3145728样本/1536update|
|屏障|每65536样本六路公平屏障，共八次，四路/两路两波|
|评测|7模型×28桌×24seed×4座位，4704分片/18816局|
|资源|CPU最多4worker，每worker一Torch线程|

父checkpoint仍为原F21 r0A milestone_001048576.pt，实际SHA256：
580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349；
累计2348576样本/update1153，完整加载Adam，不重置moments或step。
P0/P1/P2保持原r0A/r1A/r2A。pilot和正式分别重新从父初始化。
参考策略无梯度、eval、不加入learner优化器，512行批次缓存参考分布，不改变RNG。

```python
weights = rollout_anchor_weights(role_flags, role_weight)
reference_logp = reference_log_probs(observations, masks, batch_size=512)
if arm == "U":
    anchor = parent_policy_kl(logits, reference_logp[indices], masks[indices])
elif arm == "W":
    anchor = (weights[indices] * parent_kl_rows(
        logits, reference_logp[indices], masks[indices])).mean()
else:
    raise ValueError("unknown arm")
loss = ppo_loss + 0.10 * anchor
if not torch.isfinite(loss):
    raise FloatingPointError("nonfinite loss")
optimizer.zero_grad(set_to_none=True)
loss.backward()
grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), config.max_grad_norm)
if not torch.isfinite(grad_norm):
    raise FloatingPointError("nonfinite gradient")
optimizer.step()
```
复用原已验收数学代码，不新增step，不重写PPO/GAE/collector。完整update遥测与
checkpoint事务绑定，latest.json唯一提交事实；恢复只补当前屏障缺口。
保留八里程碑，最终524288终点才评测。终点池15%—25%，非池原五组floors；
失败不追加采样修补。源码冻结后不改执行代码继续同一实验。

种子仍420000000扫描，stride1000003；TRAIN每重复524292、PILOT32772，
CALIBRATION6、EVALUATION24，各namespace最多10000候选，精确排除全部旧
已用/预留/仪器；同重复U/W共享namespace，pilot正式分离。仪器既有960000041
及8196范围，正式seed不能进测试。完整恢复保存模型、Adam、环境、对手、课程、RNG。

## 4. 预算、评测与判断

顺序：接入→完整G1（必要时一次修复整条重验）→冻结与本地commit→96pilot→
504校准→一次冻结预算→八正式屏障→4704评测→G5/机制/统计→报告/安全退出。

完整pilot和校准receipt齐全后：training=max(pilot_cycle_seconds*16,
4445.598022*4)；evaluation=max(calibration_active_seconds*4704/504,
per_table_slowest_model_projection,14896.900481)。保留原1.25安全系数与保守
计时定义。缺可信计时不冻结；剩余时间决定推进多少，不减少任务规模。

g5_reserve=max(3600,1.25*sum(successful_g1_command_seconds))；正式评测
finish=window.compute_finish_at-g5_reserve；dispatch_stop=min(window.dispatch_stop_at,
finish-900)。失败尝试单独计消耗墙钟，不加进成功G1预留。历史pytest约97分钟，
不能默认评测到16:45；以实际冻结时间为准，不占G5预留补游戏。
初始化300秒，update/四座位分片900秒；request与lease同一次计算deadline。
完整pytest总截止按验证阶段，不误套900秒。

4704齐全前只读进度、完整性、耗时，不读部分效果或中间模型强度。
固定数组(7,28,24,4)；比较W-U、W-PARENT、U-PARENT，先配对四座位平均，
3重复×24seed交叉bootstrap10000抽样，seed30030共用抽样；固定终点绝对CI
为seed-only。原F30R全部标签门槛：
1.W-U的22非POOL排名改善>=0.10，95%下界>0；
2.三重复至少两个>0，全部>=-0.10；
3.W-PARENT六POOL>=0.10，下界>0；W-U六POOL下界>=-0.10；
4.W-PARENT的M1/M2/M3/M4/M13/X01逐桌排名下界>=-0.10，第一组差下界>=-0.03；
5.W-PARENT全部28桌排名点估计>=-0.10，宏平均下界>=0；
6.训练、课程、恢复、完整评测、G5通过。
全部满足ROLE_WEIGHTED_ANCHOR_RETENTION_FOLLOWUP_CANDIDATE；仅主指标通过
RETENTION_SIGNAL_WITH_TRADEOFFS；主指标未通过NO_SUPPORTED_ROLE_WEIGHTED_ANCHOR_REPAIR。
非COMPLETE一律NOT_ASSESSED，promotion_status永远NOT_AUTHORIZED。
F29父来源四桌两seed的8片机制只在完整评测后读取观察/mask前向，无新游戏/训练，
与训练rollout遥测分开解释，受17:45截止。

## 5. 监控、安全和交付

30分钟静默heartbeat：阶段变化、失败、完成或需操作才通知；旧监控PAUSED，
0003交付后暂停本次监控。monitor不代替硬停止，不授权下一窗口。
正常不足完整提交后排空PAUSED，未准入ENGINEERING_CHECKPOINT；未知退出、
损坏或身份冲突NEEDS_HANDOFF/INVALID不能套用retry。controller停止派发、
本地保存退出，独立WD复核所有退出及锁释放才发布closure；最终复查维护/Git/
工程guardian和receipt writer退出，才能称“已安全停止，可以合盖”。

预计Report79，实际重查最大编号；Prompt75归档本规格。保留Report75—78。
报告真实UTC/BJT、全部G1尝试与修复机会、96/504/1536/4704进度、八屏障、
课程/遥测、预算和阶段截止、统计或缺失/下一缺口、三窗口墙钟与暂停、worker
累计未知null、源/模型/种子hash、安全退出。源码与报告分提交，只stage本轮，
33历史未跟踪保留；不改main/Tag，不晋级，不换H1，不消费真人，不自动下一轮。
delivery receipt绑定真实报告SHA/Gitblob/完整commit/远程/最终进程核验，writer
退出后独立postcheck。权重/运行数据本地忽略，不声称Git远程备份。

成功标准：18:00前完整交付，或可核验且可继续的工程/计算检查点。
