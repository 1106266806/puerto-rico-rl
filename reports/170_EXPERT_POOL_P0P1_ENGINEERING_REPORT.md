# EXPERT_POOL_P0P1_01 工程实现与准入报告

2026-10-31，gpt-6.1-sol/xhigh，单主代理；service tier缺省仅作默认解释。

本报告记录工程资格，正式1000局、1344局及性能矩阵尚未完成；不得作为P0/P1最终通过报告。

- Hacienda三处权限修复、basic-4p-v2及旧版本拒绝已提交 fa94e39；51项边界测试通过，包括Hospice只作用正常Quarry。
- 冻结M三份、Evolver全部生成资产和指定8aecd58原始适配文件已双副本核验；适配原文件与Git LF规范化内容逐一一致，不将源代码换行SHA与字节SHA混淆。
- Evolver固定52段配置：1200/400/400；train为E6/E1973/E1996/E1910，DEV E59/E469，TEST E1611/E1239。未按成绩筛选。
- 独立备份恢复后的最终规则/接口/状态/事务/数值检查185项通过；清单schema拒绝路径及全部专家接口追加20项通过。证据为 runs/engineering_validation/expert_pool_p0p1_01/qualification_v3.json，关联原生Job stdout/stderr/closed哈希。
- 原入口实测CPU双worker、GPU Transformer、一次性随机网络合成更新及有界派发通过；不证明正式矩阵性能。
- 既有schema2无真实训练的故障测试20项通过，484.03秒，工具session18313；该组件证据不能替代新协议的每项领域验收。
- 新专家池包Ruff及mypy通过。所有模型权重保持冻结；只对一次性随机夹具执行合成更新。
- 已创建同聊天30分钟心跳p0-p1，配置ACTIVE，已读回配置。手动只读核查完成；首次真实触发回执仍待记录，不能声称定时监督端到端已验收。

详细执行规格见 docs/expert-pool-p0p1-protocol.md，接口见 docs/expert-pool-interface.md；Prompt为 prompts/133_EXPERT_POOL_P0P1_IMPLEMENTATION_PROMPT.md。

正式源码需完成本地提交、SHA冻结及最终窗口计划检查后才派发。后续若失败，保留本报告与旧收据，新修订继承次数和耗时，不能重写历史终态。

Git分支codex/night-auto-recovery；原有33个未跟踪历史Prompt均保留，不纳入本任务提交。main/Tag不动，是否合并由用户决定。最终验收及备份/安全状态在后续独立报告中记录。
