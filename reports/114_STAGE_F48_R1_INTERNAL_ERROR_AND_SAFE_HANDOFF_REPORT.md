# F48 R1 内部错误与安全交接

F48 execution_status=INCOMPLETE_R1_PYTEST_INTERNAL_ERROR；supplemental_analysis_status=SEALED。完整R1不重跑，不修改冻结源码，不启动R2或补审计。

唯一R1于北京时间2026-10-20 19:41:55开始，pytest于19:43:54退出码3（INTERNALERROR）。终端报告52项通过；事件文件含53条passed call，最后fsync用例的call已写入但证据插件随后fsync失败，尚无该项teardown记录。1371项未全部完成，不能将此写成全量通过或53项完整验收通过。剩余11类命令没有执行。完整异常链及原失败凭证保留。

确定原因：test_session_paths.py::test_fault_never_publishes_partial[fsync] 通过monkeypatch.setattr(journal.os, "fsync", fail)修改共享os模块对象。函数作用域夹具到teardown才恢复；证据插件pytest_runtest_makereport在teardown前调用os.fsync，触发注入OSError，导致pytest报告生成自身中断。R1_01/output.log定位到f41_restart_evidence.py:32再进入注入函数。原会话长路径修复与本次测试隔离缺陷是不同问题。

原H/F21完整对局与259/260/262/380边界用例已有通过记录；完整工程门槛仍未通过。Astra开发及Sol45项独立定向运行没有启用相同证据插件，漏检了这个组合。Report112接受结论受实际失败推翻，原件保留。

后续建议（未执行新轮）：把故障注入限制在with monkeypatch.context()块内，在journal调用及预期异常断言后立即恢复；或注入模块本地IO门面，避免改共享os对象。定向回归必须启用相同证据插件和F41_PYTEST_EVIDENCE，核验报告、teardown和事件完整落盘。不得删除证据fsync、吞异常或跳过原测试。下一轮须新冻结及完整验收，不能沿用本轮R1通过记录。

driver已按失败路径先保存最小证据，再归档Report113和内容postcheck；observer持句柄确认driver及私有Job退出后发布external_postcheck_result。数据完整性、固定回放、R2、一次预算、统计、独立数值及最终重型历史SHA均NOT_STARTED。CAL640和正式6400局保持只读封存；无新增科学样本或更新，F46/F47历史状态不改。

Report113提交581b585be0a10b97978f87aee7d94d3942816424已普通push到origin/codex/stage-f48-session-path-repair，耗时3.35秒，包含此前修复和交接提交。模型、原片仍为本地ignored。源码准入push未尝试，终局报告push已使用一次；本安全报告仅本地提交，不额外补推。main/Tag和旧工作树不变。

2026-10-20 19:45:30实际API周额度已用27%、约剩73%；原始证据在本地ignored quota_observations/closeout.json。未购买或使用重置。

外部安全证明使用完整登记集合、Nt双快照、创建ticks及锁核验，包含driver/guardian/observer和原诊断身份。安全writer自身退出由聊天侧后续只读双快照证明。内容safe_to_sleep=false不能自证writer退出，安全回收不把失败改PASS。索引在工程根safety_handoff/。核验完成后暂停f39-f41，旧17保持暂停，不自动启动下一轮。原T0和明早08:30硬截止不重置，本轮提前失败关闭。
