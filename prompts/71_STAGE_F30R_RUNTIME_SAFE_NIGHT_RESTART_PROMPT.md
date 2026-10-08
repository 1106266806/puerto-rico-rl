# F30R：接入安全修复并重启长程对照——GPT-6.1 Sol xhigh，10月9日13:00前交付

## 1. 目标与已确认选择

继续研究F30的等权父策略约束U与角色加权约束W，先完成运行管理修复，再推进夜间计算。
用户已确认：北京时间2026年10月9日13:00截止；旧F30的76次pilot及全部证据保留；
新版本重新执行完整96次pilot，不迁移旧状态。不改变训练目标、正式样本量、重复或评测。
由GPT-6.1 Sol xhigh实施。提前完成交付，时间不足保存可接续进度。

规划时约00:35，剩余约12小时25分钟；历史完整G1约82分钟，正式长训练约5小时，
完整评测约4小时以上，另需实现、校准和验收。不承诺本窗口全部完成。
实际实施创建独立manifest和首窗口，开发、测试、Git全部计时，已有记录不得重置。

|北京时间|要求|
|---|---|
|02:00|停止扩大工程范围；安全接入仍不完整则保存工程检查点|
|12:30|pilot/校准/训练停止派发|
|12:45|全部计算及验证结束|
|12:55|本地交付完成，禁止新网络操作|
|12:59|watchdog最后有界回收|
|13:00前|自有进程退出、锁释放、关闭凭证完成|

原规划“本计划不创建实验、窗口或后台进程”；本次用户PLEASE IMPLEMENT THIS PLAN
明确授权按上述期限实施，故执行时创建F30R独立记录和必要监督，不改变旧F30。

## 2. 独立执行身份与安全接入

基线c4ce5164e26a3a3a5a9831fadbae84418a94d3e6，实施时重验。分支
codex/stage-f30r-runtime-safe-anchor。协议stage_f30r_role_weighted_parent_anchor_v1，
目录runs/ppo_baseline/stage_f30r_role_weighted_parent_anchor。
新增scripts/stage_f30r.py、train_stage_f30r.py、evaluate_stage_f30r.py。
F30R为同一科学问题的重新执行，独立manifest/窗口/种子/提交。旧F30保持NEEDS_HANDOFF，
不改旧manifest、不清除故障、不覆盖Report73。复用冻结F30数学/collector/事务组件，
新版本自行编排，不修改历史模块全局变量，不把旧控制器换目录当新入口。

完整历史Git对象、模型、配置及源码检查在preflight准入、后续恢复准入和最终验收执行。
运行身份从已验证并冻结的本地清单构造；暂停快照只读指针/receipt及哈希，不重跑历史Git。

```python
blob = read_git_blob(ROOT, revision=historical_commit,
    relative_path=source_path, expected_sha256=frozen_sha256,
    deadline_at=admission_deadline, evidence_directory=attempt_directory)
context = build_verified_runtime_context(manifest=manifest,
    source_manifest=source_manifest, input_manifest=input_manifest, seed_manifest=seed_manifest)
```

辅助函数实际核验身份和配置。Git失败不得放行准入；纯push失败仅PUSH_PENDING。
进程保护覆盖控制器、worker、验证、Git、编排及watchdog：整数创建ticks绑定PID及owner，
直接进程保留句柄/启动凭证；后代逐边核验父子时间，错误子树排除；实际终止在同一句柄
核验创建与存活；独立watchdog独立监督关系，不冒充worker后代。不按名称批量终止。

先CLOSING停止派发，再排空、保存本地进度与控制器退出凭证；独立watchdog确认控制器
和子进程退出后发布closure。组件局部排空不代表全窗口可合盖；维护进程也须实际退出。

```python
try:
    run_authorized_stages(context)
except WindowPause as pause:
    enter_closing_state(context, reason=pause.reason)
    result = finalize_pause(receipt_path=context.pause_receipt,
        window_identity=context.identity, reason=pause.reason,
        deadline_at=context.stop_at, cleanup=cleanup_authenticated_children,
        snapshot=read_committed_progress_without_git, release_lock=release_owned_lock,
        verify_closed=verify_children_exited_and_lock_released)
    publish_controller_exit(result)
finally:
    close_owned_handles()
```

回调有界且实际实现，任何异常保存错误；磁盘无法写证据不得虚构交付。
CLOSING期间禁止新控制器进入。最终所有自有进程及watchdog退出、锁释放才可合盖。

## 3. 完整准入与固定训练

集成测试：暂停注入3221225794仍保存/清理；禁止收尾调用Git；控制器死亡与遗留worker；
PID复用/未知创建/外部watchdog归属；Git超时/锁释放/receipt发布故障；共享截止；正常
preflight→all、主动暂停、自然到期、重复关闭及CLOSING重入。失败独立留证，插件不扩大。

最终源码固定后完整G1：全量pytest显式既有历史插件，全范围Ruff，新文件/保护组件格式，
mypy src/三入口/保护组件，compileall，10局随机整局，2seed跨进程replay，64局仪器；
新旧U/W相同仪器seed连续两次完整update精确一致，新U/W跨进程/窗口恢复精确一致。
旧695项及组件22项仅背景。每次UUID临时目录，未完成命令整条重跑；测试期间不改源。
PASS后源码/测试/配置/协议本地提交并核验，才进入生产。

