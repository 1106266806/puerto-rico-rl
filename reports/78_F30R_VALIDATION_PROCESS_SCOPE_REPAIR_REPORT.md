# F30R 验证命令进程范围与暂停恢复修复

日期：2026-10-10，北京时间。状态：工程修复定向验收通过，未重跑完整G1。
代码提交：`8eb78d6027ac3beb66e1ef35618362d1d84f18e7`。

## 原因与证据

第二窗口G1为675通过、1失败，暂停恢复测试被`previous process still alive`拒绝。
原异常没有命中PID，历史PID57736的具体可执行文件仍未确定。本轮不改写这个事实。
上一次窗口0001的长路径问题是另一故障；其原失败用例本轮继续通过。

真实进程复现确认了一项可导致本次症状的实现缺陷：`register_descendants(root,
parent)`忽略parent，扫描并登记owner整个进程树。当owner为pytest宿主，另一条
仍在运行的兄弟进程会被错误登记到局部验证窗口。新回归在修复前确实失败：宿主
兄弟PID70436出现在登记结果中。日志`runs/f30r_scope_repair_repro_a1.log`保留。
这证明登记范围缺陷，不等于补全历史异常当时未记录的具体命中PID。

原测试的`close_window`只写安全关闭凭证，没有真实排空整个登记名单。
恢复入口继续检查真实进程并拒绝，这项安全约束应保留。

## 修改

- 单条验证命令的观察要求已发布的PID、原生创建ticks及owner身份一致；在同一OS
  快照中核验owner祖先链和命令子树，只登记两者均认证的子孙。
- 独立watchdog传入parent==owner，继续观察完整控制器树；没有缩减全局回收范围。
- 已登记子孙不会因中间父进程退出而删除，仍可按原生身份回收孤儿。
- 窗口恢复检查改用整数创建ticks；拒绝异常记录PID、ticks、owner、purpose和窗口。
- 原G5局部测试先证实登记进程退出，再写测试凭证；新增真实main、锁、watchdog、
  两阶段关闭、独立控制器跨窗口恢复，核验第一条命令不重跑、旧窗口字节/mtime不变。

扩大回归a4还出现一次原生TerminateProcess失败（58通过、1失败）。失败PID54868
是命令子树登记项，非所创建的Python孙进程56844；当时原错误没有Windows错误码，
不能确定其可执行文件或将自然退出竞态断言为该次API失败的唯一原因。
现补齐安全处理：终止API失败时保存原生错误码，在同一已认证句柄上最多等待50ms，
且不越共享截止；只有确认句柄已退出才接受，仍存活则继续抛出原生错误。
测试覆盖“已退出”与“仍存活拒绝”两分支，以及已过截止时不延长等待。

没有改变PPO、权重、Adam、collector、RNG、科学规模或旧F20–F30执行代码；
未删除失败证据、放宽存活守卫、跳过失败用例或修改历史兼容插件。

## 实际验收

最终相关回归为 **61 passed / 20 deselected，65.57秒**，日志
`runs/f30r_scope_repair_regression_a5.log`。这是有明确范围的工程测试，不是完整G1。
20项涉及训练数学、真实更新等未在本轮运行，不与历史PASS拼接为全量通过。

```powershell
python -m pytest tests/training/test_training_runtime_safety.py tests/training/test_training_window_safety.py tests/training/test_stage_f30r_runtime.py tests/training/test_stage_f30r_training.py -k 'not real_updates and not two_updates and not two_full_updates and not runtime_update and not reference and not both_arms and not four_real_workers and not sample_accounting and not anchor_math and not anchor_rejects and not identity_changes_lr' -q -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat --basetemp runs/f30r_scope_repair_regression_a5 -o cache_dir=runs/f30r_scope_repair_cache
python -m ruff check .
python -m ruff format --check scripts/train_stage_f30r.py scripts/training_process_safety.py tests/training/test_stage_f30r_runtime.py tests/training/test_stage_f30r_training.py
python -m mypy src --cache-dir runs/f30r_scope_repair_mypy_src
python -m mypy scripts/stage_f30r.py scripts/train_stage_f30r.py scripts/evaluate_stage_f30r.py scripts/training_process_safety.py scripts/training_runtime_safety.py scripts/training_window_safety.py --follow-imports=silent --cache-dir runs/f30r_scope_repair_mypy_entry
python -m compileall -q scripts/train_stage_f30r.py scripts/training_process_safety.py tests/training/test_stage_f30r_runtime.py tests/training/test_stage_f30r_training.py
git diff --check
```

以上最终命令均PASS；mypy分别71及6文件。Ruff/格式初轮发现UTC写法及换行格式，
最终源码修正后重新检查通过。a1、a2、a3、a4日志及各自独立临时目录均保留。
原失败G5用例、真实暂停恢复、异常死亡回收、正常交接、PID复用拒绝、Git异常下
收尾及长路径发布回归均在61项中。真实控制器测试是本次端到端冒烟。

独立`runs/f30r_scope_repair_postcheck.json`核验历史与本轮1297个登记原生身份，
没有匹配存活进程；原F30冻结清单218个源码文件一致；F30R原manifest、窗口0002、
窗口0001 closure及两份历史G1失败日志哈希与已交付记录一致。
两个新仪器窗口均由真实watchdog生成安全closure；生产锁不存在。

## 实验状态与交付

生产仍是ENGINEERING_CHECKPOINT，仍只有窗口0001、0002。pilot、校准、正式训练、
正式评测均为0；未启动生产、未创建0003、未重新启用heartbeat。
本轮只修复并验收工程。后续明确授权接续后，需保留起点与旧窗口，重新完成整条
完整G1，再冻结源码、核验本地提交和启动生产；本报告不提供生产准入PASS。

分支`codex/stage-f30r-runtime-safe-anchor`，origin为
`https://github.com/1106266806/puerto-rico-rl.git`。源码和本报告分别提交。
普通push每次30秒，失败最多再试一次；实际提交、推送及最终工作区状态记录在
忽略目录`runs/f30r_scope_repair_delivery.json`并在最终回复中报告。
33个历史未跟踪文件保留；没有修改main、合并或创建/移动Tag。

Prompt：`prompts/74_F30R_VALIDATION_PROCESS_SCOPE_REPAIR_PROMPT.md`。
Report：`reports/78_F30R_VALIDATION_PROCESS_SCOPE_REPAIR_REPORT.md`。
