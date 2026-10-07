# F28第二执行窗口：完成父策略约束实验——GPT-6.1 Sol xhigh，10月8日12:00前交付

## 1. 当前状态与本窗口目标

继续现有F28，**不另开实验、不重置实验起点、不改变科学设置**。

制定计划检查时约北京时间2026年10月8日00:30，距12:00约11.5小时。
实际实施起点由窗口0002记录；计划时间不充当实际时钟。
目标先完成完整G1，再自动推进pilot、校准、正式训练、完整评测及G5；
时间不足保存已提交进度并安全暂停。

已核验分支codex/stage-f28-parent-policy-anchor，当前提交
4f3478eac132a2e940b9db7fb49cf2e322d7182d，工程代码提交
c4e18dcdf0534140e2d75140beea5d38d9bc60d1。第一窗口ENGINEERING_CHECKPOINT，
关闭及交付凭证记录进程已退出、锁释放。43项定向测试、64局仪器重放、七项静态/冒烟检查通过；
完整G1尚未通过，生产pilot、校准、训练、评测均0；正式源码/输入/种子/预算/READY未冻结。
受跟踪工作区干净，33个历史未跟踪文件保留。

执行者GPT-6.1 Sol xhigh。新窗口截止北京时间2026-10-08 12:00；旧窗口保留历史原值。

| 北京时间 | 硬边界 |
|---|---|
| 实际实施时 | 核验关闭凭证，追加窗口0002 |
| 最迟11:30 | pilot、校准、训练停止派发 |
| 11:45 | 所有计算和验证命令结束 |
| 11:55 | 完成本地交付，不再启动网络操作 |
| 11:59 | watchdog最后有界回收 |
| 12:00前 | 全部自有进程退出、锁释放 |

正式评测提前结束，为G5预留时间。提前完成立即交付。

原计划句“本次仅制定计划，不创建窗口、不启动计算”保留为规划阶段边界。
用户随后明确PLEASE IMPLEMENT THIS PLAN，已授权实际恢复、验收与计算；执行采用该明确指令。

## 2. 从工程检查点恢复，先完成完整G1

实施前读取AGENTS、Report70、工程快照、第一窗口closure和delivery receipt；
核验当前分支/提交/远程/工作区、manifest起点1791345878.0、旧登记进程实际退出、锁不存在、
工程文件等于快照、父模型/冻结对手/F27来源证据完整。

