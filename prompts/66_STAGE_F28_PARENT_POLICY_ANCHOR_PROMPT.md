# F28：父策略约束能否缓解续训退化——GPT-6.1 Sol xhigh，10月8日13:00前交付

## 1. 研究目标、固定规模与时间

由 **GPT-6.1 Sol xhigh** 实施并执行。采用用户选择的方向：**保持低学习率和20%冻结模型池，只比较是否加入父策略约束。**

已经核验的F27结果是：实验、完整评测及G5均完成，进程已安全退出。
10%池相对20%池，在22个保留桌上的排名改善为 **+0.016888，95%区间[−0.048295,+0.080019]**。
没有建立“降低池比例能改善保留”的证据；这不等于证明降低池比例无效。
来源为 `reports/69_STAGE_F27_POOL_RATIO_RETENTION_WINDOW2_REPORT.md`。

本轮检验：同样从父模型继续学习，适度限制动作概率偏离父策略，能否减少原有能力退化，
同时保留对模型对手的进步？设计借鉴PPO与教师策略蒸馏思想，具体约束和系数为本轮预先固定选择，
不是文献保证有效的参数。参考 https://arxiv.org/abs/1707.06347 和 https://arxiv.org/abs/1511.06295 。

### 固定两臂

| 项目 | C：对照臂 | K：父策略约束臂 |
|---|---|---|
| 学习率 | 0.000075 | 0.000075 |
| 冻结模型池 | 20% | 20% |
| 父策略KL系数 | 0 | **0.10** |
| 额外角色熵 | 0 | 0 |
| 初始化 | 原F21 r0A权重及Adam | 相同父状态 |
| 正式训练量 | 每重复131,072样本 | 相同 |

```python
PROTOCOL = "stage_f28_parent_policy_anchor_v1"
RUN_IDS = tuple(f"s{rep}{arm}" for rep in range(3) for arm in ("C", "K"))
RUN_SPEC = {
    f"s{rep}{arm}": {
        "replicate": rep, "arm": arm,
        "anchor_beta": {"C": 0.0, "K": 0.10}[arm],
    }
    for rep in range(3) for arm in ("C", "K")
}
LEARNING_RATE = 7.5e-5
POOL_SHARE = 0.20
TARGET_SAMPLES = 131_072
PILOT_SAMPLES = 16_384
SAMPLES_PER_UPDATE = 2_048
SEGMENT_SAMPLES = 65_536
```

其他PPO、奖励、网络、观察、动作和课程设置沿用F27的P20路径。固定温度1，不增加退火、
自适应KL系数或额外更新。pilot六运行各16,384样本共48update；校准PARENT/pilot s0C/s0K
×28桌×6seed=504分片；正式六运行共786,432样本/384update；正式评测七模型×28桌×24seed
×四座位=4,704分片/18,816局。CPU、最多4worker、每worker1Torch线程，四路/两路两波，
65,536样本公平屏障。

系数0.10只检验一个固定方案。不通过pilot效果选系数，不因正式结果不理想补跑其他系数；
本轮失败不能推广为所有父策略约束无效。

### 执行窗口

从实际实施开始至北京时间2026年10月8日13:00。实验manifest永久冻结科学设置及首次时间；
每窗口独立记录截止和用户授权；已有F28记录核验沿用不能重新计时。时间不足保存完整提交，
后续必须得到新截止和明确恢复指令。

最迟12:30训练/pilot/校准停派发；12:45全部计算和验证结束；12:55本地交付且不再启动网络；
12:59最后有界回收；13:00前全部自有进程退出、锁释放。正式评测另为G5提前结束。提前完成立即交付。

原规划文字“本次输出仅为计划，不创建运行、执行窗口或启动计算”仅描述上一规划阶段。
用户本次明确以PLEASE IMPLEMENT THIS PLAN授权实施及执行，故现在按以下顺序建立运行并计算。
不以这句规划阶段说明阻止本次明确实施授权。

## 2. 核心训练代码与恢复身份

### 实现边界

