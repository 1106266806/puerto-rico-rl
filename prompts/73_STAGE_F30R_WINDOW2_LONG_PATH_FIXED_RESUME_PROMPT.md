# F30R 第二执行窗口：长路径修复后的安全准入与长程对照

本文件归档用户本轮 PLEASE IMPLEMENT 实际执行规格；计划中的“不创建窗口”仅指
规划阶段，本次明确实施授权覆盖它。执行者GPT-6.1 Sol xhigh，夜间模式。

## 身份、状态与时间

继续codex/stage-f30r-runtime-safe-anchor，基线1d962582f5dd36c43100050c482197b6f161e4b8，
长路径修复6b4f19767ceef1c8b1a26db1135f0383e89e2225。协议
stage_f30r_role_weighted_parent_anchor_v1，首次manifest起点1791479397.661055。
窗口0001为ENGINEERING_CHECKPOINT且已关闭；G1原673通过1失败，修复后30项定向通过。
全部生产0，未冻结正式source/input/seed/budget/READY。保留Report75、76和失败证据。

只追加窗口0002，绑定旧closureSHA；不改原截止、起点及状态。新绝对截止为
2026-10-10T18:00:00+08:00。17:30训练/pilot/校准停派发，17:45全部计算验证统计结束，
17:55本地交付且禁止新网络，17:59最后有界回收，18:00前全部自有进程退出、锁释放。
工程接续修正及定向验证最多实际实施起90分钟；未解决安全问题保存工程检查点。
提前完成立即交付，不追加训练占时间。

## 第二窗口接入

实施前读取AGENTS、Report75/76，核验Git、closure、delivery/postcheck、PID原生ticks、锁。
独立工程guardian在长验收前隐藏启动。监督者捕获当前窗口ID、windowSHA、manifestSHA、
截止及回收时间，后续不跟随新active指针。旧脚本写死0001及旧时间，使用独立window2版本，
原辅助代码/哈希保留。控制器、worker、验证、Git、编排和维护进程真实认证登记，WD独立归属。

本地提交辅助不能要求十个文件尚未提交：审核本轮变化，存在变化只暂存显式本轮路径，
检查暂存内容再commit；无变化核验已有commit，不造空提交。之后verify_local_commit
逐项核验冻结执行文件与可读完整本地提交。33历史未跟踪Prompt不得纳入。
格式检查新增长路径及窗口测试，mypy src和入口/安全组件分开按既有范围执行。
本规格纳入source/protocol身份。all已有背景凭证时核验，不重复启动。

## 完整G1与准入

最终源码确定后不边测试边修改。全量pytest显式加载f25_legacy_compat和f27_legacy_web_compat，
不扩大鉴真范围；全范围Ruff、新增源码/测试/兼容插件格式、mypy src及入口/安全组件
--follow-imports=silent、compileall、10局随机整局、2seed跨进程replay。
包括真实U/W新旧两完整2048update精确等价、换窗口跨进程恢复、64局仪器及真实控制器回归。
新增已有commit/本轮待提交两路径、窗口绑定/旧字节mtime、长路径并发冲突、正常交接及重复启动测试。
仪器复用960000041/8196episode独立范围，不使用正式seed。

每次pytest用独立UUID临时目录，保留失败/未完成产物。本窗口完整G1失败即保全并交付
ENGINEERING_CHECKPOINT，不循环修复重试、不拼部分结果；此前673或30PASS不能代替。
G1 PASS后两次同进程/一次独立预检重入，冻结JSON字节mtime不变；本地提交门槛通过后自动生产。
GitHub普通push每次<=30秒失败最多一次重试，仍失败PUSH_PENDING不阻止已授权计算。

## 固定科学工作量

原F21 r0A权重+完整Adam，实际累计2348576/update1153，父SHA
580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349。
只改lr0.000075，不改moments/step/基础total_env_steps。P0/P1/P2始终原r0A/r1A/r2A。
U/W各三重复，20%池、beta0.10父到learner前向KL、温度1、额外角色熵0。
U原始全1；W仅choose_role4其余1，完整2048rollout均值归一化1，四轮minibatch复用。
平均权重1不保证损失或梯度强度相同；父策略不是正确答案。

