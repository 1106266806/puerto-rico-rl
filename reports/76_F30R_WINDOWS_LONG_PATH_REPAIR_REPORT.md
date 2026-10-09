# F30R Windows 长路径发布修复报告

日期：2026-10-09，北京时间上午。状态：修复定向验收通过；未重新执行完整 G1。

## 问题与改动

F30R 窗口 0001 的完整 G1 原为 673 PASS / 1 FAIL。失败发生在不可变 JSON
发布的临时文件创建：父目录 214 字符，旧临时路径 266 字符。Report75 的独立
诊断已证实普通路径失败、同一位置使用 Windows 扩展路径成功。

`training_runtime_safety.publish_once` 现在在 I/O 边界将 Windows 路径规范化为
绝对扩展路径，支持普通磁盘路径、UNC 前缀及已有扩展前缀。临时文件使用固定
长度的完整 UUID，不再重复目标文件名。没有修改系统长路径设置。

保留独占创建、flush/fsync、读回校验、同目录硬链接原子发布与冲突留证。
相同内容重入不改变目标字节及 mtime，冲突不会覆盖原记录。此修复限定于发布
函数，不宣称其他第三方或历史文件 I/O 均已支持任意长路径。

## 实际验证

全部使用独立新临时目录，旧失败目录没有删除或复用。

|命令／范围|结果|
|---|---|
|pytest：完整 test_training_runtime_safety.py，加 F30R 原失败用例和失败重试保留证据用例|28 PASS，13.79 秒|
|pytest：test_real_controller_pause_without_git_and_supervisor_closure 两个真实控制器场景|2 PASS，11.24 秒|
|python -m ruff check .|PASS|
|python -m ruff format --check 两个修改的 Python 文件|PASS|
|python -m mypy src（独立缓存）|PASS，71 文件|
|python -m mypy 两个安全组件及三个 F30R 入口 --follow-imports=silent|PASS，5 文件|
|python -m compileall -q 两个修改的 Python 文件|PASS|
|git diff --check／暂存区检查|PASS|

新增回归实际覆盖 214 字符父目录、300 字符父目录、相对路径规范化、重复写入
不改字节及 mtime、冲突临时证据保留，以及超过普通路径上限的四个真实进程
并发发布。F30R 原失败用例使用带窗口标识和完整 UUID 的长 basetemp 重跑通过。

第一次把 src 与所有入口放进一条默认递归 mypy 命令时，报告历史
`scripts/train_stage_f11.py:118/543` 两项 no-any-return。未修改历史代码。
随后按现有 F30R validation_commands 的范围分别执行 mypy src 和入口
--follow-imports=silent，均通过。这不是全仓所有历史脚本的类型检查 PASS。

验证日志与精确命令保存在忽略目录
`runs/engineering_validation/f30r_long_path_fix/`：targeted.log、checks.json、
各命令日志和 process_postcheck.json。每条检查设置有限超时；并发测试直接持有
子进程句柄，在失败时回收。两个控制器冒烟各有真实 closure，锁释放；额外原生
身份复核确认两个控制器、两个 watchdog、两个登记子进程均已退出。

## 原实验与接续边界

本轮没有创建实验窗口、训练、校准或评测任务，没有修改模型、科学设置、历史
报告或 F30R 窗口 0001 的状态。原失败日志 SHA256 复核仍为
`9F7B48D61F2FC8880EE767DA2B9D014A4394257C68EBC0C8C6914DD6145C1342`。

F30R 仍为 ENGINEERING_CHECKPOINT，生产数量仍为 0，未获得训练准入。本次
30 项定向／冒烟测试不能替代完整 G1。下一次明确授权恢复时，应保留原 manifest
起点和已关闭窗口，追加新窗口，并对修复后最终源码重新完成整条完整 G1，再进行
冻结、本地提交一致性核验和生产准入。

## Git 与归档

- 分支：codex/stage-f30r-runtime-safe-anchor。
- 修复提交：6b4f19767ceef1c8b1a26db1135f0383e89e2225。
- 本报告另行提交，普通 push 最多两次、每次 30 秒；结果记录在本轮忽略目录
  delivery.json，并在最终答复列明，不回写本报告历史内容。
- 仅提交本轮修复、测试、说明、Prompt 和 Report；33 个历史未跟踪文件保留。
- 未修改 main，未创建／修改 Tag，未合并；合并由用户决定。
- Prompt：prompts/72_F30R_WINDOWS_LONG_PATH_REPAIR_PROMPT.md。
- Report：reports/76_F30R_WINDOWS_LONG_PATH_REPAIR_REPORT.md。