基线重新核验为19e311b732a74cd95c5fbfbb45f6be39c7e1f5fe，分支codex/stage-f28-parent-policy-anchor。
新增scripts/stage_f28.py、train_stage_f28.py、evaluate_stage_f28.py，运行目录
runs/ppo_baseline/stage_f28_parent_policy_anchor/。复用已验收collector、事务存储底层、
整局评测和worker生命周期。F28定义自己的实验身份和编排，不能修改历史模块全局变量，
或直接把F27硬编码入口换目录运行。旧F20–F27执行代码/产物、规则引擎、H1保持不变。
新增F28局部updater保持F20运算顺序，仅加入下述损失，不重新实现collector/GAE/Adam。

### 父模型、参考策略与初始化

父checkpoint：runs/ppo_baseline/stage_f21_role_exploration_v3/formal/r0A/milestone_001048576.pt
SHA256：580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349。
实际核验累计样本2,348,576、update1,153。两臂用父配置严格加载权重和完整Adam，
再仅改学习率0.000075。不重置/缩放moments/step，不改total_env_steps。

参考策略始终该原始父模型，独立只读、eval且requires_grad_(False)，不加入learner优化器。
仅读取当前learner合法观察和mask，不读取隐藏状态，不替learner选动作。P0/P1/P2池与参考用途不同。

```python
with torch.random.fork_rng(devices=[]):
    reference = build_policy(parent_config)
    load_checkpoint(parent_path, reference, None, parent_config)
reference.eval()
reference.requires_grad_(False)
```

调用形式以实际严格加载器签名为准，参考文件哈希、模型状态、配置须真实核验。
全部模型/参考/对手/collector构造后最后恢复全部RNG。

### KL定义与关键代码

L = L_PPO + beta * E_current_rollout[KL(pi_parent || pi_learner)]。
覆盖全部learner决策含模型池、原五组、微动作，每样本等权，在同一合法集合上计算。
不直接约束value输出，共享主干仍受KL梯度。不使用旧回放/真人/教师强制动作/额外环境样本。
父策略KL与PPO相邻更新approx_kl分开记录。

```python
import torch

def legal_log_probs(logits, mask):
    if logits.ndim != 2 or logits.shape != mask.shape:
        raise ValueError("logits/mask shape mismatch")
    if mask.dtype != torch.bool:
        raise ValueError("mask must be Boolean")
    if not torch.isfinite(logits).all():
        raise FloatingPointError("nonfinite logits")
    if not mask.any(dim=-1).all():
        raise ValueError("empty legal action set")
    values = logits.masked_fill(~mask, -torch.inf)
    logp = torch.log_softmax(values, dim=-1)
    return torch.where(mask, logp, torch.zeros_like(logp))

def parent_policy_kl(student_logits, parent_logp, mask):
    student_logp = legal_log_probs(student_logits, mask)
    parent_logp = parent_logp.detach()
    if parent_logp.shape != student_logp.shape:
        raise ValueError("reference shape mismatch")
    if not torch.isfinite(parent_logp).all():
        raise FloatingPointError("nonfinite reference")
    parent_p = torch.where(mask, parent_logp.exp(), torch.zeros_like(parent_logp))
    per_row = (parent_p * (parent_logp - student_logp)).sum(dim=-1)
    if not torch.isfinite(per_row).all():
        raise FloatingPointError("nonfinite anchor KL")
    if (per_row < -1e-5).any():
        raise FloatingPointError("invalid negative KL")
    return per_row.mean()
```

参考分布每完整rollout后按固定512批次no_grad缓存，四轮minibatch复用；可重建，不算新历史样本。
原PPO归一化、排列、ratio、clip、value和entropy顺序保持。

```python
loss = policy_loss + config.value_coef * value_loss - config.entropy_coef * entropy
if anchor_beta != 0.0:
    anchor_kl = parent_policy_kl(logits, reference_logp[indices], masks[indices])
    loss = loss + anchor_beta * anchor_kl
if not torch.isfinite(loss):
    raise FloatingPointError("nonfinite total loss")
optimizer.zero_grad(set_to_none=True)
loss.backward()
grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), config.max_grad_norm)
if not torch.isfinite(grad_norm):
    raise FloatingPointError("nonfinite gradient")
optimizer.step()
```

同次backward/裁剪前加KL，禁止PPO后再额外优化“拉回”。C零系数跳过参考损失并与F27 P20精确等价。
两臂动作、旧log-prob、GAE均来自各自当前策略。