继续scripts/stage_f28.py、scripts/train_stage_f28.py、scripts/evaluate_stage_f28.py；
只修复阻碍本轮验收和恢复的F28问题，不修改旧F20–F27代码、规则或H1，不重新实现PPO/collector。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
STOP_AT = datetime(2026, 10, 8, 12, 0, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
window = execution_window(time.time(), STOP_AT)
# dispatch_stop_at=11:30, compute_finish_at=11:45, watchdog_reap_at=11:59
```

新窗口按实际安全关闭凭证接续；不能因旧窗口名义截止未到而改旧记录。

```powershell
python scripts/train_stage_f28.py --mode preflight --workers 4 --resume-paused --stop-at 2026-10-08T12:00:00+08:00
```

工程准备已追加0002并建立监督时，preflight直接使用当前窗口，不重复传resume。
最终源码确定后完整G1，验收期间不修改源码：全量pytest显式加载f25_legacy_compat和
f27_legacy_web_compat；全范围Ruff；F28源码/测试及兼容插件格式；mypy src与三个入口；
compileall、10随机整局、2seed跨进程replay；完整KL/梯度/C等价/C-K跨窗口恢复/事务/控制器/
暂停及64局仪器回归。43项旧PASS不代替G1。历史插件保持原鉴真范围，不扩大放行、不跳过失败。

f28_g1独立缓存和尝试身份；失败/未完成日志与仪器产物全部保留。重试独立临时目录，
不让pytest清空旧证据。未完成pytest重新完整执行，不拼接部分结果。
冻结前可修复后重验；源码/命令/运行时变化不复用不匹配PASS，冻结后语义问题停止交接。

G1通过，冻结源码/输入/种子，核验代码/配置/测试/协议全部由本地提交覆盖；
已有工程提交完全匹配时可复用，本轮改动另提交。保存正式local_backup.json后自动继续。
GitHub每次最多30秒，失败最多重试一次，仍失败PUSH_PENDING，不阻止授权计算。

## 3. 固定实验与核心训练代码

| 项目 | 固定设置 |
|---|---|
| 两臂 | C无父策略约束；K加入0.10倍父策略KL |
| 学习率/模型池 | 均0.000075/20% |
| 初始化 | 原F21 r0A权重及完整Adam |
| 重复 | 三次配对、六运行 |
| pilot | 各16,384样本，共48 update |
| 校准 | 504分片/2,016局 |
| 正式训练 | 各131,072样本/64 update |
| 正式总量 | 786,432样本/384 update |
| 正式评测 | 4,704分片/18,816局 |
| 资源 | CPU、最多4 worker、每worker一Torch线程 |

父checkpoint SHA256=580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349。
实际核验累计2,348,576样本和update1,153。按父配置严格加载模型/Adam后仅改lr，
不重置moments/step。P0/P1/P2保持原冻结r0A/r1A/r2A；正式从父模型重新初始化，
不继承pilot或仪器权重。

固定前向KL(parent||learner)、温度1、当前rollout全部learner决策含微动作等权，
不直接约束value，不增加optimizer更新。已有实现保留以下语义：

```python
def legal_log_probs(logits, mask):
    if logits.ndim != 2 or logits.shape != mask.shape:
        raise ValueError("logits/mask shape mismatch")
    if mask.dtype != torch.bool:
        raise ValueError("mask must be Boolean")
    if not torch.isfinite(logits).all():
        raise FloatingPointError("nonfinite logits")
    if not mask.any(dim=-1).all():
        raise ValueError("empty legal action set")
    logp = torch.log_softmax(logits.masked_fill(~mask, -torch.inf), dim=-1)
    return torch.where(mask, logp, torch.zeros_like(logp))

def parent_policy_kl(student_logits, parent_logp, mask):
    student_logp = legal_log_probs(student_logits, mask)
    parent_logp = parent_logp.detach()
    if parent_logp.shape != student_logp.shape:
        raise ValueError("reference shape mismatch")
    if not torch.isfinite(parent_logp).all():
        raise FloatingPointError("nonfinite reference")
    parent_p = torch.where(mask, parent_logp.exp(), torch.zeros_like(parent_logp))
    if not torch.allclose(parent_p.sum(-1), torch.ones_like(parent_p.sum(-1)), atol=1e-5, rtol=1e-5):
        raise ValueError("reference distribution not normalized")
    per_row = (parent_p * (parent_logp - student_logp)).sum(-1)
    if not torch.isfinite(per_row).all() or (per_row < -1e-5).any():
        raise FloatingPointError("invalid anchor KL")
    return per_row.mean()
```

保留当前完整设备/身份/数值校验，不用示例替换更完整实现。

```python
loss = policy_loss + config.value_coef * value_loss - config.entropy_coef * entropy
if anchor_beta != 0.0:
    anchor_kl = parent_policy_kl(logits, reference_logp[indices], masks[indices])
    loss = loss + anchor_beta * anchor_kl
if not torch.isfinite(loss):
    raise FloatingPointError("nonfinite loss")
optimizer.zero_grad(set_to_none=True)
loss.backward()
grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), config.max_grad_norm)
if not torch.isfinite(grad_norm):
    raise FloatingPointError("nonfinite gradient")
optimizer.step()
```

参考eval/无梯度、不在learner optimizer；512批次缓存、四轮复用，构造不改变RNG，
恢复全部对象后最后恢复保存RNG。加载器要求optimizer，沿用临时参考Adam严格加载后丢弃，
不传None。C跳过参考损失，与F27 P20两次update精确等价。遥测不调参/选模。

正式seed从380,000,000逐整数扫描，精确排除F27及此前实际/预留/仪器空间；同重复C/K共享，
pilot和正式分开，新seed不测试。每65,536样本六路公平屏障，只补当前缺口；
终点池占15%-25%，非池条件floors通过，失败不追加修补。

## 4. 本窗口编排、预算与完整判断

顺序：完整G1→冻结及本地提交核验→六路pilot→504校准→冻结完整预算/任务→正式训练→
4,704评测→G5→统计→报告和安全退出。

```powershell
python scripts/train_stage_f28.py --mode all --workers 4
```

完整pilot/校准receipt齐全后一次冻结：

```python
training_estimate = max(pilot_cycle_seconds * 8, 4445.598022)
evaluation_estimate = max(calibration_active_seconds * 4704 / 504,
                          per_model_table_max_projection, 14896.900481)