核心损失沿用冻结F30数学代码，不重写PPO：
```python
weights = rollout_anchor_weights(role_flags, role_weight)
reference_logp = reference_log_probs(observations, masks, batch_size=512)
if arm == "U":
    anchor = parent_policy_kl(logits, reference_logp[indices], masks[indices])
elif arm == "W":
    rows = parent_kl_rows(logits, reference_logp[indices], masks[indices])
    anchor = (weights[indices] * rows).mean()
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
参考策略无梯度/eval、不进learner optimizer，构造不改RNG，恢复全部对象后最后恢复RNG。
每完整update原子保存model/Adam/collector/opponents/curriculum/allRNG/counts/telemetry，latest为提交事实。

pilot六路各32768样本，总196608/96update，重新父初始化；正式六路各524288/256，
总3145728/1536update，另从父初始化不继承pilot。四路/两路两波，每65536一次六路公平屏障，
共8屏障、8里程碑+current/previous，只补当前屏障缺口。课程原五组乘0.8，池target.20/floor.15。
终点池样本15%~25%，非池内部原floors，不达标不能追加采样。仅最终524288终点评测。
校准PARENT/pilot s0U/pilot s0W×28×6=504片2016局；正式7×28×24×4=4704片18816局。
CPU最多4worker，每worker一Torch线程。

seed从420000000扫描，stride1000003，TRAIN每重复524292、PILOT32772、cal6/eval24，
每namespace最多10000候选，精确排除旧F30及此前全部实际/预留/仪器范围。同rep两臂共namespace。
旧F30 NEEDS_HANDOFF及76pilot不迁移、不并入F30R。

## 编排、预算、统计

G1→freeze/localcommit→96pilot→504cal→一次冻结budget/任务→8barrier训练→4704eval→G5/机制/统计。
完整pilot/cal可信receipt齐全后冻结：
```python
training_estimate = max(pilot_cycle_seconds * 16, 4445.598022 * 4)
evaluation_estimate = max(calibration_active_seconds * 4704 / 504,
                          per_table_slowest_model_projection, 14896.900481)
reserve = max(3600.0, 1.25 * sum(completed_g1_command_seconds))
evaluation_finish_at = window["compute_finish_at"] - reserve
evaluation_dispatch_stop_at = min(window["dispatch_stop_at"], evaluation_finish_at - 900)
```
计时采用原F30稳定update保守定义/逐桌最慢模型推广+实测启动收尾，1.25安全系数，缺失不填0。
窗口剩余预算只决定推进量，不缩科学规模。eval最晚16:45结束/16:30停派发，实测G1慢则提前。
不能使用G5预留补游戏。lease/request共享一次now和相同deadline，初始化300秒、update/四座位900秒，
完整pytest受验证总截止。4704齐前只读数量完整性耗时，不解读效果/中间强度。

固定数组(7,28,24,4)，D00→M3唯一别名，任务seed_index→table→model；三比较W-U/W-PARENT/U-PARENT。
四座位配对平均，三重复×24seed交叉bootstrap10000、seed30030，同一抽样安排。
全部原门槛：22nonpool W-U排名>=.10/lo>0；≥2rep>0且all>=-.10；W-PARENT6pool>=.10/lo>0；
W-U6poollo>=-.10；M1/M2/M3/M4/M13/X01 W-PARENT逐桌ranklo>=-.10、firstlo>=-.03；
W-PARENT28桌点>=-.10且macrolo>=0；训练/课程/恢复/eval/G5通过。
全满足ROLE_WEIGHTED_ANCHOR_RETENTION_FOLLOWUP_CANDIDATE，主指标仅通过RETENTION_SIGNAL_WITH_TRADEOFFS，
未通过NO_SUPPORTED_ROLE_WEIGHTED_ANCHOR_REPAIR。非COMPLETE为NOT_ASSESSED，promotion NOT_AUTHORIZED。
F29父来源8片机制仅4704齐后只读前向，role/other KL/TV/flip与rollout遥测分开解释，不生成新游戏。

## 接续与交付

工程未过ENGINEERING_CHECKPOINT；正常排空时间不足PAUSED；未知退出/损坏/身份冲突NEEDS_HANDOFF/INVALID。
冻结后语义问题停止，不改源继续。preflight→all正常退出凭证，CLOSING禁新控制器/派发。
两阶段收尾，生产controller退出后WD复核closure，最终检查维护/工程guardian均退、锁释放才称可合盖。
每30分钟静默续查，阶段变化/失败/完成/需操作才通知，旧续查PAUSED，交付后暂停本次。WD承担硬停止。

入口：
```powershell
python scripts/train_stage_f30r.py --mode preflight --workers 4 --resume-paused --stop-at 2026-10-10T18:00:00+08:00
python scripts/train_stage_f30r.py --mode all --workers 4
```
已创建0002后preflight不用再次resume。后续恢复仍需用户新明确截止及指令。
Prompt73/Report预计77，执行时核对最大号，不覆盖71/72/75/76。报告G1/G5真实数、保留失败、
96/504/1536/4704、8屏障、课程遥测、预算/时间表、三比较28桌门槛或未评估、下一缺口、哈希、
两窗口墙钟/暂停/活动/worker累计未知null、Git与安全。源码/报告分提交，delivery绑定实际报告SHA、
Gitblob可规范换行、完整commit、远程和PID复核，写入者退出后postcheck。不改main/Tag、不晋级、
不换H1、不消费真人、不自动下一轮；模型及数据不宣称由Git异地备份。
