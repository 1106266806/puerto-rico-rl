# 夜间自动修复：实际训练恢复接入审查

日期：2026-10-25。执行 Prompt：`prompts/83_NIGHT_TRAINING_INTEGRATION_AUDIT_PROMPT.md`。
参考已有机制：`reports/89_NIGHT_AUTO_RECOVERY_IMPLEMENTATION_REPORT.md`、
`docs/night-auto-recovery.md`、`docs/training-standard.md`，以及 F33–F35 的实际 runner、
GenerationStore、真实历史检查点和已冻结窗口。

## 结论与边界

发现并修复了真实恢复路径和监督器之间的缺口。恢复验证现在调用实际训练使用的
model / Adam / collector 构造与恢复代码，而不只依靠八个整数的预演。真实 worker
loader 已接入完整状态比较和夜间恢复凭证检查；监督器对恢复点和原窗口独立校验。

本轮没有执行 collect、backward、optimizer.step、execute_one_update、训练控制器
all/preflight，也未重启旧实验。无新训练、无实验种子分配、无旧 manifest/终态修改。
只读审查加载已存在检查点，在内存中验证下一次 RNG 值；不写回历史科学产物。

**不声称旧 F33–F35 CLI 已能直接充当完整夜间适配器。** 该入口有固定过期窗口、
终态保护、旧源码身份，且没有通用四类 hook 的回执路由。此次保留这些约束；新实验
必须在新授权规格中注册实际任务、恢复和原验证适配器。当前改动是后续新冻结源码，
不能热装进已冻结生产运行。下一批 PPO 更新等价性仍需在获准执行新实验后，用其
最终源码完成 instrument；本次无更新审查不能替代它或原 G1/G5。

## 发现与修复

1. **RNG 缺失静默跳过。** 原 `restore_rng_state` 允许缺少 Python、NumPy 或 Torch
   字段，`restore_f4_rng_state` 允许环境 RNG 缺失/长度截短。现先验证所有流，再改变
   全局状态；活动环境必须有一一对应的 RNG。畸形后置字段不会部分改变前面的流。
2. **恢复成功缺少实际组件比较。** 新增 `training_recovery_checks.py`；真实 F34
   保存器验证完整 payload，loader 在权重加载前拒绝缺失 Adam/collector 状态，恢复
   后比较模型、Adam、解码的活动环境、对手状态、课程和计数。要求完整 Adam 动量、
   正步数及全部参数状态。`build_runtime_collector()` 为训练和只读审查共享实现。
3. **修复前未锁定科学状态。** TRAINING 故障先运行恢复门槛，保存 artifact 哈希和
   精确游标；修复、失败重验及最终恢复不得改变它。测试中的验证 hook 即使声称
   scientific_state_unchanged=true，损坏 checkpoint 仍被监督器独立拒绝。
4. **恢复回执与后续 task 脱节。** 新增 `night_resume.py`；任务在派发前消费本次
   plan/stage/哈希绑定的恢复凭证并返回 restored_from。真实 worker 再校验自己的
   恢复位置。后续 wave 合法前进时验证连续 receipt 哈希链，允许旧 checkpoint 被
   正常裁剪，不会把每次 worker 重载都错误地限定在初始游标，也不能回退或跳过提交。
5. **监督计划未绑定原训练窗口。** TRAINING 必须提供受保护的原始窗口；硬截止
   不能晚于 stop_at，生产阶段截止不能晚于 compute_finish_at。窗口、阶段、命令、
   修复预算及 monotonic 上限共同限制执行，不重置旧窗口。
6. **挂起启动跨截止的竞态。** 原生 Job 启动在写入创建身份之后、恢复子进程执行
   之前再次检查绝对及 monotonic 截止。跨截止时子进程不会运行第一条指令。

未修改规则、reward、目标、训练规模、统计阈值、对照、原种子或原硬截止。

## 验证证据

实际执行的主要命令：

```powershell
python -m pytest tests/training/test_night_training_integration.py tests/training/test_night_recovery.py tests/training/test_training_runtime_safety.py tests/training/test_training_window_safety.py -q --basetemp runs/night_training_tests_02
```