```

pilot包含参考前向/KL；第二估计按原逐桌逐模型完整耗时最大值推广+实测启动收尾。
缺可信计时不能填零或提前冻结。

```python
def phase_schedule(window, g1_seconds):
    if not g1_seconds or any(isinstance(x, bool) or not math.isfinite(x) or x <= 0 for x in g1_seconds):
        raise ValueError("missing completed G1 timing")
    reserve = max(3600.0, 1.25 * sum(g1_seconds))
    finish = window["compute_finish_at"] - reserve
    return {"window_id": window["window_id"], "g5_reserve_seconds": reserve,
            "evaluation_finish_at": finish,
            "evaluation_dispatch_stop_at": min(window["dispatch_stop_at"], finish - 900),
            "validation_finish_at": window["compute_finish_at"]}

def make_job(task, window, phase_finish, pause_requested):
    now = time.time()
    dispatch_stop = min(window["dispatch_stop_at"], phase_finish - 900)
    if pause_requested or now >= dispatch_stop:
        return None
    deadline = min(now + 900, phase_finish, window["compute_finish_at"])
    return WorkerJob(task_id=task.task_id,
        request=build_request(task, window_id=window["window_id"], deadline_at=deadline),
        deadline_at=deadline)
```

正式评测最晚10:45结束、10:30停止派发，G1更慢进一步提前；不得用G5预留补游戏。
request/lease同deadline，初始化300秒，update/分片900秒；完整pytest受验证总截止。
不要求全实验装入窗口才推进；不足保存完整提交并暂停，不减规模。

统计固定(7,28,24,4)，同seed/座位配对后四座位平均：

```python
COMPARISONS = {"K_minus_C": ((1,3,5),(2,4,6)),
               "K_minus_PARENT": ((0,0,0),(2,4,6)),
               "C_minus_PARENT": ((0,0,0),(1,3,5))}
rng = np.random.default_rng(28028)
rep_draws = rng.integers(0,3,size=(10_000,3))
seed_draws = rng.integers(0,24,size=(10_000,24))
```

所有比较/指标共用抽样，原F28门槛全部沿用：K-C22非POOL排名>=0.10/区间下界>0；
至少2重复正/全部>=-0.10；K-PARENT六POOL>=0.10/下界>0，K-CPOOL下界>=-0.10；
五控制+X01逐桌排名下界>=-0.10/第一组比例差下界>=-0.03；K-PARENT28桌点>=-0.10/
宏平均下界>=0；训练/课程/完整性/G5全部通过。
全过PARENT_ANCHOR_RETENTION_FOLLOWUP_CANDIDATE，主指标过但其他不足
RETENTION_SIGNAL_WITH_TRADEOFFS，否则NO_SUPPORTED_PARENT_ANCHOR_REPAIR。
4704齐全前只读数量/完整性/耗时。G5不过不能COMPLETE，非COMPLETE=NOT_ASSESSED，
24seed仅探索性证据，promotion_status=NOT_AUTHORIZED。

## 5. 暂停、监控与交付

独立隐藏watchdog长验收前启动，覆盖控制器/worker/验证/Git，登记PID/创建时间/归属。
正常preflight→all核验退出凭证；未知退出NEEDS_HANDOFF，不自动重启。
latest.json唯一提交事实，已提交分片/屏障/计时只核验。窗口结束/主动暂停排空后PAUSED，
工程未准入ENGINEERING_CHECKPOINT。G5仅完整匹配命令凭证复用，未完成命令重新执行。
不改睡眠、不关机，只有全部自有进程退出/锁释放/closure通过才说可合盖。

可建立30分钟静默续查，仅阶段变化/失败/完成/需操作通知；窗口关闭暂停。
监控不承担硬停止，也不授权自动下窗口。
编号实施时核对，Prompt67 STAGE_F28_WINDOW2_NOON_RESUME_PROMPT，
Report71 STAGE_F28_PARENT_POLICY_ANCHOR_WINDOW2_REPORT。保留66/70和全部旧记录。
报告列两窗口时间/暂停间隔/worker累计、G1/G5、真实数量/课程/预算/统计或缺失/哈希/安全退出。
源码改动和报告分别提交，只暂存本轮，保留33未跟踪；交付凭证绑定报告SHA/Gitblob/完整commit/
远程状态/最终进程核验。11:55后不发起网络。
成功标准12:00前完整实验与交付，或安全可续工程/计算进度；不改main/Tag，不晋级，
不换H1、不消费真人回放、不自动下一轮。

### 实際採用的續執行補充

- 窗口0002在任何本轮代码修改前建立，实际起点以window.json为准。
- pytest规范命令仍参与源码/运行时缓存身份；每次执行另存execution_command，
  basetemp追加窗口ID与UUID，避免重试覆盖仪器历史。该变化在完整G1前完成。
- 原句规划限制被本次明确实施指令覆盖；本地已核验Git提交为启动门槛。
