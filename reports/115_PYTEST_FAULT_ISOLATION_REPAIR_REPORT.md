# Pytest 故障注入与验收证据隔离修复

状态：FOCUSED_REPAIR_VERIFIED。这是独立修复分支上的定向验证，不是F48 R1重跑，不是完整工程或科学验收通过。

## 根因及证据

原F48 R1于2026-10-20因 `test_fault_never_publishes_partial[fsync]` 触发pytest INTERNALERROR，退出码3。`journal.os`与证据插件的`os`是同一Python模块对象。函数作用域monkeypatch把共享`os.fsync`替换为抛异常函数，直到fixture teardown才恢复。`pytest_runtest_makereport`在该恢复之前执行，调用`f41_restart_evidence.py`的flush/fsync，命中故障注入。故障发生于测试报告基础设施；不能据此判定生产会话fsync或长路径修复再次失败。

此前定向验证没有同时启用真实证据插件与F41_PYTEST_EVIDENCE，导致组合缺陷漏检。原日志的52项终端通过与53条call事件不等同于完整验收通过；最后一个call事件没有完成teardown。

在新工作树、未修复的同一用例上，加载真实证据插件后受控复现退出码3和`OSError: injected fsync`（before2.log/json）。最初一次新临时目录父目录未创建，产生setup错误；该准备失败保留在before.log/json，不冒充缺陷复现。随后只补齐新树父目录，没有改原用例即复现。

## 修复

`tests/integration/test_session_paths.py`中，四类写入故障、清理故障及竞争发布的共享IO替换全部限定于`monkeypatch.context()`。被测调用和预期异常检查结束即恢复，早于pytest报告生成；上下文异常退出同样恢复。竞争线程全部结束后才退出注入上下文。

原子发布、同目录临时文件、fsync、哈希读回、不可覆盖发布以及首个业务异常保留断言均保留。生产源码和证据插件没有改动；没有吞异常、移除证据fsync或跳过原故障测试。

新`test_session_fault_evidence.py`使用真实pytest子进程、原证据插件和F41_PYTEST_EVIDENCE，正序及逆序各运行四个故障、两个清理和一个竞争发布用例，要求退出码0、无INTERNALERROR、每项恰好一组成功setup/call/teardown记录。子进程有60秒超时并等待回收。测试矩阵已补充这一契约。

## 实际验证

- 原缺陷单用例＋真实证据插件：修复前退出码3，INTERNALERROR已复现；这不是完整R1。
- `python -m pytest tests/integration/test_session_paths.py tests/integration/test_session_fault_evidence.py -k "not deep_real_model and not deep_annotation" -p tests.training.f41_restart_evidence --import-mode=importlib --basetemp runs/t/post -o cache_dir=runs/pytest_fault_isolation/cache_post -q`，且设置F41_PYTEST_EVIDENCE：18 passed, 3 deselected，2.56秒，退出码0。
- 外层18项证据54条；两种顺序的子进程各7项、21条证据；所有阶段passed，节点唯一且顺序完整。子进程14次执行为回归内部验证，不追加为外层测试通过数。
- 三项未运行的是H/F21真实模型整局及深目录批注测试。本次只修改测试隔离，未重跑历史科学样本，也未声称这三项重新通过。
- `python -m ruff check tests/integration/test_session_paths.py tests/integration/test_session_fault_evidence.py`：PASS。
- `python -m ruff format --check` 同上两文件：PASS。
- `python -m mypy --follow-imports=silent tests/integration/test_session_fault_evidence.py`：PASS（1个新测试文件）。
- 两个测试文件内存compile及`git diff --check`：PASS。
- pytest子进程已正常等待退出；未启动后台driver、guardian、observer或科学任务。

本地ignored日志和SHA索引：runs/pytest_fault_isolation/evidence_index.json。外层after_events SHA256=0337b0499f5fbef901e2f4274bb5348471699b4d444a6f21b7986151e72ac633。

## 后续规避与完整验收建议

1. 对os、Path、subprocess等共享模块进行故障注入时，优先使用局部上下文，保证在pytest报告钩子前恢复；若需要异步并发注入，应使用被测模块专用IO依赖而不是影响全局对象。不要为掩盖测试缺陷削弱生产或证据写入保障。
2. 冻结前先运行真实验收插件组合＋实际证据环境的小规模契约测试，核对退出码、测试集合和setup/call/teardown完整性；证据call记录不能独自证明测试完成。
3. 下一次完整验收使用新协议/冻结身份，先由Sol6.1/xhigh独立检查本提交，再执行新的完整验收及原数据补审计。失败时保留历史，不将F48失败改成PASS。此次没有运行Sol独立检查或完整验收。
4. 原后续全量预算下限9小时；2026-10-21本次修复开始约01:15，距原08:30硬截止已不足9小时。本次只完成修复交付，不能通过缩小补审计或沿用旧通过记录赶截止。新的全量验收需另定可行窗口，不自动启动。

## 范围、额度与Git

新工作树：C:/Users/Lenovo/.codex/worktrees/pytest-fault-isolation/波多黎各；分支codex/fix-pytest-fault-isolation；基于21048b604c1ed1d9308e16906def692d6d85e4cd。原F48工作树、窗口、source_manifest、失败报告和原CAL640/正式6400局均保持原样，效果继续封存；未改main/Tag，未启用心跳。远程为https://github.com/1106266806/puerto-rico-rl.git。

当前实际模型Astra/high/Standard（service_tier null）；开工API周已用28%、剩余约72%，未购买/使用重置。修复与报告纳入一个逻辑提交；最终提交和远程状态以聊天交付及Git记录为准。原F48的未推安全报告已在本分支祖先中，模型和原片仍不进入Git。

归档：Prompt94、本Report115；Report114和原F48全部凭证不覆盖。
