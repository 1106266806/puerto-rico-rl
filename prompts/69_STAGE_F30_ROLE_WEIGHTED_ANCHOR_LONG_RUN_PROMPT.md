# F30：角色选择加权约束的长程续训对照——实际执行规格

用户明确要求PLEASE IMPLEMENT THIS PLAN，由GPT-6.1 Sol xhigh实施并执行。
用户授权稳定电脑到北京时间2026年10月9日13:00。原计划中的“本次只制定计划”
是规划阶段文字，本次明确实施指令覆盖它；不覆盖截止、规模或科学门槛。
本档按用户确认固定524288，不改为262144或131072，不按结果追加训练。
实施前Git核验基线f3ac19957b57c8b466db6ad03ce20bab2c1b0fdd，33历史未跟踪保留。
开始创建manifest的实际时间1791459933.7385058，截止1791522000.0，全部阶段计时。

## 1. 研究目标、固定范围与时间

F29显示父策略约束减少策略变化，但角色选择只占约8%～13%的决策而贡献较大策略差异。
这不证明角色分歧导致退化，也不认定父模型角色选择始终正确。本轮检验：
在较长续训中把更多父策略约束分配给角色选择，能否比全部决策等权约束更好地保留
原有能力，同时保留模型池收益？

两臂U/W均学习率0.000075、20%冻结池、父策略KL系数0.10、额外角色熵0。
U对应F28 K目标，不是F28 C；不新增无约束第三臂。W原始角色选择权重4、其他1；
U全1。两臂按完整rollout平均权重归一化为1。W加强角色、减弱其他决策相对约束，
均值相同不保证实际KL损失或梯度相同，不能称为严格等梯度强度对照。

```python
PROTOCOL = "stage_f30_role_weighted_parent_anchor_v1"
RUN_IDS = tuple(f"s{rep}{arm}" for rep in range(3) for arm in ("U", "W"))
RUN_SPEC = {
    f"s{rep}{arm}": dict(replicate=rep, arm=arm, anchor_beta=0.10,
                         role_weight={"U": 1.0, "W": 4.0}[arm], other_weight=1.0)
    for rep in range(3) for arm in ("U", "W")
}
TARGET_SAMPLES = 524_288
PILOT_SAMPLES = 32_768
SAMPLES_PER_UPDATE = 2_048
SEGMENT_SAMPLES = 65_536
LEARNING_RATE = 7.5e-5
POOL_SHARE = 0.20
```

六正式运行共3145728样本/1536update，各524288/256；pilot六路各32768，共196608/96。
校准PARENT、pilot s0U/s0W×28桌×6seed=504四座位分片/2016局。
正式七模型×28桌×24seed×四座位=4704分片/18816局。CPU最多4worker，每个1Torch线程。
四路/两路两波，每65536样本六运行公平屏障，共8个；保存当前/上一代及每个里程碑。
不得按结果换量、换权重4、换beta0.10、挑重复或中间模型。

10月9日12:30训练/pilot/校准停止派发；12:45全部计算验证结束；12:55本地交付且
不启动新网络；12:59最后有界回收；13:00全部自有进程退出、锁释放。
正式评测提前为G5预留至少1h，提前完成立即交付，不追加训练/空转占满夜间。

## 2. 实现与核心训练代码

分支codex/stage-f30-role-weighted-parent-anchor，新增scripts/stage_f30.py、
scripts/train_stage_f30.py、scripts/evaluate_stage_f30.py及对应测试/配置/执行说明。
运行目录runs/ppo_baseline/stage_f30_role_weighted_parent_anchor。
复用collector、RoleSidecar、严格加载、事务底层、整局评测、worker生命周期。
F30局部updater/编排不改F20-F29执行源码、规则引擎、H1或历史模块全局变量。

父路径runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt，
SHA580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349。
实际父累计2348576样本/1153update，先父配置严格加载权重/完整Adam，再仅改lr。
不重置moments/step，不改基础total_env_steps。pilot/正式分别从父初始化。
参考永久冻结原父模型；P0/P1/P2保持原r0A/r1A/r2A对手身份。

