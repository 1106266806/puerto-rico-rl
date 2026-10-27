# 旧F55 / H-U训练阻塞清单

核验日期：2026-10-28，北京时间。本轮只读核原始输入与收据，不补跑审计、训练或评测。
历史终态保持NOT_ASSESSED / SEALED，F21默认、H的历史推荐及NOT_AUTHORIZED晋级状态不因本次工程资格改变。

## 本轮实际核验

- 原42项运行输入：25项原路径存在且逐字节SHA匹配，17项原路径仍缺失，0项内容变化。
- F55正式收据：PASS、768更新、1,572,864样本；六个原终点本次再次逐SHA匹配。未加载模型或重新采样。
- DEV、完整性、Q2、固定回放、统计、独立数值审计、历史审计、分析结论八类产物仍缺失。
- 本次未扫描740,702项原历史清单。113,913项是原清单中缺失F36/F45根的覆盖数量，不能写成本轮逐项审计通过。

## 阻塞范围与解除条件

|ID|问题及当前证据|阻挡范围|解除条件/授权|
|---|---|---|---|
|B01|17项必需输入缺失；含F36三个历史模型及F45 checkout guard|原F55接续、依赖这些身份的训练/对照和原审计|找回同SHA原件并完成原继承门槛；否则只能另定不依赖它们的新协议，不能给旧F55补签PASS。需要新窗口授权。|
|B02|六路训练完成，八类后验验收未完成|F55学习效果、R-U修复效果、晋级与部署结论|输入齐全后按原完整标准验收；本轮不执行。工程恢复PASS不能替代。|
|B03|H-U退化是否复现、R能否修复仍未判定|“已修复退化/优于H”的科学主张；不自动阻挡独立的新训练|原F55规定H-U X01点估计<=0标记退化未复现；R-U需原阈值、三重复和保护门槛。新实验另授权。|
|B04|旧路径/冻结绑定、恢复及原生进程缺陷须逐版本识别|若新执行路径实际依赖仍有缺陷的旧版本，则是启动硬阻塞|证明所选版本完成原准入、完整恢复与安全资格；不能将新组件PASS注销旧失败。|
|B05|库存/.gitignore/路径/编码/报告定位等普通工程问题|仅阻挡受影响的派发或交付；不默认要求Astra|Sol先证明旧Job退出和状态完整，再限定修订、原验证、提交冻结；未知科学影响仍升级。|
|B06|GitHub推送失败、物理盘独立性未证|远程/存储风险，不单独构成现行计算启动硬门槛|可靠本地提交仍必需；普通有界push另记PUSH_PENDING，模型/raw另作实际备份，不擅改旧remote。|

旧F55S终止中的“剩余总时长不再容纳”是历史控制决策，不成为后续统一ETA停止规则。新作业仍按受验单元及硬截止派发。
F54双向role-swap结果只覆盖原四桌和三固定C终点，不能推广成所有桌型机制已证明；F55的role-state replay是待验修复方案。

## 17项原路径缺失明细

以下路径均相对原工作树根`C:/Users/Lenovo/.codex/worktrees/`。只确认这些原路径当前缺失；没有声称搜索了所有磁盘或不存在任何副本。