### 恢复校验和遥测

完整身份额外绑定protocol、anchor_beta、PARENT_TO_LEARNER、temperature1.0、
ALL_LEARNER_ROLLOUT_SAMPLES、reference_checkpoint_sha256、reference_config_hash、objective_config_hash。
预期从实际冻结文件/manifest重算，错误臂/系数/方向/参考/源码/学习率在训练权重加载前拒绝，
不能现场修正继续。checkpoint保存完整模型/Adam/环境/对手/课程/RNG/计数/遥测，latest.json唯一提交事实。
参考权重不用重复保存，但每次加载及最终验收核验实际文件。
记录PPO损失、父KL、加权KL、entropy、clip fraction、梯度范数及耗时。
C更新后可只读前向诊断，不改变随机流；所有诊断只解释，不触发调参/选模/效果早停。

## 3. 工程准入、种子与固定执行

### G1重点验收

源码确定后再验收，不边测试边改。必须覆盖：手算KL/同策略零/单合法零/非法零梯度/
极端有限logits/空mask拒绝；参考无梯度无参数改变，扰动learner梯度正确且同次裁剪/Adam。
C与F27 P20同仪器seed两次完整2048update精确一致。C/K分别比较连续两次与一次提交退出进程
换窗口恢复第二次，逐项模型/Adam/collector/对手/课程/RNG/计数比较。
错误参考哈希/系数/方向/学习率/旧协议/配置在权重加载前失败。
generation/指针/receipt/屏障/ACK丢失，旧lease拒绝新窗口重复提交，完成计时不重写。
正常preflight→all交接可验证，无有效凭证控制器死亡NEEDS_HANDOFF、不自动重启。
校准/正式训练/评测/G5命令边界暂停恢复，重复预检及独立进程重入冻结字节/mtime不变。

整局仪器PARENT/K终点×M2/X01/D03/H03，既有seed同/跨进程四座位，共64局，新正式seed不测试。
G1/G5均全量pytest、全范围Ruff、新格式、mypy src/三个入口、compileall、10随机局、2seed跨进程replay。
独立f28_g1/f28_g5缓存、独立尝试。历史兼容插件保持原狭窄范围、不扩大哈希放行/删除失败/跳过用例。
旧562PASS不替代本次，记实际总数。

### 来源和种子

核验F27 COMPLETE/G5/终点/报告/交付/关闭凭证，父/对手/课程/配置/依赖。历史结果不并入F28。

```python
SEED_SEARCH_START = 380_000_000
SEED_STRIDE = 1_000_003
SEED_SPECS = (
    [(f"TRAIN_s{i}", 131_076, SEED_STRIDE) for i in range(3)]
    + [(f"PILOT_s{i}", 16_388, SEED_STRIDE) for i in range(3)]
    + [("CALIBRATION", 6, 1), ("EVALUATION", 24, 1)]
)
```

每namespace最多10000候选，精确排除F27及此前实际/预留/仪器空间。同重复C/K共享namespace允许分歧。
训练仪器既有960000041/8196episode独立范围、记录重复来源/实际游标；上界与零learner贡献检查有效。

### 顺序

核验Git/历史→创建manifest/窗口→watchdog→实现/G1→冻结source/config/input/seed→本地提交核验
→六pilot→504校准→预算/正式任务→六正式/公平屏障→4704评测→G5/统计/交付。
课程两臂同原五组乘0.8，池目标0.20/floor0.15。终点池15%-25%，非池原floors，失败不补采。
pilot和正式重新从父初始化，正式不继承pilot，保留65536/131072里程碑，不评价中途强度。

## 4. 分时段预算、完整评测及判断

### 预算和时间保护

```python
training_estimate = max(pilot_cycle_seconds * 8, 4445.598022)
evaluation_estimate = max(
    calibration_active_seconds * 4704 / 504,
    per_model_table_max_projection,
    14896.900481,
)
```