角色仅choose_role，不包括角色阶段内其他动作。现有RoleSidecar核验mask/action展平
顺序，新增与真实kind一致回归；不按current_role或阶段猜测角色选择。

```python
def rollout_anchor_weights(is_role, role_weight):
    if is_role.ndim != 1 or not is_role.numel() or is_role.dtype != torch.bool:
        raise ValueError("invalid role flags")
    if isinstance(role_weight, bool) or not math.isfinite(role_weight) or role_weight not in (1.0, 4.0):
        raise ValueError("unexpected role weight")
    raw = torch.ones(is_role.shape, dtype=torch.float32, device=is_role.device)
    raw = torch.where(is_role, raw * role_weight, raw)
    weights = (raw / raw.mean()).detach()
    if not torch.isfinite(weights).all() or (weights <= 0).any():
        raise FloatingPointError("invalid weights")
    if not torch.allclose(weights.mean(), torch.ones((), device=weights.device), atol=1e-6, rtol=1e-6):
        raise ValueError("not normalized")
    return weights

def parent_kl_rows(student_logits, parent_logp, mask):
    student_logp = legal_log_probs(student_logits, mask)
    reference = parent_logp.detach()
    if reference.shape != student_logp.shape or reference.device != student_logp.device:
        raise ValueError("reference shape/device mismatch")
    if not torch.isfinite(reference).all() or (reference[~mask] != 0).any():
        raise ValueError("invalid reference")
    parent_p = torch.where(mask, reference.exp(), torch.zeros_like(reference))
    if not torch.allclose(parent_p.sum(-1), torch.ones_like(parent_p[:, 0]), atol=1e-5, rtol=1e-5):
        raise ValueError("not normalized")
    rows = (parent_p * (reference - student_logp)).sum(-1)
    if not torch.isfinite(rows).all() or (rows < -1e-5).any():
        raise FloatingPointError("invalid KL")
    return rows
```

角色占10%时W有效角色权重约3.077/其他0.769，相对4:1。完整2048rollout只算一次，
四轮minibatch复用，禁止minibatch再归一化；无角色/全角色都全1，不丢样本。
保持PPO优势归一化、排列、ratio、clip、value/entropy计算顺序。

```python
weights = rollout_anchor_weights(role_flags, role_weight)
reference_logp = reference_log_probs(observations, masks, batch_size=512)
loss = policy_loss + config.value_coef * value_loss - config.entropy_coef * entropy
if arm == "U":
    anchor = parent_policy_kl(logits, reference_logp[indices], masks[indices])
elif arm == "W":
    rows = parent_kl_rows(logits, reference_logp[indices], masks[indices])
    anchor = (weights[indices] * rows).mean()
else:
    raise ValueError("unknown arm")
loss = loss + 0.10 * anchor
if not torch.isfinite(loss):
    raise FloatingPointError("nonfinite loss")
optimizer.zero_grad(set_to_none=True)
loss.backward()
norm = torch.nn.utils.clip_grad_norm_(model.parameters(), config.max_grad_norm)
if not torch.isfinite(norm):
    raise FloatingPointError("nonfinite gradient")
optimizer.step()
```

不加额外step，不改PPO样本权重、reward/GAE/基础entropy。参考临时Adam严格加载后
丢弃、eval/无梯度，构造不改变RNG，全部对象构造后最后恢复保存的RNG。
恢复身份绑定beta/direction/temp、role/other weight、FULL_ROLLOUT_MEAN_ONE、
CHOOSE_ROLE_ONLY、参考SHA、objective hash；错误在装载权重前拒绝，不现场修正。

每完整update receipt绑定完整遥测：角色/其他样本数、归一化分母/有效权重/总和；
更新前后全样本/角色/其他KL、加权KL/实际anchor loss、PPO loss、entropy、clip、
梯度范数、rollout/参考前向/PPO/保存耗时。类别缺失均值null，必填有限值严格校验。
遥测与训练事务一起提交，ACK丢失按磁盘事实计一次，checkpoint回收不丢曲线。

## 3. G1、种子及固定执行