99 passed，254.53 秒。包含当时的 23 项新接入测试和 76 项既有监督/安全回归。

之后补入实际 GenerationStore 重复恢复/重复提交测试，并将故障闭环切换到真实
中途 milestone：

```powershell
python -m pytest tests/training/test_night_training_integration.py -q --basetemp runs/night_training_tests_final
```

24 passed，67.56 秒。随后追加 task 未消费恢复凭证的独立拒绝用例，单独执行该
node：1 passed，2.10 秒。最终新文件共 25 项，均已验证。

另一组实际命令运行 `test_stage_f33_f35.py`、`test_stage_f4_targeted.py`、
`tests/unit/test_replay.py`、`tests/integration/test_end_condition_replays.py`，以及
`test_stage_f21_training.py` 中以下无训练节点：

- parent_waits_for_ready_and_dispatches_each_task_once
- commit_before_eof_is_counted_once
- eof_before_commit_is_not_retried_without_evidence
- identical_late_ack_does_not_double_count
- hung_owned_process_is_reaped_with_hard_limit（2 种模式）
- confirmed_external_interruption_recovers_only_once

合计 45 passed，20.14 秒，目录 `runs/night_training_controller_tests_01`。
这些节点使用真实控制器与进程协议，不调用真实 PPO 更新。

静态检查：`python -m ruff check .` PASS；本轮 11 个 Python 文件 format --check PASS；
`python -m mypy src` 加 6 个新/改监督恢复脚本、`--follow-imports=silent`：77 文件 PASS；
修改的 Python 文件 compileall PASS；git diff --check PASS。

### 真实检查点

通过 `audit_training_recovery.audit()` 逐一审查 s0B/s0C/s1B/s1C/s2B/s2C 六条正式路线。
先核验 latest/current/previous、提交 receipt、manifest/source/input/seed/plan 的绑定
和真实模型资产，再在独立目录加载副本。六条均 PASS，原提交位置均为 added_samples
524288 / updates 256，本次 training_updates_executed 均为 0。

机器证据：`runs/night_training_audit_20261025/final/results.json` 及各路线 result.json。
B/C 两种 collector 还分别进行了重复恢复比较，并用禁止调用 collect、Adam.step、
execute_one_update 的测试拦截器验证无训练约束。

真实进程故障闭环使用 s0B 的第32次更新 milestone（65536 added_samples），并非
只使用已结束的最终权重。两个独立 task 进程恢复到相同模型、Adam、活动游戏、
对手、课程状态和下一次 RNG 值；其间完成一次工程修改、回归、Git提交并自动继续。
隔离预演修复提交 `399cd5de84042bfcb9949926d7ddd32b117ad33c`，耗时17.8868秒。
该提交属于预演仓库，不是项目源码提交。重复监督器调用不会再次发布完成标记。
注入 checkpoint 损坏的另一条链在续跑前 BLOCKED，没有第二次 task 产物。

证据位于 `runs/night_training_tests_final/test_real_process_repair_and_r0` 与对应 r1。
检查点、副本和测试日志位于 Git 忽略目录，未提交模型或大型产物。

原生退出后复核 `runs/night_training_audit_20261025/postcheck.json`：核验1295个
launch 的 PID+创建ticks，存活归属进程为0。1条故意杀死 Job owner 的用例没有
closed.json（其 finally 本就无法执行），通过原生身份确认已退出；未伪造关闭回执。

## 归档与 Git

使用开发分支 `codex/night-auto-recovery`，远程为
`https://github.com/1106266806/puerto-rico-rl.git`。本报告、Prompt83、代码、测试与
后续协议一并提交；确切提交ID和远程核验结果见本轮最终交付消息。
没有合并 main、操作 Tag、强推或改写历史。

原有33个未跟踪历史 Prompt 保留且不暂存。本轮新增 Prompt/Report 各使用独立序列
的下一个编号，未覆盖旧归档，无根目录重复报告。