pilot周期取两波活动墙钟和稳定update外推较大值，含参考/KL开销。
校准第二项逐桌三个模型各六分片最大耗时较慢值推广7模型×24seed÷4，加启动收尾。
历史仅规划下界，不代替新校准；缺完整receipt/可信活动时间不能冻结预算。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
import math
STOP_AT = datetime(2026,10,8,13,0,tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
def phase_schedule(window, g1_command_seconds):
    if not g1_command_seconds or any(
        isinstance(x,bool) or not math.isfinite(x) or x<=0 for x in g1_command_seconds
    ):
        raise ValueError("missing completed G1 timing")
    reserve=max(3600.0,1.25*sum(g1_command_seconds))
    finish=window["compute_finish_at"]-reserve
    return {
        "window_id":window["window_id"], "g5_reserve_seconds":reserve,
        "evaluation_finish_at":finish,
        "evaluation_dispatch_stop_at":min(window["dispatch_stop_at"],finish-900),
        "validation_finish_at":window["compute_finish_at"],
    }
def make_job(task, window, phase_finish, pause_requested):
    now=time.time()
    dispatch_stop=min(window["dispatch_stop_at"],phase_finish-900)
    if pause_requested or now>=dispatch_stop:
        return None
    deadline=min(now+900,phase_finish,window["compute_finish_at"])
    return WorkerJob(
        task_id=task.task_id,
        request=build_request(task,window_id=window["window_id"],deadline_at=deadline),
        deadline_at=deadline,
    )
```

正式评测最晚11:45结束/11:30停派发，G1慢则提前。初始化300秒、完整update/分片900秒。
pytest受验证总截止，不套900秒。不要求整实验装入当前窗口才能推进；不足安全暂停，不缩科学规模。
完整pilot/校准未齐不得正式训练。

### 评测统计

28桌和D00→M3唯一别名保持F27，顺序seed_index→table→model。

```python
EVAL_MODELS=("PARENT","s0C","s0K","s1C","s1K","s2C","s2K")
EXPECTED_SHAPE=(7,28,24,4)
COMPARISONS={
    "K_minus_C":((1,3,5),(2,4,6)),
    "K_minus_PARENT":((0,0,0),(2,4,6)),
    "C_minus_PARENT":((0,0,0),(1,3,5)),
}
POOL_TABLES=("D01","D02","D03","H01","H02","H03")
def paired_gains(ranks,first):
    validate_complete_arrays(ranks,first,EXPECTED_SHAPE)
    rank_gain,first_gain={},{}
    for name,(baseline,candidate) in COMPARISONS.items():
        rank_gain[name]=np.stack([
            (ranks[b].astype(float)-ranks[c]).mean(axis=-1)
            for b,c in zip(baseline,candidate,strict=True)
        ])
        first_gain[name]=np.stack([
            (first[c].astype(float)-first[b]).mean(axis=-1)
            for b,c in zip(baseline,candidate,strict=True)
        ])
    return rank_gain,first_gain
def bootstrap_schedule():
    rng=np.random.default_rng(28028)
    return rng.integers(0,3,size=(10000,3)),rng.integers(0,24,size=(10000,24))
```

主要指标22非POOL桌K-C平均排名改善，既有保留测试不全称未训练。
先平均配对四座位，再交叉重采3训练重复/24seed，桌等权，全部指标共抽样。严查形状/有限/
唯一合法索引/draw整数范围。4704齐前只读数量/完整性/耗时，不读效果。
评测不加载参考，C/K同低lr配置严格加载，历史对手不变。

### 固定标签

候选PARENT_ANCHOR_RETENTION_FOLLOWUP_CANDIDATE全部要求：
K-C22桌排名>=0.10且95%下界>0；至少两重复>0且全>=-0.10；K-PARENT六POOL>=0.10且下界>0；
K-C六POOL下界>=-0.10；K-PARENT M1/M2/M3/M4/M13/X01逐桌排名下界>=-0.10/第一组差下界>=-0.03；
全部28桌排名点>=-0.10、宏平均下界>=0；训练/课程/恢复/完整评测/G5通过。

```python
def evidence_label(status,kc,kp):
    if status!="COMPLETE": return "NOT_ASSESSED"
    validate_exact_summary_groups(kc,kp)
    primary=kc["retention_rank"][0]>=0.10 and kc["retention_rank"][1][0]>0
    consistency=sum(x>0 for x in kc["replicate_retention"])>=2 and all(x>=-0.10 for x in kc["replicate_retention"])
    pool_ok=kp["pool_rank"][0]>=0.10 and kp["pool_rank"][1][0]>0 and kc["pool_rank"][1][0]>=-0.10
    retention_ok=guards_pass(kp["guards"]) and all(row["rank"][0]>=-0.10 for row in kp["tables"].values()) and kp["macro_rank"][1][0]>=0
    if primary and consistency and pool_ok and retention_ok: return "PARENT_ANCHOR_RETENTION_FOLLOWUP_CANDIDATE"
    if primary: return "RETENTION_SIGNAL_WITH_TRADEOFFS"
    return "NO_SUPPORTED_PARENT_ANCHOR_REPAIR"
```

辅助验证强制恰好3重复/28桌/6保护桌，禁止空集合通过。guards_pass落实逐桌下界。
报告三比较/逐重复/28绝对和区间，M2单列；机制诊断不新增门槛，24seed探索性，PARENT引用不增独立重复。

## 5. 入口、安全暂停与交付

```powershell
python scripts/train_stage_f28.py --mode preflight --workers 4 --stop-at 2026-10-08T13:00:00+08:00
python scripts/train_stage_f28.py --mode all --workers 4
python scripts/train_stage_f28.py --mode pause
python scripts/train_stage_f28.py --mode all --workers 4 --resume-paused --stop-at <新的授权截止>
```

模式preflight/pilot/train/evaluate/pause/status/summarize/all。status只读，pause不创建实验，
单独阶段不能绕过准入/终止。新窗口不改seed/任务ID/历史提交，latest/分片/屏障/计时只核验不重跑。
窗口/主动排空PAUSED，工程未通过ENGINEERING_CHECKPOINT。未知退出/损坏/身份冲突/冻结语义问题
保存证据停止，不能现场改代码继续。评测齐但G5未通过不COMPLETE/有效标签。
watchdog长验收前隐藏启动，PID/创建/归属登记；控制器退出回收自有进程，共享总截止。
不改睡眠/不关机；仅全退出、锁释放、closure通过才称“已安全停止，可以合盖”。
G1后本地源码/测试/配置/协议提交核验，自动pilot。普通push<=30秒最多重试一次，失败PUSH_PENDING不阻止。
重核编号预计Prompt66及Report70，各窗口独立报告；完整规格归档。
Report列工程/失败尝试/六运行样本课程/504和4704量/预算/统计或缺失/参考及源码哈希/
墙钟和worker时间/Git/安全证据，未知null。源码和报告分别提交，只本轮文件，33历史未跟踪保留；
运行数据/权重不宣称Git备份。可每30分钟静默检查仅阶段变/失败/完成/需操作通知，闭窗暂停。
不改main/Tag、不晋级、不换H1、不用真人数据、不自动下轮。10月8日13:00前完整交付或可靠安全保存。

## 本次实施记录补充

用户于2026-10-07明确请求实施上述计划。manifest首次实施起点记录北京时间12:04:38，
窗口0001截至2026-10-08T13:00:00+08:00；Git新分支操作受沙箱保护，通过授权的提权命令创建。
原规划所有实验规模、损失方向/系数、判断、安全和历史保护要求均沿用。

### 用户在实施期间的停止指令（2026-10-07）

用户原话：

> 我今天13:00临时有点事情要出趟门，需要熄屏，大约在10.7 13:00要出门，现在希望你能够有序停止，最好可以确保下回运行时可以接续，如果不行最小化损失

实际采用：立即停止自动推进，完成正在收尾的定向测试后保存工程检查点；不启动全量G1、
pilot、校准或正式任务。原manifest及窗口记录保持不变，单独记录唯一USER_REQUEST及
2026-10-07T13:00:00+08:00提前停止约束，确认全部自有进程退出、锁释放后关闭窗口0001。
状态ENGINEERING_CHECKPOINT，不伪造完整G1或正式准入。保存全部失败尝试、43项定向PASS、
七项静态/随机/replay验证及代码Git提交。后续需用户明确新截止，首先以preflight模式
--resume-paused --stop-at恢复完整工程验收；原10月8日授权不作为自动续跑依据。