G1新增权重手算、4:1/均值1、无/全角色、错输入，证明完整rollout归一化后分片
一致且不做minibatch归一化；KL手算/零差/单合法/非法梯度/空mask拒绝。
U与原F28 K同仪器seed连续两完整update精确一致；U/W分别连续两次与提交一次、
退出进程、换窗口恢复第二次精确比较模型/Adam/collector/对手/课程/RNG/计数。
角色sidecar实际kind/参考无梯度不变；长档256update/八屏障/pilot16update正确。
遥测回收后完整、损坏拒绝、故障ACK不重复；旧lease/暂停排空/正常交接/未知退出/
PID重用/共享截止回收；重复预检、跨进程不变字节mtime；status/pause不创建实验。

独立训练仪器范围960000041/8196episode，记录复用，不用正式seed。
PARENT及W仪器终点在M2/X01/D03/H03同/跨进程四座位重放，共64局。
G1/G5全量pytest显式现有历史插件、全范围Ruff、F30及适用插件格式检查、mypy src
和三入口、compileall、10随机整局、2seed跨进程replay。f30_g1/f30_g5独立缓存、
尝试编号/UUID临时目录，旧失败未完保留，不拼部分pytest、不边验收边改源码。
G1通过冻结源码/配置/输入/种子、本地commit验证，自动pilot；push失败只PUSH_PENDING。

```python
SEED_SEARCH_START = 400_000_000
SEED_STRIDE = 1_000_003
SEED_SPECS = (
    [(f"TRAIN_s{i}", 524_292, SEED_STRIDE) for i in range(3)]
    + [(f"PILOT_s{i}", 32_772, SEED_STRIDE) for i in range(3)]
    + [("CALIBRATION", 6, 1), ("EVALUATION", 24, 1)]
)
```

每namespace最多10000候选，精确排除F29及此前实际/预留/仪器；F29复用范围保留
来源、不新增独立seed。同重复U/W共享namespace，pilot/正式分开，episode上界/
零learner贡献检查继续。顺序：历史与关闭→manifest/window/watchdog→完整G1→
冻结/本地提交→六pilot96update→504校准→一次预算/正式任务→八公平屏障→4704
评测→G5/统计/交付。课程原五组targets/floors×0.8，池.20/floor.15。
终点真实buffer池15%-25%、非池归一化原floors；失败不追加修补。
仅524288终点正式评测，不查看中间模型。

## 4. 预算、正式评测与判断

完整pilot与校准receipt齐全后一次冻结training=max(pilot_cycle*16,4445.598022*4)，
evaluation=max(calibration_active*4704/504,逐桌较慢模型六分片最大推广七模型×24seed/4
并加启动收尾,14896.900481)。pilot周期两波实际墙钟与最后8完整update保守周期外推
较大值，含所有新增开销；1.25安全系数，缺可信计时停止冻结，不填零。
完整实验估计与窗口剩余预算分开，窗口不足保存进度，不减科学规模。

```python
STOP_AT = datetime(2026, 10, 9, 13, 0, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
def phase_schedule(window, g1_seconds):
    if not g1_seconds or any(isinstance(x, bool) or not math.isfinite(x) or x <= 0 for x in g1_seconds):
        raise ValueError("missing completed G1 timing")
    reserve = max(3600.0, 1.25 * sum(g1_seconds))
    finish = window["compute_finish_at"] - reserve
    return dict(window_id=window["window_id"], g5_reserve_seconds=reserve,
                evaluation_finish_at=finish,
                evaluation_dispatch_stop_at=min(window["dispatch_stop_at"], finish - 900),
                validation_finish_at=window["compute_finish_at"])
def make_job(task, window, phase_finish, pause_requested):
    now = time.time()
    if pause_requested or now >= min(window["dispatch_stop_at"], phase_finish - 900):
        return None
    deadline = min(now + 900, phase_finish, window["compute_finish_at"])
    return WorkerJob(task.task_id, build_request(task, window_id=window["window_id"], deadline_at=deadline), deadline)
```

正式评测最晚11:45结束、11:30停止派发，G1慢则更早，不用G5余量补游戏。
初始化300s、update/分片900s，全量pytest受验证总截止。科学manifest与窗口分开，
完整单位保存；正常暂停PAUSED，工程未过ENGINEERING_CHECKPOINT，未知/损坏/
冻结后语义问题NEEDS_HANDOFF/INVALID，保留证据不自行重启。

