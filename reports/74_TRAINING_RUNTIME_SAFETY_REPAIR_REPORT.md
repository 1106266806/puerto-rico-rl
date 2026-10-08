# 本地 Git 与夜间训练收尾保护修复

状态：**COMPONENT_VALIDATED / PRODUCTION_INTEGRATION_PENDING**。
报告时间：2026-10-09 00:11 北京时间（2026-10-08 16:11 UTC）。

本轮完成独立保护组件和针对性验收，没有恢复 F30、创建新实验/窗口或运行训练。
F30 的 NEEDS_HANDOFF、原冻结代码、76 次 pilot 提交、Report73 和关闭凭证保留。
后续完整控制器接入、恢复迁移与 G1 不属于本次已验证结果。

## 原故障与当前 Git 状态

F30 暂停快照调用历史来源校验，`git show` 返回 3221225794；异常从
`except WindowPause` 内逃逸，正常暂停凭证未发布。该调用为本地对象读取，
与远程 push 无关。进程归属问题与该异常的因果关系仍未知。

本轮对原失败对象连续独立读取五次成功：

- commit：`68c7ce574126ef4a0a1556147e1fa1266007fc86`
- 文件：`src/puerto_rico/server/app.py`
- 预期/五次实际 SHA256：`9200F0964B30F2147351E91FF01AFF830A4F0479A3483420CCE598A2C8645E54`
- 预期值来自历史冻结清单，不以此次读取结果自己充当预期值。
- `git fsck --connectivity-only --no-dangling`：返回 0，无输出。
- F30 source_manifest 的 **218 个冻结文件逐项哈希一致**。

上述检查未发现持续读取故障或对象连通性问题，不能证明当时操作系统启动错误的
根因已被消除；未进行 Git 重装、配置覆盖、对象删除或历史改写。
原生层面的偶发故障通过有界失败处理隔离，不能承诺操作系统永远不再报错。

证据目录：`runs/engineering_validation/runtime_safety/`；
`repository_audit.json` 记录检查时间、哈希和返回码，`git_read_attempts/` 保存五次读取。

## 新增实现

`scripts/training_runtime_safety.py`：

1. `read_git_blob`：完整 commit/路径/预期 SHA 验证；每次最多 30 秒，共享总截止；
   仅对已观察到的 0xC0000142 最多重试一次。普通失败、超时、错哈希均拒绝。
   每次尝试独立保存，不访问网络，不用工作区替代提交对象。
2. `finalize_pause`：先清理、再尝试进度快照；快照异常仍释放自己持有的锁并独立
   复核退出，写 NEEDS_HANDOFF 和具体错误。安全退出与实验状态分开；有幸存进程、
   未核验退出或写凭证失败时不得宣称完成。到期调用仍尝试即时清理，不追加等待。
3. `authenticated_descendants`：父子创建时间逐边核验，旧父 PID 复用的错误关联
   及其后代被剪除；核验根进程及枚举中身份变化。整数创建 ticks 避免浮点近似。
4. `publish_once`：独立临时文件、fsync、读回和不覆盖的原子发布；冲突保留证据。

## 验收

- `python -m pytest tests/training/test_training_runtime_safety.py -q ...`：
  最终 **22 passed in 0.49s**，日志 `pytest_attempt_4.log`。
- 实际临时 Git 仓库的 commit/blob 读取、不可覆盖尝试记录：PASS。
- 原返回码有符号/无符号两种形式、一次重试、共享截止、错哈希、普通失败、
  超时和启动异常：PASS。
- 真实睡眠子进程替代慢 Git，超时后核验退出：PASS。
- 真实直接子进程 + 暂停分支内 Git 错误注入，确认退出、锁释放和交接凭证：PASS。
- 幸存进程、清理失败、锁失败、退出复核失败、非法快照、磁盘发布失败、截止已过、
  幂等关闭与身份冲突：PASS。
- 父 PID 复用的旧子树、身份不可读、枚举中 PID 复用：PASS（进程快照故障注入）。
- `python -m ruff check .`：PASS。
- `python -m ruff format --check scripts/training_runtime_safety.py tests/training/test_training_runtime_safety.py`：PASS。
- `python -m mypy src scripts/training_runtime_safety.py`：PASS，72 个源文件。
- `python -m compileall -q scripts/training_runtime_safety.py tests/training/test_training_runtime_safety.py`：PASS。

首次测试因维护目录父目录尚未创建，出现 2 passed / 16 fixture setup errors，
同时旧默认 pytest cache 权限警告。创建维护父目录并采用独立缓存及新临时目录后，
第二次 18 passed；增加超时回收与截止覆盖后第三次 21 passed、最终 22 passed。
首次原始输出在任务工具记录中；没有将其冒充通过或拼接为完整测试结果。
第二至四次日志与临时目录均保留。没有改历史兼容插件或跳过旧测试来产生 PASS。

本次为隔离工程组件，未运行完整训练回归/G1/G5；未改规则、RNG、模型或 PPO。
测试直接启动的子进程已 wait 回收，没有后台服务或新自动续查。

## 夜间训练仍需完成的接入

组件未替换历史 F30 的枚举/回收/暂停函数，也不是自动恢复入口。
后续新执行版本须将 OS 快照接到归属检查，并在实际终止的同一原生句柄上核验
创建时间；覆盖全部控制器、worker、验证、Git 与独立 watchdog 路径。
回调必须有界，独立 watchdog 仍承担硬截止，组件不能中断任意阻塞回调。

F30 旧 pilot 接续须明确迁移来源身份并证明训练状态精确恢复；不得改旧哈希、
解除 NEEDS_HANDOFF 或假装这次组件测试等于新生产 G1。完成集成与完整准入后，
按用户明确的新运行授权执行。时间不足可先保全，不以缩小科学规模换取完成。

## Git 与归档

- 基线：`9940a9a50c49f05b82caeb53bc6b03c510dce3c8`。
- 当前开发分支：`codex/stage-f30-role-weighted-parent-anchor`；继续合理开发分支。
- origin：`https://github.com/1106266806/puerto-rico-rl.git`。
- 仅暂存本次新组件、测试、说明、Prompt70、Report74；33 个历史未跟踪文件保留。
- 本次逻辑完整工程提交及普通 push 结果见交付消息和本地 `delivery.json`，
  后者绑定本报告 SHA 和最终 commit，不为填写自引用 commit 而改写报告。
- 不改 main，不建/移动 Tag，不合并；本次无需决定发布或晋级。
- Prompt：`prompts/70_TRAINING_RUNTIME_SAFETY_REPAIR_PROMPT.md`。
- Report：`reports/74_TRAINING_RUNTIME_SAFETY_REPAIR_REPORT.md`。
- 接入说明：`docs/training-runtime-safety.md`。