|原路径|预期SHA256|
|---|---|
|`f36-f38-h-continuation/波多黎各/configs/ppo_stage_f37.json`|`05ec7ab3bfc6d5360af54c7357824ee0ca1f9486e385c3fabed23fd4cba17130`|
|`f36-f38-h-continuation/波多黎各/reports/90_STAGE_F36_F38_H_CONTINUATION_REPORT.md`|`70517b65b5118be71d70d65564a50dbeacfa27c04220bcc9de51f57481b60915`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/delivery_postcheck.json`|`fdeff852dbbf7f2de9e90ac273da8ec7872b9714cde60b9ef5250852839e4f5f`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/dev_status.json`|`c66437a8c99293fb6a8b126f90bdeaa3123a807e5db067c332ccf1ec7892c5d4`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/dev_task_manifest.json`|`f7aa7acf1062a39186c052c6ec69b5453181f5cfdaba9e68d3bc1077e510a346`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/final.json`|`354b5e1cf7e1244354b89f81bcf98791e80a075e20d6f59e144d35db1aac09db`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/formal/s0C/milestone_000524288.pt`|`a83876eb3527d05bfbc80424d50e16bd46a4a6257bd06fcf8809a61cd013e594`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/formal/s1C/milestone_000524288.pt`|`a8be5a20a74a14d111d4bea0172f4c283a94d6e9f6784b0310f79edfb2c2155b`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/formal/s2C/milestone_000524288.pt`|`012655a420b48e3f7eb6e1943e32bab61dfd8bcdcd02313c11bdb8dc14a485fb`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/independent_statistics_audit.json`|`922878f6e66c9bb300b88a09ec8fa611c8608ce209e8d50a46e86edf4e017610`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/input_manifest.json`|`456a38af771af14b797c9cd50d6a463add546dd552d976ec477551ff48ea68a8`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/new_candidate_selection.json`|`b52383d4c398394eb82a2f8e5ed2fe6d533f75438742e6c6c563b47d811a7947`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/seed_manifest.json`|`f0f6b4669fd37ca8cdc59e1a84769ecbd19bc7ecf11fd8fc5a1e15aa46255629`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/source_manifest.json`|`4f43edbfc8c552a0ef7cbe446c0d02f0f669ca67ace18e8335b3d5ab59f58327`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/summary.json`|`88d30a7104cb76993650ba745815bb46477f167b26a126136b28bb30566a6960`|
|`f36-f38-h-continuation/波多黎各/runs/ppo_baseline/stage_f36_f38_h_continuation/training_summary.json`|`706417198bbaffc9d2a963f05d5b71bc79d67bcacb716060f00808d303526722`|
|`f45-audit-repair-ck-pairing/波多黎各/runs/ppo_baseline/stage_f45_audit_repair_and_ck_pairing/original_checkout_guard.json`|`bc0c72e1c05e5e1096b25df52544301a557eea7802deda6372945725259ea560`|

## 原始事实来源

全部来源本次读取实际字节；原件未改写。新交付中另保存这些报告/清单/收据的精确副本，方便核对。

|来源绝对路径|本次SHA256|
|---|---|
|`C:/Users/Lenovo/.codex/worktrees/f55s-independent-migration/波多黎各/reports/151_STAGE_F55S_POSTTRAIN_CONTINUATION_PREFLIGHT_REPORT.md`|`61c62dc3e05aeda4b4f08a9e7e6a9082f59beb8f3f3a3ac438e84028ceca2515`|
|`C:/Users/Lenovo/.codex/worktrees/f55s-independent-migration/波多黎各/reports/150_STAGE_F55S_MEASURED_PRODUCTION_OUTCOME_REPORT.md`|`ce641a35a6cf74f7ebfc1acc4f1415110604a43709f78edbcdb7735bb6ae1f6f`|
|`C:/Users/Lenovo/.codex/worktrees/f55s-independent-migration/波多黎各/reports/133_STAGE_F54_SUPPLEMENTAL_REAUDIT_REPORT.md`|`5d1bd66b32f709bec63e0a57c09f9a34c6df1b350ec1171620ac39b3718980c8`|
|`C:/Users/Lenovo/.codex/worktrees/f55s-independent-migration/波多黎各/reports/134_STAGE_F54_EXTERNAL_SAFETY_RECONCILIATION_REPORT.md`|`71c8355ba5d0d949cd225755364421d5001fe8314f3ad9fce609e56dd36e92b5`|
|`C:/Users/Lenovo/.codex/worktrees/f55s-independent-migration/波多黎各/prompts/103_STAGE_F55_ROLE_STATE_REPLAY_PROMPT.md`|`61c4bcf39121793a60c7fe0d36060d0cc3e0b11c954ff1e3fb970a10bc805199`|
|`C:/Users/Lenovo/.codex/worktrees/f55s-independent-migration/波多黎各/runs/ppo_baseline/stage_f55s_lease_recovery/input_manifest.json`|`2a2ba555683228d4ef06c6f7316c3168b9652a2f2760570b3741888c85ca0705`|
|`C:/Users/Lenovo/.codex/worktrees/f55s-independent-migration/波多黎各/runs/engineering_validation/stage_f55s_posttrain_continuation01/input_preflight/1793009244768936200.json`|`db228be5e2869a9b9cda48339ab5e919a1dc605611a0c693220d6c857676c952`|
|`C:/Users/Lenovo/.codex/worktrees/f55s-independent-migration/波多黎各/runs/ppo_baseline/stage_f55s_lease_recovery/formal_result.json`|`43edb17d3f2ed9accbab206cbc47dd2b9db7c26d531c263f276407ce5d7ffd12`|

完整42项、六个终点路径及SHA、缺失后验项见本轮忽略证据`runs/engineering_validation/experiment_operations01/legacy_inventory.json`及双副本。
该清单是当前依赖分级，不是新实验准入记录；对未指定的新训练不发布无条件可开跑结论。