28桌沿用F28，D00/M3唯一别名，EVAL_MODELS=PARENT,s0U,s0W,s1U,s1W,s2U,s2W。
数组(7,28,24,4)，比较W-U ((1,3,5),(2,4,6))、W-parent ((0,0,0),(2,4,6))、
U-parent ((0,0,0),(1,3,5))。任务seed_index→table→model。
4704完整前只读数量/完整性/耗时，不看效果。排名baseline-candidate，首位candidate-
baseline，先配对四座位平均，三训练重复×24seed交叉bootstrap，10000次seed30030，
所有比较/指标共用抽样，桌等权，数组/有限值/唯一组/抽样整数范围严格核验。

候选标签ROLE_WEIGHTED_ANCHOR_RETENTION_FOLLOWUP_CANDIDATE须全部满足：
1.W-U在22非POOL排名改善>=.10且95%下界>0；
2.至少两重复>0、全部>=-.10；
3.W-parent六POOL改善>=.10且下界>0；
4.W-U六POOL下界>=-.10；
5.W-parent M1/M2/M3/M4/M13/X01逐桌rank下界>=-.10、第一组比例下界>=-.03；
6.W-parent全部28rank点>=-.10、宏rank下界>=0；
7.训练/课程/恢复/完整评测/G5通过。
主指标通过其余不足RETENTION_SIGNAL_WITH_TRADEOFFS；主指标未过
NO_SUPPORTED_ROLE_WEIGHTED_ANCHOR_REPAIR；非COMPLETE均NOT_ASSESSED。
报告三比较/逐重复/28绝对及区间、M2/X01单列；24seed探索性不晋级。
机制补充固定F29父来源四桌两seed8分片，完整正式评测后六终点只读前向KL/TV/改变率，
不新游戏/不训练、不当独立验证，受验证截止；当前rollout遥测与同局面描述分开。

## 5. 入口、接续、安全和交付

```powershell
python scripts/train_stage_f30.py --mode preflight --workers 4 --stop-at 2026-10-09T13:00:00+08:00
python scripts/train_stage_f30.py --mode all --workers 4
python scripts/train_stage_f30.py --mode status
python scripts/train_stage_f30.py --mode pause
# 后续仅用户明确新截止和恢复：
python scripts/train_stage_f30.py --mode all --workers 4 --resume-paused --stop-at <新的授权截止>
```

模式preflight/pilot/train/evaluate/pause/status/summarize/all共用锁/守卫，status只读，
pause不创建。恢复上一closure/PID创建/锁释放/源码提交完整，seed/task/历史计时不改，
不重训已提交update。G5未完整不COMPLETE，未完命令下窗口整条重跑，完整凭证仅
源码/命令/runtime一致可复用。watchdog独立监督工程/生产/验证/Git，普通交接与死亡
不同凭证，维护与生产归属明确，全部回收共享13:00期限，不改睡眠不自动关机。

Prompt69完整保存本执行规格，Report预计73_STAGE_F30_ROLE_WEIGHTED_ANCHOR_WINDOW1_REPORT。
实际归档编号重查，旧记录不覆盖。报告真实时间、六路样本/角色/课程/96pilot/504校准/
1536正式/4704评测实际量、完整遥测、预算/统计或缺失、当前屏障/下一缺失任务/接续。
活动墙钟/暂停/worker累计分开，未知null。源冻结与报告分别commit，只暂存F30、
保留33历史未跟踪，普通push30s最多重试一次，失败PUSH_PENDING，不影响授权计算。
模型数据本地忽略，不宣称Git备份。receipt绑定实际报告SHA/Gitblob/commit/远程/
最后进程核验。可每30min静默续查，仅阶段变化/失败/完成/需操作通知，闭窗暂停，
监控不代替watchdog。所有进程退出/锁释放/closure通过才能称“已安全停止，可以合盖”。
不改main、不Tag、不自动晋级、不换H1、不消费真人、不自动下一轮。
成功标准13:00前完整固定实验交付，或安全保存明确可接续进度，不降低验收或延时。