父为原F21 r0A权重及完整Adam，SHA
580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349，
累计2348576样本/1153update。先严格父配置加载，再只改lr0.000075，不重置Adam。
冻结池20%原r0A/r1A/r2A。U/W各三重复，双方前向KL(parent||learner)beta0.10、温度1。
U全1；W仅choose_role原始4、其他1；完整2048rollout均值归一化1一次，四轮复用。
不重写PPO/GAE/奖励，不二次minibatch归一化，不增加优化器step；完整遥测绑定事务。

|集合|固定量|
|---|---|
|pilot|六路32768，共196608样本/96update|
|正式|六路524288，共3145728样本/1536update|
|公平屏障|每65536一次，共8次|
|校准|504分片/2016局|
|正式评测|4704分片/18816局|
|资源|CPU，4worker，每worker一个Torch线程|

```python
weights = rollout_anchor_weights(role_flags, role_weight)
reference_logp = reference_log_probs(observations, masks, batch_size=512)
if arm == "U":
    anchor = parent_policy_kl(logits, reference_logp[indices], masks[indices])
else:
    anchor = (weights[indices] * parent_kl_rows(
        logits, reference_logp[indices], masks[indices])).mean()
loss = ppo_loss + 0.10 * anchor
optimizer.zero_grad(set_to_none=True)
loss.backward()
clip_and_validate_gradients(model)
optimizer.step()
```

种子420000000起逐整数精确排除旧F30及此前实际/预留/仪器，未用预留也排除。
stride1000003，每namespace最多10000候选；TRAIN_s0/1/2各524292；PILOT_s0/1/2各32772；
CALIBRATION6/stride1、EVALUATION24/stride1。同重复共享namespace，pilot/正式各自父初始化。
仪器复用已登记960000041/8196独立空间，不用新正式seed。

## 4. 夜间编排、预算与判断

顺序：旧关闭/来源 → manifest/窗口/watchdog → 安全接入/真实控制器测试 → 完整G1
→ 本地冻结提交 → 完整pilot → 504校准 → 冻结预算 → 8屏障正式 → 4704评测
→ G5/机制/统计/交付。

```powershell
python scripts/train_stage_f30r.py --mode preflight --workers 4 --stop-at 2026-10-09T13:00:00+08:00
python scripts/train_stage_f30r.py --mode all --workers 4
```

保留pilot/train/evaluate/pause/status/summarize，执行共锁/准入，status只读、pause不创建。
完整pilot/校准receipt才一次冻结训练max(pilot_cycle*16,4445.598022*4)，评测max(
校准墙钟*4704/504、逐桌最慢模型投影、14896.900481)，原F30保守定义及1.25系数。
缺可信计时不填零，窗口预算只决定推进量、不减科学规模。

```python
reserve = max(3600.0, 1.25 * sum(completed_g1_command_seconds))
evaluation_finish_at = window["compute_finish_at"] - reserve
evaluation_dispatch_stop_at = min(window["dispatch_stop_at"], evaluation_finish_at - 900)
```

旧F30参考约11:02结束/10:47停评测，实际新G1冻结为准，不用G5预留补游戏。
初始化300秒、update/四座位900秒，lease/request同一次当前时间同deadline；全量pytest
受验证总截止。时间不足安全暂停，训练补当前屏障缺口，评测补未提交片，已提交不重跑。

全部4704前不读效果；数组(7,28,24,4)，比较W-U/W-PARENT/U-PARENT；四座位先配对平均，
三重复x24seed交叉bootstrap10000/seed30030，共享抽样。F30原全部门槛保留：22非POOL主指标
≥0.10且CIlo>0；≥2重复正且全部≥−0.10；W-parent池≥0.10且lo>0、W-U池lo≥−0.10；
M1/M2/M3/M4/M13/X01逐桌ranklo≥−0.10、firstlo≥−0.03；28桌点≥−0.10、macrolo≥0；
完整训练/课程/恢复/评测/G5。完整才COMPLETE及原三个标签，非完整NOT_ASSESSED。
旧pilot不混数组。F29父8片机制只在评测齐后只读前向，并受验证截止。

## 5. 保存、交付、恢复

正常不足PAUSED；工程未准入ENGINEERING_CHECKPOINT；损坏/未知/身份冲突NEEDS_HANDOFF/INVALID。
冻结后语义错误不现场改执行源继续。后续明确新截止及恢复才resume-paused，保留原起点、
种子、任务、receipt及活动计时。未完成G5命令下窗整条重跑。

预计Prompt71/Report75，实施时核对最大编号：
STAGE_F30R_RUNTIME_SAFE_NIGHT_RESTART_PROMPT、STAGE_F30R_RUNTIME_SAFE_WINDOW1_REPORT。
报告列实际G1/G5、96/504/1536/4704、屏障/完整遥测/预算/缺口/时间/关闭及Git；未知null。
源码/报告分提交，push各≤30秒、失败最多重试一次，PUSH_PENDING不阻断，保留33历史未跟踪。
模型与运行数据不宣称由Git备份。允许30分钟静默续查，阶段变化/失败/完成/需操作才通知，
交付后暂停；不自动新窗口。独立watchdog硬截止，不改睡眠，不自动关机。
不改main/Tag，不晋级、不换H1、不消费真人数据，不自动下一轮。

成功标准：13:00前交付真实验收的安全执行版本及计算进度，或明确工程检查点；
所有自有进程、watchdog退出及锁释放、最终closure核验后才宣称“已安全停止，可以合盖”。
